BEGIN;

CREATE TABLE IF NOT EXISTS accounts (
  account_id BIGSERIAL PRIMARY KEY,
  trader_name TEXT NOT NULL,
  entity_group TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','Restricted')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS instruments (
  symbol TEXT PRIMARY KEY,
  tick_size NUMERIC(18,6) NOT NULL CHECK (tick_size > 0),
  lot_size INTEGER NOT NULL CHECK (lot_size > 0),
  is_active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS orders (
  order_id BIGSERIAL PRIMARY KEY,
  account_id BIGINT NOT NULL REFERENCES accounts(account_id),
  symbol TEXT NOT NULL REFERENCES instruments(symbol),
  side TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
  price NUMERIC(18,6) NOT NULL CHECK (price > 0),
  quantity INTEGER NOT NULL CHECK (quantity > 0),
  status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','FILLED','CANCELLED')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS executions (
  execution_id BIGSERIAL PRIMARY KEY,
  symbol TEXT NOT NULL REFERENCES instruments(symbol),
  buy_order_id BIGINT NOT NULL REFERENCES orders(order_id),
  sell_order_id BIGINT NOT NULL REFERENCES orders(order_id),
  buy_account_id BIGINT NOT NULL REFERENCES accounts(account_id),
  sell_account_id BIGINT NOT NULL REFERENCES accounts(account_id),
  price NUMERIC(18,6) NOT NULL CHECK (price > 0),
  quantity INTEGER NOT NULL CHECK (quantity > 0),
  executed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  CHECK (buy_order_id <> sell_order_id)
);
CREATE TABLE IF NOT EXISTS surveillance_rules (
  rule_id BIGSERIAL PRIMARY KEY,
  rule_code TEXT NOT NULL UNIQUE,
  description TEXT NOT NULL,
  window_seconds INTEGER NOT NULL CHECK (window_seconds BETWEEN 1 AND 86400),
  threshold_value NUMERIC(18,4) NOT NULL CHECK (threshold_value > 0),
  is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS trade_alerts (
  alert_id BIGSERIAL PRIMARY KEY,
  rule_code TEXT NOT NULL REFERENCES surveillance_rules(rule_code),
  primary_account_id BIGINT NOT NULL REFERENCES accounts(account_id),
  related_account_id BIGINT REFERENCES accounts(account_id),
  symbol TEXT REFERENCES instruments(symbol),
  metric_value NUMERIC(18,4) NOT NULL,
  threshold_value NUMERIC(18,4) NOT NULL,
  status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','RESOLVED')),
  resolution_note TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  resolved_at TIMESTAMPTZ,
  CHECK ((status='OPEN' AND resolved_at IS NULL) OR (status='RESOLVED' AND resolved_at IS NOT NULL AND resolution_note IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS account_restrictions (
  restriction_id BIGSERIAL PRIMARY KEY,
  account_id BIGINT NOT NULL REFERENCES accounts(account_id),
  source_alert_id BIGINT NOT NULL REFERENCES trade_alerts(alert_id),
  reason TEXT NOT NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  lifted_at TIMESTAMPTZ,
  lift_note TEXT,
  CHECK ((is_active AND lifted_at IS NULL) OR (NOT is_active AND lifted_at IS NOT NULL AND lift_note IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS orders_account_created_idx ON orders(account_id, created_at DESC);
CREATE INDEX IF NOT EXISTS orders_symbol_side_created_idx ON orders(symbol, side, created_at DESC) WHERE status='OPEN';
CREATE INDEX IF NOT EXISTS executions_symbol_time_idx ON executions(symbol, executed_at DESC);
CREATE INDEX IF NOT EXISTS executions_buy_time_idx ON executions(buy_account_id, executed_at DESC);
CREATE INDEX IF NOT EXISTS executions_sell_time_idx ON executions(sell_account_id, executed_at DESC);
CREATE INDEX IF NOT EXISTS alerts_status_time_idx ON trade_alerts(status, created_at DESC);
CREATE INDEX IF NOT EXISTS restrictions_active_account_idx ON account_restrictions(account_id) WHERE is_active;
CREATE INDEX IF NOT EXISTS restrictions_active_alert_idx ON account_restrictions(source_alert_id) WHERE is_active;
CREATE UNIQUE INDEX IF NOT EXISTS restrictions_one_active_per_account_idx ON account_restrictions(account_id) WHERE is_active;

INSERT INTO accounts(trader_name,entity_group,status) VALUES
 ('Northstar Capital','NORTHSTAR','Active'),('Northstar Arbitrage','NORTHSTAR','Active'),
 ('Meridian Markets','MERIDIAN','Active'),('Cedar Ridge Trading','CEDAR','Active'),
 ('Atlas Quant','ATLAS','Active'),('Legacy Restricted','LEGACY','Restricted')
ON CONFLICT DO NOTHING;
INSERT INTO instruments(symbol,tick_size,lot_size) VALUES ('NVDA',0.01,1),('AAPL',0.01,1),('MSFT',0.01,1),('TSLA',0.01,1) ON CONFLICT DO NOTHING;
INSERT INTO surveillance_rules(rule_code,description,window_seconds,threshold_value) VALUES
 ('WASH_CYCLE','Rapid offsetting flow across linked accounts',90,250),
 ('SELF_TRADE','Same account on both sides of an execution',60,1),
 ('CANCEL_SPIKE','Order cancellation burst in a rolling window',45,5)
ON CONFLICT(rule_code) DO NOTHING;
INSERT INTO orders(account_id,symbol,side,price,quantity,status,created_at)
SELECT a.account_id, x.symbol, x.side, x.price, x.qty, x.status, clock_timestamp()-x.age
FROM (VALUES ('Northstar Capital','NVDA','BUY',134.20::numeric,150,'FILLED',interval '7 min'),('Meridian Markets','NVDA','SELL',134.20,150,'FILLED',interval '7 min'),('Cedar Ridge Trading','AAPL','BUY',227.51,80,'OPEN',interval '48 sec'),('Atlas Quant','MSFT','SELL',415.30,45,'OPEN',interval '26 sec'),('Northstar Arbitrage','TSLA','BUY',342.10,32,'OPEN',interval '11 sec')) AS x(name,symbol,side,price,qty,status,age)
JOIN accounts a ON a.trader_name=x.name
WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.account_id=a.account_id AND o.symbol=x.symbol AND o.created_at>clock_timestamp()-interval '10 min');
INSERT INTO executions(symbol,buy_order_id,sell_order_id,buy_account_id,sell_account_id,price,quantity,executed_at)
SELECT 'NVDA',b.order_id,s.order_id,b.account_id,s.account_id,134.20,150,clock_timestamp()-interval '7 min'
FROM orders b CROSS JOIN orders s WHERE b.symbol='NVDA' AND b.side='BUY' AND s.symbol='NVDA' AND s.side='SELL'
AND b.status='FILLED' AND s.status='FILLED' AND NOT EXISTS (SELECT 1 FROM executions WHERE symbol='NVDA');

CREATE OR REPLACE FUNCTION guard_new_order() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE acct_status TEXT; instrument_active BOOLEAN;
BEGIN
  SELECT status INTO acct_status FROM accounts WHERE account_id=NEW.account_id FOR UPDATE;
  IF acct_status IS NULL THEN RAISE EXCEPTION 'Unknown account %', NEW.account_id USING ERRCODE='23503'; END IF;
  IF acct_status <> 'Active' THEN RAISE EXCEPTION 'Order rejected: account % is Restricted', NEW.account_id USING ERRCODE='55000'; END IF;
  SELECT is_active INTO instrument_active FROM instruments WHERE symbol=NEW.symbol FOR SHARE;
  IF NOT COALESCE(instrument_active,FALSE) THEN RAISE EXCEPTION 'Order rejected: instrument % is inactive or unknown', NEW.symbol USING ERRCODE='55000'; END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS orders_preinsert_guard ON orders;
CREATE TRIGGER orders_preinsert_guard BEFORE INSERT ON orders FOR EACH ROW EXECUTE FUNCTION guard_new_order();

CREATE OR REPLACE FUNCTION restrict_account_for_alert(p_account BIGINT,p_alert BIGINT,p_reason TEXT) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  PERFORM 1 FROM accounts WHERE account_id=p_account FOR UPDATE;
  INSERT INTO account_restrictions(account_id,source_alert_id,reason) VALUES(p_account,p_alert,p_reason)
    ON CONFLICT DO NOTHING;
  UPDATE accounts SET status='Restricted' WHERE account_id=p_account;
  PERFORM set_config('app.enforcement_cancel','on',true);
  UPDATE orders SET status='CANCELLED' WHERE account_id=p_account AND status='OPEN';
  PERFORM set_config('app.enforcement_cancel','off',true);
END $$;

CREATE OR REPLACE FUNCTION detect_execution_surveillance() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r RECORD; wash_metric NUMERIC; counterpart BIGINT; entity_buy TEXT; entity_sell TEXT; offset_seen BOOLEAN;
BEGIN
  SELECT entity_group INTO entity_buy FROM accounts WHERE account_id=NEW.buy_account_id;
  SELECT entity_group INTO entity_sell FROM accounts WHERE account_id=NEW.sell_account_id;
  FOR r IN SELECT * FROM surveillance_rules WHERE is_enabled AND rule_code IN ('SELF_TRADE','WASH_CYCLE') LOOP
    IF r.rule_code='SELF_TRADE' AND NEW.buy_account_id=NEW.sell_account_id AND NEW.quantity >= r.threshold_value THEN
      INSERT INTO trade_alerts(rule_code,primary_account_id,related_account_id,symbol,metric_value,threshold_value)
      VALUES(r.rule_code,NEW.buy_account_id,NEW.sell_account_id,NEW.symbol,NEW.quantity,r.threshold_value) RETURNING alert_id INTO counterpart;
      PERFORM restrict_account_for_alert(NEW.buy_account_id,counterpart,'Self-trade surveillance rule');
    ELSIF r.rule_code='WASH_CYCLE' AND entity_buy=entity_sell THEN
      WITH recent AS (
        SELECT execution_id,executed_at,buy_account_id,sell_account_id,quantity,
          LAG(sell_account_id) OVER (ORDER BY executed_at) AS prior_sell,
          LEAD(buy_account_id) OVER (ORDER BY executed_at) AS next_buy,
          SUM(quantity) OVER (ORDER BY executed_at RANGE BETWEEN (r.window_seconds * interval '1 second') PRECEDING AND CURRENT ROW) AS rolling_qty
        FROM executions e
        WHERE e.symbol=NEW.symbol AND e.executed_at <= NEW.executed_at
          AND e.executed_at >= NEW.executed_at-(r.window_seconds * interval '1 second')
          AND EXISTS (SELECT 1 FROM accounts member WHERE member.entity_group=entity_buy
            AND member.account_id IN (e.buy_account_id,e.sell_account_id))
      ) SELECT COALESCE(MAX(rolling_qty),0),MAX(sell_account_id),
          COALESCE(bool_or(prior_sell IS NOT NULL OR next_buy IS NOT NULL),FALSE)
        INTO wash_metric,counterpart,offset_seen FROM recent;
      IF wash_metric >= r.threshold_value AND (offset_seen OR NEW.quantity >= r.threshold_value) THEN
        INSERT INTO trade_alerts(rule_code,primary_account_id,related_account_id,symbol,metric_value,threshold_value)
        VALUES(r.rule_code,NEW.buy_account_id,CASE WHEN NEW.buy_account_id<>NEW.sell_account_id THEN NEW.sell_account_id ELSE counterpart END,NEW.symbol,wash_metric,r.threshold_value)
        RETURNING alert_id INTO counterpart;
        PERFORM restrict_account_for_alert(NEW.buy_account_id,counterpart,'Linked-entity rolling execution volume');
        IF NEW.sell_account_id<>NEW.buy_account_id THEN PERFORM restrict_account_for_alert(NEW.sell_account_id,counterpart,'Linked-entity rolling execution volume'); END IF;
      END IF;
    END IF;
  END LOOP;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS executions_surveillance_after_insert ON executions;
CREATE TRIGGER executions_surveillance_after_insert AFTER INSERT ON executions FOR EACH ROW EXECUTE FUNCTION detect_execution_surveillance();

CREATE OR REPLACE FUNCTION detect_cancel_spike() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r RECORD; n BIGINT; alert_key BIGINT;
BEGIN
  IF current_setting('app.enforcement_cancel',true)='on' THEN RETURN NEW; END IF;
  IF OLD.status='OPEN' AND NEW.status='CANCELLED' THEN
    SELECT * INTO r FROM surveillance_rules WHERE rule_code='CANCEL_SPIKE' AND is_enabled;
    IF FOUND THEN
      SELECT count(*) INTO n FROM orders WHERE account_id=NEW.account_id AND status='CANCELLED'
        AND created_at >= clock_timestamp()-(r.window_seconds * interval '1 second');
      IF n >= r.threshold_value THEN
        INSERT INTO trade_alerts(rule_code,primary_account_id,symbol,metric_value,threshold_value)
        VALUES(r.rule_code,NEW.account_id,NEW.symbol,n,r.threshold_value) RETURNING alert_id INTO alert_key;
        PERFORM restrict_account_for_alert(NEW.account_id,alert_key,'Rolling cancel burst threshold exceeded');
      END IF;
    END IF;
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS orders_cancel_spike_after_update ON orders;
CREATE TRIGGER orders_cancel_spike_after_update AFTER UPDATE OF status ON orders FOR EACH ROW EXECUTE FUNCTION detect_cancel_spike();

CREATE OR REPLACE FUNCTION immutable_audit_row() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% on %.% is blocked: audit history is immutable', TG_OP, TG_TABLE_SCHEMA, TG_TABLE_NAME USING ERRCODE='55000'; END $$;
DROP TRIGGER IF EXISTS executions_immutable ON executions;
CREATE TRIGGER executions_immutable BEFORE UPDATE OR DELETE ON executions FOR EACH ROW EXECUTE FUNCTION immutable_audit_row();
DROP TRIGGER IF EXISTS alerts_no_delete ON trade_alerts;
CREATE TRIGGER alerts_no_delete BEFORE DELETE ON trade_alerts FOR EACH ROW EXECUTE FUNCTION immutable_audit_row();
DROP TRIGGER IF EXISTS restrictions_no_delete ON account_restrictions;
CREATE TRIGGER restrictions_no_delete BEFORE DELETE ON account_restrictions FOR EACH ROW EXECUTE FUNCTION immutable_audit_row();

COMMIT;
