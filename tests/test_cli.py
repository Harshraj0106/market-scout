from scout import cli, config
from tests.fakes import FakeAdzuna


def test_cli_handles_both_pauses_with_keyed_answers(wire, monkeypatch, capsys):
    wire(FakeAdzuna(per_query=40), clear=False)
    for k in ("ANTHROPIC_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        monkeypatch.setenv(k, "x")
    code = cli.main(["Engineer", "Texas", "--thread", "cli1", "--yes",
                     "--answer", "engineer|kind=Software engineer"])
    assert code == 0
    t = (config.RUNS_DIR / "cli1" / "transcript.md").read_text()
    assert "Which kind of engineer?" in t and "Software engineer" in t
    assert "approved the plan" in t
    assert "# Talent market brief" in capsys.readouterr().out


def test_cli_refuses_without_keys(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert cli.main(["Data Analyst", "Bangalore"]) == 2
