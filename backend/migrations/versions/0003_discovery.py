"""Add independent discovery tables."""

import sqlalchemy as sa
from alembic import op

revision = "0003_discovery"
down_revision = "0002_profile"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "discovered_job",
        sa.Column("id", sa.Integer, primary_key=True),
        *(
            sa.Column(k, sa.String, nullable=False, unique=k == "canonical_url")
            for k in [
                "identity",
                "canonical_url",
                "title",
                "company",
                "location",
                "url",
                "listing_url",
                "source",
                "state",
            ]
        ),
        sa.Column("external_id", sa.String),
        sa.UniqueConstraint("source", "external_id"),
        sa.Column("published", sa.Date),
        sa.Column("priority", sa.Integer, nullable=False),
        sa.Column("skills", sa.JSON, nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("original_description", sa.Text, nullable=False),
    )
    for key in ("published", "priority", "state", "identity"):
        op.create_index("ix_discovered_job_" + key, "discovered_job", [key])
    op.create_table(
        "discovery_search",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("started", sa.DateTime, nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("config", sa.JSON, nullable=False),
        sa.Column("reports", sa.JSON, nullable=False),
        sa.Column("current", sa.String),
    )
    op.create_index(
        "uq_discovery_active",
        "discovery_search",
        ["status"],
        unique=True,
        sqlite_where=sa.text("status='running'"),
    )
    op.create_table(
        "discovery_source_limit",
        sa.Column("source", sa.String, primary_key=True),
        sa.Column("available", sa.Float, nullable=False),
    )


def downgrade():
    for name in ("discovery_source_limit", "discovery_search", "discovered_job"):
        op.drop_table(name)
