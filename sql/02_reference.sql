CREATE TABLE IF NOT EXISTS ref_fx_rate (
  rate_date     DATE NOT NULL PRIMARY KEY,
  gbp_usd       DECIMAL(10,6) NOT NULL
);

CREATE TABLE IF NOT EXISTS fx_rate_daily (
  calendar_date     DATE NOT NULL PRIMARY KEY,
  rate_source_date  DATE NOT NULL,
  gbp_usd           DECIMAL(10,6) NOT NULL
);

CREATE TABLE IF NOT EXISTS ref_country_region (
  country_raw   VARCHAR(100) NOT NULL PRIMARY KEY,
  country_name  VARCHAR(100) NOT NULL,
  region        VARCHAR(50)  NOT NULL
);

CREATE TABLE IF NOT EXISTS ref_non_product_code (
  stock_code_key  VARCHAR(50) NOT NULL PRIMARY KEY,
  stock_code_raw  VARCHAR(50) NOT NULL,
  reason          VARCHAR(255),
  treatment       VARCHAR(50)
);