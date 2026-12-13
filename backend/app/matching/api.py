import hashlib
import json
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, text
from sqlalchemy.orm import Session
from app.discovery.models import Job
from app.profile.store import verified_entries
from app.matching.rules import VERSION, evaluate

router = APIRouter(prefix="/api/profile/discovery", tags=["Matching"])


def strong_assessment(minimum):
    return (
        Job.priority >= 4, ~Job.description_is_snippet, Job.match_score >= minimum,
        Job.analysis_version == VERSION, Job.analysis_stale_reason.is_(None),
        func.coalesce(Job.analysis["priority_label"].as_string(), "Strong opportunity") == "Strong opportunity",
        func.coalesce(func.json_array_length(Job.analysis["required_gaps"]), 0) == 0,
    )


def matching_records(db):
    return verified_entries(
        db,
        {
            "skill", "framework", "programming", "education", "experience",
            "project", "language", "availability", "duration", "destination",
        },
    )


def match_signature(job, records):
    facts = [(r.section, r.value, r.fields) for r in records]
    data = [
        VERSION,
        job.title,
        job.location,
        job.description,
        job.duration_months,
        facts,
    ]
    if job.description_is_snippet:
        data.append("snippet")
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def inputs(db, key):
    job = db.get(Job, key)
    if not job:
        raise HTTPException(404, "Opportunity not found")
    records = matching_records(db)
    return job, records, match_signature(job, records)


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
async def analyze(key: int, request: Request):
    state = request.app.state
    if state.suggestion_lock.locked():
        raise HTTPException(409, "Local analysis is busy")
    async with state.suggestion_lock:
        with Session(state.engine) as db:
            db.execute(text("BEGIN"))
            job, records, signature = inputs(db, key)
            if job.match_key == signature and job.analysis:
                return job.analysis
            result = evaluate(job, records)
            if job.description_is_snippet or not job.description.strip():
                result.update(score=None, role_score=None, technical_score=None, evidence_coverage=None,
                              coverage_counts=None, assessment_scope="Provisional · incomplete listing",
                              basis="The available text does not establish the scope of the complete posting.",
                              eligibility="Academic eligibility needs confirmation from the full listing",
                              priority_label="Insufficient information",
                              recommendation="Potential opportunity. Review the full listing for requirements and eligibility.")
        result.update(status="Rules only", highlights=[], model=None,
                      method="Deterministic section parsing and verified profile comparison. Local AI highlights are disabled for matching.")
        with Session(state.engine) as db, db.begin():
            db.execute(text("BEGIN IMMEDIATE"))
            job, _, current = inputs(db, key)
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
