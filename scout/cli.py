"""Terminal runner: python -m scout "Data Analyst" "Bangalore"

Pauses are handled inline: clarifying questions are asked with input(), and the search
plan is shown for approval. --answer / --yes make a run non-interactive (used by
scripts/run_samples.py) while still recording every question and answer."""

import argparse
import json
import os
import sys
import uuid

from langgraph.types import Command

from scout import config, report
from scout.graph.build import build


def _ask(prompt: str, scripted: list[str]) -> str:
    """Scripted answers are either plain (used in order) or 'kw1|kw2=answer', used for any
    question that mentions a keyword. Keyed ones suit model-written questions whose exact
    wording and order can't be known in advance."""
    q = prompt.lower()
    for s in scripted:
        keys, sep, ans = s.partition("=")
        if sep and " " not in keys and any(k and k in q for k in keys.lower().split("|")):
            print(f"{prompt}{ans}")
            return ans
    plain = [s for s in scripted if "=" not in s.split(" ", 1)[0]]
    if plain:
        scripted.remove(plain[0])
        print(f"{prompt}{plain[0]}")
        return plain[0]
    return input(prompt).strip()


def _show_plan(plan: list[dict]) -> None:
    for i, c in enumerate(plan, 1):
        excl = f", excluding '{c['what_exclude']}'" if c["what_exclude"] else ""
        print(f"  {i}. '{c['what']}' in '{c['where'] or 'whole country'}' ({c['country']}), "
              f"last {c['max_days_old']} days, {c['pages']} page(s){excl}")


def _edit_plan(plan: list[dict], scripted: list[str]) -> list[dict]:
    titles = _ask("  New title variants, comma-separated (blank = keep): ", scripted)
    where = _ask("  New location (blank = keep, '-' = whole country): ", scripted)
    days = _ask("  Max days old (blank = keep): ", scripted)
    base = plan[0]
    whats = [t.strip() for t in titles.split(",") if t.strip()] or [c["what"] for c in plan]
    return [{**base, "what": w,
             "where": "" if where == "-" else (where or base["where"]),
             "max_days_old": int(days) if days.isdigit() else base["max_days_old"]} for w in whats]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scout", description="Talent market scout")
    ap.add_argument("role")
    ap.add_argument("location")
    ap.add_argument("--country", default="", help="Adzuna country code: in, us, gb, ...")
    ap.add_argument("--currency", default="")
    ap.add_argument("--seniority", default="")
    ap.add_argument("--remote", default="", choices=["", "remote", "hybrid", "onsite"])
    ap.add_argument("--user", default="local", help="user id for remembered preferences")
    ap.add_argument("--no-review", action="store_true", help="skip the plan approval pause")
    ap.add_argument("--yes", action="store_true", help="approve the search plan without asking")
    ap.add_argument("--answer", action="append", default=[], help="scripted answer, in order (repeatable)")
    ap.add_argument("--thread", default="", help="thread id (reuse to resume a persisted run)")
    a = ap.parse_args(argv)

    missing = [k for k in ("ANTHROPIC_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY") if not os.getenv(k)]
    if missing:
        print(f"Missing in .env: {', '.join(missing)}. Copy .env.example to .env and fill them in.")
        return 2

    thread = a.thread or f"cli-{uuid.uuid4().hex[:8]}"
    cfg = {"configurable": {"thread_id": thread}}
    req = {"role": a.role, "location": a.location, "country": a.country.lower(), "currency": a.currency.upper(),
           "seniority": a.seniority, "remote": a.remote, "user_id": a.user,
           "review_plan": False if a.no_review else None}
    graph = build()
    scripted = list(a.answer)
    transcript = [f"# Transcript\n\nRequest: `{json.dumps({k: v for k, v in req.items() if v not in ('', None)})}`\n"]
    print(f"Run {thread}: {a.role} / {a.location}")

    inp = {"request": req}
    while True:
        for chunk in graph.stream(inp, cfg, stream_mode="updates"):
            for node in chunk:
                if node != "__interrupt__":
                    print(f"  - {node} done")
        snap = graph.get_state(cfg)
        if not snap.interrupts:
            break
        pause = snap.interrupts[0].value
        if pause["type"] == "clarify":
            print(f"\nThe agent needs a few details (round {pause['round']}):")
            answers = [_ask(f"  {q}\n  > ", scripted) for q in pause["questions"]]
            transcript.append(f"## Clarifying questions, round {pause['round']}\n")
            transcript += [f"- **Q:** {q}\n  **A:** {ans or '(no answer)'}" for q, ans in zip(pause["questions"], answers)]
            transcript.append("")
            inp = Command(resume=answers)
        else:
            print("\nSearch plan:")
            _show_plan(pause["plan"])
            transcript.append("## Search plan proposed\n")
            transcript += [f"- `{json.dumps(c)}`" for c in pause["plan"]]
            choice = "y" if a.yes else _ask("Approve? [Y]es / [e]dit: ", scripted).lower() or "y"
            if choice.startswith("e"):
                edited = _edit_plan(pause["plan"], scripted)
                transcript.append("\nUser edited the plan to:\n")
                transcript += [f"- `{json.dumps(c)}`" for c in edited]
                inp = Command(resume={"plan": edited})
            else:
                transcript.append("\nUser approved the plan as proposed.\n")
                inp = Command(resume={"approved": True})

    brief = snap.values.get("brief")
    if not brief:
        print("The run ended without a brief; see errors:", snap.values.get("errors"))
        return 1
    out = config.RUNS_DIR / thread
    (out / "transcript.md").write_text("\n".join(transcript) + "\n", encoding="utf-8")
    print("\n" + report.to_markdown(brief))
    print(f"Saved to {out}/ (brief.json, brief.md, transcript.md)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
