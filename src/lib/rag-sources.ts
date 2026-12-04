// Builds the text documents that the assistant can retrieve: knowledge notes,
// schema definitions and one readable sentence-style document per database record.
import { readFile,readdir } from 'node:fs/promises';
import path from 'node:path';
import { query } from '@/lib/db';
export type SourceDoc={key:string;type:'knowledge'|'schema'|'record';title:string;content:string};

async function knowledgeDocs():Promise<SourceDoc[]>{
 const dir=path.join(process.cwd(),'knowledge');
 const files=(await readdir(dir)).filter(f=>f.endsWith('.md')).sort();
 const docs=await Promise.all(files.map(async file=>{
  const sections=(await readFile(path.join(dir,file),'utf8')).split(/^## /m).slice(1);
  return sections.map(section=>{const [heading,...body]=section.split('\n');return {key:`knowledge:${file}:${heading.trim()}`,type:'knowledge' as const,title:heading.trim(),content:body.join('\n').trim()};});
 }));
 return docs.flat();
}

async function schemaDocs():Promise<SourceDoc[]>{
 const sql=(await Promise.all(['schema.sql','ring.sql'].map(f=>readFile(path.join(process.cwd(),f),'utf8').catch(()=>'')))).join('\n').replace(/\r\n/g,'\n');
 const docs:SourceDoc[]=[];
 const add=(kind:string,name:string,content:string)=>docs.push({key:`schema:${kind}:${name}`,type:'schema',title:`SQL ${kind} ${name}`,content:content.trim()});
 for(const m of sql.matchAll(/^CREATE TABLE IF NOT EXISTS (\w+) \([\s\S]*?^\);/gm))add('table',m[1],m[0]);
 for(const m of sql.matchAll(/^CREATE OR REPLACE FUNCTION (\w+)\([\s\S]*?\$\$;/gm))add('function',m[1],m[0]);
 const lines=(pattern:RegExp)=>[...sql.matchAll(pattern)].map(m=>m[0]).join('\n');
 add('indexes','all',lines(/^CREATE (?:UNIQUE )?INDEX .*;$/gm));
 add('triggers','all',lines(/^CREATE TRIGGER .*;$/gm));
 return docs;
}

const ts=(column:string)=>`to_char(${column} AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS "UTC"')`;
// Each statement returns (id, title, content). Only the newest orders and executions are indexed.
const RECORDS:[string,string][]=[
 ['account',`SELECT a.account_id AS id, format('Account %s: %s',a.account_id,a.trader_name) AS title,
   format('Account %s (ACCT-%s) trader "%s", entity group %s, status %s. Orders: %s total, %s open, %s filled, %s cancelled. Executions involving it: %s. Alerts naming it: %s. Active restrictions: %s.',
    a.account_id,a.account_id,a.trader_name,a.entity_group,a.status,
    (SELECT count(*) FROM orders o WHERE o.account_id=a.account_id),
    (SELECT count(*) FROM orders o WHERE o.account_id=a.account_id AND o.status='OPEN'),
    (SELECT count(*) FROM orders o WHERE o.account_id=a.account_id AND o.status='FILLED'),
    (SELECT count(*) FROM orders o WHERE o.account_id=a.account_id AND o.status='CANCELLED'),
    (SELECT count(*) FROM executions e WHERE a.account_id IN (e.buy_account_id,e.sell_account_id)),
    (SELECT count(*) FROM trade_alerts t WHERE a.account_id IN (t.primary_account_id,t.related_account_id)),
    (SELECT count(*) FROM account_restrictions x WHERE x.account_id=a.account_id AND x.is_active)) AS content
  FROM accounts a`],
 ['alert',`SELECT t.alert_id AS id, format('Alert %s: %s on %s',t.alert_id,t.rule_code,p.trader_name) AS title,
   format('Alert %s (ALERT-%s) raised by rule %s at %s on instrument %s. Primary account: %s (account %s, group %s). Related account: %s. Measured value %s against threshold %s. Status %s. Resolution note: %s. Restrictions caused by this alert: %s.',
    t.alert_id,t.alert_id,t.rule_code,${ts('t.created_at')},COALESCE(t.symbol,'none'),p.trader_name,p.account_id,p.entity_group,
    COALESCE(r.trader_name||' (account '||r.account_id||', group '||r.entity_group||')','none'),t.metric_value,t.threshold_value,t.status,COALESCE(t.resolution_note,'none'),
    COALESCE((SELECT string_agg(format('restriction %s on %s (%s)',x.restriction_id,a.trader_name,CASE WHEN x.is_active THEN 'active' ELSE 'lifted' END),'; ' ORDER BY x.restriction_id) FROM account_restrictions x JOIN accounts a USING(account_id) WHERE x.source_alert_id=t.alert_id),'none')) AS content
  FROM trade_alerts t JOIN accounts p ON p.account_id=t.primary_account_id LEFT JOIN accounts r ON r.account_id=t.related_account_id
  ORDER BY t.alert_id DESC LIMIT 200`],
 ['restriction',`SELECT x.restriction_id AS id, format('Restriction %s on %s',x.restriction_id,a.trader_name) AS title,
   format('Restriction %s on account %s "%s", caused by alert %s. Reason: %s. Currently %s. Created %s. Lifted: %s. Lift note: %s.',
    x.restriction_id,a.account_id,a.trader_name,x.source_alert_id,x.reason,CASE WHEN x.is_active THEN 'active' ELSE 'lifted' END,
    ${ts('x.created_at')},COALESCE(${ts('x.lifted_at')},'not lifted'),COALESCE(x.lift_note,'none')) AS content
  FROM account_restrictions x JOIN accounts a USING(account_id) ORDER BY x.restriction_id DESC LIMIT 200`],
 ['rule',`SELECT rule_id AS id, format('Rule %s configuration',rule_code) AS title,
   format('Surveillance rule %s (rule %s): %s. Current window %s seconds, threshold %s, %s.',rule_code,rule_id,description,window_seconds,threshold_value,CASE WHEN is_enabled THEN 'enabled' ELSE 'disabled' END) AS content
  FROM surveillance_rules`],
 ['instrument',`SELECT symbol AS id, format('Instrument %s',symbol) AS title,
   format('Instrument %s: tick size %s, lot size %s, %s.',symbol,tick_size,lot_size,CASE WHEN is_active THEN 'active' ELSE 'inactive' END) AS content
  FROM instruments`],
 ['execution',`SELECT e.execution_id AS id, format('Execution %s: %s',e.execution_id,e.symbol) AS title,
   format('Execution %s (EXE-%s) at %s: %s (account %s) bought %s %s from %s (account %s) at price %s. Buy order %s, sell order %s.',
    e.execution_id,e.execution_id,${ts('e.executed_at')},b.trader_name,b.account_id,e.quantity,e.symbol,s.trader_name,s.account_id,e.price,e.buy_order_id,e.sell_order_id) AS content
  FROM executions e JOIN accounts b ON b.account_id=e.buy_account_id JOIN accounts s ON s.account_id=e.sell_account_id
  ORDER BY e.execution_id DESC LIMIT 200`],
 ['order',`SELECT o.order_id AS id, format('Order %s: %s %s',o.order_id,o.side,o.symbol) AS title,
   format('Order %s (ORD-%s) by %s (account %s): %s %s %s at price %s, status %s, created %s.',
    o.order_id,o.order_id,a.trader_name,a.account_id,o.side,o.quantity,o.symbol,o.price,o.status,${ts('o.created_at')}) AS content
  FROM orders o JOIN accounts a USING(account_id) ORDER BY o.order_id DESC LIMIT 200`]
];

export async function collectSources():Promise<SourceDoc[]>{
 const records=await Promise.all(RECORDS.map(async([kind,sql])=>(await query<{id:string;title:string;content:string}>(sql)).rows.map(r=>({key:`${kind}:${r.id}`,type:'record' as const,title:r.title,content:r.content}))));
 return [...await knowledgeDocs(),...await schemaDocs(),...records.flat()];
}

// Computed fresh for every question so totals and current states are exact,
// which similarity search over individual records cannot guarantee.
export async function liveSnapshot():Promise<string>{
 const r=await query<{snapshot:string}>(`SELECT concat_ws(E'\\n',
  format('Totals: %s accounts, %s orders, %s executions, %s alerts (%s open), %s active restrictions.',
   (SELECT count(*) FROM accounts),(SELECT count(*) FROM orders),(SELECT count(*) FROM executions),(SELECT count(*) FROM trade_alerts),
   (SELECT count(*) FROM trade_alerts WHERE status='OPEN'),(SELECT count(*) FROM account_restrictions WHERE is_active)),
  'Accounts: '||(SELECT string_agg(format('%s %s [group %s, %s]',account_id,trader_name,entity_group,status),'; ' ORDER BY account_id) FROM (SELECT * FROM accounts ORDER BY account_id LIMIT 50) a),
  E'Restricted accounts and the cause of each:
'||COALESCE((SELECT string_agg(format('- %s: %s',a.trader_name,
     COALESCE(format('%s (alert %s, rule %s)',x.reason,t.alert_id,t.rule_code),'no restriction record or alert exists; the account status was set directly')),E'
' ORDER BY a.account_id)
   FROM accounts a LEFT JOIN account_restrictions x ON x.account_id=a.account_id AND x.is_active LEFT JOIN trade_alerts t ON t.alert_id=x.source_alert_id
   WHERE a.status='Restricted'),'- none'),
  'Alerts per rule: '||COALESCE((SELECT string_agg(format('%s=%s',rule_code,n),', ') FROM (SELECT rule_code,count(*) n FROM trade_alerts GROUP BY rule_code ORDER BY rule_code) c),'none'),
  'Newest open alerts: '||COALESCE((SELECT string_agg(format('alert %s %s on account %s',alert_id,rule_code,primary_account_id),'; ' ORDER BY alert_id DESC) FROM (SELECT * FROM trade_alerts WHERE status='OPEN' ORDER BY alert_id DESC LIMIT 15) o),'none'),
  'Rules: '||(SELECT string_agg(format('%s window %ss threshold %s %s',rule_code,window_seconds,threshold_value,CASE WHEN is_enabled THEN 'enabled' ELSE 'disabled' END),'; ' ORDER BY rule_id) FROM surveillance_rules)
 ) AS snapshot`);
 return r.rows[0].snapshot;
}
