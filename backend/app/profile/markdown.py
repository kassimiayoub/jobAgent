"""A small, line-oriented profile format. Markdown content is never rendered or fetched."""
import re

from app.profile.schema import CATALOG, Fact

MARKDOWN_LIMIT = 2 * 1024 * 1024


def label(text: str) -> str:
    return " ".join(text.strip().strip("*_").casefold().replace("_", " ").split())


SECTIONS = {label(alias): key for key, spec in CATALOG.items() for alias in (key, spec["label"])}
SECTIONS.update({
    "personal details": "identity", "personal information": "identity", "identity": "identity",
    "contact": "identity", "contact information": "identity", "contact details": "identity",
    "skills": "skill", "technical skills": "skill", "frameworks": "framework",
    "programming languages": "programming", "spoken languages": "language", "languages": "language",
    "projects": "project", "academic projects": "project", "personal projects": "project",
    "repositories": "repository", "github repositories": "repository",
    "professional experience": "experience", "work experience": "experience",
    "certifications": "certification", "internship preferences": "preference",
    "preferred locations": "destination", "screening answers": "answer",
    "screening questions": "answer", "verified screening answers": "answer",
    "name": "name", "phone number": "phone", "city": "location", "portfolio": "website",
    "preferred cities": "destination", "preferred countries": "destination",
})
TITLE_ALIASES = {"value", "title", "name", "degree", "role", "position", "question", "project name", "q"}
FIELD_ALIASES = {"a":"answer", "school":"institution", "university":"institution", "company":"employer",
                 "organization":"employer", "period":"dates", "type":"kind", "link":"url",
                 "tech stack":"technologies", "stack":"technologies", "implemented features":"features",
                 "contributions":"responsibilities", "responsibilities and achievements":"details",
                 "description":"details", "proficiency":"level"}


def field_name(section: str, text: str) -> str | None:
    fields = CATALOG.get(section, {}).get("fields", {})
    key = label(text)
    for name, display in fields.items():
        if key in (name, label(display)):
            return name
    alias = FIELD_ALIASES.get(key)
    return alias if alias in fields else None


def parse_markdown(content: bytes, source: str) -> list[dict]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Use a UTF-8 Markdown or plain-text file") from exc
    if any(ord(c) < 32 and c not in "\r\n\t" for c in text):
        raise ValueError("Binary files are unsupported")
    rows = []
    section = "unassigned"
    heading_section = section
    depth = 0
    parts: dict[str, list[str]] = {}
    active = "value"

    def record(target, value, fields):
        if len(rows) >= 1000:
            raise ValueError("Use at most 1000 entries per file")
        if any(len(v) > 6000 for v in (value, *fields.values())):
            raise ValueError("A profile field exceeds 6000 characters. Split that entry and retry")
        rows.append(dict(section=target, value=value, fields=fields, source=source))

    def flush():
        nonlocal parts, active
        values = {k:"\n".join(lines).strip() for k, lines in parts.items()}
        values = {k:v for k,v in values.items() if v}
        value = values.pop("value", "")
        if value or values:
            target = section if section in CATALOG and value else "unassigned"
            if not value:
                value = "\n".join(f"{k}: {v}" for k,v in values.items())
                values = {}
            record(target, value, values)
        parts = {}
        active = "value"

    lines = text.replace("\r\n","\n").replace("\r","\n").split("\n")
    fence = ""
    item_indent = None
    for line in lines:
        # Exported values use indented literal blocks, including embedded headings and blank lines.
        if line.startswith("      ") and active in parts:
            parts[active].append(line[6:])
            continue
        stripped = line.strip()
        if fence:
            parts.setdefault(active, []).append(line)
            if re.fullmatch(re.escape(fence[0])+"{"+str(len(fence))+",}", stripped):
                fence = ""
            continue
        marker = re.match(r"^(`{3,}|~{3,})", stripped)
        if marker:
            fence = marker[1]
            parts.setdefault(active, []).append(line)
            continue
        if not stripped:
            continue
        if stripped.endswith(":") and label(stripped[:-1]) in SECTIONS and not field_name(section,stripped[:-1]):
            flush()
            section, depth = SECTIONS[label(stripped[:-1])], 2
            heading_section = section
            item_indent = None
            continue
        heading = re.fullmatch(r"(#{1,6})\s+(.+)", stripped)
        if heading:
            item_indent = None
            level, title = len(heading[1]), heading[2].strip()
            key = label(title)
            field = field_name(section, title)
            if level > depth and field and parts.get("value"):
                active = field
                parts.setdefault(active, [])
            elif level > depth and depth and section in CATALOG and CATALOG[section]["fields"] and (
                key not in SECTIONS or section in {"project","experience","repository","education","answer"}
            ):
                flush()
                parts["value"] = [title]
            else:
                flush()
                section, depth = SECTIONS.get(key, "unassigned"), level
                heading_section = section
                if section == "unassigned" and key not in {"professional profile","profile","my profile","profile.md"}:
                    parts["value"] = [title]
            continue

        bullet = re.match(r"^(?:[-*+]\s+|\d+[.)]\s+)(.*)$", stripped)
        body = bullet[1] if bullet else stripped
        raw_key, sep, value = body.partition(":")
        key = label(raw_key)
        value = value.removeprefix("**").strip() if raw_key.startswith("**") else value.strip()
        field = field_name(section, key)
        mapped = SECTIONS.get(key)
        if heading_section == "skill" and key == "languages":
            mapped = "programming"
        indent = len(line) - len(line.lstrip())
        new_list_item = bullet and item_indent is not None and indent <= item_indent
        if sep and section == "answer" and key.endswith("?") and value:
            flush()
            parts = {"value":[raw_key.strip()], "answer":[value]}
        elif sep and field:
            active = field
            parts.setdefault(active, [])
            if value:
                parts[active].append(value)
        elif sep and (key == "value" or (key in TITLE_ALIASES and section in CATALOG and CATALOG[section]["fields"])):
            flush()
            parts["value"] = [value] if value else []
            item_indent = indent if bullet else None
        elif sep and mapped in CATALOG:
            flush()
            section = mapped
            if key in {"languages","programming languages","frameworks","technical skills","skills","preferred locations"} and value:
                for member in filter(None, (part.strip() for part in value.split(","))):
                    record(section, member, {})
            else:
                parts["value"] = [value] if value else []
        elif sep and active == "value" and re.fullmatch(r"[\w -]{1,60}", key) and not value.startswith("//"):
            record("unassigned", body, {})
        elif active != "value" and not new_list_item:
            parts[active].append(stripped)
        elif bullet and section in CATALOG and CATALOG[section]["multiple"]:
            flush()
            parts["value"] = [body]
            item_indent = indent
        else:
            parts.setdefault("value", []).append(body)
    flush()
    return rows


def markdown_document(entries: list[Fact], *, template: bool = False) -> str:
    lines = ["# Professional profile", ""]
    for key, spec in CATALOG.items():
        records = [entry for entry in entries if entry.section == key]
        if not records and not template:
            continue
        lines += [f"## {spec['label']}", ""]
        if template:
            lines += ["- Value:", *(f"- {display}:" for display in spec["fields"].values()), ""]
        for entry in records:
            for field, value in [("Value", entry.value), *((spec["fields"][k],v) for k,v in entry.fields.items())]:
                lines.append(f"- {field}:")
                lines.extend("      "+part for part in value.split("\n"))
            lines.append("")
    return "\n".join(lines)+"\n"
