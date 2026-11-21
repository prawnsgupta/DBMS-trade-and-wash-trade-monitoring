# Trading & Wash-Trade Surveillance Engine

PostgreSQL-enforced market surveillance demo built with Next.js App Router, TypeScript, Tailwind, and `pg`.

## Run locally

1. Install PostgreSQL 16+ and create a database, e.g. `createdb surveillance`.
2. Copy `.env.example` to `.env.local` and set `DATABASE_URL`.
3. Apply the schema: `psql "$DATABASE_URL" -f schema.sql`.
4. Install and run: `npm install && npm run dev`.

The enforcement boundary is in `schema.sql`: order guards, rolling-window detections, restriction/cancellation actions, and immutable audit records run in PostgreSQL. The simulator uses a database transaction and row locks. Every API read/write uses parameterized SQL.
