"""One asynchronous poller with a durable offset and local notification outbox."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass
import hashlib
from pathlib import Path
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.models import Control
from app.applications.workflow import write
from app.database import Activity
from app.discovery.models import Job
from app.gmail.models import Message
from app.telegram.messages import CATEGORY_BY_PREFIX, command_reply, notification_events, refresh_delivery
from app.telegram.models import Delivery, TelegramCursor, TelegramSettings
from app.telegram.transport import Bot, BotError

MAX_ATTEMPTS = 3
COMMANDS = {"/start", "/help", "/status", "/jobs", "/applications", "/interviews"}


@dataclass(frozen=True)
class Config:
    token: str
    chat_id: int
    enabled: bool
    minimum_score: int
    notifications: tuple[str, ...]

    @property
    def owner(self):
        return hashlib.sha256(f"{self.token}\n{self.chat_id}".encode()).hexdigest()


def authorized(message, chat_id):
    sender, chat = message.get("from", {}), message.get("chat", {})
    return (chat.get("type") == "private" and chat.get("id") == chat_id
            and sender.get("id") == chat_id and not sender.get("is_bot"))


def queue(db, owner, key, message, due):
    row = db.get(Delivery, (owner, key))
    if not row:
        row = Delivery(owner=owner, key=key, message=message, attempts=0, state="queued", due=due)
        db.add(row)
    return row


class TelegramWorker:
    def __init__(self, state):
        self.state = state
        self.engine = state.engine
        self.bot = Bot(Path(state.engine.url.database).parent)
        self.task = None
        self.lock = asyncio.Lock()
        self.error = None
        self.connected = False
        self.checked_owner = None
        self.retry_at = 0
        self.wake = asyncio.Event()

    def config(self):
        token = self.bot.token()
        if token:
            with Session(self.engine) as db:
                row = db.get(TelegramSettings, 1)
                if row:
                    return Config(token, row.chat_id, row.enabled, row.minimum_score, tuple(row.notifications))
        return None

    def cursor(self, db, owner):
        row = db.get(TelegramCursor, owner)
        if not row:
            scans = {
                key: db.scalar(select(func.max(model.id))) or 0
                for key, model in (("jobs", Job), ("mail", Message), ("activity", Activity))
            }
            row = TelegramCursor(owner=owner, offset=0, scans=scans)
            db.add(row)
        return row

    def update_settings(self, chat_id, enabled, minimum_score, notifications):
        token = self.bot.token() if enabled else None
        if enabled and not token:
            raise BotError("Install a private Telegram token file before enabling polling.")
        with write(self.engine) as db:
            db.merge(TelegramSettings(id=1, chat_id=chat_id, enabled=enabled,
                                      minimum_score=minimum_score, notifications=notifications))
            if token:
                cfg = Config(token, chat_id, enabled, minimum_score, tuple(notifications))
                self.cursor(db, cfg.owner)
        self.wake.set()

    def ingest(self, cfg, updates):
        now = int(time.time())
        with write(self.engine) as db:
            cursor = self.cursor(db, cfg.owner)
            floor = cursor.offset
            for update in sorted(updates, key=lambda item: item["update_id"]):
                key = update["update_id"]
                if key < floor:
                    continue
                message = update.get("message", {})
                text = message.get("text", "").strip()
                if authorized(message, cfg.chat_id) and text in COMMANDS:
                    queue(db, cfg.owner, f"command:{key}", command_reply(db, text, now), now)
                floor = key + 1
            cursor.offset = floor

    def collect(self, cfg, scope=None):
        now = int(time.time())
        try:
            gmail_owner = self.state.gmail.status()["account"]
        except (ValueError, OSError):
            gmail_owner = None
        with write(self.engine) as db:
            cursor = self.cursor(db, cfg.owner)
            for key, message in notification_events(
                db, cfg, cursor, now, gmail_owner, self.state.match_error, scope
            ):
                queue(db, cfg.owner, key, message, now)

    async def deliver(self, cfg, key):
        async with self.lock:
            now = int(time.time())
            with write(self.engine) as db:
                row = db.get(Delivery, (cfg.owner, key))
                if not row or row.state != "queued" or row.due > now:
                    return row.state if row else "unavailable"
                category = CATEGORY_BY_PREFIX.get(key.split(":", 1)[0])
                if category and category not in cfg.notifications:
                    row.state, row.message = "skipped", ""
                    return row.state
                text = refresh_delivery(db, key, now, cfg.minimum_score, row.message)
                if not text:
                    row.state, row.message = "skipped", ""
                    return row.state
                row.state = "dispatching"
                row.attempts += 1
                attempts = row.attempts
            try:
                await self.bot.call(cfg.token, "sendMessage", chat_id=cfg.chat_id, text=text,
                                    link_preview_options={"is_disabled": True})
            except BotError as exc:
                self.error, self.connected = str(exc), False
                if exc.retry_after is not None:
                    self.retry_at = max(self.retry_at, now + exc.retry_after)
                if exc.retry_after is not None and attempts < MAX_ATTEMPTS:
                    status, due = "queued", now + exc.retry_after
                else:
                    status, due = ("uncertain" if exc.uncertain else "failed"), now
            except asyncio.CancelledError:
                # The persisted dispatch marker is deliberately never retried.
                raise
            else:
                status, due = "sent", now
                self.connected, self.error, self.checked_owner = True, None, cfg.owner
            with write(self.engine) as db:
                row = db.get(Delivery, (cfg.owner, key))
                row.state, row.due = status, due
                if status != "queued":
                    row.message = ""
            return status

    async def flush(self, cfg):
        with Session(self.engine) as db:
            keys = list(db.scalars(select(Delivery.key).where(
                Delivery.owner == cfg.owner, Delivery.state == "queued", Delivery.due <= int(time.time())
            ).order_by(Delivery.due, Delivery.key).limit(6)))
        for key in keys:
            active = self.config()
            if not active or active != cfg or time.time() < self.retry_at:
                break
            await self.deliver(cfg, key)

    async def cycle(self, cfg):
        if time.time() < self.retry_at:
            return
        with Session(self.engine) as db:
            control = db.get(Control, 1)
            scheduled = control and control.state != "disabled" and control.policy["mode"] != "manual"
        if not scheduled:
            self.collect(cfg)
        await self.flush(cfg)
        if time.time() < self.retry_at:
            return
        with Session(self.engine) as db:
            cursor = db.get(TelegramCursor, cfg.owner)
            offset = cursor.offset
        updates = await self.bot.call(
            cfg.token, "getUpdates", offset=offset, timeout=12, limit=20, allowed_updates=["message"],
        )
        # A settings change during a long poll cannot authorize replies to the previous chat.
        if cfg != self.config():
            return
        self.checked_owner, self.connected = cfg.owner, True
        self.ingest(cfg, updates)
        await self.flush(cfg)

    async def run(self):
        try:
            with write(self.engine) as db:
                # A crash after dispatch could already have delivered the message.
                from sqlalchemy import update
                db.execute(update(Delivery).where(Delivery.state == "dispatching").values(state="uncertain", message=""))
            while True:
                self.wake.clear()
                delay = 3
                try:
                    cfg = self.config()
                    if cfg and cfg.enabled:
                        await self.cycle(cfg)
                        delay = 2
                    else:
                        self.connected = False
                        delay = None
                except BotError as exc:
                    self.error, self.connected = str(exc), False
                    self.retry_at = max(self.retry_at, time.time() + (exc.retry_after or 15))
                except Exception:
                    self.error, self.connected = "Telegram polling paused after a local or API error.", False
                    self.retry_at = max(self.retry_at, time.time() + 15)
                if delay is not None and self.retry_at > time.time():
                    delay = max(delay, min(30, self.retry_at - time.time()))
                with suppress(TimeoutError):
                    await asyncio.wait_for(self.wake.wait(), timeout=delay)
        finally:
            self.connected = False

    def start(self):
        self.task = asyncio.create_task(self.run())

    async def stop(self):
        self.task.cancel()
        with suppress(asyncio.CancelledError):
            await self.task
