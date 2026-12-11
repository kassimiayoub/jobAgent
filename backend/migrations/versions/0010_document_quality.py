"""Correct verified, unambiguous legacy programming entries in place."""

import json

from alembic import op
import sqlalchemy as sa

from app.profile.languages import programming_name

revision = "0010_document_quality"
down_revision = "0009_matching_quality"
branch_labels = depends_on = None


def upgrade():
    db = op.get_bind()
    rows = db.execute(sa.text(
        "SELECT id,value,fields FROM profile_item WHERE verified=1 AND section='language'"
    )).all()
    repaired = [{"key": row.id} for row in rows if programming_name(row.value) and not json.loads(row.fields)]
    if repaired:
        db.execute(sa.text("UPDATE profile_item SET section='programming' WHERE id=:key"), repaired)
        db.execute(sa.text("UPDATE master_profile SET revision=revision+1"))


def downgrade():
    # Preserve the corrected profile classification.
    pass
