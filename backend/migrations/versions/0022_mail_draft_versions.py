"""Keep prior exact versions of locally edited email drafts."""

from alembic import op
import sqlalchemy as sa

revision = "0022_mail_draft_versions"
down_revision = "0021_listing_evidence"


def upgrade():
    op.create_table(
        "gmail_outgoing_version",
        sa.Column("draft_id", sa.Integer, sa.ForeignKey("gmail_outgoing.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("revision", sa.Integer, primary_key=True),
        sa.Column("content", sa.JSON, nullable=False),
        sa.Column("digest", sa.String),
    )


def downgrade():
    op.drop_table("gmail_outgoing_version")
