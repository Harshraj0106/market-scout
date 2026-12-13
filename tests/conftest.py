import functools

import pytest

from scout import config, llm
from scout.tools import adzuna
from tests.fakes import FakeAdzuna, FakeModel, default_brain


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ADZUNA_APP_ID", "test")
    monkeypatch.setattr(config, "ADZUNA_APP_KEY", "test")
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(adzuna, "_sleep", lambda s: None)


@pytest.fixture
def wire(monkeypatch):
    """wire(brain_kwargs, adzuna) -> plugs fakes in; returns the FakeAdzuna for asserts."""
    def _wire(adz=None, **brain_kw):
        adz = adz or FakeAdzuna()
        monkeypatch.setattr(adzuna, "_get", adz)
        brain = functools.partial(default_brain, **brain_kw)
        monkeypatch.setattr(llm, "get_llm", lambda tier="smart", max_tokens=0: FakeModel(brain, tier))
        return adz
    return _wire
