import { NextResponse } from 'next/server';
import { Client, type QueryResult } from 'pg';
import { errorMessage, query } from '@/lib/db';
export const dynamic='force-dynamic';
export const runtime='nodejs';
const MAX_ROWS=500;

// Runs any SQL, so it only answers on this machine, and can be turned off with SQL_CONSOLE=off.
// The JSON content type also forces a CORS preflight, which stops other websites from posting here.
function blocked(req:Request){
 if(!process.env.DATABASE_URL)return 'No database configured. Run scripts/db.ps1 setup, then restart the app.';
 if(process.env.SQL_CONSOLE==='off')return 'The SQL console is turned off (SQL_CONSOLE=off).';
 const host=(req.headers.get('host')??'').replace(/:\d+$/,'');
 if(!['localhost','127.0.0.1','[::1]'].includes(host))return 'The SQL console only answers on localhost.';
 return null;
}

export async function GET(req:Request){
 const reason=blocked(req);if(reason)return NextResponse.json({error:reason},{status:403});
 try{
  const r=await query(`SELECT table_name,string_agg(column_name,', ' ORDER BY ordinal_position) AS columns FROM information_schema.columns WHERE table_schema='public' GROUP BY table_name ORDER BY table_name`);
  return NextResponse.json({tables:r.rows});
 }catch(e){return NextResponse.json({error:errorMessage(e)},{status:500});}
}

export async function POST(req:Request){
 const reason=blocked(req);if(reason)return NextResponse.json({error:reason},{status:403});
 if(!req.headers.get('content-type')?.startsWith('application/json'))return NextResponse.json({error:'Send JSON.'},{status:415});
 const body=await req.json().catch(()=>null) as {sql?:unknown;commit?:unknown}|null;
 const sql=typeof body?.sql==='string'?body.sql:'';
 const commit=body?.commit!==false;
 if(!sql.trim()||sql.length>100_000)return NextResponse.json({error:'Enter 1–100,000 characters of SQL.'},{status:400});
 // A dry run is only a dry run if the console owns the transaction.
 // Function bodies ($$ ... $$), strings and comments are removed first: a BEGIN inside a DO block is not a transaction.
 const statements=sql.replace(/\$([A-Za-z_]\w*)?\$[\s\S]*?\$\1\$/g,' ').replace(/'(?:[^']|'')*'/g,"''").replace(/--[^\n]*/g,' ').replace(/\/\*[\s\S]*?\*\//g,' ');
 if(!commit&&/(^|;)\s*(begin|commit|rollback|end|start\s+transaction|abort)\b/i.test(statements))
  return NextResponse.json({error:'Dry run cannot contain BEGIN, COMMIT or ROLLBACK: the console wraps your SQL in a transaction and rolls it back.'},{status:400});

 // A fresh connection per run, so session settings or temp tables never leak into the app's pool.
 const client=new Client({connectionString:process.env.DATABASE_URL,application_name:'sentinel-sql-console'});
 const notices:string[]=[];
 client.on('notice',n=>notices.push(`${n.severity??'NOTICE'}: ${n.message}`));
 const started=performance.now();
 const ms=()=>Math.round(performance.now()-started);
 try{
  await client.connect();
  await client.query('BEGIN');
  await client.query("SET LOCAL statement_timeout = '15s'");
  let raw:QueryResult|QueryResult[];
  try{raw=await client.query(sql) as unknown as QueryResult|QueryResult[];}
  catch(e){
   await client.query('ROLLBACK').catch(()=>{});
   const d=e as {message?:string;code?:string;position?:string;detail?:string;hint?:string;where?:string};
   return NextResponse.json({ok:false,error:{message:d.message??errorMessage(e),code:d.code,position:d.position?Number(d.position):undefined,detail:d.detail,hint:d.hint,where:d.where},notices,ms:ms()});
  }
  await client.query(commit?'COMMIT':'ROLLBACK');
  const results=(Array.isArray(raw)?raw:[raw]).map(r=>({command:r.command??null,rowCount:r.rowCount??null,fields:r.fields?.map(f=>f.name)??[],rows:(r.rows??[]).slice(0,MAX_ROWS),truncated:(r.rows?.length??0)>MAX_ROWS}));
  return NextResponse.json({ok:true,committed:commit,results,notices,ms:ms()});
 }catch(e){return NextResponse.json({error:errorMessage(e)},{status:500});}
 finally{await client.end().catch(()=>{});}
}
