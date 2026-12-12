"""Persist review warnings separately from document bytes."""
from alembic import op
import sqlalchemy as sa

revision = "0016_document_quality"
down_revision = "0015_writing_preference"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("generated_document", sa.Column("quality_issues", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("generated_document", "quality_issues")
