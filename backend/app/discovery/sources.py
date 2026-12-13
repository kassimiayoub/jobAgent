"""Short-lived JobSpy worker. A process handles one source, then releases pandas and NumPy."""

import html
import json
import sys
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from uuid import UUID

import httpx
from bs4 import BeautifulSoup
from jobspy.hellowork import HelloWork
from jobspy.model import JobPost, JobType, Location, Scraper, ScraperInput
from app.discovery.rules import LEVER_BOARDS, SMART_TENANTS, Config, allowed


class SourceError(Exception):
    def __init__(self, message, cooldown=60, rate_limited=False, status=None):
        super().__init__(message)
        self.cooldown = cooldown
        self.rate_limited = rate_limited
        self.status = status


class PublicBoard(Scraper):
    def __init__(self, client, config):
        super().__init__()
        self.client = client
        self.config = config
        self.next_offset = None
        self.unavailable_details = 0
        self.limited = False

    def read(self, url, params=None, html=False):
        with self.client.stream("GET", url, params=params) as response:
            if response.status_code != 200:
                delay = response.headers.get("retry-after", "")
                try:
                    wait = (
                        int(delay)
                        if delay.isdecimal()
                        else int(parsedate_to_datetime(delay).timestamp() - time.time())
                    )
                except (TypeError, ValueError, OverflowError):
                    wait = 3600 if response.status_code in (401, 403, 429) else 60
                raise SourceError(
                    f"HTTP {response.status_code}: "
                    + {
                        429: "provider rate limit",
                        401: "authentication required",
                        403: "access denied",
                        404: "board or listing unavailable",
                    }.get(response.status_code, "provider request failed"),
                    max(60, wait),
                    response.status_code == 429,
                    response.status_code,
                )
            body = bytearray()
            for chunk in response.iter_bytes(16384):
                body.extend(chunk)
                if len(body) > 4 * 1024 * 1024:
                    raise SourceError("Response exceeded the local size limit")
            return bytes(body) if html else json.loads(body)


class DatedInternship(JobPost):
    min_months: int | None = None
    max_months: int | None = None


class Screeningpass(PublicBoard):
    def scrape(self, scraper_input):
        cfg = self.config
        base = "https://www.screeningpass.ai/api/v1/agent/jobs/"
        params = {
            "query": cfg.keyword,
            "contract_type": "apprenticeship"
            if cfg.kind == "apprenticeship"
            else "internship",
            "limit": min(10, scraper_input.results_wanted),
            "countries": "FR",
            "sort": "recent",
        }
        if cfg.location.casefold() in {"remote", "télétravail"}:
            params["remote"] = "remote"
        elif cfg.location:
            params["location"] = cfg.location
        if cfg.kind == "pfe":
            params["internship_kind"] = "final_year"
        if cfg.months:
            params["duration_includes_months"] = cfg.months
        jobs = []
        summaries = self.read(base, params)["jobs"]
        self.limited = cfg.limit > 10 and len(summaries) >= 10
        for summary in summaries[:min(cfg.limit, 10)]:
            time.sleep(1)
            r = self.read(base + str(UUID(summary["id"])) + "/")
            jobs.append(
                DatedInternship(
                    title=r["title"],
                    company=r["company"],
                    id=r["id"],
                    job_url=r["url"],
                    description=r.get("description") or r.get("description_summary"),
                    job_type=[JobType.INTERNSHIP]
                    if cfg.kind != "apprenticeship"
                    else [JobType.OTHER],
                    location=Location(city=r["location"], country="France"),
                    date_posted=(r.get("published_at") or "")[:10] or None,
                    is_remote=r.get("remote_mode") == "remote",
                    listing_type=r["contract_type"],
                    min_months=r.get("contract_duration_min_months"),
                    max_months=r.get("contract_duration_max_months"),
                )
            )
        return jobs


class SmartPosting(JobPost):
    plain_description: str


class SmartRecruiters(PublicBoard):
    """Public employer Posting API. Fetch the original description using the posting ID."""

    def __init__(self, client, config, tenant):
        super().__init__(client, config)
        self.tenant = tenant

    def scrape(self, scraper_input):
        cfg = self.config
        base = f"https://api.smartrecruiters.com/v1/companies/{self.tenant}/postings"
        offset = cfg._page_offset
        size = min(20, max(5, cfg.limit))
        params = {"q": cfg.keyword, "limit": size, "offset": offset}
        countries = {"france": "fr", "morocco": "ma", "maroc": "ma"}
        if cfg.location.casefold() in countries:
            params["country"] = countries[cfg.location.casefold()]
        elif cfg.location and cfg.location.casefold() not in {"remote", "télétravail"}:
            params["city"] = cfg.location
        payload = self.read(base, params)
        summaries = payload["content"][:size]
        ending = offset + len(summaries)
        total = payload.get("totalFound")
        if summaries and (ending < total if isinstance(total, int) else len(summaries) == size):
            self.next_offset = ending
        jobs = []
        seen = set()
        for summary in summaries:
            key = str(summary["id"])
            if key in seen:
                continue
            seen.add(key)
            if not key.isdecimal():
                raise SourceError("Unexpected posting identifier")
            time.sleep(1)
            try:
                r = self.read(base + "/" + key)
            except SourceError as exc:
                if exc.status != 404:
                    raise
                self.unavailable_details += 1
                continue
            loc = r.get("location") or {}
            country = loc.get("country", "")
            labels = {"companyDescription": "About the company", "qualifications": "Qualifications",
                      "additionalInformation": "Additional information"}
            sections = [(labels.get(section, ""), str(block.get("text") or ""))
                        for section, block in r["jobAd"]["sections"].items() if isinstance(block, dict)]
            jobs.append(
                SmartPosting(
                    plain_description="\n".join(
                        (label + ":\n" if label else "") + BeautifulSoup(block, "html.parser").get_text("\n", strip=True)
                        for label, block in sections if block
                    ),
                    title=r["name"],
                    company=r["company"]["name"],
                    id=key,
                    job_url=r.get("postingUrl") or r["applyUrl"],
                    job_url_direct=r.get("applyUrl"),
                    location=Location(
                        city=loc.get("city"),
                        country={"fr": "France", "ma": "Morocco"}.get(
                            country.lower(), country
                        ),
                    ),
                    listing_type=(r.get("typeOfEmployment") or {}).get("label"),
                    description="\n".join(block for _, block in sections),
                    date_posted=r["releasedDate"][:10],
                    is_remote=loc.get("remote", False),
                )
            )
        return jobs



class Nuitee(PublicBoard):
    def scrape(self, scraper_input):
        rows = self.read(
            "https://boards-api.greenhouse.io/v1/boards/nuitee/jobs",
            {"content": "true"},
        )["jobs"]
        return [
            JobPost(
                id=str(r["id"]),
                title=r["title"],
                company="Nuitée",
                job_url=r["absolute_url"],
                description=html.unescape(r.get("content") or ""),
                location=Location(city=r["location"]["name"]),
                date_posted=(r.get("first_published") or "")[:10] or None,
                is_remote="remote" in r["location"]["name"].lower(),
            )
            for r in rows
        ]


class Lever(PublicBoard):
    def __init__(self, client, config, tenant):
        super().__init__(client, config)
        self.tenant = tenant

    def scrape(self, scraper_input):
        company, location = LEVER_BOARDS[self.tenant]
        offset = self.config._page_offset
        size = 50
        params = {"mode": "json", "limit": size, "skip": offset}
        if location:
            params["location"] = location
        rows = self.read(f"https://api.lever.co/v0/postings/{self.tenant}", params)[:size]
        if len(rows) == size:
            self.next_offset = offset + len(rows)
        jobs = []
        for r in rows:
            categories = r.get("categories") or {}
            description = "\n".join(
                filter(
                    None,
                    [
                        r.get("description"),
                        *(b.get("content") for b in r.get("lists", [])),
                        r.get("additional"),
                    ],
                )
            )
            jobs.append(
                JobPost(
                    id=r["id"],
                    title=r["text"],
                    company=company,
                    job_url=r["hostedUrl"],
                    job_url_direct=r.get("applyUrl"),
                    location=Location(
                        city=categories.get("location"), country=r.get("country")
                    ),
                    description=description,
                    listing_type=categories.get("commitment"),
                    is_remote=r.get("workplaceType") == "remote",
                    date_posted=datetime.fromtimestamp(
                        r["createdAt"] / 1000, UTC
                    ).date()
                    if r.get("createdAt")
                    else None,
                )
            )
        return jobs


class Arbeitnow(PublicBoard):
    def scrape(self, scraper_input):
        # This public feed has no keyword query. Filter one page locally.
        jobs = []
        for r in self.read("https://www.arbeitnow.com/api/job-board-api", {"page": 1})[
            "data"
        ][:100]:
            jobs.append(
                JobPost(
                    id=r["slug"],
                    title=r["title"],
                    company=r["company_name"],
                    job_url=r["url"],
                    location=Location(city=r["location"]),
                    description=r["description"],
                    date_posted=datetime.fromtimestamp(r["created_at"], UTC).date(),
                    is_remote=r["remote"],
                    listing_type=" ".join(r.get("job_types") or []),
                )
            )
        return jobs


class LicensedHelloWork(PublicBoard):
    def scrape(self, scraper_input):
        # Use upstream's query and card parser with a fixed, non-rotating HTTP transport.
        adapter = HelloWork()
        adapter.scraper_input = scraper_input
        page = self.read(adapter.search_url, adapter._search_params(), html=True)
        soup = BeautifulSoup(page, "html.parser")
        cards = soup.select("li[data-id-storage-target=item]")
        if not cards and not soup.select_one("input[type=number][max]"):
            raise SourceError(
                "No recognizable listings page; access or page structure may have changed"
            )
        self.limited = scraper_input.results_wanted > 10 and len(cards) > 10
        return [
            job
            for card in cards[: min(10, scraper_input.results_wanted)]
            if (job := adapter._process_job(card))
        ]


def fetch_page(source, cfg, client):
    if source not in allowed():
        raise SourceError("Source is unavailable")
    if source in SMART_TENANTS:
        board = SmartRecruiters(client, cfg, SMART_TENANTS[source])
    elif source in LEVER_BOARDS:
        board = Lever(client, cfg, source)
    else:
        board = {
            "nuitee": Nuitee,
            "screeningpass": Screeningpass,
            "arbeitnow": Arbeitnow,
            "hellowork": LicensedHelloWork,
        }[source](client, cfg)
    inputs = ScraperInput(
        search_term=cfg.keyword,
        location=cfg.location,
        results_wanted=cfg.limit,
        hours_old=cfg.days * 24 or None,
        job_type="internship" if cfg.kind != "apprenticeship" else None,
    )
    result = []
    for job in board.scrape(inputs):
        row = job.model_dump(mode="json")
        row["job_type"] = " ".join(filter(None, [row["job_type"], row["listing_type"]]))
        if isinstance(job, SmartPosting):
            row["plain"] = row.pop("plain_description")
        else:
            row["plain"] = BeautifulSoup(row["description"] or "", "html.parser").get_text("\n", strip=True)
        if isinstance(job, DatedInternship):
            low, high = job.min_months, job.max_months
            row.update(min_months=low or high or 0, max_months=high or low or -1)
        result.append(row)
    response = {"rows": result}
    if board.next_offset is not None:
        response["next_offset"] = board.next_offset
    if board.unavailable_details:
        response["unavailable_details"] = board.unavailable_details
    if board.limited:
        response["limited"] = True
    return response


def fetch(source, cfg, client):
    return fetch_page(source, cfg, client)["rows"]


def main():
    try:
        request = json.load(sys.stdin)
        with httpx.Client(
            timeout=10,
            trust_env=False,
            headers={"User-Agent": "JobAgent/0.3 personal internship discovery"},
        ) as client:
            config = Config(**request["config"])
            config._page_offset = request.get("offset", 0)
            response = fetch_page(request["source"], config, client)
    except SourceError as exc:
        response = {
            "error": str(exc),
            "cooldown": exc.cooldown,
            "rate_limited": exc.rate_limited,
        }
    except httpx.TimeoutException:
        response = {"error": "Source request timed out", "cooldown": 60}
    except (httpx.HTTPError, KeyError, ValueError, TypeError, OverflowError):
        response = {
            "error": "Source unavailable or returned an unexpected listing format",
            "cooldown": 60,
        }
    json.dump(response, sys.stdout)


if __name__ == "__main__":
    main()
