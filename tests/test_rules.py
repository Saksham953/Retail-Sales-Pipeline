import pandas as pd
from pipeline.rules import apply_r2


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