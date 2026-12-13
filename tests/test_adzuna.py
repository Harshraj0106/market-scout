import httpx
import pytest

from scout import config
from scout.tools import adzuna
from tests.fakes import FakeAdzuna


class Resp:
    def __init__(self, code, body=None, headers=None):
        self.status_code, self._body, self.headers, self.text = code, body or {}, headers or {}, "err"

    def json(self):
        return self._body


def _seq(monkeypatch, *items):
    it = iter(items)

    def get(*a, **k):
        x = next(it)
        if isinstance(x, Exception):
            raise x
        return x
    monkeypatch.setattr(httpx, "get", get)


def test_retries_429_and_5xx_then_succeeds(monkeypatch):
    _seq(monkeypatch, Resp(429, headers={"Retry-After": "1"}), Resp(503), httpx.ReadTimeout("slow"),
         Resp(200, {"count": 1, "results": []}))
    assert adzuna._get("u", {})["count"] == 1


def test_gives_up_after_max_attempts(monkeypatch):
    _seq(monkeypatch, *[Resp(500)] * config.ADZUNA_MAX_ATTEMPTS)
    with pytest.raises(adzuna.AdzunaError, match="gave up"):
        adzuna._get("u", {})


def test_client_error_is_final(monkeypatch):
    _seq(monkeypatch, Resp(400))
    with pytest.raises(adzuna.AdzunaError, match="HTTP 400"):
        adzuna._get("u", {})


def test_tool_never_raises(monkeypatch):
    _seq(monkeypatch, Resp(401))
    out = adzuna.search_jobs.invoke({"what": "x", "where": "y", "country": "in"})
    assert out["results"] == [] and "HTTP 401" in out["errors"][0]


def test_unsupported_country():
    out = adzuna.search("x", "y", "zz")
    assert out["errors"] == ["unsupported country 'zz'"]


def test_paging_stops_on_short_page(monkeypatch):
    fake = FakeAdzuna(per_query=70)
    monkeypatch.setattr(adzuna, "_get", fake)
    out = adzuna.search("data analyst", "Bangalore", "in", pages=4)
    assert out["pages"] == 2 and len(out["results"]) == 70 and len(fake.calls) == 2


def test_pages_clamped_per_call(monkeypatch):
    fake = FakeAdzuna(per_query=1000)
    monkeypatch.setattr(adzuna, "_get", fake)
    out = adzuna.search("x", "", "us", pages=99)
    assert out["pages"] == config.MAX_PAGES_PER_CALL
