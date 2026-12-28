"""Sentence vectors for paraphrase detection

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import HALFVEC

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # halfvec needs pgvector 0.7 or later.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("ALTER EXTENSION vector UPDATE")
    op.add_column("source_documents", sa.Column("embedding_model", sa.String(80), nullable=True))
    op.create_table(
        "source_sentences",
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=False),
        sa.Column("char_end", sa.Integer(), nullable=False),
        sa.Column("embedding", HALFVEC(384), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["source_documents.id"],
            name=op.f("fk_source_sentences_source_id_source_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("source_id", "position", name=op.f("pk_source_sentences")),
    )
    op.create_index(
        op.f("ix_source_sentences_embedding"),
        "source_sentences",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "halfvec_cosine_ops"},
    )


def downgrade() -> None:
    # Older code cannot read these findings: they have no identical words.
    op.execute("DELETE FROM similarity_matches WHERE classification = 'potential_paraphrase'")
    op.drop_table("source_sentences")
    op.drop_column("source_documents", "embedding_model")
