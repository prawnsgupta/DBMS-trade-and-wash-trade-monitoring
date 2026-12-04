-- ===================================================================================
-- Sentinel – SQL query set for the lab test (PostgreSQL).
-- Run all:      powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 psql   then   \i sql/queries.sql
-- Or one by one on the SQL page of the app (http://localhost:3000/sql).
-- Every data change below is inside a transaction that is rolled back, so this file never alters data.
-- ===================================================================================
\pset pager off
\echo '== Q1  DDL check: tables in the schema'
SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY 1;

\echo '== Q2  Simple selection and ordering: active accounts'
SELECT account_id, trader_name, entity_group FROM accounts WHERE status = 'Active' ORDER BY trader_name;

\echo '== Q3  Pattern matching (LIKE) and IN'
SELECT trader_name, entity_group FROM accounts WHERE trader_name LIKE 'North%' OR entity_group IN ('ATLAS', 'CEDAR');

\echo '== Q4  Aggregates with GROUP BY and HAVING: instruments with more than 100 shares executed'
SELECT symbol, count(*) AS executions, SUM(quantity) AS total_qty, ROUND(AVG(price), 2) AS avg_price
FROM executions GROUP BY symbol HAVING SUM(quantity) > 100 ORDER BY total_qty DESC;

\echo '== Q5  INNER JOIN (three tables): executions with buyer and seller names'
SELECT e.execution_id, e.symbol, b.trader_name AS buyer, s.trader_name AS seller, e.quantity, e.price
FROM executions e
JOIN accounts b ON b.account_id = e.buy_account_id
JOIN accounts s ON s.account_id = e.sell_account_id
ORDER BY e.execution_id;

\echo '== Q6  LEFT OUTER JOIN: every account and its number of orders (including zero)'
SELECT a.trader_name, count(o.order_id) AS orders
FROM accounts a LEFT JOIN orders o ON o.account_id = a.account_id
GROUP BY a.trader_name ORDER BY orders DESC;

\echo '== Q7  SELF JOIN: pairs of accounts that share an entity group (declared links)'
SELECT a1.trader_name AS account_1, a2.trader_name AS account_2, a1.entity_group
FROM accounts a1 JOIN accounts a2 ON a1.entity_group = a2.entity_group AND a1.account_id < a2.account_id;

\echo '== Q8  Nested subquery: accounts that have never traded'
SELECT trader_name FROM accounts
WHERE account_id NOT IN (SELECT buy_account_id FROM executions UNION SELECT sell_account_id FROM executions);

\echo '== Q9  Correlated subquery: each account''s largest order'
SELECT o.account_id, o.order_id, o.symbol, o.quantity FROM orders o
WHERE o.quantity = (SELECT MAX(o2.quantity) FROM orders o2 WHERE o2.account_id = o.account_id)
ORDER BY o.account_id;

\echo '== Q10 EXISTS: accounts with at least one OPEN alert'
SELECT a.trader_name FROM accounts a
WHERE EXISTS (SELECT 1 FROM trade_alerts t WHERE t.status = 'OPEN' AND a.account_id IN (t.primary_account_id, t.related_account_id));

\echo '== Q11 Set operations: accounts that bought AND sold (INTERSECT), and only bought (EXCEPT)'
SELECT buy_account_id AS account_id FROM executions INTERSECT SELECT sell_account_id FROM executions ORDER BY 1;
SELECT buy_account_id AS account_id FROM executions EXCEPT SELECT sell_account_id FROM executions ORDER BY 1;

\echo '== Q12 CASE expression: classify alerts by severity'
SELECT alert_id, rule_code, metric_value, threshold_value,
  CASE WHEN metric_value >= 2 * threshold_value THEN 'HIGH'
       WHEN metric_value >= threshold_value THEN 'MEDIUM' ELSE 'LOW' END AS severity
FROM trade_alerts ORDER BY alert_id;

\echo '== Q13 Views: open alerts and per-account risk'
SELECT * FROM v_open_alerts ORDER BY alert_id;
SELECT trader_name, status, alerts, open_alerts, active_restrictions, traded_qty FROM v_account_risk ORDER BY alerts DESC, traded_qty DESC;

\echo '== Q14 Window functions: running and rolling volume per instrument (the WASH_CYCLE idea)'
SELECT execution_id, symbol, executed_at, quantity,
  SUM(quantity) OVER (PARTITION BY symbol ORDER BY executed_at) AS running_qty,
  SUM(quantity) OVER (PARTITION BY symbol ORDER BY executed_at RANGE BETWEEN interval '90 seconds' PRECEDING AND CURRENT ROW) AS rolling_90s,
  RANK() OVER (PARTITION BY symbol ORDER BY quantity DESC) AS size_rank,
  LAG(sell_account_id) OVER (PARTITION BY symbol ORDER BY executed_at) AS prior_seller
FROM executions ORDER BY symbol, executed_at;

\echo '== Q15 Recursive CTE: wash rings found by graph search in the last 7 days'
SELECT s.symbol, f.members, f.hops, f.ring_volume, ROUND(f.max_net_ratio, 3) AS max_net_ratio, f.cross_group
FROM instruments s CROSS JOIN LATERAL find_wash_rings(s.symbol, clock_timestamp() - interval '7 days', clock_timestamp()) f;

\echo '== Q16 Trigger demo + transaction: a self-trade raises an alert, then everything is rolled back'
BEGIN;
WITH acct AS (SELECT account_id FROM accounts WHERE trader_name = 'Meridian Markets'),
buy AS (INSERT INTO orders(account_id, symbol, side, price, quantity, status)
        SELECT account_id, 'MSFT', 'BUY', 415.30, 20, 'FILLED' FROM acct RETURNING order_id, account_id),
sell AS (INSERT INTO orders(account_id, symbol, side, price, quantity, status)
         SELECT account_id, 'MSFT', 'SELL', 415.30, 20, 'FILLED' FROM acct RETURNING order_id)
INSERT INTO executions(symbol, buy_order_id, sell_order_id, buy_account_id, sell_account_id, price, quantity)
SELECT 'MSFT', buy.order_id, sell.order_id, buy.account_id, buy.account_id, 415.30, 20 FROM buy, sell;
SELECT alert_id, rule_code, primary_account_id FROM trade_alerts ORDER BY alert_id DESC LIMIT 1;
SELECT trader_name, status FROM accounts WHERE trader_name = 'Meridian Markets';
ROLLBACK;

\echo '== Q17 Constraint and trigger errors (each expected to FAIL; a savepoint keeps the transaction usable)'
\set ON_ERROR_STOP off
BEGIN;
SAVEPOINT s1;
INSERT INTO orders(account_id, symbol, side, price, quantity) VALUES (1, 'NVDA', 'HOLD', 10, 1);   -- CHECK constraint on side
ROLLBACK TO SAVEPOINT s1;
INSERT INTO orders(account_id, symbol, side, price, quantity)
SELECT account_id, 'NVDA', 'BUY', 134.21, 10 FROM accounts WHERE trader_name = 'Legacy Restricted';  -- order guard trigger
ROLLBACK TO SAVEPOINT s1;
UPDATE executions SET quantity = quantity WHERE execution_id = (SELECT min(execution_id) FROM executions);  -- immutable audit trigger
ROLLBACK TO SAVEPOINT s1;
INSERT INTO orders(account_id, symbol, side, price, quantity) VALUES (999, 'NVDA', 'BUY', 10, 1);  -- unknown account
ROLLBACK;
\set ON_ERROR_STOP on

\echo '== Q18 DCL: privileges of the analyst and compliance roles'
SELECT grantee, table_name, string_agg(privilege_type, ', ' ORDER BY privilege_type) AS privileges
FROM information_schema.role_table_grants
WHERE grantee IN ('surveillance_analyst', 'compliance_officer') AND table_name IN ('trade_alerts', 'executions', 'accounts')
GROUP BY grantee, table_name ORDER BY grantee, table_name;

\echo '== Q19 Index use: query plan of the rolling-window lookup'
EXPLAIN SELECT * FROM executions WHERE symbol = 'NVDA' AND executed_at >= clock_timestamp() - interval '90 seconds';
