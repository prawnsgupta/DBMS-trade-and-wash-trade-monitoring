# SENTINEL — Trade and Wash-Trade Surveillance Engine
### Database Management Systems Lab (CD252IA) · Project Report and Viva Guide · Department of CSE, RVCE

> **How to use this document.** Part A is the project report, written section by section against the 11 evaluation components. Part B is your preparation: how to run everything, how to execute SQL and NoSQL queries live, the demo script, and likely viva questions with answers. Diagrams are in `docs/diagrams/`, screenshots and query outputs in `docs/screens/`.

---

## 0. Rubric map — where each evaluation component is covered

| # | Component (marks) | Covered in | Evidence in the project |
|---|---|---|---|
| 1 | Synopsis: literature survey, problem statement, file (5) | §1 | This report |
| 2 | Requirement specification: SW/HW, functional and non-functional (5) | §2 | `package.json`, `scripts/db.ps1`, `scripts/mongo.ps1` |
| 3 | ER diagram and schema (6 + 4 viva) | §3 | `docs/diagrams/er-diagram.png`, `relational-schema.png`, `schema.sql`, `ring.sql`, `constraints.sql` |
| 4 | Test: query write-up (5), SQL execution (10), NoSQL execution (5) | §6, Part B | `sql/queries.sql` (19 queries), `nosql/queries.js` (17 queries), SQL and NoSQL pages |
| 5 | DFD levels 0, 1, 2 (6 + 4 viva) | §4 | `dfd-level0.png`, `dfd-level1.png`, `dfd-level2-detect.png` |
| 6 | Normalization 1NF–BCNF (6 + 4 viva) | §5 | `normalization.png`, `constraints.sql` |
| 7 | Midterm report (20) | §1–§5 | This report |
| 8 | Forms, security and validation (6 + 4 viva) | §7 | Alerts, Rules, SQL, NoSQL pages; API validation; DB constraints; roles |
| 9 | Demo and draft report, SQL + NoSQL integration (30) | §8, Part B demo script | Running app, 10 pages |
| 10 | Innovative experiment: societal concern, recent trends, automation (10) | §9 | Wash-ring graph detection, RAG assistant, triggers |
| 11 | Demo and final report formatting (10) | Whole document | Printable PDF/DOCX in `docs/` |

---

# PART A — PROJECT REPORT

## 1. Synopsis

### 1.1 Introduction
Stock markets depend on trust that prices and volumes reflect real buying and selling. **Market manipulation** breaks that trust. Three common forms are:

- **Wash trading:** the same person, or people acting together, is on both sides of a trade. Nothing really changes hands, but the market sees fake volume.
- **Self-trading:** one account buys from itself — the simplest wash trade.
- **Spoofing / layering:** placing many orders with no intention to execute them, then cancelling them, to mislead other traders.

Exchanges and brokers must detect these patterns. **Sentinel** is a surveillance engine in which the **database itself enforces the controls**: PostgreSQL triggers check every order and trade the moment it is written, raise alerts, restrict offending accounts and keep a tamper-proof audit trail. A MongoDB document store holds investigation case files, and a local AI assistant (RAG) answers questions about the data.

### 1.2 Literature survey and study of existing systems

| # | Work | What it contributes | Limitation that Sentinel addresses |
|---|---|---|---|
| 1 | **SEBI (PFUTP) Regulations, 2003** — Prohibition of Fraudulent and Unfair Trade Practices relating to the Securities Market | Indian law prohibiting manipulative, synchronised and wash trades | Defines the offence but not how to detect it in real time |
| 2 | **US Securities Exchange Act 1934, §9(a)(1)**; **Commodity Exchange Act §4c(a)** | Prohibit wash sales and matched orders | Same: legal definition only |
| 3 | **EU Market Abuse Regulation (MAR), No. 596/2014** | Requires trading venues to run surveillance and report suspicious orders | Requires surveillance; leaves implementation to firms |
| 4 | **Commercial surveillance platforms** (e.g. Nasdaq SMARTS, NICE Actimize) | Rule-based alerting over trade feeds | Proprietary and costly; rules run in an application layer after the data is stored, so a failure between storing and checking leaves trades unchecked |
| 5 | **Cao, Li, Coleman, Belatreche, McGinnity (2016)**, "Detecting wash trade in financial market using digraphs and dynamic programming", IEEE Trans. Neural Networks and Learning Systems | Models trades as a directed graph; wash trades appear as cycles | Offline analysis, not enforced at write time |
| 6 | **Victor & Weintraud (2021)**, "Detecting and Quantifying Wash Trading on Decentralized Cryptocurrency Exchanges", The Web Conference (WWW) | Finds groups of accounts trading in cycles whose net position change is close to zero | Offline, on blockchain data; no enforcement |
| 7 | **Cong, Li, Tang, Yang**, "Crypto Wash Trading" (NBER working paper 2021; Management Science 2023) | Shows wash trading inflates reported volume on unregulated exchanges heavily | Statistical detection after the fact |
| 8 | **Widom & Ceri (1996)**, *Active Database Systems: Triggers and Rules for Advanced Database Processing* | Event–condition–action rules inside the DBMS | General theory; we apply it to market surveillance |
| 9 | **Lewis et al. (2020)**, "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks", NeurIPS | RAG: retrieve documents, then generate an answer from them | Usually uses a separate vector database; we keep retrieval inside PostgreSQL |
| 10 | **Cormack, Clarke, Büttcher (2009)**, "Reciprocal Rank Fusion outperforms Condorcet and individual rank learning methods", SIGIR | Simple way to merge two rankings | Used here to merge vector and keyword search |

*Check the exact bibliographic details (volume, pages) of items 5–10 before final printing.*

**Limitations of existing systems found in the survey**
1. Checks run **after** data is stored, in application code — a crash or bug between "store" and "check" lets a manipulative trade through unchecked.
2. Detection of wash trading depends on **declared ownership** (same account or same group). Colluding traders use accounts that look unrelated.
3. Audit records can often be edited or deleted by a privileged user.
4. Investigators must write SQL or read raw tables to understand an alert.

### 1.3 Problem statement
> **Design and implement a database-centric trade surveillance system in which PostgreSQL itself validates every order, detects self-trades, linked-entity wash trades, cancellation spikes and collusive wash rings between apparently unrelated accounts in real time, automatically restricts offending accounts inside the same transaction, preserves an immutable audit trail, and supports investigation through SQL, a MongoDB document store and a natural-language assistant grounded in the database.**

### 1.4 Objectives
1. Model accounts, instruments, orders, executions, rules, alerts and restrictions in a normalised relational schema with full integrity constraints.
2. Enforce surveillance rules with **triggers and stored functions**, so no trade can bypass them.
3. Use **window functions** for rolling time-window detection and a **recursive CTE** for graph-based wash-ring detection.
4. Guarantee **atomicity**: a trade, its alert and the account restriction commit or roll back together.
5. Keep execution, alert and restriction history **immutable**.
6. Provide a **NoSQL (MongoDB)** case-file store with aggregation queries for investigators.
7. Provide a **RAG assistant** that answers questions with citations, running entirely locally.
8. Provide a web interface for simulation, review, rule configuration and live SQL/NoSQL querying.

### 1.5 Scope
In scope: equity order and trade surveillance for a single venue; four rules (SELF_TRADE, WASH_CYCLE, CANCEL_SPIKE, WASH_RING); case management; analytics. Out of scope: a real matching engine and live market feed (the simulator generates realistic events), multi-venue surveillance, user login.

---

## 2. Requirement Specification

### 2.1 Hardware requirements

| Item | Minimum | Used / recommended |
|---|---|---|
| Processor | 64-bit, 4 cores | 8+ cores |
| RAM | 8 GB (without the AI assistant: 4 GB) | 16 GB |
| Storage | 10 GB free (AI models ≈ 5.2 GB, MongoDB image ≈ 0.8 GB) | SSD |
| GPU | Not required | NVIDIA RTX 4060 Laptop, 8 GB — speeds up the local LLM |
| Network | Only for first-time downloads | Runs fully offline afterwards |

### 2.2 Software requirements

| Layer | Software | Version | Purpose |
|---|---|---|---|
| OS | Windows 10/11 (also Linux/macOS) | — | Host |
| RDBMS | **PostgreSQL** | 18 (16+ works) | System of record, triggers, functions, views |
| NoSQL | **MongoDB** (Docker image `mongo:7`) | 7 | Case files and audit log |
| Container | Docker Desktop | 4.x / Engine 29 | Runs MongoDB |
| Runtime | Node.js / npm | 22 / 10 | Web server |
| Framework | Next.js (App Router), React | 16.4 / 19 | Pages and API routes |
| Language | TypeScript | 5.7 | Type-safe code |
| Styling | Tailwind CSS | 3.4 | User interface |
| DB drivers | `pg`, `mongodb` | 8 / 6 | Database access |
| AI runtime | Ollama with `llama3.1:8b` and `nomic-embed-text` | — | Local LLM and embeddings for RAG |
| Tools | psql, mongosh, pgAdmin (optional), Git/GitHub, VS Code, Chrome/Edge | — | Development and demo |

### 2.3 Functional requirements

| ID | Requirement |
|---|---|
| FR1 | Store accounts with entity group and status (Active / Restricted). |
| FR2 | Store instruments with tick size, lot size and active flag. |
| FR3 | Accept orders; **reject** orders from restricted accounts or for inactive/unknown instruments. |
| FR4 | Record executions linking a buy order and a sell order. |
| FR5 | Detect **self-trades** (same account on both sides). |
| FR6 | Detect **linked-entity wash cycles**: rolling volume within an entity group over a time window. |
| FR7 | Detect **cancellation spikes** in a rolling window. |
| FR8 | Detect **wash rings**: closed trading loops across unrelated accounts with near-zero net position change. |
| FR9 | On a violation, create an alert, restrict the account(s) and cancel their open orders — in the same transaction. |
| FR10 | Let compliance staff resolve alerts and lift restrictions, each with a mandatory note. |
| FR11 | Let compliance staff change rule windows, thresholds and enable/disable rules, with validation. |
| FR12 | Block UPDATE/DELETE of executions and DELETE of alerts, restrictions and rings (audit trail). |
| FR13 | Show live dashboard counts, order/execution feed and account states. |
| FR14 | Browse every table with columns, constraints, indexes and triggers. |
| FR15 | Run SQL with commit or dry-run (rollback) mode, and show errors with position. |
| FR16 | Sync alerts into MongoDB case files and an audit log; run find/aggregate queries; add investigator notes. |
| FR17 | Answer natural-language questions about the data with cited sources (RAG). |
| FR18 | Simulate scenarios: normal fill, wash burst, self-trade, cancel spike, restricted account, wash ring. |

### 2.4 Non-functional requirements

| Category | Requirement and how it is met |
|---|---|
| Integrity | PK, FK, UNIQUE, CHECK and NOT NULL constraints; composite FKs keep redundant columns consistent |
| Atomicity / consistency | Each scenario runs in one transaction; triggers run inside it; any error rolls everything back |
| Concurrency | Row locks (`SELECT … FOR UPDATE`) in account-id order to avoid deadlocks; trigger locks the account row |
| Auditability | Immutable executions, alerts and rings enforced by triggers |
| Security | Parameterised SQL everywhere; input validation on client, API and database; consoles answer only on localhost; least-privilege roles |
| Performance | Indexes on (symbol, executed_at), partial indexes on open orders and active restrictions; rule checks take well under a millisecond on demo data (see EXPLAIN on the Diagnostics page) |
| Privacy | The AI model runs locally; no trading data leaves the machine |
| Usability | Single-page dashboard, one-click scenarios, example queries on each console |
| Maintainability | Rules stored as data (`surveillance_rules`), so thresholds change without code changes; SQL in separate files |
| Portability | Runs on Windows/Linux/macOS; MongoDB in Docker; setup scripts |

---

## 3. ER Diagram and Relational Schema

### 3.1 Entities and attributes (PK underlined in the diagram)

| Entity | Attributes | Notes |
|---|---|---|
| ACCOUNT | **account_id**, trader_name, entity_group, status, created_at | entity_group = declared owner group |
| INSTRUMENT | **symbol**, tick_size, lot_size, is_active | e.g. NVDA, AAPL, MSFT, TSLA |
| ORDER | **order_id**, side, price, quantity, status, created_at | status OPEN / FILLED / CANCELLED |
| EXECUTION | **execution_id**, price, quantity, executed_at | A trade between a buy and a sell order |
| SURVEILLANCE_RULE | **rule_id**, rule_code (unique), description, window_seconds, threshold_value, is_enabled, updated_at | Rules are data |
| TRADE_ALERT | **alert_id**, metric_value, threshold_value, status, resolution_note, created_at, resolved_at | |
| ACCOUNT_RESTRICTION | **restriction_id**, reason, is_active, created_at, lifted_at, lift_note | |
| WASH_RING | **ring_id**, ring_volume, max_net_ratio, window_seconds, detected_at | Graph-detected loop |

### 3.2 Relationships and cardinalities

| Relationship | Between | Cardinality | Participation |
|---|---|---|---|
| PLACES | ACCOUNT – ORDER | 1 : N | Every order has exactly one account (total on ORDER side) |
| FOR | INSTRUMENT – ORDER | 1 : N | Total on ORDER |
| BUY_FILL / SELL_FILL | ORDER – EXECUTION | 1 : N each | Every execution has one buy and one sell order |
| TRADED_IN | INSTRUMENT – EXECUTION | 1 : N | Total on EXECUTION |
| GENERATES | SURVEILLANCE_RULE – TRADE_ALERT | 1 : N | Every alert comes from one rule |
| FLAGS | ACCOUNT – TRADE_ALERT (primary) | 1 : N | Total on ALERT |
| RELATES | ACCOUNT – TRADE_ALERT (related) | 0..1 : N | Partial (cancel-spike alerts have none) |
| CAUSES | TRADE_ALERT – ACCOUNT_RESTRICTION | 1 : N | Every restriction has a source alert |
| SUBJECT_OF | ACCOUNT – ACCOUNT_RESTRICTION | 1 : N | |
| EVIDENCED_BY | TRADE_ALERT – WASH_RING | 1 : 1 | Only WASH_RING alerts have a ring |
| MEMBER_OF | WASH_RING – ACCOUNT | M : N, attribute *position* | Mapped to table `wash_ring_members` |

![ER diagram (Chen notation)](diagrams/er-diagram.png)

### 3.3 ER-to-relational mapping (the steps the examiner asks about)
1. **Strong entity → table** with its simple attributes; the key becomes the PK (`accounts`, `instruments`, `orders`, …).
2. **1:N relationship → FK on the N side**: `orders.account_id → accounts`, `orders.symbol → instruments`, `trade_alerts.rule_code → surveillance_rules(rule_code)`, `account_restrictions.source_alert_id → trade_alerts`.
3. **Two 1:N relationships to the same table** (BUY_FILL, SELL_FILL) → two FKs: `executions.buy_order_id`, `executions.sell_order_id`.
4. **Optional relationship** (RELATES) → nullable FK `trade_alerts.related_account_id`.
5. **1:1 relationship** (EVIDENCED_BY) → FK with UNIQUE: `wash_rings.alert_id UNIQUE`.
6. **M:N relationship** (MEMBER_OF) → new table `wash_ring_members(ring_id, position, account_id)` whose key combines both sides; the relationship attribute *position* becomes a column.

### 3.4 Relational schema

```
accounts(account_id PK, trader_name, entity_group, status ∈ {Active, Restricted}, created_at)
instruments(symbol PK, tick_size > 0, lot_size > 0, is_active)
orders(order_id PK, account_id FK→accounts, symbol FK→instruments, side ∈ {BUY, SELL},
       price > 0, quantity > 0, status ∈ {OPEN, FILLED, CANCELLED}, created_at)
executions(execution_id PK, symbol FK→instruments, buy_order_id FK→orders, sell_order_id FK→orders,
       buy_account_id FK→accounts, sell_account_id FK→accounts, price > 0, quantity > 0, executed_at,
       CHECK buy_order_id ≠ sell_order_id,
       (buy_order_id, buy_account_id, symbol) FK→orders(order_id, account_id, symbol),
       (sell_order_id, sell_account_id, symbol) FK→orders(order_id, account_id, symbol))
surveillance_rules(rule_id PK, rule_code UNIQUE, description, window_seconds 1..86400,
       threshold_value > 0, is_enabled, updated_at)
trade_alerts(alert_id PK, rule_code FK→surveillance_rules, primary_account_id FK→accounts,
       related_account_id FK→accounts NULL, symbol FK→instruments NULL, metric_value, threshold_value,
       status ∈ {OPEN, RESOLVED}, resolution_note, created_at, resolved_at,
       CHECK (OPEN ⇒ resolved_at NULL) AND (RESOLVED ⇒ resolved_at, note NOT NULL))
account_restrictions(restriction_id PK, account_id FK→accounts, source_alert_id FK→trade_alerts,
       reason, is_active, created_at, lifted_at, lift_note,
       CHECK (active ⇒ lifted_at NULL) AND (lifted ⇒ lifted_at, lift_note NOT NULL),
       UNIQUE (account_id) WHERE is_active        -- at most one active restriction per account)
wash_rings(ring_id PK, alert_id FK→trade_alerts UNIQUE, symbol FK→instruments, members BIGINT[],
       entity_groups TEXT[], ring_volume > 0, max_net_ratio ∈ [0,1], window_seconds, detected_at)
wash_ring_members(ring_id FK→wash_rings, position ≥ 1, account_id FK→accounts,
       PK (ring_id, position), UNIQUE (ring_id, account_id))
rag_documents(doc_id PK, source_key UNIQUE, source_type, title, content, content_hash, embed_model,
       embedding DOUBLE PRECISION[], search_tsv TSVECTOR GENERATED, updated_at)
```

![Relational schema](diagrams/relational-schema.png)

### 3.5 Database objects beyond tables

| Object | Type | Purpose |
|---|---|---|
| `guard_new_order()` + `orders_preinsert_guard` | BEFORE INSERT trigger | Rejects orders from restricted accounts / inactive instruments (SQLSTATE 55000) |
| `detect_execution_surveillance()` | AFTER INSERT trigger on executions | SELF_TRADE and WASH_CYCLE (window function with RANGE frame, LAG/LEAD) |
| `detect_cancel_spike()` | AFTER UPDATE OF status on orders | CANCEL_SPIKE rolling count |
| `find_wash_rings()` | SQL function, recursive CTE | Finds trading cycles in the trade graph |
| `detect_wash_ring()` | AFTER INSERT trigger on executions | WASH_RING alert and restriction |
| `restrict_account_for_alert()` | PL/pgSQL function | Locks account, inserts restriction, sets Restricted, cancels open orders |
| `immutable_audit_row()` | Trigger function | Blocks UPDATE/DELETE on audit tables |
| `wash_ring_members_fill()` | AFTER INSERT trigger on wash_rings | Fills the normalised member table |
| `v_open_alerts`, `v_account_risk`, `inferred_links` | Views | Reporting |
| `rag_search()`, `cosine_similarity()` | SQL functions | Hybrid retrieval for the assistant |
| `surveillance_analyst`, `compliance_officer` | Roles | Least-privilege access (DCL) |
| 12+ indexes incl. partial and GIN | Indexes | Speed up rule checks and search |

---

## 4. Data Flow Diagrams

**Notation (Yourdon–DeMarco):** circle = process, rectangle = external entity, open-ended rectangle = data store, arrow = data flow with a label.

### 4.1 Level 0 — context diagram
The whole system is one process. Four external entities exchange data with it:

| External entity | Data in | Data out |
|---|---|---|
| Trader / trading venue | Orders, cancellations, fills | Order accepted / rejected |
| Compliance officer | Rule settings, resolve and lift notes | Alerts, restrictions, case files |
| Surveillance analyst | SQL / NoSQL queries, questions | Query results, cited answers, ring reports |
| Local LLM (Ollama) | Embeddings, generated answer text | Text to embed, prompt with retrieved context |

![DFD level 0](diagrams/dfd-level0.png)

### 4.2 Level 1 — main processes

| Process | Input | Output | Data stores |
|---|---|---|---|
| 1.0 Validate order | Order from trader | Valid order / rejection | reads D1 Accounts, D2 Instruments; writes D3 Orders |
| 2.0 Match & record execution | Valid buy and sell orders | Execution event | writes D3 (FILLED), D4 Executions |
| 3.0 Detect violations | Execution or cancellation event | Violation | reads D4, D5 Rules, D1; writes D6 Alerts, D8 Wash rings |
| 4.0 Enforce restriction | Violation | Restriction | writes D7 Restrictions, D1 (Restricted), D3 (cancel open orders) |
| 5.0 Manage cases | Resolve / lift note from officer | Updated alert / restriction | D6, D7, D1 |
| 6.0 Configure rules | New window / threshold | Updated rule | D5 |
| 7.0 Query & report | SQL / NoSQL query | Results | all stores, D10 MongoDB |
| 8.0 RAG assistant | Question | Cited answer | D9 RAG index, all stores; Ollama |

![DFD level 1](diagrams/dfd-level1.png)

### 4.3 Level 2 — process 3.0 Detect violations

| Sub-process | What it does |
|---|---|
| 3.1 Load enabled rules | Reads `surveillance_rules` where `is_enabled` |
| 3.2 Self-trade check | buy_account = sell_account and quantity ≥ threshold |
| 3.3 Rolling-window wash check | Same entity group; `SUM(quantity) OVER (RANGE window PRECEDING)` ≥ threshold |
| 3.4 Wash-ring graph search | `find_wash_rings()` recursive CTE; cross-group, volume ≥ threshold, net change ≤ 10% |
| 3.5 Cancel-spike count | Cancelled orders of the account in the window ≥ threshold |
| 3.6 Raise alert | Inserts into `trade_alerts` (and `wash_rings`), passes the violation to 4.0 |

![DFD level 2 for process 3.0](diagrams/dfd-level2-detect.png)

---

## 5. Normalization

### 5.1 Functional dependencies and normal form of every relation

| Relation | Candidate keys | Functional dependencies | 1NF | 2NF | 3NF | BCNF |
|---|---|---|---|---|---|---|
| accounts | account_id | account_id → trader_name, entity_group, status, created_at | ✓ | ✓ | ✓ | ✓ |
| instruments | symbol | symbol → tick_size, lot_size, is_active | ✓ | ✓ | ✓ | ✓ |
| orders | order_id | order_id → account_id, symbol, side, price, quantity, status, created_at | ✓ | ✓ | ✓ | ✓ |
| surveillance_rules | rule_id, rule_code | rule_id → all; rule_code → all | ✓ | ✓ | ✓ | ✓ (both determinants are keys) |
| trade_alerts | alert_id | alert_id → all | ✓ | ✓ | ✓ | ✓ |
| account_restrictions | restriction_id | restriction_id → all | ✓ | ✓ | ✓ | ✓ |
| wash_ring_members | (ring_id, position), (ring_id, account_id) | ring_id, position → account_id; ring_id, account_id → position | ✓ | ✓ | ✓ | ✓ |
| executions (logical) | execution_id | execution_id → all; **buy_order_id → buy_account_id, symbol; sell_order_id → sell_account_id, symbol** | ✓ | ✓ | ✗ transitive | ✗ |
| wash_rings.members | ring_id, alert_id | array column | ✗ strictly | — | — | — |

### 5.2 Step by step
- **1NF** (atomic values, no repeating groups): every column holds one value. Two PostgreSQL array columns are the exceptions, handled below.
- **2NF** (no partial dependency on part of a composite key): every table except `wash_ring_members` has a single-column key, so partial dependency is impossible. In `wash_ring_members`, `account_id` depends on the whole key (ring_id, position). ✓
- **3NF** (no transitive dependency of a non-key attribute on the key through another non-key attribute): holds everywhere except `executions`, where `execution_id → buy_order_id → buy_account_id` (and `symbol`).
- **BCNF** (every determinant is a candidate key): holds for every relation except `executions`, because `buy_order_id` is a determinant but not a key — one order can be filled by several executions (partial fills).

### 5.3 Decomposition of executions to BCNF
```
executions_bcnf(execution_id PK, buy_order_id FK→orders, sell_order_id FK→orders, price, quantity, executed_at)
orders(order_id PK, account_id, symbol, …)      -- already holds order_id → account_id, symbol
```
- **Lossless join:** the common attribute `order_id` is a key of `orders`.
- **Dependency preserving:** every FD is inside one of the two relations.

### 5.4 Why the physical table keeps the extra columns — controlled denormalisation
The rule triggers scan executions by `(symbol, executed_at)` and by account on every trade. Keeping `buy_account_id`, `sell_account_id` and `symbol` in `executions` avoids two joins per check. The usual risk of redundancy is anomalies; here they cannot happen:

1. **No update anomaly** — executions are immutable (a trigger blocks UPDATE and DELETE).
2. **No inconsistency on insert** — composite foreign keys `(buy_order_id, buy_account_id, symbol) → orders(order_id, account_id, symbol)` (and the same for the sell side) make the database reject an execution whose account or symbol disagrees with its order. Added in `constraints.sql`.
3. **No deletion anomaly** — deleting is blocked.

So the **logical design is in BCNF** and the **physical design is a documented, constraint-guarded denormalisation for performance**. This is the answer to give in the viva.

### 5.5 Array columns and 1NF
- `wash_rings.members` (ordered account list) is kept as a snapshot used for fast duplicate checks with GIN-indexed `@>` / `<@`. The **normalised** relation is `wash_ring_members(ring_id, position, account_id)`, filled automatically by a trigger. `entity_groups` is likewise derivable from the members.
- `rag_documents.embedding` is a vector treated as a single value of a vector domain (like a point or a date); it is never queried by element.

![Functional dependencies of executions and the BCNF decomposition](diagrams/normalization.png)

---

## 6. Queries — SQL and NoSQL (Component 4: TEST)

All queries are saved in files and can be run in one go or one at a time. Outputs of a full run are in `docs/screens/sql-run.txt` and `docs/screens/nosql-run.txt`.

### 6.1 SQL query set — `sql/queries.sql` (PostgreSQL)

| Q | Concept tested | Query (short form) | What it shows |
|---|---|---|---|
| Q1 | Catalog / DDL | `SELECT table_name FROM information_schema.tables WHERE table_schema='public'` | All tables exist |
| Q2 | WHERE, ORDER BY | `SELECT … FROM accounts WHERE status='Active' ORDER BY trader_name` | Active accounts |
| Q3 | LIKE, IN | `WHERE trader_name LIKE 'North%' OR entity_group IN ('ATLAS','CEDAR')` | Pattern search |
| Q4 | GROUP BY, HAVING, aggregates | `SELECT symbol, count(*), SUM(quantity), AVG(price) FROM executions GROUP BY symbol HAVING SUM(quantity) > 100` | Volume per instrument |
| Q5 | INNER JOIN (3 tables) | executions ⋈ accounts (buyer) ⋈ accounts (seller) | Who traded with whom |
| Q6 | LEFT OUTER JOIN | accounts ⟕ orders, `count(o.order_id)` | Includes accounts with 0 orders |
| Q7 | SELF JOIN | accounts a1 ⋈ accounts a2 on same entity_group, `a1.id < a2.id` | Declared linked pairs |
| Q8 | Nested subquery, NOT IN, UNION | accounts not in (buyers ∪ sellers) | Accounts that never traded |
| Q9 | Correlated subquery | `quantity = (SELECT MAX(...) WHERE o2.account_id = o.account_id)` | Largest order per account |
| Q10 | EXISTS | accounts with an OPEN alert | |
| Q11 | INTERSECT, EXCEPT | buyers ∩ sellers; buyers − sellers | Set operations |
| Q12 | CASE | HIGH / MEDIUM / LOW severity from metric vs threshold | |
| Q13 | Views | `v_open_alerts`, `v_account_risk` | Reporting views |
| Q14 | Window functions | `SUM() OVER (PARTITION BY symbol ORDER BY executed_at RANGE BETWEEN interval '90 seconds' PRECEDING AND CURRENT ROW)`, `RANK()`, `LAG()` | The WASH_CYCLE idea |
| Q15 | Recursive CTE | `find_wash_rings(symbol, from, to)` via `CROSS JOIN LATERAL` | Graph cycles |
| Q16 | Trigger + transaction | BEGIN; insert a self-trade; see the alert and Restricted status; ROLLBACK | Atomicity, triggers |
| Q17 | Constraint / trigger errors, SAVEPOINT | invalid side (CHECK), restricted account (trigger), UPDATE execution (immutable), unknown account | Integrity enforcement |
| Q18 | DCL | privileges of `surveillance_analyst`, `compliance_officer` | GRANT / REVOKE |
| Q19 | Index use | `EXPLAIN` on the rolling-window lookup | Index scan on `executions_symbol_time_idx` |

**Key query — rolling window (the heart of WASH_CYCLE):**
```sql
SELECT execution_id, symbol, executed_at, quantity,
       SUM(quantity) OVER (PARTITION BY symbol ORDER BY executed_at
           RANGE BETWEEN interval '90 seconds' PRECEDING AND CURRENT ROW) AS rolling_90s
FROM executions;
```
*RANGE with an interval* means "all rows whose time is within 90 seconds before this row" — a time-based window, not a fixed number of rows.

**Key query — recursive graph search (the heart of WASH_RING):**
```sql
WITH RECURSIVE edges AS (            -- seller -> buyer, per symbol, in the window
  SELECT sell_account_id AS src, buy_account_id AS dst, SUM(quantity) AS qty
  FROM executions WHERE symbol = 'TSLA' AND executed_at > now() - interval '5 minutes'
  GROUP BY 1, 2),
walk AS (                            -- anchor: every edge is a path of length 1
  SELECT src AS start, dst AS node, ARRAY[src, dst] AS path, qty AS bottleneck, 1 AS hops FROM edges
  UNION ALL                          -- recursive step: extend the path by one edge
  SELECT w.start, e.dst, w.path || e.dst, LEAST(w.bottleneck, e.qty), w.hops + 1
  FROM walk w JOIN edges e ON e.src = w.node
  WHERE w.node <> w.start AND w.hops < 4 AND (e.dst = w.start OR e.dst <> ALL (w.path)))
SELECT path, bottleneck FROM walk WHERE node = start;   -- returned to the start = a cycle
```

### 6.2 NoSQL design (MongoDB, database `sentinel`)

**Why MongoDB as well as PostgreSQL?** PostgreSQL is the *system of record* — it must enforce rules with ACID transactions, constraints and triggers. Investigators, however, want **one self-contained document per case**: the alert, every account involved, the restrictions, the ring and the evidence trades, plus free-form notes that grow over time. In SQL that is a 6-table join; in MongoDB it is one read. This is a **polyglot persistence** design.

**Collection `case_files`** — one document per alert (`_id: "ALERT-<n>"`), embedding arrays:
```json
{
  "_id": "ALERT-11", "alert_id": 11, "rule_code": "WASH_RING", "status": "OPEN", "symbol": "TSLA",
  "opened_at": "2026-12-04T08:13:16Z",
  "metric": { "value": 150, "threshold": 100, "ratio": 1.5 },
  "accounts": [ { "account_id": 8, "trader_name": "Harbor Point LLC", "entity_group": "HARBOR", "role": "primary" }, … ],
  "restrictions": [ { "restriction_id": 9, "account_id": 8, "reason": "Wash ring: 3-account loop…", "active": true } ],
  "ring": { "members": ["Osprey Holdings", "Harbor Point LLC", "Quill Street Partners"], "ring_volume": 150, "max_net_ratio": 0 },
  "evidence": { "executions": [ { "execution_id": 22, "buyer": "Quill Street Partners", "seller": "Harbor Point LLC", "quantity": 150 } ] },
  "tags": ["wash_ring", "tsla", "cross-group", "needs-review"],
  "notes": [ { "author": "analyst", "text": "…possible layering…", "at": "…" } ]
}
```
**Collection `audit_events`** — append-only log; the `payload` shape differs by `type` (ALERT_RAISED, ALERT_RESOLVED, ACCOUNT_RESTRICTED, RESTRICTION_LIFTED) — the *flexible schema* advantage.

**Indexes:** `{status:1, rule_code:1}` (compound), `{"accounts.account_id":1}` (multikey on an array), `{opened_at:-1}`, text index on notes and resolution notes; `{at:-1}` and `{type:1, at:-1}` on audit_events.

**Sync:** the NoSQL page's *Sync from PostgreSQL* button (API `POST /api/nosql {"action":"sync"}`) upserts documents by key, so it is safe to repeat, and uses `$setOnInsert` so investigator notes stored only in MongoDB are never overwritten.

### 6.3 NoSQL query set — `nosql/queries.js` (mongosh)

| N | Concept | Query |
|---|---|---|
| N1 | List collections | `db.getCollectionNames()` |
| N2 | **Create** | `db.demo_watchlist.insertOne({...})`, `insertMany([...])` with different shapes |
| N3 | **Read** with filter | `db.case_files.find({ status: "OPEN" })` |
| N4 | Projection, sort, limit | `find({}, { alert_id:1, rule_code:1 }).sort({ alert_id:-1 }).limit(3)` |
| N5 | Operators | `{ $or: [ { "metric.ratio": { $gte: 2 } }, { rule_code: { $in: [...] } } ] }` |
| N6 | Embedded / array field | `{ "accounts.entity_group": "NORTHSTAR" }` |
| N7 | `$elemMatch`, positional projection | `{ restrictions: { $elemMatch: { active: true } } }, { "restrictions.$": 1 }` |
| N8 | `$exists` | `{ ring: { $exists: true } }` |
| N9 | **Update** | `updateOne(..., { $set, $inc })`, `updateMany({}, { $push: { tags: ... } })` |
| N10 | **Delete** | `deleteOne({ trader: "Cedar Ridge Trading" })` |
| N11 | Aggregation `$group`, `$cond` | alerts per rule with open count |
| N12 | `$unwind` + `$addToSet` | traders in most case files and their rules |
| N13 | `$lookup` (join) | case files with their audit timeline |
| N14 | `$dateToString` grouping | audit events per type per day |
| N15 | `distinct`, `countDocuments` | instruments with alerts; open count |
| N16 | Indexes + `explain()` | shows `IXSCAN` on the `status_rule` index |
| N17 | Text search | `{ $text: { $search: "layering spoofing wash" } }` sorted by `textScore` |

### 6.4 SQL vs NoSQL in this project

| | PostgreSQL | MongoDB |
|---|---|---|
| Data model | Tables, fixed schema | JSON documents, flexible schema |
| Used for | Orders, trades, rules, alerts — the truth | Case files, audit log, investigator notes |
| Relationships | Foreign keys, joins | Embedding; `$lookup` when needed |
| Integrity | ACID transactions, constraints, triggers | Single-document atomic writes |
| Query language | SQL | MQL: `find`, aggregation pipeline |
| Scaling style | Vertical, strong consistency | Horizontal (sharding), flexible |

---

## 7. Forms, Security and Validation (Component 8)

### 7.1 Forms and user interface

| Page | Form / control | Validation |
|---|---|---|
| Console | Scenario buttons | Server runs each in one transaction; DB rejects invalid events |
| Alerts | Resolve alert / lift restriction dialog with mandatory note | Client: note required. API: 400 if empty; 404 if already updated. DB: CHECK requires note and timestamp when RESOLVED / lifted |
| Rules | Window (seconds), threshold, enabled toggle | Client and API: window integer 1–86400, threshold > 0. DB: CHECK constraints |
| SQL | Editor, Save / Dry-run toggle | Length ≤ 100 000; dry run refuses its own BEGIN/COMMIT; 15 s statement timeout; errors shown with SQLSTATE and position |
| NoSQL | Collection, operation, JSON query; add-note form | JSON parsed safely; only read operations; `$out`/`$merge` refused; note 1–1000 chars, alert number required |
| Assistant | Question box | 1–500 characters; JSON only |
| Database | Table tabs, paging | Table name checked against a fixed allow-list |

### 7.2 Security measures (defence in depth)

| Layer | Measure |
|---|---|
| SQL injection | Every application query is **parameterised** (`$1, $2 …`); table names in the browser come from a fixed allow-list, never from user text |
| Database-level enforcement | Business rules live in triggers and constraints, so even a direct `psql` user cannot insert an order for a restricted account or edit trade history |
| Audit immutability | Triggers block UPDATE/DELETE on `executions` and `wash_rings`, DELETE on `trade_alerts` and `account_restrictions` |
| Least privilege (DCL) | `surveillance_analyst`: SELECT only. `compliance_officer`: SELECT plus UPDATE on just the review columns. `REVOKE INSERT, UPDATE, DELETE ON executions FROM PUBLIC` |
| Powerful consoles | SQL and NoSQL consoles answer only when opened as `localhost`; JSON content type forces a browser CORS pre-flight, blocking other websites; `SQL_CONSOLE=off` disables it |
| Secrets | Random database password generated at setup, stored only in `.env.local`, which Git ignores; PostgreSQL listens on localhost with SCRAM-SHA-256 authentication; MongoDB bound to 127.0.0.1 |
| Concurrency | Row locks in a fixed order prevent race conditions and deadlocks |
| AI safety | Assistant told to use only retrieved data and to ignore instructions inside data; answers show sources; model runs locally (no data leaves the machine) |

### 7.3 Modern engineering tools used
Next.js 16 / React 19 / TypeScript, Tailwind CSS, PostgreSQL 18 (PL/pgSQL, window functions, recursive CTEs, GIN indexes, generated columns), MongoDB 7 in Docker, Ollama with Llama 3.1 and Nomic embeddings, Git and GitHub.

---

## 8. Detailed Design and Integration of SQL and NoSQL (Components 7 and 9)

![System architecture](diagrams/architecture.png)

### 8.1 Architecture
| Tier | Technology | Port | Responsibility |
|---|---|---|---|
| Presentation | Browser, React pages | 3000 | Console, Alerts, Rules, Diagnostics, Database, SQL, NoSQL, Rings, Assistant |
| Application | Next.js API routes (`src/app/api/*`) | 3000 | Validation, transactions, sync, RAG orchestration |
| Data (SQL) | PostgreSQL 18 | 5433 | Tables, constraints, triggers, functions, views |
| Data (NoSQL) | MongoDB 7 (Docker) | 27018 | Case files, audit events |
| AI | Ollama | 11434 | Embeddings and answers |

### 8.2 Life of a wash trade (sequence)
1. Simulator opens a transaction and locks the account rows (`FOR UPDATE`, ascending id).
2. `INSERT INTO orders` → **BEFORE trigger** `guard_new_order` checks account and instrument.
3. Orders marked FILLED; `INSERT INTO executions`.
4. **AFTER triggers** on executions: SELF_TRADE / WASH_CYCLE (window function) and WASH_RING (recursive graph search).
5. On a violation: `INSERT trade_alerts` → `restrict_account_for_alert()` → restriction row, account Restricted, open orders CANCELLED.
6. `COMMIT` — or, if anything fails, everything rolls back together.
7. Later: *Sync* copies the alert into a MongoDB case file and audit events; the RAG index re-embeds the changed records before the next question.

### 8.3 Integration between SQL and NoSQL
| Direction | How |
|---|---|
| PostgreSQL → MongoDB | `syncFromPostgres()` (`src/lib/nosql.ts`): SQL joins build one document per alert; `bulkWrite` upserts by `_id`; `$setOnInsert` protects notes |
| MongoDB-only data | Investigator notes (`$push`) and the event log |
| Querying both | SQL page for relational queries; NoSQL page for find/aggregate; same data seen two ways |

### 8.4 Module list
| Module | Files |
|---|---|
| Schema and rules | `schema.sql`, `ring.sql`, `constraints.sql`, `rag.sql` |
| Database access | `src/lib/db.ts`, `src/lib/nosql.ts` |
| API | `src/app/api/{console,simulate,alerts,rules,diagnostics,database,sql,nosql,rings,assistant}` |
| UI | `src/components/*-view.tsx`, `src/app/*/page.tsx` |
| RAG | `src/lib/rag.ts`, `rag-sources.ts`, `ollama.ts`, `knowledge/*.md` |
| Scripts | `scripts/db.ps1`, `scripts/mongo.ps1`, `sql/queries.sql`, `nosql/queries.js` |

### 8.5 Screenshots
| | |
|---|---|
| ![Console](screens/console.png) | ![Alerts](screens/alerts.png) |
| ![Rules](screens/rules.png) | ![Diagnostics](screens/diagnostics.png) |
| ![Database browser](screens/database.png) | ![SQL console](screens/sql.png) |
| ![NoSQL console](screens/nosql.png) | ![Wash rings](screens/rings.png) |
| ![Assistant](screens/assistant.png) | |

---

## 9. Innovative Experiment (Component 10)

### 9.1 The innovation: graph-based wash-ring detection inside the database
**Gap:** existing rules (ours and typical commercial ones) catch wash trades only when the link is *declared* — the same account or the same owner group. Colluding traders avoid this by using accounts that look unrelated and trading in a loop: A sells to B, B to C, C back to A. Each trade alone looks normal.

![Wash ring](diagrams/wash-ring.png)

**Method:**
1. Treat executions in a time window as a **directed graph**: an edge from seller to buyer.
2. Find every **simple cycle** of 2–4 accounts with a **recursive CTE** (`find_wash_rings`).
3. For each member compute **net position change** = |bought − sold| / (bought + sold). Near 0% for all members ⇒ no real change of ownership.
4. An **AFTER INSERT trigger** runs this on every trade. If the closing trade completes a loop that crosses entity groups, moves ≥ threshold, and every member keeps ≤ 10%, it raises a `WASH_RING` alert and restricts every member — **in the same transaction as the trade**.
5. The `inferred_links` view lists account pairs that declare different owners but trade like one — **hidden beneficial ownership inferred from behaviour**.

**Results (tested):**
| Case | Expected | Result |
|---|---|---|
| 3-account loop across 3 groups | Alert on the closing trade only | No alert after trades 1–2; alert on trade 3 ✓ |
| 2 unrelated accounts trading back and forth | Alert | ✓ |
| A member kept a real position (net 77%) | No alert | ✓ |
| Loop of only 50 shares (below threshold) | No alert | ✓ |
| A chain that never closes | No cycle | ✓ |

### 9.2 Rubric mapping
| Rubric item | How Sentinel addresses it |
|---|---|
| **Societal concern (4)** | Market manipulation misleads retail investors about liquidity and price, damages trust in markets and pensions, and is illegal under SEBI PFUTP, SEC and EU MAR rules. Sentinel stops it at the point of entry. Running the AI locally protects trading data privacy. |
| **Recent trends (3)** | **AI/NLP:** RAG assistant (local LLM, embeddings, hybrid vector + keyword retrieval, citations). **Graph analytics** in SQL. **Polyglot persistence** (SQL + NoSQL). Containers (Docker). |
| **Automation (2)** | Triggers enforce rules automatically; automatic restriction and order cancellation; automatic incremental re-indexing for RAG; one-command setup scripts; scenario simulator. |
| **Presentation (1)** | Live demo of all pages; this report. |

### 9.3 RAG assistant (AI)
![RAG pipeline](diagrams/rag-pipeline.png)

1. **Index:** knowledge notes, SQL definitions and one sentence per database record are embedded with `nomic-embed-text` (768 numbers each) and stored in `rag_documents`. Only changed records are re-embedded (SHA-256 content hash).
2. **Retrieve:** the question is embedded; PostgreSQL ranks documents by **cosine similarity** and by **full-text search** (GIN index), merged with **Reciprocal Rank Fusion** (`score = Σ 1/(60 + rank)`). Record numbers in the question are fetched directly, and a live SQL snapshot adds exact counts.
3. **Generate:** `llama3.1:8b` answers only from that context, citing sources like [1], [live].

---

## 10. Conclusion and Future Work

**Conclusion.** Sentinel shows that a relational database can be the *enforcement point* for market surveillance, not just storage: constraints and triggers make violations impossible to bypass, window functions and recursive CTEs express time-window and graph detection directly in SQL, and transactions guarantee that a trade, its alert and its sanction never get separated. MongoDB complements it for flexible case documents, and a local RAG assistant makes the data explorable in plain English.

**Future work.** Real exchange feed (FIX protocol) and matching engine; table partitioning by day for large volumes; pgvector/HNSW index for larger RAG corpora; user login with role-based access mapped to the database roles; ML anomaly scores alongside rules; MongoDB replica set for change streams.

## 11. References
1. Securities and Exchange Board of India, *SEBI (Prohibition of Fraudulent and Unfair Trade Practices relating to Securities Market) Regulations, 2003*.
2. *Securities Exchange Act of 1934*, Section 9(a)(1), United States.
3. Regulation (EU) No 596/2014 on market abuse (Market Abuse Regulation).
4. Y. Cao, Y. Li, S. Coleman, A. Belatreche, T. M. McGinnity, "Detecting wash trade in financial market using digraphs and dynamic programming," *IEEE Transactions on Neural Networks and Learning Systems*, 2016.
5. F. Victor, A. M. Weintraud, "Detecting and Quantifying Wash Trading on Decentralized Cryptocurrency Exchanges," *Proceedings of The Web Conference (WWW)*, 2021.
6. L. W. Cong, X. Li, K. Tang, Y. Yang, "Crypto Wash Trading," *Management Science*, 2023.
7. J. Widom, S. Ceri (eds.), *Active Database Systems: Triggers and Rules for Advanced Database Processing*, Morgan Kaufmann, 1996.
8. P. Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks," *NeurIPS*, 2020.
9. G. V. Cormack, C. L. A. Clarke, S. Büttcher, "Reciprocal Rank Fusion outperforms Condorcet and individual rank learning methods," *SIGIR*, 2009.
10. R. Elmasri, S. B. Navathe, *Fundamentals of Database Systems*, 7th ed., Pearson.
11. PostgreSQL 18 Documentation — Window Functions, WITH Queries (Common Table Expressions), Triggers. postgresql.org/docs
12. MongoDB 7 Manual — Aggregation Pipeline, Indexes, Text Search. mongodb.com/docs

---

# PART B — YOUR PREPARATION GUIDE

## B1. Your plan for the next 3 hours

| Time | Do this |
|---|---|
| 0:00–0:20 | Start everything (B2), click through every page once |
| 0:20–0:50 | Read §1 (problem), §3 (ER), §5 (normalization) — the most-asked viva topics |
| 0:50–1:20 | Practise SQL: run Q2, Q4, Q5, Q8, Q14, Q16 yourself (B3) |
| 1:20–1:45 | Practise NoSQL: run N3, N6, N9, N11, N13 yourself (B4) |
| 1:45–2:15 | Rehearse the demo script (B5) twice, out loud |
| 2:15–2:45 | Read the viva answers (B6) |
| 2:45–3:00 | Restart everything fresh; keep this document open |

## B2. Starting everything (do this before you present)

Open PowerShell in the project folder `DBMS-trade-and-wash-trade-monitoring` and run, one after another:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 start
```
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\mongo.ps1 start
```
```powershell
npm run dev
```

Also make sure **Docker Desktop** and **Ollama** are running (both are apps in the Start menu). Then open **http://localhost:3000**. Leave the PowerShell window open.

Want a clean, uncluttered database for the demo? (This **deletes** all current alerts and trades and restores the sample data.)
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 reset
```

## B3. How to execute SQL queries (three ways)

**Way 1 — in the app (easiest to show the examiner):** open **SQL** in the top menu → pick an example on the right or type → press **Run** (or Ctrl+Enter). Choose **Dry run** to show a change and roll it back.

**Way 2 — psql shell (shows you know the command line):**
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 psql
```
Inside psql:
| Command | Meaning |
|---|---|
| `\dt` | list tables |
| `\d orders` | describe a table (columns, constraints, indexes, triggers) |
| `\df` | list functions |
| `\dv` | list views |
| `\i sql/queries.sql` | run the whole query file |
| `\x` | toggle expanded display (good for wide rows) |
| `\q` | quit |

Every SQL statement ends with `;`. If a query fails inside `BEGIN`, type `ROLLBACK;` to continue.

**Way 3 — pgAdmin:** add a server: host `localhost`, port `5433`, user `postgres`, database `surveillance`; the password is in `.env.local` (`DATABASE_URL=postgresql://postgres:<password>@…`).

**Five queries to be able to write from memory:**
```sql
-- 1. Join
SELECT e.execution_id, b.trader_name AS buyer, s.trader_name AS seller, e.quantity
FROM executions e JOIN accounts b ON b.account_id = e.buy_account_id
                  JOIN accounts s ON s.account_id = e.sell_account_id;

-- 2. Group by + having
SELECT symbol, SUM(quantity) FROM executions GROUP BY symbol HAVING SUM(quantity) > 100;

-- 3. Subquery
SELECT trader_name FROM accounts
WHERE account_id NOT IN (SELECT buy_account_id FROM executions UNION SELECT sell_account_id FROM executions);

-- 4. Window function
SELECT symbol, executed_at, quantity,
       SUM(quantity) OVER (PARTITION BY symbol ORDER BY executed_at) AS running_total
FROM executions;

-- 5. Show a trigger working (then undo)
BEGIN;
INSERT INTO orders(account_id, symbol, side, price, quantity)
SELECT account_id, 'NVDA', 'BUY', 134.21, 10 FROM accounts WHERE trader_name = 'Legacy Restricted';
-- ERROR: Order rejected: account 6 is Restricted
ROLLBACK;
```

## B4. How to execute NoSQL (MongoDB) queries (three ways)

First press **Sync from PostgreSQL** on the **NoSQL** page so MongoDB has fresh data.

**Way 1 — in the app:** **NoSQL** page → pick collection and operation (`find`, `aggregate`, …) → pick an example → **Run**. The box under the editor shows the same query in mongosh syntax.

**Way 2 — mongosh shell:**
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\mongo.ps1 shell
```
Inside mongosh:
| Command | Meaning |
|---|---|
| `show collections` | list collections |
| `db.case_files.findOne()` | look at one document |
| `db.case_files.find({ status: "OPEN" })` | filter |
| `db.case_files.find({}, { rule_code: 1, _id: 0 })` | projection |
| `db.case_files.countDocuments()` | count |
| `db.case_files.getIndexes()` | list indexes |
| `exit` | quit |

**Way 3 — run all 17 queries at once:**
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\mongo.ps1 queries
```

**SQL → MongoDB translation (very likely in the viva):**
| SQL | MongoDB |
|---|---|
| `SELECT * FROM t WHERE status='OPEN'` | `db.t.find({ status: "OPEN" })` |
| `SELECT a, b FROM t` | `db.t.find({}, { a: 1, b: 1 })` |
| `ORDER BY x DESC LIMIT 5` | `.sort({ x: -1 }).limit(5)` |
| `WHERE x >= 2 AND y IN (…)` | `{ x: { $gte: 2 }, y: { $in: [...] } }` |
| `INSERT` | `insertOne({...})` |
| `UPDATE … SET a = 1` | `updateOne(filter, { $set: { a: 1 } })` |
| `DELETE` | `deleteOne(filter)` |
| `GROUP BY r, COUNT(*)` | `aggregate([{ $group: { _id: "$r", n: { $sum: 1 } } }])` |
| `JOIN` | `aggregate([{ $lookup: { from, localField, foreignField, as } }])` |
| `COUNT(*)` | `countDocuments(filter)` |
| `SELECT DISTINCT x` | `distinct("x")` |

## B5. Demo script (about 10 minutes)

| # | Page | Say | Do |
|---|---|---|---|
| 1 | — | "Sentinel is a trade surveillance engine where PostgreSQL itself enforces market-conduct rules." | Show the architecture diagram |
| 2 | Console | "These are live counts from the database." | Click **Normal matched fill** — a compliant trade |
| 3 | Console | "Two accounts of the same owner group trade 300 shares." | Click **Linked-entity wash burst** → both accounts turn RESTRICTED |
| 4 | Console | "A trigger blocks orders from restricted accounts." | Click **Restricted account attempt** → error message |
| 5 | Console | "Our innovation: three accounts with *different* owners trade in a loop." | Click **Cross-group wash ring** |
| 6 | Rings | "The recursive CTE found the cycle; net position change 0%; hidden links inferred." | Show the ring and inferred links |
| 7 | Alerts | "Compliance resolves the alert; a note is mandatory, enforced by a CHECK constraint." | Resolve one alert with a note |
| 8 | Rules | "Thresholds are data, not code." | Change a threshold and save |
| 9 | Diagnostics | "Execution history is immutable." | Click **Attempt DELETE** → database error |
| 10 | SQL | "Any SQL, live." | Run the JOIN example, then the window-function example |
| 11 | NoSQL | "Each case is one MongoDB document with embedded arrays." | **Sync**, then run `$group` and `$lookup` examples |
| 12 | Assistant | "A local AI answers from the database with citations." | Ask "Which accounts are restricted right now, and why?" |
| 13 | Database | "Every table, constraint, index and trigger." | Click through tables |

**If something fails during the demo:** the AI answer can take 20–60 s on first use — start question 12 early. If MongoDB isn't reachable, run `scripts\mongo.ps1 start`. If a scenario says "account is Restricted", that is the rule working; use `db.ps1 reset` before the demo for a clean start.

## B6. Viva questions and answers

**Project**
1. *What problem does your project solve?* — It detects and blocks market manipulation (wash trades, self-trades, spoofing-like cancel bursts and collusive trading loops) in real time, inside the database.
2. *Why put rules in triggers rather than application code?* — Triggers run inside the same transaction as the write, so no path (app, psql, another program) can bypass them, and the alert and restriction commit atomically with the trade.
3. *What is a wash trade?* — A trade with no real change of ownership, made to create fake volume or price.
4. *What is your innovation?* — Wash-ring detection: a recursive CTE finds closed trading loops between accounts that declare different owners, checks that nobody's net position changed, and restricts all of them in the same transaction.

**ER and schema**
5. *Strong vs weak entity?* — A weak entity cannot be identified by its own attributes and depends on an owner. Here all main entities are strong; `wash_ring_members` behaves like a relationship table identified by (ring_id, position).
6. *How did you map M:N?* — MEMBER_OF between WASH_RING and ACCOUNT became `wash_ring_members` with both keys plus the attribute *position*.
7. *Why two FKs from executions to orders?* — Two different relationships: the buy order and the sell order.
8. *Total vs partial participation?* — Every order must belong to an account (total); not every alert has a related account (partial).
9. *Primary key vs candidate key vs super key?* — Super key: any set that identifies a row. Candidate key: a minimal super key. Primary key: the chosen candidate key. In `surveillance_rules`, rule_id and rule_code are both candidate keys; rule_id is primary.

**Normalization**
10. *Define 1NF/2NF/3NF/BCNF.* — 1NF: atomic values. 2NF: 1NF + no partial dependency on part of a composite key. 3NF: 2NF + no transitive dependency (non-key → non-key). BCNF: every determinant is a candidate key.
11. *Is your schema in BCNF?* — Logically yes. Physically, `executions` keeps buy/sell account and symbol (which depend on the order id) for speed. It is controlled denormalisation: rows are immutable and composite FKs guarantee consistency, so no anomalies.
12. *What are the three anomalies?* — Insertion, update, deletion anomalies.
13. *Lossless join?* — Decomposing R into R1, R2 is lossless if the common attributes are a key of R1 or R2. Our decomposition joins on order_id, the key of orders.

**SQL concepts**
14. *What does `RANGE BETWEEN interval '90 seconds' PRECEDING AND CURRENT ROW` do?* — A time-based window: sums all rows whose timestamp is within 90 s before the current row.
15. *ROWS vs RANGE?* — ROWS counts physical rows; RANGE uses the ORDER BY value (here time).
16. *Recursive CTE parts?* — Anchor query, `UNION ALL`, recursive query that refers to the CTE, and a stop condition (here hops < 4 and no revisiting nodes).
17. *Correlated vs nested subquery?* — A correlated subquery refers to the outer row and runs per row (Q9); a nested one runs once (Q8).
18. *View vs table?* — A view is a stored query, no data of its own. `v_open_alerts` is a view.
19. *What is a trigger? BEFORE vs AFTER?* — Code that runs automatically on INSERT/UPDATE/DELETE. BEFORE can change or reject the row (order guard); AFTER sees the committed row and reacts (surveillance).
20. *Stored function vs procedure?* — A function returns a value and can be used in a query (`find_wash_rings`); a procedure is called with CALL and can manage transactions.
21. *ACID?* — Atomicity (all or nothing), Consistency (constraints hold), Isolation (concurrent transactions don't interfere), Durability (committed data survives crashes). Shown by the dry run and by alert + restriction committing with the trade.
22. *How do you prevent deadlocks?* — Lock account rows in ascending account_id order.
23. *What is SAVEPOINT?* — A point inside a transaction you can roll back to without abandoning the whole transaction (Q17).
24. *Index types you used?* — B-tree (default), partial index (`WHERE status='OPEN'`, `WHERE is_active`), unique partial index (one active restriction per account), GIN (full-text, arrays).
25. *What is EXPLAIN ANALYZE?* — Shows the query plan and actual timings; Diagnostics shows an Index Scan on `executions_symbol_time_idx`.
26. *DDL, DML, DCL, TCL?* — DDL: CREATE/ALTER/DROP. DML: SELECT/INSERT/UPDATE/DELETE. DCL: GRANT/REVOKE (our roles). TCL: BEGIN/COMMIT/ROLLBACK/SAVEPOINT.
27. *How is SQL injection prevented?* — Parameterised queries; user values never become SQL text.

**NoSQL**
28. *Why MongoDB in addition to PostgreSQL?* — Case files are naturally one nested document with growing notes; reading them needs no joins and their shape can vary. PostgreSQL stays the source of truth for ACID enforcement.
29. *Embedding vs referencing?* — Embed data read together and owned by the parent (accounts, restrictions inside a case file); reference when shared or unbounded (audit events linked by alert_id, joined with `$lookup`).
30. *What is the aggregation pipeline?* — A sequence of stages (`$match`, `$group`, `$unwind`, `$lookup`, `$project`, `$sort`) that transform documents, like SQL's WHERE / GROUP BY / JOIN.
31. *What does `$unwind` do?* — Turns one document with an array into one document per array element.
32. *CAP theorem?* — In a network partition a distributed system chooses Consistency or Availability. MongoDB replica sets favour consistency (single primary); PostgreSQL here is a single node with strong consistency.
33. *BASE vs ACID?* — BASE: Basically Available, Soft state, Eventually consistent — typical of distributed NoSQL. MongoDB gives atomic single-document writes and multi-document transactions on replica sets.
34. *Types of NoSQL databases?* — Document (MongoDB), key-value (Redis), column-family (Cassandra), graph (Neo4j).

**AI / RAG**
35. *What is RAG?* — Retrieval-Augmented Generation: retrieve relevant data, add it to the prompt, then let the LLM answer from it.
36. *What is an embedding?* — A list of numbers representing the meaning of a text; similar meanings give nearby vectors.
37. *Why hybrid search?* — Vectors match meaning; full-text matches exact words like `SELF_TRADE`. Reciprocal Rank Fusion combines them.
38. *Can the AI give wrong answers?* — Yes; that is why it cites sources and the live SQL snapshot provides exact numbers.

**DFD**
39. *Difference between DFD and flowchart?* — A DFD shows how data moves between processes, stores and external entities; a flowchart shows control flow and decisions.
40. *What is balancing?* — The inputs and outputs of a process must match those of its child diagram. Level 1's flows to and from the externals match level 0's.

## B7. Files to show if asked

| Asked about | Open |
|---|---|
| Tables and triggers | `schema.sql` |
| Innovation | `ring.sql` |
| Normalisation fixes, views, roles | `constraints.sql` |
| RAG storage and search | `rag.sql`, `src/lib/rag.ts` |
| SQL test | `sql/queries.sql` |
| NoSQL test | `nosql/queries.js`, `src/lib/nosql.ts` |
| Source code on GitHub | github.com/prawnsgupta/DBMS-trade-and-wash-trade-monitoring |
