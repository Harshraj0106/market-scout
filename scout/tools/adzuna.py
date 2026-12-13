"""Adzuna job search, exposed to the planner model as a LangChain tool.

The tool never raises: it returns whatever pages it got plus an `errors` list, so one
bad call (rate limit, timeout, unknown location) degrades the run instead of ending it."""

import random
import time

import httpx
from langchain_core.tools import tool

from scout import config

BASE = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"

# Adzuna country endpoint -> local currency. Pay stats are reported in one currency.
COUNTRIES = {
    "in": "INR", "us": "USD", "gb": "GBP", "au": "AUD", "ca": "CAD", "sg": "SGD",
    "de": "EUR", "fr": "EUR", "nl": "EUR", "it": "EUR", "es": "EUR", "at": "EUR",
    "be": "EUR", "nz": "NZD", "za": "ZAR", "br": "BRL", "mx": "MXN", "pl": "PLN",
    "ch": "CHF",
}

_sleep = time.sleep  # swapped out in tests so backoff doesn't slow them down


class AdzunaError(Exception):
    pass


def _wait(attempt: int, retry_after: str | None = None) -> None:
    # Honour Retry-After when Adzuna sends it, else exponential backoff with full jitter
    # so parallel calls don't retry in lockstep.
    if retry_after and retry_after.isdigit():
        delay = min(int(retry_after), 30)
    else:
        delay = random.uniform(0, min(20.0, 1.0 * 2 ** attempt))
    _sleep(delay)


def _get(url: str, params: dict) -> dict:
    """One GET with retries on 429, 5xx and network errors. 4xx other than 429 is final."""
    last = ""
    for attempt in range(config.ADZUNA_MAX_ATTEMPTS):
        try:
            r = httpx.get(url, params=params, timeout=config.ADZUNA_TIMEOUT)
        except httpx.TimeoutException:
            last = "timeout"
            _wait(attempt)
            continue
        except httpx.TransportError as e:
            last = f"network error: {type(e).__name__}"
            _wait(attempt)
            continue

        if r.status_code == 200:
            try:
                return r.json()
            except ValueError:
                raise AdzunaError("Adzuna returned a non-JSON body")
        if r.status_code == 429 or r.status_code >= 500:
            last = f"HTTP {r.status_code}"
            _wait(attempt, r.headers.get("Retry-After"))
            continue
        raise AdzunaError(f"HTTP {r.status_code}: {r.text[:160].strip()}")
    raise AdzunaError(f"gave up after {config.ADZUNA_MAX_ATTEMPTS} attempts ({last})")


def compact(job: dict) -> dict:
    """Keep only the fields the analysis uses; a full Adzuna result is mostly noise."""
    loc = job.get("location") or {}
    return {
        "id": str(job.get("id", "")),
        "title": (job.get("title") or "").strip(),
        "company": ((job.get("company") or {}).get("display_name") or "").strip(),
        "location": (loc.get("display_name") or "").strip(),
        "area": loc.get("area") or [],
        "created": job.get("created") or "",
        "description": (job.get("description") or "").strip(),
        "url": job.get("redirect_url") or "",
        "salary_min": job.get("salary_min"),
        "salary_max": job.get("salary_max"),
        # "1" means Adzuna estimated the salary; the employer did not disclose it
        "salary_is_predicted": str(job.get("salary_is_predicted", "0")),
        "contract_time": job.get("contract_time") or "",
        "category": (job.get("category") or {}).get("label") or "",
    }


def search(what: str, where: str, country: str, max_days_old: int = 30,
           pages: int = 2, what_exclude: str = "") -> dict:
    country = country.lower().strip()
    out = {"count": 0, "results": [], "pages": 0, "errors": []}
    if country not in COUNTRIES:
        out["errors"].append(f"unsupported country '{country}'")
        return out
    if not (config.ADZUNA_APP_ID and config.ADZUNA_APP_KEY):
        out["errors"].append("ADZUNA_APP_ID / ADZUNA_APP_KEY not set")
        return out

    pages = max(1, min(pages, config.MAX_PAGES_PER_CALL))
    for page in range(1, pages + 1):
        params = {
            "app_id": config.ADZUNA_APP_ID,
            "app_key": config.ADZUNA_APP_KEY,
            "results_per_page": config.PER_PAGE,
            "what": what,
            "max_days_old": max_days_old,
            "sort_by": "date",
            "content-type": "application/json",
        }
        if where:
            params["where"] = where
        if what_exclude:
            params["what_exclude"] = what_exclude
        try:
            data = _get(BASE.format(country=country, page=page), params)
        except AdzunaError as e:
            out["errors"].append(f"'{what}' @ '{where}' page {page}: {e}")
            break

        out["pages"] += 1
        if page == 1:
            out["count"] = int(data.get("count") or 0)
        batch = [compact(j) for j in data.get("results") or []]
        out["results"].extend(batch)
        if len(batch) < config.PER_PAGE:  # last page, no point asking for more
            break
    return out


@tool
def search_jobs(what: str, where: str, country: str, max_days_old: int = 30,
                pages: int = 2, what_exclude: str = "") -> dict:
    """Search live job postings on Adzuna.

    Args:
        what: Job title or keywords to match, e.g. "data analyst".
        where: City, state or region inside the country, e.g. "Bangalore" or "Texas". Empty for the whole country.
        country: Adzuna country code, lowercase: in, us, gb, au, ca, de, fr, nl, sg, ...
        max_days_old: Only postings from the last N days (7-90).
        pages: Pages of 50 results to fetch (1-4).
        what_exclude: Space-separated words that must NOT appear, to keep out false matches.
    """
    return search(what, where, country, max_days_old, pages, what_exclude)
