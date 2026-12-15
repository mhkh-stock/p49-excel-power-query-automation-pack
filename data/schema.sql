-- P49 schema: cleaned monthly sales + quarantine (SAMPLE).
-- Grain: one row per order line (order_id is the line key).
-- amount_pkr is signed: returns carry negative qty and amount, so
-- SUM(amount_pkr) is always net revenue. Views define totals once.

DROP VIEW IF EXISTS v_monthly;
DROP VIEW IF EXISTS v_category;
DROP VIEW IF EXISTS v_channel;
DROP TABLE IF EXISTS sales_clean;
DROP TABLE IF EXISTS quarantine;

CREATE TABLE sales_clean (
    order_id       TEXT    NOT NULL PRIMARY KEY,
    sale_date      TEXT    NOT NULL,  -- ISO date
    month          TEXT    NOT NULL,  -- YYYY-MM, = substr(sale_date,1,7)
    product        TEXT    NOT NULL,
    category       TEXT    NOT NULL,
    channel        TEXT    NOT NULL CHECK (channel IN ('In-store','WhatsApp','Online')),
    qty            INTEGER NOT NULL CHECK (qty <> 0),
    unit_price_pkr REAL    NOT NULL CHECK (unit_price_pkr > 0),
    amount_pkr     REAL    NOT NULL,
    is_return      INTEGER NOT NULL CHECK (is_return IN (0,1)),
    source_file    TEXT    NOT NULL,
    CHECK (month = substr(sale_date, 1, 7)),
    CHECK (is_return = (qty < 0)),
    CHECK (ABS(amount_pkr - qty * unit_price_pkr) < 0.01)
);

CREATE TABLE quarantine (
    order_id    TEXT,
    sale_date   TEXT,
    product     TEXT,
    category    TEXT,
    channel     TEXT,
    qty         TEXT,
    unit_price  TEXT,
    amount      TEXT,
    source_file TEXT NOT NULL,
    reason      TEXT NOT NULL
);

CREATE VIEW v_monthly AS
SELECT month,
       COUNT(*)                                   AS lines,
       SUM(is_return)                             AS return_lines,
       SUM(CASE WHEN qty > 0 THEN amount_pkr ELSE 0 END) AS gross_pkr,
       SUM(CASE WHEN qty < 0 THEN amount_pkr ELSE 0 END) AS returns_pkr,
       SUM(amount_pkr)                            AS net_pkr,
       SUM(qty)                                   AS units_net
FROM sales_clean
GROUP BY month;

CREATE VIEW v_category AS
SELECT category, COUNT(*) AS lines, SUM(qty) AS units_net,
       SUM(amount_pkr) AS net_pkr
FROM sales_clean
GROUP BY category;

CREATE VIEW v_channel AS
SELECT channel, COUNT(*) AS lines, SUM(qty) AS units_net,
       SUM(amount_pkr) AS net_pkr
FROM sales_clean
GROUP BY channel;
