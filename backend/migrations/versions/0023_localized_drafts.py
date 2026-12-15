"""Store owner-reviewable localized wording separately from verified profile facts."""

import sqlalchemy as sa
from alembic import op

revision = "0023_localized_drafts"
down_revision = "0022_mail_draft_versions"


def upgrade():
    op.create_table(
        "profile_localized_draft",
        sa.Column("item_id", sa.Integer, sa.ForeignKey("profile_item.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("language", sa.String(2), primary_key=True),
        sa.Column("wording", sa.Text(), nullable=False),
        sa.Column("evidence_hash", sa.String(64), nullable=False),
        sa.CheckConstraint("language IN ('fr', 'en')", name="ck_localization_language"),
    )


def downgrade():
    op.drop_table("profile_localized_draft")
