CREATE TABLE IF NOT EXISTS dim_customer (
  customer_key   INT AUTO_INCREMENT PRIMARY KEY,
  customer_id    INT NOT NULL UNIQUE,
  is_placeholder BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS dim_product (
  product_key    INT AUTO_INCREMENT PRIMARY KEY,
  stock_code_key VARCHAR(50) NOT NULL UNIQUE,
  stock_code_raw VARCHAR(50) NOT NULL,
  description    VARCHAR(255),
  is_non_product BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS dim_country (
  country_key   INT AUTO_INCREMENT PRIMARY KEY,
  country_raw   VARCHAR(100) NOT NULL UNIQUE,
  country_name  VARCHAR(100) NOT NULL,
  region        VARCHAR(50)  NOT NULL,
  is_unknown    BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS dim_date (
  date_key     INT PRIMARY KEY,
  full_date    DATE NOT NULL UNIQUE,
  year_num     SMALLINT NOT NULL,
  month_num    TINYINT NOT NULL,
  month_label  CHAR(7) NOT NULL,
  INDEX idx_dim_date_month (month_label)
);

CREATE TABLE IF NOT EXISTS fact_invoice_line (
  line_key             BIGINT AUTO_INCREMENT PRIMARY KEY,
  batch_id             VARCHAR(32) NOT NULL,
  source_row           INT NOT NULL,
  invoice              VARCHAR(20) NOT NULL,
  customer_key         INT NOT NULL,
  product_key          INT NOT NULL,
  country_key          INT NOT NULL,
  date_key             INT NOT NULL,
  invoice_ts           DATETIME NOT NULL,
  quantity             INT NOT NULL,
  unit_price_gbp       DECIMAL(12,4) NOT NULL,
  gross_gbp            DECIMAL(14,4) NOT NULL,
  gbp_usd_rate         DECIMAL(10,6) NOT NULL,
  rate_source_date     DATE NOT NULL,
  gross_usd            DECIMAL(16,6) NOT NULL,
  is_cancellation      BOOLEAN NOT NULL,
  is_write_off         BOOLEAN NOT NULL,
  cancel_sign_anomaly  BOOLEAN NOT NULL,
  is_zero_price        BOOLEAN NOT NULL,
  is_non_product       BOOLEAN NOT NULL,
  CONSTRAINT fk_fact_customer FOREIGN KEY (customer_key) REFERENCES dim_customer (customer_key),
  CONSTRAINT fk_fact_product  FOREIGN KEY (product_key)  REFERENCES dim_product (product_key),
  CONSTRAINT fk_fact_country  FOREIGN KEY (country_key)  REFERENCES dim_country (country_key),
  CONSTRAINT fk_fact_date     FOREIGN KEY (date_key)     REFERENCES dim_date (date_key),
  INDEX idx_fact_date (date_key),
  INDEX idx_fact_customer (customer_key),
  INDEX idx_fact_product_date (product_key, date_key),
  INDEX idx_fact_country (country_key),
  INDEX idx_fact_invoice (invoice)
);