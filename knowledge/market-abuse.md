# Market conduct concepts

## Wash trading
Wash trading is trading in which there is no real change of beneficial ownership: the same party, or parties acting together, is effectively on both sides of the trade. It creates a false impression of volume, liquidity or price. Typical red flags are offsetting buys and sells in the same instrument within a short window, matching price and quantity, and counterparties that share an owner or control group. Market regulators generally treat it as a form of market manipulation.

## Self-trade
A self-trade is an execution where one account is both the buyer and the seller. It is the simplest form of wash trade. It can happen by accident when independent strategies cross each other, so exchanges commonly offer self-trade prevention, and surveillance teams review the intent and the pattern.

## Linked accounts and entity groups
Accounts that belong to the same entity group are treated as linked, meaning under common ownership or control. In this system the link is the entity_group column of the accounts table. A trade between two accounts in one group moves no economic risk outside the group.

## Order cancellation bursts, spoofing and layering
A burst of many cancellations in a short time can be a sign of spoofing or layering: placing orders with no intention of executing them in order to mislead others about supply or demand. A cancellation burst alone does not prove spoofing, because market makers cancel frequently for legitimate reasons. It is a trigger for review.

## Alert review
An alert is evidence that a rule threshold was crossed, not proof of misconduct. A reviewer usually checks the accounts involved and their entity groups, the executions and orders around the alert time, the measured value against the threshold, and any earlier alerts. The outcome and the reasoning are written in the resolution note.
