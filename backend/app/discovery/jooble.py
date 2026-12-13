"""Bounded Morocco REST worker and owner-only credential installation."""

import getpass
import http.client
import json
import os
import re
import sys
import tempfile
import warnings
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup

from app.workspace import data_path, read_private, workspace_lock

HOST = "ma.jooble.org"
SOURCE = "jooble"
KEY_FILE = "jooble.key"
KEY_FORMAT = re.compile(r"[A-Za-z0-9_-]{6,160}")
REQUEST_LIMIT = 100
RUN_LIMIT = 8
PAGE_LIMIT = 3
PAGE_SIZE = 20
MAX_BODY = 1024 * 1024
REDACTED_URL = f"https://{HOST}/api/[redacted]"


def daily_budget():
    try:
        return max(1, min(REQUEST_LIMIT, int(os.getenv("JOBAGENT_JOOBLE_DAILY_BUDGET", "60"))))
    except ValueError:
        return 60


def quota_window(now):
    day = datetime.fromtimestamp(now, UTC).date()
    reset = datetime.combine(day + timedelta(days=1), datetime.min.time(), UTC).timestamp()
    return day, reset


def credential(workspace):
    try:
        key = read_private(workspace / KEY_FILE, 200).strip()
    except FileNotFoundError:
        return None, "Install the Jooble Morocco key from your local terminal."
    except (OSError, ValueError):
        return None, "Jooble credential must be an owner-only regular file."
    return (key, None) if KEY_FORMAT.fullmatch(key) else (None, "Jooble credential has an invalid format.")


def text_field(value, key, limit):
    if not isinstance(value, str):
        return ""
    # Provider text is untrusted and could echo the credential anywhere in a response.
    return "".join(ch for ch in value[:MAX_BODY].replace(key, "[redacted]") if ch.isprintable() or ch == "\n")[:limit]


def listing_link(value):
    if not isinstance(value, str) or len(value) > 2048 or any(
        ord(ch) < 33 or ord(ch) == 127 or ch.isspace() or ch == "\\" for ch in value
    ):
        return None
    try:
        parts = urlsplit(value)
        if (parts.scheme == "https" and parts.hostname in {HOST, "jooble.org", "www.jooble.org"}
                and not parts.username and not parts.password and parts.port in {None, 443}
                and parts.path.startswith(("/desc/", "/jdp/"))):
            return value
    except ValueError:
        pass
    return None


def parse_response(body, key, page):
    if not isinstance(body, dict) or not isinstance(body.get("jobs"), list):
        raise ValueError("Malformed search response")
    jobs, count = body["jobs"], body.get("totalCount")
    if type(count) is not int or count < 0 or len(jobs) > 50:
        raise ValueError("Malformed search results")
    rows = []
    missing = restricted = 0
    for job in jobs:
        origin = text_field(job.get("source"), key, 150) if isinstance(job, dict) else ""
        if re.search(r"\b(?:linkedin|indeed)\b", origin, flags=re.I):
            restricted += 1
            continue
        link = listing_link(job.get("link")) if isinstance(job, dict) else None
        # Reject links with unexpected destinations and never follow provider links.
        if not link or key in unquote(link):
            missing += 1
            continue
        raw = text_field(job.get("snippet"), key, 10000)
        snippet = text_field(BeautifulSoup(raw, "html.parser").get_text(" ", strip=True), key, 10000)
        updated = None
        value = job.get("updated")
        if isinstance(value, str) and len(value) <= 50:
            try:
                timestamp = datetime.fromisoformat(value)
                if timestamp.tzinfo is not None:
                    updated = timestamp.astimezone(UTC).isoformat()
            except ValueError:
                pass
        external_id = str(job.get("id"))
        rows.append({
            "id": external_id if re.fullmatch(r"[0-9]{1,20}", external_id) and key not in external_id else None,
            "title": text_field(job.get("title"), key, 300),
            "company": text_field(job.get("company"), key, 200),
            "location": text_field(job.get("location"), key, 200),
            "job_type": text_field(job.get("type"), key, 100),
            "plain": snippet, "description": raw,
            "job_url": link, "jooble_url": link,
            "jooble_origin": origin,
            "jooble_updated": updated, "description_is_snippet": True,
        })
    result = {"rows": rows}
    if missing:
        result["unavailable_details"] = missing
    if restricted:
        result["restricted_origin"] = restricted
    if count > (page - 1) * PAGE_SIZE + len(jobs):
        if jobs and page < PAGE_LIMIT:
            result["next_offset"] = page
        else:
            result["limited"] = True
    return result


def retry_after(header, now):
    try:
        return max(0, int(header)) if header.isdecimal() else max(0, int(parsedate_to_datetime(header).timestamp() - now))
    except (ValueError, TypeError, OverflowError):
        return 0


def request_page(workspace, keyword, location, offset, connect=http.client.HTTPSConnection, now=None):
    key, issue = credential(workspace)
    if issue:
        return {"error": issue}
    if not 0 <= offset < PAGE_LIMIT:
        return {"error": "Jooble page is outside the bounded search."}
    page = offset + 1
    connection = None
    try:
        connection = connect(HOST, timeout=8)
        connection.set_debuglevel(0)
        payload = json.dumps({"keywords": keyword, "location": location, "page": page, "ResultOnPage": PAGE_SIZE})
        connection.request("POST", f"/api/{key}", payload, {"Content-Type": "application/json", "Accept": "application/json"})
        response = connection.getresponse()
        if response.status == 429:
            now = datetime.now(UTC).timestamp() if now is None else now
            _, reset = quota_window(now)
            delay = max(reset - now, min(86400, retry_after(response.getheader("Retry-After", ""), now)))
            return {"error": "Jooble reported its request limit.", "cooldown": delay, "rate_limited": True}
        if response.status in {401, 403, 404}:
            return {"error": "Jooble rejected the Morocco credential or endpoint access.", "cooldown": 300}
        if response.status != 200:
            return {"error": f"Jooble request failed (HTTP {int(response.status)})."}
        content = response.read(MAX_BODY + 1)
        if len(content) > MAX_BODY:
            return {"error": "Jooble returned a response above the local size limit."}
        return parse_response(json.loads(content), key, page)
    except (OSError, http.client.HTTPException, ValueError, TypeError, OverflowError):
        # Never return transport exception text or headers from a credential-bearing request.
        return {"error": f"Jooble request timed out, failed or returned invalid data ({REDACTED_URL})."}
    finally:
        if connection is not None:
            connection.close()


def install():
    if not sys.stdin.isatty():
        raise SystemExit("Run this command in your own interactive terminal.")
    print("Install only if your Jooble grant covers this private application, local retention and analysis, and any private notifications you enable.")
    if input("Type YES after checking your grant: ").strip() != "YES":
        raise SystemExit("Credential installation cancelled.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            key = getpass.getpass("Jooble Morocco API key (hidden): ").strip()
        except (getpass.GetPassWarning, EOFError):
            raise SystemExit("A terminal with hidden input is required.") from None
    if not KEY_FORMAT.fullmatch(key):
        raise SystemExit("Invalid Jooble key format.")
    workspace = data_path()
    try:
        with workspace_lock(workspace):
            with tempfile.NamedTemporaryFile(mode="w", dir=workspace, delete=False) as handle:
                temporary = Path(handle.name)
                try:
                    handle.write(key + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                    temporary.replace(workspace / KEY_FILE)
                finally:
                    temporary.unlink(missing_ok=True)
    except (OSError, RuntimeError):
        raise SystemExit("Could not install the credential. Check the private workspace and stop the backend first.") from None
    print("Jooble Morocco key installed in the owner-only workspace.")


def main():
    if sys.argv[1:] == ["install"]:
        install()
        return
    try:
        request = json.load(sys.stdin)
        response = request_page(data_path(), request["config"]["keyword"], request["config"]["location"], request["offset"])
    except Exception:
        response = {"error": f"Jooble worker failed ({REDACTED_URL})."}
    json.dump(response, sys.stdout)


if __name__ == "__main__":
    main()
