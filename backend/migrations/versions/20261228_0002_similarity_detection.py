"""similarity detection: extraction state, positions-only matches, fingerprint index, stored reports

The changed columns belong to tables no released version has written to, so nothing needs converting.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('manuscript_versions', sa.Column('extraction_status', sa.Enum('pending', 'completed', 'failed', name='extraction_status', native_enum=False, create_constraint=True, length=40), server_default='pending', nullable=False))
    op.add_column('manuscript_versions', sa.Column('extraction_error', sa.String(length=40), nullable=True))
    op.add_column('manuscript_versions', sa.Column('extraction_warnings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False))
    op.add_column('reports', sa.Column('options', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False))
    op.add_column('reports', sa.Column('storage_key', sa.String(length=300), nullable=False))
    op.create_unique_constraint(op.f('uq_reports_storage_key'), 'reports', ['storage_key'])
    op.add_column('similarity_matches', sa.Column('source_id', sa.Uuid(), nullable=True))
    op.add_column('similarity_matches', sa.Column('source_version_id', sa.Uuid(), nullable=True))
    op.add_column('similarity_matches', sa.Column('source_char_start', sa.Integer(), nullable=False))
    op.add_column('similarity_matches', sa.Column('source_char_end', sa.Integer(), nullable=False))
    op.add_column('similarity_matches', sa.Column('runs', postgresql.JSONB(astext_type=sa.Text()), nullable=False))
    op.add_column('similarity_matches', sa.Column('is_common', sa.Boolean(), nullable=False))
    op.drop_index(op.f('ix_similarity_matches_passage_id'), table_name='similarity_matches')
    op.create_index(op.f('ix_similarity_matches_source_id'), 'similarity_matches', ['source_id'], unique=False)
    op.create_index(op.f('ix_similarity_matches_source_version_id'), 'similarity_matches', ['source_version_id'], unique=False)
    op.drop_constraint(op.f('fk_similarity_matches_passage_id'), 'similarity_matches', type_='foreignkey')
    op.create_foreign_key(op.f('fk_similarity_matches_source_version_id'), 'similarity_matches', 'manuscript_versions', ['source_version_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key(op.f('fk_similarity_matches_source_id'), 'similarity_matches', 'source_documents', ['source_id'], ['id'])
    op.drop_column('similarity_matches', 'passage_id')
    op.drop_column('similarity_matches', 'excluded_reason')
    op.drop_constraint(op.f('ck_similarity_matches_valid'), 'similarity_matches', type_='check')
    op.create_check_constraint(op.f('ck_similarity_matches_valid'), 'similarity_matches', 'strength BETWEEN 0 AND 1 AND char_end > char_start AND source_char_end > source_char_start')
    op.create_check_constraint(op.f('ck_similarity_matches_one_source'), 'similarity_matches', 'num_nonnulls(source_id, source_version_id) = 1')
    op.add_column('source_documents', sa.Column('is_retracted', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('source_passages', sa.Column('fingerprints', postgresql.ARRAY(sa.BigInteger()), nullable=False))
    op.drop_index(op.f('ix_source_passages_fingerprint'), table_name='source_passages')
    op.create_index(op.f('ix_source_passages_fingerprints'), 'source_passages', ['fingerprints'], unique=False, postgresql_using='gin')
    op.drop_column('source_passages', 'fingerprint')


def downgrade() -> None:
    op.add_column('source_passages', sa.Column('fingerprint', sa.VARCHAR(length=64), autoincrement=False, nullable=True))
    op.drop_index(op.f('ix_source_passages_fingerprints'), table_name='source_passages', postgresql_using='gin')
    op.create_index(op.f('ix_source_passages_fingerprint'), 'source_passages', ['fingerprint'], unique=False)
    op.drop_column('source_passages', 'fingerprints')
    op.drop_column('source_documents', 'is_retracted')
    op.drop_constraint(op.f('ck_similarity_matches_one_source'), 'similarity_matches', type_='check')
    op.drop_constraint(op.f('ck_similarity_matches_valid'), 'similarity_matches', type_='check')
    op.create_check_constraint(op.f('ck_similarity_matches_valid'), 'similarity_matches', 'strength BETWEEN 0 AND 1 AND char_end > char_start')
    op.add_column('similarity_matches', sa.Column('excluded_reason', sa.VARCHAR(length=80), autoincrement=False, nullable=True))
    op.add_column('similarity_matches', sa.Column('passage_id', sa.UUID(), autoincrement=False, nullable=False))
    op.drop_constraint(op.f('fk_similarity_matches_source_id'), 'similarity_matches', type_='foreignkey')
    op.drop_constraint(op.f('fk_similarity_matches_source_version_id'), 'similarity_matches', type_='foreignkey')
    op.create_foreign_key(op.f('fk_similarity_matches_passage_id'), 'similarity_matches', 'source_passages', ['passage_id'], ['id'])
    op.drop_index(op.f('ix_similarity_matches_source_version_id'), table_name='similarity_matches')
    op.drop_index(op.f('ix_similarity_matches_source_id'), table_name='similarity_matches')
    op.create_index(op.f('ix_similarity_matches_passage_id'), 'similarity_matches', ['passage_id'], unique=False)
    op.drop_column('similarity_matches', 'is_common')
    op.drop_column('similarity_matches', 'runs')
    op.drop_column('similarity_matches', 'source_char_end')
    op.drop_column('similarity_matches', 'source_char_start')
    op.drop_column('similarity_matches', 'source_version_id')
    op.drop_column('similarity_matches', 'source_id')
    op.drop_constraint(op.f('uq_reports_storage_key'), 'reports', type_='unique')
    op.drop_column('reports', 'storage_key')
    op.drop_column('reports', 'options')
    op.drop_column('manuscript_versions', 'extraction_warnings')
    op.drop_column('manuscript_versions', 'extraction_error')
    op.drop_column('manuscript_versions', 'extraction_status')
