import hashlib
from urllib.parse import parse_qs, urlsplit
import re
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, HttpUrl, field_validator
from sqlalchemy import and_, case, false, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agent.models import Control, Policy
from app.discovery import jooble
from app.discovery.duplicates import suggestions
from app.discovery.enrichment import Enrichment, apply_owner_enrichment
from app.discovery.models import DuplicateReview, Job, SavedSearch, Search, SourceLimit
from app.profile.store import verified_entries
from app.discovery.rules import (
    Config,
    KEYWORDS,
    SOURCES,
    allowed,
    canonical_url,
    fold,
    default_age,
    freshness,
    relevance_priority,
    relevance_label,
    preferences,
    safe_url,
)
from app.discovery.availability import active_opportunities, availability as listing_availability, explicit_closure, record_evidence
from app.discovery.service import event, store_job
from app.matching.rules import VERSION
from app.matching.api import strong_assessment

router = APIRouter(prefix="/api/profile/discovery", tags=["Discovery"])


def brief(job):
    assessment = ("current" if job.analysis_version == VERSION and not job.analysis_stale_reason else "stale"
                  if job.analysis_version or job.match_score is not None else "pending")
    return {
        k: getattr(job, k)
        for k in (
            "id",
            "title",
            "company",
            "location",
            "published",
            "url",
            "source",
            "state",
            "priority",
            "skills",
        )
    } | {
        "match_score": job.match_score if assessment == "current" else None,
        "analysis_state": assessment,
        "analysis_stale_reason": (job.analysis_stale_reason or "Matching rules changed") if assessment == "stale" else None,
        "employer_url": job.employer_url,
        "requisition": job.requisition,
        "duration_months": job.duration_months,
        "discovered_at": job.discovered_at.replace(tzinfo=UTC) if job.discovered_at else None,
        "enriched_at": job.enriched_at.replace(tzinfo=UTC) if job.enriched_at else None,
        "description_source": job.description_source or ("excerpt" if job.description_is_snippet else job.source),
        "freshness": freshness(job.published),
        "last_seen": job.last_seen.replace(tzinfo=UTC) if job.last_seen else None,
        "availability_verified_at": job.availability_verified_at.replace(tzinfo=UTC) if job.availability_verified_at else None,
        "availability_source": job.availability_source,
        "original_company": job.original_company,
        "company_source": job.company_source,
        "jooble_url": job.jooble_url,
        "jooble_origin": job.jooble_origin,
        "jooble_updated": (job.jooble_updated.replace(tzinfo=None if job.jooble_updated_local else UTC)
                           if job.jooble_updated else None),
        "jooble_updated_local": job.jooble_updated_local,
        "description_is_snippet": job.description_is_snippet,
        "availability": listing_availability(job),
        "relevance": relevance_label(job.priority),
    }


@router.get("/config")
def config(request: Request):
    with Session(request.app.state.engine) as db:
        defaults, skills, locations = preferences(db)
        last = db.scalar(select(Search).order_by(Search.id.desc()).limit(1))
        return {
            "defaults": defaults,
            "previous": last.config if last else None,
            "keywords": KEYWORDS,
            "locations": locations,
            "skills": skills,
            "sources": {k: SOURCES[k] for k in allowed()},
        }


@router.get("/sources")
def source_status(request: Request):
    with Session(request.app.state.engine) as db:
        states = {row.source: row for row in db.scalars(select(SourceLimit))}
        result = {
            source: {
                "available": row.available,
                "checked": row.checked,
                "error": row.last_error,
            }
            if (row := states.get(source))
            else {"available": 0, "checked": None, "error": None}
            for source in allowed() if source != jooble.SOURCE
        }
    return {**result, jooble.SOURCE: request.app.state.discovery.jooble_status()}


@router.post("/sources/jooble/test")
async def test_jooble(request: Request):
    return await request.app.state.discovery.test_jooble()


class Preset(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    config: Config

    @field_validator("name")
    @classmethod
    def strip_name(cls, value):
        if not value.strip():
            raise ValueError("Enter a search name")
        return value.strip()


@router.get("/presets")
def list_presets(request: Request):
    with Session(request.app.state.engine) as db:
        return [
            dict(id=row.id, name=row.name, config=row.config)
            for row in db.scalars(select(SavedSearch).order_by(SavedSearch.name))
        ]


@router.post("/presets", status_code=201)
def save_preset(body: Preset, request: Request):
    try:
        with Session(request.app.state.engine) as db, db.begin():
            preset = SavedSearch(name=body.name, config=body.config.model_dump())
            db.add(preset)
            db.flush()
            return {"id": preset.id}
    except IntegrityError:
        raise HTTPException(409, "A search with this name already exists") from None


@router.post("/presets/{key}/remove")
def remove_preset(key: int, request: Request):
    with Session(request.app.state.engine) as db, db.begin():
        row = db.get(SavedSearch, key)
        if not row:
            raise HTTPException(404, "Saved search not found")
        db.delete(row)
        return {"id": key}


class ManualListing(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    title: str = Field(default="", max_length=300)
    company: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=20000)
    published: date | None = None

    @field_validator("url")
    @classmethod
    def check_link(cls, value):
        if not safe_url(value):
            raise ValueError("Enter an HTTP or HTTPS job URL without credentials")
        HttpUrl(value)
        return value


def listing_identity(url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        match = re.fullmatch(r"/jobs/view/(?:[^/]+-)?([0-9]+)", parts.path.rstrip("/"))
        if match:
            key = match[1]
            return f"https://www.linkedin.com/jobs/view/{key}", "linkedin-manual", key
    if host == "indeed.com" or host.endswith(".indeed.com") or host in {"ma.indeed.com", "www.indeed.fr"}:
        key = parse_qs(parts.query).get("jk", [""])[0]
        if parts.path == "/viewjob" and re.fullmatch(r"[a-fA-F0-9]{8,32}", key):
            return f"https://www.indeed.com/viewjob?jk={key.lower()}", "indeed-manual", key.lower()
    return canonical_url(url), "manual", None


@router.post("/jobs/manual")
def manual_import(body: ManualListing, request: Request):
    return save_manual_listing(body, request)


def save_manual_listing(body: ManualListing, request: Request, *, provenance="owner"):
    url, source, external_id = listing_identity(body.url)
    if body.published and body.published > datetime.now(UTC).date():
        raise HTTPException(422, "Enter a publication date on or before today.")
    title = body.title.strip() or urlsplit(url).hostname
    company, location = body.company.strip(), body.location.strip()
    identity = "\x1f".join(map(fold, (title, company, location))) if company else url
    with Session(request.app.state.engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        job, created = store_job(
            db,
            source,
            dict(
                title=title,
                company=company,
                original_company=company,
                company_source=provenance if company else None,
                description_source="native_alert" if provenance == "native_alert" else None,
                location=location,
                description=body.description,
                original_description=body.description,
                published=body.published,
                priority=relevance_priority(title, body.description),
                skills=[],
                identity=hashlib.sha256(identity.encode()).hexdigest(),
                external_id=external_id,
                url=body.url,
                listing_url=url,
                canonical_url=url,
            ),
        )
        if explicit_closure(body.description):
            record_evidence(job, closed=True, source="owner")
        if created:
            event(db, "Manual job link saved")
        elif (not job.description.strip() or job.description_is_snippet) and body.description.strip():
            job.description_is_snippet = False
            job.description = body.description
            job.description_source = "owner"
            if company:
                job.company_source = "owner"
            job.title, job.company, job.location = body.title.strip() or job.title, company or job.company, location or job.location
            job.published = body.published or job.published
            job.priority = relevance_priority(job.title, job.description)
            event(db, "Incomplete job listing supplemented")
        return {"id": job.id, "created": created}


@router.post("/searches", status_code=202)
async def start(config: Config, request: Request):
    return enqueue(config, request)


def enqueue(config: Config, request: Request, *, resume=False, search_id=None, agent_batch=None, park=False):
    if not config.combinations():
        raise HTTPException(422, "Select a Moroccan location for Jooble or include another source.")
    try:
        with Session(request.app.state.engine) as db, db.begin():
            _, skills, _ = preferences(db)
            row = db.get(Search, search_id) if search_id else None
            if not search_id and resume:
                row = db.scalar(select(Search).where(Search.config == config.model_dump())
                                .order_by(Search.id.desc()).limit(1))
            if agent_batch and row and row.agent_batch == agent_batch and row.status in {"completed", "partial", "failed", "cancelled"}:
                return {"id": row.id, "already_finished": True}
            if search_id and (not row or row.status not in {"interrupted", "paused"}):
                raise HTTPException(409, "Search is no longer resumable.")
            if park and row and row.status == "running":
                return {"id": row.id, "deferred_until": request.app.state.discovery.now() + 60,
                        "remaining": len(config.combinations())}
            if not row or row.status not in {"interrupted", "paused"}:
                row = Search(started=datetime.now(UTC), config=config.model_dump(), reports=[],
                             status="paused" if park else "running")
                db.add(row)
            else:
                waiting = {(r["source"], r["keyword"], r["location"]): r for r in row.reports}
                unfinished = [waiting.get(unit, {}) for unit in config.combinations()
                              if unit not in waiting or "next_offset" in waiting[unit]]
                if agent_batch:
                    row.agent_batch = agent_batch
                if resume and unfinished and all(r.get("deferred_until", 0) > request.app.state.discovery.now() for r in unfinished):
                    return {"id": row.id, "deferred_until": min(r["deferred_until"] for r in unfinished),
                            "remaining": len(unfinished)}
                row.status = "paused" if park else "running"
            if agent_batch:
                row.agent_batch = agent_batch
            initial = sum(report["added"] for report in row.reports)
            db.flush()
            if park:
                remaining = len(config.combinations()) - sum("next_offset" not in r for r in row.reports)
                return {"id": row.id, "deferred_until": request.app.state.discovery.now() + 1, "remaining": remaining}
            key = row.id
            event(db, "Discovery search started")
    except IntegrityError:
        raise HTTPException(409, "A search is already running") from None
    request.app.state.discovery.start(key, config, skills, yield_cooldown=resume)
    return {"id": key, **({"initial":initial} if resume else {})}


@router.post("/searches/{key}/resume", status_code=202)
async def resume(key: int, request: Request):
    with Session(request.app.state.engine) as db:
        row = db.get(Search, key)
        if not row:
            raise HTTPException(404, "Search not found.")
        config = Config.model_validate(row.config)
    return enqueue(config, request, search_id=key)


@router.post("/searches/{key}/cancel")
async def cancel(key: int, request: Request):
    runner = request.app.state.discovery
    if runner.active == key and runner.task and not runner.task.done():
        await runner.stop()
    else:
        with Session(request.app.state.engine) as db, db.begin():
            db.execute(text("BEGIN IMMEDIATE"))
            row = db.get(Search, key)
            if not row or row.status not in {"paused", "interrupted"}:
                raise HTTPException(409, "This search has already ended")
            row.status = "cancelled"
            event(db, "Discovery search cancelled")
    return {"status": "cancelled"}


@router.get("/searches")
def history(request: Request, page: int = Query(1, ge=1)):
    with Session(request.app.state.engine) as db:
        return [
            {
                "id": r.id,
                "started": r.started.replace(tzinfo=UTC),
                "status": r.status,
                "config": r.config,
                "current": r.current,
                "planned": len(Config.model_construct(**r.config).combinations()),
                "jooble_requests": r.jooble_requests,
                "reports": [{k: v for k, v in report.items() if k != "job_ids"} for report in r.reports],
            }
            for r in db.scalars(
                select(Search)
                .order_by(Search.id.desc())
                .offset((page - 1) * 10)
                .limit(10)
            )
        ]


@router.get("/stats")
def stats(request: Request):
    with Session(request.app.state.engine) as db:
        age = default_age()
        cutoff = datetime.now(UTC).date() - timedelta(days=age)
        available = (Job.state != "dismissed") & ~Job.unavailable
        recent = Job.published >= cutoff
        policy = Policy.model_validate(db.get_one(Control, 1).policy)
        timezone = ZoneInfo(policy.timezone)
        today = datetime.now(timezone).date()
        start = today - timedelta(days=6)
        start_utc = datetime.combine(start, time.min, timezone).astimezone(UTC).replace(tzinfo=None)
        daily = {start + timedelta(days=offset): {"searches": 0, "added": 0} for offset in range(7)}
        report = func.json_each(Search.reports).table_valued("value", joins_implicitly=True)
        runs = select(Search.started, func.coalesce(func.sum(func.json_extract(report.c.value, "$.added")), 0)).outerjoin(
            report, text("1 = 1")
        ).where(Search.started >= start_utc).group_by(Search.id)
        for started, added in db.execute(runs):
            day = started.replace(tzinfo=UTC).astimezone(timezone).date()
            if day in daily:
                daily[day]["searches"] += 1
                daily[day]["added"] += added
        source_counts = db.execute(select(Job.source, func.count(Job.id)).group_by(Job.source).order_by(func.count(Job.id).desc(), Job.source))
        name = next(iter(verified_entries(db, {"name"})), None)
        return {
            "total": db.scalar(select(func.count(Job.id))),
            "first_name": next(iter(name.value.split()), "") if name else None,
            "today": daily[today]["added"],
            "activity": [{"date": day, **counts} for day, counts in daily.items()],
            "sources": [{"label": SOURCES.get(source, {"manual": "Manual import", "linkedin-manual": "LinkedIn · manual",
                                                        "indeed-manual": "Indeed · manual"}.get(source, source)),
                         "count": count} for source, count in source_counts],
            "strong": db.scalar(select(func.count(Job.id)).where(
                available, *strong_assessment(policy.minimum_score), *([recent] if age else []),
            )),
            "review": db.scalar(select(func.count(Job.id)).where(available, Job.priority >= 0, or_(
                Job.priority == 0, ~Job.has_description, Job.description_is_snippet, or_(func.coalesce(Job.analysis_version, "") != VERSION, Job.analysis_stale_reason.is_not(None)),
                Job.match_score.is_(None), func.json_array_length(Job.analysis["unresolved_requirements"]) > 0,
                func.json_array_length(Job.analysis["required_competency_gaps"]) > 0,
            ))),
            "relevant": db.scalar(
                select(func.count(Job.id)).where(available, Job.priority > 0, *([or_(recent, Job.published.is_(None) & (Job.source == jooble.SOURCE))] if age else []))
            ),
            "irrelevant": db.scalar(select(func.count(Job.id)).where(Job.priority < 0)),
            "unanalyzed": db.scalar(select(func.count(Job.id)).where(or_(func.coalesce(Job.analysis_version, "") != VERSION, Job.analysis_stale_reason.is_not(None)))),
            "stale": db.scalar(select(func.count(Job.id)).where(Job.published < cutoff)) if age else 0,
            "searches": db.scalar(select(func.count(Search.id))),
            "recent": [
                brief(j)
                for j in db.scalars(
                    select(Job)
                    .where(*active_opportunities(), Job.priority >= 2)
                    .order_by(recent.desc() if age else Job.published.desc(), (Job.priority > 0).desc(), Job.id.desc())
                    .limit(4)
                )
            ],
        }


@router.get("/jobs")
def jobs(
    request: Request,
    q: str = Query("", max_length=150),
    location: str = Query("", max_length=150),
    state: Literal["all", "discovered", "shortlisted", "dismissed"] = "all",
    relevance: Literal["all", "useful", "relevant", "potential", "transition", "irrelevant", "uncertain", "not_internship"] = "all",
    source: str = Query("", max_length=50),
    date_status: Literal["all", "recent", "unknown", "stale"] = "all",
    completeness: Literal["all", "full", "incomplete"] = "all",
    analysis_state: Literal["all", "current", "stale", "pending"] = "all",
    sort: Literal["match_score", "priority", "published", "company", "recent"] = "priority",
    page: int = Query(1, ge=1),
    size: int = Query(15, ge=1, le=50),
):
    stmt = select(Job)
    if q:
        stmt = stmt.where(
            or_(
                Job.title.icontains(q, autoescape=True),
                Job.company.icontains(q, autoescape=True),
            )
        )
    if location:
        stmt = stmt.where(Job.location.icontains(location, autoescape=True))
    if state != "all":
        stmt = stmt.where(Job.state == state)
    if relevance != "all":
        stmt = stmt.where({
            "useful": and_(Job.priority >= 2, *active_opportunities()) if state in {"all", "discovered"} else Job.priority > 0,
            "relevant": Job.priority >= 4, "potential": Job.priority.between(2, 3), "transition": Job.priority == 1,
            "irrelevant": Job.priority == -1, "not_internship": Job.priority == -2, "uncertain": Job.priority == 0,
        }[relevance])
    if source:
        stmt = stmt.where(or_(Job.source == source, Job.jooble_url.is_not(None)) if source == jooble.SOURCE else Job.source == source)
    if completeness != "all":
        incomplete = Job.description_is_snippet | ~Job.has_description
        stmt = stmt.where(incomplete if completeness == "incomplete" else ~incomplete)
    if date_status != "all":
        days = default_age()
        dated = Job.published.is_not(None)
        stale = (Job.published < datetime.now(UTC).date() - timedelta(days=days)) if days else false()
        stmt = stmt.where({"recent": dated & ~stale, "unknown": ~dated, "stale": stale}[date_status])
    if analysis_state != "all":
        present = or_(Job.analysis_version.is_not(None), Job.match_score.is_not(None))
        current = (Job.analysis_version == VERSION) & Job.analysis_stale_reason.is_(None)
        stmt = stmt.where({"current": current, "stale": present & ~func.coalesce(current, False), "pending": ~present}[analysis_state])
    geography = case(*((func.matches_location(region, Job.location), place)
                       for place, region in enumerate(("Morocco", "France", "Remote"))), else_=3)
    order = {
        "priority": Job.priority.desc(),
        "match_score": Job.match_score.desc(),
        "published": Job.published.desc(),
        "company": Job.company.asc(),
        "recent": Job.id.desc(),
    }[sort]
    recent = ~Job.unavailable & Job.has_description & (Job.published.is_not(None))
    if days := default_age():
        recent &= Job.published >= datetime.now(UTC).date() - timedelta(days=days)
    current_score = case(((Job.analysis_version == VERSION) & Job.analysis_stale_reason.is_(None), Job.match_score))
    columns = (recent.desc(), Job.priority.desc(), geography, Job.published.is_(None), Job.published.desc()) if sort == "priority" else (
        (recent.desc(), current_score.desc()) if sort == "match_score" else (order,)
    )
    with Session(request.app.state.engine) as db:
        total = db.scalar(
            select(func.count()).select_from(stmt.with_only_columns(Job.id).subquery())
        )
        return {
            "total": total,
            "items": [
                brief(j)
                for j in db.scalars(
                    stmt.order_by(*columns, Job.id.desc())
                    .offset((page - 1) * size)
                    .limit(size)
                )
            ],
        }


@router.get("/jobs/{key}")
def detail(key: int, request: Request):
    with Session(request.app.state.engine) as db:
        job = db.get(Job, key)
        if not job:
            raise HTTPException(404, "Opportunity not found")
        payload = brief(job)
        return payload | {
            "analysis": job.analysis if payload["analysis_state"] == "current" else None,
            "previous_analysis": job.analysis if payload["analysis_state"] == "stale" else job.previous_analysis,
            "description": job.description,
            "original_description": job.original_description,
            "duplicate_candidates": suggestions(db, job),
        }


@router.post("/jobs/{key}/enrich")
def enrich(key: int, data: Enrichment, request: Request):
    with Session(request.app.state.engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        job = db.get(Job, key)
        if job is None:
            raise HTTPException(404, "Opportunity not found")
        apply_owner_enrichment(job, data)
        event(db, "Opportunity enriched with owner-reviewed information")
        return {"id": job.id}


class DuplicateDecision(BaseModel):
    job_id: int = Field(gt=0)
    same_opportunity: bool


@router.post("/jobs/{key}/duplicate-review")
def review_duplicate(key: int, decision: DuplicateDecision, request: Request):
    with Session(request.app.state.engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        job = db.get(Job, key)
        if not job or decision.job_id not in {row["id"] for row in suggestions(db, job)}:
            raise HTTPException(409, "Review the current duplicate candidates before saving")
        first, second = sorted((key, decision.job_id))
        db.merge(DuplicateReview(first_id=first, second_id=second, same_opportunity=decision.same_opportunity))
        event(db, "Opportunity duplicate review saved")
        return {"id": key}


class Availability(BaseModel):
    unavailable: bool


@router.post("/jobs/{key}/availability")
def set_availability(key: int, availability: Availability, request: Request):
    with Session(request.app.state.engine) as db, db.begin():
        job = db.get(Job, key)
        if not job:
            raise HTTPException(404, "Opportunity not found")
        record_evidence(job, closed=availability.unavailable, source="owner")
        db.flush()
        return brief(job)


class Decision(BaseModel):
    state: Literal["discovered", "shortlisted", "dismissed"]


@router.post("/jobs/{key}/state")
def decide(key: int, decision: Decision, request: Request):
    with Session(request.app.state.engine) as db, db.begin():
        job = db.get(Job, key)
        if not job:
            raise HTTPException(404, "Opportunity not found")
        if job.unavailable and decision.state == "shortlisted" and job.state != "shortlisted":
            raise HTTPException(409, "Verify availability before shortlisting a closed opportunity.")
        if job.state != decision.state:
            job.state = decision.state
            event(db, "Discovery decision updated")
        return {"state": job.state}
