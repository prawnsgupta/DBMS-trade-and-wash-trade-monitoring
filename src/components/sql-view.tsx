'use client';
import { useCallback,useEffect,useRef,useState } from 'react';
import { Badge,Button,Card,CardHead,Empty,PageTitle } from '@/components/ui';
type Result={command:string|null;rowCount:number|null;fields:string[];rows:Record<string,unknown>[];truncated:boolean};
type Failure={message:string;code?:string;position?:number;detail?:string;hint?:string;where?:string};
type Run={sql:string;ok:boolean;committed?:boolean;results?:Result[];error?:Failure;notices:string[];ms:number};
const HISTORY_KEY='sentinel.sql.history';

const EXAMPLES:[string,string][]=[
 ['Browse accounts','SELECT * FROM accounts ORDER BY account_id;'],
 ['Alerts with trader names (JOIN)',`SELECT a.alert_id, a.rule_code, p.trader_name AS primary_trader,
       r.trader_name AS related_trader, a.symbol, a.metric_value, a.threshold_value, a.status
FROM trade_alerts a
JOIN accounts p ON p.account_id = a.primary_account_id
LEFT JOIN accounts r ON r.account_id = a.related_account_id
ORDER BY a.alert_id DESC;`],
 ['Rolling volume (window functions)',`SELECT execution_id, symbol, executed_at, quantity,
       SUM(quantity) OVER (PARTITION BY symbol ORDER BY executed_at
         RANGE BETWEEN interval '90 seconds' PRECEDING AND CURRENT ROW) AS rolling_qty,
       LAG(sell_account_id) OVER (PARTITION BY symbol ORDER BY executed_at) AS prior_seller
FROM executions
ORDER BY symbol, executed_at;`],
 ['Fire the self-trade trigger (try as dry run)',`-- Meridian Markets trades with itself; the AFTER INSERT trigger raises an alert and restricts it.
WITH acct AS (SELECT account_id FROM accounts WHERE trader_name = 'Meridian Markets'),
buy AS (INSERT INTO orders(account_id, symbol, side, price, quantity, status)
        SELECT account_id, 'MSFT', 'BUY', 415.30, 20, 'FILLED' FROM acct RETURNING order_id, account_id),
sell AS (INSERT INTO orders(account_id, symbol, side, price, quantity, status)
         SELECT account_id, 'MSFT', 'SELL', 415.30, 20, 'FILLED' FROM acct RETURNING order_id)
INSERT INTO executions(symbol, buy_order_id, sell_order_id, buy_account_id, sell_account_id, price, quantity)
SELECT 'MSFT', buy.order_id, sell.order_id, buy.account_id, buy.account_id, 415.30, 20 FROM buy, sell
RETURNING execution_id;

SELECT alert_id, rule_code, primary_account_id, metric_value FROM trade_alerts ORDER BY alert_id DESC LIMIT 3;
SELECT account_id, trader_name, status FROM accounts WHERE trader_name = 'Meridian Markets';`],
 ['Restricted account is blocked',`INSERT INTO orders(account_id, symbol, side, price, quantity)
SELECT account_id, 'NVDA', 'BUY', 134.21, 10 FROM accounts WHERE trader_name = 'Legacy Restricted';`],
 ['Executions are immutable',`UPDATE executions SET quantity = quantity
WHERE execution_id = (SELECT min(execution_id) FROM executions);`],
 ['Query plan (EXPLAIN ANALYZE)',`EXPLAIN ANALYZE
SELECT * FROM executions WHERE symbol = 'NVDA' ORDER BY executed_at DESC LIMIT 10;`],
 ['Triggers in the database',`SELECT event_object_table AS table_name, trigger_name, action_timing, event_manipulation
FROM information_schema.triggers
ORDER BY 1, 2;`],
 ['Find wash rings (recursive CTE)',`-- Every trading loop in the last hour, per instrument, including ones below the alert threshold.
SELECT s.symbol, f.*
FROM instruments s
CROSS JOIN LATERAL find_wash_rings(s.symbol, clock_timestamp() - interval '1 hour', clock_timestamp()) f
ORDER BY f.ring_volume DESC;`],
 ['Rows per table',`SELECT relname AS table_name, n_live_tup AS approx_rows
FROM pg_stat_user_tables ORDER BY relname;`]
];

const cell=(v:unknown)=>v===null||v===undefined?'NULL':typeof v==='object'?JSON.stringify(v):String(v);
// PostgreSQL reports an error position as a 1-based character offset into the submitted text.
function locate(sql:string,position:number){const before=sql.slice(0,position-1);const line=before.split('\n').length;const column=position-1-before.lastIndexOf('\n');return {line,column,text:sql.split('\n')[line-1]??''};}
function summary(r:Result){const n=r.rowCount??r.rows.length;if(r.fields.length)return `${n} row${n===1?'':'s'}`;return r.rowCount===null?'done':`${n} row${n===1?'':'s'} affected`;}

export function SqlView(){const [sql,setSql]=useState(EXAMPLES[0][1]);const [commit,setCommit]=useState(true);const [busy,setBusy]=useState(false);const [run,setRun]=useState<Run|null>(null);const [problem,setProblem]=useState('');const [tables,setTables]=useState<{table_name:string;columns:string}[]>([]);const [history,setHistory]=useState<string[]>([]);const box=useRef<HTMLTextAreaElement>(null);
 const loadTables=useCallback(async()=>{try{const r=await fetch('/api/sql');const j=await r.json();if(!r.ok)throw Error(j.error);setTables(j.tables)}catch(e){setProblem(e instanceof Error?e.message:'Request failed')}},[]);
 useEffect(()=>{loadTables();try{setHistory(JSON.parse(localStorage.getItem(HISTORY_KEY)||'[]'))}catch{}},[loadTables]);
 async function execute(){
  const el=box.current;const selection=el&&el.selectionStart!==el.selectionEnd?sql.slice(el.selectionStart,el.selectionEnd):'';
  const text=(selection||sql).trim();if(!text||busy)return;
  setBusy(true);setProblem('');
  try{const r=await fetch('/api/sql',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sql:text,commit})});const j=await r.json();if(!r.ok)throw Error(j.error);setRun({...j,sql:text});
   const next=[text,...history.filter(h=>h!==text)].slice(0,20);setHistory(next);localStorage.setItem(HISTORY_KEY,JSON.stringify(next));
   if(j.ok&&j.committed)loadTables();}
  catch(e){setProblem(e instanceof Error?e.message:'Request failed')}finally{setBusy(false)}}
 const load=(text:string)=>{setSql(text);box.current?.focus()};
 const where=run?.error?.position?locate(run.sql,run.error.position):null;

 return <><PageTitle eyebrow="DATABASE / SQL CONSOLE" title="SQL console" description="Run any SQL against the live PostgreSQL database. Every run is one transaction: an error rolls the whole run back."/>
 <div className="grid grid-cols-[minmax(0,1fr)] gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,.65fr)]"><div className="min-w-0 space-y-5">
  <Card><div className="p-4"><textarea ref={box} value={sql} onChange={e=>setSql(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();execute()}}} spellCheck={false} aria-label="SQL" rows={11} className="mono w-full resize-y rounded-lg border border-white/10 bg-ink p-4 text-[12px] leading-6 text-copy outline-none focus:border-blue-400/50"/>
   <div className="mt-3 flex flex-wrap items-center justify-between gap-3"><div className="flex rounded-lg border border-white/10 p-0.5 text-[11px] font-bold">{([[true,'Save changes'],[false,'Dry run (roll back)']] as const).map(([v,label])=><button key={label} onClick={()=>setCommit(v)} className={`rounded-md px-3 py-1.5 transition ${commit===v?(v?'bg-accent/20 text-blue-200':'bg-warning/15 text-warning'):'text-slate-500 hover:text-copy'}`}>{label}</button>)}</div>
    <div className="flex items-center gap-3"><span className="mono text-[10px] text-slate-500">CTRL+ENTER · RUNS SELECTION IF ANY</span><Button disabled={busy||!sql.trim()} onClick={execute}>{busy?'Running…':'Run'}</Button></div></div></div></Card>
  {problem&&<div className="rounded-xl border border-alert/20 bg-alert/10 px-4 py-3 text-sm text-red-200">{problem}</div>}
  {run&&!run.ok&&run.error&&<Card><CardHead title="Error · nothing was saved" meta={`${run.error.code?`SQLSTATE ${run.error.code} · `:''}${run.ms} MS`}/><div className="space-y-3 p-5"><p className="mono text-sm text-red-300">{run.error.message}</p>
   {where&&<pre className="mono overflow-x-auto rounded-lg bg-ink p-3 text-[11px] leading-5 text-slate-300">{`line ${where.line}: ${where.text}\n${' '.repeat(`line ${where.line}: `.length+where.column-1)}^`}</pre>}
   {(['detail','hint','where'] as const).map(k=>run.error![k]&&<p key={k} className="text-xs text-slate-400"><span className="mr-2 font-bold uppercase tracking-wider text-slate-500">{k}</span>{run.error![k]}</p>)}</div></Card>}
  {run?.ok&&<div className="flex flex-wrap items-center gap-2 text-xs text-slate-400"><Badge tone={run.committed?'green':'amber'}>{run.committed?'COMMITTED':'ROLLED BACK · DRY RUN'}</Badge><span className="mono">{run.results!.length} statement{run.results!.length===1?'':'s'} · {run.ms} ms</span></div>}
  {!!run?.notices.length&&<Card className="p-4">{run.notices.map((n,i)=><div key={i} className="mono text-[11px] text-blue-200">{n}</div>)}</Card>}
  {run?.ok&&run.results!.map((r,i)=><Card key={i}><CardHead title={`${i+1}. ${r.command??'Statement'}`} meta={summary(r).toUpperCase()+(r.truncated?' · FIRST 500 SHOWN':'')}/>{r.fields.length?<div className="scrollbar max-h-[460px] overflow-auto"><table className="w-full text-left text-xs"><thead className="sticky top-0 bg-panel text-[10px] tracking-wider text-slate-500"><tr>{r.fields.map((f,j)=><th key={j} className="mono whitespace-nowrap px-4 py-2.5 font-semibold">{f}</th>)}</tr></thead><tbody>{r.rows.map((row,j)=><tr key={j} className="border-t border-white/[.05]">{r.fields.map((f,k)=><td key={k} title={cell(row[f])} className={`mono max-w-[360px] truncate whitespace-nowrap px-4 py-2 ${row[f]===null?'text-slate-600':'text-slate-300'}`}>{cell(row[f])}</td>)}</tr>)}</tbody></table>{!r.rows.length&&<Empty>No rows</Empty>}</div>:<div className="px-5 py-3 text-xs text-slate-400">{summary(r)}</div>}</Card>)}
  {!run&&!problem&&<Card><Empty>Write SQL or pick an example, then press Run</Empty></Card>}</div>
 <div className="space-y-5"><Card><CardHead title="Examples" meta="CLICK TO LOAD"/><div className="divide-y divide-white/[.05]">{EXAMPLES.map(([label,text])=><button key={label} onClick={()=>load(text)} className="block w-full px-5 py-2.5 text-left text-xs text-slate-300 transition hover:bg-white/[.03] hover:text-copy">{label}</button>)}</div></Card>
  <Card><CardHead title="Tables" meta={String(tables.length)}/><div className="scrollbar max-h-[320px] divide-y divide-white/[.05] overflow-auto">{tables.map(t=><button key={t.table_name} onClick={()=>load(`SELECT * FROM ${t.table_name} LIMIT 50;`)} title={t.columns} className="block w-full px-5 py-2.5 text-left transition hover:bg-white/[.03]"><div className="mono text-[11px] text-blue-300">{t.table_name}</div><div className="mono mt-1 truncate text-[9px] text-slate-500">{t.columns}</div></button>)}</div></Card>
  <Card><CardHead title="History" meta="THIS BROWSER"/><div className="scrollbar max-h-[260px] divide-y divide-white/[.05] overflow-auto">{history.map((h,i)=><button key={i} onClick={()=>load(h)} title={h} className="mono block w-full truncate px-5 py-2 text-left text-[10px] text-slate-400 transition hover:bg-white/[.03] hover:text-copy">{h.replace(/\s+/g,' ')}</button>)}{!history.length&&<Empty>No queries yet</Empty>}</div></Card>
  <p className="px-1 text-[11px] leading-5 text-slate-500">Save changes writes to the database. Dry run executes everything, triggers included, then rolls back. Each run has a 15 second timeout. To undo everything, run <span className="mono">scripts\db.ps1 reset</span>.</p></div></div></>}
