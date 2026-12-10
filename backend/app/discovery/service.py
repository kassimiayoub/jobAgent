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
from app.discovery.rules import normalize


def event(db, message):
    db.add(Activity(message=message, created_at=datetime.now(UTC)))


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
                json.dumps({"source": source, "config": cfg.model_dump()}).encode()
            )
        if proc.returncode:
            raise RuntimeError("Worker stopped")
        return json.loads(output)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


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

    async def stop(self):
        if self.task and not self.task.done():
            task, key = self.task, self.active
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            self.finish(key, "cancelled")

    async def run(self, key, cfg, skills):
        failures = 0
        try:
            for source in cfg.sources:
                with Session(self.engine) as db, db.begin():
                    run = db.get(Search, key)
                    run.current = source
                    gate = db.get(SourceLimit, source)
                    now = time.time()
                    blocked = gate is not None and gate.available > now
                    if not blocked:
                        db.merge(SourceLimit(source=source, available=now + 60))
                report = {
                    "source": source,
                    "seen": 0,
                    "added": 0,
                    "existing": 0,
                    "filtered": 0,
                }
                if blocked:
                    response = {"error": "Source cooldown active; try later"}
                else:
                    try:
                        response = await self.fetch(source, cfg)
                    except Exception:
                        response = {"error": "Source worker failed or timed out"}
                with Session(self.engine) as db, db.begin():
                    if "error" in response:
                        report["error"] = response["error"]
                        failures += 1
                        if not blocked:
                            db.get(SourceLimit, source).available = (
                                time.time() + response.get("cooldown", 60)
                            )
                    else:
                        for row in response["rows"]:
                            report["seen"] += 1
                            fields = normalize(row, cfg, skills)
                            if not fields:
                                report["filtered"] += 1
                                continue
                            same_title = Job.identity == fields["identity"]
                            keys = [Job.canonical_url == fields["canonical_url"]]
                            if fields["external_id"]:
                                keys.extend(
                                    [
                                        (Job.source == source)
                                        & (Job.external_id == fields["external_id"]),
                                        same_title & (Job.source != source),
                                    ]
                                )
                            else:
                                keys.append(same_title)
                            old = db.scalar(
                                select(Job).where(or_(*keys)).order_by(Job.id).limit(1)
                            )
                            if old:
                                old.skills, old.priority = (
                                    fields["skills"],
                                    fields["priority"],
                                )
                                report["existing"] += 1
                            else:
                                db.add(Job(source=source, **fields))
                                report["added"] += 1
                            if report["added"] + report["existing"] >= cfg.limit:
                                break
                    run = db.get(Search, key)
                    run.reports = [*run.reports, report]
                    event(
                        db,
                        "Discovery source "
                        + source
                        + (" failed" if "error" in report else " completed"),
                    )
            self.finish(
                key,
                "failed"
                if failures == len(cfg.sources)
                else "partial"
                if failures
                else "completed",
            )
        except asyncio.CancelledError:
            self.finish(key, "cancelled")
            raise
        except Exception:
            self.finish(key, "failed")

    def start(self, key, cfg, skills):
        self.active = key
        self.task = asyncio.create_task(self.run(key, cfg, skills))
