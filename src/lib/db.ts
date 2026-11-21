import { Pool, type PoolClient, type QueryResultRow } from 'pg';

declare global { var pgPool: Pool | undefined }
const pool = global.pgPool ?? new Pool({ connectionString: process.env.DATABASE_URL, max: 12, idleTimeoutMillis: 30_000 });
if (process.env.NODE_ENV !== 'production') global.pgPool = pool;

export async function query<T extends QueryResultRow = QueryResultRow>(text: string, values: unknown[] = []) {
  return pool.query<T>(text, values);
}
export async function transaction<T>(fn: (client: PoolClient) => Promise<T>): Promise<T> {
  const client = await pool.connect();
  try { await client.query('BEGIN'); const result = await fn(client); await client.query('COMMIT'); return result; }
  catch (error) { await client.query('ROLLBACK'); throw error; }
  finally { client.release(); }
}
export function errorMessage(error: unknown) { return error instanceof Error ? error.message : 'Database operation failed'; }
