"""Read external material as plain text. Imports only produce review candidates."""
import asyncio
import json
import re
import subprocess
import tempfile
from pathlib import Path

import httpx
from fastapi import HTTPException

from app.profile.schema import GithubInput

PDF_LIMIT = 5 * 1024 * 1024
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
HEADINGS = {
    "education":"education", "formation":"education", "experience":"experience",
    "expérience professionnelle":"experience", "work experience":"experience",
    "professional experience":"experience", "skills":"skill", "technical skills":"skill",
    "compétences":"skill", "frameworks":"framework", "programming languages":"programming",
    "projects":"project", "projets":"project", "certifications":"certification",
    "languages":"language", "langues":"language", "summary":"summary", "profil":"summary",
}
LABELS = {"name":"name", "nom":"name", "full name":"name", "phone":"phone", "téléphone":"phone",
          "email":"email", "location":"location", "availability":"availability", "duration":"duration"}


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
    if reference:
        lines = [part for line in lines for part in re.split(r"\s{3,}", line.strip())]
    rows = []
    section = "unassigned"
    for line in lines:
        line = line.strip()
        if not line:
            continue
        heading = HEADINGS.get(line.casefold().rstrip(":"))
        if reference and not heading:
            heading = {"technical competencies": "skill", "compétences techniques": "skill",
                       "professional background": "experience", "professional profile": "summary",
                       "spoken languages": "language", "langues parlées": "language",
                       "selected projects": "project", "academic background": "education",
                       "projets académiques": "project"}.get(line.casefold().rstrip(":"))
        if heading:
            section = heading
            continue
        key, separator, rest = line.partition(":")
        field = LABELS.get(key.casefold())
        if field and separator and rest.strip():
            rows.append(candidate(field, rest, label))
        elif EMAIL.fullmatch(line):
            rows.append(candidate("email", line, label))
        else:
            rows.append(candidate(section, line, label))
        if len(rows) > (400 if reference else 200) or len(line) > 6000:
            raise HTTPException(422, "CV exceeds the extraction or per-line character limit")
    if not rows:
        raise HTTPException(422, "No selectable text found. Upload a text-based PDF")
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
