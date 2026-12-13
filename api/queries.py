"""SQL used by the API. All grouping and summing happens in MySQL, never in Python."""
from sqlalchemy import text

# Headline revenue definition. Keep this identical to RESULTS.md and ASSUMPTIONS.md.
# Excludes non-product codes (R4) and cancellation-invoice lines with positive
# quantity (R2 anomaly). Cancellations and write-offs stay in, as negative amounts.
NET_PRODUCT = "f.is_non_product = 0 AND f.cancel_sign_anomaly = 0"


def find_customer(conn, customer_id):
    return conn.execute(
        text("SELECT customer_key, is_placeholder FROM dim_customer "
             "WHERE customer_id = :cid"),
        {"cid": customer_id},
    ).one_or_none()


def customer_dates(conn, customer_key):
    # All lines count for order dates: the order happened even if later reversed.
    return conn.execute(
        text("SELECT MIN(f.invoice_ts) AS first_ts, MAX(f.invoice_ts) AS last_ts "
             "FROM fact_invoice_line f WHERE f.customer_key = :k"),
        {"k": customer_key},
    ).one()


def customer_spend(conn, customer_key):
    return conn.execute(
        text("SELECT COUNT(DISTINCT f.invoice) AS invoices, "
             "SUM(f.gross_gbp) AS total_gbp, SUM(f.gross_usd) AS total_usd "
             "FROM fact_invoice_line f "
             f"WHERE f.customer_key = :k AND {NET_PRODUCT}"),
        {"k": customer_key},
    ).one()


def customer_country(conn, customer_key):
    # A customer usually has one country. If not, report the one with most lines.
    return conn.execute(
        text("SELECT c.country_name, c.region, COUNT(*) AS line_count "
             "FROM fact_invoice_line f "
             "JOIN dim_country c ON c.country_key = f.country_key "
             "WHERE f.customer_key = :k "
             "GROUP BY c.country_name, c.region "
             "ORDER BY line_count DESC, c.country_name LIMIT 1"),
        {"k": customer_key},
    ).one_or_none()


def top_products(conn, start_key, end_key, limit):
    # date_key is an integer range, so the idx_fact_date index can be used.
    return conn.execute(
        text("SELECT p.stock_code_raw AS stock_code, p.description, "
             "SUM(f.quantity) AS units, SUM(f.gross_usd) AS revenue_usd "
             "FROM fact_invoice_line f "
             "JOIN dim_product p ON p.product_key = f.product_key "
             f"WHERE f.date_key BETWEEN :start AND :end AND {NET_PRODUCT} "
             "GROUP BY f.product_key, p.stock_code_raw, p.description "
             "ORDER BY revenue_usd DESC, p.stock_code_raw "
             "LIMIT :limit"),
        {"start": start_key, "end": end_key, "limit": limit},
    ).all()


def monthly_kpis(conn, start_key, end_key, region=None):
    # region_sql is a fixed string. The user's region value is always a bound parameter.
    region_sql = "AND c.region = :region " if region else ""
    params = {"start": start_key, "end": end_key}
    if region:
        params["region"] = region
    return conn.execute(
        text("SELECT d.month_label AS month, COUNT(DISTINCT f.invoice) AS invoices, "
             "SUM(f.quantity) AS units, SUM(f.gross_gbp) AS revenue_gbp, "
             "SUM(f.gross_usd) AS revenue_usd "
             "FROM fact_invoice_line f "
             "JOIN dim_date d ON d.date_key = f.date_key "
             "JOIN dim_country c ON c.country_key = f.country_key "
             f"WHERE f.date_key BETWEEN :start AND :end AND {NET_PRODUCT} "
             f"{region_sql}"
             "GROUP BY d.month_label ORDER BY d.month_label"),
        params,
    ).all()


def dq_summary(conn):
    return conn.execute(
        text("SELECT rule_id, action, COUNT(*) AS issues "
             "FROM data_quality_issue "
             "GROUP BY rule_id, action ORDER BY rule_id, action"),
    ).all()