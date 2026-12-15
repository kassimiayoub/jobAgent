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
    "Stage logiciel embarqué",
    "Embedded Software Internship",
    "Stage agents IA et automatisation",
    "AI Agents and Automation Internship",
    "Infrastructure Engineering Internship",
    "Stage PFE informatique",
    "Stage systèmes embarqués",
    "Stage intelligence artificielle",
    "Stage automatisation informatique",
]
SMART_TENANTS = {
    "inetum": "Inetum2", "alten": "ALTEN", "devoteam": "Devoteam", "sqli": "SQLI1",
    "coface": "Coface", "scalian": "Scalian", "trigo": "trigo", "talan": "Talan",
    "digitalvirgo": "DigitalVirgo", "wavestone": "Wavestone1", "forvismazars": "MAZARS",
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
    "forvismazars": "Forvis Mazars · SmartRecruiters",
    "jooble": "Jooble Morocco · official REST API",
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
    _workspace: str | None = PrivateAttr(default=None)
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
        places = self.locations or [self.location]
        terms = self.keywords or [self.keyword]
        # One national Jooble query covers the explicitly selected Moroccan cities.
        national = next((place for place in places if fold(place) in COUNTRIES["Morocco"]), None)
        return [
            (source, keyword, place)
            for place in places
            for keyword in terms
            for source in self.sources
            if source != "jooble" or (place == national if national else location_matches("Morocco", place))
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
    "Morocco": "casablanca rabat marrakech tanger tangier agadir fes oujda meknes kenitra tetouan sale mohammedia bouskoura safi settat el-jadida nador berrechid temara beni-mellal".split(),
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
    r"data engineer|machine learning|"
    r"intelligence artificielle|(?:ai|ia) (?:application|engineer)|cloud (?:engineer|engineering)|"
    r"bases? de donnees|databases?|database development|ingenierie informatique|informatique|"
    r"embedded(?: software| systems?)?|logiciel embarque|systemes embarques?|(?:ai|ia) agents?|agents? (?:ia|intelligents?)|infrastructure engineering)\b"
    r"|(?<![\w+])c\+\+(?![\w+])"
)
NON_SOFTWARE = re.compile(
    r"\b(?:comptab\w*|accounting|accountant|paie|payroll|audit\w* financier\w*|"
    r"controle (?:de gestion|interne)|internal control|risk management|finance|fiscal\w*|tax(?:ation)?|"
    r"ressources humaines|human resources|rh|recrutement|talent acquisition|charge\w? de formation|"
    r"agent de caserne|business development|marketing|communication|juridique|legal|droit|"
    r"administrati(?:f|ve|ves|fs|on)|administrative management|sales|commercial\w*|customer care|pmo|"
    r"achats?|procurement|supply chain|logistique|logistics|genie (?:industriel|des procedes|mecanique)|"
    r"industrial engineering|mechanical engineering|automotive engineering)\b"
)
# These titles describe a technical setting without establishing software work.
RELATED = re.compile(r"\b(?:audit (?:it|si)|conseil technologique|sap|it infrastructure|infrastructure it|"
                     r"transformation digitale|telecom\w*|cio advisory data|data analyst|"
                     r"automation|automatisation|cloud|quality assurance|assurance qualite|cybersecurite|cybersecurity|data science|servicenow|informatique industrielle)\b")
SOFTWARE_EXTRA = re.compile(
    r"\b(?:software (?:testing|quality|verification|validation)|test(?:s|eur|euse)? (?:de )?logiciel\w*|"
    r"qa (?:automation|engineer)|data engineering|systemes d.information developpement|"
    r"developpement (?:et )?applicatif|administration (?:de|des) bases? de donnees|"
    r"ingenieur(?:e)? (?:logiciel|devops)|automatisation informatique|"
    r"(?:ai|ia) (?:agents?|engineer|quality)|(?:reseaux|telecoms?) (?:software|informatique))\b"
)
DUTIES = re.compile(
    r"\b(?:develop(?:per|ing|pement)?|implement(?:er|ing)?|concevoir|programmer|build|design|"
    r"maintain|ecrire|creer|coder|write|integrat\w*|deploy\w*|deployer|verif\w*|tester|validate)\b"
    r".{0,95}\b(?:apis?|applications? (?:web|logicielles?|internes?)|logiciels?|software|"
    r"fonctionnalite[s]?|web|code|pipelines?|firmware|microservices?|scripts?|fpga|rtl|vhdl|"
    r"bases? de donnees|sql|tests? (?:automatises?|unitaires?)|automated tests?)\b"
)
# Provider snippets may mention what the employer does rather than what the intern will do.
COMPANY_CLAIM = re.compile(r"\b(?:we (?:design|develop|build)|nous (?:concevons|developpons)|"
                           r"(?:leader|specialis\w*) (?:dans|in)|partner ecosystem)\b")
INTERN = re.compile(r"\b(?:stages?|stagiaires?|interns?|internship|praktikum|pfe|final.year internship)\b")
APPRENTICE = re.compile(r"\b(?:apprenti\w*|apprentice\w*|alternance)\b")
PFE = re.compile(r"\bpfe\b|fin d.etudes|final.year internship")
OTHER_CONTRACT = re.compile(r"\b(?:junior|senior|permanent|cdi|cdd|full.time|temps (?:plein|complet))\b")


TRANSITION = re.compile(r"\b(?:audit (?:it|si|informatique)|it audit|cybersecurity audit|"
                        r"sap (?:functional|fonctionnel)|(?:functional|fonctionnel)\w* .*sap|"
                        r"cio advisory|gouvernance it|it governance|erp consulting)\b")
TITLE_METADATA = re.compile(r"\s*[·|]\s*")
UNKNOWN_EMPLOYER = re.compile(r"(?:unknown|inconnu[e]?|not specified|non renseigne|confidential|"
                              r"confidentiel|n/a|none|null|company|the company|us|nous|our company|entreprise|employer|employeur|-+)")
NAMED_EMPLOYER = re.compile(
    r"(?:^|[.!?]\s+|\n)(?:About|À propos de|A propos de)\s+"
    r"([\w][\w &.'’-]{1,75}?)(?=\s*[\n:]|\s+is\b|\s+est\b)", re.I
)


def normalized_employer(company, title, description):
    """Discard category/contract labels. Extract only explicitly attributed names."""
    raw = " ".join(company.split())[:200] if isinstance(company, str) else ""
    folded = fold(raw)
    if (raw and not UNKNOWN_EMPLOYER.fullmatch(folded) and fold(title) != folded
            and not INTERN.search(folded) and not TITLE_METADATA.search(raw)
            and folded not in {"software engineering", "information technology", "human resources", "engineering"}
            and not re.match(r"(?i)^(?:https?://|www\.)", raw)
            and any(c.isalpha() for c in raw)):
        return raw, "source_field"
    names = {match[1].strip() for match in NAMED_EMPLOYER.finditer(description[:30000])
             if not UNKNOWN_EMPLOYER.fullmatch(fold(match[1]))}
    if len(names) == 1:
        return names.pop(), "source_description"
    return "", None


def relevance_priority(title, description):
    """Rank direct software work, related work and adjacent career paths separately."""
    role = fold(title)
    if OTHER_CONTRACT.search(role) and not (INTERN.search(role) or APPRENTICE.search(role) or PFE.search(role)):
        return -2
    off_topic = bool(NON_SOFTWARE.search(role))
    transition = bool(TRANSITION.search(role))
    role_for_technical = re.sub(r"\binformatique\b|\bdeveloppeu(?:r|se)s? commercial\w*\b", "", role)
    technical = bool(SOFTWARE.search(role_for_technical) or SOFTWARE_EXTRA.search(role_for_technical))
    excerpts = (fold(line) for line in re.split(r"[\n;]|(?<=[.!?])\s+", description[:30000]))
    duties = any(DUTIES.search(line) and not COMPANY_CLAIM.search(line) for line in excerpts)
    if duties or technical and not re.search(r"\bfacebook|marketing|commercial|sales\b", role):
        return 6 if PFE.search(role) else 4
    if off_topic:
        return -1
    if transition:
        return 1
    if RELATED.search(role) or re.search(r"\b(?:systemes embarques|embedded systems|informatique industrielle)\b", role):
        return 2
    return 0


def relevance_label(priority):
    return ("relevant" if priority >= 4 else "potential" if priority >= 2 else
            "transition" if priority == 1 else "uncertain" if priority == 0 else
            "not_internship" if priority == -2 else "irrelevant")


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
    jooble = bool(row.get("jooble_url"))
    if not title or not url:
        return reject("missing_fields")
    desc = row.get("plain") or ""
    original_company = row.get("company")
    original_company = original_company[:200] if isinstance(original_company, str) else None
    company, company_source = normalized_employer(original_company, title, desc)
    corpus = fold(title + " " + desc)
    role = fold(title + " " + str(row.get("job_type") or ""))
    internship = bool(INTERN.search(role))
    pfe = bool(PFE.search(role) or (internship and PFE.search(corpus)))
    apprentice = bool(APPRENTICE.search(role))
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
    if posted and posted > datetime.now(UTC).date():
        posted = None
    priority = relevance_priority(title, desc)
    if priority < 0:
        return reject("contract" if priority == -2 else "irrelevant_role")
    if jooble and priority == 0 and config.days:
        return reject("insufficient_relevance")
    if config.days and (posted is None and not jooble
                        or posted is not None and posted < datetime.now(UTC).date() - timedelta(days=config.days)):
        return reject("stale" if posted else "unknown_date")
    if config.months:
        if jooble:
            from app.matching.rules import months
            period = months(corpus)
            if period and not period[0] <= config.months <= period[1]:
                return reject("duration")
        elif not (row.get("min_months", 0) <= config.months <= row.get("max_months", -1)
                  or re.search(rf"\b{config.months}\s*(mois|months?)\b", corpus)):
            return reject("duration")
    tokens = [
        t
        for t in re.findall(r"[\w+#]+", fold(config.keyword))
        if t not in {"stage", "stagiaire", "intern", "internship", "de", "en", "and", "et", "in", "pfe", "developer", "developpeur", "developpement", "engineer"}
    ]
    generic = set(tokens) <= {"pfe", "informatique", "software", "engineering"}
    if jooble and priority == 0 and (not tokens or generic) and not config.days:
        # Generic Jooble PFE results without software evidence are a review case, not a search match.
        return reject("insufficient_relevance")
    if tokens and not (generic and priority > 0) and not any(word(t, corpus) for t in tokens):
        return reject("keyword")
    if config.skill and not word(config.skill, corpus):
        return reject("skill")
    from app.matching.rules import skill_key, technologies

    terms = technologies(title + "\n" + desc, skills)
    matches = [skill for skill in skills if skill_key(skill) in terms]
    canon = canonical_url(url)
    identity = job_identity(title, company, location)
    provenance = {}
    if jooble:
        updated = datetime.fromisoformat(row["jooble_updated"]) if row.get("jooble_updated") else None
        provenance = {
            "jooble_url": row["jooble_url"], "jooble_origin": row.get("jooble_origin") or None,
            "jooble_updated": updated.replace(tzinfo=None) if updated else None,
            "jooble_updated_local": bool(updated and updated.tzinfo is None),
            "description_is_snippet": True,
        }
    return dict(
        **provenance,
        title=title,
        company=company,
        original_company=original_company,
        company_source=company_source,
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


def job_identity(title, company, location):
    return hashlib.sha256("\x1f".join(map(fold, (title, company, location))).encode()).hexdigest()


def moroccan_city_aliases(location):
    city, _, country = fold(location).partition(",")
    if city not in CITIES["Morocco"] or (country and country.strip() not in COUNTRIES["Morocco"]):
        return ()
    return (city, *(f"{city}, {country}" for country in sorted(COUNTRIES["Morocco"])))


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
