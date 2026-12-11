"""Local recruitment inbox and approval-bound outbox."""

import sqlalchemy as sa
from alembic import op

revision = "0008_gmail"
down_revision = "0007_applications"
branch_labels = depends_on = None


def upgrade():
    def col(name, typ=sa.String, nullable=False):
        return sa.Column(name, typ, nullable=nullable)

    def key():
        return sa.Column("id", sa.Integer, primary_key=True)

    def app():
        return sa.Column(
            "application_id", sa.Integer, sa.ForeignKey("internship_application.id")
        )

    op.create_table(
        "gmail_mailbox",
        sa.Column("account", sa.String, primary_key=True),
        col("cursor", sa.JSON),
        col("error", nullable=True),
    )
    op.create_table(
        "recruiter_message",
        key(),
        *[
            col(n)
            for n in (
                "account",
                "remote",
                "thread",
                "sender",
                "subject",
                "excerpt",
                "category",
            )
        ],
        col("received", sa.Integer),
        col("confirmed", sa.Boolean),
        app(),
        col("facts", sa.JSON),
        sa.UniqueConstraint("account", "remote"),
    )
    op.create_table(
        "gmail_outgoing",
        key(),
        col("account"),
        app(),
        sa.Column("message_id", sa.Integer, sa.ForeignKey("recruiter_message.id")),
        col("revision", sa.Integer),
        col("content", sa.JSON),
        col("state"),
        col("digest", nullable=True),
        col("remote", nullable=True),
    )
    for table in ["recruiter_message", "gmail_outgoing"]:
        op.create_index("ix_" + table + "_account", table, ["account"])


def downgrade():
    for table in ["gmail_outgoing", "recruiter_message", "gmail_mailbox"]:
        op.drop_table(table)
