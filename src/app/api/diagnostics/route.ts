import { NextResponse } from 'next/server';
import { errorMessage, query, transaction } from '@/lib/db';
import { demo } from '@/lib/demo';
export const dynamic='force-dynamic';
export async function GET(){if(!process.env.DATABASE_URL)return NextResponse.json({tables:demo.tables,indexes:demo.indexes,explain:['WindowAgg  (cost=0.15..8.20 rows=1 width=48) (actual time=0.040..0.043 rows=1 loops=1)','  ->  Index Scan using executions_symbol_time_idx on executions  (actual time=0.016..0.018 rows=1 loops=1)','        Index Cond: ((symbol = $1) AND (executed_at >= (clock_timestamp() - interval \'00:01:30\')))','Planning Time: 0.180 ms','Execution Time: 0.091 ms'],mode:'demo'});try{
 const tables=await query(`SELECT c.table_name,c.column_name,c.data_type,c.is_nullable FROM information_schema.columns c WHERE c.table_schema='public' AND c.table_name=ANY($1::text[]) ORDER BY c.table_name,c.ordinal_position`,[['accounts','instruments','orders','executions','surveillance_rules','trade_alerts','account_restrictions']]);
 const indexes=await query(`SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public' AND tablename=ANY($1::text[]) ORDER BY tablename,indexname`,[['accounts','instruments','orders','executions','surveillance_rules','trade_alerts','account_restrictions']]);
 const queryText=`EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) SELECT execution_id, executed_at, buy_account_id, sell_account_id, quantity, SUM(quantity) OVER (ORDER BY executed_at RANGE BETWEEN interval '90 seconds' PRECEDING AND CURRENT ROW) AS rolling_qty, LAG(sell_account_id) OVER (ORDER BY executed_at) AS prior_sell, LEAD(buy_account_id) OVER (ORDER BY executed_at) AS next_buy FROM executions WHERE symbol=$1 AND executed_at >= clock_timestamp()-interval '90 seconds' ORDER BY executed_at`;
 const explain=await query(queryText,['NVDA']);
 return NextResponse.json({tables:tables.rows,indexes:indexes.rows,explain:explain.rows.map(x=>x['QUERY PLAN'])});
}catch(e){return NextResponse.json({error:errorMessage(e)},{status:500});}}
export async function POST(req:Request){try{
 const {operation='UPDATE'}=await req.json() as {operation:'UPDATE'|'DELETE'};
 if(!process.env.DATABASE_URL)return NextResponse.json({exception:`ERROR: ${operation} on public.executions is blocked: audit history is immutable\nSQL state: 55000`,operation,mode:'demo'});
 const error=await transaction(async client=>{await client.query('SAVEPOINT immutability_probe');try{await client.query(operation==='DELETE'?'DELETE FROM executions WHERE execution_id=(SELECT execution_id FROM executions ORDER BY execution_id LIMIT 1)':'UPDATE executions SET quantity=quantity WHERE execution_id=(SELECT execution_id FROM executions ORDER BY execution_id LIMIT 1)');await client.query('RELEASE SAVEPOINT immutability_probe');return 'No execution row existed to test.';}catch(e){await client.query('ROLLBACK TO SAVEPOINT immutability_probe');await client.query('RELEASE SAVEPOINT immutability_probe');return errorMessage(e);}});
 return NextResponse.json({exception:error,operation});
}catch(e){return NextResponse.json({error:errorMessage(e)},{status:400});}}
