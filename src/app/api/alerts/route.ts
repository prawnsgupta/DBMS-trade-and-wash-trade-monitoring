import { NextResponse } from 'next/server';
import { errorMessage, query, transaction } from '@/lib/db';
import { demo } from '@/lib/demo';
export const dynamic='force-dynamic';
export async function GET(){if(!process.env.DATABASE_URL)return NextResponse.json({alerts:demo.alerts,restrictions:demo.restrictions,mode:'demo'});try{
 const [alerts,restrictions]=await Promise.all([
  query(`SELECT a.alert_id,a.rule_code,p.trader_name AS primary_name,r.trader_name AS related_name,a.symbol,a.metric_value,a.threshold_value,a.status,a.resolution_note,a.created_at FROM trade_alerts a JOIN accounts p ON p.account_id=a.primary_account_id LEFT JOIN accounts r ON r.account_id=a.related_account_id ORDER BY a.created_at DESC LIMIT 100`),
  query(`SELECT x.restriction_id,x.account_id,a.trader_name,x.source_alert_id,x.reason,x.is_active,x.created_at,x.lifted_at,x.lift_note FROM account_restrictions x JOIN accounts a USING(account_id) ORDER BY x.created_at DESC LIMIT 100`)
 ]);return NextResponse.json({alerts:alerts.rows,restrictions:restrictions.rows});
}catch(e){return NextResponse.json({error:errorMessage(e)},{status:500});}}
export async function PATCH(req:Request){try{
 const {kind,id,note}=await req.json() as {kind:'alert'|'restriction';id:number;note:string};
 if(!note?.trim())return NextResponse.json({error:'A resolution or lift note is required.'},{status:400});
 if(!process.env.DATABASE_URL){
  if(kind==='alert'){const a=demo.alerts.find(x=>x.alert_id===id&&x.status==='OPEN');if(!a)return NextResponse.json({error:'Record not found or already updated.'},{status:404});Object.assign(a,{status:'RESOLVED',resolution_note:note.trim(),resolved_at:new Date().toISOString()});}
  else {const r=demo.restrictions.find(x=>x.restriction_id===id&&x.is_active);if(!r)return NextResponse.json({error:'Record not found or already updated.'},{status:404});Object.assign(r,{is_active:false,lifted_at:new Date().toISOString(),lift_note:note.trim()});if(!demo.restrictions.some(x=>x.account_id===r.account_id&&x.is_active))demo.accounts.find(x=>x.account_id===r.account_id)!.status='Active';}
  return NextResponse.json({ok:true,mode:'demo'});
 }
 const updated=await transaction(async client=>{
  const result=kind==='alert'
   ? await client.query("UPDATE trade_alerts SET status='RESOLVED',resolution_note=$1,resolved_at=clock_timestamp() WHERE alert_id=$2 AND status='OPEN' RETURNING alert_id",[note.trim(),id])
   : await client.query("UPDATE account_restrictions SET is_active=FALSE,lifted_at=clock_timestamp(),lift_note=$1 WHERE restriction_id=$2 AND is_active RETURNING account_id",[note.trim(),id]);
  if(!result.rowCount)return false;
  if(kind==='restriction')await client.query("UPDATE accounts SET status=CASE WHEN EXISTS(SELECT 1 FROM account_restrictions WHERE account_id=$1 AND is_active) THEN 'Restricted' ELSE 'Active' END WHERE account_id=$1",[result.rows[0].account_id]);
  return true;
 });
 if(!updated)return NextResponse.json({error:'Record not found or already updated.'},{status:404});
 return NextResponse.json({ok:true});
}catch(e){return NextResponse.json({error:errorMessage(e)},{status:400});}}
