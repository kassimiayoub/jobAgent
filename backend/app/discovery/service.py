import asyncio
from contextlib import suppress
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import or_, select, text, update
from sqlalchemy.orm import Session
from app.database import Activity
from app.discovery import jooble
from app.discovery.availability import explicit_closure, record_evidence
from app.discovery.duplicates import TRUSTED_SOURCES, canonical_employer, employer_name
from app.discovery.enrichment import workday_reference
from app.discovery.models import Job, JoobleUsage, Search, SourceLimit
from app.discovery.rules import (
    COUNTRIES, FIXED_FEEDS, SMART_TENANTS, Config, canonical_url, fold, normalize, safe_url,
)


def event(db, message):
    db.add(Activity(message=message, created_at=datetime.now(UTC)))


def provider_keyword(source, keyword):
    if source == jooble.SOURCE:
        if fold(keyword) in {"stage pfe", "stage informatique", "stage pfe informatique"}:
            return "Stage PFE informatique"
        return keyword or "Stage PFE informatique"
    if source in SMART_TENANTS:
        generic = {"stage pfe", "stage informatique", "stage pfe informatique",
                   "stage developpement logiciel", "software development internship",
                   "software engineer intern", "software engineering internship"}
        term = fold(keyword)
        if term in generic:
            return "stage" if term.startswith("stage") else "intern"
        for short, equivalents in {
            "backend": {"stage developpeur backend", "backend developer intern"},
            "frontend": {"stage developpement frontend", "frontend development internship"},
            "full stack": {"stage developpeur full stack", "full stack developer intern"},
            "devops": {"stage devops cloud", "devops intern"},
        }.items():
            if term in equivalents:
                return short
    return keyword


async def fetch_source(source, cfg):
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.discovery.jooble" if source == jooble.SOURCE else "app.discovery.sources",
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
             **({"JOBAGENT_DATA_DIR": cfg._workspace} if cfg._workspace else {})},
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(20 if source == jooble.SOURCE else 55):
            output, _ = await proc.communicate(
                json.dumps({"source": source, "config": cfg.model_dump(), "offset": cfg._page_offset}).encode()
            )
        if proc.returncode:
            raise RuntimeError("Worker stopped")
        return json.loads(output)
    finally:
        if proc.returncode is None:
            with suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()


def store_job(db, source, fields):
    links = {
        fields["canonical_url"],
        fields["url"],
        fields["listing_url"],
        canonical_url(fields["listing_url"]),
    }
    keys = [Job.canonical_url.in_(links), Job.listing_url.in_(links)]
    if source != jooble.SOURCE:
        keys.append(Job.employer_canonical == canonical_employer(fields["url"]))
    if fields["external_id"]:
        keys.append((Job.source == source) & (Job.external_id == fields["external_id"]))
    reference = fields.get("requisition")
    if source in TRUSTED_SOURCES:
        fields = fields | {
            "employer_url": fields["url"], "employer_canonical": canonical_employer(fields["url"]),
            "requisition": reference or workday_reference(fields["url"]) or
                           (fields["external_id"] if source in SMART_TENANTS else None),
            "description_source": source,
        }
        reference = fields["requisition"]
    if employer_key := fields.get("employer_canonical"):
        keys.append(Job.employer_canonical == employer_key)
    if reference and fields["company"]:
        for candidate in db.scalars(select(Job).where(Job.requisition == reference).limit(20)):
            if employer_name(candidate.company) == employer_name(fields["company"]):
                keys.append(Job.id == candidate.id)
    automated = source not in {"manual", "linkedin-manual", "indeed-manual"}
    observed = datetime.now(UTC).replace(tzinfo=None) if automated else None
    old = db.scalar(select(Job).where(or_(*keys)).order_by(Job.id).limit(1))
    closed = explicit_closure(fields["description"])
    if old:
        if closed:
            record_evidence(old, closed=True, source=source, observed=observed)
        elif source in TRUSTED_SOURCES and not old.unavailable:
            record_evidence(old, closed=False, source=source, observed=observed)
        if source in TRUSTED_SOURCES and fields["company"] and old.company_source != "owner" and (
                not old.company or old.description_is_snippet):
            old.company, old.company_source = fields["company"], source
        if not old.company and fields["company"] and old.company_source != "owner" and old.source == source:
            old.company, old.company_source = fields["company"], fields.get("company_source")
        if fields.get("jooble_url"):
            old.jooble_url = fields["jooble_url"]
            old.jooble_origin = fields["jooble_origin"] or old.jooble_origin
            if fields["jooble_updated"] and (not old.jooble_updated or fields["jooble_updated"] >= old.jooble_updated):
                old.jooble_updated = fields["jooble_updated"]
                old.jooble_updated_local = fields.get("jooble_updated_local", False)
        if automated:
            old.last_seen = observed
        if automated and old.source == source:
            if old.description_source != "owner" and (source != jooble.SOURCE or old.description_is_snippet):
                old.skills, old.priority = fields["skills"], fields["priority"]
                if fields["description"]:
                    old.description = fields["description"]

            if not old.enriched_at:
                old.published = fields["published"] or old.published
        if source in TRUSTED_SOURCES and old.description_is_snippet and fields["description"]:
            old.description = fields["description"]
            old.description_source = source
            old.description_is_snippet = False
            old.employer_url = fields["url"]
            old.employer_canonical = fields["employer_canonical"]
            old.requisition = reference or old.requisition
            old.published = fields["published"] or old.published
            old.last_seen = observed
            old.priority, old.skills = fields["priority"], fields["skills"]
        return old, False
    job = Job(source=source, last_seen=observed, discovered_at=datetime.now(UTC).replace(tzinfo=None), **fields)
    if closed or source in TRUSTED_SOURCES:
        record_evidence(job, closed=closed, source=source, observed=observed)
    db.add(job)
    db.flush()
    return job, True


def report_key(report):
    return report["source"], report["keyword"], report["location"]


MAX_PAGES = 8


def record_batch(db, run, source, cfg, response, skills, found):
    unit = (source, cfg.keyword, cfg.location)
    previous = next((item for item in run.reports if report_key(item) == unit), None)
    report = dict(previous) if previous else dict(
        source=source, keyword=cfg.keyword, location=cfg.location, distinct=0, seen=0, added=0,
        existing=0, filtered=0, rejections={},
    )
    report["rejections"] = dict(report["rejections"])
    report.pop("next_offset", None)
    report.pop("deferred", None)
    report.pop("deferred_until", None)
    report.pop("error", None)
    if not response.get("deferred"):
        report.pop("rate_retries", None)
    keep_ids = source == jooble.SOURCE or "next_offset" in response or previous and "job_ids" in previous
    job_ids = set(report.get("job_ids", []))
    if response.get("deferred"):
        report["deferred"] = response["deferred"]
        report["deferred_until"] = response["available"]
        report["next_offset"] = previous.get("next_offset", 0) if previous else 0
    elif response.get("run_limit"):
        report["limit_reason"] = "Jooble request budget for this search reached"
    elif "error" in response:
        report["error"] = response["error"]
    else:
        for reason in ("unavailable_details", "restricted_origin"):
            if skipped := response.get(reason, 0):
                report["seen"] += skipped
                report["filtered"] += skipped
                report["rejections"][reason] = report["rejections"].get(reason, 0) + skipped
        for row in response["rows"]:
            report["seen"] += 1
            fields = normalize(row, cfg, skills, rejections=report["rejections"])
            if fields is None:
                if explicit_closure(row.get("plain") or ""):
                    urls = {canonical_url(url) for key in ("job_url", "job_url_direct")
                            if (url := safe_url(row.get(key)))}
                    filters = [Job.canonical_url.in_(urls), Job.employer_canonical.in_(urls)]
                    if provider_id := row.get("id"):
                        filters.append((Job.source == source) & (Job.external_id == provider_id))
                    for job in db.scalars(select(Job).where(or_(*filters))):
                        record_evidence(job, closed=True, source=source)
                report["filtered"] += 1
                continue
            if source == jooble.SOURCE and len(job_ids) >= cfg.limit:
                report["filtered"] += 1
                report["rejections"]["accepted_limit"] = report["rejections"].get("accepted_limit", 0) + 1
                continue
            job, created = store_job(db, source, fields)
            if keep_ids and job.id in job_ids:
                report["filtered"] += 1
                report["rejections"]["duplicate"] = report["rejections"].get("duplicate", 0) + 1
                continue
            job_ids.add(job.id)
            if job.id not in found:
                found.add(job.id)
                report["distinct"] += 1
                if source == jooble.SOURCE:
                    bucket = "relevant" if job.priority >= 4 else "potential"
                    report[bucket] = report.get(bucket, 0) + 1
                    if job.description_is_snippet or not job.description:
                        report["incomplete"] = report.get("incomplete", 0) + 1
            report["added" if created else "existing"] += 1
            if not created:
                report["rejections"]["duplicate"] = report["rejections"].get("duplicate", 0) + 1
            if source != jooble.SOURCE and len(job_ids) >= cfg.limit:
                break
        if keep_ids:
            report["pages"] = report.get("pages", 0) + 1
            report["job_ids"] = sorted(job_ids)
        if len(job_ids) < cfg.limit:
            if (cursor := response.get("next_offset")) is not None:
                if report["pages"] < MAX_PAGES:
                    report["next_offset"] = cursor
                else:
                    report["limit_reason"] = "Provider page budget reached"
            if response.get("limited"):
                report["limit_reason"] = "Source returned its supported result limit"
        elif source == jooble.SOURCE and (response.get("next_offset") or report["rejections"].get("accepted_limit")):
            report["limit_reason"] = "Accepted-match limit reached; additional provider coverage remains"
    run.reports = [*(item for item in run.reports if report_key(item) != unit), report]
    return report


class Discovery:
    def __init__(self, engine, fetch=fetch_source):
        self.engine = engine
        self.fetch = fetch
        self.task = None
        self.active = None
        self.transport_lock = asyncio.Lock()
        self.workspace = Path(engine.url.database).parent
        with Session(engine) as db, db.begin():
            db.execute(
                update(Search)
                .where(Search.status == "running")
                .values(status="interrupted", current=None)
            )

    def now(self):
        return time.time()

    def finish(self, key, status):
        with Session(self.engine) as db, db.begin():
            row = db.get(Search, key)
            if row.status == "running":
                row.status, row.current = status, None
                event(db, "Discovery search " + status)

    async def stop(self, status="cancelled"):
        if self.task and not self.task.done():
            task, key = self.task, self.active
            self.finish(key, status)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def jooble_status(self, now=None):
        now = time.time() if now is None else now
        day, reset = jooble.quota_window(now)
        _, issue = jooble.credential(self.workspace)
        with Session(self.engine) as db:
            usage = db.get(JoobleUsage, day)
            gate = db.get(SourceLimit, jooble.SOURCE)
            return {
                "configured": issue is None, "setup": issue, "error": gate.last_error if gate else None,
                "checked": gate.checked if gate else None, "available": gate.available if gate else 0,
                "budget": jooble.daily_budget(), "used": usage.requests if usage else 0, "resets_at": reset,
            }

    async def query_jooble(self, cfg, search_id=None):
        async with self.transport_lock:
            now = time.time()
            day, reset = jooble.quota_window(now)
            _, issue = jooble.credential(self.workspace)
            if issue:
                return {"error": issue}
            with Session(self.engine) as db, db.begin():
                db.execute(text("BEGIN IMMEDIATE"))
                usage = db.get(JoobleUsage, day)
                db_run = db.get(Search, search_id) if search_id else None
                if db_run and db_run.jooble_requests >= jooble.RUN_LIMIT:
                    return {"run_limit": True}
                if usage and usage.requests >= jooble.daily_budget():
                    return {"deferred": "Jooble daily budget exhausted until midnight UTC", "available": reset}
                gate = db.get(SourceLimit, jooble.SOURCE)
                if gate and gate.available > now:
                    return {"deferred": "Jooble is cooling down", "available": gate.available}
                if usage is None:
                    db.add(JoobleUsage(day=day, requests=1))
                else:
                    usage.requests += 1
                if db_run:
                    db_run.jooble_requests += 1
                if gate is None:
                    gate = SourceLimit(source=jooble.SOURCE, available=0)
                    db.add(gate)
                # Reserve the request and cooldown before network I/O, including timeouts and interrupted requests.
                gate.available = now + 60
            cfg._workspace = str(self.workspace)
            if fold(cfg.location) in COUNTRIES["Morocco"]:
                cfg = cfg.model_copy(update={"location": "Maroc"})
            try:
                batch = await self.fetch(jooble.SOURCE, cfg)
            except Exception:
                batch = {"error": f"Jooble worker failed ({jooble.REDACTED_URL})."}
            with Session(self.engine) as db, db.begin():
                gate = db.get_one(SourceLimit, jooble.SOURCE)
                gate.checked = time.time()
                gate.last_error = batch.get("error")
                gate.available = available = gate.checked + max(60, batch.get("cooldown", 60))
                label = "failed" if gate.last_error else "completed"
                event(db, f"Discovery source {jooble.SOURCE} {label}")
            if batch.get("rate_limited"):
                return {"deferred": "Jooble reported a rate limit", "available": available}
            return batch

    async def test_jooble(self):
        if self.transport_lock.locked() or self.task and not self.task.done():
            return {**self.jooble_status(), "ok": False, "error": "Finish the active search or connection test first."}
        response = await self.query_jooble(Config(keyword="Stage PFE informatique", location="Maroc", sources=[jooble.SOURCE]))
        error = response.get("error") or response.get("deferred")
        return {**self.jooble_status(), "ok": not error, "error": error}

    async def run(self, key, cfg, skills, *, yield_cooldown=False):
        units = list(dict.fromkeys(cfg.combinations()))
        with Session(self.engine) as db:
            reports = db.get_one(Search, key).reports
        saved = {report_key(item): item for item in reports}
        pending = [unit for unit in units if unit not in saved or "next_offset" in saved[unit]]
        pending.sort(key=lambda unit: saved.get(unit, {}).get("pages", 0))
        total = len(units)
        deferred = False
        if not total:
            self.finish(key, "partial")
            return
        failures = sum("error" in item for item in reports)
        found = {source: set() for source in cfg.sources}
        for report in reports:
            found[report["source"]].update(report.get("job_ids", ()))
        try:
            while pending:
                now = time.time()
                with Session(self.engine) as db, db.begin():
                    gates = {
                        g.source: g.available for g in db.scalars(select(SourceLimit))
                    }
                    unit = next(
                        (item for item in pending if gates.get(item[0], 0) <= now), None
                    )
                    run = db.get(Search, key)
                    if unit is None:
                        source, _, _ = min(pending, key=lambda item: gates[item[0]])
                        delay = gates[source] - now
                        run.current = f"Queued for {source} cooldown"
                        if yield_cooldown:
                            day, reset = jooble.quota_window(now)
                            usage = db.get(JoobleUsage, day)
                            if usage and usage.requests >= jooble.daily_budget() and jooble.SOURCE in gates:
                                gates[jooble.SOURCE] = max(gates[jooble.SOURCE], reset)
                            for deferred_source, term, location in pending:
                                report = record_batch(db, run, deferred_source, cfg.model_copy(update={
                                    "keyword": term, "location": location,
                                }), {"deferred": "Waiting for provider cooldown",
                                     "available": gates[deferred_source]}, skills, found[deferred_source])
                                saved[deferred_source, term, location] = report
                            run.status, run.current = "paused", None
                            event(db, "Discovery search paused")
                            return
                        if delay >= 120:
                            unit = next((item for item in pending if item[0] == jooble.SOURCE
                                         and gates[item[0]] - now >= 120), None)
                    if unit is not None:
                        source, keyword, place = unit
                        run.current = f"{source} · {keyword} · {place}"
                        if source != jooble.SOURCE:
                            db.merge(SourceLimit(source=source, available=now + 60))
                if unit is None:
                    await asyncio.sleep(min(delay, 60))
                    continue

                query = cfg.model_copy(
                    update=dict(
                        keyword=keyword, location=place, keywords=None, locations=None
                    )
                )
                effective = provider_keyword(source, keyword)
                cursor = saved.get(unit, {}).get("next_offset", 0)
                provider_query = query.model_copy(update={"keyword": effective})
                provider_query._page_offset = cursor
                if source == jooble.SOURCE:
                    response = await self.query_jooble(provider_query, key)
                else:
                    try:
                        async with self.transport_lock:
                            response = await self.fetch(source, provider_query)
                    except Exception:
                        response = {
                            "error": "Source worker failed or exceeded its 55-second deadline"
                        }
                    with Session(self.engine) as db, db.begin():
                        gate = db.get(SourceLimit, source)
                        gate.checked = time.time()
                        gate.last_error = response.get("error")
                        gate.available = gate.checked + max(
                            60, response.get("cooldown", 60)
                        )
                        event(
                            db,
                            f"Discovery source {source} "
                            + ("failed" if gate.last_error else "completed"),
                        )
                    if response.get("rate_limited") and not saved.get(unit, {}).get("rate_retries"):
                        with Session(self.engine) as db, db.begin():
                            run = db.get_one(Search, key)
                            report = record_batch(db, run, source, query, {
                                "deferred": "Provider rate limit. One retry is queued.",
                                "available": db.get_one(SourceLimit, source).available,
                            }, skills, found[source])
                            saved[unit] = report | {"rate_retries": 1}
                            run.reports = [saved[unit] if report_key(item) == unit else item for item in run.reports]
                        continue
                # A fixed board lists the same snapshot regardless of search terms.
                # Apply each local query to one response, then release it.
                batch = [
                    item for item in pending if item[0] == source and (
                        "error" in response or response.get("deferred") or response.get("run_limit") or (
                            saved.get(item, {}).get("next_offset", 0) == cursor and (
                                source in FIXED_FEEDS or
                                (item[2] == place and provider_keyword(source, item[1]) == effective)
                            )
                        )
                    )
                ]
                with Session(self.engine) as db, db.begin():
                    run = db.get(Search, key)
                    for item in batch:
                        _, term, location = item
                        query = query.model_copy(
                            update={"keyword": term, "location": location}
                        )
                        result = response
                        if item != unit and "error" in response:
                            result = {
                                "error": "Skipped after source failure: "
                                + response["error"]
                            }
                        saved[item] = record_batch(db, run, source, query, result, skills, found[source])
                        if result.get("deferred"):
                            deferred = True
                        if "next_offset" not in saved[item] or result.get("deferred"):
                            pending.remove(item)
                        elif source == jooble.SOURCE:
                            pending.remove(item)
                            pending.append(item)
                await asyncio.sleep(0)
                if "error" in response:
                    failures += len(batch)
                del response, result
            self.finish(
                key,
                "paused" if deferred else "failed"
                if failures == total and not any(row["seen"] for row in saved.values())
                else "partial"
                if failures or any(row.get("limit_reason") for row in saved.values())
                else "completed",
            )
        except asyncio.CancelledError:
            self.finish(key, "cancelled")
            raise
        except Exception:
            self.finish(key, "partial" if len(pending) < total else "failed")

    def start(self, key, cfg, skills, *, yield_cooldown=False):
        self.active = key
        self.task = asyncio.create_task(self.run(key, cfg, skills, yield_cooldown=yield_cooldown))
