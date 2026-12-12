from decimal import Decimal
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from pipeline.db import get_engine, run_sql_file

REF_DIR = Path(__file__).resolve().parent.parent / "data" / "reference"
SQL_FILE = "sql/02_reference.sql"
# The FX calendar must reach the end of the invoice period.
FX_CALENDAR_END = pd.Timestamp("2011-12-31")


def read_csv_text(name):
    """Read a reference CSV as text, trying UTF-8 then Latin-1."""
    path = REF_DIR / name
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    except UnicodeDecodeError:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="latin-1")


def build_fx(fx_raw):
    """Return (ref_fx_rate, fx_rate_daily) DataFrames for GBP to USD."""
    fx = fx_raw[
        (fx_raw["from_currency"].str.strip().str.upper() == "GBP")
        & (fx_raw["to_currency"].str.strip().str.upper() == "USD")
    ].copy()

    # Parse dates strictly: a malformed date should stop the run, not slip through.
    fx["rate_date"] = pd.to_datetime(fx["rate_date"].str.strip(), format="%Y-%m-%d")
    fx["rate"] = fx["rate"].str.strip().map(Decimal)
    assert (fx["rate"] > 0).all(), "FX file contains a zero or negative rate"

    assert not fx["rate_date"].duplicated().any(), "FX file has duplicate rate dates"
    fx = fx.sort_values("rate_date").reset_index(drop=True)

    ref_fx_rate = pd.DataFrame({
        "rate_date": fx["rate_date"].dt.date,
        "gbp_usd": fx["rate"].astype(str),
    })

    # One row per calendar day. Weekends and holidays take the most recent
    # earlier rate, never a later one. rate_source_date records that date.
    end = max(fx["rate_date"].max(), FX_CALENDAR_END)
    calendar = pd.date_range(fx["rate_date"].min(), end, freq="D")

    series = fx.set_index("rate_date")[["rate"]].rename(columns={"rate": "gbp_usd"})
    series["rate_source_date"] = series.index
    daily = series.reindex(calendar, method="ffill")

    fx_rate_daily = pd.DataFrame({
        "calendar_date": daily.index.date,
        "rate_source_date": daily["rate_source_date"].dt.date,
        "gbp_usd": daily["gbp_usd"].astype(str),
    })
    return ref_fx_rate, fx_rate_daily


def build_country(country_raw):
    df = country_raw.apply(lambda s: s.str.strip())
    assert not df["country_raw"].duplicated().any(), "country_region.csv has duplicate keys"
    return df[["country_raw", "country_name", "region"]]


def build_non_product(np_raw):
    df = np_raw.apply(lambda s: s.str.strip())
    df["stock_code_key"] = df["stock_code"].str.upper()
    dup = df["stock_code_key"].duplicated(keep="first")
    for _, row in df[dup].iterrows():
        print(f"  note: '{row['stock_code']}' merged with an earlier code (same key)")
    df = df[~dup]
    return pd.DataFrame({
        "stock_code_key": df["stock_code_key"],
        "stock_code_raw": df["stock_code"],
        "reason": df["reason"],
        "treatment": df["treatment"],
    })


def load_table(conn, table, df):
    conn.execute(text(f"TRUNCATE TABLE {table}"))
    df.to_sql(table, conn, if_exists="append", index=False, chunksize=5_000)
    print(f"  {table}: {len(df):,} rows", flush=True)


def check_coverage(engine):
    with engine.connect() as conn:
        unmapped = pd.read_sql(text("""
            SELECT DISTINCT s.country
            FROM stg_retail_raw s
            LEFT JOIN ref_country_region c ON c.country_raw = s.country
            WHERE c.country_raw IS NULL
        """), conn)
        cal = conn.execute(text(
            "SELECT MIN(calendar_date), MAX(calendar_date), COUNT(*) FROM fx_rate_daily"
        )).one()

    print(f"FX calendar: {cal[0]} to {cal[1]} ({cal[2]:,} days)")
    if len(unmapped):
        print("WARNING: staged countries with no mapping (handled in R8):")
        print(unmapped.to_string(index=False))
    else:
        print("Every staged country has a mapping.")


def load_reference():
    engine = get_engine()
    run_sql_file(engine, SQL_FILE)

    ref_fx_rate, fx_rate_daily = build_fx(read_csv_text("fx_rates_gbp_usd.csv"))
    country = build_country(read_csv_text("country_region.csv"))
    non_product = build_non_product(read_csv_text("non_product_codes.csv"))

    # One transaction, so a failure leaves all reference tables as they were.
    with engine.begin() as conn:
        load_table(conn, "ref_fx_rate", ref_fx_rate)
        load_table(conn, "fx_rate_daily", fx_rate_daily)
        load_table(conn, "ref_country_region", country)
        load_table(conn, "ref_non_product_code", non_product)

    check_coverage(engine)