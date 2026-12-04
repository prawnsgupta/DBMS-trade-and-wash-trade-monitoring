// NoSQL side of the system (MongoDB).
// PostgreSQL stays the system of record: it enforces the rules inside ACID transactions.
// MongoDB holds denormalised, flexible-schema documents built from it:
//   case_files   - one investigation document per alert, with accounts, restrictions, ring and evidence embedded,
//                  plus free-form investigator notes that only exist in MongoDB
//   audit_events - an append-only event log whose payload shape differs per event type
import { MongoClient,type Db } from 'mongodb';
import { query } from '@/lib/db';

export const MONGO_URL=process.env.MONGO_URL||'mongodb://127.0.0.1:27018';
declare global { var mongoClient: Promise<MongoClient> | undefined }
export async function mongo():Promise<Db>{
 global.mongoClient??=new MongoClient(MONGO_URL,{serverSelectionTimeoutMS:3000}).connect()
  .catch(e=>{global.mongoClient=undefined;throw new Error(`Cannot reach MongoDB at ${MONGO_URL}. Run scripts\\mongo.ps1 start. (${e instanceof Error?e.message:e})`);});
 return (await global.mongoClient).db('sentinel');
}

export async function ensureIndexes(db:Db){
 await db.collection('case_files').createIndexes([
  {key:{status:1,rule_code:1},name:'status_rule'},
  {key:{'accounts.account_id':1},name:'accounts_account_id'},
  {key:{opened_at:-1},name:'opened_at_desc'},
  {key:{resolution_note:'text','notes.text':'text'},name:'notes_text'}
 ]);
 await db.collection('audit_events').createIndexes([{key:{at:-1},name:'at_desc'},{key:{type:1,at:-1},name:'type_at'}]);
}

type Row=Record<string,any>;
const num=(v:unknown)=>v===null||v===undefined?null:Number(v);

// Copies PostgreSQL facts into MongoDB documents. Upserts by key, so it is safe to run repeatedly,
// and investigator notes (which exist only in MongoDB) are never overwritten.
export async function syncFromPostgres(){
 const db=await mongo();await ensureIndexes(db);
 const [alerts,accounts,restrictions,rings,evidence]=await Promise.all([
  query(`SELECT * FROM trade_alerts ORDER BY alert_id`),
  query(`SELECT account_id,trader_name,entity_group,status FROM accounts`),
  query(`SELECT * FROM account_restrictions ORDER BY restriction_id`),
  query(`SELECT w.*,(SELECT array_agg(a.trader_name ORDER BY m.position) FROM wash_ring_members m JOIN accounts a USING(account_id) WHERE m.ring_id=w.ring_id) AS member_names FROM wash_rings w`),
  // Executions of the alert's accounts in its instrument during the 10 minutes before the alert.
  query(`SELECT t.alert_id,e.execution_id,e.quantity,e.price,e.executed_at,b.trader_name AS buyer,s.trader_name AS seller
   FROM trade_alerts t JOIN executions e ON e.symbol=t.symbol AND e.executed_at BETWEEN t.created_at-interval '10 minutes' AND t.created_at
    AND (t.primary_account_id IN (e.buy_account_id,e.sell_account_id) OR t.related_account_id IN (e.buy_account_id,e.sell_account_id))
   JOIN accounts b ON b.account_id=e.buy_account_id JOIN accounts s ON s.account_id=e.sell_account_id ORDER BY e.executed_at`)
 ]);
 const acct=new Map(accounts.rows.map((a:Row)=>[String(a.account_id),a]));
 const person=(id:unknown,role:string)=>{const a=acct.get(String(id));return a?{account_id:Number(a.account_id),trader_name:a.trader_name,entity_group:a.entity_group,current_status:a.status,role}:null;};
 const now=new Date();
 const cases=alerts.rows.map((t:Row)=>{
  const ring=rings.rows.find((r:Row)=>String(r.alert_id)===String(t.alert_id));
  const people=[person(t.primary_account_id,'primary'),t.related_account_id&&String(t.related_account_id)!==String(t.primary_account_id)?person(t.related_account_id,'related'):null,
   ...(ring?ring.members.filter((id:string)=>![String(t.primary_account_id),String(t.related_account_id)].includes(String(id))).map((id:string)=>person(id,'ring_member')):[])].filter(Boolean);
  const doc:Row={alert_id:Number(t.alert_id),rule_code:t.rule_code,status:t.status,symbol:t.symbol,opened_at:t.created_at,resolved_at:t.resolved_at,resolution_note:t.resolution_note,
   metric:{value:num(t.metric_value),threshold:num(t.threshold_value),ratio:Number(t.threshold_value)>0?Math.round(Number(t.metric_value)/Number(t.threshold_value)*100)/100:null},
   accounts:people,
   restrictions:restrictions.rows.filter((x:Row)=>String(x.source_alert_id)===String(t.alert_id)).map((x:Row)=>({restriction_id:Number(x.restriction_id),account_id:Number(x.account_id),reason:x.reason,active:x.is_active,created_at:x.created_at,lifted_at:x.lifted_at,lift_note:x.lift_note})),
   evidence:{executions:evidence.rows.filter((e:Row)=>String(e.alert_id)===String(t.alert_id)).map((e:Row)=>({execution_id:Number(e.execution_id),buyer:e.buyer,seller:e.seller,quantity:e.quantity,price:num(e.price),at:e.executed_at}))},
   tags:[t.rule_code.toLowerCase(),t.symbol?.toLowerCase(),ring?'cross-group':null,t.status==='OPEN'?'needs-review':'closed'].filter(Boolean),
   synced_at:now};
  if(ring)doc.ring={ring_id:Number(ring.ring_id),members:ring.member_names,entity_groups:ring.entity_groups,ring_volume:ring.ring_volume,max_net_ratio:num(ring.max_net_ratio),window_seconds:ring.window_seconds};
  return doc;
 });
 const events:Row[]=[
  ...alerts.rows.map((t:Row)=>({_id:`alert-raised-${t.alert_id}`,type:'ALERT_RAISED',at:t.created_at,alert_id:Number(t.alert_id),payload:{rule_code:t.rule_code,symbol:t.symbol,metric:num(t.metric_value),threshold:num(t.threshold_value)}})),
  ...alerts.rows.filter((t:Row)=>t.resolved_at).map((t:Row)=>({_id:`alert-resolved-${t.alert_id}`,type:'ALERT_RESOLVED',at:t.resolved_at,alert_id:Number(t.alert_id),payload:{note:t.resolution_note}})),
  ...restrictions.rows.map((x:Row)=>({_id:`restricted-${x.restriction_id}`,type:'ACCOUNT_RESTRICTED',at:x.created_at,alert_id:Number(x.source_alert_id),payload:{account:acct.get(String(x.account_id))?.trader_name,reason:x.reason}})),
  ...restrictions.rows.filter((x:Row)=>x.lifted_at).map((x:Row)=>({_id:`lifted-${x.restriction_id}`,type:'RESTRICTION_LIFTED',at:x.lifted_at,alert_id:Number(x.source_alert_id),payload:{account:acct.get(String(x.account_id))?.trader_name,note:x.lift_note}}))
 ];
 if(cases.length)await db.collection('case_files').bulkWrite(cases.map(c=>({updateOne:{filter:{_id:`ALERT-${c.alert_id}` as any},update:{$set:c,$setOnInsert:{notes:[]}},upsert:true}})));
 if(events.length)await db.collection('audit_events').bulkWrite(events.map(e=>({updateOne:{filter:{_id:e._id},update:{$setOnInsert:e},upsert:true}})));
 return {case_files:cases.length,audit_events:events.length};
}
