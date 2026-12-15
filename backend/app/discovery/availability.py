"""Availability evidence is independent of provider observations and publication."""

import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_

from app.discovery.models import Job
from app.discovery.rules import default_age, fold

CLOSED = re.compile(
    r"(?:this (?:job|position|posting) is no longer accepting applications|"
    r"applications (?:for this (?:job|position) )?(?:are now |are )?closed|"
    r"this (?:job|position|posting) (?:has been filled|is no longer available)|"
    r"cette offre n.est plus disponible|les candidatures (?:sont closes|sont cloturees)|"
    r"cette offre n.accepte plus (?:de )?candidatures|offre (?:cloturee|pourvue)|"
    r"this vacancy is closed|this job is closed)"
)
OPEN_EVIDENCE_DAYS = 14
AGGREGATOR_REVIEW_DAYS = 45


def explicit_closure(description):
    # Require a standalone status notice. A quotation inside prose is not a status.
    return any(CLOSED.fullmatch(fold(line).strip(".!: •-–—"))
               for line in re.split(r"[\n.!]+", description[:30000]))


def cutoff(days, now):
    return now.replace(tzinfo=None) - timedelta(days=days)


def availability(job, now=None):
    now = now or datetime.now(UTC)
    if job.unavailable:
        return "closed"
    if job.availability_verified_at and job.availability_verified_at >= cutoff(OPEN_EVIDENCE_DAYS, now):
        return "open"
    age = default_age()
    if (job.availability_verified_at
            or age and job.published and job.published < cutoff(age, now).date()
            or job.description_is_snippet and job.jooble_updated
            and job.jooble_updated < cutoff(AGGREGATOR_REVIEW_DAYS, now)):
        return "potentially_stale"
    return "unverified"


def active_opportunities(now=None):
    """SQL counterpart for bounded recommendation queries."""
    now = now or datetime.now(UTC)
    age = default_age()
    reviewable = Job.availability_verified_at.is_(None) & or_(
        ~Job.description_is_snippet, Job.jooble_updated.is_(None),
        Job.jooble_updated >= cutoff(AGGREGATOR_REVIEW_DAYS, now),
    )
    if age:
        reviewable &= or_(Job.published.is_(None), Job.published >= cutoff(age, now).date())
    return (Job.priority > 0, Job.state != "dismissed", ~Job.unavailable, or_(
        Job.availability_verified_at >= cutoff(OPEN_EVIDENCE_DAYS, now), reviewable,
    ))


def record_evidence(job, *, closed, source, observed=None):
    job.unavailable = closed
    job.availability_source = source
    job.availability_verified_at = observed or datetime.now(UTC).replace(tzinfo=None)
