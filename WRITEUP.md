# Market Scout: write-up

Harshraj · Joveo AI Enablement Intern assessment · [github.com/Harshraj0106/market-scout](https://github.com/Harshraj0106/market-scout)

## Architecture

```
load_prefs → assess ⇄ clarify → plan → [review_plan] → fetch → filter ⇄ broaden
                                                                  ↓ Send × N
                                      finish ← write_brief ← analyse ← extract_batch
```

One LangGraph `StateGraph`: twelve small nodes and three routing functions, all in `edges.py`, so every decision is one tested function. State is a `TypedDict` of plain dicts with a comment on every field; it checkpoints cleanly to SQLite and serialises straight to the API. Reducers (`add`) appear only where parallel workers or loops append (`facts`, `errors`, `qa`, `plan_log`).

The core design choice: **the LLM does language, Python does numbers.** Models judge ambiguity, choose searches as `search_jobs` tool calls (`bind_tools`), judge title relevance, extract per-posting skills, seniority, work mode and stated pay, and write two sentences. Every count, share, median and percentile is computed in `analysis/` and unit tested. Insight text is templated from those numbers with posting ids attached, and the narrative goes through `with_structured_output` plus a check that rejects any number it wasn't given (one repair, then a fallback model, then a template). Output accuracy is the heaviest-weighted criterion, so I made correctness structural rather than prompt-dependent. Extraction fans out with `Send` in batches of 50; a failed batch costs skill data for 50 postings, not the run. Haiku handles bulk extraction, Sonnet the judgement calls, and Opus is used only after a failed repair.

## Human in the loop

- **Pause 1, clarify.** `assess` decides whether the request is specific enough. If not, `clarify` calls `interrupt()` with 1–3 targeted questions ("software, civil, mechanical or electrical?", "all of Texas or one city?"). `Command(resume=answers)` on the same `thread_id` continues from the checkpoint, and `assess` re-runs with the answers. Vague answers get one more round; after that the run proceeds and lists its assumptions in the brief.
- **Pause 2, plan approval.** The model's own tool calls are shown for approval or editing; edits are validated and clamped before `fetch` runs them.
- **Why two nodes, not one.** LangGraph re-executes the interrupted node from the top on resume, so the pausing node must be cheap and side-effect free. The LLM call lives in `assess`.
- **Persistence.** `MemorySaver` by default; `SqliteSaver` plus `SqliteStore` with `SCOUT_PERSIST=1`, tested by resuming a paused run from a fresh graph instance. The CLI asks in the terminal; the web UI shows inline cards and reopens its SSE stream after resuming. The Store remembers currency and country per user.

## Failure modes

**Seen while building and testing**

- An `add` reducer on `assumptions`, combined with a node returning the full list, printed every assumption twice. The UI's duplicate-key warning caught it, and a test now pins it.
- The SQLite checkpointer and Store sharing one connection failed intermittently ("cannot commit - no transaction is active"). Separate connections fixed it.
- Interrupted nodes were shown as finished, because the task stream emits an end event for them. They now emit a distinct `paused` event.
- When disclosed pay mixes sources (Adzuna annual figures and hourly rates in descriptions), the distribution can turn bimodal. The 3×IQR fence doesn't remove a second cluster, so confidence is downgraded and the brief says pay varies widely. That is honest, but not a fix.

**Known weaknesses on live data**

- Adzuna returns truncated descriptions, so skill shares are a lower bound.
- Indian postings rarely disclose pay, so Bangalore bands often rest on a small n and carry Low or Medium confidence.
- Adzuna's market `count` includes off-target matches; it shows scale, not demand for this exact role.
- The outlook sees demand only (open postings), never candidate supply, and says so.
- Relevance and extraction quality are unmeasured: there is no labelled set yet, so near-variant titles may be dropped or near-misses kept.

## What's next

1. A hand-labelled set of about 200 postings to measure relevance and extraction precision and recall, run in CI.
2. Fuller posting text where terms allow, to fix skill undercounting.
3. A supply-side signal (such as candidate profile counts) so the outlook isn't demand-only.
4. A per-query Adzuna cache and live FX rates.
5. Auth and a durable run registry in the API, then a public deployment.
