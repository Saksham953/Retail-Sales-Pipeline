import uuid
import pandas as pd
from sqlalchemy import text
from pipeline.config import EXCEL_PATH
from pipeline.db import get_engine, run_sql_file

# Full Online Retail II dataset: 525,461 + 541,910 rows.
EXPECTED_TOTAL = 1_067_371

RENAME = {
    "Invoice": "invoice",
    "StockCode": "stock_code",
    "Description": "description",
    "Quantity": "quantity",
    "InvoiceDate": "invoice_date",
    "Price": "price",
    "Customer ID": "customer_id",
    "Country": "country",
}

STAGE_COLS = ["batch_id", "source_sheet", "source_row", "invoice", "stock_code",
              "description", "quantity", "invoice_date", "price",
              "customer_id", "country"]


def read_source(path=EXCEL_PATH):
    """Read the source CSV as text. Every value stays a string; blanks become NULL."""
    print(f"Reading '{path}'... (this can take a minute)", flush=True)
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
        encoding = "utf-8"
    except UnicodeDecodeError:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="latin-1")
        encoding = "latin-1"
    print(f"  read {len(df):,} rows (encoding: {encoding})", flush=True)

    # Empty strings become NULL so MySQL stores them as NULL, not ''.
    df = df.mask(df.eq(""))
    df = df.astype(object).where(df.notna(), None)
    df = df.rename(columns=RENAME)

    df["source_sheet"] = "online_retail_II.csv"
    # Row 1 is the header, so data row i (0-based) is file row i + 2
    df["source_row"] = range(2, len(df) + 2)
    return df


def stage_raw(path=EXCEL_PATH):
    engine = get_engine()
    run_sql_file(engine, "sql/01_staging.sql")

    df = read_source(path)

    # Reconciliation check: fail before touching MySQL if the total is wrong.
    assert len(df) == EXPECTED_TOTAL, (
        f"Expected {EXPECTED_TOTAL:,} rows, got {len(df):,}"
    )

    batch_id = uuid.uuid4().hex[:12]
    df["batch_id"] = batch_id

    with engine.begin() as conn:
        # Truncate-and-reload: the source file is static, so the staging
        # table should mirror it exactly rather than accumulate copies.
        conn.execute(text("TRUNCATE TABLE stg_retail_raw"))

    print(f"Inserting {len(df):,} rows into MySQL... (several minutes)", flush=True)
    df[STAGE_COLS].to_sql("stg_retail_raw", engine, if_exists="append",
                          index=False, chunksize=5_000)
    print("Insert complete.", flush=True)

    return batch_id, len(df), df