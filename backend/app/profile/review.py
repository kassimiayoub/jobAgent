"""Compare candidates without assigning identity from a model or changing verified data."""
from collections import defaultdict
from unicodedata import normalize

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.profile.models import Item
from app.profile.languages import needs_language_review
from app.profile.schema import CATALOG, Fact, Proposal


def normalized(value: str) -> str:
    return " ".join(normalize("NFC", value).casefold().split())


def fingerprint(section: str, value: str, fields: dict):
    title = normalized(value) if section in {"skill","framework","programming","repository"} else value
    return (section, title, tuple(sorted(fields.items())))


def identities(section: str, value: str, fields: dict):
    spec = CATALOG.get(section)
    if spec and not spec["multiple"]:
        return [(section, "singleton")]
    qualifier = {"education":"institution", "experience":"employer", "certification":"issuer"}.get(section)
    context = normalized(fields.get(qualifier, "")) if qualifier else ""
    keys = [(section, "title", normalized(value), context)]
    if section in {"repository","project"} and fields.get("url"):
        url = fields["url"].strip().rstrip("/")
        keys.append((section, "url", url.casefold() if section == "repository" else url))
    return keys


def review_queue(db: Session) -> list[Proposal]:
    items = list(db.scalars(select(Item).order_by(Item.id)))
    index = defaultdict(set)
    by_id = {item.id:item for item in items}
    for item in items:
        for key in identities(item.section, item.value, item.fields):
            index[key].add(item.id)
    results = []
    for item in items:
        if item.verified:
            continue
        proposal = Proposal.model_validate(item, from_attributes=True)
        matches = set.union(*(index[key] for key in identities(item.section, item.value, item.fields))) - {item.id}
        proposal.matches = sorted(i for i in matches if by_id[i].verified)
        try:
            Fact(section=item.section, value=item.value, fields=item.fields)
        except ValidationError:
            results.append(proposal)
            continue
        if item.section == "language" and needs_language_review(item.value):
            results.append(proposal)
            continue
        content = fingerprint(item.section, item.value, item.fields)
        if any(fingerprint(by_id[i].section, by_id[i].value, by_id[i].fields) == content for i in matches):
            proposal.status = "duplicate"
        elif matches:
            proposal.status = "conflict"
        else:
            proposal.status = "ready"
        results.append(proposal)
    return results
