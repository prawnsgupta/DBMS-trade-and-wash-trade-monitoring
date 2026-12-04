-- Collusive wash-ring detection from trade topology. Apply after schema.sql; safe to re-apply.
--
-- The other rules need a declared link (same account, or same entity_group). Colluding traders
-- avoid that by using accounts that look unrelated: A sells to B, B sells to C, C sells to A.
-- Each trade looks normal, but the instrument goes round a closed loop and nobody's position changes.
-- This file finds such loops with a recursive graph search over executions, raises a WASH_RING
-- alert in real time from a trigger, and records the inferred (undeclared) links between accounts.
BEGIN;

INSERT INTO surveillance_rules(rule_code,description,window_seconds,threshold_value) VALUES
 ('WASH_RING','Closed trading loop across unrelated entity groups with near-zero net position change',300,100)
ON CONFLICT(rule_code) DO NOTHING;

-- Three accounts with no declared relationship, used by the wash-ring simulator scenario.
INSERT INTO accounts(trader_name,entity_group)
SELECT x.name,x.grp FROM (VALUES ('Harbor Point LLC','HARBOR'),('Quill Street Partners','QUILL'),('Osprey Holdings','OSPREY')) AS x(name,grp)
WHERE NOT EXISTS (SELECT 1 FROM accounts a WHERE a.trader_name=x.name);

CREATE TABLE IF NOT EXISTS wash_rings (
  ring_id BIGSERIAL PRIMARY KEY,
  alert_id BIGINT NOT NULL UNIQUE REFERENCES trade_alerts(alert_id),
  symbol TEXT NOT NULL REFERENCES instruments(symbol),
  members BIGINT[] NOT NULL CHECK (cardinality(members) >= 2),   -- in loop order: members[i] sold to members[i+1]
  entity_groups TEXT[] NOT NULL,
  ring_volume INTEGER NOT NULL CHECK (ring_volume > 0),            -- smallest leg of the loop
  max_net_ratio NUMERIC(6,4) NOT NULL CHECK (max_net_ratio BETWEEN 0 AND 1),
  window_seconds INTEGER NOT NULL,
  detected_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS wash_rings_members_idx ON wash_rings USING GIN (members);

-- Trade graph for one symbol and time range: an edge seller -> buyer, weighted by quantity.
-- Returns every directed cycle of 2..p_max_hops accounts, once each.
--   ring_volume   = bottleneck quantity (smallest edge) of the loop
--   max_net_ratio = for the member that moved the most, |bought - sold| / (bought + sold); 0 means a perfect wash
CREATE OR REPLACE FUNCTION find_wash_rings(p_symbol TEXT, p_from TIMESTAMPTZ, p_to TIMESTAMPTZ, p_max_hops INTEGER DEFAULT 4)
RETURNS TABLE (members BIGINT[], hops INTEGER, ring_volume BIGINT, max_net_ratio NUMERIC, entity_groups TEXT[], cross_group BOOLEAN)
LANGUAGE sql STABLE AS $$
  WITH RECURSIVE trades AS (
    SELECT buy_account_id, sell_account_id, quantity FROM executions
    WHERE symbol = p_symbol AND executed_at BETWEEN p_from AND p_to AND buy_account_id <> sell_account_id
  ), edges AS (
    SELECT sell_account_id AS src, buy_account_id AS dst, SUM(quantity)::bigint AS qty FROM trades GROUP BY 1, 2
  ), walk AS (
    SELECT src AS start, dst AS node, ARRAY[src, dst] AS path, qty AS bottleneck, 1 AS hops FROM edges
    UNION ALL
    SELECT w.start, e.dst, w.path || e.dst, LEAST(w.bottleneck, e.qty), w.hops + 1
    FROM walk w JOIN edges e ON e.src = w.node
    WHERE w.node <> w.start                                 -- a closed loop is not extended
      AND w.hops < p_max_hops
      AND (e.dst = w.start OR e.dst <> ALL (w.path))        -- simple cycles only
  ), cycles AS (
    -- Each loop is found once per member; keep the rotation that starts at its smallest account id.
    SELECT path[1:hops] AS members, hops, bottleneck FROM walk
    WHERE node = start AND start = (SELECT min(m) FROM unnest(path) AS m)
  ), positions AS (
    SELECT account_id, SUM(bought) - SUM(sold) AS net, SUM(bought) + SUM(sold) AS gross FROM (
      SELECT buy_account_id AS account_id, quantity AS bought, 0 AS sold FROM trades
      UNION ALL
      SELECT sell_account_id, 0, quantity FROM trades
    ) AS flow GROUP BY account_id
  )
  SELECT c.members, c.hops, c.bottleneck,
    (SELECT max(abs(p.net)::numeric / NULLIF(p.gross, 0)) FROM positions p WHERE p.account_id = ANY (c.members)),
    (SELECT array_agg(DISTINCT a.entity_group ORDER BY a.entity_group) FROM accounts a WHERE a.account_id = ANY (c.members)),
    (SELECT count(DISTINCT a.entity_group) > 1 FROM accounts a WHERE a.account_id = ANY (c.members))
  FROM cycles c
$$;

-- Real-time enforcement. Only loops that span more than one entity group are alerted:
-- loops inside one group are already covered by WASH_CYCLE.
CREATE OR REPLACE FUNCTION detect_wash_ring() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r RECORD; ring RECORD; alert_key BIGINT; member BIGINT; win INTERVAL;
  net_tolerance CONSTANT NUMERIC := 0.10;   -- members may keep at most 10% of what they traded
BEGIN
  IF NEW.buy_account_id = NEW.sell_account_id THEN RETURN NEW; END IF;
  SELECT * INTO r FROM surveillance_rules WHERE rule_code = 'WASH_RING' AND is_enabled;
  IF NOT FOUND THEN RETURN NEW; END IF;
  win := r.window_seconds * interval '1 second';
  -- Only the loop this execution closes: it must contain both of its accounts.
  SELECT * INTO ring FROM find_wash_rings(NEW.symbol, NEW.executed_at - win, NEW.executed_at, 4) f
  WHERE f.cross_group AND f.ring_volume >= r.threshold_value AND f.max_net_ratio <= net_tolerance
    AND NEW.buy_account_id = ANY (f.members) AND NEW.sell_account_id = ANY (f.members)
  ORDER BY f.ring_volume DESC LIMIT 1;
  IF NOT FOUND THEN RETURN NEW; END IF;
  -- The same set of accounts is reported once per window.
  IF EXISTS (SELECT 1 FROM wash_rings w WHERE w.symbol = NEW.symbol AND w.members @> ring.members
             AND w.members <@ ring.members AND w.detected_at > NEW.executed_at - win) THEN RETURN NEW; END IF;
  INSERT INTO trade_alerts(rule_code,primary_account_id,related_account_id,symbol,metric_value,threshold_value)
  VALUES ('WASH_RING', NEW.buy_account_id, NEW.sell_account_id, NEW.symbol, ring.ring_volume, r.threshold_value)
  RETURNING alert_id INTO alert_key;
  INSERT INTO wash_rings(alert_id,symbol,members,entity_groups,ring_volume,max_net_ratio,window_seconds)
  VALUES (alert_key, NEW.symbol, ring.members, ring.entity_groups, ring.ring_volume, ring.max_net_ratio, r.window_seconds);
  FOREACH member IN ARRAY ring.members LOOP
    PERFORM restrict_account_for_alert(member, alert_key,
      format('Wash ring: %s-account loop across %s entity groups', cardinality(ring.members), cardinality(ring.entity_groups)));
  END LOOP;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS executions_wash_ring_after_insert ON executions;
CREATE TRIGGER executions_wash_ring_after_insert AFTER INSERT ON executions FOR EACH ROW EXECUTE FUNCTION detect_wash_ring();

DROP TRIGGER IF EXISTS wash_rings_immutable ON wash_rings;
CREATE TRIGGER wash_rings_immutable BEFORE UPDATE OR DELETE ON wash_rings FOR EACH ROW EXECUTE FUNCTION immutable_audit_row();

-- Undeclared links inferred from trade topology: account pairs from different entity groups
-- that have traded together inside a detected wash ring.
CREATE OR REPLACE VIEW inferred_links AS
SELECT LEAST(u1.id, u2.id) AS account_a, GREATEST(u1.id, u2.id) AS account_b,
       count(DISTINCT w.ring_id) AS rings, SUM(w.ring_volume) AS ring_volume, max(w.detected_at) AS last_seen
FROM wash_rings w
CROSS JOIN LATERAL unnest(w.members) AS u1(id)
CROSS JOIN LATERAL unnest(w.members) AS u2(id)
JOIN accounts a1 ON a1.account_id = u1.id
JOIN accounts a2 ON a2.account_id = u2.id
WHERE u1.id < u2.id AND a1.entity_group <> a2.entity_group
GROUP BY 1, 2;

COMMIT;
