import { NextResponse } from 'next/server';
import { errorMessage, query } from '@/lib/db';
export const dynamic='force-dynamic';

// Table names cannot be SQL parameters, so only these fixed identifiers are ever interpolated.
const TABLES:Record<string,string>={
 accounts:'account_id',instruments:'symbol',orders:'order_id DESC',executions:'execution_id DESC',
 surveillance_rules:'rule_id',trade_alerts:'alert_id DESC',account_restrictions:'restriction_id DESC',wash_rings:'ring_id DESC',rag_documents:'doc_id'
};
const PAGE_SIZE=25;

export async function GET(req:Request){
 if(!process.env.DATABASE_URL)return NextResponse.json({error:'No database configured. Run scripts/db.ps1 setup, then restart the app.'},{status:503});
 try{
  const params=new URL(req.url).searchParams;
  const table=params.get('table')??'accounts';
  if(!Object.hasOwn(TABLES,table))return NextResponse.json({error:'Unknown table.'},{status:400});
  const page=Math.max(1,Math.min(100000,Math.trunc(Number(params.get('page')))||1));
  const existing=(await query<{name:string}>(`SELECT t.name FROM unnest($1::text[]) WITH ORDINALITY AS t(name,n) WHERE to_regclass('public.'||t.name) IS NOT NULL ORDER BY t.n`,[Object.keys(TABLES)])).rows.map(r=>r.name);
  if(!existing.includes(table))return NextResponse.json({error:`Table ${table} has not been created yet.`},{status:404});
  const [info,counts,columns,constraints,indexes,triggers]=await Promise.all([
   query('SELECT current_database() AS database,version() AS version,pg_size_pretty(pg_database_size(current_database())) AS size,inet_server_port() AS port'),
   query(existing.map(t=>`SELECT '${t}' AS name,count(*)::int AS rows FROM ${t}`).join(' UNION ALL ')),
   query(`SELECT column_name,data_type,is_nullable,column_default FROM information_schema.columns WHERE table_schema='public' AND table_name=$1 ORDER BY ordinal_position`,[table]),
   query(`SELECT conname AS name,pg_get_constraintdef(oid) AS definition FROM pg_constraint WHERE conrelid=to_regclass('public.'||$1) AND contype IN ('p','f','u','c') ORDER BY contype DESC,conname`,[table]),
   query(`SELECT indexname AS name,indexdef AS definition FROM pg_indexes WHERE schemaname='public' AND tablename=$1 ORDER BY indexname`,[table]),
   query(`SELECT tgname AS name,pg_get_triggerdef(oid) AS definition FROM pg_trigger WHERE tgrelid=to_regclass('public.'||$1) AND NOT tgisinternal ORDER BY tgname`,[table])
  ]);
  // Embedding vectors and the search index are summarised so rows stay readable.
  const select=table==='rag_documents'
   ?`doc_id,source_key,source_type,title,left(content,200) AS content_preview,embed_model,cardinality(embedding) AS embedding_dimensions,updated_at`
   :'*';
  const rows=await query(`SELECT ${select} FROM ${table} ORDER BY ${TABLES[table]} LIMIT $1 OFFSET $2`,[PAGE_SIZE,(page-1)*PAGE_SIZE]);
  return NextResponse.json({info:info.rows[0],tables:counts.rows,table,page,pageSize:PAGE_SIZE,fields:rows.fields.map(f=>f.name),rows:rows.rows,columns:columns.rows,constraints:constraints.rows,indexes:indexes.rows,triggers:triggers.rows});
 }catch(e){return NextResponse.json({error:errorMessage(e)},{status:500});}
}
