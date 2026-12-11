"""Application tracker and immutable approval audit."""

import sqlalchemy as sa
from alembic import op

revision = "0007_applications"
down_revision = "0006_documents"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "internship_application",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "job_id",
            sa.Integer,
            sa.ForeignKey("discovered_job.id"),
            nullable=False,
            unique=True,
        ),
        *[
            sa.Column(key, sa.String, nullable=False)
            for key in ("url", "status", "notes")
        ],
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("contents", sa.JSON, nullable=False),
        *[
            sa.Column(key, sa.Integer, sa.ForeignKey("generated_document.id"))
            for key in ("cv_id", "letter_id", "email_id")
        ],
        sa.Column("review_digest", sa.String),
        sa.Column("approval", sa.JSON),
        sa.Column("created", sa.DateTime, nullable=False),
        sa.Column("updated", sa.DateTime, nullable=False),
        sa.Column("submitted", sa.DateTime),
        sa.Column("responded", sa.DateTime),
    )
    op.create_index(
        "ix_internship_application_status", "internship_application", ["status"]
    )
    op.create_table(
        "application_event",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "application_id",
            sa.Integer,
            sa.ForeignKey("internship_application.id"),
            nullable=False,
        ),
        sa.Column("created", sa.DateTime, nullable=False),
        *[
            sa.Column(key, sa.String, nullable=False)
            for key in ("action", "status", "detail")
        ],
        sa.Column("approval", sa.JSON),
    )
    op.create_index(
        "ix_application_event_application_id", "application_event", ["application_id"]
    )


def downgrade():
    op.drop_table("application_event")
    op.drop_table("internship_application")
