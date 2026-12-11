"""Store named search configurations and source observations."""

import sqlalchemy as sa
from alembic import op

revision = "0004_discovery_presets"
down_revision = "0003_discovery"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "discovery_preset",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String, unique=True, nullable=False),
        sa.Column("config", sa.JSON, nullable=False),
    )
    op.add_column("discovery_source_limit", sa.Column("last_error", sa.String))
    op.add_column("discovery_source_limit", sa.Column("checked", sa.Float))


def downgrade():
    op.drop_column("discovery_source_limit", "checked")
    op.drop_column("discovery_source_limit", "last_error")
    op.drop_table("discovery_preset")
