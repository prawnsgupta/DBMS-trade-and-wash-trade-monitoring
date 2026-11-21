import { NextResponse } from 'next/server';
import { errorMessage, query } from '@/lib/db';
import { demoConsole } from '@/lib/demo';
export const dynamic='force-dynamic';
export async function GET(){if(!process.env.DATABASE_URL)return NextResponse.json({...demoConsole(),mode:'demo'});try{
 const [accounts,orders,executions,counts,activity]=await Promise.all([
  query('SELECT account_id,trader_name,entity_group,status FROM accounts ORDER BY account_id'),
  query(`SELECT o.order_id,a.trader_name,o.symbol,o.side,o.price,o.quantity,o.status,o.created_at FROM orders o JOIN accounts a USING(account_id) ORDER BY o.created_at DESC LIMIT 30`),
  query(`SELECT e.execution_id,e.symbol,b.trader_name AS buy_name,s.trader_name AS sell_name,e.price,e.quantity,e.executed_at FROM executions e JOIN accounts b ON b.account_id=e.buy_account_id JOIN accounts s ON s.account_id=e.sell_account_id ORDER BY e.executed_at DESC LIMIT 12`),
  query(`SELECT (SELECT count(*) FROM orders WHERE created_at>clock_timestamp()-interval '24 hours') AS orders,(SELECT count(*) FROM executions WHERE executed_at>clock_timestamp()-interval '24 hours') AS executions,(SELECT count(*) FROM trade_alerts WHERE status='OPEN') AS alerts,(SELECT count(*) FROM accounts WHERE status='Restricted') AS restricted`),
  query(`SELECT date_trunc('hour',created_at) AS hour,count(*) AS orders FROM orders WHERE created_at>clock_timestamp()-interval '12 hours' GROUP BY 1 ORDER BY 1`)
 ]);return NextResponse.json({accounts:accounts.rows,orders:orders.rows,executions:executions.rows,counts:counts.rows[0],activity:activity.rows});
}catch(e){return NextResponse.json({error:errorMessage(e)},{status:500});}}
