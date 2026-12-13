"""Compare owner-managed reference PDFs without altering the verified profile."""
import os
from pathlib import Path
import stat
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel

from app.discovery.rules import fold, word
from app.profile.imports import PDF_LIMIT, pdf_candidates
from app.profile.normalization import TECH_SECTIONS, invalid_fragment, key_for
from app.profile.review import fingerprint, relationship
from app.profile.schema import Record

REFERENCE_FILES = {"fr": ("cv_french.pdf",), "en": ("cv-english.pdf", "cv_english.pdf")}


class ReferenceLine(BaseModel):
    section: str
    text: str
    state: Literal["corroborated", "overlap", "conflict", "additional", "unclassified", "duplicate", "invalid"]
    fact_ids: list[int]


class Comparison(BaseModel):
    language: Literal["fr", "en"]
    file: str
    lines: list[ReferenceLine]


def read_reference(workspace: Path, language: str) -> tuple[str, bytes]:
    flags = os.O_RDONLY | os.O_NOFOLLOW
    try:
        directory = os.open(workspace / "reference-cvs", flags | os.O_DIRECTORY)
    except FileNotFoundError:
        raise HTTPException(404, "Reference CV directory unavailable") from None
    except OSError:
        raise HTTPException(422, "Reference CV directory must be a local directory") from None
    try:
        for filename in REFERENCE_FILES[language]:
            try:
                descriptor = os.open(filename, flags | os.O_NONBLOCK, dir_fd=directory)
            except FileNotFoundError:
                continue
            except OSError:
                raise HTTPException(422, "Reference CV must be a regular local file") from None
            with os.fdopen(descriptor, "rb") as handle:
                info = os.fstat(handle.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                    raise HTTPException(422, "Reference CV requires an owner-only file")
                content = handle.read(PDF_LIMIT + 1)
                if len(content) > PDF_LIMIT:
                    raise HTTPException(413, "Maximum reference CV size is 5 MiB")
            return filename, content
    finally:
        os.close(directory)
    raise HTTPException(404, "Reference CV for this language is unavailable")


def compare(workspace: Path, language: Literal["fr", "en"], verified: list[Record]) -> Comparison:
    filename, content = read_reference(workspace, language)
    result = []
    seen = set()
    indexed = [(record, fold(record.value)) for record in verified]
    for line in pdf_candidates(content, filename, reference=True):
        section, value, fields = line["section"], line["value"], line["fields"]
        matched = {"equivalent": [], "conflict": [], "partial": []}
        for record, term in indexed:
            kind = relationship(section, value, fields, record)
            if section == "unassigned" and record.section in {"name", "location", "website", *TECH_SECTIONS}:
                if key_for(record.section, value) == key_for(record.section, record.value):
                    kind = "equivalent" if not record.fields else "partial"
            if not kind and section not in {"email", "phone", "website"} and record.section in {
                *TECH_SECTIONS, "name", "project", "experience", "education", "location", "language",
            } and len(term) >= 3 and word(term, fold(value)):
                kind = "partial"
            if kind:
                matched[kind].append(record.id)
        signature = fingerprint(section, value, fields)
        if invalid_fragment(value, section):
            state, ids = "invalid", []
        elif signature in seen:
            state, ids = "duplicate", matched["equivalent"] or matched["partial"]
        elif matched["equivalent"]:
            state, ids = "corroborated", matched["equivalent"]
        elif matched["conflict"]:
            state, ids = "conflict", matched["conflict"]
        elif matched["partial"]:
            state, ids = "overlap", matched["partial"]
        else:
            state, ids = ("unclassified" if section == "unassigned" else "additional"), []
        seen.add(signature)
        result.append(ReferenceLine(section=section, text=value, state=state, fact_ids=ids))
    return Comparison(language=language, file=filename, lines=result)
