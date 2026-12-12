from decimal import Decimal

import pandas as pd
from sqlalchemy import text

from pipeline.db import get_engine
from pipeline.clean import load_staging, load_non_product_keys, load_fx_daily
from pipeline.rules import (apply_r1, apply_r2, apply_r3, apply_r4, apply_r5,
                            apply_r6, apply_r7_lookup, apply_r7_usd, apply_r8,
                            PLACEHOLDER_CUSTOMER)

EXPECTED_FACT_ROWS = 1_033_031


def load_country_map(engine):
    cmap = pd.read_sql(text(
        "SELECT country_raw, country_name, region FROM ref_country_region"), engine)
    cmap["is_unknown"] = cmap["country_name"].eq("Unknown")
    return cmap


def build_dims(surviving, fx, cmap, keys):
    # Customers: R3 normalises IDs; placeholder 0 covers cash sales.
    cust, _ = apply_r3(surviving)
    dim_customer = pd.DataFrame({"customer_id": sorted(cust.unique())})
    dim_customer["is_placeholder"] = dim_customer["customer_id"] == PLACEHOLDER_CUSTOMER

    # Products: one row per uppercase stock code, first non-null description.
    p = pd.DataFrame({
        "stock_code_raw": surviving["stock_code"].str.strip(),
        "description": surviving["description"],
    })
    p["stock_code_key"] = p["stock_code_raw"].str.upper()
    dim_product = p.groupby("stock_code_key", as_index=False).agg(
        stock_code_raw=("stock_code_raw", "first"),
        description=("description", "first"),
    )
    dim_product["is_non_product"] = dim_product["stock_code_key"].isin(keys)

    # Countries: the full reference table, so every mapping is available.
    dim_country = cmap.rename(columns={"country_raw": "country_raw"}).copy()

    # Dates: every calendar day covered by the FX table.
    start, end = pd.Timestamp(fx.index.min()), pd.Timestamp(fx.index.max())
    rng = pd.date_range(start, end, freq="D")
    dim_date = pd.DataFrame({
        "date_key": [int(d.strftime("%Y%m%d")) for d in rng],
        "full_date": rng.date,
        "year_num": rng.year,
        "month_num": rng.month,
        "month_label": rng.strftime("%Y-%m"),
    })
    return dim_customer, dim_product, dim_country, dim_date


def reload_dimensions(engine, dim_customer, dim_product, dim_country, dim_date):
    # Child table first, because the fact table holds foreign keys to the dimensions.
    with engine.begin() as conn:
        for table in ["fact_invoice_line", "dim_customer", "dim_product",
                      "dim_country", "dim_date"]:
            conn.execute(text(f"DELETE FROM {table}"))

    dim_customer.to_sql("dim_customer", engine, if_exists="append", index=False)
    dim_product.to_sql("dim_product", engine, if_exists="append", index=False)
    dim_country.to_sql("dim_country", engine, if_exists="append", index=False)
    dim_date.to_sql("dim_date", engine, if_exists="append", index=False)


def key_lookups(engine):
    """Read back the auto-generated surrogate keys the database assigned."""
    cust = pd.read_sql(text("SELECT customer_id, customer_key FROM dim_customer"), engine)
    prod = pd.read_sql(text("SELECT stock_code_key, product_key FROM dim_product"), engine)
    ctry = pd.read_sql(text("SELECT country_raw, country_key FROM dim_country"), engine)
    return (cust.set_index("customer_id")["customer_key"],
            prod.set_index("stock_code_key")["product_key"],
            ctry.set_index("country_raw")["country_key"])


def build_fact(surviving, fx, cmap, keys, batch_id, cust_key, prod_key, ctry_key):
    cust, _ = apply_r3(surviving)
    stock_key = surviving["stock_code"].str.strip().str.upper()
    ts = pd.to_datetime(surviving["invoice_date"])
    day = ts.dt.date

    gbp = apply_r6(surviving)
    look = apply_r7_lookup(surviving, fx)
    usd = apply_r7_usd(gbp, look)
    assert look["has_rate"].all(), "A fact line has no FX rate"

    r2 = apply_r2(surviving)
    r5 = apply_r5(surviving)
    r4 = apply_r4(surviving, keys)
    apply_r8(surviving, cmap.set_index("country_raw"))  # raises on any unmapped country

    return pd.DataFrame({
        "batch_id": batch_id,
        "source_row": surviving["source_row"].astype(int),
        "invoice": surviving["invoice"],
        "customer_key": cust.map(cust_key).astype("int64"),
        "product_key": stock_key.map(prod_key).astype("int64"),
        "country_key": surviving["country"].map(ctry_key).astype("int64"),
        "date_key": day.map(lambda d: d.year * 10000 + d.month * 100 + d.day),
        "invoice_ts": ts,
        "quantity": pd.to_numeric(surviving["quantity"]).astype("int64"),
        # Money is stored as exact decimal strings, never floats.
        "unit_price_gbp": surviving["price"].map(lambda p: str(Decimal(p))),
        "gross_gbp": gbp.map(str),
        "gbp_usd_rate": look["rate"].map(str),
        "rate_source_date": look["rate_source_date"],
        "gross_usd": usd.map(str),
        "is_cancellation": r2["is_cancellation"].values,
        "is_write_off": r2["is_write_off"].values,
        "cancel_sign_anomaly": r2["cancel_sign_anomaly"].values,
        "is_zero_price": r5["is_zero_price"].values,
        "is_non_product": r4.values,
    })


def reconcile(engine, staged_count, fact_count):
    """rows read = fact rows + rows excluded, with every exclusion in the audit log."""
    with engine.connect() as conn:
        excluded = pd.read_sql(text(
            "SELECT DISTINCT source_row FROM data_quality_issue "
            "WHERE (rule_id = 'R1' AND action = 'removed') "
            "   OR (rule_id = 'R5' AND action = 'rejected')"), conn)
        fact_rows = pd.read_sql(text("SELECT source_row FROM fact_invoice_line"), conn)

    excl = set(excluded["source_row"])
    kept = set(fact_rows["source_row"])
    print(f"Reconciliation: read {staged_count:,} = fact {fact_count:,} "
          f"+ excluded {len(excl):,}")
    assert staged_count == fact_count + len(excl), "Row counts do not reconcile"
    assert not (kept & excl), "A row is both in the fact table and excluded"
    assert len(kept) + len(excl) == staged_count, "Some rows are unaccounted for"


def load_star():
    engine = get_engine()
    df = load_staging(engine)
    batch_id = df["batch_id"].iloc[0]
    assert df["batch_id"].nunique() == 1, "Staging holds more than one batch"

    # Exactly the lines that survive: not an R1 duplicate and not an R5 rejection.
    rejected = apply_r5(df)["is_negative_price"]
    surviving = df.loc[~apply_r1(df) & ~rejected].reset_index(drop=True)

    fx = load_fx_daily(engine)
    cmap = load_country_map(engine)
    keys = load_non_product_keys(engine)

    dims = build_dims(surviving, fx, cmap, keys)
    reload_dimensions(engine, *dims)
    print(f"dimensions: customer {len(dims[0]):,}, product {len(dims[1]):,}, "
          f"country {len(dims[2]):,}, date {len(dims[3]):,}")

    cust_key, prod_key, ctry_key = key_lookups(engine)
    fact = build_fact(surviving, fx, cmap, keys, batch_id,
                      cust_key, prod_key, ctry_key)
    assert len(fact) == EXPECTED_FACT_ROWS, (
        f"Fact has {len(fact):,} rows, expected {EXPECTED_FACT_ROWS:,}")

    fact.to_sql("fact_invoice_line", engine, if_exists="append",
                index=False, chunksize=5_000)
    print(f"fact_invoice_line: {len(fact):,} rows loaded", flush=True)

    reconcile(engine, len(df), len(fact))