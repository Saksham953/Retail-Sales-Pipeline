"""Retail Sales API: reads the MySQL star schema built by the pipeline."""
from calendar import monthrange
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import FastAPI, HTTPException, Query
from sqlalchemy import text

from api import queries
from api.schemas import (CustomerSummary, DataQualityResponse, DqRuleRow,
                         HealthResponse, MonthlyKpiResponse, MonthlyKpiRow,
                         ProductRow, TopProductsResponse)
from pipeline.db import get_engine

MAX_LIMIT = 100
MONTH_PATTERN = r"^\d{4}-\d{2}$"
CENTS = Decimal("0.01")

app = FastAPI(
    title="Retail Sales API",
    version="1.0.0",
    description="Online Retail II sales, served from the MySQL star schema.",
)
engine = get_engine()


def parse_month(value, field="month"):
    """Return the first day of a YYYY-MM month. Raise 422 if it is not a real month."""
    try:
        return datetime.strptime(value, "%Y-%m").date().replace(day=1)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail=f"'{field}' must be a real month in YYYY-MM format, got '{value}'",
        )


def date_key(d):
    return d.year * 10000 + d.month * 100 + d.day


def month_bounds(first):
    """Return (first_day_key, last_day_key) for the month starting at `first`."""
    last = first.replace(day=monthrange(first.year, first.month)[1])
    return date_key(first), date_key(last)


def money(value):
    """Round once, at output, half-up to cents. None becomes 0.00."""
    if value is None:
        return Decimal("0.00")
    return Decimal(value).quantize(CENTS, rounding=ROUND_HALF_UP)


@app.get("/health", response_model=HealthResponse)
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(
            status_code=503,
            detail={"status": "error", "database": "unavailable"},
        )
    return HealthResponse(status="ok", database="ok")


@app.get("/customers/{customer_id}/summary", response_model=CustomerSummary)
def customer_summary(customer_id: int):
    with engine.connect() as conn:
        cust = queries.find_customer(conn, customer_id)
        # Placeholder 0 is the blank-ID cash-sale bucket, not a customer (R3).
        if cust is None or cust.is_placeholder:
            raise HTTPException(status_code=404,
                                detail=f"Customer {customer_id} not found")
        dates = queries.customer_dates(conn, cust.customer_key)
        spend = queries.customer_spend(conn, cust.customer_key)
        country = queries.customer_country(conn, cust.customer_key)

    return CustomerSummary(
        customer_id=customer_id,
        country=country.country_name if country else None,
        region=country.region if country else None,
        first_order_date=dates.first_ts.date() if dates.first_ts else None,
        last_order_date=dates.last_ts.date() if dates.last_ts else None,
        invoice_count=int(spend.invoices or 0),
        total_gbp=money(spend.total_gbp),
        total_usd=money(spend.total_usd),
    )


@app.get("/products/top", response_model=TopProductsResponse)
def top_products(
    month: str = Query(..., pattern=MONTH_PATTERN),
    limit: int = Query(10, ge=1, le=MAX_LIMIT),
):
    first = parse_month(month)
    start_key, end_key = month_bounds(first)
    with engine.connect() as conn:
        rows = queries.top_products(conn, start_key, end_key, limit)

    items = [
        ProductRow(
            stock_code=r.stock_code,
            description=r.description,
            units=int(r.units or 0),
            revenue_usd=money(r.revenue_usd),
        )
        for r in rows
    ]
    return TopProductsResponse(month=first.strftime("%Y-%m"), limit=limit, items=items)


@app.get("/kpis/monthly", response_model=MonthlyKpiResponse)
def monthly_kpis(
    start: str = Query(..., pattern=MONTH_PATTERN),
    end: str = Query(..., pattern=MONTH_PATTERN),
    region: str | None = Query(None, max_length=50),
):
    first = parse_month(start, "start")
    last_first = parse_month(end, "end")
    if first > last_first:
        raise HTTPException(status_code=422,
                            detail="'start' must not be after 'end'")

    start_key, _ = month_bounds(first)
    _, end_key = month_bounds(last_first)
    region = (region or "").strip() or None

    with engine.connect() as conn:
        rows = queries.monthly_kpis(conn, start_key, end_key, region)

    months = [
        MonthlyKpiRow(
            month=r.month,
            invoices=int(r.invoices),
            units=int(r.units or 0),
            revenue_gbp=money(r.revenue_gbp),
            revenue_usd=money(r.revenue_usd),
        )
        for r in rows
    ]
    return MonthlyKpiResponse(
        start=first.strftime("%Y-%m"),
        end=last_first.strftime("%Y-%m"),
        region=region,
        months=months,
    )


@app.get("/data-quality/summary", response_model=DataQualityResponse)
def data_quality_summary():
    with engine.connect() as conn:
        rows = queries.dq_summary(conn)

    by_rule = [DqRuleRow(rule_id=r.rule_id, action=r.action, issues=int(r.issues))
               for r in rows]
    return DataQualityResponse(
        total_issues=sum(r.issues for r in by_rule),
        by_rule=by_rule,
    )