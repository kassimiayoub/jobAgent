import hashlib
import os
import re
import unicodedata
from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, PrivateAttr, field_validator
from app.profile.store import verified_entries

KEYWORDS = [
    "Stage PFE",
    "Stage informatique",
    "Stage développement logiciel",
    "Stage développeur backend",
    "Stage développeur full stack",
    "Software Engineer Intern",
    "Backend Developer Intern",
    "Full Stack Developer Intern",
    "DevOps Intern",
    "Software Development Internship",
    "Stage développement frontend",
    "Frontend Development Internship",
    "Stage programmation système C++",
    "Systems Programming Internship",
    "Stage DevOps Cloud",
    "Cloud Engineering Internship",
    "Stage bases de données",
    "Database Development Internship",
    "Stage développement applications IA",
    "AI Application Development Internship",
]
SMART_TENANTS = {
    "inetum": "Inetum2", "alten": "ALTEN", "devoteam": "Devoteam", "sqli": "SQLI1",
    "coface": "Coface", "scalian": "Scalian", "trigo": "trigo", "talan": "Talan",
    "digitalvirgo": "DigitalVirgo", "wavestone": "Wavestone1",
}
LEVER_BOARDS = {"scaleway": ("Scaleway", None), "theodo": ("Theodo", "Casablanca")}
FIXED_FEEDS = {"nuitee", "arbeitnow", *LEVER_BOARDS}

SOURCES = {
    "inetum": "Inetum · SmartRecruiters",
    "alten": "ALTEN · SmartRecruiters",
    "nuitee": "Nuitée · Greenhouse",
    "scaleway": "Scaleway · Lever",
    "devoteam": "Devoteam · SmartRecruiters",
    "sqli": "SQLI · SmartRecruiters",
    "coface": "Coface · SmartRecruiters",
    "scalian": "Scalian · SmartRecruiters",
    "trigo": "TRIGO · SmartRecruiters",
    "talan": "Talan · SmartRecruiters",
    "digitalvirgo": "Digital Virgo · SmartRecruiters",
    "wavestone": "Wavestone · SmartRecruiters",
    "theodo": "Theodo Maroc · Lever",
    "screeningpass": "Screeningpass · France",
    "arbeitnow": "Arbeitnow · Europe",
    "hellowork": "HelloWork · licensed JobSpy access",
}


def allowed():
    return [
        s
        for s in SOURCES
        if s != "hellowork" or os.getenv("JOBAGENT_HELLOWORK_LICENSED") == "1"
    ]


def default_age():
    try:
        return max(0, min(365, int(os.getenv("JOBAGENT_DISCOVERY_DAYS", "30"))))
    except ValueError:
        return 30


Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=150)]


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keyword: Short = "Stage PFE"
    location: Short = "France"
    keywords: list[Short] | None = Field(None, min_length=1, max_length=10)
    locations: list[Short] | None = Field(None, min_length=1, max_length=8)
    kind: Literal["internship", "pfe", "apprenticeship"] = "internship"
    days: int = Field(default_factory=default_age, ge=0, le=365)
    months: int = Field(0, ge=0, le=36)
    skill: Short = ""
    limit: int = Field(20, ge=1, le=100)
    _page_offset: int = PrivateAttr(default=0)
    sources: list[str] = Field(
        default_factory=lambda: ["devoteam"], min_length=1, max_length=len(SOURCES)
    )

    @field_validator("keywords", "locations")
    @classmethod
    def distinct(cls, values):
        if values is None:
            return None
        result = {}
        for value in values:
            if not value:
                raise ValueError("Search values must contain text")
            result.setdefault(fold(value), value)
        return list(result.values())

    def combinations(self):
        return [
            (source, keyword, place)
            for place in self.locations or [self.location]
            for keyword in self.keywords or [self.keyword]
            for source in self.sources
        ]

    @field_validator("sources")
    @classmethod
    def permitted(cls, v):
        if len(set(v)) != len(v) or not set(v) <= set(allowed()):
            raise ValueError("Select distinct permitted sources")
        return v


def fold(value):
    return " ".join(
        "".join(
            c
            for c in unicodedata.normalize("NFKD", str(value or "").casefold())
            if not unicodedata.combining(c)
        ).split()
    )


def preferences(db):
    records = verified_entries(db)

    def values(keys):
        return list(
            dict.fromkeys(
                r.value for r in records if r.section in keys and len(r.value) <= 150
            )
        )

    skills = values({"skill", "programming", "framework"})
    locations = destination_list(r.value for r in records if r.section == "destination")
    prefs = fold(" ".join(values({"preference"})))
    keyword = next((k for k in KEYWORDS if fold(k) in prefs), None)
    if not keyword:
        keyword = next(
            (
                k
                for tag, k in [
                    ("pfe", KEYWORDS[0]),
                    ("backend", KEYWORDS[3]),
                    ("full stack", KEYWORDS[4]),
                    ("devops", KEYWORDS[8]),
                ]
                if tag in prefs
            ),
            KEYWORDS[0],
        )
    durations = " ".join(values({"duration"}))
    match = re.fullmatch(r"\s*(\d{1,2})\s*(?:mois|months?)\s*", durations, re.I)
    # Only generate role/technology search terms, never send a profile paragraph.
    evidence = fold(" ".join(skills) + " " + prefs)
    roles = [
        (
            "backend|fastapi|django|spring",
            "Stage développeur backend",
            "Backend Developer Intern",
        ),
        (
            "react|vue|angular|full.stack",
            "Stage développeur full stack",
            "Full Stack Developer Intern",
        ),
        ("devops|kubernetes|terraform", "Stage DevOps", "DevOps Intern"),
        ("data science|machine learning", "Stage data science", "Data Science Intern"),
    ]
    pair = next(
        ((fr, en) for pattern, fr, en in roles if re.search(pattern, evidence)),
        ("Stage développement logiciel", "Software Engineer Intern"),
    )
    terms = list(dict.fromkeys([keyword, *pair, "Stage PFE informatique", "Software Engineering Internship"]))
    places = locations or ["Morocco", "France", "Remote"]
    places = sorted(places, key=lambda place: next((i for i, region in enumerate(("Morocco", "France", "Remote"))
                                                  if location_matches(region, place)), 3))
    config = Config(
        keywords=terms,
        locations=places[:8],
        sources=["scalian", "trigo", "inetum", "alten", "devoteam", "nuitee", "sqli", "coface", "scaleway"],
        keyword=keyword,
        location=places[0],
        months=min(36, int(match[1])) if match else 0,
    )
    return (
        config,
        skills,
        places,
    )


def safe_url(value):
    if not isinstance(value, str):
        return None
    try:
        u = urlsplit(value)
        if (
            u.scheme not in {"https", "http"}
            or not u.hostname
            or u.username is not None
            or u.password is not None
            or any(
                ord(c) < 32 or ord(c) == 127 or c.isspace() or c == "\\" for c in value
            )
        ):
            return None
        _ = u.port
        return value
    except ValueError:
        return None


def word(term, text):
    return re.search(r"(?<!\w)" + re.escape(fold(term)) + r"(?!\w)", text) is not None


COUNTRIES = {
    "Morocco": {"maroc", "morocco", "ma"},
    "France": {"france", "fr"},
}
CITIES = {
    "Morocco": "casablanca rabat marrakech tanger tangier agadir fes oujda meknes kenitra tetouan sale".split(),
    "France": "paris lyon lille bordeaux toulouse nantes marseille rennes grenoble montpellier nice strasbourg".split(),
}
REMOTE = {"remote", "teletravail", "a distance", "full remote", "100% remote"}


def destination_list(values):
    places = {}
    for value in values:
        groups = re.split(r"[;/|\n]+|\s+(?:et|and|ou|or)\s+", value, flags=re.I)
        for item in (part for group in groups for part in split_location_group(group)):
            item = item.strip(" -•")
            key = fold(item)
            if not key or len(item) > 150:
                continue
            country = next((name for name, aliases in COUNTRIES.items() if key in aliases), None)
            label = country or ("Remote" if key in REMOTE else item)
            places.setdefault(fold(label), label)
    return list(places.values())


def split_location_group(group):
    parts = [part.strip() for part in group.split(",")]
    if len(parts) == 2 and any(
        fold(parts[0]) in cities and fold(parts[1]) in COUNTRIES[country]
        for country, cities in CITIES.items()
    ):
        return [parts[0]]
    return parts


def location_matches(preference, location, remote=False):
    place, actual = fold(preference), fold(location)
    if place in REMOTE:
        return remote or actual in REMOTE or any(word(label, actual) for label in ("full remote", "fully remote", "100% remote"))
    parts = set(re.split(r"[,()/]", actual))
    for country, aliases in COUNTRIES.items():
        if place in aliases:
            countries = {part.strip() for part in parts}
            if countries & aliases:
                return True
            if countries & set.union(*(v for k, v in COUNTRIES.items() if k != country)):
                return False
            return any(word(city, actual) for city in CITIES[country])
    return bool(place and word(place, actual))


SOFTWARE = re.compile(
    r"\b(?:software|logiciels?|backend|back.end|frontend|front.end|full.stack|devops|"
    r"developpeu(?:r|se)s?|developpement (?:web|informatique|logiciel|d.applications?)|"
    r"web (?:developer|development|engineering)|programming|programmation|genie logiciel|"
    r"cybersecurite|cybersecurity|data (?:engineer|science)|machine learning|"
    r"intelligence artificielle|(?:ai|ia) (?:application|engineer)|cloud (?:engineer|engineering)|"
    r"bases? de donnees|databases?|database development|ingenierie informatique|informatique|servicenow)\b"
    r"|(?<![\w+])c\+\+(?![\w+])"
)
NON_SOFTWARE = re.compile(
    r"\b(?:comptab\w*|accounting|accountant|paie|payroll|audit financier|"
    r"controle de gestion|finance|ressources humaines|human resources|rh|recrutement|talent acquisition|agent de caserne|"
    r"business development|marketing|communication|juridique|sales|customer care|pmo)\b"
)
DUTIES = re.compile(
    r"\b(?:develop(?:per|ing|pement)?|implement(?:er|ing)?|concevoir|programmer|build|design|"
    r"maintain|ecrire|creer)\b.{0,65}\b(?:apis?|applications?|logiciels?|software|"
    r"fonctionnalite[s]?|web|code|pipeline[s]?)\b"
)


def relevance_priority(title, description):
    """Positive values are software role evidence. Zero needs review, minus one is off-topic."""
    role = fold(title)
    if NON_SOFTWARE.search(role) and not SOFTWARE.search(role):
        return -1
    if SOFTWARE.search(role):
        return 4 + 2 * bool(re.search(r"\bpfe\b|fin d.etudes|final.year", role + " " + fold(description)))
    text = fold(description)
    # For a generic title, look for work performed by the intern instead of technology branding.
    if DUTIES.search(text):
        return 2
    return 0


def freshness(published):
    if published is None:
        return "unknown"
    days = default_age()
    return "stale" if days and published < datetime.now(UTC).date() - timedelta(days=days) else "recent"


def normalize(row, config, skills, *, rejections=None):
    def reject(reason):
        if rejections is not None:
            rejections[reason] = rejections.get(reason, 0) + 1
        return None

    title, company, location = [
        " ".join(str(row.get(k) or "").split())
        for k in ("title", "company", "location")
    ]
    url = safe_url(row.get("job_url_direct")) or safe_url(row.get("job_url"))
    if not location and row.get("is_remote"):
        location = "Remote"
    if not title or not company or not url:
        return reject("missing_fields")
    desc = row.get("plain") or ""
    corpus = fold(title + " " + desc)
    role = fold(title + " " + str(row.get("job_type") or ""))
    internship = bool(
        re.search(r"\b(stage|stagiaire|intern|internship|praktikum|pfe)\b", role)
    )
    pfe = bool(re.search(r"\bpfe\b|fin d.etudes|final.year", corpus))
    apprentice = bool(re.search(r"apprenti|apprentice|alternance", role))
    if not {"internship": internship or pfe, "pfe": pfe, "apprenticeship": apprentice}[
        config.kind
    ]:
        return reject("contract")
    if config.location and not location_matches(config.location, location, bool(row.get("is_remote"))):
        return reject("location" if location else "unknown_location")
    try:
        posted = date.fromisoformat(str(row.get("date_posted"))[:10])
    except ValueError:
        posted = None
    if config.days and (
        not posted or posted < datetime.now(UTC).date() - timedelta(days=config.days)
    ):
        return reject("stale" if posted else "unknown_date")
    if config.months and not (
        row.get("min_months", 0) <= config.months <= row.get("max_months", -1)
        or re.search(rf"\b{config.months}\s*(mois|months?)\b", corpus)
    ):
        return reject("duration")
    priority = relevance_priority(title, desc)
    if priority < 0:
        return reject("irrelevant_role")
    tokens = [
        t
        for t in re.findall(r"[\w+#]+", fold(config.keyword))
        if t not in {"stage", "stagiaire", "intern", "internship", "de", "en", "and", "et", "in"}
    ]
    generic = set(tokens) <= {"pfe", "informatique", "software", "engineering"}
    if tokens and not (generic and priority > 0) and not any(word(t, corpus) for t in tokens):
        return reject("keyword")
    if config.skill and not word(config.skill, corpus):
        return reject("skill")
    from app.matching.rules import skill_key, technologies

    terms = technologies(title + "\n" + desc, skills)
    matches = [skill for skill in skills if skill_key(skill) in terms]
    canon = canonical_url(url)
    identity = hashlib.sha256(
        "\x1f".join(map(fold, (title, company, location))).encode()
    ).hexdigest()
    return dict(
        title=title,
        company=company,
        location=location,
        published=posted,
        url=url,
        canonical_url=canon,
        external_id=row.get("id"),
        listing_url=safe_url(row.get("job_url")) or url,
        identity=identity,
        description=desc,
        original_description=row.get("description") or "",
        priority=priority,
        skills=matches,
    )


def canonical_url(url):
    split = urlsplit(url)
    return urlunsplit(
        (
            split.scheme,
            split.netloc.lower(),
            split.path.rstrip("/"),
            urlencode(
                sorted(
                    (k, v)
                    for k, v in parse_qsl(split.query, keep_blank_values=True)
                    if not k.startswith("utm_")
                )
            ),
            "",
        )
    )
