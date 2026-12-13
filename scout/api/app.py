"""HTTP API. Start: uvicorn scout.api.app:app --reload

POST /runs                 start a run          -> {id}
GET  /runs/{id}/events     SSE: node start/end, pause, done, error (replayable via ?after=)
POST /runs/{id}/resume     answer a pause       {value: ...}
GET  /runs/{id}            current status, pending pause, brief
GET  /runs/{id}/brief.md   download (also brief.json)
GET  /prefs/{user_id}      remembered preferences, to prefill the form
GET  /graph                Mermaid source of the compiled graph
"""

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from scout import report
from scout.api.runs import Runs
from scout.graph.build import build, mermaid
from scout.graph.nodes import PREFS_NS

logging.basicConfig(level=logging.INFO)


class StartBody(BaseModel):
    role: str = Field(min_length=2, max_length=80)
    location: str = Field(min_length=2, max_length=80)
    country: str = Field(default="", max_length=2)
    seniority: str = Field(default="", max_length=30)
    remote: str = Field(default="", pattern="^(|remote|hybrid|onsite)$")
    currency: str = Field(default="", max_length=3)
    user_id: str = Field(default="anon", max_length=64)
    review_plan: bool = True


class ResumeBody(BaseModel):
    value: Any


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.runs = Runs(build())
    yield


app = FastAPI(title="Market Scout", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    logging.getLogger("scout.api").exception("unhandled")
    return JSONResponse({"detail": "Something went wrong on the server."}, status_code=500)


def _run(request: Request, run_id: str):
    run = request.app.state.runs.get(run_id)
    if not run:
        raise HTTPException(404, "No such run")
    return run


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/runs")
def start(body: StartBody, request: Request):
    req = body.model_dump()
    req["country"], req["currency"] = req["country"].lower(), req["currency"].upper()
    run = request.app.state.runs.start(req)
    return {"id": run.id}


@app.get("/runs/{run_id}")
def status(run_id: str, request: Request):
    return _run(request, run_id).view()


@app.post("/runs/{run_id}/resume")
def resume(run_id: str, body: ResumeBody, request: Request):
    run = _run(request, run_id)
    try:
        request.app.state.runs.resume(run, body.value)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {"ok": True}


@app.get("/runs/{run_id}/events")
async def events(run_id: str, request: Request, after: int = 0):
    run = _run(request, run_id)

    async def stream():
        i = max(0, after)
        while True:
            while i < len(run.events):
                ev = run.events[i]
                yield {"id": str(i + 1), "event": ev["type"], "data": json.dumps(ev)}
                i += 1
            # Stop when the run is idle (paused/finished) and everything was sent;
            # the client reopens the stream after it resumes the run.
            if run.status != "running" and i >= len(run.events):
                return
            if await request.is_disconnected():
                return
            await asyncio.sleep(0.2)

    return EventSourceResponse(stream(), ping=15)


@app.get("/runs/{run_id}/brief.json")
def brief_json(run_id: str, request: Request):
    run = _run(request, run_id)
    if not run.brief:
        raise HTTPException(409, "Brief not ready")
    return JSONResponse(run.brief, headers={"Content-Disposition": f'attachment; filename="brief-{run_id}.json"'})


@app.get("/runs/{run_id}/brief.md")
def brief_md(run_id: str, request: Request):
    run = _run(request, run_id)
    if not run.brief:
        raise HTTPException(409, "Brief not ready")
    return PlainTextResponse(report.to_markdown(run.brief), media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="brief-{run_id}.md"'})


@app.get("/prefs/{user_id}")
def prefs(user_id: str, request: Request):
    item = request.app.state.runs.graph.store.get((PREFS_NS, user_id), "default")
    return item.value if item else {}


@app.get("/graph")
def graph():
    return {"mermaid": mermaid()}
