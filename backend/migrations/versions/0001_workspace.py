"""Create the workspace activity journal."""
import sqlalchemy as sa
from alembic import op

revision = "0001_workspace"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("activity", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("message", sa.String(240), nullable=False),
                    sa.Column("created_at", sa.DateTime, nullable=False))


def downgrade():
    op.drop_table("activity")
