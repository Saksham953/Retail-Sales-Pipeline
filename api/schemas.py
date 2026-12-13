"""Response models. Money fields are Decimal, so JSON returns exact strings such as "1234.56"."""
from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    database: str


class CustomerSummary(BaseModel):
    customer_id: int
    country: str | None
    region: str | None
    first_order_date: date | None
    last_order_date: date | None
    invoice_count: int
    total_gbp: Decimal
    total_usd: Decimal


class ProductRow(BaseModel):
    stock_code: str
    description: str | None
    units: int
    revenue_usd: Decimal


class TopProductsResponse(BaseModel):
    month: str
    limit: int
    items: list[ProductRow]


class MonthlyKpiRow(BaseModel):
    month: str
    invoices: int
    units: int
    revenue_gbp: Decimal
    revenue_usd: Decimal


class MonthlyKpiResponse(BaseModel):
    start: str
    end: str
    region: str | None
    months: list[MonthlyKpiRow]


class DqRuleRow(BaseModel):
    rule_id: str
    action: str
    issues: int


class DataQualityResponse(BaseModel):
    total_issues: int
    by_rule: list[DqRuleRow]