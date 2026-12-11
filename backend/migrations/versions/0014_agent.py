"""Local automation policy, task clocks and durable run history."""
from alembic import op
import sqlalchemy as sa

revision = "0014_agent"
down_revision = "0013_telegram"
branch_labels = depends_on = None


def upgrade():
    op.create_table("agent_control", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("state", sa.String, nullable=False), sa.Column("policy", sa.JSON, nullable=False))
    op.create_table("agent_clock", sa.Column("task", sa.String, primary_key=True),
                    sa.Column("due", sa.Integer, nullable=False), sa.Column("success", sa.Integer),
                    sa.Column("failures", sa.Integer, nullable=False))
    op.create_table("agent_run", sa.Column("id", sa.Integer, primary_key=True),
                    *[sa.Column(k, sa.String, nullable=False) for k in ("task", "status", "step", "detail")],
                    sa.Column("started", sa.Integer, nullable=False), sa.Column("ended", sa.Integer),
                    *[sa.Column(k, sa.Boolean, nullable=False) for k in ("dry", "scheduled", "cancel")],
                    sa.Column("counts", sa.JSON, nullable=False))


def downgrade():
    for name in ("agent_run", "agent_clock", "agent_control"):
        op.drop_table(name)
