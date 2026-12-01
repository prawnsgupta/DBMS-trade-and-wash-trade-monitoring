-- Retrieval-augmented generation (RAG) storage. Safe to re-apply.
-- Uses core PostgreSQL only (no pgvector): embeddings are DOUBLE PRECISION[] and
-- similarity is computed in SQL, which is fast enough for a few thousand chunks.
BEGIN;

CREATE TABLE IF NOT EXISTS rag_documents (
  doc_id BIGSERIAL PRIMARY KEY,
  source_key TEXT NOT NULL UNIQUE,
  source_type TEXT NOT NULL CHECK (source_type IN ('knowledge','schema','record')),
  title TEXT NOT NULL,
  content TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  embed_model TEXT NOT NULL,
  embedding DOUBLE PRECISION[] NOT NULL CHECK (cardinality(embedding) > 0),
  search_tsv TSVECTOR GENERATED ALWAYS AS (
    setweight(to_tsvector('english', title), 'A') || setweight(to_tsvector('english', content), 'B')
  ) STORED,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS rag_documents_search_idx ON rag_documents USING GIN (search_tsv);

CREATE OR REPLACE FUNCTION cosine_similarity(a DOUBLE PRECISION[], b DOUBLE PRECISION[])
RETURNS DOUBLE PRECISION LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
  SELECT SUM(x * y) / NULLIF(sqrt(SUM(x * x)) * sqrt(SUM(y * y)), 0)
  FROM unnest(a, b) AS t(x, y)
$$;

-- Hybrid retrieval: rank by vector similarity and by full-text relevance separately,
-- then merge the two rankings with Reciprocal Rank Fusion (score = sum of 1/(60+rank)).
CREATE OR REPLACE FUNCTION rag_search(p_question TEXT, p_embedding DOUBLE PRECISION[], p_model TEXT, p_limit INTEGER DEFAULT 6)
RETURNS TABLE (source_key TEXT, source_type TEXT, title TEXT, content TEXT,
               similarity DOUBLE PRECISION, vector_rank BIGINT, text_rank BIGINT, score DOUBLE PRECISION)
LANGUAGE sql STABLE AS $$
  WITH q AS (
    -- Match any question term (OR), not all of them.
    SELECT NULLIF(replace(plainto_tsquery('english', p_question)::text, '&', '|'), '')::tsquery AS terms
  ), vec AS (
    SELECT d.doc_id, cosine_similarity(d.embedding, p_embedding) AS sim,
           row_number() OVER (ORDER BY cosine_similarity(d.embedding, p_embedding) DESC NULLS LAST) AS rnk
    FROM rag_documents d WHERE d.embed_model = p_model
  ), txt AS (
    SELECT d.doc_id, row_number() OVER (ORDER BY ts_rank_cd(d.search_tsv, q.terms) DESC, d.doc_id) AS rnk
    FROM rag_documents d CROSS JOIN q WHERE d.search_tsv @@ q.terms
  )
  SELECT d.source_key, d.source_type, d.title, d.content, v.sim, v.rnk, t.rnk,
         (COALESCE(1.0 / (60 + v.rnk), 0) + COALESCE(1.0 / (60 + t.rnk), 0))::double precision AS score
  FROM rag_documents d
  JOIN vec v USING (doc_id)
  LEFT JOIN txt t USING (doc_id)
  ORDER BY score DESC, v.rnk
  LIMIT p_limit
$$;

COMMIT;
