from datetime import date, datetime
from sqlalchemy import CheckConstraint, ForeignKey, JSON, Index, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, column_property, mapped_column
from app.database import Base


class Job(Base):
    __tablename__ = "discovered_job"
    id: Mapped[int] = mapped_column(primary_key=True)
    __table_args__ = (UniqueConstraint("source", "external_id"),)
    external_id: Mapped[str | None]
    listing_url: Mapped[str]
    identity: Mapped[str] = mapped_column(index=True)
    canonical_url: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    company: Mapped[str]
    location: Mapped[str]
    published: Mapped[date | None] = mapped_column(index=True)
    url: Mapped[str]
    source: Mapped[str]
    description: Mapped[str] = mapped_column(Text, deferred=True)
    original_description: Mapped[str] = mapped_column(Text, deferred=True)
    skills: Mapped[list] = mapped_column(JSON)
    match_score: Mapped[int | None]
    match_key: Mapped[str | None]
    analysis: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), deferred=True)
    analysis_version = column_property(analysis["version"].as_string())
    analysis_stale_reason: Mapped[str | None]
    previous_analysis: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), deferred=True)
    employer_url: Mapped[str | None]
    employer_canonical: Mapped[str | None] = mapped_column(index=True)
    requisition: Mapped[str | None] = mapped_column(index=True)
    duration_months: Mapped[int | None]
    discovered_at: Mapped[datetime | None]
    enriched_at: Mapped[datetime | None]
    description_source: Mapped[str | None]
    last_seen: Mapped[datetime | None]
    jooble_url: Mapped[str | None]
    jooble_origin: Mapped[str | None]
    jooble_updated: Mapped[datetime | None]
    jooble_updated_local: Mapped[bool] = mapped_column(server_default=text("0"))
    description_is_snippet: Mapped[bool] = mapped_column(server_default=text("0"))
    original_company: Mapped[str | None]
    company_source: Mapped[str | None]
    availability_verified_at: Mapped[datetime | None]
    availability_source: Mapped[str | None]
    unavailable: Mapped[bool] = mapped_column(server_default=text("0"))
    has_description = column_property(func.length(func.trim(description)) > 0)
    priority: Mapped[int] = mapped_column(index=True)
    state: Mapped[str] = mapped_column(default="discovered", index=True)


class Search(Base):
    __tablename__ = "discovery_search"
    __table_args__ = (
        Index(
            "uq_discovery_active",
            "status",
            unique=True,
            sqlite_where=text("status='running'"),
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    started: Mapped[datetime]
    status: Mapped[str]
    config: Mapped[dict] = mapped_column(JSON)
    reports: Mapped[list] = mapped_column(JSON)
    current: Mapped[str | None]
    agent_batch: Mapped[int | None]
    jooble_requests: Mapped[int] = mapped_column(server_default=text("0"))


class SourceLimit(Base):
    __tablename__ = "discovery_source_limit"
    source: Mapped[str] = mapped_column(primary_key=True)
    available: Mapped[float]
    last_error: Mapped[str | None]
    checked: Mapped[float | None]


class SavedSearch(Base):
    __tablename__ = "discovery_preset"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    config: Mapped[dict] = mapped_column(JSON)


class JoobleUsage(Base):
    __tablename__ = "jooble_usage"
    __table_args__ = (CheckConstraint("requests >= 0 AND requests <= 100", name="ck_jooble_requests"),)

    day: Mapped[date] = mapped_column(primary_key=True)
    requests: Mapped[int]


class DuplicateReview(Base):
    __tablename__ = "job_duplicate_review"
    __table_args__ = (CheckConstraint("first_id < second_id", name="ck_job_review_order"),)

    first_id: Mapped[int] = mapped_column(ForeignKey("discovered_job.id"), primary_key=True)
    second_id: Mapped[int] = mapped_column(ForeignKey("discovered_job.id"), primary_key=True, index=True)
    same_opportunity: Mapped[bool]
