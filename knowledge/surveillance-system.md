# How this surveillance system works

## Data model and relationships
The database has seven business tables. accounts holds traders, their entity_group and status (Active or Restricted). instruments holds tradable symbols with tick and lot size. orders references accounts and instruments. executions references two orders (buy and sell), two accounts and one instrument. surveillance_rules holds the configurable window and threshold of each rule. trade_alerts references a rule, a primary account, an optional related account and an instrument. account_restrictions references the restricted account and the alert that caused it. A separate table, rag_documents, stores the text and embeddings used by the assistant.

## SELF_TRADE rule behaviour
The SELF_TRADE rule runs in an AFTER INSERT trigger on executions. It raises an alert when the buy account and the sell account are the same and the executed quantity is at least threshold_value. The window_seconds setting of this rule is not used by the trigger. The account is then restricted.

## WASH_CYCLE rule behaviour
The WASH_CYCLE rule runs in the same AFTER INSERT trigger on executions. It applies only when the buyer and seller share an entity_group. It sums executed quantity of that instrument, over the last window_seconds, for executions involving any account of the group, using a window function with a RANGE frame. It raises an alert when that rolling quantity is at least threshold_value and either more than one execution is in the window or the new execution alone reaches the threshold. Both the buying and selling accounts are restricted. Because one account belongs to its own group, a large self-trade can raise both a SELF_TRADE and a WASH_CYCLE alert.

## CANCEL_SPIKE rule behaviour
The CANCEL_SPIKE rule runs in an AFTER UPDATE trigger on orders when an order changes from OPEN to CANCELLED. It counts the account's cancelled orders that were created within the last window_seconds. When the count is at least threshold_value it raises an alert and restricts the account. Cancellations made by enforcement itself are excluded using the session setting app.enforcement_cancel.

## Account restriction and enforcement
The function restrict_account_for_alert locks the account row, inserts a row in account_restrictions, sets the account status to Restricted and cancels all of its OPEN orders. A partial unique index allows only one active restriction per account. While an account is Restricted, the BEFORE INSERT trigger guard_new_order rejects any new order from it with SQL state 55000. It also rejects orders for inactive or unknown instruments.

## Resolving alerts and lifting restrictions
Resolving an alert sets its status to RESOLVED with a resolution note and time. Resolving an alert does not lift the restriction. Lifting a restriction is a separate action that requires a lift note; the account returns to Active only when it has no other active restriction. Both actions are done on the Alerts page.

## Immutability and audit history
Triggers block UPDATE and DELETE on executions, and block DELETE on trade_alerts and account_restrictions. This keeps the audit history intact. Alerts and restrictions can still be updated so they can be resolved or lifted. TRUNCATE is not covered by these row-level triggers.

## Transactions and concurrency
The scenario simulator runs each scenario in one database transaction. It locks account rows with SELECT ... FOR UPDATE in account_id order, and the order guard trigger also locks the account row. Alerts and restrictions created by triggers commit or roll back together with the trade that caused them, which shows atomicity.
