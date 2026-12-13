"""Turns relevant postings + per-posting LLM facts into numbers. Pure Python, no LLM:
every figure in the brief comes from here and can be recomputed from the posting ids."""

from collections import Counter
from datetime import datetime, timezone

from scout.analysis import pay, skills
from scout.analysis.dedupe import norm


def _parse(ts: str) -> datetime | None:
    try:
        d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (ValueError, AttributeError):
        return None


def recency(postings: list[dict], now: datetime) -> dict:
    ages = [(now - d).days for d in (_parse(p.get("created", "")) for p in postings) if d]
    n = len(ages)
    return {
        "n_dated": n,
        "d7": round(sum(a <= 7 for a in ages) / n, 3) if n else None,
        "d30": round(sum(a <= 30 for a in ages) / n, 3) if n else None,
    }


def employers(postings: list[dict], top: int = 5) -> dict:
    names: dict[str, str] = {}
    counts: Counter[str] = Counter()
    ids: dict[str, list[str]] = {}
    for p in postings:
        k = norm(p.get("company", ""))
        if not k:
            continue  # unnamed / confidential employer; can't be ranked
        names.setdefault(k, p["company"])
        counts[k] += 1
        ids.setdefault(k, []).append(p["id"])
    n = len(postings)
    ranked = [{"name": names[k], "count": c, "ids": ids[k]} for k, c in counts.most_common(top)]
    top_share = round(sum(e["count"] for e in ranked) / n, 3) if n else None
    return {"top": ranked, "distinct": len(counts), "top5_share": top_share}


def mix(pairs: list[tuple[str, str]]) -> dict:
    """pairs: (posting id, value). Returns counts plus a few ids per value for evidence."""
    c: Counter[str] = Counter()
    ids: dict[str, list[str]] = {}
    for pid, v in pairs:
        if v and v != "unknown":
            c[v] += 1
            ids.setdefault(v, []).append(pid)
    return {"counts": dict(c.most_common()), "ids": {v: i[:3] for v, i in ids.items()}}


def titles(postings: list[dict], top: int = 8) -> list[tuple[str, int]]:
    shown: dict[str, str] = {}
    c: Counter[str] = Counter()
    for p in postings:
        k = norm(p["title"])
        shown.setdefault(k, p["title"])
        c[k] += 1
    return [(shown[k], n) for k, n in c.most_common(top)]


def compute(postings: list[dict], facts: dict[str, dict], market_volume: int,
            market_ccy: str, target_ccy: str, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    extracted = {p["id"]: facts[p["id"]] for p in postings if p["id"] in facts}

    disclosed, predicted, bad = [], [], 0
    disclosed_ids, predicted_ids = [], []
    for p in postings:
        kind, v = pay.posting_pay(p, (extracted.get(p["id"]) or {}).get("pay"), market_ccy, target_ccy)
        if kind == "disclosed":
            disclosed.append(v)
            disclosed_ids.append((p["id"], v))
        elif kind == "predicted":
            predicted.append(v)
            predicted_ids.append((p["id"], v))
        elif kind == "bad":
            bad += 1

    n = len(postings)
    pay_stats = pay.summarise(disclosed)
    pay_stats.update({
        "currency": target_ccy,
        "share_disclosed": round(len(disclosed) / n, 3) if n else None,
        "n_disclosed_raw": len(disclosed),
        "implausible_dropped": bad,
        "ids": _closest(disclosed_ids, pay_stats.get("median")),
        "converted": market_ccy != target_ccy,
    })
    pred_stats = pay.summarise(predicted)
    pred_stats.update({"currency": target_ccy, "ids": _closest(predicted_ids, pred_stats.get("median"))})

    return {
        "n": n,
        "n_extracted": len(extracted),
        "market_volume": market_volume,
        "recency": recency(postings, now),
        "employers": employers(postings),
        "pay": pay_stats,
        "predicted_pay": pred_stats,
        "skills": skills.count({pid: f.get("skills", []) for pid, f in extracted.items()}),
        "work_mode": mix([(pid, f.get("work_mode", "")) for pid, f in extracted.items()]),
        "seniority": mix([(pid, f.get("seniority", "")) for pid, f in extracted.items()]),
        "titles": titles(postings),
    }


def _closest(pairs: list[tuple[str, float]], target: float | None, k: int = 3) -> list[str]:
    """Postings whose pay sits nearest the median: the most representative evidence."""
    if target is None:
        return [pid for pid, _ in pairs[:k]]
    return [pid for pid, _ in sorted(pairs, key=lambda t: abs(t[1] - target))[:k]]
