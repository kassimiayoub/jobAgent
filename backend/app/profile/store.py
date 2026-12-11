from contextlib import contextmanager
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.database import Activity
from app.profile.models import CV, Item, Master
from app.profile.languages import needs_language_review, programming_name
from app.profile.review import fingerprint, identities, review_queue
from app.profile.schema import Approve, Attachment, CATALOG, CORE, Record, Save, Snapshot


@contextmanager
def change(engine, message: str, revision: int | None = None):
    with Session(engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        profile = db.get_one(Master, 1)
        if revision is not None and profile.revision != revision:
            raise HTTPException(409, "Profile changed. Reload the profile and review the current values")
        yield db
        profile.revision += 1
        db.add(Activity(message=message, created_at=datetime.now(UTC)))


def verified_entries(db: Session, sections: set[str] | None = None) -> list[Record]:
    query = select(Item).where(Item.verified.is_(True))
    if sections is not None:
        query = query.where(Item.section.in_(sections))
    rows = db.scalars(query.order_by(Item.id))
    return [Record.model_validate(row, from_attributes=True) for row in rows]


def snapshot(engine) -> Snapshot:
    with Session(engine) as db:
        db.execute(text("BEGIN"))
        entries = verified_entries(db)
        present = {item.section for item in entries}
        missing = [CATALOG[key]["label"] for key in CORE if key not in present]
        if not present.intersection({"skill","programming","framework"}):
            missing.append("Technical skill, framework or programming language")
        return Snapshot(revision=db.get_one(Master, 1).revision, entries=entries,
                        language_review=[r.id for r in entries if r.section == "language" and needs_language_review(r.value)],
                        proposals=review_queue(db),
                        pdfs=[Attachment.model_validate(p, from_attributes=True) for p in db.scalars(select(CV))],
                        completeness=round(100 * (1-len(missing)/(len(CORE)+1))), missing=missing)


def item(db: Session, key: int, verified: bool):
    row = db.get(Item, key)
    if row is None or row.verified != verified:
        raise HTTPException(404, "Profile item no longer exists")
    return row


def save(db: Session, data: Save):
    fact = data.fact
    if fact.section == "language" and programming_name(fact.value) and not fact.fields:
        fact = fact.model_copy(update={"section": "programming"})
    proposal = item(db, data.proposal_id, False) if data.proposal_id else None
    target = item(db, data.entry_id, True) if data.entry_id else None
    if proposal and not target:
        keys = set(identities(fact.section, fact.value, fact.fields))
        existing = db.scalars(select(Item).where(Item.verified.is_(True), Item.section == fact.section))
        if any(keys.intersection(identities(row.section, row.value, row.fields)) for row in existing):
            raise HTTPException(409, "Review the matching verified entry before replacing it")
    if (target and target.section != fact.section
            and {target.section, fact.section} != {"language", "programming"}):
        raise HTTPException(422, "Edit within the existing section")
    if not CATALOG[fact.section]["multiple"]:
        current = db.scalar(select(Item).where(Item.verified.is_(True), Item.section == fact.section))
        if current and current != target:
            raise HTTPException(409, "Confirm replacement of the existing field")
    if not target and db.scalar(select(func.count(Item.id)).where(Item.verified.is_(True))) >= 500:
        raise HTTPException(409, "Profile holds up to 500 verified entries")
    if target is None:
        target = Item(verified=True, source="Manual entry")
        db.add(target)
    target.section, target.value, target.fields = fact.section, fact.value, fact.fields
    if proposal:
        target.source = proposal.source
        db.delete(proposal)


def stage(db: Session, candidates: list[dict], pdf: tuple[str, bytes] | None = None):
    count = db.scalar(select(func.count(Item.id)).where(Item.verified.is_(False)))
    if count + len(candidates) > 500:
        raise HTTPException(409, "Review existing proposals before importing more")
    if pdf:
        if db.scalar(select(func.count(CV.id))) >= 10:
            raise HTTPException(409, "Remove an old PDF before adding another")
        db.add(CV(label=pdf[0], content=pdf[1]))
    db.add_all(Item(verified=False, **row) for row in candidates)


def clear(db: Session):
    db.execute(delete(Item))
    db.execute(delete(CV))

def stage_markdown(db: Session, candidates: list[dict]) -> dict:
    existing = db.execute(select(Item.section, Item.value, Item.fields))
    seen = {fingerprint(*row) for row in existing}
    unique = []
    for row in candidates:
        key = fingerprint(row["section"], row["value"], row["fields"])
        if key not in seen:
            unique.append(row)
            seen.add(key)
    stage(db, unique)
    return {"proposals": len(unique), "duplicates": len(candidates)-len(unique)}


def approve(db: Session, batch: Approve):
    ready = {p.id for p in review_queue(db) if p.status == "ready"}
    selected = set(batch.ids)
    if len(selected) != len(batch.ids) or not selected <= ready:
        raise HTTPException(409, "One or more proposals require individual review")
    count = db.scalar(select(func.count(Item.id)).where(Item.verified.is_(True)))
    if count + len(selected) > 500:
        raise HTTPException(409, "Profile holds up to 500 verified entries")
    for row in db.scalars(select(Item).where(Item.id.in_(selected))):
        row.verified = True
