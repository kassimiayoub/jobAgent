"""Preserve Jooble provenance and account for each reserved request."""

from alembic import op
import sqlalchemy as sa

revision = "0018_jooble_discovery"
down_revision = "0017_listing_verification"


def upgrade():
    op.add_column("discovered_job", sa.Column("jooble_url", sa.String(), nullable=True))
    op.add_column("discovered_job", sa.Column("jooble_origin", sa.String(), nullable=True))
    op.add_column("discovered_job", sa.Column("jooble_updated", sa.DateTime(), nullable=True))
    op.add_column("discovered_job", sa.Column("description_is_snippet", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("discovery_search", sa.Column("jooble_requests", sa.Integer(), server_default="0", nullable=False))
    op.create_table("jooble_usage", sa.Column("day", sa.Date(), primary_key=True),
                    sa.Column("requests", sa.Integer(), nullable=False),
                    sa.CheckConstraint("requests >= 0 AND requests <= 100", name="ck_jooble_requests"))


def downgrade():
    op.drop_table("jooble_usage")
    op.drop_column("discovery_search", "jooble_requests")
    for name in ("description_is_snippet", "jooble_updated", "jooble_origin", "jooble_url"):
        op.drop_column("discovered_job", name)
