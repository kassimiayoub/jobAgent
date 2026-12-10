from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.discovery.models import Job, Search
from app.discovery.rules import Config, KEYWORDS, SOURCES, allowed, preferences
from app.discovery.service import event

router = APIRouter(prefix="/api/profile/discovery", tags=["Discovery"])


def brief(job):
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


@router.post("/searches", status_code=202)
async def start(config: Config, request: Request):
    try:
        with Session(request.app.state.engine) as db, db.begin():
            _, skills, _ = preferences(db)
            row = Search(
                started=datetime.now(UTC),
                config=config.model_dump(),
                reports=[],
                status="running",
            )
            db.add(row)
            db.flush()
            key = row.id
            event(db, "Discovery search started")
    except IntegrityError:
        raise HTTPException(409, "A search is already running") from None
    request.app.state.discovery.start(key, config, skills)
    return {"id": key}


@router.post("/searches/{key}/cancel")
async def cancel(key: int, request: Request):
    runner = request.app.state.discovery
    if runner.active != key or not runner.task or runner.task.done():
        raise HTTPException(409, "This search has already ended")
    await runner.stop()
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
                "reports": r.reports,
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
        return {
            "total": db.scalar(select(func.count(Job.id))),
            "relevant": db.scalar(
                select(func.count(Job.id)).where(
                    Job.priority > 0, Job.state != "dismissed"
                )
            ),
            "searches": db.scalar(select(func.count(Search.id))),
            "recent": [
                brief(j)
                for j in db.scalars(
                    select(Job)
                    .where(Job.state != "dismissed")
                    .order_by(Job.id.desc())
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
    sort: Literal["priority", "published", "company", "recent"] = "priority",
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
    order = {
        "priority": Job.priority.desc(),
        "published": Job.published.desc(),
        "company": Job.company.asc(),
        "recent": Job.id.desc(),
    }[sort]
    with Session(request.app.state.engine) as db:
        total = db.scalar(
            select(func.count()).select_from(stmt.with_only_columns(Job.id).subquery())
        )
        return {
            "total": total,
            "items": [
                brief(j)
                for j in db.scalars(
                    stmt.order_by(order, Job.id.desc())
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
        return brief(job) | {
            "description": job.description,
            "original_description": job.original_description,
        }


class Decision(BaseModel):
    state: Literal["discovered", "shortlisted", "dismissed"]


@router.post("/jobs/{key}/state")
def decide(key: int, decision: Decision, request: Request):
    with Session(request.app.state.engine) as db, db.begin():
        job = db.get(Job, key)
        if not job:
            raise HTTPException(404, "Opportunity not found")
        if job.state != decision.state:
            job.state = decision.state
            event(db, "Discovery decision updated")
        return {"state": job.state}
