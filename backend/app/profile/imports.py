"""Read external material as plain text. Imports only produce review candidates."""
import asyncio
import json
import re
import subprocess
import tempfile
from pathlib import Path

import httpx
from fastapi import HTTPException

from app.profile.markdown import SECTIONS
from app.profile.normalization import (EMAIL, PHONE, URL, TECH_SECTIONS, contact_value, folded,
                                       invalid_fragment, pdf_text, phone_digits, skill_values)
from app.profile.schema import GithubInput

PDF_LIMIT = 5 * 1024 * 1024
HEADINGS = {
    **SECTIONS, "technical competencies": "skill", "professional background": "experience",
    "professional profile": "summary", "selected projects": "project", "academic background": "education",
}
LABELS = {key: section for key, section in HEADINGS.items()
          if section in {"name", "email", "phone", "website", "location", "availability", "duration"}}
LABELS.update({"phone": "phone", "email": "email", "e-mail": "email", "location": "location",
               "linkedin": "website", "github": "website", "mobile": "phone", "duration": "duration"})


def candidate(section: str, value: str, source: str, **fields: str) -> dict:
    return {"section":section, "value":value.strip()[:6000], "source":source,
            "fields":{k:v.strip()[:6000] for k,v in fields.items() if v and v.strip()}}


def pdf_candidates(data: bytes, label: str, *, reference=False) -> list[dict]:
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
        raise HTTPException(422, "Select a complete PDF document")
    with tempfile.TemporaryDirectory(prefix="jobagent-cv-") as directory:
        output = Path(directory) / "text"
        try:
            result = subprocess.run(
                ["prlimit", "--as=268435456", "--cpu=6", "--fsize=262144", "--",
                 "pdftotext", "-enc", "UTF-8", "-layout", "-", str(output)],
                input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                check=False,
            )
        except FileNotFoundError:
            raise HTTPException(503, "PDF extraction requires pdftotext and prlimit on this PC") from None
        except subprocess.TimeoutExpired:
            raise HTTPException(422, "PDF extraction timed out") from None
        if result.returncode or not output.exists():
            raise HTTPException(422, "The PDF is encrypted, damaged or exceeds extraction limits")
        lines = output.read_text(encoding="utf8", errors="replace").splitlines()
    rows = parse_pdf_lines(lines)
    if len(rows) > (400 if reference else 200):
        raise HTTPException(422, "CV exceeds the extraction limit")
    if not rows:
        raise HTTPException(422, "No selectable profile text found. Upload a text-based PDF")
    return [candidate(section, value, label, **fields) for section, value, fields in rows]


def parse_pdf_lines(lines: list[str]) -> list[tuple[str, str, dict]]:
    rows = []
    sections = {0: "unassigned"}
    summary = []
    summary_lane = None
    cutoff = None

    def flush_summary():
        if summary:
            rows.append(("summary", " ".join(summary), {}))
            summary.clear()

    for number, line in enumerate(lines):
        if len(line) > 6000:
            raise HTTPException(422, "CV exceeds the per-line character limit")
        # Poppler aligns columns with runs of spaces. Remember each column's heading.
        columns = list(re.finditer(r"\S(?:.*?\S)?(?= {4,}|$)", line.rstrip()))
        if len(columns) > 1 and cutoff is None:
            cutoff = columns[1].start() - 3
        if not columns:
            flush_summary()
        for column in columns:
            lane = int(cutoff is not None and column.start() >= cutoff)
            section = sections.get(lane, "unassigned")
            text = pdf_text(column[0]).strip("•▪◦│ ")
            if invalid_fragment(text, section):
                continue
            heading = HEADINGS.get(folded(text.rstrip(":")))
            if heading:
                flush_summary()
                sections[lane] = heading
                continue
            key, sep, value = text.partition(":")
            mapped = LABELS.get(folded(key)) if sep else None
            if mapped and value.strip():
                rows.append((mapped, contact_value(mapped, value.strip()), {}))
                continue
            contacts = []
            residual = text
            for name, pattern in (("email", EMAIL), ("website", URL), ("phone", PHONE)):
                if name == "phone" and number > 12 and section not in {"identity", "phone"}:
                    continue
                def capture(match):
                    raw = match[0]
                    if name == "phone" and not 8 <= len(phone_digits(raw)) <= 15:
                        return raw
                    contacts.append((name, contact_value(name, raw), {}))
                    return " "

                residual = pattern.sub(capture, residual)
            rows.extend(contacts)
            text = residual.strip(" |·•,;–-")
            if not text:
                continue
            if section == "summary":
                if summary_lane != lane:
                    flush_summary()
                summary_lane = lane
                summary.append(text)
            elif section in TECH_SECTIONS:
                group = HEADINGS.get(folded(key)) if sep else None
                if sep and group in TECH_SECTIONS:
                    section, text = group, value.strip()
                if not invalid_fragment(text, section):
                    rows.extend((section, member, {}) for member in skill_values(text))
            elif section == "language":
                for member in re.split(r"[,;|•]", text):
                    name, _, level = member.strip().partition(":")
                    if not level and (qualified := re.fullmatch(r"(.+?)\s*\(([^()]+)\)", name)):
                        name, level = qualified.groups()
                    if name.strip():
                        rows.append(("language", name.strip(), {"level": level.strip()} if level.strip() else {}))
            elif section in {"project", "education", "experience"}:
                title, divider, description = re.split(r"(\s[–—]\s|:\s)", text, maxsplit=1) if re.search(
                    r"\s[–—]\s|:\s", text) else (text, "", "")
                if section == "project" and divider and len(title.split()) <= 6:
                    rows.append((section, title, {"details": description}))
                else:
                    prose = len(text.split()) > 13 or text.endswith((".", "…"))
                    rows.append(("unassigned" if prose else section, text, {}))
            else:
                rows.append((section if section != "identity" else "unassigned", text, {}))
    flush_summary()
    return rows


OWNER = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?"
REPO = r"[A-Za-z0-9_.-]{1,100}"


async def github_candidates(spec: GithubInput, client: httpx.AsyncClient) -> list[dict]:
    target = spec.target.strip().removeprefix("https://github.com/").rstrip("/")
    if not re.fullmatch(rf"{OWNER}(/{REPO})?", target) or target.split("/")[-1] in {".",".."}:
        raise HTTPException(422, "Use a GitHub username, owner/repository or public github.com URL")

    async def get(path: str, *, readme: bool = False):
        accept = "application/vnd.github.raw+json" if readme else "application/vnd.github+json"
        async with client.stream("GET", "https://api.github.com" + path, headers={"Accept":accept}) as res:
            if res.status_code == 404 and readme:
                return ""
            if res.status_code in (403, 429):
                raise HTTPException(429, "GitHub limited this request. Try again later")
            if res.status_code == 404:
                raise HTTPException(404, "Public GitHub profile or repository was not found")
            if res.status_code != 200:
                raise HTTPException(502, "GitHub could not complete this request")
            buf = bytearray()
            async for piece in res.aiter_bytes(chunk_size=8192):
                buf.extend(piece)
                if readme and len(buf) >= 8192:
                    break
                if len(buf) > 256 * 1024:
                    raise HTTPException(422, "GitHub response exceeds the import limit")
            if readme:
                return buf.decode("utf8", errors="replace")[:6000]
            return json.loads(buf)

    try:
        async with asyncio.timeout(30):
            rows = []
            url = "https://github.com/" + target
            if "/" in target:
                repos = [await get("/repos/" + target)]
            else:
                profile = await get("/users/" + target)
                for section, key in [("name","name"), ("summary","bio"), ("location","location"), ("email","email")]:
                    if profile.get(key):
                        rows.append(candidate(section, profile[key], url))
                rows.append(candidate("website", url, url))
                repos = await get(f"/users/{target}/repos?sort=updated&type=owner&per_page=3")
            for repo in repos:
                name = repo["full_name"]
                if not re.fullmatch(rf"{OWNER}/{REPO}", name) or name.split("/")[1] in {".",".."}:
                    raise ValueError("invalid repository")
                path = "/repos/" + name
                languages = await get(path + "/languages")
                excerpt = await get(path + "/readme", readme=True)
                tools = list(repo.get("topics") or [])
                for tech in ["React", "FastAPI", "Django", "Flask", "Vue", "Spring", "Docker", "PostgreSQL", "Tailwind"]:
                    if re.search(rf"\b{tech}\b", excerpt, re.I):
                        tools.append(tech)
                source = "https://github.com/" + name
                rows.append(candidate("repository", name, source, url=source, description=repo.get("description"),
                                      languages=", ".join(languages), technologies=", ".join(dict.fromkeys(tools)),
                                      readme=excerpt))
            return rows
    except (TimeoutError, httpx.HTTPError):
        raise HTTPException(502, "GitHub is unreachable. Try again later") from None
    except (ValueError, TypeError, KeyError, AttributeError):
        raise HTTPException(502, "GitHub returned unexpected metadata") from None
