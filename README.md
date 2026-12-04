# Trading & Wash-Trade Surveillance Engine

PostgreSQL-enforced market surveillance demo built with Next.js App Router, TypeScript, Tailwind, and `pg`.

## Run locally

1. Install PostgreSQL 16+ and create a database, e.g. `createdb surveillance`.
2. Copy `.env.example` to `.env.local` and set `DATABASE_URL`.
3. Apply the schema: `psql "$DATABASE_URL" -f schema.sql`.
4. Install and run: `npm install && npm run dev`.

The enforcement boundary is in `schema.sql`: order guards, rolling-window detections, restriction/cancellation actions, and immutable audit records run in PostgreSQL. The simulator uses a database transaction and row locks. Every API read/write uses parameterized SQL.

## Quick start on Windows (project-local database)

Needs PostgreSQL binaries, Node.js and [Ollama](https://ollama.com). The script keeps its own database in `.pgdata` on port 5433 and leaves any installed PostgreSQL service alone.

```powershell
npm install
ollama pull nomic-embed-text
ollama pull llama3.1:8b
powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 setup
npm run dev
```

After a reboot, run `.\scripts\db.ps1 start` first. Use `.\scripts\db.ps1 psql` for a SQL shell, and `.\scripts\db.ps1 reset` to wipe the project database back to the sample data before a demo.

## Viewing the database

- **Database** page (`/database`): rows, columns, constraints, indexes and triggers of every table.
- **SQL** page (`/sql`): run any SQL, with example queries, error positions and a dry-run mode that rolls back. It only answers on localhost; set `SQL_CONSOLE=off` to disable it.
- pgAdmin or psql: host `localhost`, port `5433`, database `surveillance`, user `postgres`; the password is in `.env.local`.

## RAG assistant

The **Assistant** page (`/assistant`) answers questions about the data, the rules and the schema.

1. **Index** (`src/lib/rag-sources.ts`): `knowledge/*.md`, definitions from `schema.sql`, and one text document per account, alert, restriction, rule, instrument, and the newest 200 orders and executions. Only changed documents are re-embedded, before each question.
2. **Retrieve** (`rag.sql`): `rag_search()` merges cosine similarity over embeddings with GIN-indexed full-text search using Reciprocal Rank Fusion. Record numbers in the question are looked up directly, and a SQL snapshot supplies exact totals.
3. **Generate** (`src/lib/rag.ts`): a local Ollama model answers from that context and cites its sources.

Apply `rag.sql` after `schema.sql` if you set the database up by hand. No `pgvector` extension is needed. Everything runs locally. Similarity is a sequential scan, suited to a few thousand documents.

## Novel control: graph-based wash-ring detection (`ring.sql`)

The standard rules only catch wash trades when the link between accounts is declared: the same account (`SELF_TRADE`) or the same `entity_group` (`WASH_CYCLE`). Colluding traders avoid this by using accounts that look unrelated and trading in a loop: A sells to B, B sells to C, C sells back to A. Each trade looks normal, but the instrument comes back to where it started and nobody's position changes.

`WASH_RING` detects this from the shape of the trades instead of declared ownership:

1. **Trade graph.** Executions of one instrument in the rule window become a directed graph, with an edge from seller to buyer.
2. **Cycle search in SQL.** `find_wash_rings()` uses a recursive CTE to list every simple cycle of 2 to 4 accounts. Each cycle is reported once.
3. **Wash test.** For each member it computes `|bought − sold| / (bought + sold)`. Near 0 for every member means no real change of ownership.
4. **Real-time enforcement.** An `AFTER INSERT` trigger on `executions` runs the search on every trade. If the closing trade completes a loop that crosses entity groups, moves at least the threshold, and every member keeps at most 10%, it raises an alert and restricts every member, atomically with the trade.
5. **Inferred ownership.** Rings are stored immutably in `wash_rings`, and the `inferred_links` view lists account pairs that declare different owners but trade like one.

Try it with **Cross-group wash ring** on the Console, then open the **Rings** page (`/rings`). The idea follows graph-based wash-trading research (cycle detection plus near-zero net position), applied here as a transactional database control instead of offline analysis.

## NoSQL: MongoDB case files

MongoDB (Docker image `mongo:7`, container `sentinel-mongo`, localhost port 27018) stores one investigation document per alert (`case_files`) and an append-only `audit_events` log. PostgreSQL stays the system of record.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\mongo.ps1 setup    # first time; then restart npm run dev
powershell -ExecutionPolicy Bypass -File .\scripts\mongo.ps1 shell    # mongosh
powershell -ExecutionPolicy Bypass -File .\scripts\mongo.ps1 queries  # run nosql/queries.js
```

Open the **NoSQL** page (`/nosql`), press **Sync from PostgreSQL**, then run find and aggregation queries or add investigator notes.

## Integrity, normalisation and roles (`constraints.sql`)

Composite foreign keys keep the denormalised columns of `executions` consistent with `orders`, `wash_ring_members` is the normalised form of ring membership, `v_open_alerts` and `v_account_risk` are reporting views, and `surveillance_analyst` / `compliance_officer` are least-privilege roles. `scripts/db.ps1 setup` applies it.

## Query sets and report

- `sql/queries.sql`: 19 SQL queries (joins, subqueries, set operations, views, window functions, recursive CTE, triggers, transactions, DCL). Run with `\i sql/queries.sql` in `scripts\db.ps1 psql`.
- `nosql/queries.js`: 17 MongoDB queries (CRUD, operators, `$elemMatch`, aggregation, `$lookup`, indexes, text search).
- `docs/REPORT.md` / `.pdf` / `.docx`: project report and viva guide. Rebuild with `python scripts/build_report.py`.
- College-format report (RVCE DBMS template): `python scripts/build_rvce_report.py <template.docx> <out.docx> [<earlier report.docx>]`, then `scripts/finish_word.ps1 <out.docx> <out.pdf>` (needs Microsoft Word) to add the table of contents, list of figures and page numbers.
- `docs/diagrams/`: ER, relational schema, DFD levels 0–2, normalization, architecture, wash ring and RAG diagrams (SVG and PNG), drawn by `scripts/make_diagrams.py`. `docs/screens/`: page screenshots and the SQL/NoSQL query-set run logs.
