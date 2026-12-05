"""pgvector-backed RAG chunks."""
from alembic import op

revision = "0006_rag_pgvector"
down_revision = "0005_ingestion"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE TABLE rag_chunks (tenant_id text NOT NULL, doc text NOT NULL, chunk_id text NOT NULL, section text NOT NULL, text text NOT NULL, embedding vector(1024) NOT NULL, tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple', text)) STORED, untrusted boolean NOT NULL DEFAULT false, PRIMARY KEY (tenant_id, chunk_id))")
    op.execute("ALTER TABLE rag_chunks ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE rag_chunks FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY rag_chunks_tenant ON rag_chunks USING (tenant_id = current_setting('kairos.tenant_id', true)) WITH CHECK (tenant_id = current_setting('kairos.tenant_id', true))")
    op.execute("CREATE INDEX rag_chunks_tsv_idx ON rag_chunks USING gin (tsv)")
    op.execute("CREATE INDEX rag_chunks_embedding_idx ON rag_chunks USING hnsw (embedding vector_cosine_ops)")

def downgrade() -> None:
    op.execute("DROP TABLE rag_chunks")
