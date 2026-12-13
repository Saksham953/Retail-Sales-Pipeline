from pipeline.stage import stage_raw
from pipeline.reference import load_reference
from pipeline.clean import clean_audit_changes, clean_r1, clean_r2, clean_r4, clean_r5, clean_r7
from pipeline.db import get_engine
from pipeline.star import load_star


def main():
    engine = get_engine()

    print("== Stage raw data")
    batch_id, n_rows, _ = stage_raw()
    print(f"Batch {batch_id}: staged {n_rows:,} rows")

    print("== Load reference data")
    load_reference()

    print("== Clean: R1 duplicates")
    clean_r1(engine, batch_id)

    print("== Clean: R2 cancellations")
    clean_r2(engine, batch_id)

    print("== Clean: R4 non-product codes")
    clean_r4(engine, batch_id)

    print("== Clean: R5 odd prices")
    clean_r5(engine, batch_id)

    print("== Clean: R7 currency")
    clean_r7(engine, batch_id)

    print("== Clean: R3 and R8 audit log")
    clean_audit_changes(engine, batch_id)
    
    print("== Star schema: load dimensions and fact table")
    load_star()
    
    

if __name__ == "__main__":
    main()