import pandas as pd
import pytest 
from pipeline.rules import apply_r2, apply_r3, PLACEHOLDER_CUSTOMER
from pipeline.rules import apply_r2, apply_r3, apply_r4, PLACEHOLDER_CUSTOMER
from pipeline.rules import apply_r2, apply_r3, apply_r4, apply_r5, PLACEHOLDER_CUSTOMER
from pipeline.rules import (apply_r2, apply_r3, apply_r4, apply_r5, apply_r6,
                            money, PLACEHOLDER_CUSTOMER)
from datetime import date
from decimal import Decimal
from pipeline.rules import (apply_r2, apply_r3, apply_r4, apply_r5, apply_r6,
                            apply_r7_lookup, apply_r7_usd, money, PLACEHOLDER_CUSTOMER)
from pipeline.rules import (apply_r2, apply_r3, apply_r4, apply_r5, apply_r6,
                            apply_r7_lookup, apply_r7_usd, apply_r8,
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

def _fx():
    return pd.DataFrame(
        {
            "gbp_usd": [Decimal("1.5620"), Decimal("1.5620"), Decimal("1.5620"), Decimal("1.5675")],
            "rate_source_date": [date(2010, 12, 3)] * 3 + [date(2010, 12, 6)],
        },
        index=[date(2010, 12, 3), date(2010, 12, 4), date(2010, 12, 5), date(2010, 12, 6)],
    )


def test_r7_weekend_uses_most_recent_earlier_rate():
    df = pd.DataFrame({"invoice_date": ["2010-12-04 10:00:00"]})
    look = apply_r7_lookup(df, _fx())
    assert look["rate"].iloc[0] == Decimal("1.5620")
    assert look["rate_source_date"].iloc[0] == date(2010, 12, 3)


def test_r7_flags_dates_with_no_rate_instead_of_using_a_later_one():
    df = pd.DataFrame({"invoice_date": ["2010-12-02 10:00:00"]})
    look = apply_r7_lookup(df, _fx())
    assert look["has_rate"].tolist() == [False]


def test_r7_usd_is_exact_decimal():
    gbp = pd.Series([Decimal("10.00")], dtype=object)
    look = pd.DataFrame({"rate": [Decimal("1.5620")], "has_rate": [True]})
    usd = apply_r7_usd(gbp, look)
    assert usd.iloc[0] == Decimal("15.6200")

def test_r8_keeps_unknown_countries_as_unknown_and_rejects_unmapped():
    cmap = pd.DataFrame(
        {"country_name": ["France", "Unknown"], "region": ["Western Europe", "Unknown"]},
        index=pd.Index(["France", "Unspecified"], name="country_raw"),
    )
    df = pd.DataFrame({"country": ["France", "Unspecified"]})
    name, region, is_unknown = apply_r8(df, cmap)
    assert name.tolist() == ["France", "Unknown"]
    assert is_unknown.tolist() == [False, True]

    with pytest.raises(ValueError):
        apply_r8(pd.DataFrame({"country": ["Atlantis"]}), cmap)