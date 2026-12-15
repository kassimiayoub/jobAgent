"""Conservative local wording suggestions for owner review."""

import re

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


def review_items(records, language):
    for record in records:
        if not needs_wording(record, language):
            continue
        evidence = {key: record.fields[key] for key in FIELDS if record.fields.get(key)}
        if record.section == "summary":
            evidence["summary"] = record.value
        wording = record.fields.get("wording_" + ("en" if language == "fr" else "fr"), "")
        # Try the original evidence first. Already reviewed text can also be used
        # as a translation source without altering either original.
        source = evidence.get("responsibilities") or wording or next(iter(evidence.values()), "")
        suggestions = [translation(line, language) for line in source.splitlines() if line.strip()]
        yield {
            "id": record.id, "section": record.section, "title": record.value, "source": record.source,
            "evidence": evidence, "other_wording": wording,
            "suggestion": "\n".join(filter(None, suggestions)),
        }
