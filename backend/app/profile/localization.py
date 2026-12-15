"""Conservative local wording suggestions for owner review."""

import hashlib
import json
import re

from fastapi import HTTPException
from pydantic import Field, StringConstraints, ValidationError, model_validator
from sqlalchemy import select
from typing import Annotated, Literal

from app.profile import store
from app.profile.models import LocalizedDraft
from app.profile.schema import Fact, Input

FIELDS = ("responsibilities", "details", "features")
SECTIONS = {"summary", "education", "experience", "project"}

# Translate complete, bounded statements whose scope is explicit. The captured
# suffix is a named technology, which is carried over verbatim.
TECHNOLOGIES = r"(?:Docker|Git|Python|React|TypeScript|JavaScript|SQL|Linux|FastAPI|PostgreSQL|C\+\+)"
PAIRS = (
    ("Wrote tests in {tech}", "J’ai écrit des tests en {tech}"),
    ("Wrote integration tests in {tech}", "J’ai écrit des tests d’intégration en {tech}"),
    ("Used {tech} in a team project", "J’ai utilisé {tech} dans un projet d’équipe"),
    ("Practiced {tech} in coursework", "J’ai pratiqué {tech} dans le cadre de ma formation"),
    ("The team used {tech}", "L’équipe a utilisé {tech}"),
)


def needs_wording(record, language):
    return (record.section in SECTIONS and not record.fields.get("wording_" + language)
            and (record.section == "summary" or any(record.fields.get(key) for key in FIELDS)
                 or record.section in {"project", "experience"}))


def translation(line, language):
    target = language == "fr"
    for pair in PAIRS:
        pattern = re.escape(pair[not target]).replace(r"\{tech\}", f"({TECHNOLOGIES})")
        # Straight and typographic apostrophes are interchangeable in source prose.
        pattern = pattern.replace("’", "[’']")
        match = re.fullmatch(pattern, line.strip().rstrip("."), re.I)
        if match:
            return pair[target].format(tech=match[1]) + "."
    return ""


Wording = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class LocalizedWording(Input):
    id: int = Field(gt=0)
    wording: Wording
    replace: bool = False


class LocalizationReview(Input):
    revision: int = Field(ge=0)
    entries: list[LocalizedWording] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def distinct_ids(self):
        if len({entry.id for entry in self.entries}) != len(self.entries):
            raise ValueError("Review each entry once")
        return self


class BilingualDraft(Input):
    id: int = Field(gt=0)
    language: Literal["fr", "en"]
    wording: Wording


class DraftBatch(Input):
    revision: int = Field(ge=0)
    entries: list[BilingualDraft] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def distinct_pairs(self):
        if len({(entry.id, entry.language) for entry in self.entries}) != len(self.entries):
            raise ValueError("Stage each entry and language once")
        return self


def evidence_hash(record):
    original = {key: value for key, value in record.fields.items() if key not in {"wording_fr", "wording_en"}}
    material = [record.section, record.value, original, record.source]
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()


def stage(db, entries):
    for entry in entries:
        row = store.item(db, entry.id, True)
        if row.section not in SECTIONS:
            raise HTTPException(422, "This section does not support localized wording.")
        db.merge(LocalizedDraft(item_id=row.id, language=entry.language, wording=entry.wording,
                                evidence_hash=evidence_hash(row)))


def approve(db, language, entries):
    for entry in entries:
        row = store.item(db, entry.id, True)
        key = "wording_" + language
        existing = row.fields.get(key)
        draft = db.get(LocalizedDraft, (row.id, language))
        if (existing and not entry.replace) or (not existing and not needs_wording(row, language) and not draft):
            raise HTTPException(409, "This entry is no longer awaiting wording review.")
        if row.section not in SECTIONS or draft and draft.evidence_hash != evidence_hash(row):
            raise HTTPException(409, "Verified evidence changed. Review it and save a fresh draft before approval.")
        try:
            row.fields = Fact(section=row.section, value=row.value, fields=row.fields | {key: entry.wording}).fields
        except ValidationError:
            raise HTTPException(422, "The proposed wording does not fit this verified entry.") from None
        if draft:
            db.delete(draft)


def review_items(db, records, language):
    drafts = {row.item_id: row for row in db.scalars(select(LocalizedDraft).where(LocalizedDraft.language == language))}

    for record in records:
        draft = drafts.get(record.id)
        approved = record.fields.get("wording_" + language, "")
        if not (draft or approved or needs_wording(record, language)):
            continue
        evidence = {key: record.fields[key] for key in FIELDS if record.fields.get(key)}
        evidence.update({key: record.fields[key] for key in ("employer", "institution", "location", "dates", "kind", "technologies") if record.fields.get(key)})
        if record.section == "summary":
            evidence["summary"] = record.value
        wording = record.fields.get("wording_" + ("en" if language == "fr" else "fr"), "")
        # Try the original evidence first. Already reviewed text can also be used
        # as a translation source without altering either original.
        source = evidence.get("responsibilities") or wording or next(iter(evidence.values()), "")
        suggestions = [translation(line, language) for line in source.splitlines() if line.strip()]
        yield {
            "id": record.id, "section": record.section, "title": "Professional profile summary" if record.section == "summary" else record.value, "source": record.source,
            "evidence": evidence, "other_wording": wording,
            "suggestion": "\n".join(filter(None, suggestions)),
            "draft": draft.wording if draft else None, "approved": approved or None,
            "status": ("stale" if draft.evidence_hash != evidence_hash(record) else "pending")
                        if draft else "approved" if approved else "missing",
        }
