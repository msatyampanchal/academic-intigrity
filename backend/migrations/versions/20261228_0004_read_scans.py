"""Read scans that were refused before text recognition existed

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The scheduler picks up pending versions.
    op.execute(
        "UPDATE manuscript_versions SET extraction_status = 'pending', extraction_error = NULL "
        "WHERE extraction_status = 'failed' AND extraction_error = 'no_text' AND format = 'pdf'"
    )


def downgrade() -> None:
    pass
