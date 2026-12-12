import pandas as pd
import pytest 
from pipeline.rules import apply_r2, apply_r3, PLACEHOLDER_CUSTOMER
from pipeline.rules import apply_r2, apply_r3, apply_r4, PLACEHOLDER_CUSTOMER
from pipeline.rules import apply_r2, apply_r3, apply_r4, apply_r5, PLACEHOLDER_CUSTOMER
from pipeline.rules import (apply_r2, apply_r3, apply_r4, apply_r5, apply_r6,
                            money, PLACEHOLDER_CUSTOMER)

def test_r2_separates_cancellations_write_offs_and_anomalies():
    df = pd.DataFrame({
        "invoice": ["C100", "536365", "C101", "536366"],
        "quantity": ["-2", "-5", "3", "4"],
    })
    f = apply_r2(df)
    assert f["is_cancellation"].tolist() == [True, False, True, False]
    assert f["is_write_off"].tolist() == [False, True, False, False]
    assert f["cancel_sign_anomaly"].tolist() == [False, False, True, False]


def test_r2_never_flags_a_positive_normal_sale():
    df = pd.DataFrame({"invoice": ["536367"], "quantity": ["6"]})
    f = apply_r2(df)
    assert not f.any(axis=None)

    from pipeline.rules import apply_r3, PLACEHOLDER_CUSTOMER


def test_r3_maps_blanks_to_placeholder_and_strips_float_suffix():
    df = pd.DataFrame({"customer_id": ["13085.0", None, "12583.0"]})
    cust, is_blank = apply_r3(df)
    assert cust.tolist() == [13085, PLACEHOLDER_CUSTOMER, 12583]
    assert is_blank.tolist() == [False, True, False]


def test_r3_rejects_unexpected_formats():
    df = pd.DataFrame({"customer_id": ["ABC"]})
    with pytest.raises(ValueError):
        apply_r3(df)

def test_r4_matches_codes_case_insensitively_and_ignores_spaces():
    df = pd.DataFrame({"stock_code": ["POST", "post", "M", "m", " DOT ", "84029E", None]})
    flags = apply_r4(df, {"POST", "M", "DOT"})
    assert flags.tolist() == [True, True, True, True, True, False, False]

def test_r5_flags_zero_and_rejects_negative_prices():
    df = pd.DataFrame({"price": ["1.25", "0", "-3.5", "2.00", "0.00"]})
    f = apply_r5(df)
    assert f["is_zero_price"].tolist() == [False, True, False, False, True]
    assert f["is_negative_price"].tolist() == [False, False, True, False, False]

from decimal import Decimal


def test_r6_uses_exact_decimal_not_float():
    # 3 x 0.1 is 0.30000000000000004 in float arithmetic; Decimal keeps 0.3.
    df = pd.DataFrame({"quantity": ["3", "-2"], "price": ["0.1", "1.25"]})
    totals = apply_r6(df)
    assert totals.tolist() == [Decimal("0.3"), Decimal("-2.50")]


def test_r6_rounds_half_up_only_when_asked():
    assert money(Decimal("0.125")) == Decimal("0.13")
    assert money(Decimal("-0.125")) == Decimal("-0.13")