import { NextResponse } from 'next/server';
import { errorMessage, transaction } from '@/lib/db';
import { demoSimulate } from '@/lib/demo';
export const dynamic='force-dynamic';
export async function POST(req:Request){
  try{
    const {scenario='normal'}=await req.json() as {scenario:string};
    if(!process.env.DATABASE_URL){const result=demoSimulate(scenario);return NextResponse.json(result,{status:'error' in result?400:200});}
    const result=await transaction(async client=>{
      const accounts=(await client.query("SELECT account_id,trader_name,entity_group,status FROM accounts ORDER BY account_id")).rows;
      const active=accounts.filter(a=>a.status==='Active');
      const acct=(name:string)=>accounts.find(a=>a.trader_name===name)!;
      const instrument='NVDA';
      const lockAccounts=async(ids:number[])=>{await client.query('SELECT account_id FROM accounts WHERE account_id=ANY($1::bigint[]) ORDER BY account_id FOR UPDATE',[ids]);};
      const addOrder=async(account:number,side:'BUY'|'SELL',price:number,qty:number,symbol=instrument)=>{
        const r=await client.query("INSERT INTO orders(account_id,symbol,side,price,quantity) VALUES($1,$2,$3,$4,$5) RETURNING order_id",[account,symbol,side,price,qty]);return Number(r.rows[0].order_id);
      };
      let message='';
      if(scenario==='restricted'){
        await addOrder(Number(acct('Legacy Restricted').account_id),'BUY',134.21,10);
      } else if(scenario==='cancel_spike'){
        const a=acct('Atlas Quant');
        await lockAccounts([Number(a.account_id)]);
        const ids:number[]=[];
        for(let i=0;i<6;i++)ids.push(await addOrder(Number(a.account_id),'BUY',415.31+i*.01,10,'MSFT'));
        for(const id of ids)await client.query("UPDATE orders SET status='CANCELLED' WHERE order_id=$1 AND status='OPEN'",[id]);
        message='Six rapid order cancellations submitted; the database cancel-spike trigger evaluates the rolling threshold.';
      } else if(scenario==='wash'){
        const a=acct('Northstar Capital'),b=acct('Northstar Arbitrage');
        await lockAccounts([Number(a.account_id),Number(b.account_id)]);
        const buy=await addOrder(Number(a.account_id),'BUY',134.20,300);
        const sell=await addOrder(Number(b.account_id),'SELL',134.20,300);
        await client.query("UPDATE orders SET status='FILLED' WHERE order_id=ANY($1::bigint[])",[[buy,sell]]);
        await client.query("INSERT INTO executions(symbol,buy_order_id,sell_order_id,buy_account_id,sell_account_id,price,quantity) VALUES($1,$2,$3,$4,$5,$6,$7)",[instrument,buy,sell,a.account_id,b.account_id,134.20,300]);
        message='Linked-entity execution inserted; PostgreSQL evaluated the sliding window and restriction triggers.';
      } else if(scenario==='self_trade'){
        const a=acct('Cedar Ridge Trading');
        await lockAccounts([Number(a.account_id)]);
        const buy=await addOrder(Number(a.account_id),'BUY',227.51,25,'AAPL');
        const sell=await addOrder(Number(a.account_id),'SELL',227.51,25,'AAPL');
        await client.query("UPDATE orders SET status='FILLED' WHERE order_id=ANY($1::bigint[])",[[buy,sell]]);
        await client.query("INSERT INTO executions(symbol,buy_order_id,sell_order_id,buy_account_id,sell_account_id,price,quantity) VALUES($1,$2,$3,$4,$5,$6,$7)",[ 'AAPL',buy,sell,a.account_id,a.account_id,227.51,25]);
        message='Same-account execution submitted; PostgreSQL self-trade control ran.';
      } else {
        const a=active.find(x=>x.trader_name==='Meridian Markets')!, b=active.find(x=>x.trader_name==='Cedar Ridge Trading')!;
        await lockAccounts([Number(a.account_id),Number(b.account_id)]);
        const buy=await addOrder(Number(a.account_id),'BUY',226.50,40,'AAPL');
        const sell=await addOrder(Number(b.account_id),'SELL',226.50,40,'AAPL');
        await client.query("UPDATE orders SET status='FILLED' WHERE order_id=ANY($1::bigint[])",[[buy,sell]]);
        await client.query("INSERT INTO executions(symbol,buy_order_id,sell_order_id,buy_account_id,sell_account_id,price,quantity) VALUES($1,$2,$3,$4,$5,$6,$7)",[ 'AAPL',buy,sell,a.account_id,b.account_id,226.50,40]);
        message='Normal order pair matched and recorded.';
      }
      return {message};
    });
    return NextResponse.json(result);
  }catch(e){return NextResponse.json({error:errorMessage(e)}, {status:400});}
}
