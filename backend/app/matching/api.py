import hashlib
import json
import os
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.discovery.models import Job
from app.profile.store import verified_entries
from app.matching.rules import VERSION, evaluate
from app.matching.provider import Provider

router = APIRouter(prefix="/api/profile/discovery", tags=["Matching"])


def matching_records(db):
    return verified_entries(
        db,
        {
            "skill", "framework", "programming", "education", "experience",
            "project", "language", "availability", "duration", "destination",
        },
    )


def match_signature(job, provider, records):
    facts = [(r.section, r.value, r.fields) for r in records]
    data = [
        VERSION,
        os.getenv("JOBAGENT_MATCH_PROVIDER", "ollama"),
        provider.model,
        type(provider).__name__,
        job.title,
        job.location,
        job.description,
        job.duration_months,
        facts,
    ]
    if job.description_is_snippet:
        data.append("snippet")
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def inputs(db, key, provider: Provider):
    job = db.get(Job, key)
    if not job:
        raise HTTPException(404, "Opportunity not found")
    records = matching_records(db)
    return job, records, match_signature(job, provider, records)


@router.get("/agent")
async def status(request: Request):
    state = request.app.state
    try:
        available = await state.provider.available()
        connection = "Connected" if available else "Connected · model unavailable"
    except Exception:
        connection = "Unavailable"
    return dict(
        model=state.provider.model,
        connection=connection,
        busy=state.suggestion_lock.locked(),
        job=state.match_job,
        error=state.match_error,
    )


@router.post("/jobs/{key}/analyze")
async def analyze(key: int, request: Request, retry: bool = False):
    state = request.app.state
    if state.suggestion_lock.locked():
        raise HTTPException(409, "Local analysis is busy")
    async with state.suggestion_lock:
        provider = state.provider
        with Session(state.engine) as db:
            db.execute(text("BEGIN"))
            job, records, signature = inputs(db, key, provider)
            wants_local_selection = (os.getenv("JOBAGENT_MATCH_PROVIDER", "ollama") == "ollama"
                                     and job.state == "shortlisted" and not job.description_is_snippet)
            if job.match_key == signature and job.analysis and not (
                wants_local_selection and (job.analysis["status"] == "Rules only"
                                           or retry and job.analysis["status"] == "Fallback")
            ):
                return job.analysis
            result = evaluate(job, records)
            description = job.description
            if job.description_is_snippet:
                result.update(score=None, role_score=None, technical_score=None, evidence_coverage=None,
                              assessment_scope="Provisional · provider excerpt only",
                              basis="The excerpt does not establish the scope of the complete posting.",
                              eligibility="Academic eligibility needs confirmation from the full listing",
                              recommendation="Potential opportunity. Review the full listing for requirements and eligibility.")
            eligible = (
                wants_local_selection
                and job.priority >= 0
                and bool(
                    result["matching"] or result["projects"] or result["experience"]
                )
            )
        result.update(status="Rules only", highlights=[], model=None)
        if eligible:
            state.match_job = key
            try:
                if not await provider.available():
                    raise ValueError("model unavailable")
                options = [
                    f"{label[:75]} — {excerpt[:99]}"
                    for label, excerpt in result["supporting"].items()
                    if not label.startswith("Location ·") and excerpt in description
                ][:12]
                if not options:
                    raise ValueError("no grounded excerpts")
                evidence = [
                    s[:120]
                    for s in (
                        result["matching"] + result["projects"] + result["experience"]
                    )[:8]
                ]
                selection = await provider.select(options, evidence)
                if not isinstance(selection, list) or not all(isinstance(item, str) and item in options for item in selection):
                    raise ValueError("unsupported model selection")
                result["highlights"] = list(dict.fromkeys(selection))[:4]
                result.update(status="AI assisted", model=provider.model)
                state.match_error = None
            except Exception as exc:
                state.match_error = (
                    f"{type(exc).__name__} during model check or inference"
                )
                result["status"] = "Fallback"
            finally:
                state.match_job = None
        with Session(state.engine) as db, db.begin():
            db.execute(text("BEGIN IMMEDIATE"))
            job, _, current = inputs(db, key, provider)
            if current != signature:
                raise HTTPException(
                    409, "Profile or opportunity changed. Analyze again."
                )
            if job.analysis and job.analysis_stale_reason:
                job.previous_analysis = job.analysis
            elif job.analysis and job.analysis.get("version") != VERSION:
                job.previous_analysis = job.analysis
            job.analysis_stale_reason = None
            job.match_key, job.match_score, job.analysis = (
                signature,
                result["score"],
                result,
            )
        return result
