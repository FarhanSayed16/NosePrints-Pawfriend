"""Add HNSW index on nose_prints.embedding for cosine search.

Revision ID: 20261211_hnsw
Revises: 20261116_nationwide
Create Date: 2026-12-11
"""

from __future__ import annotations

from alembic import op

revision = "20261211_hnsw"
down_revision = "20261116_nationwide"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # Cosine distance ops for pgvector HNSW (safe if index already exists)
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_nose_prints_embedding_hnsw
        ON nose_prints
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_nose_prints_embedding_hnsw")
