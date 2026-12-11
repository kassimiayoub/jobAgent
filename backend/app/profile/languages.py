"""Conservative reclassification for technical names in spoken languages."""

import re

PROGRAMMING = {
    name.casefold(): name
    for name in ("C", "C++", "C#", "JavaScript", "TypeScript", "Python", "Java", "SQL",
                 "Ruby", "Rust", "PHP", "Swift", "Kotlin", "Bash", "PowerShell")
}
PROGRAMMING["golang"] = "Go"
AMBIGUOUS = {"go", "r", "d", "basic", "scratch", "assembly"}


def programming_name(value):
    return PROGRAMMING.get(value.strip().casefold())


def needs_language_review(value):
    parts = re.split(r"[,;|/\n(]|\s*[:–—]\s*|\s+(?:and|et)\s+", value)
    return any(programming_name(part) or part.strip().casefold() in AMBIGUOUS for part in parts)
