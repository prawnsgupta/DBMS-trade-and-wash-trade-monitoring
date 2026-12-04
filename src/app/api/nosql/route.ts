import { NextResponse } from 'next/server';
import { BSON } from 'mongodb';
import { errorMessage } from '@/lib/db';
import { MONGO_URL,mongo,syncFromPostgres } from '@/lib/nosql';
export const dynamic='force-dynamic';
export const runtime='nodejs';
const COLLECTIONS=['case_files','audit_events'];
const OPS=['find','aggregate','countDocuments','distinct'];

function blocked(req:Request){
 const host=(req.headers.get('host')??'').replace(/:\d+$/,'');
 return ['localhost','127.0.0.1','[::1]'].includes(host)?null:'The NoSQL console only answers on localhost.';
}
// Extended JSON so queries can use {"$date": "..."}; results come back the same way.
const parse=(text:string)=>BSON.EJSON.parse(text,{relaxed:true});
const out=(v:unknown)=>JSON.parse(BSON.EJSON.stringify(v,{relaxed:true}));

export async function GET(req:Request){
 const reason=blocked(req);if(reason)return NextResponse.json({error:reason},{status:403});
 try{
  const db=await mongo();
  const stats=await Promise.all(COLLECTIONS.map(async name=>({name,documents:await db.collection(name).countDocuments(),indexes:(await db.collection(name).indexes().catch(()=>[])).map(i=>i.name)})));
  return NextResponse.json({url:MONGO_URL,collections:stats});
 }catch(e){return NextResponse.json({error:errorMessage(e)},{status:503});}
}

export async function POST(req:Request){
 const reason=blocked(req);if(reason)return NextResponse.json({error:reason},{status:403});
 if(!req.headers.get('content-type')?.startsWith('application/json'))return NextResponse.json({error:'Send JSON.'},{status:415});
 const body=await req.json().catch(()=>null) as Record<string,unknown>|null;
 try{
  if(body?.action==='sync'){
   if(!process.env.DATABASE_URL)return NextResponse.json({error:'PostgreSQL is not configured.'},{status:503});
   return NextResponse.json(await syncFromPostgres());
  }
  if(body?.action==='note'){
   const id=Number(body.alert_id),text=typeof body.text==='string'?body.text.trim():'',author=typeof body.author==='string'&&body.author.trim()?body.author.trim().slice(0,60):'analyst';
   if(!Number.isInteger(id)||id<1||!text||text.length>1000)return NextResponse.json({error:'Give an alert number and a note of 1–1000 characters.'},{status:400});
   const r=await (await mongo()).collection('case_files').updateOne({_id:`ALERT-${id}` as any},{$push:{notes:{author,text,at:new Date()}} as any});
   if(!r.matchedCount)return NextResponse.json({error:`No case file ALERT-${id}. Sync from PostgreSQL first.`},{status:404});
   return NextResponse.json({ok:true});
  }
  // Read-only queries only: find, aggregate (without $out/$merge), countDocuments and distinct.
  const collection=String(body?.collection??''),op=String(body?.op??''),text=typeof body?.query==='string'?body.query:'';
  if(!COLLECTIONS.includes(collection)||!OPS.includes(op))return NextResponse.json({error:'Unknown collection or operation.'},{status:400});
  if(text.length>20000)return NextResponse.json({error:'Query is too long.'},{status:400});
  let q:any;try{q=parse(text.trim()||(op==='aggregate'?'[]':'{}'))}catch(e){return NextResponse.json({error:`Invalid JSON: ${errorMessage(e)}`},{status:400});}
  const c=(await mongo()).collection(collection);
  const started=performance.now();let result:unknown;
  if(op==='find'){const [filter,projection]=Array.isArray(q)?q:[q,undefined];result=await c.find(filter??{},{projection,maxTimeMS:10000}).limit(200).toArray();}
  else if(op==='aggregate'){
   if(!Array.isArray(q))return NextResponse.json({error:'An aggregation pipeline is a JSON array of stages.'},{status:400});
   if(q.some(s=>s&&typeof s==='object'&&('$out' in s||'$merge' in s)))return NextResponse.json({error:'$out and $merge write data and are not allowed here.'},{status:400});
   result=await c.aggregate(q,{maxTimeMS:10000}).limit(200).toArray();
  }
  else if(op==='countDocuments')result=await c.countDocuments(q??{},{maxTimeMS:10000});
  else{if(typeof q!=='string')return NextResponse.json({error:'For distinct, give a field name in quotes, e.g. "rule_code".'},{status:400});result=await c.distinct(q);}
  return NextResponse.json({result:out(result),ms:Math.round(performance.now()-started)});
 }catch(e){return NextResponse.json({error:errorMessage(e)},{status:500});}
}
