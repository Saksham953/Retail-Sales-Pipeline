import pandas as pd
from sqlalchemy import text

from pipeline.db import get_engine, run_sql_file
from pipeline.rules import apply_r1, r1_log_rows

EXPECTED_R1_REMOVED = 34_335


def load_staging(engine):
    """Read the staged batch back as text. Nothing in stg_retail_raw is changed."""
    return pd.read_sql(text("SELECT * FROM stg_retail_raw"), engine).astype(object)


def clean_r1(engine, batch_id):
    # Create the audit table if it doesn't exist yet (safe to run every time).
    run_sql_file(engine, "sql/03_clean.sql")

    df = load_staging(engine)
    df = df.where(df.notna(), None)

    mask = apply_r1(df)
    removed = int(mask.sum())
    print(f"R1: removed {removed:,} duplicates, kept {len(df) - removed:,}")
    assert removed == EXPECTED_R1_REMOVED, (
        f"R1 removed {removed:,}, expected {EXPECTED_R1_REMOVED:,}"
    )

    log = r1_log_rows(df, mask, batch_id)
    with engine.begin() as conn:
        # Rerun-safe: each run replaces the previous R1 audit entries.
        conn.execute(text("DELETE FROM data_quality_issue WHERE rule_id = 'R1'"))
    log.to_sql("data_quality_issue", engine, if_exists="append",
               index=False, chunksize=5_000)
    print(f"  logged {len(log):,} R1 issues to data_quality_issue", flush=True)
    return df.loc[~mask].copy()