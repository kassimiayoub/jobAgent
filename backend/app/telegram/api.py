import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.applications.workflow import write
from app.telegram.messages import CATEGORIES
from app.telegram.models import Delivery, TelegramSettings
from app.telegram.transport import BotError
from app.telegram.worker import queue

router = APIRouter(prefix="/api/profile/telegram", tags=["Telegram"])


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chat_id: int = Field(gt=0, lt=2**52, strict=True)
    enabled: bool = False
    minimum_score: int = Field(80, ge=1, le=100)
    notifications: list[str] = Field(default_factory=list, max_length=len(CATEGORIES))

    @field_validator("notifications")
    @classmethod
    def permitted(cls, values):
        if set(values) - CATEGORIES.keys() or len(set(values)) != len(values):
            raise ValueError("Choose distinct supported notification types.")
        return values


@router.get("/status")
async def status(request: Request):
    worker = request.app.state.telegram
    try:
        token_configured = bool(worker.bot.token())
        cfg = worker.config()
        error = worker.error if cfg and cfg.owner == worker.checked_owner else None
        if cfg and cfg.enabled and worker.error and not worker.connected:
            error = worker.error
    except BotError as exc:
        token_configured, cfg, error = False, None, str(exc)
    with Session(worker.engine) as db:
        row = db.get(TelegramSettings, 1)
        deliveries = dict(db.execute(select(Delivery.state, func.count()).where(
            Delivery.owner == cfg.owner
        ).group_by(Delivery.state)).all()) if cfg else {}
        return {
            "token_configured": token_configured,
            "connected": bool(cfg and worker.connected and worker.checked_owner == cfg.owner),
            "chat_id": row.chat_id if row else None,
            "enabled": row.enabled if row else False,
            "minimum_score": row.minimum_score if row else 80,
            "notifications": row.notifications if row else list(CATEGORIES),
            "categories": CATEGORIES,
            "error": error,
            "deliveries": deliveries,
        }


@router.post("/settings")
async def settings(body: Settings, request: Request):
    worker = request.app.state.telegram
    async with worker.lock:
        try:
            worker.update_settings(body.chat_id, body.enabled, body.minimum_score, body.notifications)
        except BotError as exc:
            raise HTTPException(422, str(exc)) from None
    return {"saved": True}


@router.post("/test")
async def test_notification(request: Request):
    worker = request.app.state.telegram
    try:
        cfg = worker.config()
        if not cfg:
            raise BotError("Install the bot token and save the authorized personal chat ID.")
        if time.time() < worker.retry_at:
            raise BotError("Wait for the Telegram retry interval before testing again.")
        bot = await worker.bot.call(cfg.token, "getMe")
        if not bot.get("is_bot"):
            raise BotError("Telegram did not confirm this token as a bot.")
    except BotError as exc:
        raise HTTPException(409, str(exc)) from None
    if cfg != worker.config():
        raise HTTPException(409, "Telegram settings changed. Repeat the test.")
    now = int(time.time())
    key = f"test:{now // 60}"
    with write(worker.engine) as db:
        queue(db, cfg.owner, key, "JobAgent test notification. Your private chat is connected.", now)
    state = await worker.deliver(cfg, key)
    return {"state": state, "error": worker.error if state != "sent" else None}
