"""End-to-end: the real compiled graph with fake Claude and fake Adzuna."""

import json

from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from scout import config
from scout.graph.build import build
from scout.models import MarketBrief, Narrative
from tests.fakes import FakeAdzuna, default_brain, job


def _req(**kw):
    return {"request": {"role": "Data Analyst", "location": "Bangalore", "country": "in",
                        "user_id": "u1", "review_plan": False, **kw}}


def _cfg(t="t1"):
    return {"configurable": {"thread_id": t}}


def test_clear_request_runs_straight_through(wire):
    wire(FakeAdzuna(per_query=60, total=4321, extra=[job(9001, "Data Entry Operator")]))
    g = build(MemorySaver(), InMemoryStore())
    out = g.invoke(_req(), _cfg())
    assert not g.get_state(_cfg()).interrupts
    b = MarketBrief.model_validate(out["brief"])
    notes = b.run_notes
    assert notes.questions == [] and notes.retries_used == 0
    assert notes.postings_dropped_irrelevant == 1  # the Data Entry posting
    assert notes.market_volume == 4321
    assert notes.postings_relevant == notes.postings_analysed == 60
    assert all(i.confidence in ("High", "Medium", "Low") and i.n >= 0 for i in b.insights)
    # skills merged: postgres + PostgreSQL are one skill, soft skills gone
    names = [s["skill"] for s in b.skills_chart]
    assert "PostgreSQL" in names and "postgres" not in names and "Communication" not in names
    assert (config.RUNS_DIR / "t1" / "brief.md").exists()


def test_ambiguous_request_interrupts_and_resumes(wire):
    wire(FakeAdzuna(per_query=80), clear=False)
    g = build(MemorySaver(), InMemoryStore())
    cfg = _cfg("amb")
    g.invoke({"request": {"role": "Engineer", "location": "Texas", "country": "", "review_plan": False}}, cfg)
    snap = g.get_state(cfg)
    assert snap.next == ("clarify",)
    pause = snap.interrupts[0].value
    assert pause["type"] == "clarify" and pause["questions"] == ["Which kind of engineer?"]

    out = g.invoke(Command(resume=["Software, backend"]), cfg)
    assert not g.get_state(cfg).interrupts
    notes = out["brief"]["run_notes"]
    assert notes["questions"] == [{"question": "Which kind of engineer?", "answer": "Software, backend"}]
    assert out["request"]["role"] == "Software Engineer" and out["request"]["country"] == "us"
    assert notes["assumptions"] == ["Whole state of Texas"]  # once, not once per node that touched it


def test_vague_answers_stop_after_two_rounds(wire, monkeypatch):
    # model never becomes clear: graph must still finish after MAX_CLARIFY_ROUNDS
    adz = FakeAdzuna(per_query=40)
    wire(adz)
    from scout import llm
    from tests.fakes import FakeModel
    from scout.models import Clarity, Refined

    def stubborn(schema, prompt, tier):
        if schema is Clarity:
            return Clarity(is_clear=False, questions=["Which engineer?"],
                           refined=Refined(role="Engineer", location="Texas", country="us"),
                           assumptions=["Assumed software engineering"])
        return default_brain(schema, prompt, tier)
    monkeypatch.setattr(llm, "get_llm", lambda tier="smart", max_tokens=0: FakeModel(stubborn, tier))

    g = build(MemorySaver(), InMemoryStore())
    cfg = _cfg("vague")
    g.invoke({"request": {"role": "Engineer", "location": "Texas", "review_plan": False}}, cfg)
    g.invoke(Command(resume=["any"]), cfg)
    assert g.get_state(cfg).interrupts  # second round asked
    out = g.invoke(Command(resume=["dunno"]), cfg)
    assert not g.get_state(cfg).interrupts
    assert out["clarify_rounds"] == 2 and len(out["qa"]) == 2
    assert "Assumed software engineering" in out["brief"]["run_notes"]["assumptions"]


def test_retry_cap_on_fetch_loop(wire):
    adz = wire(FakeAdzuna(per_query=5))  # never enough postings
    g = build(MemorySaver(), InMemoryStore())
    out = g.invoke(_req(), _cfg("cap"))
    notes = out["brief"]["run_notes"]
    assert out["broaden_step"] == config.MAX_BROADEN == notes["retries_used"]
    assert len(notes["broaden_steps"]) == 3  # two steps + the "used what we found" note
    assert "used what was found" in notes["broaden_steps"][-1] or "uses what was found" in notes["broaden_steps"][-1]
    # step 2 widened the date range even though the fake model kept max_days_old=30
    assert notes["search_plan"][-1]["max_days_old"] >= 60
    assert len(adz.calls) == 3


def test_plan_review_edit_then_resume(wire, monkeypatch):
    adz = wire(FakeAdzuna(per_query=60))
    g = build(MemorySaver(), InMemoryStore())
    cfg = _cfg("review")
    g.invoke(_req(review_plan=True), cfg)
    pause = g.get_state(cfg).interrupts[0].value
    assert pause["type"] == "plan" and pause["plan"][0]["what"] == "data analyst"
    edited = [{**pause["plan"][0], "what": "business analyst"}]
    g.invoke(Command(resume={"plan": edited}), cfg)
    assert adz.calls[0]["what"] == "business analyst"


def test_large_pull_with_failed_batch_survives(wire, monkeypatch):
    monkeypatch.setattr(config, "BATCH_SIZE", 50)
    monkeypatch.setattr(config, "TARGET_POSTINGS", 500)
    wire(FakeAdzuna(per_query=200), calls=[
        {"what": "data analyst", "where": "Bangalore", "country": "in", "pages": 4},
        {"what": "business data analyst", "where": "Bangalore", "country": "in", "pages": 4},
    ], fail_batch="10")
    out = build(MemorySaver(), InMemoryStore()).invoke(_req(), _cfg("big"))
    notes = out["brief"]["run_notes"]
    assert notes["postings_relevant"] == 400
    assert notes["postings_extracted"] == 350  # one batch of 50 lost
    assert any("batch 1: extraction failed" in e for e in notes["errors"])


def test_narrative_with_invented_number_is_repaired(wire, monkeypatch):
    wire(FakeAdzuna(per_query=40))
    from scout import llm
    from tests.fakes import FakeModel
    seen = []

    def brain(schema, prompt, tier):
        if schema is Narrative:
            seen.append(prompt)
            n = "97,531" if len(seen) == 1 else "40"
            return Narrative(summary=f"There are {n} postings.", recommended_title="Data Analyst",
                             outlook_reason="Demand is broad.")
        return default_brain(schema, prompt, tier)
    monkeypatch.setattr(llm, "get_llm", lambda tier="smart", max_tokens=0: FakeModel(brain, tier))
    out = build(MemorySaver(), InMemoryStore()).invoke(_req(), _cfg("repair"))
    assert len(seen) == 2 and "97531" in seen[1]  # error fed back on the repair attempt
    assert out["brief"]["summary"] == "There are 40 postings."


def test_preferences_remembered_across_runs(wire):
    wire(FakeAdzuna(per_query=40))
    store = InMemoryStore()
    g = build(MemorySaver(), store)
    g.invoke(_req(currency="USD"), _cfg("p1"))
    out = g.invoke({"request": {"role": "Data Analyst", "location": "Pune", "user_id": "u1",
                                "review_plan": False}}, _cfg("p2"))
    assert out["prefs"] == {"country": "in", "currency": "USD"}
    assert out["brief"]["recommendations"]["salary_band"]["currency"] == "USD"


def test_adzuna_down_still_produces_honest_brief(wire, monkeypatch):
    wire()
    from scout.tools import adzuna

    def down(url, params):
        raise adzuna.AdzunaError("gave up after 4 attempts (HTTP 503)")
    monkeypatch.setattr(adzuna, "_get", down)
    out = build(MemorySaver(), InMemoryStore()).invoke(_req(), _cfg("down"))
    b = out["brief"]
    assert b["run_notes"]["postings_analysed"] == 0
    assert any("503" in e for e in b["run_notes"]["errors"])
    assert b["outlook"]["confidence"] == "Low"
    json.dumps(b)  # serialisable for the API


def test_paused_run_survives_restart_with_sqlite(wire, monkeypatch, tmp_path):
    wire(FakeAdzuna(per_query=40), clear=False)
    monkeypatch.setattr(config, "PERSIST", True)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "scout.db"))
    cfg = _cfg("restart")
    build().invoke({"request": {"role": "Engineer", "location": "Texas", "review_plan": False}}, cfg)

    fresh = build()  # new process in spirit: new connection, nothing in memory
    assert fresh.get_state(cfg).interrupts[0].value["type"] == "clarify"
    out = fresh.invoke(Command(resume=["Software"]), cfg)
    assert out["brief"]["run_notes"]["questions"][0]["answer"] == "Software"
