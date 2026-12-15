"""Retain employer provenance and separate availability evidence from source sightings."""

from alembic import op
import sqlalchemy as sa

revision = "0021_listing_evidence"
down_revision = "0020_discovery_quality"


def upgrade():
    from app.discovery.availability import explicit_closure
    from app.discovery.rules import normalized_employer, relevance_priority

    for name, kind in (("original_company", sa.String), ("company_source", sa.String),
                       ("availability_source", sa.String), ("availability_verified_at", sa.DateTime)):
        op.add_column("discovered_job", sa.Column(name, kind))
    op.add_column("discovery_search", sa.Column("agent_batch", sa.Integer))
    bind = op.get_bind()
    for row in bind.execute(sa.text("SELECT id, company, title, description, original_description, "
                                    "unavailable, description_source, enriched_at FROM discovered_job")).mappings():
        company, provenance = normalized_employer(row["company"], row["title"], row["description"])
        if row["enriched_at"] and company == row["company"]:
            provenance = "historical"
        closed = explicit_closure(row["description"]) or explicit_closure(row["original_description"])
        bind.execute(sa.text("""UPDATE discovered_job SET company=:company, original_company=:raw,
            company_source=:provenance, unavailable=:unavailable, availability_source=:source,
            priority=:priority WHERE id=:id"""), dict(
            company=company, raw=row["company"], provenance=provenance,
            unavailable=bool(row["unavailable"] or closed),
            source="historical" if row["unavailable"] else "stored_notice" if closed else None,
            priority=relevance_priority(row["title"], row["description"]), id=row["id"],
        ))


def downgrade():
    op.drop_column("discovery_search", "agent_batch")
    for name in ("availability_verified_at", "availability_source", "company_source", "original_company"):
        op.drop_column("discovered_job", name)
