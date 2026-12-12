import pandas as pd
from sqlalchemy import text

from pipeline.db import get_engine, run_sql_file
from pipeline.rules import (apply_r1, r1_log_rows, apply_r2, r2_log_rows,
                            apply_r4, r4_log_rows)
from pipeline.rules import (apply_r1, r1_log_rows, apply_r2, r2_log_rows,
                            apply_r4, r4_log_rows, apply_r5, r5_log_rows)

EXPECTED_R1_REMOVED = 34_335
EXPECTED_R2 = {
    "is_cancellation": 19_494,
    "is_write_off": 3_457,
    "cancel_sign_anomaly": 1,
}
EXPECTED_R4_RAW = 5_786  # matches the MySQL check, before R1 removes duplicates


def load_staging(engine):
    """Read the staged batch back as text. Nothing in stg_retail_raw is changed."""
    df = pd.read_sql(text("SELECT * FROM stg_retail_raw"), engine).astype(object)
    return df.where(df.notna(), None)


def load_non_product_keys(engine):
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT stock_code_key FROM ref_non_product_code")).fetchall()
    return {r[0] for r in rows}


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
    return df.loc[~mask].copy()


def clean_r2(engine, batch_id):
    run_sql_file(engine, "sql/03_clean.sql")

    df = load_staging(engine)
    flags = apply_r2(df)
    counts = {name: int(flags[name].sum()) for name in EXPECTED_R2}
    for name, n in counts.items():
        print(f"R2: {name}: {n:,}")
    assert counts == EXPECTED_R2, f"R2 counts {counts} do not match {EXPECTED_R2}"

    log = r2_log_rows(df, flags, batch_id)
    replace_rule_log(engine, "R2", log)
    print(f"  logged {len(log):,} R2 flags to data_quality_issue", flush=True)


def clean_r4(engine, batch_id):
    run_sql_file(engine, "sql/03_clean.sql")

    df = load_staging(engine)
    keys = load_non_product_keys(engine)

    # Sanity check on the full staged table, before deduplication.
    raw_count = int(apply_r4(df, keys).sum())
    assert raw_count == EXPECTED_R4_RAW, (
        f"R4 matched {raw_count:,}, expected {EXPECTED_R4_RAW:,}"
    )

    # Count and log only the lines that survive R1, so duplicates aren't double-counted.
    surviving = df.loc[~apply_r1(df)]
    flags = apply_r4(surviving, keys)
    print(f"R4: {int(flags.sum()):,} non-product lines after R1 (excluded from product revenue)")

    log = r4_log_rows(surviving, flags, batch_id)
    replace_rule_log(engine, "R4", log)
    print(f"  logged {len(log):,} R4 flags to data_quality_issue", flush=True)

EXPECTED_R5 = {"is_zero_price": 6_202, "is_negative_price": 5}


def clean_r5(engine, batch_id):
    run_sql_file(engine, "sql/03_clean.sql")

    df = load_staging(engine)

    # Sanity check on the full staged table, before deduplication.
    raw_flags = apply_r5(df)
    counts = {name: int(raw_flags[name].sum()) for name in EXPECTED_R5}
    assert counts == EXPECTED_R5, f"R5 counts {counts} do not match {EXPECTED_R5}"

    # Log only the lines that survive R1, matching R4, so duplicates aren't logged twice.
    surviving = df.loc[~apply_r1(df)]
    flags = apply_r5(surviving)
    for name in EXPECTED_R5:
        print(f"R5: {name} after R1: {int(flags[name].sum()):,}")

    log = r5_log_rows(surviving, flags, batch_id)
    replace_rule_log(engine, "R5", log)
    print(f"  logged {len(log):,} R5 issues to data_quality_issue", flush=True)