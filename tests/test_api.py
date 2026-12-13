from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from api.main import app, engine, parse_month

client = TestClient(app)


# ---------- No database needed: validation happens before any query ----------

def test_parse_month_returns_first_day():
    assert parse_month("2010-12") == date(2010, 12, 1)


def test_parse_month_rejects_impossible_month():
    with pytest.raises(Exception) as exc:
        parse_month("2011-13")
    assert exc.value.status_code == 422


def test_bad_month_format_returns_422():
    r = client.get("/products/top", params={"month": "2011/03"})
    assert r.status_code == 422


def test_impossible_month_returns_422():
    r = client.get("/products/top", params={"month": "2011-13"})
    assert r.status_code == 422


def test_limit_above_cap_returns_422():
    r = client.get("/products/top", params={"month": "2011-03", "limit": 500})
    assert r.status_code == 422


def test_kpis_start_after_end_returns_422():
    r = client.get("/kpis/monthly", params={"start": "2011-03", "end": "2010-01"})
    assert r.status_code == 422


# ---------- Needs the MySQL container running and the pipeline loaded ----------

def test_health_reports_database_ok():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


def test_unknown_customer_returns_404():
    r = client.get("/customers/999999999/summary")
    assert r.status_code == 404


def test_placeholder_customer_returns_404():
    r = client.get("/customers/0/summary")
    assert r.status_code == 404


def test_real_customer_returns_summary():
    with engine.connect() as conn:
        cid = conn.execute(text(
            "SELECT customer_id FROM dim_customer WHERE is_placeholder = 0 LIMIT 1"
        )).scalar()
    r = client.get(f"/customers/{cid}/summary")
    assert r.status_code == 200
    body = r.json()
    assert body["customer_id"] == cid
    assert body["invoice_count"] >= 1
    