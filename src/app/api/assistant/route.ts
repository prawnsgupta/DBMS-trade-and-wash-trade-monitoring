import { NextResponse } from 'next/server';
import { errorMessage } from '@/lib/db';
import { ask,indexStatus,syncIndex } from '@/lib/rag';
export const dynamic='force-dynamic';
export const runtime='nodejs';
const noDatabase=()=>NextResponse.json({error:'The assistant needs PostgreSQL. Run scripts/db.ps1 setup, then restart the app.'},{status:503});
// 42P01 = undefined table, 42883 = undefined function: rag.sql has not been applied.
const failure=(e:unknown)=>{const code=(e as {code?:string}).code;return NextResponse.json({error:code==='42P01'||code==='42883'?'RAG tables are missing. Apply rag.sql to the database.':errorMessage(e)},{status:500});};

export async function GET(){if(!process.env.DATABASE_URL)return noDatabase();try{return NextResponse.json(await indexStatus());}catch(e){return failure(e);}}

export async function POST(req:Request){
 // Only same-origin JSON requests may spend local model time or rebuild the index.
 if(!req.headers.get('content-type')?.startsWith('application/json'))return NextResponse.json({error:'Send JSON.'},{status:415});
 const body=await req.json().catch(()=>null) as {action?:string;question?:unknown}|null;
 if(!process.env.DATABASE_URL)return noDatabase();
 try{
  if(body?.action==='reindex')return NextResponse.json(await syncIndex());
  const question=typeof body?.question==='string'?body.question.trim():'';
  if(!question||question.length>500)return NextResponse.json({error:'Ask a question of 1–500 characters.'},{status:400});
  return NextResponse.json(await ask(question));
 }catch(e){return failure(e);}
}
