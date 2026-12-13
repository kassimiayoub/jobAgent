"""Compare local evidence while keeping verification an explicit owner action."""
from collections import defaultdict
from unicodedata import normalize

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.profile.models import Item
from app.profile.languages import needs_language_review
from app.profile.normalization import LEVELS, TECH_SECTIONS, folded, invalid_fragment, key_for
from app.profile.schema import CATALOG, Fact, Proposal

LOCAL_PROJECT_SOURCE = "Local JobAgent repository"

QUALIFIERS = {"education": "institution", "experience": "employer", "certification": "issuer"}


def normalized(value: str) -> str:
    return " ".join(normalize("NFC", value).casefold().split())


def fingerprint(section: str, value: str, fields: dict):
    category = "technical" if section in TECH_SECTIONS else section
    title = key_for(section, value) if section not in {"summary", "answer", "unassigned"} else value
    metadata = tuple(sorted((key, field_key(key, text)) for key, text in fields.items()))
    return category, title, metadata


def field_key(key: str, value: str) -> str:
    if key == "level":
        term = folded(value)
        return LEVELS.get(term, term)
    if key == "url":
        return key_for("website", value)
    if key in QUALIFIERS.values():
        return folded(value)
    return value


def identities(section: str, value: str, fields: dict):
    spec = CATALOG.get(section)
    if spec and not spec["multiple"]:
        return [(section, "singleton")]
    category = "technical" if section in TECH_SECTIONS else section
    keys = [(category, "title", key_for(section, value))]
    if section in {"repository", "project"} and fields.get("url"):
        keys.append((section, "url", key_for("website", fields["url"])))
    return keys


def relationship(section: str, value: str, fields: dict, other) -> str | None:
    if not set(identities(section, value, fields)).intersection(identities(other.section, other.value, other.fields)):
        return None
    qualifier = QUALIFIERS.get(section)
    if qualifier and qualifier in fields and qualifier in other.fields:
        if field_key(qualifier, fields[qualifier]) != field_key(qualifier, other.fields[qualifier]):
            return None
    if fingerprint(section, value, fields) == fingerprint(other.section, other.value, other.fields):
        return "equivalent"
    left, right = key_for(section, value), key_for(other.section, other.value)
    if left != right:
        if section == "location" and (left.startswith(right + ",") or right.startswith(left + ",")):
            return "partial"
        if section == "phone" and left.isdigit() and right.isdigit():
            longer, shorter = sorted((left, right), key=len, reverse=True)
            local = shorter.removeprefix("0")
            if shorter.startswith("0") and len(local) >= 8 and longer.endswith(local):
                return "partial"
        # Summaries can differ in wording without disagreeing on candidate facts.
        return "partial" if section == "summary" or section in {"project", "repository"} else "conflict"
    if any(field_key(key, fields[key]) != field_key(key, other.fields[key])
           for key in fields.keys() & other.fields.keys()):
        return "conflict"
    return "partial"


def review_queue(db: Session) -> list[Proposal]:
    from app.profile.markdown import SECTIONS

    items = list(db.scalars(select(Item).order_by(Item.id)))
    index = defaultdict(list)
    for item in items:
        for key in identities(item.section, item.value, item.fields):
            index[key].append(item)
    results = []
    for item in items:
        if item.verified:
            continue
        proposal = Proposal.model_validate(item, from_attributes=True)
        results.append(proposal)
        if (invalid_fragment(item.value, item.section)
                or (item.source.lower().endswith((".md", ".txt"))
                    and item.value.strip().startswith(("#", "```", "~~~")))
                or (item.section == "unassigned" and not item.fields and folded(item.value) in SECTIONS)):
            proposal.status = "invalid"
            continue
        siblings = {row.id: row for key in identities(item.section, item.value, item.fields)
                    for row in index[key] if row.id != item.id}
        comparable = [(row, kind) for row in siblings.values()
                      if (kind := relationship(item.section, item.value, item.fields, row))]
        proposal.matches = sorted(row.id for row, _ in comparable if row.verified)
        try:
            Fact(section=item.section, value=item.value, fields=item.fields)
        except ValidationError:
            continue
        if item.section == "language" and needs_language_review(item.value):
            continue
        if any(kind == "equivalent" and row.verified for row, kind in comparable):
            proposal.status = "equivalent"
        elif any(kind == "conflict" for _, kind in comparable):
            proposal.status = "conflict"
        elif any(kind == "partial" for _, kind in comparable):
            proposal.status = "partial"
        elif any(row.id < item.id for row, _ in comparable):
            proposal.status = "duplicate"
        elif item.source != LOCAL_PROJECT_SOURCE:
            proposal.status = "ready"
    return results
