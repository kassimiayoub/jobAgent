import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class TelegramSettings(Base):
    __tablename__ = "telegram_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(sa.BigInteger)
    enabled: Mapped[bool]
    minimum_score: Mapped[int]
    notifications: Mapped[list] = mapped_column(sa.JSON)


class TelegramCursor(Base):
    __tablename__ = "telegram_cursor"
    owner: Mapped[str] = mapped_column(primary_key=True)
    offset: Mapped[int] = mapped_column(sa.BigInteger)
    scans: Mapped[dict] = mapped_column(sa.JSON)


class Delivery(Base):
    __tablename__ = "telegram_delivery"
    __table_args__ = (sa.Index("ix_telegram_pending", "owner", "state", "due"),)
    owner: Mapped[str] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(primary_key=True)
    message: Mapped[str]
    attempts: Mapped[int]
    due: Mapped[int]
    state: Mapped[str]
