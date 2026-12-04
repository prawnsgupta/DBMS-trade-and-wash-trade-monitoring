-- Integrity, normalisation and access control. Apply after schema.sql and ring.sql; safe to re-apply.
BEGIN;

-- 1. Controlled redundancy in executions.
-- executions keeps buy/sell account and symbol next to the order ids so the surveillance
-- window queries need no joins. Those columns depend on the order (order_id -> account_id, symbol),
-- so these composite foreign keys make it impossible for them to disagree with orders.
-- Executions are immutable (no UPDATE/DELETE), so the redundancy cannot cause update anomalies.
CREATE UNIQUE INDEX IF NOT EXISTS orders_id_account_symbol_key ON orders(order_id, account_id, symbol);
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'executions_buy_order_consistent') THEN
    ALTER TABLE executions ADD CONSTRAINT executions_buy_order_consistent
      FOREIGN KEY (buy_order_id, buy_account_id, symbol) REFERENCES orders(order_id, account_id, symbol);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'executions_sell_order_consistent') THEN
    ALTER TABLE executions ADD CONSTRAINT executions_sell_order_consistent
      FOREIGN KEY (sell_order_id, sell_account_id, symbol) REFERENCES orders(order_id, account_id, symbol);
  END IF;
END $$;

-- 2. First normal form for ring membership.
-- wash_rings.members is an ordered array snapshot (used for fast duplicate checks).
-- The normalised relation is wash_ring_members: one row per (ring, position, account).
CREATE TABLE IF NOT EXISTS wash_ring_members (
  ring_id BIGINT NOT NULL REFERENCES wash_rings(ring_id),
  position SMALLINT NOT NULL CHECK (position >= 1),
  account_id BIGINT NOT NULL REFERENCES accounts(account_id),
  PRIMARY KEY (ring_id, position),
  UNIQUE (ring_id, account_id)
);
CREATE OR REPLACE FUNCTION wash_ring_members_fill() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO wash_ring_members(ring_id, position, account_id)
  SELECT NEW.ring_id, m.pos, m.id FROM unnest(NEW.members) WITH ORDINALITY AS m(id, pos);
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS wash_rings_members_after_insert ON wash_rings;
CREATE TRIGGER wash_rings_members_after_insert AFTER INSERT ON wash_rings FOR EACH ROW EXECUTE FUNCTION wash_ring_members_fill();
INSERT INTO wash_ring_members(ring_id, position, account_id)
SELECT w.ring_id, m.pos, m.id FROM wash_rings w CROSS JOIN LATERAL unnest(w.members) WITH ORDINALITY AS m(id, pos)
ON CONFLICT DO NOTHING;

-- 3. Reporting views (used in the report and the viva).
CREATE OR REPLACE VIEW v_open_alerts AS
SELECT a.alert_id, a.rule_code, p.trader_name AS primary_trader, r.trader_name AS related_trader,
       a.symbol, a.metric_value, a.threshold_value, a.created_at
FROM trade_alerts a
JOIN accounts p ON p.account_id = a.primary_account_id
LEFT JOIN accounts r ON r.account_id = a.related_account_id
WHERE a.status = 'OPEN';

CREATE OR REPLACE VIEW v_account_risk AS
SELECT ac.account_id, ac.trader_name, ac.entity_group, ac.status,
       count(DISTINCT t.alert_id) AS alerts,
       count(DISTINCT t.alert_id) FILTER (WHERE t.status = 'OPEN') AS open_alerts,
       count(DISTINCT x.restriction_id) FILTER (WHERE x.is_active) AS active_restrictions,
       COALESCE((SELECT SUM(e.quantity) FROM executions e WHERE ac.account_id IN (e.buy_account_id, e.sell_account_id)), 0) AS traded_qty
FROM accounts ac
LEFT JOIN trade_alerts t ON ac.account_id IN (t.primary_account_id, t.related_account_id)
LEFT JOIN account_restrictions x ON x.account_id = ac.account_id
GROUP BY ac.account_id;

-- 4. Access control (DCL): a read-only analyst role and a compliance officer role.
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'surveillance_analyst') THEN CREATE ROLE surveillance_analyst NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'compliance_officer') THEN CREATE ROLE compliance_officer NOLOGIN; END IF;
END $$;
GRANT USAGE ON SCHEMA public TO surveillance_analyst, compliance_officer;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO surveillance_analyst;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO compliance_officer;
GRANT UPDATE (status, resolution_note, resolved_at) ON trade_alerts TO compliance_officer;
GRANT UPDATE (is_active, lifted_at, lift_note) ON account_restrictions TO compliance_officer;
GRANT UPDATE (window_seconds, threshold_value, is_enabled, updated_at) ON surveillance_rules TO compliance_officer;
REVOKE INSERT, UPDATE, DELETE ON executions FROM PUBLIC;

COMMIT;
