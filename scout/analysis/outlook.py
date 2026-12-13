"""Hiring outlook heuristic.

Adzuna shows demand (open postings), not supply (candidates), so this is a demand-side
proxy and the brief says so. Each signal adds a point toward "harder to hire":

  market volume >= 1000 postings  -> +2   (>= 200 -> +1)  lots of employers hiring
  >= 30% posted in the last 7 days -> +1   demand is current, not stale listings
  top-5 employers < 25% of postings -> +1  many employers competing, not a few big ones
  pay spread (P75-P25)/median >= 0.6 -> +1 employers bidding across a wide range
  >= 50% of postings senior or lead -> +1  experienced people are the scarce part

  score 0-1 -> Favourable, 2-3 -> Competitive, 4+ -> Hard to fill

Missing signals simply add nothing; the confidence tag shows how much evidence there was.
"""

from scout import config


def score(stats: dict) -> dict:
    vol = stats.get("market_volume") or 0
    d7 = (stats.get("recency") or {}).get("d7")
    top5 = (stats.get("employers") or {}).get("top5_share")
    spread = (stats.get("pay") or {}).get("spread")
    sen = (stats.get("seniority") or {}).get("counts") or {}
    known = sum(sen.values())
    senior_share = (sen.get("senior", 0) + sen.get("lead", 0)) / known if known else None

    pts = 0
    pts += 2 if vol >= 1000 else 1 if vol >= 200 else 0
    pts += 1 if d7 is not None and d7 >= 0.30 else 0
    pts += 1 if top5 is not None and top5 < 0.25 else 0
    pts += 1 if spread is not None and spread >= config.WIDE_SPREAD else 0
    pts += 1 if senior_share is not None and senior_share >= 0.5 else 0

    rating = "Hard to fill" if pts >= 4 else "Competitive" if pts >= 2 else "Favourable"

    n = stats.get("n", 0)
    if n < config.MEDIUM_N or not vol:
        conf = "Low"
    elif n >= config.HIGH_N and spread is not None:
        conf = "High"
    else:
        conf = "Medium"

    return {
        "rating": rating,
        "confidence": conf,
        "signals": {
            "score": pts,
            "market_volume": vol,
            "share_last_7d": d7 if d7 is not None else "n/a",
            "top5_employer_share": top5 if top5 is not None else "n/a",
            "pay_spread": spread if spread is not None else "n/a",
            "senior_share": round(senior_share, 3) if senior_share is not None else "n/a",
            "postings_analysed": n,
        },
    }
