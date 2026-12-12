import pandas as pd

# The eight source fields. Two rows are duplicates only if all eight match.
KEY_COLS = ["invoice", "stock_code", "description", "quantity",
            "invoice_date", "price", "customer_id", "country"]


def apply_r1(df):
    """R1: return a boolean mask, True for each repeat of an earlier identical row.

    Comparison is exact: case-sensitive, spaces matter, and None equals None.
    The first occurrence is kept.
    """
    return df.duplicated(subset=KEY_COLS, keep="first")


def r1_log_rows(df, mask, batch_id):
    """Build data_quality_issue rows for every removed duplicate."""
    removed = df.loc[mask]
    return pd.DataFrame({
        "batch_id": batch_id,
        "rule_id": "R1",
        "source_row": removed["source_row"].astype(int),
        "invoice": removed["invoice"],
        "stock_code": removed["stock_code"],
        "issue_detail": "Exact duplicate of an earlier row",
        "action": "removed",
    })