from langgraph.types import Send

from scout import config
from scout.graph.edges import route_after_assess, route_after_filter, route_after_plan

REQ = {"role": "Data Analyst", "location": "Bangalore", "country": "in"}


def test_assess_routes():
    assert route_after_assess({"clear": True}) == "plan"
    assert route_after_assess({"clear": False, "questions": ["q"], "clarify_rounds": 0}) == "clarify"
    assert route_after_assess({"clear": False, "questions": ["q"], "clarify_rounds": 1}) == "clarify"
    # cap: two rounds asked, still vague -> proceed on assumptions
    assert route_after_assess({"clear": False, "questions": ["q"], "clarify_rounds": 2}) == "plan"
    assert route_after_assess({"clear": False, "questions": []}) == "plan"


def test_plan_review_toggle(monkeypatch):
    monkeypatch.setattr(config, "REVIEW_PLAN", True)
    assert route_after_plan({"request": REQ}) == "review_plan"
    assert route_after_plan({"request": REQ, "plan_approved": True}) == "fetch"
    assert route_after_plan({"request": {**REQ, "review_plan": False}}) == "fetch"


def _rel(n):
    return [{"id": str(i), "title": "Data Analyst"} for i in range(n)]


def test_too_few_broadens_until_cap():
    few = {"request": REQ, "relevant": _rel(5), "pages": 2}
    assert route_after_filter({**few, "broaden_step": 0}) == "broaden"
    assert route_after_filter({**few, "broaden_step": 1}) == "broaden"
    out = route_after_filter({**few, "broaden_step": 2})  # retries used up -> analyse what we have
    assert isinstance(out, list) and all(isinstance(s, Send) for s in out)


def test_page_cap_stops_broadening(monkeypatch):
    assert route_after_filter({"request": REQ, "relevant": _rel(5), "pages": config.MAX_PAGES_TOTAL}) != "broaden"


def test_nothing_relevant_skips_extraction():
    assert route_after_filter({"request": REQ, "relevant": [], "broaden_step": 2}) == "analyse"


def test_large_pull_fans_out_in_batches(monkeypatch):
    monkeypatch.setattr(config, "BATCH_SIZE", 50)
    sends = route_after_filter({"request": REQ, "relevant": _rel(260), "pages": 6})
    assert len(sends) == 6
    assert sum(len(s.arg["batch"]) for s in sends) == 260
    assert sends[-1].arg["batch_no"] == 6
