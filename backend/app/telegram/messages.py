"""Bounded event summaries. Never include profile fields, email bodies or document text."""

import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import String, cast, exists, func, literal, or_, select

from app.applications.models import Application
from app.calendar.models import Interview
from app.database import Activity
from app.discovery.jooble import SOURCE as JOOBLE, listing_link
from app.discovery.models import DuplicateReview, Job
from app.discovery.rules import freshness, safe_url
from app.gmail.models import Mailbox, Message
from app.gmail.classify import BROADCAST, broadcast_category
from app.matching.rules import VERSION
from app.telegram.models import Delivery

LOCAL = "http://127.0.0.1:" + ("8000" if os.getenv("JOBAGENT_PRODUCTION") == "1" else "5173")
CATEGORY_BY_PREFIX = {
    "digest": "daily_summary", "job": "jobs", "match": "high_match", "prepared": "packages", "approval": "packages",
    "recruiter": "recruiters", "invitation": "invitations", "reminder": "reminders",
    "error": "errors", "ai": "errors", "gmail": "errors",
}
CATEGORIES = {
    "jobs": "Relevant new internships",
    "daily_summary": "Daily newly published internship summary",
    "high_match": "High-match internships",
    "packages": "Prepared and awaiting-approval packages",
    "recruiters": "Recruiter responses",
    "invitations": "Interview invitations and technical test messages",
    "reminders": "Interview and test deadline reminders",
    "errors": "Important agent errors",
}


def clean(value, limit=100):
    normalized = " ".join(value.split())
    printable = "".join(char for char in normalized if char.isprintable())
    # Company and role text is untrusted. Keep it plain and remove inline links.
    return " ".join(part for part in printable.split() if "://" not in part)[:limit]


def opportunity(job):
    values = [clean(job.company), clean(job.title, 140), clean(job.location), ("Jooble Morocco" if job.source == JOOBLE else clean(job.source))]
    if (job.analysis_version == VERSION and not job.analysis_stale_reason
            and not job.description_is_snippet and job.match_score is not None):
        values.append(f"Match {job.match_score}/100")
    return " · ".join(filter(None, values))


def public_application(job):
    if job.employer_url and safe_url(job.employer_url):
        parts = urlsplit(job.employer_url)
        if (parts.hostname or "").endswith(".myworkdayjobs.com"):
            return "Employer posting: " + urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    if job.source == JOOBLE:
        link = listing_link(job.jooble_url)
        return "Jooble listing: " + link if link else ""
    if job.source in {"manual", "linkedin-manual", "indeed-manual", "hellowork"} or not safe_url(job.url):
        return ""
    parts = urlsplit(job.url)
    if parts.hostname not in {"jobs.smartrecruiters.com", "jobs.lever.co", "boards.greenhouse.io", "job-boards.greenhouse.io"}:
        return ""
    return "Application: " + urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def analysis_hint(job):
    analysis = job.analysis if job.analysis_version == VERSION and not job.analysis_stale_reason else {}
    if not analysis:
        if job.description_is_snippet:
            return "Insufficient evidence · provider excerpt only · eligibility unconfirmed"
        if not job.has_description:
            return "Insufficient evidence · description unavailable · eligibility unconfirmed"
        return "Potential opportunity · analysis pending or needs refresh"
    matches = len(analysis.get("matching", []))
    gaps = len(analysis.get("required_gaps", []))
    posted = set(analysis.get("required_skills", []))
    review = [clean(label, 60) for label in analysis.get("required_gaps", []) if label in posted][:3]
    counts = f"{matches} matching verified skills · {gaps} mandatory skills to check"
    prefix = "Provider excerpt only · " if job.description_is_snippet else ""
    return (prefix + counts + (" · Review posting requirements: " + ", ".join(review) if review else "")
            + " · " + clean(analysis.get("eligibility", "Eligibility needs confirmation")))


def job_notification(label, job):
    publication = f"Published: {job.published}" if job.published else "Publication date unknown"
    return "\n".join(filter(None, (label, opportunity(job), publication, analysis_hint(job),
                                    public_application(job), f"Review: {LOCAL}/jobs/{job.id}")))


def interview_when(row):
    item = row.details
    time = datetime.fromtimestamp(row.starts, ZoneInfo(item["timezone"]))
    if item.get("all_day"):
        return time.strftime("%Y-%m-%d") + " · All day"
    return time.strftime("%Y-%m-%d %H:%M") + f" {item['timezone']}"


def taken(owner, key):
    return exists().where(Delivery.owner == owner, Delivery.key == key)


def opportunity_delivery(db, owner, job, prefix, selected):
    aliases = {job.id}
    frontier = aliases.copy()
    while frontier and len(aliases) < 100:
        connected = set()
        for row in db.scalars(select(DuplicateReview).where(DuplicateReview.same_opportunity,
                             or_(DuplicateReview.first_id.in_(frontier), DuplicateReview.second_id.in_(frontier))).limit(100)):
            connected.update((row.first_id, row.second_id))
        frontier = connected - aliases
        aliases.update(frontier)
    keys = {f"{prefix}:{key}" for key in aliases}
    if keys.intersection(selected) or db.scalar(select(Delivery.key).where(Delivery.owner == owner, Delivery.key.in_(keys)).limit(1)):
        return False
    selected.update(keys)
    return True


def reminder_events(db, cfg, now):
    result = []
    if "reminders" in cfg.notifications:
        key = literal("reminder:") + cast(Interview.id, String) + literal(":") + cast(Interview.starts, String)
        plans = db.scalars(select(Interview).where(
            Interview.state.in_(["synced", "draft", "external", "pending"]),
            Interview.starts.between(now, now + 24 * 3600), ~taken(cfg.owner, key),
        ).order_by(Interview.starts).limit(12))
        for row in plans:
            item = row.details
            label = "Technical test deadline" if item["kind"] == "technical_test" else "Upcoming interview"
            if row.state in ("draft", "pending"):
                label += " (local plan)"
            when = interview_when(row)
            context = " · ".join(filter(None, (clean(item["company"]), clean(item["position"]))))
            result.append((f"reminder:{row.id}:{row.starts}", f"{label}\n{context}\n{when}\nReview: {LOCAL}/interviews"))

    return result


def notification_events(db, cfg, cursor, now, gmail_owner, match_error, scope=None):
    if scope == "reminders":
        return reminder_events(db, cfg, now)
    settings = set(cfg.notifications)
    scans = dict(cursor.scans)
    result = []

    selected = set()
    jobs = db.scalars(select(Job).where(Job.id > scans["jobs"]).order_by(Job.id).limit(35))
    for job in jobs:
        scans["jobs"] = job.id
        if ("jobs" in settings and job.priority > 0 and job.state != "dismissed" and not job.unavailable
                and freshness(job.published) != "stale" and opportunity_delivery(db, cfg.owner, job, "job", selected)):
            incomplete = job.description_is_snippet or not job.has_description
            label = ("Potential opportunity · incomplete listing" if incomplete and job.source == JOOBLE else
                     "New relevant internship · potential opportunity" if job.priority >= 4 else "Potential internship")
            result.append((f"job:{job.id}", job_notification(label, job)))

    if "high_match" in settings:
        key = literal("match:") + cast(Job.id, String)
        jobs = db.scalars(select(Job).where(
            Job.priority >= 4, Job.state != "dismissed", ~Job.unavailable, ~Job.description_is_snippet, Job.match_score >= cfg.minimum_score,
            Job.analysis_version == VERSION, Job.analysis_stale_reason.is_(None), func.coalesce(func.json_array_length(Job.analysis["required_gaps"]), 0) == 0,
            ~taken(cfg.owner, key),
        ).order_by(Job.last_seen.desc(), Job.id).limit(12))
        for job in jobs:
            if freshness(job.published) != "stale" and opportunity_delivery(db, cfg.owner, job, "match", selected):
                result.append((f"match:{job.id}", job_notification("High-match internship · strong evidence", job)))

    if "daily_summary" in settings:
        local = datetime.fromtimestamp(now, ZoneInfo("Africa/Casablanca"))
        day = local.date() - timedelta(days=1)
        key = f"digest:{day.isoformat()}"
        if not db.scalar(select(taken(cfg.owner, key))):
            filters = (Job.published == day, Job.priority > 0, ~Job.unavailable, Job.state != "dismissed")
            relevant, strong = db.execute(select(
                func.count(Job.id), func.count(Job.id).filter(~Job.description_is_snippet, Job.match_score >= cfg.minimum_score, Job.analysis_version == VERSION, Job.analysis_stale_reason.is_(None),
                                          func.coalesce(func.json_array_length(Job.analysis["required_gaps"]), 0) == 0),
            ).where(*filters)).one()
            if relevant:
                shortlist = db.scalars(select(Job).where(*filters).order_by(
                    func.matches_location("Morocco", Job.location).desc(),
                    Job.match_score.desc(), Job.priority.desc(), Job.id,
                ).limit(3))
                lines = [f"Internships published {day.isoformat()}",
                         f"{relevant} relevant listings · {strong} strong matches"]
                for job in shortlist:
                    lines.append(opportunity(job))
                    lines.append(public_application(job) or f"Review locally: {LOCAL}/jobs/{job.id}")
                lines.append(f"All results: {LOCAL}/discovery")
                result.append((key, "\n".join(lines)))

    if "packages" in settings:
        for status, prefix, label in (
            ("preparing", "prepared", "Application package needs review"),
            ("awaiting_approval", "approval", "Application awaiting approval"),
        ):
            key = literal(prefix + ":") + cast(Application.id, String)
            query = select(Application, Job).join(Job, Job.id == Application.job_id).where(
                Application.status == status, ~taken(cfg.owner, key),
            ).order_by(Application.id).limit(15)
            if status == "preparing":
                query = query.where(Application.cv_id.is_not(None))
            for app, job in db.execute(query):
                result.append((f"{prefix}:{app.id}", f"{label}\n{opportunity(job)}\nReview on your JobAgent desktop: {LOCAL}/applications/{app.id}"))

    messages = db.execute(
        select(Message, Job)
        .outerjoin(Application, Application.id == Message.application_id)
        .outerjoin(Job, Job.id == Application.job_id)
        .where(Message.id > scans["mail"]).order_by(Message.id).limit(35)
    )
    for message, job in messages:
        scans["mail"] = message.id
        if not gmail_owner or message.account != gmail_owner:
            continue
        if (message.category in BROADCAST or broadcast_category(message.sender, message.subject, message.excerpt, {})):
            continue
        if message.category in ("interview", "technical_test"):
            if "invitations" not in settings:
                continue
            label = "Review interview invitation" if message.category == "interview" else "Review technical test details"
            path, prefix = "/interviews", "invitation"
        elif "recruiters" in settings and message.category not in {"unrelated", "uncertain", "confirmation", "job_alert", "newsletter"}:
            label, path, prefix = "Recruiter response", "/inbox", "recruiter"
        else:
            continue
        context = opportunity(job) if job else "Application association needs review"
        result.append((f"{prefix}:{message.id}", f"{label}\n{context}\nReview locally: {LOCAL}{path}"))

    activity = db.scalars(select(Activity).where(Activity.id > scans["activity"]).order_by(Activity.id).limit(35))
    for item in activity:
        scans["activity"] = item.id
        if "errors" not in settings:
            continue
        if item.message in {"Discovery search failed", "Discovery search interrupted", "Agent workflow failed"}:
            result.append((f"error:{item.id}", f"{item.message}\nCheck the activity log: {LOCAL}/activity"))
        elif item.message.startswith("Discovery source ") and item.message.endswith(" failed"):
            source = item.message.removeprefix("Discovery source ").removesuffix(" failed")
            result.append((f"error:{source}:{now // 86400}", f"A discovery source failed. Check {LOCAL}/activity"))
    if "errors" in settings and match_error:
        result.append((f"ai:{now // 86400}", f"Local AI analysis reported an error. Check {LOCAL}/agent"))
    if "errors" in settings and gmail_owner:
        mailbox = db.get(Mailbox, gmail_owner)
        if mailbox and mailbox.error:
            result.append((f"gmail:{now // 86400}", f"Gmail synchronization reported an error. Check {LOCAL}/inbox"))
    if scope is None:
        result.extend(reminder_events(db, cfg, now))
    cursor.scans = scans
    return result


HELP = "JobAgent commands\n/status — connection and workload\n/jobs — recent internships\n/applications — application pipeline\n/interviews — upcoming agenda\n/help — command list"


def command_reply(db, command, now):
    if command in ("/start", "/help"):
        return HELP
    if command == "/status":
        total = db.scalar(select(func.count(Job.id)))
        queue = db.scalar(select(func.count(Application.id)).where(Application.status == "awaiting_approval"))
        return f"JobAgent is running.\n{total} stored internships · {queue} applications awaiting approval.\nOpen locally: {LOCAL}"
    if command == "/jobs":
        rows = db.scalars(select(Job).where(Job.priority > 0, Job.state != "dismissed").order_by(Job.id.desc()).limit(4))
        lines = [f"{opportunity(row)}\n{LOCAL}/jobs/{row.id}" for row in rows]
        return "\n\n".join(lines) or f"No relevant jobs yet. {LOCAL}/discovery"
    if command == "/applications":
        rows = db.execute(select(Application, Job).join(Job, Job.id == Application.job_id).order_by(Application.id.desc()).limit(4))
        lines = [f"{opportunity(job)} · {app.status.replace('_', ' ')}\n{LOCAL}/applications/{app.id}" for app, job in rows]
        return "\n\n".join(lines) or f"No applications yet. {LOCAL}/applications"
    if command == "/interviews":
        rows = db.scalars(select(Interview).where(Interview.starts >= now, Interview.state != "cancelled").order_by(Interview.starts).limit(4))
        lines = [f"{interview_when(row)} · {clean(row.details['position'])}" for row in rows]
        return "\n".join([*lines, f"Open the local agenda: {LOCAL}/interviews"])
    return "Unknown command. Use /help."
