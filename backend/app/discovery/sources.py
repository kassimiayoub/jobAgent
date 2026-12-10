"""Short-lived JobSpy worker. A process handles one source, then releases pandas and NumPy."""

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
from app.discovery.rules import Config, allowed


class SourceError(Exception):
    def __init__(self, message, cooldown=60):
        super().__init__(message)
        self.cooldown = cooldown


class PublicBoard(Scraper):
    def __init__(self, client, config):
        super().__init__()
        self.client = client
        self.config = config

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
                    f"Source returned HTTP {response.status_code}", max(60, wait)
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
            "limit": scraper_input.results_wanted,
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
        for summary in self.read(base, params)["jobs"][: cfg.limit]:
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


class Devoteam(PublicBoard):
    """Public employer Posting API. Fetch the original description using the posting ID."""

    def scrape(self, scraper_input):
        cfg = self.config
        base = "https://api.smartrecruiters.com/v1/companies/Devoteam/postings"
        params = {"q": cfg.keyword, "limit": cfg.limit}
        countries = {"france": "fr", "morocco": "ma", "maroc": "ma"}
        if cfg.location.casefold() in countries:
            params["country"] = countries[cfg.location.casefold()]
        elif cfg.location and cfg.location.casefold() not in {"remote", "télétravail"}:
            params["city"] = cfg.location
        jobs = []
        for summary in self.read(base, params)["content"][: cfg.limit]:
            time.sleep(1)
            key = str(summary["id"])
            if not key.isdecimal():
                raise SourceError("Unexpected posting identifier")
            r = self.read(base + "/" + key)
            loc = r.get("location") or {}
            country = loc.get("country", "")
            description = "\n".join(
                str(block.get("text") or "")
                for block in r["jobAd"]["sections"].values()
                if isinstance(block, dict)
            )
            jobs.append(
                JobPost(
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
                    description=description,
                    date_posted=r["releasedDate"][:10],
                    is_remote=loc.get("remote", False),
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
        return [
            job
            for card in cards[: scraper_input.results_wanted]
            if (job := adapter._process_job(card))
        ]


def fetch(source, cfg, client):
    if source not in allowed():
        raise SourceError("Source is unavailable")
    board = {
        "devoteam": Devoteam,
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
        row["plain"] = BeautifulSoup(row["description"] or "", "html.parser").get_text(
            " ", strip=True
        )
        if isinstance(job, DatedInternship):
            low, high = job.min_months, job.max_months
            row.update(min_months=low or high or 0, max_months=high or low or -1)
        result.append(row)
    return result


def main():
    try:
        request = json.load(sys.stdin)
        with httpx.Client(
            timeout=10,
            trust_env=False,
            headers={"User-Agent": "JobAgent/0.3 personal internship discovery"},
        ) as client:
            response = {
                "rows": fetch(request["source"], Config(**request["config"]), client)
            }
    except SourceError as exc:
        response = {"error": str(exc), "cooldown": exc.cooldown}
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
