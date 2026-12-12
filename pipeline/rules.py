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
    """R2: classify each line. Nothing is removed here, only flagged."""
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


# ---------- R3: customer IDs ----------

PLACEHOLDER_CUSTOMER = 0


def apply_r3(df):
    """R3: return (normalised customer_id, is_blank).

    Blank IDs map to the placeholder. Float text such as '13085.0' becomes 13085.
    Any other format raises an error rather than being guessed.
    """
    raw = df["customer_id"]
    is_blank = raw.isna() | (raw.fillna("").str.strip() == "")
    float_text = raw.fillna("").str.fullmatch(r"\d+\.0")
    unexpected = ~is_blank & ~float_text
    if unexpected.any():
        bad = raw[unexpected].unique()[:5].tolist()
        raise ValueError(f"Unexpected customer_id formats: {bad}")

    out = pd.Series(PLACEHOLDER_CUSTOMER, index=df.index, dtype="int64")
    out[float_text] = (
        raw[float_text].str.replace(r"\.0$", "", regex=True).astype("int64")
    )
    return out, is_blank


# ---------- R4: non-product codes ----------

def apply_r4(df, non_product_keys):
    """R4: True for lines whose stock code is a non-product code.

    Matching ignores case and surrounding spaces, so 'm' matches 'M'.
    Lines are flagged, not removed.
    """
    key = df["stock_code"].fillna("").str.strip().str.upper()
    return key.isin(non_product_keys)


def r4_log_rows(df, flags, batch_id):
    sub = df.loc[flags]
    return pd.DataFrame({
        "batch_id": batch_id,
        "rule_id": "R4",
        "source_row": sub["source_row"].astype(int),
        "invoice": sub["invoice"],
        "stock_code": sub["stock_code"],
        "issue_detail": "Non-product code (postage, fee or adjustment), excluded from product revenue",
        "action": "flagged",
    })


# ---------- R5: odd prices ----------

def apply_r5(df):
    """R5: flag zero prices (kept, zero revenue) and reject negative prices."""
    price = pd.to_numeric(df["price"], errors="raise")
    flags = pd.DataFrame(index=df.index)
    flags["is_zero_price"] = price == 0
    flags["is_negative_price"] = price < 0
    return flags


def r5_log_rows(df, flags, batch_id):
    """Zero-price lines are logged with a sub-type; negative-price lines are rejected."""
    rows = []

    zero = df.loc[flags["is_zero_price"]]
    qty = pd.to_numeric(zero["quantity"], errors="raise")
    detail = qty.map(lambda q: (
        "Zero price, negative quantity (stock write-off), revenue 0"
        if q < 0 else
        "Zero price, positive quantity (free sample), revenue 0"
    ))
    rows.append(pd.DataFrame({
        "batch_id": batch_id,
        "rule_id": "R5",
        "source_row": zero["source_row"].astype(int),
        "invoice": zero["invoice"],
        "stock_code": zero["stock_code"],
        "issue_detail": detail,
        "action": "flagged",
    }))

    neg = df.loc[flags["is_negative_price"]]
    rows.append(pd.DataFrame({
        "batch_id": batch_id,
        "rule_id": "R5",
        "source_row": neg["source_row"].astype(int),
        "invoice": neg["invoice"],
        "stock_code": neg["stock_code"],
        "issue_detail": "Negative price (bad-debt adjustment), rejected as a data error",
        "action": "rejected",
    }))
    return pd.concat(rows, ignore_index=True)

# ---------- R6: line totals ----------

from decimal import Decimal, ROUND_HALF_UP

CENTS = Decimal("0.01")


def apply_r6(df):
    """R6: exact line total, quantity x price, as Decimal.

    No rounding happens here. Floats are never used, because
    0.1 + 0.2 style errors would change the totals.
    """
    totals = [Decimal(q) * Decimal(p) for q, p in zip(df["quantity"], df["price"])]
    return pd.Series(totals, index=df.index, dtype=object)


def money(value):
    """Round to 2 decimal places. Call this only on final output, never mid-calculation."""
    return value.quantize(CENTS, rounding=ROUND_HALF_UP)

# ---------- R7: convert to USD ----------

def apply_r7_lookup(df, fx_daily):
    """R7: find the GBP/USD rate for each line's invoice date.

    fx_daily is indexed by calendar_date (datetime.date) and has columns
    gbp_usd (Decimal) and rate_source_date (date). It is already forward-filled,
    so a weekend date finds the most recent earlier rate, never a later one.
    Returns rate, rate_source_date and has_rate for each line.
    """
    day = pd.to_datetime(df["invoice_date"], format="%Y-%m-%d %H:%M:%S").dt.date
    out = pd.DataFrame(index=df.index)
    out["rate"] = day.map(fx_daily["gbp_usd"])
    out["rate_source_date"] = day.map(fx_daily["rate_source_date"])
    out["has_rate"] = out["rate"].notna()
    return out


def apply_r7_usd(gbp_totals, lookup):
    """Convert GBP line totals to USD using the looked-up rate.

    Returns Decimal USD values, or None where no rate exists. No rounding here.
    """
    return pd.Series(
        [g * r if ok else None
         for g, r, ok in zip(gbp_totals, lookup["rate"], lookup["has_rate"])],
        index=gbp_totals.index, dtype=object,
    )


def r7_log_rows(df, lookup, batch_id):
    """Log only lines with no rate. Expected count is 0 for this dataset."""
    sub = df.loc[~lookup["has_rate"]]
    return pd.DataFrame({
        "batch_id": batch_id,
        "rule_id": "R7",
        "source_row": sub["source_row"].astype(int),
        "invoice": sub["invoice"],
        "stock_code": sub["stock_code"],
        "issue_detail": "No GBP/USD rate on or before the invoice date, excluded from USD",
        "action": "rejected",
    })

# ---------- R8: country and region ----------

def apply_r8(df, country_map):
    """R8: map Country to country_name and region.

    country_map is indexed by country_raw, with columns country_name and region.
    Values that map to 'Unknown' are kept as Unknown. Any value with no mapping
    raises an error rather than being guessed or left as NULL.
    """
    unmapped = ~df["country"].isin(country_map.index)
    if unmapped.any():
        bad = df.loc[unmapped, "country"].unique()[:5].tolist()
        raise ValueError(f"Countries with no mapping: {bad}")

    name = df["country"].map(country_map["country_name"])
    region = df["country"].map(country_map["region"])
    is_unknown = name.eq("Unknown")
    return name, region, is_unknown