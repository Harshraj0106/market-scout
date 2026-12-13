"""Graph nodes. Each does one job and returns a partial state update. No node decides
where the graph goes next; that lives in edges.py."""

import json
import re
from datetime import datetime, timezone

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from scout import config, llm, report
from scout.analysis import insights, outlook, stats
from scout.analysis.dedupe import dedupe, norm
from scout.analysis.pay import FX
from scout.analysis.relevance import by_rule
from scout.models import BatchFacts, Clarity, MarketBrief, Narrative, TitleVerdicts
from scout.prompts import render
from scout.tools.adzuna import COUNTRIES, search_jobs

PREFS_NS = "prefs"  # Store namespace: ("prefs", user_id)
_SENIORITY_WORDS = re.compile(r"\b(senior|sr\.?|junior|jr\.?|lead|principal|staff)\b", re.I)


# ---------------- intake ----------------

def load_prefs(state, runtime: Runtime):
    """Fill blanks in the request from what this user chose last time."""
    req = dict(state["request"])
    item = runtime.store.get((PREFS_NS, req.get("user_id") or "local"), "default") if runtime.store else None
    prefs = item.value if item else {}
    applied = {k: v for k, v in prefs.items() if k in ("country", "currency") and v and not req.get(k)}
    req.update(applied)
    return {"request": req, "prefs": applied}


def assess(state):
    req = state["request"]
    rounds = state.get("clarify_rounds", 0)
    qa = state.get("qa", [])
    prompt = render(
        "assess",
        request=json.dumps({k: v for k, v in req.items() if k in ("role", "location", "country", "seniority", "remote")}),
        qa="\n".join(f"Q: {x['question']}\nA: {x['answer']}" for x in qa) or "(none yet)",
        round=min(rounds + 1, config.MAX_CLARIFY_ROUNDS),
        max_rounds=config.MAX_CLARIFY_ROUNDS,
    )
    try:
        c = llm.structured(Clarity, prompt, "smart")
    except llm.LLMFailed as e:
        # Can't judge the request; searching as typed beats stopping.
        return {"clear": True, "questions": [], "errors": [f"assess: {e}"],
                "assumptions": ["The request could not be checked for ambiguity, so it was searched as typed."]}

    r = c.refined
    new = dict(req)
    new.update(role=r.role or req["role"], location=r.location or req["location"])
    if r.country.lower() in COUNTRIES:
        new["country"] = r.country.lower()
    for k in ("seniority", "remote"):
        if not req.get(k) and getattr(r, k):
            new[k] = getattr(r, k)

    assumptions = list(c.assumptions)
    if not new.get("country"):
        new["country"] = "in"
        assumptions.append("Country could not be inferred; defaulted to India (in).")
    qs = [q.strip() for q in c.questions if q.strip()][:3]
    return {"request": new, "clear": c.is_clear or not qs, "questions": qs, "assumptions": assumptions}


def clarify(state):
    """HITL #1. Pauses the run; resumes with the user's answers."""
    qs = state["questions"]
    rounds = state.get("clarify_rounds", 0)
    answer = interrupt({"type": "clarify", "round": rounds + 1, "questions": qs})
    # Accept {"question": "answer"}, a list in question order, or one string for one question.
    if isinstance(answer, dict):
        answers = [str(answer.get(q, "")).strip() for q in qs]
    elif isinstance(answer, list):
        answers = [str(a).strip() for a in answer] + [""] * len(qs)
    else:
        answers = [str(answer or "").strip()] + [""] * len(qs)
    qa = [{"question": q, "answer": a or "(no answer)"} for q, a in zip(qs, answers)]
    return {"qa": qa, "clarify_rounds": rounds + 1, "questions": []}


# ---------------- plan + fetch ----------------

def _clean_call(args: dict, req: dict) -> dict | None:
    """Validate one search_jobs call from the model or the user. None if unusable."""
    what = str(args.get("what") or "").strip()
    if not what:
        return None
    country = str(args.get("country") or req["country"]).lower()
    if country not in COUNTRIES:
        country = req["country"]
    try:
        days = int(args.get("max_days_old") or 30)
        pages = int(args.get("pages") or 2)
    except (TypeError, ValueError):
        days, pages = 30, 2
    return {
        "what": what[:80],
        "where": str(args.get("where", req["location"]) or "").strip()[:80],
        "country": country,
        "max_days_old": max(1, min(days, 90)),
        "pages": max(1, min(pages, config.MAX_PAGES_PER_CALL)),
        "what_exclude": str(args.get("what_exclude") or "").strip()[:80],
    }


def _tool_calls(prompt: str, req: dict) -> list[dict]:
    """Let the model pick search_jobs arguments via bound tool calling."""
    model = llm.get_llm("smart").bind_tools([search_jobs], tool_choice="any")
    msg = model.invoke([HumanMessage(prompt)])
    calls = [_clean_call(tc["args"], req) for tc in msg.tool_calls if tc["name"] == "search_jobs"]
    return [c for c in calls if c][:4]


def plan(state):
    req = state["request"]
    prompt = render("plan", role=req["role"], location=req["location"], country=req["country"],
                    seniority=req.get("seniority") or "any", remote=req.get("remote") or "any", days=30)
    try:
        calls = _tool_calls(prompt, req)
        if not calls:
            raise ValueError("model made no usable search_jobs call")
        return {"plan": calls}
    except Exception as e:
        fallback = _clean_call({"what": req["role"], "where": req["location"]}, req)
        return {"plan": [fallback], "errors": [f"plan: {e}; searched the role as typed"]}


def review_plan(state):
    """HITL #2. The user approves the planned searches or sends back an edited list."""
    decision = interrupt({"type": "plan", "plan": state["plan"],
                          "target_postings": config.TARGET_POSTINGS})
    edited = decision.get("plan") if isinstance(decision, dict) else None
    if edited:
        calls = [c for c in (_clean_call(a, state["request"]) for a in edited) if c]
        if calls:
            return {"plan": calls, "plan_approved": True}
    return {"plan_approved": True}


def fetch(state):
    have = state.get("postings", [])
    pages = state.get("pages", 0)
    fetched, dups = state.get("fetched", 0), state.get("duplicates", 0)
    volume = state.get("market_volume", 0)
    errors, log = [], []

    for call in state["plan"]:
        left = config.MAX_PAGES_TOTAL - pages
        if left <= 0:
            errors.append(f"page cap ({config.MAX_PAGES_TOTAL}) reached; skipped '{call['what']}'")
            continue
        if len(have) >= config.TARGET_POSTINGS * 2:
            break  # plenty already; spare the API
        res = search_jobs.invoke({**call, "pages": min(call["pages"], left)})
        pages += res["pages"]
        fetched += len(res["results"])
        have, d = dedupe(have, res["results"])
        dups += d
        errors += [f"adzuna: {e}" for e in res["errors"]]
        log.append({**call, "market_count": res["count"], "returned": len(res["results"])})

    if not volume:  # market size = Adzuna's total for the first search that matched anything
        volume = next((c["market_count"] for c in log if c["market_count"]), 0)
    return {"postings": have, "pages": pages, "fetched": fetched, "duplicates": dups,
            "market_volume": volume, "plan_log": log, "errors": errors}


def filter_relevant(state):
    req = state["request"]
    variants = [req["role"]] + [c["what"] for c in state.get("plan_log", [])]
    verdicts = dict(state.get("verdicts", {}))
    errors = []

    new_titles = sorted({norm(p["title"]): p["title"] for p in state["postings"]
                         if norm(p["title"]) not in verdicts}.items())
    for i in range(0, len(new_titles), 150):
        chunk = new_titles[i:i + 150]
        prompt = render("relevance", role=req["role"], variants=", ".join(sorted(set(variants))),
                        titles="\n".join(f"{j}. {raw}" for j, (_, raw) in enumerate(chunk)))
        try:
            keep = set(llm.structured(TitleVerdicts, prompt, "fast", 2048).relevant)
            for j, (k, _) in enumerate(chunk):
                verdicts[k] = j in keep
        except llm.LLMFailed as e:
            errors.append(f"relevance check failed, used title rules instead: {e}")
            for k, raw in chunk:
                verdicts[k] = by_rule(raw, variants)

    relevant = [p for p in state["postings"] if verdicts.get(norm(p["title"]))]
    return {"verdicts": verdicts, "relevant": relevant,
            "dropped": len(state["postings"]) - len(relevant), "errors": errors}


_STEPS = {
    1: ("title variants", "Use broader or alternative wordings of the SAME job title (synonyms, drop seniority "
        "words, less specific titles). Keep the same location and date range."),
    2: ("wider location + longer date range", "Widen the location to the surrounding state or region, or the "
        "whole country (where=\"\" searches the whole country), and set max_days_old to 90. Use the title "
        "wording that best matches the job."),
}


def broaden(state):
    req = state["request"]
    step = state.get("broaden_step", 0) + 1
    label, instruction = _STEPS[step]
    tried = state.get("plan_log", [])
    prompt = render("broaden", role=req["role"], location=req["location"], country=req["country"],
                    found=len(state.get("relevant", [])), needed=config.MIN_RELEVANT, step=step,
                    instruction=instruction,
                    tried="\n".join(json.dumps({k: c[k] for k in ("what", "where", "max_days_old")}) for c in tried))
    errors = []
    try:
        calls = _tool_calls(prompt, req)
    except Exception as e:
        calls, errors = [], [f"broaden step {step}: {e}"]

    if step == 2:  # make the step do what it says even if the model under-shoots
        calls = [{**c, "max_days_old": max(c["max_days_old"], 60)} for c in calls]
    seen = {(c["what"].lower(), c["where"].lower(), c["max_days_old"]) for c in tried}
    calls = [c for c in calls if (c["what"].lower(), c["where"].lower(), c["max_days_old"]) not in seen]

    if not calls:  # deterministic fallback so the retry still means something
        bare = _SENIORITY_WORDS.sub("", req["role"]).strip() or req["role"]
        args = {"what": bare, "where": req["location"]} if step == 1 else {"what": bare, "where": "", "max_days_old": 90}
        calls = [_clean_call(args, req)]

    desc = "; ".join(f"'{c['what']}' in '{c['where'] or 'whole country'}', last {c['max_days_old']}d" for c in calls)
    note = f"Step {step} ({label}): {len(state.get('relevant', []))} relevant < {config.MIN_RELEVANT}, searched {desc}"
    return {"plan": calls, "broaden_step": step, "broaden_log": [note], "errors": errors}


# ---------------- analysis ----------------

def extract_batch(inp):
    """One parallel worker (via Send): LLM pulls skills/seniority/work mode/stated pay."""
    batch, no = inp["batch"], inp["batch_no"]
    text = "\n\n".join(f"[id={p['id']}] {p['title']} | {p['company']}\n{p['description'][:1500]}" for p in batch)
    try:
        out = llm.structured(BatchFacts, render("extract", role=inp["role"], postings=text), "fast", 8192)
    except llm.LLMFailed as e:
        return {"errors": [f"batch {no}: extraction failed for {len(batch)} postings, which still count "
                           f"toward demand and Adzuna pay but not skills: {e}"]}
    ids = {p["id"] for p in batch}
    facts = [f.model_dump() for f in out.items if f.id in ids]
    missing = len(ids - {f["id"] for f in facts})
    return {"facts": facts, "errors": [f"batch {no}: model skipped {missing} postings"] if missing else []}


def analyse(state):
    req = state["request"]
    market_ccy = COUNTRIES[req["country"]]
    target = (req.get("currency") or market_ccy).upper()
    assumptions = list(state.get("assumptions", []))
    if target not in FX:
        assumptions.append(f"Currency {target} isn't supported; pay is shown in {market_ccy}.")
        target = market_ccy
    elif target != market_ccy:
        assumptions.append(f"Pay converted from {market_ccy} to {target} at a static exchange rate.")

    facts = {f["id"]: f for f in state.get("facts", [])}
    s = stats.compute(state.get("relevant", []), facts, state.get("market_volume", 0), market_ccy, target)
    return {"stats": s, "outlook": outlook.score(s), "assumptions": assumptions}


_num = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[str]:
    return {m.replace(",", "").rstrip(".") for m in _num.findall(text)}


def _band_note(pay: dict) -> str:
    if not pay["n"]:
        return "No postings disclose pay, so no band can be recommended from evidence."
    if pay["n"] < config.MEDIUM_N:
        return f"Only {pay['n']} postings disclose pay; treat this band as directional only."
    if (pay["spread"] or 0) > config.WIDE_SPREAD:
        return "Pay varies widely between employers; position within the band by seniority."
    return ""


def write_brief(state):
    req, s, out = state["request"], state["stats"], state["outlook"]
    ins = insights.build(s, state.get("relevant", []))
    facts_text = "\n".join(f"- {i['finding']} (confidence {i['confidence']}, n={i['n']})" for i in ins)
    signals = json.dumps(out["signals"])
    allowed = _numbers(facts_text + signals) | {str(i) for i in range(11)} | {"25", "50", "75", "30"}

    def no_new_numbers(n: Narrative) -> str | None:
        bad = (_numbers(n.summary) | _numbers(n.outlook_reason)) - allowed
        return f"these numbers are not in the facts: {sorted(bad)}. Use only the given numbers." if bad else None

    titles = "\n".join(f"{t}: {c}" for t, c in s["titles"]) or "(none)"
    errors = []
    try:
        nar = llm.structured(Narrative, render("brief", role=req["role"], location=req["location"],
                                               country=req["country"], facts=facts_text, outlook=out["rating"],
                                               signals=signals, titles=titles),
                             "smart", check=no_new_numbers)
    except llm.LLMFailed as e:
        errors.append(f"brief narrative: {e}; used a template instead")
        nar = Narrative(summary=" ".join(i["finding"] for i in ins[:2]),
                        recommended_title=s["titles"][0][0] if s["titles"] else req["role"],
                        outlook_reason=f"Rule-based outlook from the signals: {signals}")

    thin = s["n"] < config.MEDIUM_N
    pay = s["pay"]
    brief = MarketBrief(
        role=req["role"], location=req["location"], country=req["country"],
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        summary=nar.summary,
        insights=ins,
        recommendations={
            "job_title": nar.recommended_title,
            "salary_band": {"currency": pay["currency"], "p25": pay["p25"], "median": pay["median"],
                            "p75": pay["p75"], "n": pay["n"],
                            "note": _band_note(pay)},
            "lead_skills": [x["skill"] for x in s["skills"][:5]],
        },
        outlook={"rating": out["rating"], "confidence": out["confidence"], "signals": out["signals"],
                 "reason": nar.outlook_reason + (" Evidence is thin, so treat this as a rough read." if thin else "")},
        skills_chart=[{"skill": x["skill"], "count": x["count"], "share": x["share"]} for x in s["skills"][:12]],
        run_notes={
            "questions": state.get("qa", []),
            "search_plan": state.get("plan_log", []),
            "broaden_steps": state.get("broaden_log", []) + (
                [f"Retries used up with {s['n']} relevant postings (wanted {config.MIN_RELEVANT}); "
                 "the brief uses what was found."] if s["n"] < config.MIN_RELEVANT and state.get("broaden_step") else []),
            "retries_used": state.get("broaden_step", 0),
            "postings_fetched": state.get("fetched", 0),
            "postings_deduped": len(state.get("postings", [])),
            "postings_relevant": len(state.get("relevant", [])),
            "postings_dropped_irrelevant": state.get("dropped", 0),
            "postings_analysed": s["n"],
            "postings_extracted": s["n_extracted"],
            "pages_fetched": state.get("pages", 0),
            "market_volume": state.get("market_volume", 0),
            "assumptions": state.get("assumptions", []),
            "errors": state.get("errors", []) + errors,
        },
    )
    return {"brief": brief.model_dump(), "errors": errors}


def finish(state, runtime: Runtime, config: RunnableConfig):
    """Remember this user's choices and write brief.json / brief.md."""
    req = state["request"]
    if runtime.store:
        ns = (PREFS_NS, req.get("user_id") or "local")
        old = runtime.store.get(ns, "default")
        prefs = dict(old.value) if old else {}
        prefs.update({k: req[k] for k in ("country", "currency", "remote") if req.get(k)})
        runtime.store.put(ns, "default", prefs)
    thread = config["configurable"].get("thread_id", "run")
    report.save(state["brief"], thread)
    return {}
