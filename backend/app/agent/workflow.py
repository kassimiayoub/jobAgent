"""Fixed local actions. External submission, approval and event mutation are absent."""
import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import case, false, func, or_, select
from sqlalchemy.orm import Session

from app.applications.models import Application
from app.calendar import api as calendar
from app.discovery import api as discovery
from app.discovery.availability import active_opportunities
from app.discovery.jooble import SOURCE as JOOBLE
from app.discovery.models import Job, SavedSearch, Search
from app.discovery.rules import Config, destination_list
from app.profile.store import verified_entries
from app.gmail import api as gmail
from app.matching import api as matching
from app.matching.rules import VERSION

def candidates(db, policy):
    cutoff = datetime.now(ZoneInfo(policy.timezone)).date() - timedelta(days=policy.max_age)
    query = select(Job).where(
        *active_opportunities(), Job.has_description,
        or_(Job.published >= cutoff, (Job.source == JOOBLE) & Job.published.is_(None)),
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


async def execute(ctx, task):
    request, policy = ctx.request, ctx.policy
    state = request.app.state
    ctx.check(task)
    if task == "discovery":
        incomplete = False
        paused = False
        completed_queries = 0
        pending_queries = 0
        if not policy.presets:
            ctx.note("No saved searches selected.")
        with Session(state.engine) as db:
            configs = {}
            for preset_id in dict.fromkeys(policy.presets):
                if preset := db.get(SavedSearch, preset_id):
                    configs[preset_id] = Config.model_validate(preset.config | {
                        "days": min(preset.config.get("days") or policy.max_age, policy.max_age),
                    })
            prior_batches = set()
            for cfg in configs.values():
                prior = db.scalar(select(Search).where(Search.config == cfg.model_dump()).order_by(Search.id.desc()).limit(1))
                if prior and prior.status in {"paused", "interrupted"} and prior.agent_batch:
                    prior_batches.add(prior.agent_batch)
        batch = min(prior_batches, default=ctx.key)
        deadline = asyncio.get_running_loop().time() + 60
        for preset_id, cfg in configs.items():
            ctx.check(f"Searching saved configuration {preset_id}")
            if ctx.dry:
                ctx.increment("planned_searches")
                ctx.note(f"Search #{preset_id}: {len(cfg.combinations())} source queries.")
                continue
            run = discovery.enqueue(cfg, request, resume=True, agent_batch=batch,
                                    park=asyncio.get_running_loop().time() >= deadline)
            if run.get("already_finished"):
                continue
            if "deferred_until" in run:
                paused = True
                ctx.continue_discovery_at(run["deferred_until"])
                pending_queries += run["remaining"]
                continue
            key = run["id"]
            runner = state.discovery
            search_task = runner.task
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
                completed_queries += sum("error" not in r and "next_offset" not in r for r in search.reports)
                if search.status == "paused":
                    paused = True
                    pending_queries += len(cfg.combinations()) - sum("next_offset" not in r for r in search.reports)
                    pending = [r["deferred_until"] for r in search.reports if r.get("deferred_until")]
                    ctx.continue_discovery_at(min(pending) if pending and not budget_expired else None)
                incomplete |= search.status not in {"completed", "paused"}
            ctx.increment("discovered", added - run["initial"])
        if paused or incomplete:
            ctx.partial = paused or completed_queries > 0
            if paused:
                ctx.increment("pending_queries", pending_queries)
                ctx.note(f"{pending_queries} unfinished queries retain their page positions. The discovery schedule resumes eligible work.")
            if incomplete:
                ctx.note("Some providers stopped at a coverage or request limit, or reported an error. See discovery history.")
            if not ctx.partial:
                raise HTTPException(502, "Discovery providers failed.")
    elif task == "analysis":
        with Session(state.engine) as db:
            ids = list(db.scalars(candidates(db, policy).with_only_columns(Job.id).where(
                or_(func.coalesce(Job.analysis_version, "") != VERSION, Job.analysis_stale_reason.is_not(None))
            ).order_by(Job.analysis_stale_reason.is_not(None).desc(), geography_order(), Job.published.is_(None), Job.priority.desc(), Job.published.desc(), Job.id).limit(policy.analysis_limit)))
        for key in ids:
            ctx.check(f"Analyzing opportunity {key}")
            if ctx.dry:
                ctx.increment("planned_analyses")
                ctx.note(f"Analyze opportunity #{key}.")
                continue
            await matching.analyze(key, request)
            ctx.increment("analyzed")
    elif task == "preparation":
        # A queued preparation task from a legacy workspace must never render or stage documents.
        ctx.skipped = True
        ctx.note("Automatic preparation retired. CV Studio is available for manual work.")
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
                    for field in ("scanned", "classified", "relevant", "ignored", "uncertain"):
                        ctx.increment("mail_" + field, result.get(field, 0))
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
