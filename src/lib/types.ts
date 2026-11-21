export type Account = { account_id: number; trader_name: string; entity_group: string; status: 'Active' | 'Restricted' };
export type Order = { order_id: number; trader_name: string; symbol: string; side: 'BUY' | 'SELL'; price: string; quantity: number; status: string; created_at: string };
export type Execution = { execution_id: number; symbol: string; buy_name: string; sell_name: string; price: string; quantity: number; executed_at: string };
export type Alert = { alert_id: number; rule_code: string; primary_name: string; related_name: string | null; symbol: string | null; metric_value: string; threshold_value: string; status: string; resolution_note: string | null; created_at: string };
export type Rule = { rule_id: number; rule_code: string; description: string; window_seconds: number; threshold_value: string; is_enabled: boolean; updated_at: string };
