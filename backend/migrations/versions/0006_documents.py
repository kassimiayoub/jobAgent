"""Store generated document metadata and version history."""

import sqlalchemy as sa
from alembic import op

revision = "0006_documents"
down_revision = "0005_matching"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "generated_document",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("token", sa.String, nullable=False, unique=True),
        sa.Column("series", sa.String, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("language", sa.String, nullable=False),
        sa.Column("template", sa.String, nullable=False),
        sa.Column("job_id", sa.Integer, sa.ForeignKey("discovered_job.id")),
        sa.Column("created", sa.DateTime, nullable=False),
        sa.Column("deleted", sa.Boolean, nullable=False),
        sa.UniqueConstraint("series", "version"),
    )


def downgrade():
    op.drop_table("generated_document")
