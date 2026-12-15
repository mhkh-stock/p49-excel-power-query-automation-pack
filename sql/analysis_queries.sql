-- P49 analysis queries (SQLite). All read the views/tables in
-- data/schema.sql so totals are defined once. Run against
-- data/processed/sales.db (built by src/build_db.py).

-- 1. Headline KPIs: net/gross/returns revenue, lines, average line.
SELECT COUNT(*) AS lines,
       SUM(is_return) AS return_lines,
       ROUND(SUM(CASE WHEN qty > 0 THEN amount_pkr ELSE 0 END), 2) AS gross_pkr,
       ROUND(SUM(CASE WHEN qty < 0 THEN amount_pkr ELSE 0 END), 2) AS returns_pkr,
       ROUND(SUM(amount_pkr), 2) AS net_pkr,
       ROUND(AVG(CASE WHEN qty > 0 THEN amount_pkr END), 2) AS avg_sale_line_pkr
FROM sales_clean;

-- 2. Monthly trend with month-on-month net change %.
SELECT month, lines, return_lines, gross_pkr, returns_pkr, net_pkr,
       ROUND(100.0 * (net_pkr - LAG(net_pkr) OVER (ORDER BY month))
             / LAG(net_pkr) OVER (ORDER BY month), 2) AS net_mom_pct
FROM v_monthly
ORDER BY month;

-- 3. Category mix with share of net revenue.
SELECT category, lines, units_net, net_pkr,
       ROUND(100.0 * net_pkr / SUM(net_pkr) OVER (), 2) AS share_pct
FROM v_category
ORDER BY net_pkr DESC;

-- 4. Channel mix with share of net revenue.
SELECT channel, lines, units_net, net_pkr,
       ROUND(100.0 * net_pkr / SUM(net_pkr) OVER (), 2) AS share_pct
FROM v_channel
ORDER BY net_pkr DESC;

-- 5. Top 10 products by net revenue.
SELECT product, category, COUNT(*) AS lines, SUM(qty) AS units_net,
       ROUND(SUM(amount_pkr), 2) AS net_pkr
FROM sales_clean
GROUP BY product, category
ORDER BY net_pkr DESC
LIMIT 10;

-- 6. Returns rate by category (return lines / all lines, value share).
SELECT category, COUNT(*) AS lines, SUM(is_return) AS return_lines,
       ROUND(100.0 * SUM(is_return) / COUNT(*), 2) AS return_line_pct,
       ROUND(SUM(CASE WHEN qty < 0 THEN amount_pkr ELSE 0 END), 2) AS returns_pkr
FROM sales_clean
GROUP BY category
ORDER BY return_line_pct DESC;

-- 7. Data-quality ledger: quarantine reasons.
SELECT reason, COUNT(*) AS rows_quarantined
FROM quarantine
GROUP BY reason
ORDER BY rows_quarantined DESC, reason;

-- 8. Reconciliation: monthly nets must sum to the headline net.
SELECT ROUND(SUM(net_pkr), 2) AS monthly_net_sum,
       (SELECT ROUND(SUM(amount_pkr), 2) FROM sales_clean) AS headline_net,
       ROUND(SUM(net_pkr) - (SELECT SUM(amount_pkr) FROM sales_clean), 2) AS difference
FROM v_monthly;
