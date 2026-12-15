from sqlalchemy import JSON, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class Mailbox(Base):
    __tablename__ = "gmail_mailbox"
    account: Mapped[str] = mapped_column(primary_key=True)
    cursor: Mapped[dict] = mapped_column(JSON)
    error: Mapped[str | None]


class Message(Base):
    __tablename__ = "recruiter_message"
    __table_args__ = (UniqueConstraint("account", "remote"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    account: Mapped[str] = mapped_column(index=True)
    remote: Mapped[str]
    thread: Mapped[str]
    sender: Mapped[str]
    subject: Mapped[str]
    excerpt: Mapped[str]
    received: Mapped[int]
    category: Mapped[str]
    confirmed: Mapped[bool]
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("internship_application.id")
    )
    facts: Mapped[dict] = mapped_column(JSON)


class Outgoing(Base):
    __tablename__ = "gmail_outgoing"
    id: Mapped[int] = mapped_column(primary_key=True)
    account: Mapped[str] = mapped_column(index=True)
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("internship_application.id")
    )
    message_id: Mapped[int | None] = mapped_column(ForeignKey("recruiter_message.id"))
    revision: Mapped[int]
    content: Mapped[dict] = mapped_column(JSON)
    state: Mapped[str]
    digest: Mapped[str | None]
    remote: Mapped[str | None]


class OutgoingVersion(Base):
    __tablename__ = "gmail_outgoing_version"

    draft_id: Mapped[int] = mapped_column(ForeignKey("gmail_outgoing.id", ondelete="CASCADE"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str | None]
