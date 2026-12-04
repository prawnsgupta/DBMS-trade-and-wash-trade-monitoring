import { NextResponse } from 'next/server';
import { errorMessage, query } from '@/lib/db';
export const dynamic='force-dynamic';

// Trader names for an array of account ids, kept in loop order.
const NAMES=(col:string)=>`(SELECT array_agg(a.trader_name||' ('||a.entity_group||')' ORDER BY u.ord) FROM unnest(${col}) WITH ORDINALITY AS u(id,ord) JOIN accounts a ON a.account_id=u.id)`;

export async function GET(req:Request){
 if(!process.env.DATABASE_URL)return NextResponse.json({rings:[],links:[],scan:[],rule:null,mode:'demo'});
 try{
  const minutes=Math.max(1,Math.min(1440,Math.trunc(Number(new URL(req.url).searchParams.get('minutes')))||60));
  const [rings,links,scan,rule]=await Promise.all([
   query(`SELECT w.ring_id,w.alert_id,w.symbol,${NAMES('w.members')} AS members,w.entity_groups,w.ring_volume,w.max_net_ratio,w.window_seconds,w.detected_at,t.status AS alert_status
    FROM wash_rings w JOIN trade_alerts t USING(alert_id) ORDER BY w.ring_id DESC LIMIT 50`),
   query(`SELECT a.trader_name AS a_name,a.entity_group AS a_group,b.trader_name AS b_name,b.entity_group AS b_group,l.rings,l.ring_volume,l.last_seen
    FROM inferred_links l JOIN accounts a ON a.account_id=l.account_a JOIN accounts b ON b.account_id=l.account_b ORDER BY l.last_seen DESC LIMIT 50`),
   // Every loop in the chosen window, including ones the rule would not alert on.
   query(`SELECT s.symbol,f.hops,f.ring_volume,f.max_net_ratio,f.entity_groups,f.cross_group,${NAMES('f.members')} AS members
    FROM instruments s CROSS JOIN LATERAL find_wash_rings(s.symbol,clock_timestamp()-$1*interval '1 minute',clock_timestamp()) f
    ORDER BY f.ring_volume DESC LIMIT 50`,[minutes]),
   query(`SELECT window_seconds,threshold_value,is_enabled FROM surveillance_rules WHERE rule_code='WASH_RING'`)
  ]);
  return NextResponse.json({rings:rings.rows,links:links.rows,scan:scan.rows,rule:rule.rows[0]??null,minutes});
 }catch(e){
  const code=(e as {code?:string}).code;
  return NextResponse.json({error:code==='42P01'||code==='42883'?'Ring detection is not installed. Apply ring.sql (run scripts/db.ps1 setup).':errorMessage(e)},{status:500});
 }
}
