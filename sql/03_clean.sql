CREATE TABLE IF NOT EXISTS data_quality_issue (
  issue_id      BIGINT AUTO_INCREMENT PRIMARY KEY,
  batch_id      VARCHAR(32)  NOT NULL,
  rule_id       VARCHAR(10)  NOT NULL,
  source_row    INT          NOT NULL,
  invoice       VARCHAR(50),
  stock_code    VARCHAR(50),
  issue_detail  VARCHAR(500),
  action        VARCHAR(20)  NOT NULL,
  logged_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_dqi_rule (rule_id)
);