from typing import Literal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.models import Clock, Control, Policy, Run, Task
from app.agent.scheduler import allowed, timestamp
from app.applications.models import Application
from app.applications.workflow import write
from app.discovery.models import Job, SavedSearch
from app.gmail.models import Message
from app.calendar.models import Interview
from app.agent.workflow import candidates
from app.matching.rules import VERSION

router = APIRouter(prefix="/api/profile/agent", tags=["Automation"])


class Launch(BaseModel):
    task: Task = "workflow"
    dry: bool = False


@router.get("")
def status(request: Request):
    state = request.app.state
    integrations = {}
    owner = None
    for name in ("gmail", "calendar"):
        try:
            account = getattr(state, name).status()["account"]
            integrations[name] = "Authorized" if account else "Disconnected"
            if name == "gmail":
                owner = account
        except (OSError, ValueError):
            integrations[name] = "Configuration error"
    integrations["telegram"] = "Connected" if state.telegram.connected else "Offline"
    with Session(state.engine) as db:
        control = db.get_one(Control, 1)
        policy = Policy.model_validate(control.policy)
        rows = db.scalars(select(Run).where(Run.status != "rollup").order_by(Run.id.desc()).limit(30))
        runs = [{k: getattr(r, k) for k in ("id", "task", "status", "step", "detail", "counts", "dry", "started", "ended")} for r in rows]
        clocks = [dict(task=c.task, due=c.due if control.state == "enabled" and allowed(policy, c.task, True) else None,
                       success=c.success, retries=c.failures) for c in db.scalars(select(Clock).where(Clock.task != "preparation"))]
        names = [dict(id=p.id, name=p.name) for p in db.scalars(select(SavedSearch).order_by(SavedSearch.name))]
        totals = {k: db.scalar(select(func.sum(Run.counts[k].as_integer())).where(~Run.dry)) or 0
                  for k in ("discovered", "analyzed", "prepared")}
        pending = db.scalar(select(func.count(Application.id)).where(Application.status.in_(["preparing", "awaiting_approval"])))
        suggestions = [dict(id=j.id, title=j.title, score=j.match_score) for j in db.scalars(
            candidates(db, policy).where(Job.analysis_version == VERSION, Job.match_score >= policy.minimum_score)
            .order_by(Job.match_score.desc(), Job.id).limit(5))]
        review = dict(mail=db.scalar(select(func.count(Message.id)).where(Message.account == owner, ~Message.confirmed)),
                      calendar=db.scalar(select(func.count(Interview.id)).where(Interview.state.in_(["draft", "pending"]))))
    return dict(state=control.state, policy=policy, schedules=clocks, history=runs, totals=totals,
                pending=pending, review=review, suggestions=suggestions, presets=names, integrations=integrations)


@router.post("/policy")
async def settings(policy: Policy, request: Request):
    agent = request.app.state.agent
    with write(agent.engine) as db:
        if db.scalar(select(Run.id).where(Run.status.in_(["queued", "running"])).limit(1)):
            raise HTTPException(409, "Finish or cancel the active workflow before changing settings.")
        if set(policy.presets) - set(db.scalars(select(SavedSearch.id))):
            raise HTTPException(422, "Choose existing saved searches.")
        control = db.get_one(Control, 1)
        for clock in db.scalars(select(Clock)):
            if policy.intervals[clock.task] != control.policy["intervals"][clock.task]:
                clock.due = timestamp()+policy.intervals[clock.task]*60
        control.policy = policy.model_dump(mode="json")
    agent.wake.set()
    return {"saved": True}


@router.post("/run")
async def launch(body: Launch, request: Request):
    agent = request.app.state.agent
    with write(agent.engine) as db:
        key = agent.queue(db, body.task, body.dry)
    agent.wake.set()
    return {"id": key}


@router.post("/control/{action}")
async def control(action: Literal["start", "disable", "pause", "resume", "cancel"], request: Request):
    agent = request.app.state.agent
    with write(agent.engine) as db:
        control = db.get_one(Control, 1)
        if action in {"resume", "start"}:
            if action == "resume" and control.state != "paused":
                raise HTTPException(409, "The agent is not paused.")
            control.state = "enabled"
        else:
            if action != "cancel":
                control.state = "paused" if action == "pause" else "disabled"
            for run in db.scalars(select(Run).where(Run.status.in_(["running", "queued"]))):
                run.cancel = True
                if run.status == "queued":
                    run.status, run.ended = "cancelled", timestamp()
        result = control.state
    agent.wake.set()
    return {"state": result}
