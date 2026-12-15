from sqlalchemy import JSON, CheckConstraint, ForeignKey, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class Master(Base):
    __tablename__ = "master_profile"
    __table_args__ = (CheckConstraint("id = 1"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    revision: Mapped[int]


class Item(Base):
    __tablename__ = "profile_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("master_profile.id"), default=1)
    verified: Mapped[bool] = mapped_column(index=True)
    section: Mapped[str] = mapped_column(String(32))
    value: Mapped[str]
    fields: Mapped[dict] = mapped_column(JSON)
    source: Mapped[str]


class CV(Base):
    __tablename__ = "profile_cv"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("master_profile.id"), default=1)
    label: Mapped[str]
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class LocalizedDraft(Base):
    __tablename__ = "profile_localized_draft"
    __table_args__ = (CheckConstraint("language IN ('fr', 'en')", name="ck_localization_language"),)

    item_id: Mapped[int] = mapped_column(ForeignKey("profile_item.id", ondelete="CASCADE"), primary_key=True)
    language: Mapped[str] = mapped_column(String(2), primary_key=True)
    wording: Mapped[str] = mapped_column(Text)
    evidence_hash: Mapped[str] = mapped_column(String(64))
