"""Conservative canonical identity and non-destructive historical duplicate review."""

import re
from urllib.parse import urlsplit

from sqlalchemy import or_, select

from app.discovery.models import DuplicateReview, Job
from app.discovery.rules import canonical_url, fold, moroccan_city_aliases

GENERIC_TITLE = {
    "stage", "pfe", "stagiaire", "stagiaires", "de", "des", "an", "the", "intern", "internship",
    "interns", "en", "h", "f", "m", "x", "junior", "programme", "program", "morocco", "maroc",
}
SUFFIXES = {"maroc", "morocco", "inc", "corp", "ltd", "sarl", "sa", "limited"}
TRUSTED_SOURCES = {
    "inetum", "alten", "devoteam", "sqli", "coface", "scalian", "trigo", "talan",
    "digitalvirgo", "wavestone", "forvismazars", "nuitee", "scaleway", "theodo",
}


def employer_name(value):
    words = re.findall(r"[a-z0-9]+", fold(value))
    while len(words) > 1 and words[-1] in SUFFIXES:
        words.pop()
    return " ".join(words)


def comparable_title(value):
    return set(re.findall(r"[\w+#]+", fold(value))) - GENERIC_TITLE


def same_city(first, second):
    return bool(first and second and (fold(first) == fold(second) or fold(second) in moroccan_city_aliases(first)))


def canonical_employer(url):
    if not url:
        return None
    host = urlsplit(url).hostname or ""
    if host == "jobs.smartrecruiters.com":
        match = re.match(r"^/([^/]+)/(\d{12,})(?:[-/]|$)", urlsplit(url).path)
        if match:
            return f"https://{host}/{match[1].casefold()}/{match[2]}"
    return canonical_url(url)


def suggestions(db, job):
    reviews = {}
    for row in db.scalars(select(DuplicateReview).where(or_(DuplicateReview.first_id == job.id,
                                                             DuplicateReview.second_id == job.id))):
        reviews[row.second_id if row.first_id == job.id else row.first_id] = row.same_opportunity
    terms, company = comparable_title(job.title), employer_name(job.company)
    filters = []
    if company and len(terms) >= 2:
        filters.append(Job.company.icontains(company.split()[0], autoescape=True) & (Job.source != job.source))
    if job.employer_canonical:
        filters.append(Job.employer_canonical == job.employer_canonical)
    if job.requisition:
        filters.append(Job.requisition == job.requisition)
    if reviews:
        filters.append(Job.id.in_(reviews))
    if not filters:
        return []
    choices = []
    for other in db.scalars(select(Job).where(Job.id != job.id, or_(*filters)).order_by(Job.id.desc()).limit(150)):
        status = reviews.get(other.id)
        same_employer = bool(company and employer_name(other.company) == company)
        # Two distinct hard identifiers outweigh a title or excerpt match.
        different_reference = job.requisition and other.requisition and job.requisition != other.requisition
        same_url = bool(job.employer_canonical and job.employer_canonical == other.employer_canonical)
        same_reference = bool(same_employer and job.requisition and job.requisition == other.requisition)
        similar = same_employer and same_city(job.location, other.location) and terms == comparable_title(other.title)
        within_window = not (job.published and other.published and abs((job.published - other.published).days) > 45)
        if status is None and not (same_url or same_reference or similar and within_window and not different_reference):
            continue
        reason = ("Same employer link" if same_url else "Employer and requisition match" if same_reference
                  else "Employer, title and location match")
        choices.append({"id":other.id, "title":other.title, "source":other.source, "location":other.location,
                        "reason":reason, "status": "confirmed" if status is True else "separate" if status is False else "possible"})
    return choices[:10]
