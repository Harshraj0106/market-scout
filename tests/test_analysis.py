from datetime import datetime, timedelta, timezone

import pytest

from scout.analysis import insights, outlook, pay, skills, stats
from scout.analysis.dedupe import dedupe
from scout.analysis.relevance import by_rule


# ---- pay ----

@pytest.mark.parametrize("amount,period,expected", [
    (50, "hour", 104_000), (400, "day", 104_000), (2_000, "week", 104_000),
    (50_000, "month", 600_000), (90_000, "year", 90_000),
])
def test_to_annual(amount, period, expected):
    assert pay.to_annual(amount, period) == expected


def test_percentile_matches_linear_interpolation():
    xs = [10, 20, 30, 40]
    assert pay.percentile(xs, 50) == 25
    assert pay.percentile(xs, 25) == 17.5
    assert pay.percentile(xs, 75) == 32.5
    assert pay.percentile([7], 90) == 7


def test_outliers_dropped_with_far_out_fence():
    xs = [100, 105, 110, 98, 102, 107, 99, 103, 5000]
    kept, dropped = pay.drop_outliers(xs)
    assert dropped == 1 and 5000 not in kept


def test_small_samples_keep_everything():
    assert pay.drop_outliers([1, 1000]) == ([1, 1000], 0)


def test_predicted_salary_is_not_disclosed():
    p = {"salary_min": 900_000, "salary_max": 1_100_000, "salary_is_predicted": "1"}
    assert pay.posting_pay(p, None, "INR", "INR") == ("predicted", 1_000_000)


def test_adzuna_disclosed_beats_stated_text():
    p = {"salary_min": 1_000_000, "salary_max": 1_200_000, "salary_is_predicted": "0"}
    stated = {"min": 5, "max": 5, "currency": "INR", "period": "year"}
    assert pay.posting_pay(p, stated, "INR", "INR") == ("disclosed", 1_100_000)


def test_hourly_text_pay_normalised_and_converted():
    p = {"salary_min": None, "salary_max": None, "salary_is_predicted": "0"}
    kind, v = pay.posting_pay(p, {"min": 40, "max": 60, "currency": "USD", "period": "hour"}, "USD", "USD")
    assert kind == "disclosed" and v == 104_000


def test_implausible_value_flagged():
    p = {"salary_min": 12, "salary_max": 12, "salary_is_predicted": "0"}  # a "12 LPA" left unexpanded
    assert pay.posting_pay(p, None, "INR", "INR") == ("bad", None)


def test_summary_reports_n_and_spread():
    s = pay.summarise([100, 200, 300, 400, 500])
    assert (s["n"], s["p25"], s["median"], s["p75"]) == (5, 200, 300, 400)
    assert s["spread"] == round(200 / 300, 3)


# ---- skills ----

def test_skill_variants_merge_and_count_once_per_posting():
    out = skills.count({
        "a": ["Postgres", "PostgreSQL", "postgresql", "JS"],
        "b": ["postgres", "k8s", "Communication"],
        "c": ["Kubernetes", "javascript"],
    })
    by = {x["skill"]: x["count"] for x in out}
    assert by == {"PostgreSQL": 2, "JavaScript": 2, "Kubernetes": 2}


def test_canon_handles_spacing_and_unknowns():
    assert skills.canon("power  bi") == "Power BI"
    assert skills.canon("PowerBI") == "Power BI"
    assert skills.canon("looker studio") == "Looker studio"
    assert skills.canon("team player") is None


# ---- dedupe / relevance ----

def test_dedupe_on_id_and_normalised_key():
    a = {"id": "1", "title": "Data Analyst", "company": "Acme", "location": "Bangalore"}
    same_id = {**a, "title": "Something else"}
    same_key = {"id": "2", "title": "data analyst!", "company": "ACME", "location": "bangalore"}
    new = {"id": "3", "title": "Data Analyst", "company": "Beta", "location": "Bangalore"}
    out, dups = dedupe([a], [same_id, same_key, new, new])
    assert [p["id"] for p in out] == ["1", "3"] and dups == 3


def test_title_rule():
    assert by_rule("Senior Data Analyst", ["Data Analyst"])
    assert not by_rule("Data Entry Operator", ["Data Analyst"])


# ---- stats, insights, outlook ----

def _postings(n, salary=1_000_000):
    now = datetime.now(timezone.utc)
    return [{"id": str(i), "title": "Data Analyst", "company": f"C{i % 3}", "location": "X", "url": f"u{i}",
             "created": (now - timedelta(days=i)).isoformat(), "salary_min": salary + i, "salary_max": salary + i,
             "salary_is_predicted": "0"} for i in range(n)]


def test_recency_and_employers():
    ps = _postings(20)
    s = stats.compute(ps, {}, market_volume=500, market_ccy="INR", target_ccy="INR")
    assert s["recency"]["d7"] == round(8 / 20, 3)  # ages 0..7 inclusive
    assert s["employers"]["distinct"] == 3 and s["employers"]["top5_share"] == 1.0
    assert s["pay"]["n"] == 20 and s["pay"]["share_disclosed"] == 1.0


def test_confidence_thresholds():
    assert insights.confidence(30) == "High"
    assert insights.confidence(29) == "Medium"
    assert insights.confidence(9) == "Low"
    assert insights.confidence(50, consistent=False) == "Medium"


def test_every_insight_has_evidence_and_n():
    ps = _postings(40)
    facts = {p["id"]: {"skills": ["SQL"], "seniority": "mid", "work_mode": "onsite", "pay": None} for p in ps}
    s = stats.compute(ps, facts, 1200, "INR", "INR")
    out = insights.build(s, ps)
    assert {i["topic"] for i in out} >= {"demand", "employers", "pay", "skills", "work_mode", "seniority"}
    assert all(i["evidence"] and i["n"] > 0 for i in out)


def test_outlook_rules():
    hot = {"n": 40, "market_volume": 5000, "recency": {"d7": 0.5}, "employers": {"top5_share": 0.1},
           "pay": {"spread": 0.2}, "seniority": {"counts": {}}}
    cold = {"n": 40, "market_volume": 30, "recency": {"d7": 0.05}, "employers": {"top5_share": 0.8},
            "pay": {"spread": 0.1}, "seniority": {"counts": {"junior": 10}}}
    assert outlook.score(hot)["rating"] == "Hard to fill"
    assert outlook.score(cold)["rating"] == "Favourable"
    assert outlook.score({**cold, "n": 3})["confidence"] == "Low"
