"""Cache matching results and invalidate verified evidence on edits."""

from alembic import op
import sqlalchemy as sa

revision = "0005_matching"
down_revision = "0004_discovery_presets"
branch_labels = depends_on = None


def upgrade():
    for name, kind in [
        ("match_score", sa.Integer),
        ("match_key", sa.String),
        ("analysis", sa.JSON),
    ]:
        op.add_column("discovered_job", sa.Column(name, kind))
    clear = "UPDATE discovered_job SET match_score=NULL, match_key=NULL, analysis=NULL WHERE match_key IS NOT NULL"
    for action, condition in [
        ("INSERT", "NEW.verified"),
        ("DELETE", "OLD.verified"),
        ("UPDATE", "OLD.verified OR NEW.verified"),
    ]:
        ref = "OLD" if action == "DELETE" else "NEW"
        sections = "'skill','framework','programming','education','experience','project','language','availability','duration','destination'"
        condition = f"({condition}) AND {ref}.section IN ({sections})"
        op.execute(
            f"CREATE TRIGGER invalidate_match_{action} AFTER {action} ON profile_item WHEN {condition} BEGIN {clear}; END"
        )
    op.execute(
        "CREATE TRIGGER invalidate_match_job AFTER UPDATE OF title, description, location, state ON discovered_job BEGIN UPDATE discovered_job SET match_score=NULL, match_key=NULL, analysis=NULL WHERE id=NEW.id; END"
    )


def downgrade():
    for suffix in ["INSERT", "DELETE", "UPDATE", "job"]:
        op.execute("DROP TRIGGER invalidate_match_" + suffix)
    for name in ["analysis", "match_key", "match_score"]:
        op.drop_column("discovered_job", name)
