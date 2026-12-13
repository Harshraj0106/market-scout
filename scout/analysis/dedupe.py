"""Duplicate removal. Adzuna re-lists the same job under new ids when it comes from
several job boards, so the id alone isn't enough; a normalised (title, company,
location) key catches those."""

import re

_junk = re.compile(r"[^a-z0-9+#]+")


def norm(s: str) -> str:
    return _junk.sub(" ", (s or "").lower()).strip()


def key(p: dict) -> tuple[str, str, str]:
    return norm(p.get("title", "")), norm(p.get("company", "")), norm(p.get("location", ""))


def dedupe(have: list[dict], new: list[dict]) -> tuple[list[dict], int]:
    """Return `have` + the genuinely new postings, and how many duplicates were skipped."""
    ids = {p["id"] for p in have}
    keys = {key(p) for p in have}
    out, dups = list(have), 0
    for p in new:
        k = key(p)
        if not p.get("id") or p["id"] in ids or k in keys:
            dups += 1
            continue
        ids.add(p["id"])
        keys.add(k)
        out.append(p)
    return out, dups
