"""Store local interview plans and Google event identities."""

from alembic import op
import sqlalchemy as sa

revision = "0012_calendar"
down_revision = "0011_application_packages"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "calendar_settings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("owner", sa.String),
        sa.Column("calendar_id", sa.String),
        sa.Column("timezone", sa.String, nullable=False),
    )
    op.create_table(
        "interview",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("uid", sa.String, nullable=False, unique=True),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("application_id", sa.Integer, sa.ForeignKey("internship_application.id")),
        sa.Column("message_id", sa.Integer, sa.ForeignKey("recruiter_message.id"), unique=True),
        sa.Column("details", sa.JSON, nullable=False),
        sa.Column("starts", sa.Integer),
        sa.Column("ends", sa.Integer),
        sa.Column("owner", sa.String),
        sa.Column("calendar_id", sa.String),
        sa.Column("remote", sa.String),
        sa.Column("etag", sa.String),
        sa.Column("state", sa.String, nullable=False),
        sa.UniqueConstraint("owner", "calendar_id", "remote"),
    )
    op.create_index("ix_interview_start", "interview", ["starts"])


def downgrade():
    op.drop_table("interview")
    op.drop_table("calendar_settings")
