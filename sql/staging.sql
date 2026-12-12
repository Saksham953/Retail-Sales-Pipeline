CREATE TABLE IF NOT EXISTS stg_retail_raw (
  stg_id       BIGINT AUTO_INCREMENT PRIMARY KEY,
  batch_id     VARCHAR(32)  NOT NULL,
  source_sheet VARCHAR(32)  NOT NULL,
  source_row   INT          NOT NULL,
  invoice      VARCHAR(50),
  stock_code   VARCHAR(50),
  description  TEXT,
  quantity     VARCHAR(50),
  invoice_date VARCHAR(50),
  price        VARCHAR(50),
  customer_id  VARCHAR(50),
  country      VARCHAR(100),
  loaded_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);