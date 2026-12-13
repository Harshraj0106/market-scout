"""Stand-ins for Claude and Adzuna so the whole graph runs offline and deterministically."""

import json
import re
from datetime import datetime, timedelta, timezone

from langchain_core.messages import AIMessage

from scout.models import BatchFacts, Clarity, Narrative, PostingFacts, Refined, StatedPay, TitleVerdicts


class FakeModel:
    """Mimics the two ChatAnthropic entry points the code uses.

    `brain(schema, prompt)` returns a pydantic object, a string (treated as a parse
    failure with that message) or raises. For bind_tools, schema is "tools" and the
    brain returns a list of search_jobs arg dicts."""

    def __init__(self, brain, tier):
        self.brain, self.tier = brain, tier

    def with_structured_output(self, schema, include_raw=False):
        return _Structured(self, schema)

    def bind_tools(self, tools, **kw):
        return _Tools(self)


class _Structured:
    def __init__(self, m, schema):
        self.m, self.schema = m, schema

    def invoke(self, msgs):
        text = "\n".join(m.content for m in msgs)
        out = self.m.brain(self.schema, text, self.m.tier)
        if isinstance(out, str):
            return {"parsed": None, "parsing_error": out, "raw": AIMessage("bad")}
        return {"parsed": out, "parsing_error": None, "raw": AIMessage("")}


class _Tools:
    def __init__(self, m):
        self.m = m

    def invoke(self, msgs):
        calls = self.m.brain("tools", msgs[-1].content, self.m.tier)
        return AIMessage("", tool_calls=[{"name": "search_jobs", "args": a, "id": f"t{i}"} for i, a in enumerate(calls)])


def default_brain(schema, prompt, tier, *, clear=True, questions=("Which kind of engineer?",),
                  fail_batch=None, calls=None):
    if schema is Clarity:
        answered = "Q:" in prompt
        ok = clear or answered
        if clear:  # echo the request back unchanged
            req = json.loads(re.search(r"Request so far:\n(\{.*\})", prompt).group(1))
            refined = Refined(role=req["role"], location=req["location"], country=req.get("country") or "in")
        else:
            refined = Refined(role="Software Engineer" if answered else "Engineer", location="Texas", country="us")
        return Clarity(is_clear=ok, questions=[] if ok else list(questions), refined=refined,
                       assumptions=["Whole state of Texas"] if ok and not clear else [])
    if schema == "tools":
        return calls or [{"what": "data analyst", "where": "Bangalore", "country": "in", "max_days_old": 30, "pages": 2}]
    if schema is TitleVerdicts:
        titles = re.findall(r"^(\d+)\. (.+)$", prompt, re.M)
        return TitleVerdicts(relevant=[int(i) for i, t in titles if "entry" not in t.lower()])
    if schema is BatchFacts:
        ids = re.findall(r"\[id=([^\]]+)\]", prompt)
        if fail_batch and fail_batch in ids:
            raise RuntimeError("model overloaded")
        return BatchFacts(items=[PostingFacts(
            id=i, skills=["SQL", "postgres", "Excel", "communication"] if n % 2 else ["Python", "PostgreSQL"],
            seniority="senior" if n % 3 == 0 else "mid", work_mode="hybrid",
            pay=StatedPay(min=50, max=50, currency="USD", period="hour") if n % 5 == 0 else None,
        ) for n, i in enumerate(ids)])
    if schema is Narrative:
        return Narrative(summary="Steady demand for this role.", recommended_title="Data Analyst",
                         outlook_reason="Many employers are hiring at once.")
    raise AssertionError(f"unexpected schema {schema}")


def job(i: int, title="Data Analyst", company=None, days=2, salary=None, predicted="0") -> dict:
    created = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "id": str(i), "title": title, "company": {"display_name": company or f"Company {i % 40}"},
        "location": {"display_name": f"Area {i}", "area": ["India"]}, "created": created,
        "description": f"Need SQL and Excel. Posting {i}.", "redirect_url": f"https://adzuna.example/{i}",
        "salary_min": salary, "salary_max": salary, "salary_is_predicted": predicted,
    }


class FakeAdzuna:
    """Serves `per_query` jobs for every search; records each request."""

    def __init__(self, per_query=60, total=None, title="Data Analyst", extra=()):
        self.per_query, self.total, self.title, self.extra = per_query, total, title, list(extra)
        self.calls = []
        self._next = 0

    def __call__(self, url, params):
        self.calls.append(params)
        page = int(url.rsplit("/", 1)[1])
        start = (page - 1) * 50
        n = max(0, min(50, self.per_query - start))
        results = []
        for k in range(n):
            self._next += 1
            i = self._next
            results.append(job(i, self.title, salary=1_000_000 + i * 1000 if i % 2 else None,
                               predicted="0" if i % 4 == 1 else "1"))
        if page == 1:
            results += self.extra
        return {"count": self.total if self.total is not None else self.per_query, "results": results}
