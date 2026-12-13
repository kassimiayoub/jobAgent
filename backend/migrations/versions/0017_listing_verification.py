"""Track positive provider observations and owner-reported unavailability."""

from alembic import op
import sqlalchemy as sa

revision = "0017_listing_verification"
down_revision = "0016_document_quality"


def upgrade():
    op.add_column("discovered_job", sa.Column("last_seen", sa.DateTime(), nullable=True))
    op.add_column("discovered_job", sa.Column("unavailable", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade():
    op.drop_column("discovered_job", "unavailable")
    op.drop_column("discovered_job", "last_seen")
