"""Extract scheduling evidence without guessing dates, timezones or decisions."""

import base64
import re
from html.parser import HTMLParser
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.discovery.rules import fold, safe_url
from app.matching.rules import NAMED_DATE

DATE = re.compile(r"\b20\d{2}-\d\d-\d\d\b|\b\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?\b")
CLOCK = re.compile(r"\b(?:[01]?\d|2[0-3])[:h][0-5]\d(?:\s*[ap]m)?\b|\b(?:0?[1-9]|1[0-2])\s*[ap]m\b", re.I)
LINK = re.compile(r"https://[^\s<>\"']+", re.I)


class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag == "a":
            href = dict(attrs).get("href", "")
            if href and href.startswith("https://"):
                self.parts.append(href)

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def body_text(payload):
    pending = [payload]
    result = []
    for _ in range(24):
        if not pending:
            break
        part = pending.pop(0)
        pending.extend(part.get("parts", [])[:24])
        data = part.get("body", {}).get("data", "")
        kind = part.get("mimeType")
        if kind not in {"text/plain", "text/html"} or part.get("filename") or len(data) > 100_000:
            continue
        if data:
            decoded = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode(errors="replace")
            if kind == "text/html":
                markup = PlainHTML()
                markup.feed(decoded)
                decoded = " ".join(markup.parts)
            result.append(decoded)
    return " ".join(result)[:14000]


def evidence(text):
    # Remove links before scanning numeric fragments for scheduling information.
    links = [url for match in LINK.finditer(text) if (url := safe_url(match[0].rstrip(".,;)]")))]
    text = LINK.sub(" ", text)
    normalized = fold(text)
    date_values = list(dict.fromkeys(m[0] for pattern in (DATE, NAMED_DATE) for m in pattern.finditer(normalized)))[:12]
    utc_offset = re.compile(r"\b(?:UTC|GMT)(?:\s*[+-]\s*\d{1,2}(?::[0-5]\d)?(?![\d:]))?", re.I)
    times = list(dict.fromkeys(m[0] for m in CLOCK.finditer(utc_offset.sub("", text))))[:12]
    offsets = utc_offset.findall(text)
    zones = []
    for item in re.findall(r"\b[A-Za-z_]+/[A-Za-z_]+(?:/[A-Za-z_]+)?\b", text):
        try:
            ZoneInfo(item)
        except (ZoneInfoNotFoundError, ValueError):
            continue
        zones.append(item)
    zones = list(dict.fromkeys(zones + [item.strip() for item in offsets]))
    proposed = re.search(r"\b(propos\w*|disponib\w*|availability|available|choose|option|would .* work)\b", normalized)
    confirmed = re.search(r"\b(confirm\w*|scheduled|planifie\w*)\b", normalized)
    warnings = []
    if len(date_values) != 1 or len(times) != 1 or any(re.match(r"^\d{1,2}[/.-]", date) for date in date_values):
        warnings.append("Verify the date and time in the original message.")
    if not zones:
        warnings.append("The message does not give an explicit timezone.")
    elif len(zones) > 1:
        warnings.append("More than one timezone or offset appears in the message.")
    return {
        "dates": date_values, "times": times, "timezones": zones,
        "indication": "proposed" if proposed else "appears confirmed" if confirmed and not warnings else "uncertain",
        "warnings": warnings,
        "links": list(dict.fromkeys(links))[:10],
    }
