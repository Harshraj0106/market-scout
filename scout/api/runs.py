"""Runs the graph in a background thread per request and keeps an append-only event log
per run, which the SSE endpoint replays. The graph's checkpointer is the source of
truth: a run missing from memory (e.g. after a restart with SCOUT_PERSIST=1) is
rebuilt from its checkpoint, so a paused run can still be resumed."""

import logging
import threading
import time
import uuid
from dataclasses import dataclass, field

from langgraph.types import Command

log = logging.getLogger("scout.api")


@dataclass
class Run:
    id: str
    status: str = "running"  # running | waiting | done | error
    events: list[dict] = field(default_factory=list)
    pause: dict | None = None
    brief: dict | None = None
    error: str | None = None

    def emit(self, kind: str, **data) -> None:
        self.events.append({"type": kind, "at": time.time(), **data})

    def view(self) -> dict:
        return {"id": self.id, "status": self.status, "pause": self.pause, "brief": self.brief,
                "error": self.error, "events": len(self.events)}


class Runs:
    def __init__(self, graph):
        self.graph = graph
        self.runs: dict[str, Run] = {}
        self._lock = threading.Lock()

    def _cfg(self, run_id: str) -> dict:
        return {"configurable": {"thread_id": run_id}}

    def start(self, request: dict) -> Run:
        run = Run(id=uuid.uuid4().hex[:12])
        self.runs[run.id] = run
        self._spawn(run, {"request": request})
        return run

    def get(self, run_id: str) -> Run | None:
        if run_id in self.runs:
            return self.runs[run_id]
        snap = self.graph.get_state(self._cfg(run_id))  # not in memory: try the checkpoint
        if not snap.values:
            return None
        run = Run(id=run_id)
        self._settle(run, snap)
        self.runs[run_id] = run
        return run

    def resume(self, run: Run, value) -> None:
        with self._lock:
            if run.status != "waiting":
                raise ValueError(f"run is {run.status}, not waiting for input")
            run.status, run.pause = "running", None
        self._spawn(run, Command(resume=value))

    def _spawn(self, run: Run, inp) -> None:
        threading.Thread(target=self._drive, args=(run, inp), daemon=True).start()

    def _drive(self, run: Run, inp) -> None:
        run.emit("status", status="running")
        try:
            for chunk in self.graph.stream(inp, self._cfg(run.id), stream_mode="tasks"):
                if chunk.get("interrupts"):
                    run.emit("node", node=chunk["name"], phase="paused")  # re-runs on resume
                elif "result" in chunk:
                    run.emit("node", node=chunk["name"], phase="end", failed=bool(chunk.get("error")))
                else:
                    run.emit("node", node=chunk["name"], phase="start")
            self._settle(run, self.graph.get_state(self._cfg(run.id)))
        except Exception as e:  # keep the trace in the server log, never in the UI
            log.exception("run %s failed", run.id)
            run.status, run.error = "error", f"The run stopped unexpectedly ({type(e).__name__}). Please try again."
            run.emit("error", message=run.error)

    def _settle(self, run: Run, snap) -> None:
        if snap.interrupts:
            run.status, run.pause = "waiting", snap.interrupts[0].value
            run.emit("pause", pause=run.pause)
        elif snap.values.get("brief"):
            run.status, run.brief = "done", snap.values["brief"]
            run.emit("done", brief=run.brief)
        elif not snap.next:
            run.status, run.error = "error", "The run finished without producing a brief."
            run.emit("error", message=run.error)
        else:
            run.status = "running"  # mid-flight in another worker; nothing to settle yet
