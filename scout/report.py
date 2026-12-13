"""Renders a MarketBrief dict as Markdown and writes both files for a run."""

import json
from pathlib import Path

from scout import config


def _money(v, ccy):
    return "n/a" if v is None else f"{ccy} {v:,.0f}"


def to_markdown(b: dict) -> str:
    rec, out, notes = b["recommendations"], b["outlook"], b["run_notes"]
    band = rec["salary_band"]
    L = [
        f"# Talent market brief: {b['role']}, {b['location']} ({b['country'].upper()})",
        f"_Generated {b['generated_at']} from {notes['postings_analysed']} relevant Adzuna postings._",
        "",
        "## Summary",
        b["summary"],
        "",
        f"## Hiring outlook: **{out['rating']}** (confidence: {out['confidence']})",
        out["reason"],
        "",
        "## Recommendations",
        f"- **Job title:** {rec['job_title']}",
        f"- **Salary band (annual, disclosed pay, P25 to P75):** {_money(band['p25'], band['currency'])} to "
        f"{_money(band['p75'], band['currency'])}, median {_money(band['median'], band['currency'])} (n={band['n']})"
        + (f". {band['note']}" if band["note"] else ""),
        f"- **Lead the JD with:** {', '.join(rec['lead_skills']) or 'not enough skill data'}",
        "",
        "## Insights",
    ]
    for i in b["insights"]:
        L.append(f"- **[{i['confidence']}, n={i['n']}]** {i['finding']}")
        for e in i["evidence"]:
            L.append(f"  - [{e['title']} at {e['company']}]({e['url']}) (id {e['id']})")
    L += ["", "## Run notes"]
    if notes["questions"]:
        L.append("**Questions asked:**")
        L += [f"- Q: {q['question']}  \n  A: {q['answer']}" for q in notes["questions"]]
    else:
        L.append("- No clarifying questions were needed.")
    L.append("")
    L.append("**Searches run:**")
    L += [f"- `{c['what']}` in `{c['where'] or 'whole country'}` ({c['country']}), last {c['max_days_old']} days: "
          f"{c['returned']} returned, {c['market_count']:,} in market" for c in notes["search_plan"]]
    L += [
        "",
        f"- Retries used: {notes['retries_used']}",
        *[f"- {s}" for s in notes["broaden_steps"]],
        f"- Postings fetched {notes['postings_fetched']}, after dedupe {notes['postings_deduped']}, "
        f"relevant {notes['postings_relevant']} ({notes['postings_dropped_irrelevant']} off-target dropped), "
        f"analysed {notes['postings_analysed']} ({notes['postings_extracted']} with extracted skills); "
        f"{notes['pages_fetched']} API pages.",
        f"- Market volume (Adzuna total for the main search): {notes['market_volume']:,}",
    ]
    if notes["assumptions"]:
        L += ["", "**Assumptions:**", *[f"- {a}" for a in notes["assumptions"]]]
    if notes["errors"]:
        L += ["", "**Errors survived:**", *[f"- {e}" for e in notes["errors"]]]
    return "\n".join(L) + "\n"


def save(brief: dict, run_id: str, root: Path | None = None) -> Path:
    d = (root or config.RUNS_DIR) / run_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "brief.json").write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")
    (d / "brief.md").write_text(to_markdown(brief), encoding="utf-8")
    return d
