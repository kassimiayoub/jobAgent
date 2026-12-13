"""Persistent owner policy, schedule clocks and execution journal."""
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator
from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

Task = Literal["workflow", "discovery", "analysis", "preparation", "gmail", "calendar", "reminders", "notifications"]
INTERVALS = {"discovery": 360, "analysis": 120, "preparation": 240, "gmail": 30,
             "calendar": 60, "reminders": 30, "notifications": 15}


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["manual", "assisted", "autonomous"] = "manual"
    timezone: str = "Africa/Casablanca"
    cross_location_fallback: bool = False
    presets: list[PositiveInt] = Field(default_factory=list, max_length=10)
    minimum_score: int = Field(75, ge=0, le=100)
    max_age: int = Field(30, ge=1, le=365)
    analysis_limit: int = Field(5, ge=1, le=30)
    daily_packages: int = Field(1, ge=0, le=10)
    language: Literal["fr", "en"] = "fr"
    template: Literal["engineeringresumes", "engineeringresumes-compact"] = "engineeringresumes"
    intervals: dict[str, int] = Field(default_factory=lambda: INTERVALS.copy())
    enabled_tasks: set[str] = Field(default_factory=lambda: {"discovery", "analysis", "notifications"})

    @field_validator("intervals")
    @classmethod
    def schedules(cls, value):
        if value.keys() != INTERVALS.keys() or any(not 5 <= n <= 10080 for n in value.values()):
            raise ValueError("Set each interval between 5 minutes and 7 days.")
        return value

    @field_validator("enabled_tasks")
    @classmethod
    def known_tasks(cls, value):
        if value - INTERVALS.keys():
            raise ValueError("Unknown schedule.")
        return value - {"preparation"}

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("Select an IANA timezone.") from None
        return value


class Control(Base):
    __tablename__ = "agent_control"
    id: Mapped[int] = mapped_column(primary_key=True)
    state: Mapped[str]
    policy: Mapped[dict] = mapped_column(JSON)


class Clock(Base):
    __tablename__ = "agent_clock"
    task: Mapped[str] = mapped_column(primary_key=True)
    due: Mapped[int]
    success: Mapped[int | None]
    failures: Mapped[int]


class Run(Base):
    __tablename__ = "agent_run"
    id: Mapped[int] = mapped_column(primary_key=True)
    task: Mapped[str]
    status: Mapped[str]
    step: Mapped[str]
    started: Mapped[int]
    ended: Mapped[int | None]
    dry: Mapped[bool]
    scheduled: Mapped[bool]
    cancel: Mapped[bool]
    detail: Mapped[str]
    counts: Mapped[dict] = mapped_column(JSON)
