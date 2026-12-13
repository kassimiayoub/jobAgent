"""Preserve provider material, owner enrichment and stale assessments."""

import sqlalchemy as sa
from alembic import op

revision = "0019_opportunity_enrichment"
down_revision = "0018_jooble_discovery"

FIELDS = {
    "employer_url": sa.String(), "employer_canonical": sa.String(), "requisition": sa.String(),
    "duration_months": sa.Integer(), "discovered_at": sa.DateTime(), "enriched_at": sa.DateTime(),
    "description_source": sa.String(), "analysis_stale_reason": sa.String(),
    "previous_analysis": sa.JSON(),
}
SECTIONS = "'skill','framework','programming','education','experience','project','language','availability','duration','destination'"


def profile_triggers(clear, precise):
    update = "(OLD.verified OR NEW.verified) AND NEW.section IN (" + SECTIONS + ")"
    if precise:
        update = f"""((OLD.verified AND OLD.section IN ({SECTIONS})) OR (NEW.verified AND NEW.section IN ({SECTIONS})))
          AND (OLD.verified IS NOT NEW.verified OR OLD.section IS NOT NEW.section
               OR OLD.value IS NOT NEW.value OR OLD.fields IS NOT NEW.fields)"""
    for action, condition in [
        ("INSERT", f"NEW.verified AND NEW.section IN ({SECTIONS})"),
        ("DELETE", f"OLD.verified AND OLD.section IN ({SECTIONS})"),
        ("UPDATE", update),
    ]:
        op.execute(f"DROP TRIGGER invalidate_match_{action}")
        op.execute(f"CREATE TRIGGER invalidate_match_{action} AFTER {action} ON profile_item "
                   f"WHEN {condition} BEGIN {clear}; END")


def upgrade():
    for name, kind in FIELDS.items():
        op.add_column("discovered_job", sa.Column(name, kind))
    op.create_index("ix_discovered_job_employer_canonical", "discovered_job", ["employer_canonical"])
    op.create_index("ix_discovered_job_requisition", "discovered_job", ["requisition"])
    profile_triggers("UPDATE discovered_job SET match_key=NULL, match_score=NULL, "
                     "analysis_stale_reason='Verified candidate evidence changed' "
                     "WHERE match_key IS NOT NULL OR (analysis IS NOT NULL AND analysis_stale_reason IS NULL)", True)
    op.execute("DROP TRIGGER invalidate_match_job")
    op.execute("""CREATE TRIGGER invalidate_match_job
        AFTER UPDATE OF title, description, location, duration_months, description_is_snippet ON discovered_job
        WHEN (NEW.title IS NOT OLD.title OR NEW.description IS NOT OLD.description OR NEW.location IS NOT OLD.location
              OR NEW.duration_months IS NOT OLD.duration_months OR NEW.description_is_snippet IS NOT OLD.description_is_snippet)
            AND (NEW.analysis IS NOT NULL OR NEW.match_key IS NOT NULL)
        BEGIN
            UPDATE discovered_job SET match_key=NULL, match_score=NULL,
                analysis_stale_reason='Opportunity evidence changed' WHERE id=NEW.id;
        END""")


def downgrade():
    profile_triggers("UPDATE discovered_job SET match_score=NULL, match_key=NULL, analysis=NULL WHERE match_key IS NOT NULL", False)
    op.execute("DROP TRIGGER invalidate_match_job")
    op.execute("CREATE TRIGGER invalidate_match_job AFTER UPDATE OF title, description, location, state ON discovered_job "
               "BEGIN UPDATE discovered_job SET match_score=NULL, match_key=NULL, analysis=NULL WHERE id=NEW.id; END")
    op.drop_index("ix_discovered_job_employer_canonical", table_name="discovered_job")
    op.drop_index("ix_discovered_job_requisition", table_name="discovered_job")
    for name in reversed(FIELDS):
        op.drop_column("discovered_job", name)
