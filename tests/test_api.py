"""API flow: start -> SSE progress -> pause -> resume -> brief, with fakes underneath."""

import json
import time

from fastapi.testclient import TestClient

from scout.api.app import app
from tests.fakes import FakeAdzuna


def _wait(c, rid, want):
    for _ in range(100):
        s = c.get(f"/runs/{rid}").json()
        if s["status"] in want:
            return s
        time.sleep(0.05)
    raise AssertionError(f"stuck in {s['status']}")


def _events(c, rid):
    with c.stream("GET", f"/runs/{rid}/events") as r:
        body = "".join(r.iter_text())
    return [json.loads(line[5:]) for line in body.splitlines() if line.startswith("data:")]


def test_full_api_flow(wire):
    wire(FakeAdzuna(per_query=60), clear=False)
    with TestClient(app) as c:
        rid = c.post("/runs", json={"role": "Engineer", "location": "Texas", "user_id": "u9"}).json()["id"]
        s = _wait(c, rid, {"waiting"})
        assert s["pause"]["type"] == "clarify"
        evs = _events(c, rid)
        assert {"node", "pause"} <= {e["type"] for e in evs}
        assert any(e.get("node") == "assess" and e["phase"] == "end" for e in evs)

        assert c.post(f"/runs/{rid}/resume", json={"value": ["Software"]}).status_code == 200
        s = _wait(c, rid, {"waiting"})
        assert s["pause"]["type"] == "plan"
        c.post(f"/runs/{rid}/resume", json={"value": {"approved": True}})
        s = _wait(c, rid, {"done", "error"})
        assert s["status"] == "done" and s["brief"]["role"] == "Software Engineer"

        assert c.get(f"/runs/{rid}/brief.md").text.startswith("# Talent market brief")
        assert c.get("/prefs/u9").json() == {"country": "us"}
        assert c.post(f"/runs/{rid}/resume", json={"value": "x"}).status_code == 409


def test_validation_and_unknown_run(wire):
    wire()
    with TestClient(app) as c:
        assert c.post("/runs", json={"role": "", "location": "x"}).status_code == 422
        assert c.get("/runs/nope").status_code == 404
        assert "graph TD" in c.get("/graph").json()["mermaid"]
