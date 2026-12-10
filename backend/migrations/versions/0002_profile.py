"""Singleton profile, review queue and private source documents."""
from alembic import op
import sqlalchemy as sa

revision = "0002_profile"
down_revision = "0001_workspace"
branch_labels = depends_on = None


def upgrade():
    op.create_table("master_profile", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("revision", sa.Integer, nullable=False), sa.CheckConstraint("id = 1"))
    op.execute("INSERT INTO master_profile (id, revision) VALUES (1, 0)")
    op.create_table("profile_item", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("profile_id", sa.Integer, sa.ForeignKey("master_profile.id"), nullable=False),
                    sa.Column("verified", sa.Boolean, nullable=False),
                    sa.Column("section", sa.String(32), nullable=False),
                    sa.Column("value", sa.String, nullable=False),
                    sa.Column("fields", sa.JSON, nullable=False),
                    sa.Column("source", sa.String, nullable=False))
    op.create_index("ix_profile_item_verified", "profile_item", ["verified"])
    op.create_table("profile_cv", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("profile_id", sa.Integer, sa.ForeignKey("master_profile.id"), nullable=False),
                    sa.Column("label", sa.String, nullable=False),
                    sa.Column("content", sa.LargeBinary, nullable=False))


def downgrade():
    op.drop_table("profile_cv")
    op.drop_table("profile_item")
    op.drop_table("master_profile")
