"""Title rule used when the LLM relevance check is unavailable: a title is relevant if it
contains every meaningful word of the role or of one of the planned title variants."""

from scout.analysis.dedupe import norm

_FILLER = {"senior", "sr", "junior", "jr", "lead", "principal", "staff", "associate",
           "i", "ii", "iii", "iv", "the", "a", "an", "of", "and", "for", "in", "remote"}


def core(phrase: str) -> set[str]:
    return {w for w in norm(phrase).split() if w not in _FILLER}


def by_rule(title: str, variants: list[str]) -> bool:
    words = set(norm(title).split())
    return any(c and c <= words for c in (core(v) for v in variants))
