from pipeline.stage import stage_raw
from pipeline.reference import load_reference
from pipeline.clean import clean_r1
from pipeline.db import get_engine

def main():
    batch_id, n_rows, df = stage_raw()
    print(f"Batch {batch_id}: staged {n_rows:,} rows")
    print(f"  per sheet: {df.groupby('source_sheet').size().to_dict()}")

    print("== Stage raw data")
    batch_id, n_rows, df = stage_raw()
    print(f"Batch {batch_id}: staged {n_rows:,} rows")

    print("== Load reference data")
    load_reference()

    print("== Clean: R1 duplicates")
    clean_r1(get_engine(), batch_id)

    # Quick sanity checks on the raw data
    n_c = df["invoice"].fillna("").str.startswith("C").sum()
    n_blank_cust = df["customer_id"].isna().sum()
    n_float_ids = df["customer_id"].fillna("").str.endswith(".0").sum()
    print(f"  invoices starting with C: {n_c:,}")
    print(f"  blank customer_id: {n_blank_cust:,}")
    print(f"  customer_id stored as '.0' float text: {n_float_ids:,}")

if __name__ == "__main__":
    main()