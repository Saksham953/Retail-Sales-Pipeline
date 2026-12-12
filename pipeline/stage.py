import uuid
import pandas as pd
from sqlalchemy import text
from pipeline.config import EXCEL_PATH, SHEETS
from pipeline.db import get_engine, run_sql_file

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

def read_workbook(path=EXCEL_PATH):
    """Read every sheet as text. Blank cells become None (NULL)."""
    frames = []
    for sheet in SHEETS:
        df = pd.read_excel(path, sheet_name=sheet, dtype=str)
        df = df.astype(object).where(df.notna(), None)
        df = df.rename(columns=RENAME)
        df["source_sheet"] = sheet
        # Excel row 1 is the header, so data row i (0-based) is Excel row i + 2
        df["source_row"] = range(2, len(df) + 2)
        frames.append(df)
    return pd.concat(frames, ignore_index=True)

def stage_raw(path=EXCEL_PATH):
    engine = get_engine()
    run_sql_file(engine, "sql/01_staging.sql")

    df = read_workbook(path)
    batch_id = uuid.uuid4().hex[:12]
    df["batch_id"] = batch_id

    cols = ["batch_id", "source_sheet", "source_row", "invoice", "stock_code",
            "description", "quantity", "invoice_date", "price",
            "customer_id", "country"]

    with engine.begin() as conn:
        # Truncate-and-reload makes reruns safe: the source file is the same,
        # so the staging table should match it exactly, not accumulate copies.
        conn.execute(text("TRUNCATE TABLE stg_retail_raw"))

    df[cols].to_sql("stg_retail_raw", engine, if_exists="append",
                    index=False, chunksize=10_000, method="multi")
    return batch_id, len(df), df