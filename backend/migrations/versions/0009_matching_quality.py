"""Reclassify stored listings and invalidate derived matching caches."""

import json

from alembic import op
import sqlalchemy as sa

from app.discovery.rules import relevance_priority
from app.matching.rules import skill_key, technologies

revision = "0009_matching_quality"
down_revision = "0008_gmail"
branch_labels = depends_on = None


def upgrade():
    db = op.get_bind()
    last = 0
    while rows := db.execute(
        sa.text("SELECT id, title, description, skills FROM discovered_job WHERE id > :last ORDER BY id LIMIT 100"),
        {"last": last},
    ).all():
        updates = []
        for row in rows:
            skills = json.loads(row.skills)
            terms = technologies(row.title + "\n" + row.description, skills)
            updates.append({
                "key": row.id,
                "priority": relevance_priority(row.title, row.description),
                "skills": json.dumps([skill for skill in skills if skill_key(skill) in terms]),
            })
        db.execute(sa.text(
            "UPDATE discovered_job SET priority=:priority, skills=:skills, "
            "match_score=NULL, match_key=NULL, analysis=NULL WHERE id=:key"
        ), updates)
        last = rows[-1].id


def downgrade():
    # Scores and priority are derived values. Re-analysis recomputes them on demand.
    pass
