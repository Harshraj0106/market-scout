"""Builds the insight list from computed stats. Wording is templated so a number in a
finding is always the number in the stats; the LLM never rewrites these."""

from scout import config


def confidence(n: int, consistent: bool = True) -> str:
    level = "High" if n >= config.HIGH_N else "Medium" if n >= config.MEDIUM_N else "Low"
    if not consistent and level != "Low":
        level = "Medium" if level == "High" else "Low"
    return level


def money(v: float | None, ccy: str) -> str:
    return "n/a" if v is None else f"{ccy} {v:,.0f}"


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{round(x * 100)}%"


def _ev(ids: list[str], by_id: dict[str, dict], k: int = 3) -> list[dict]:
    out = []
    for pid in ids:
        p = by_id.get(pid)
        if p:
            out.append({"id": pid, "title": p["title"], "company": p["company"] or "Undisclosed",
                        "url": p["url"]})
        if len(out) == k:
            break
    return out


def build(stats: dict, postings: list[dict]) -> list[dict]:
    by_id = {p["id"]: p for p in postings}
    n = stats["n"]
    out = []

    rec = stats["recency"]
    newest = [p["id"] for p in sorted(postings, key=lambda p: p.get("created", ""), reverse=True)]
    out.append({
        "topic": "demand",
        "finding": (f"{n} relevant postings analysed, out of {stats['market_volume']:,} matching "
                    f"listings Adzuna reports for the main search; {pct(rec['d7'])} were posted in the "
                    f"last 7 days and {pct(rec['d30'])} in the last 30."),
        "confidence": confidence(n),
        "n": n,
        "evidence": _ev(newest, by_id),
    })

    emp = stats["employers"]
    if emp["top"]:
        names = ", ".join(f"{e['name']} ({e['count']})" for e in emp["top"])
        out.append({
            "topic": "employers",
            "finding": (f"Top hiring employers by postings: {names}. The top 5 account for "
                        f"{pct(emp['top5_share'])} of postings across {emp['distinct']} named employers."),
            "confidence": confidence(n),
            "n": n,
            "evidence": _ev([e["ids"][0] for e in emp["top"]], by_id),
        })

    pay = stats["pay"]
    ccy = pay["currency"]
    if pay["n"]:
        extra = []
        if pay["dropped_outliers"] or pay["implausible_dropped"]:
            extra.append(f"{pay['dropped_outliers'] + pay['implausible_dropped']} outlier or implausible values excluded")
        if pay["converted"]:
            extra.append("converted at a static exchange rate")
        tail = f" ({'; '.join(extra)})" if extra else ""
        out.append({
            "topic": "pay",
            "finding": (f"Disclosed pay: median {money(pay['median'], ccy)} a year, middle 50% "
                        f"{money(pay['p25'], ccy)} to {money(pay['p75'], ccy)}, from {pay['n']} postings; "
                        f"{pct(pay['share_disclosed'])} of postings disclose pay{tail}."),
            "confidence": confidence(pay["n"], consistent=(pay["spread"] or 0) <= config.WIDE_SPREAD),
            "n": pay["n"],
            "evidence": _ev(pay["ids"], by_id),
        })
    else:
        out.append({
            "topic": "pay",
            "finding": f"None of the {n} postings disclose pay, so no salary range can be given from real postings.",
            "confidence": "Low",
            "n": 0,
            "evidence": [],
        })

    pred = stats["predicted_pay"]
    if pred["n"]:
        out.append({
            "topic": "predicted_pay",
            "finding": (f"Adzuna's predicted pay (an estimate, not disclosed by employers): median "
                        f"{money(pred['median'], ccy)}, middle 50% {money(pred['p25'], ccy)} to "
                        f"{money(pred['p75'], ccy)}, for {pred['n']} postings."),
            # an estimate is never better than directional
            "confidence": "Low" if confidence(pred["n"]) == "Low" else "Medium",
            "n": pred["n"],
            "evidence": _ev(pred["ids"], by_id),
        })

    sk = stats["skills"]
    ne = stats["n_extracted"]
    if sk:
        top = ", ".join(f"{s['skill']} ({pct(s['share'])})" for s in sk[:8])
        out.append({
            "topic": "skills",
            "finding": f"Most requested skills, each counted once per posting across {ne} postings: {top}.",
            "confidence": confidence(ne),
            "n": ne,
            "evidence": _ev(sk[0]["ids"], by_id),
        })

    for topic, label in (("work_mode", "work arrangement"), ("seniority", "seniority level")):
        m = stats[topic]["counts"]
        k = sum(m.values())
        if k:
            parts = ", ".join(f"{name} {c} ({pct(c / k)})" for name, c in m.items())
            ev = [i for ids in stats[topic]["ids"].values() for i in ids[:1]]
            out.append({
                "topic": topic,
                "finding": f"Of {k} postings that state a {label}: {parts}.",
                "confidence": confidence(k),
                "n": k,
                "evidence": _ev(ev, by_id),
            })
    return out
