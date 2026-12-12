"""Fixed local actions. External submission, approval and event mutation are absent."""
import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, case, false, func, or_, select
from sqlalchemy.orm import Session

from app.applications import api as applications
from app.applications.models import Application, ApplicationEvent
from app.applications.workflow import ATTACHMENTS, Package, missing, now, record, write
from app.calendar import api as calendar
from app.discovery import api as discovery
from app.discovery.models import Job, SavedSearch, Search
from app.discovery.rules import Config, destination_list
from app.profile.store import verified_entries
from app.documents import api as documents
from app.documents.content import Generation, Options
from app.documents.models import Document
from app.documents.quality import quality_review
from app.gmail import api as gmail
from app.matching import api as matching

PACKAGE_EVENT = "Agent prepared package"


def candidates(db, policy):
    cutoff = datetime.now(ZoneInfo(policy.timezone)).date() - timedelta(days=policy.max_age)
    query = select(Job).where(
        Job.priority > 0, Job.state != "dismissed", Job.published >= cutoff, func.length(func.trim(Job.description)) > 0,
        ~select(Application.id).where(Application.job_id == Job.id).exists(),
    )
    if policy.cross_location_fallback:
        return query
    if policy.presets:
        locations = destination_list(
            location
            for config in db.scalars(select(SavedSearch.config).where(SavedSearch.id.in_(policy.presets)))
            for location in (config.get("locations") or [config.get("location", "France")])
        )
        if not locations:
            return query.where(false())
    else:
        locations = destination_list(row.value for row in verified_entries(db, {"destination"}))
    if locations:
        query = query.where(or_(*(func.matches_location(place, Job.location) for place in locations[:80])))
    return query


def geography_order():
    return case(
        (func.matches_location("Morocco", Job.location), 0),
        (func.matches_location("France", Job.location), 1),
        (func.matches_location("Remote", Job.location), 2),
        else_=3,
    )


def supported(result):
    return bool(result and (result["matching"] or result["projects"] or result["experience"]))


def remaining(db, policy):
    midnight = datetime.now(ZoneInfo(policy.timezone)).replace(hour=0, minute=0, second=0, microsecond=0)
    count = db.scalar(select(func.count(ApplicationEvent.id)).where(
        ApplicationEvent.action == PACKAGE_EVENT, ApplicationEvent.created >= midnight.astimezone(UTC)))
    return max(0, policy.daily_packages - count)


async def prepare_package(ctx, key):
    request, policy = ctx.request, ctx.policy
    state = request.app.state
    selected = {}
    revision = None
    for field, kind in ATTACHMENTS.items():
        ctx.check(f"Preparing {kind} for opportunity {key}")
        intended = frozenset(attachment for item, attachment in ATTACHMENTS.items() if item in selected)
        options = Options(job_id=key, language=policy.language, template=policy.template, kind=kind, attachments=intended)
        plan = documents.prepare(options, request)
        if revision and revision != plan["revision"]:
            raise HTTPException(409, "Profile changed during preparation.")
        revision = plan["revision"]
        if kind == "cv":
            localization = bool(set(plan["selected"]) & set(plan["localization_review"]))
        with Session(state.engine) as db:
            stmt = select(Document).where(Document.job_id == key, Document.kind == kind,
                Document.input_revision == revision, Document.language == policy.language,
                Document.template == policy.template, Document.deleted.is_(False))
            if kind == "letter":
                stmt = stmt.where(Document.pdf_sha256.is_not(None))
            existing = db.scalar(stmt.order_by(Document.id.desc()).limit(1))
            if kind == "email" and existing and documents.read_document(existing, request).decode() != plan["draft"]:
                existing = None
        if existing:
            selected[field] = existing.id
        else:
            result = await documents.generate(Generation(**options.model_dump(), entries=plan["selected"], revision=revision), request)
            selected[field] = result["id"]
    ctx.check("Staging package for owner review")
    with write(state.engine) as db:
        job = db.scalar(candidates(db, policy).where(Job.id == key, Job.state == "shortlisted"))
        if not job or (job.match_score or 0) < policy.minimum_score or not supported(job.analysis) or not remaining(db, policy):
            return
        rows = matching.matching_records(db)
        if job.match_key != matching.match_signature(job, state.provider, rows) or documents.inputs(db, options)[2] != revision:
            raise HTTPException(409, "Evidence changed during preparation.")
        attached = {field: documents.get_document(db, value) for field, value in selected.items()}
        notes = ["Confirm eligibility and check the posting before approval."]
        if job.analysis["missing"] or job.analysis["concerns"]:
            notes.append("Review missing qualifications in the matching analysis.")
        if job.analysis["unknown"]:
            notes.append("Some requirements could not be verified.")
        if localization:
            notes.append("Review localized wording against the verified profile.")
        app = Application(job_id=key, url=job.url, status="preparing", revision=0, notes=" ".join(notes),
                          contents=Package().model_dump(), created=now(), updated=now())
        db.add(app)
        db.flush()
        applications.seed(db, app, job, request, selected=attached, language=policy.language)
        issues = {issue for doc in attached.values() for issue in quality_review(doc)["blocking"]}
        if issues:
            app.notes += " " + " ".join(sorted(issues))
        if not missing(app) and not issues and not (job.analysis.get("unresolved_requirements") or job.analysis["concerns"]):
            app.review_digest = applications.snapshot(db, app, request)[1]
            app.status = "awaiting_approval"
        record(db, app, PACKAGE_EVENT)
        ctx.increment("prepared", db=db)


async def execute(ctx, task):
    request, policy = ctx.request, ctx.policy
    state = request.app.state
    ctx.check(task)
    if task == "discovery":
        incomplete = False
        paused = False
        completed_queries = 0
        if not policy.presets:
            ctx.note("No saved searches selected.")
        for preset_id in dict.fromkeys(policy.presets):
            ctx.check(f"Searching saved configuration {preset_id}")
            with Session(state.engine) as db:
                preset = db.get(SavedSearch, preset_id)
                if preset is None:
                    continue
                cfg = Config.model_validate(preset.config | {"days": min(preset.config.get("days") or policy.max_age, policy.max_age)})
            if ctx.dry:
                ctx.increment("planned_searches")
                ctx.note(f"Search #{preset_id}: {len(cfg.combinations())} source queries.")
                continue
            run = discovery.enqueue(cfg, request, resume=True)
            key = run["id"]
            runner = state.discovery
            search_task = runner.task
            # A queued provider may be cooling for hours. Yield the executor after five minutes.
            deadline = asyncio.get_running_loop().time() + 300
            budget_expired = False
            try:
                while not search_task.done():
                    ctx.check(f"Searching configuration {preset_id} · source cooldowns respected")
                    if asyncio.get_running_loop().time() >= deadline:
                        budget_expired = True
                        break
                    await asyncio.wait({search_task}, timeout=.5)
            finally:
                if runner.active == key and not runner.task.done():
                    await runner.stop("paused" if budget_expired or ctx.pause_requested() else "cancelled")
            with Session(state.engine) as db:
                search = db.get_one(Search, key)
                added = sum(r["added"] for r in search.reports)
                completed_queries += sum("error" not in r for r in search.reports)
                paused |= search.status == "paused"
                incomplete |= search.status not in {"completed", "paused"}
            ctx.increment("discovered", added - run["initial"])
        if paused or incomplete:
            ctx.partial = paused or completed_queries > 0
            ctx.deferred = paused
            ctx.note("Discovery reached its time budget. Unfinished queries will resume." if paused
                     else "Discovery provider failure. See source errors in discovery history.")
            if not ctx.partial:
                raise HTTPException(502, "Discovery providers failed.")
    elif task == "analysis":
        with Session(state.engine) as db:
            ids = list(db.scalars(candidates(db, policy).with_only_columns(Job.id).where(or_(
                Job.match_score.is_(None),
                and_(Job.state == "discovered", Job.match_score >= policy.minimum_score,
                     or_(*(func.json_array_length(Job.analysis[field]) > 0 for field in ("matching", "projects", "experience"))))
            ))
                .order_by(geography_order(), Job.priority.desc(), Job.published.desc(), Job.id).limit(policy.analysis_limit)))
        for key in ids:
            ctx.check(f"Analyzing opportunity {key}")
            if ctx.dry:
                ctx.increment("planned_analyses")
                ctx.note(f"Analyze opportunity #{key}.")
                continue
            result = await matching.analyze(key, request)
            if supported(result) and result["score"] >= policy.minimum_score:
                with write(state.engine) as db:
                    job = db.scalar(candidates(db, policy).where(Job.id == key))
                    if job and job.state == "discovered" and job.match_score == result["score"]:
                        job.state = "shortlisted"
                ctx.check(f"Checking shortlisted evidence for opportunity {key}")
                await matching.analyze(key, request)
            ctx.increment("analyzed")
    elif task == "preparation":
        with Session(state.engine) as db:
            limit = remaining(db, policy)
            jobs = db.scalars(candidates(db, policy).where(Job.state == "shortlisted", Job.match_score >= policy.minimum_score)
                              .order_by(geography_order(), Job.match_score.desc(), Job.id).limit(policy.analysis_limit))
            keys = [job.id for job in jobs if supported(job.analysis)][:limit]
        for key in keys:
            ctx.check(f"Reviewing preparation for opportunity {key}")
            if ctx.dry:
                ctx.increment("planned_packages")
                ctx.note(f"Prepare package for opportunity #{key}.")
            else:
                await matching.analyze(key, request)
                await prepare_package(ctx, key)
    elif task in {"gmail", "calendar"}:
        if datetime.now(UTC).date().isoformat() >= "2027-02-01":
            ctx.skipped = True
            ctx.note("Scheduled Google Workspace access needs a supported agent access path.")
            return
        integration = gmail if task == "gmail" else calendar
        status = integration.status(request)
        if not status.get("account") or (task == "calendar" and not status["calendar_id"]):
            ctx.skipped = True
            ctx.note(f"{task.title()} disconnected or unconfigured")
        elif ctx.dry:
            ctx.increment("planned_syncs")
        else:
            for _ in range(2 if task == "gmail" else 1):
                ctx.check(f"Synchronizing {task}")
                result = await asyncio.to_thread(integration.sync, request)
                ctx.increment("messages" if task == "gmail" else "events", result.get("added", result.get("updated", 0)))
                if task == "gmail" and "scanned" in result:
                    ctx.increment("mail_scanned", result["scanned"])
                if not result.get("more"):
                    break
            if task == "gmail" and result.get("more"):
                ctx.note("More mail remains for the next scheduled batch.")
    elif task in {"reminders", "notifications"}:
        worker = state.telegram
        cfg = worker.config()
        if cfg and cfg.enabled:
            if ctx.dry:
                ctx.increment("planned_notification_checks")
            else:
                worker.collect(cfg, scope=task)
                worker.wake.set()
        else:
            ctx.skipped = True
            ctx.note("Telegram disabled or unconfigured")
