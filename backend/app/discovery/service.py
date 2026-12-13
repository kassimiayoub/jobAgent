import asyncio
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session
from app.database import Activity
from app.discovery.models import Job, Search, SourceLimit
from app.discovery.rules import FIXED_FEEDS, SMART_TENANTS, canonical_url, fold, normalize


def event(db, message):
    db.add(Activity(message=message, created_at=datetime.now(UTC)))


def provider_keyword(source, keyword):
    if source in SMART_TENANTS:
        generic = {"stage pfe", "stage informatique", "stage pfe informatique",
                   "stage developpement logiciel", "software development internship",
                   "software engineer intern", "software engineering internship"}
        if fold(keyword) in generic:
            return "stage" if fold(keyword).startswith("stage") else "intern"
    return keyword


async def fetch_source(source, cfg):
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.discovery.sources",
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(55):
            output, _ = await proc.communicate(
                json.dumps({"source": source, "config": cfg.model_dump(), "offset": cfg._page_offset}).encode()
            )
        if proc.returncode:
            raise RuntimeError("Worker stopped")
        return json.loads(output)
    finally:
        if proc.returncode is None:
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
    if fields["external_id"]:
        keys.append((Job.source == source) & (Job.external_id == fields["external_id"]))
    if fields["company"]:
        identity = Job.identity == fields["identity"]
        keys.append(
            identity & (Job.source != source) if fields["external_id"] else identity
        )
    automated = source not in {"manual", "linkedin-manual", "indeed-manual"}
    observed = datetime.now(UTC).replace(tzinfo=None) if automated else None
    old = db.scalar(select(Job).where(or_(*keys)).order_by(Job.id).limit(1))
    if old:
        if automated and old.source == source:
            old.skills, old.priority = fields["skills"], fields["priority"]
            old.last_seen = observed
            old.description = fields["description"] or old.description
            old.published = fields["published"] or old.published
        return old, False
    job = Job(source=source, last_seen=observed, **fields)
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
    keep_ids = "next_offset" in response or previous and "job_ids" in previous
    job_ids = set(report.get("job_ids", []))
    if "error" in response:
        report["error"] = response["error"]
    else:
        skipped = response.get("unavailable_details", 0)
        if skipped:
            report["seen"] += skipped
            report["filtered"] += skipped
            report["rejections"]["unavailable_details"] = report["rejections"].get("unavailable_details", 0) + skipped
        for row in response["rows"]:
            report["seen"] += 1
            fields = normalize(row, cfg, skills, rejections=report["rejections"])
            if fields is None:
                report["filtered"] += 1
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
            report["added" if created else "existing"] += 1
            if not created:
                report["rejections"]["duplicate"] = report["rejections"].get("duplicate", 0) + 1
            if len(job_ids) >= cfg.limit:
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
    run.reports = [*(item for item in run.reports if report_key(item) != unit), report]
    return report


class Discovery:
    def __init__(self, engine, fetch=fetch_source):
        self.engine = engine
        self.fetch = fetch
        self.task = None
        self.active = None
        with Session(engine) as db, db.begin():
            db.execute(
                update(Search)
                .where(Search.status == "running")
                .values(status="interrupted", current=None)
            )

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

    async def run(self, key, cfg, skills):
        units = list(dict.fromkeys(cfg.combinations()))
        with Session(self.engine) as db:
            reports = db.get_one(Search, key).reports
        saved = {report_key(item): item for item in reports}
        pending = [unit for unit in units if unit not in saved or "next_offset" in saved[unit]]
        total = len(units)
        failures = sum("error" in item for item in reports)
        retried = set()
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
                    else:
                        source, keyword, place = unit
                        run.current = f"{source} · {keyword} · {place}"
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
                try:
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
                if response.get("rate_limited") and (unit, cursor) not in retried:
                    retried.add((unit, cursor))
                    continue
                # A fixed board lists the same snapshot regardless of search terms.
                # Apply each local query to one response, then release it.
                batch = [
                    item for item in pending if item[0] == source and (
                        "error" in response or (
                            saved.get(item, {}).get("next_offset", 0) == cursor and (
                                source in FIXED_FEEDS or
                                (item[2] == place and provider_keyword(source, item[1]) == effective)
                            )
                        )
                    )
                ]
                for item in batch:
                    with Session(self.engine) as db, db.begin():
                        run = db.get(Search, key)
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
                        if "next_offset" not in saved[item]:
                            pending.remove(item)
                    await asyncio.sleep(0)
                if "error" in response:
                    failures += len(batch)
                del response, result
            self.finish(
                key,
                "failed"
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

    def start(self, key, cfg, skills):
        self.active = key
        self.task = asyncio.create_task(self.run(key, cfg, skills))
