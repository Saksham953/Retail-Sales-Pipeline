import pandas as pd

# The eight source fields. Two rows are duplicates only if all eight match.
KEY_COLS = ["invoice", "stock_code", "description", "quantity",
            "invoice_date", "price", "customer_id", "country"]


# ---------- R1: duplicates ----------

def apply_r1(df):
    """R1: True for each repeat of an earlier identical row. First occurrence is kept."""
    return df.duplicated(subset=KEY_COLS, keep="first")


def r1_log_rows(df, mask, batch_id):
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


# ---------- R2: cancellations and write-offs ----------

def apply_r2(df):
    """R2: classify each line. Nothing is removed here, only flagged.

    Returns boolean flags aligned to df's index.
    """
    qty = pd.to_numeric(df["quantity"], errors="raise")
    is_cancel_inv = df["invoice"].fillna("").str.startswith("C")

    flags = pd.DataFrame(index=df.index)
    flags["is_cancellation"] = is_cancel_inv
    flags["is_write_off"] = ~is_cancel_inv & (qty < 0)
    flags["cancel_sign_anomaly"] = is_cancel_inv & (qty > 0)
    return flags


def r2_log_rows(df, flags, batch_id):
    """One data_quality_issue row per flagged line."""
    rows = []
    for flag, detail in [
        ("is_cancellation", "Cancellation invoice (C prefix)"),
        ("is_write_off", "Negative quantity on a normal invoice (stock write-off)"),
        ("cancel_sign_anomaly", "Cancellation invoice with positive quantity"),
    ]:
        sub = df.loc[flags[flag]]
        rows.append(pd.DataFrame({
            "batch_id": batch_id,
            "rule_id": "R2",
            "source_row": sub["source_row"].astype(int),
            "invoice": sub["invoice"],
            "stock_code": sub["stock_code"],
            "issue_detail": detail,
            "action": "flagged",
        }))
    return pd.concat(rows, ignore_index=True)