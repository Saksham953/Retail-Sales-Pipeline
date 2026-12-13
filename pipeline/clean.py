from decimal import Decimal

import pandas as pd
from sqlalchemy import text

from pipeline.db import run_sql_file
from pipeline.rules import (apply_r1, r1_log_rows,
                            apply_r2, r2_log_rows,
                            apply_r4, r4_log_rows,
                            apply_r5, r5_log_rows,
                            apply_r6, apply_r7_lookup, apply_r7_usd, r7_log_rows)

EXPECTED_R1_REMOVED = 34_335
# Post-R1 counts. These are UPDATED after the first run: the failing assertion
# prints the actual counts, and they are copied in here. See README.
EXPECTED_R2 = {
    "is_cancellation": 19_104,
    "is_write_off": 3_393,
    "cancel_sign_anomaly": 1,
}

EXPECTED_R4_RAW = 5_786   # before R1 removes duplicates
EXPECTED_R5 = {"is_zero_price": 6_202, "is_negative_price": 5}
EXPECTED_R7_MISSING = 0


def load_staging(engine):
    """Read the staged batch back as text. Nothing in stg_retail_raw is changed."""
    df = pd.read_sql(text("SELECT * FROM stg_retail_raw"), engine).astype(object)
    return df.where(df.notna(), None)


def load_non_product_keys(engine):
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT stock_code_key FROM ref_non_product_code")).fetchall()
    return {r[0] for r in rows}


def load_fx_daily(engine):
    """Load the forward-filled daily FX table, keyed by calendar date."""
    df = pd.read_sql(text(
        "SELECT calendar_date, rate_source_date, gbp_usd FROM fx_rate_daily"), engine)
    df["calendar_date"] = pd.to_datetime(df["calendar_date"]).dt.date
    df["rate_source_date"] = pd.to_datetime(df["rate_source_date"]).dt.date
    df["gbp_usd"] = df["gbp_usd"].map(lambda v: Decimal(str(v)))
    return df.set_index("calendar_date")


def replace_rule_log(engine, rule_id, log):
    """Delete this rule's previous audit rows, then write the new ones (rerun-safe)."""
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM data_quality_issue WHERE rule_id = :r"),
                     {"r": rule_id})
    log.to_sql("data_quality_issue", engine, if_exists="append",
               index=False, chunksize=5_000)


def clean_r1(engine, batch_id):
    run_sql_file(engine, "sql/03_clean.sql")

    df = load_staging(engine)
    mask = apply_r1(df)
    removed = int(mask.sum())
    print(f"R1: removed {removed:,} duplicates, kept {len(df) - removed:,}")
    assert removed == EXPECTED_R1_REMOVED, (
        f"R1 removed {removed:,}, expected {EXPECTED_R1_REMOVED:,}"
    )

    log = r1_log_rows(df, mask, batch_id)
    replace_rule_log(engine, "R1", log)
    print(f"  logged {len(log):,} R1 issues to data_quality_issue", flush=True)


def clean_r2(engine, batch_id):
    """R2 runs after R1, so duplicates removed by R1 are not classified again."""
    run_sql_file(engine, "sql/03_clean.sql")

    df = load_staging(engine)
    surviving = df.loc[~apply_r1(df)].reset_index(drop=True)

    flags = apply_r2(surviving)
    counts = {name: int(flags[name].sum()) for name in EXPECTED_R2}
    for name, n in counts.items():
        print(f"R2 (after R1): {name}: {n:,}")
    assert counts == EXPECTED_R2, (
        f"R2 counts {counts} do not match {EXPECTED_R2}. "
        "If this is the first run after the R1 ordering change, copy these counts "
        "into EXPECTED_R2 in pipeline/clean.py and rerun."
    )

    log = r2_log_rows(surviving, flags, batch_id)
    replace_rule_log(engine, "R2", log)
    print(f"  logged {len(log):,} R2 flags to data_quality_issue", flush=True)


def clean_r4(engine, batch_id):
    run_sql_file(engine, "sql/03_clean.sql")

    df = load_staging(engine)
    keys = load_non_product_keys(engine)

    raw_count = int(apply_r4(df, keys).sum())
    assert raw_count == EXPECTED_R4_RAW, (
        f"R4 matched {raw_count:,}, expected {EXPECTED_R4_RAW:,}"
    )

    surviving = df.loc[~apply_r1(df)]
    flags = apply_r4(surviving, keys)
    print(f"R4: {int(flags.sum()):,} non-product lines after R1 (excluded from product revenue)")

    log = r4_log_rows(surviving, flags, batch_id)
    replace_rule_log(engine, "R4", log)
    print(f"  logged {len(log):,} R4 flags to data_quality_issue", flush=True)


def clean_r5(engine, batch_id):
    run_sql_file(engine, "sql/03_clean.sql")

    df = load_staging(engine)

    raw_flags = apply_r5(df)
    counts = {name: int(raw_flags[name].sum()) for name in EXPECTED_R5}
    assert counts == EXPECTED_R5, f"R5 counts {counts} do not match {EXPECTED_R5}"

    surviving = df.loc[~apply_r1(df)]
    flags = apply_r5(surviving)
    for name in EXPECTED_R5:
        print(f"R5: {name} after R1: {int(flags[name].sum()):,}")

    log = r5_log_rows(surviving, flags, batch_id)
    replace_rule_log(engine, "R5", log)
    print(f"  logged {len(log):,} R5 issues to data_quality_issue", flush=True)


def clean_audit_changes(engine, batch_id):
    """Log changes made by R3 (blank customer to placeholder) and R8 (Unknown country).

    Float IDs such as '13085.0' are a format normalisation with an unchanged value,
    so they are documented in ASSUMPTIONS.md rather than logged per line.
    """
    run_sql_file(engine, "sql/03_clean.sql")

    df = load_staging(engine)
    surviving = df.loc[~apply_r1(df) & ~apply_r5(df)["is_negative_price"]]

    blank = surviving.loc[surviving["customer_id"].isna()]
    replace_rule_log(engine, "R3", pd.DataFrame({
        "batch_id": batch_id,
        "rule_id": "R3",
        "source_row": blank["source_row"].astype(int),
        "invoice": blank["invoice"],
        "stock_code": blank["stock_code"],
        "issue_detail": "Blank Customer ID mapped to placeholder customer 0",
        "action": "mapped",
    }))

    cmap = pd.read_sql(text(
        "SELECT country_raw, country_name FROM ref_country_region"), engine)
    unknown_raw = cmap.loc[cmap["country_name"] == "Unknown", "country_raw"]
    unk = surviving.loc[surviving["country"].isin(unknown_raw)]
    replace_rule_log(engine, "R8", pd.DataFrame({
        "batch_id": batch_id,
        "rule_id": "R8",
        "source_row": unk["source_row"].astype(int),
        "invoice": unk["invoice"],
        "stock_code": unk["stock_code"],
        "issue_detail": "Country maps to Unknown, kept as Unknown",
        "action": "mapped",
    }))
    print(f"R3: {len(blank):,} blank IDs mapped; "
          f"R8: {len(unk):,} Unknown-country lines logged", flush=True)


def clean_r7(engine, batch_id):
    run_sql_file(engine, "sql/03_clean.sql")

    df = load_staging(engine)

    # Lines removed by R1 (duplicates) and rejected by R5 (negative prices)
    # get no USD conversion, so every row has exactly one treatment.
    rejected = apply_r5(df)["is_negative_price"]
    surviving = df.loc[~apply_r1(df) & ~rejected]
    print(f"R7: excluding {int(rejected.sum()):,} rejected negative-price lines")

    fx = load_fx_daily(engine)
    gbp = apply_r6(surviving)
    look = apply_r7_lookup(surviving, fx)
    usd = apply_r7_usd(gbp, look)

    missing = int((~look["has_rate"]).sum())
    print(f"R7: converted {int(look['has_rate'].sum()):,} lines, no rate for {missing:,}")
    assert missing == EXPECTED_R7_MISSING, (
        f"R7: {missing:,} lines have no rate, expected {EXPECTED_R7_MISSING}"
    )

    log = r7_log_rows(surviving, look, batch_id)
    replace_rule_log(engine, "R7", log)
    print(f"  logged {len(log):,} R7 issues to data_quality_issue", flush=True)