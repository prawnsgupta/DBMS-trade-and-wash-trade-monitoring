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
