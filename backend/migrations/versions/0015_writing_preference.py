"""Store owner-approved document style separately from candidate facts."""
from alembic import op
import sqlalchemy as sa

revision = "0015_writing_preference"
down_revision = "0014_agent"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "writing_preference",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("style", sa.String(), nullable=False),
    )


def downgrade():
    op.drop_table("writing_preference")
