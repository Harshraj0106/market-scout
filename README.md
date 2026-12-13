# market-scout

A human-in-the-loop LangGraph agent that turns a hiring request ("Data Analyst, Bangalore") into an evidence-backed talent market brief: how many jobs are open, what they pay, which skills employers want, and how hard the role will be to fill. Built for Joveo's Talent Market Scout Agent assessment.

It asks before guessing (clarifying questions, then an optional search-plan approval), pulls real postings from the Adzuna API, and produces a brief in which **every number is computed in Python from posting ids you can click through to**. The LLM extracts facts and writes prose; it never produces a count, median or percentile.

## Screenshots

> These were captured from the real UI, API and graph, with Claude and Adzuna replaced by stand-ins serving made-up Texas software-engineering postings (fictional employers, `example.com` links), because the machine that took them had no API access. The layout and behaviour are real; **the numbers are not market data.** Real briefs are in [`samples/`](samples/). To recapture against a live backend: `uv run --with playwright python scripts/screenshots.py`.

**The brief.** Rule-based hiring outlook, salary band (P25, median, P75 of disclosed pay) and the skills to lead the job description with.

![Market brief: outlook, salary band and skills](docs/screenshots/05-brief.png)

**Pause 1: clarifying questions.** "Engineer, Texas" is ambiguous, so the graph interrupts and waits; the timeline shows which node is paused.

![Clarifying questions card](docs/screenshots/02-clarify.png)

**Pause 2: search plan approval.** These are the model's own `search_jobs` tool calls; approve them or edit titles, location and date range.

![Search plan approval card](docs/screenshots/03-plan-approval.png)

**Live progress over SSE** while postings are fetched and read in parallel batches.

![Progress timeline during a run](docs/screenshots/04-progress.png)

<table>
<tr>
<td width="55%" valign="top"><b>Every insight</b> carries a confidence tag, the n behind it and expandable evidence linking to the postings.<br><br><img src="docs/screenshots/06-insights.png" alt="Insights with confidence tags and evidence"></td>
<td width="45%" valign="top"><b>Run notes</b>: questions and answers, searches run, the fetched → relevant funnel, retries, assumptions and handled errors, plus JSON and Markdown downloads.<br><br><img src="docs/screenshots/07-run-notes.png" alt="Run notes"></td>
</tr>
<tr>
<td valign="top"><b>Request form</b>, prefilled from remembered preferences.<br><br><img src="docs/screenshots/01-request.png" alt="Request form"></td>
<td valign="top"><b>On a phone</b>, the brief comes first.<br><br><img src="docs/screenshots/08-mobile.png" alt="Mobile view" width="260"></td>
</tr>
</table>

## What a run does

1. **Intake.** Role, location and optional seniority, work mode, currency and country go into typed graph state. Remembered preferences (currency, country) fill any blanks.
2. **Clarify (pause 1).** A model judges whether the request is specific enough. If not, the graph `interrupt()`s with 1 to 3 targeted questions and resumes on the same thread with the answers. Vague answers get one more round at most, then the run proceeds on stated assumptions.
3. **Plan (pause 2, optional).** The model is bound to the `search_jobs` tool and picks title variants, location, date range and exclusions as tool calls. You approve or edit them.
4. **Fetch, dedupe, filter.** Tool calls run against Adzuna with retries, backoff and a page cap. Postings are deduplicated by id and by normalised (title, company, location), and off-target titles are dropped by a cheap LLM check (title rules as fallback).
5. **Enough postings?** If fewer than 25 are relevant, broaden (step 1: title variants; step 2: wider location and 90-day window) and fetch again, at most twice, then continue with what was found and say so.
6. **Analyse.** Postings fan out with `Send` into parallel batches of 50. A fast model extracts skills, seniority, work mode and any pay written in the text. A failed batch is recorded and skipped, never fatal.
7. **Brief.** Python computes demand, recency, employers, pay (median, P25 to P75, n, disclosed share) and skills; a rule scores the hiring outlook; a model writes the summary and the one-line outlook reason through `with_structured_output`, with a check that it used no number it wasn't given.

## Architecture

<!-- graph:start -->
```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	load_prefs(load_prefs)
	assess(assess)
	clarify(clarify)
	plan(plan)
	review_plan(review_plan)
	fetch(fetch)
	filter(filter)
	broaden(broaden)
	extract_batch(extract_batch)
	analyse(analyse)
	write_brief(write_brief)
	finish(finish)
	__end__([<p>__end__</p>]):::last
	__start__ --> load_prefs;
	analyse --> write_brief;
	assess -.-> clarify;
	assess -.-> plan;
	broaden --> fetch;
	clarify --> assess;
	extract_batch --> analyse;
	fetch --> filter;
	filter -.-> analyse;
	filter -.-> broaden;
	filter -.-> extract_batch;
	load_prefs --> assess;
	plan -.-> fetch;
	plan -.-> review_plan;
	review_plan --> fetch;
	write_brief --> finish;
	finish --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```
<!-- graph:end -->

Generated from the compiled graph by `uv run python scripts/update_readme_graph.py`. Dotted edges are conditional; `filter -> extract_batch` is the `Send` fan-out.

```
scout/
  graph/state.py      typed state; every field commented with why it exists
  graph/nodes.py      one small function per node, no routing decisions
  graph/edges.py      all routing: clarify-or-plan, review-or-fetch, broaden-or-analyse (+ Send fan-out)
  graph/build.py      wiring, checkpointer + Store selection, Mermaid export
  tools/adzuna.py     Adzuna client (timeouts, 429/5xx backoff with jitter) and the @tool
  analysis/           pure Python: dedupe, skills, pay, stats, insights, outlook (unit tested)
  prompts/*.md        one prompt per file
  llm.py              model tiers + structured output with repair and fallback
  models.py           Pydantic schemas for every LLM output and the brief
  report.py           Markdown rendering, saving brief.json / brief.md
  api/                FastAPI + Server-Sent Events
  cli.py              terminal runner that handles both pauses
web/                  React + TypeScript + Vite + Tailwind single-page app
tests/                pytest, Adzuna and Claude replaced by fakes
samples/              real runs (see below)
```

Design decisions and the reasoning behind every threshold are in [DECISIONS.md](DECISIONS.md). The one-page write-up is [WRITEUP.md](WRITEUP.md) (also as a [PDF](docs/writeup.pdf)).

## Setup

Needs Python 3.12, [uv](https://docs.astral.sh/uv/) and Node 20+.

```bash
git clone https://github.com/<you>/market-scout && cd market-scout
uv sync
cp .env.example .env        # add ANTHROPIC_API_KEY, ADZUNA_APP_ID, ADZUNA_APP_KEY
```

Adzuna keys are free at https://developer.adzuna.com/. Without uv: `python -m venv .venv && pip install -e .` works too (dependencies are in `pyproject.toml`).

## Run

**CLI** (pauses are answered in the terminal):

```bash
uv run python -m scout "Data Analyst" "Bangalore"
uv run python -m scout "Engineer" "Texas"
uv run python -m scout "Backend Engineer" "London" --country gb --currency GBP --no-review
```

Flags: `--country`, `--currency`, `--seniority`, `--remote`, `--user` (whose preferences to load and save), `--no-review` (skip plan approval), `--yes` (approve the plan automatically), `--answer` (scripted answers; `keyword|keyword=answer` matches questions by keyword), `--thread` (resume a persisted run). Output lands in `runs/<thread>/` as `brief.json`, `brief.md` and `transcript.md`.

**API**

```bash
uv run uvicorn scout.api.app:app --reload --port 8000
```

| Method | Path | |
|---|---|---|
| POST | `/runs` | start a run, returns `{id}` |
| GET | `/runs/{id}/events` | SSE: node start/end, pause, done, error; `?after=n` replays from event n |
| POST | `/runs/{id}/resume` | answer a pause: `{"value": [...answers]}` or `{"value": {"approved": true}}` or `{"value": {"plan": [...]}}` |
| GET | `/runs/{id}` | status, pending pause, brief |
| GET | `/runs/{id}/brief.json`, `/brief.md` | downloads |
| GET | `/prefs/{user_id}` | remembered preferences |
| GET | `/graph` | Mermaid source of the compiled graph |

**UI**

```bash
cd web && npm install && npm run dev      # http://localhost:5173, talks to VITE_API_URL (default http://localhost:8000)
```

**Tests**

```bash
uv run pytest -q
```

They cover pay normalisation (hourly/daily/weekly/monthly to annual), percentiles, the outlier rule, skill merging, dedupe, Adzuna retries and paging, all three routing functions, and full graph runs with fake Claude and fake Adzuna: interrupt then resume, vague answers capped at two rounds, the fetch retry cap, plan editing, 400 postings across 8 parallel batches with one batch failing, the narrative number check and its repair, preferences across runs, Adzuna being down, and a paused run surviving a restart with SQLite.

## Sample runs

`samples/clear/` (Data Analyst, Bangalore) and `samples/ambiguous/` (Engineer, Texas) each hold `brief.json`, `brief.md`, `transcript.md` (questions, answers, plan approval) and `run.log`. They are produced by real API calls:

```bash
uv run python scripts/run_samples.py          # you answer the questions
uv run python scripts/run_samples.py --auto   # answers picked by keyword, see the script
```

## Deployment

**Backend (Docker, any container host: Render, Railway, Fly.io, Cloud Run).**

```bash
docker build -t market-scout .
docker run -p 8000:8000 --env-file .env -v scout-data:/data market-scout
```

The image runs with `SCOUT_PERSIST=true`: checkpoints and preferences go to SQLite on the `/data` volume, so a paused run survives a restart. It listens on `$PORT` if the host sets one. On Render: New > Web Service > this repo (Docker), add the three keys as environment variables, attach a disk at `/data`, and set `CORS_ORIGINS` to the frontend URL.

**Frontend (Vercel).** Import the repo, set the root directory to `web`, and add `VITE_API_URL=https://<your-backend>`. `web/vercel.json` already sets the Vite build and SPA rewrite. Or from the CLI: `cd web && npx vercel --prod`.

## Configuration

All settings come from environment variables; `.env.example` lists every one with a comment. The ones that change results: `SCOUT_MIN_RELEVANT` (25, the "enough postings" bar), `SCOUT_BATCH_SIZE` (50), `SCOUT_MAX_PAGES` (20), `SCOUT_REVIEW_PLAN` (true), and the three model names. Confidence thresholds, outlier fence and pay assumptions are constants in `scout/config.py`.

## Known limitations

- **Adzuna descriptions are truncated** (roughly the first 500 characters), so skills and pay written further down a posting are missed. Skill shares are a lower bound.
- **Demand, not supply.** Postings show how many employers are hiring, not how many candidates exist. The outlook is a demand-side proxy and the brief says so.
- **Disclosed pay is sparse in India**, so pay bands there often rest on a small n and get a Low or Medium tag. Adzuna's predicted salaries are reported separately and labelled as estimates.
- **Adzuna salaries are assumed annual.** Values that are implausible as annual pay (under about 2,000 USD or over 1.5M USD equivalent) are dropped and counted rather than guessed at.
- **Currency conversion uses a static table** (mid-2026 rates) and only applies when you ask for a currency other than the market's own.
- **Market volume is Adzuna's count for the first search**, which includes off-target matches; it shows scale, not the relevant count.
- **Adzuna country coverage**: only countries with an Adzuna endpoint (in, us, gb, au, ca, de, fr, nl, sg and others) work. Multi-country requests are not supported.
- **The API keeps run metadata in memory.** With `SCOUT_PERSIST=true` the graph state survives a restart and the API rebuilds a run from its checkpoint, but the live event log does not; a resumed client sees status, not past node events.
- **No auth.** The API trusts the `user_id` it is sent. Fine for a demo, not for production.
