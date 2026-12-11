"""Persist Telegram settings, polling offsets and notification delivery state."""

from alembic import op
import sqlalchemy as sa

revision = "0013_telegram"
down_revision = "0012_calendar"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "telegram_settings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("chat_id", sa.BigInteger, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("minimum_score", sa.Integer, nullable=False),
        sa.Column("notifications", sa.JSON, nullable=False),
    )
    op.create_table(
        "telegram_cursor",
        sa.Column("owner", sa.String, primary_key=True),
        sa.Column("offset", sa.BigInteger, nullable=False),
        sa.Column("scans", sa.JSON, nullable=False),
    )
    op.create_table(
        "telegram_delivery",
        sa.Column("owner", sa.String, primary_key=True),
        sa.Column("key", sa.String, primary_key=True),
        sa.Column("message", sa.String, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("due", sa.Integer, nullable=False),
        sa.Column("state", sa.String, nullable=False),
    )
    op.create_index("ix_telegram_pending", "telegram_delivery", ["owner", "state", "due"])


def downgrade():
    op.drop_table("telegram_delivery")
    op.drop_table("telegram_cursor")
    op.drop_table("telegram_settings")
