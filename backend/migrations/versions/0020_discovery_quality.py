"""Keep duplicate decisions and reclassify historical discovery without removing jobs."""

import sqlalchemy as sa
from alembic import op

revision = "0020_discovery_quality"
down_revision = "0019_opportunity_enrichment"


def upgrade():
    from app.discovery.duplicates import TRUSTED_SOURCES, canonical_employer
    from app.discovery.rules import SMART_TENANTS, relevance_priority

    op.add_column("discovered_job", sa.Column("jooble_updated_local", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table(
        "job_duplicate_review",
        sa.Column("first_id", sa.Integer(), sa.ForeignKey("discovered_job.id"), primary_key=True),
        sa.Column("second_id", sa.Integer(), sa.ForeignKey("discovered_job.id"), primary_key=True),
        sa.Column("same_opportunity", sa.Boolean(), nullable=False),
        sa.CheckConstraint("first_id < second_id", name="ck_job_review_order"),
    )
    op.create_index("ix_job_duplicate_review_second_id", "job_duplicate_review", ["second_id"])
    op.execute("""CREATE TRIGGER schedule_stale_analysis AFTER UPDATE OF analysis_stale_reason ON discovered_job
        WHEN NEW.analysis_stale_reason IS NOT NULL AND NEW.analysis_stale_reason IS NOT OLD.analysis_stale_reason
        BEGIN UPDATE agent_clock SET due=min(due, CAST(strftime('%s','now') AS INTEGER) + 60)
        WHERE task='analysis'; END""")
    bind = op.get_bind()
    for key, title, description, prior in bind.execute(sa.text("SELECT id,title,description,priority FROM discovered_job")):
        priority = relevance_priority(title, description)
        if priority != prior:
            bind.execute(sa.text("""UPDATE discovered_job SET priority=:priority, match_score=NULL,
                match_key=NULL, analysis_stale_reason=CASE WHEN analysis IS NOT NULL THEN 'Role classification changed'
                ELSE analysis_stale_reason END WHERE id=:key"""), {"key":key, "priority":priority})

    for key, source, url, external in bind.execute(sa.text("SELECT id,source,url,external_id FROM discovered_job")):
        if source in TRUSTED_SOURCES:
            bind.execute(sa.text("""UPDATE discovered_job SET employer_url=:url, employer_canonical=:canonical,
                requisition=:reference WHERE id=:key AND employer_url IS NULL"""),
                {"key":key, "url":url, "canonical":canonical_employer(url),
                 "reference":external if source in SMART_TENANTS else None})


def downgrade():
    op.execute("DROP TRIGGER schedule_stale_analysis")
    op.drop_table("job_duplicate_review")
    op.drop_column("discovered_job", "jooble_updated_local")
