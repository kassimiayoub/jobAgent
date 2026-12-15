"""A single cooperative executor with SQLite checkpoints."""
import asyncio
import math
import time

from fastapi import HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.agent.models import Clock, Control, INTERVALS, Policy, Run
from app.agent.workflow import execute
from app.applications.workflow import write
from app.discovery.service import event


def timestamp():
    return int(time.time())


def allowed(policy, task, scheduled):
    if task not in policy.enabled_tasks:
        return False
    if policy.mode == "manual" and scheduled:
        return False
    return task != "preparation"


HISTORY_LIMIT = 500


def compact_history(db):
    """Keep recent diagnostics and fold older counts into a single row."""
    terminal = Run.status.not_in(("queued", "running", "rollup"))
    cutoff = db.scalar(select(Run.id).where(terminal).order_by(Run.id.desc()).offset(HISTORY_LIMIT).limit(1))
    if cutoff is None:
        return
    prior = db.scalar(select(Run).where(Run.status == "rollup"))
    totals = dict(prior.counts) if prior else {}
    for dry, counts in db.execute(select(Run.dry, Run.counts).where(terminal, Run.id <= cutoff)):
        if not dry:
            for key, count in counts.items():
                totals[key] = totals.get(key, 0) + count
    keep = prior or db.get_one(Run, cutoff)
    keep.status, keep.counts, keep.dry = "rollup", totals, False
    db.flush()
    db.execute(delete(Run).where(terminal, Run.id <= cutoff))


class Stopped(Exception):
    pass


class Context:
    def __init__(self, app, key, policy, dry):
        self.request = Request({"type": "http", "app": app, "headers": []})
        self.engine = app.state.engine
        self.key, self.policy, self.dry = key, policy, dry
        self.skipped = False
        self.partial = False
        self.discovery_due = None

    def continue_discovery_at(self, due):
        due = max(timestamp() + 1, math.ceil(due)) if due else timestamp() + 60
        self.discovery_due = min(self.discovery_due or due, due)

    def check(self, step):
        with write(self.engine) as db:
            run = db.get_one(Run, self.key)
            if run.cancel or self.request.app.state.agent.closing:
                raise Stopped()
            if run.step != step:
                run.step = step

    def pause_requested(self):
        if self.request.app.state.agent.closing:
            return True
        with Session(self.engine) as db:
            return db.get_one(Control, 1).state == "paused"

    def increment(self, field, value=1, db=None):
        if db is None:
            with write(self.engine) as session:
                self.increment(field, value, session)
            return
        run = db.get_one(Run, self.key)
        run.counts = run.counts | {field: run.counts.get(field, 0) + value}

    def note(self, message):
        with write(self.engine) as db:
            row = db.get_one(Run, self.key)
            row.detail = (row.detail + " " + message).strip()[:500]


class Scheduler:
    def __init__(self, app):
        self.app = app
        self.engine = app.state.engine
        self.wake = asyncio.Event()
        self.closing = False
        self.task = None

    def start(self):
        with write(self.engine) as db:
            control = db.get(Control, 1)
            if control is None:
                control = Control(id=1, state="disabled", policy=Policy().model_dump(mode="json"))
                db.add(control)
            for name, minutes in control.policy["intervals"].items():
                if db.get(Clock, name) is None:
                    db.add(Clock(task=name, due=timestamp()+minutes*60, failures=0))
            for run in db.scalars(select(Run).where(Run.status == "running")):
                run.status, run.ended, run.detail = "interrupted", timestamp(), "Backend restarted; completed steps were retained."
                if run.scheduled and not run.cancel:
                    db.get_one(Clock, run.task).due = timestamp()+60
            compact_history(db)
        self.task = asyncio.create_task(self.loop())

    async def stop(self):
        self.closing = True
        self.wake.set()
        if self.task:
            await self.task

    def queue(self, db, task, dry, scheduled=False):
        if db.scalar(select(Run.id).where(Run.status.in_(["queued", "running"])).limit(1)):
            raise HTTPException(409, "A workflow is already queued or running.")
        control = db.get_one(Control, 1)
        policy = Policy.model_validate(control.policy)
        if control.state == "paused" or (control.state != "enabled" and not dry):
            raise HTTPException(409, "Start or resume the agent first.")
        if task != "workflow" and not allowed(policy, task, scheduled):
            raise HTTPException(409, "This task is disabled for the selected mode.")
        run = Run(task=task, dry=dry, scheduled=scheduled, status="queued", step="Queued",
                  detail="", counts={}, cancel=False, started=timestamp())
        db.add(run)
        db.flush()
        return run.id

    def claim(self):
        with write(self.engine) as db:
            control = db.get_one(Control, 1)
            policy = Policy.model_validate(control.policy)
            run = db.scalar(select(Run).where(Run.status == "queued").order_by(Run.id))
            if not run and control.state == "enabled" and policy.mode != "manual":
                for clock in db.scalars(select(Clock).where(Clock.due <= timestamp()).order_by(Clock.due, Clock.task)):
                    if allowed(policy, clock.task, True):
                        run = db.get_one(Run, self.queue(db, clock.task, False, True))
                        break
            if run:
                run.status = "running"
                return run.id, run.task, policy, run.dry, run.scheduled

    def delay(self):
        with Session(self.engine) as db:
            control = db.get_one(Control, 1)
            policy = Policy.model_validate(control.policy)
            if control.state == "enabled" and policy.mode != "manual":
                times = [c.due for c in db.scalars(select(Clock)) if allowed(policy, c.task, True)]
                if times:
                    return min(60, max(.1, min(times) - time.time()))
        return None

    async def loop(self):
        while not self.closing:
            self.wake.clear()
            claimed = self.claim()
            if not claimed:
                try:
                    await asyncio.wait_for(self.wake.wait(), self.delay())
                except TimeoutError:
                    pass
                continue
            key, task, policy, dry, scheduled = claimed
            ctx = Context(self.app, key, policy, dry)
            tasks = [t for t in INTERVALS if allowed(policy, t, scheduled)] if task == "workflow" else [task]
            outcome, message = "completed", ""
            try:
                if dry:
                    ctx.note("Preview: " + (", ".join(tasks) or "no enabled steps") + ". Counts use current local records.")
                failed = []
                for step in tasks:
                    try:
                        await execute(ctx, step)
                    except HTTPException as exc:
                        failed.append(f"{step} (HTTP {exc.status_code})")
                ctx.check("Finished")
                if failed:
                    outcome, message = "failed", "Review the following steps: " + ", ".join(failed)
                elif ctx.partial:
                    outcome = "partial"
                elif ctx.skipped and task != "workflow":
                    outcome = "skipped"
            except Stopped:
                outcome = "interrupted" if self.closing else "cancelled"
            except Exception as exc:
                outcome = "failed"
                # Never persist arbitrary provider errors, external content or credentials.
                message = f"{step.title()} requires attention. Review its workspace page."
                if isinstance(exc, HTTPException):
                    message += f" (HTTP {exc.status_code})"
            with write(self.engine) as db:
                run = db.get_one(Run, key)
                run.status, run.ended = outcome, timestamp()
                if message:
                    run.detail = message
                if outcome == "failed":
                    event(db, "Agent workflow failed")
                if task in INTERVALS and not dry:
                    clock = db.get_one(Clock, task)
                    if outcome == "completed":
                        clock.success, clock.failures = timestamp(), 0
                    elif outcome == "failed":
                        clock.failures += 1
                    retry = scheduled and outcome == "failed" and clock.failures in (1, 2)
                    clock.due = timestamp() + (60*clock.failures if retry else policy.intervals[task]*60)
                    if outcome == "interrupted":
                        clock.due = timestamp() + 60

                    if clock.failures > 2:
                        clock.failures = 0
                if not dry and ctx.discovery_due and outcome not in {"cancelled", "interrupted"}:
                    clock = db.get_one(Clock, "discovery")
                    clock.due = ctx.discovery_due
                compact_history(db)
            await asyncio.sleep(0)
