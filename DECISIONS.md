# Decisions

Where the brief left room, this is what I chose and why. Numbers referenced here live in `scout/config.py`.

## Graph and state

- **State is a `TypedDict` of plain dicts and lists, not Pydantic objects.** Checkpoints serialise cleanly to SQLite and straight to JSON for the API; Pydantic validates at the edges (LLM output, the final brief) where it earns its keep.
- **Reducers only where branches really merge.** `facts`, `errors`, `qa`, `plan_log`, `broaden_log` use `add` because parallel `Send` workers or repeated loops append to them. Everything else overwrites. `assumptions` started as `add` and duplicated entries in practice (assess and analyse both wrote it), so it is now overwrite-only: assess owns the latest reading, analyse extends it.
- **Routing lives only in `edges.py`.** Nodes record facts (`clear`, `questions`, `broaden_step`, `relevant`); the three edge functions read them. That makes each decision one small tested function.
- **Assess and clarify are separate nodes.** `interrupt()` re-runs the whole node on resume, so the node that pauses must be cheap and side-effect free. Clarify only pauses and records answers; assess (the LLM call) runs again afterwards with the answers in context.
- **Clarify rounds capped at 2.** First round, plus one follow-up if answers are still vague. On the last round the prompt tells the model it must proceed and list its guesses as assumptions, and the edge enforces the cap regardless.
- **The planner is the tool caller.** The plan node binds `search_jobs` to the model with `tool_choice="any"`; its tool calls (validated and clamped in Python) are the plan. The fetch node executes them. This gives the plan-approval pause something concrete to show and edit, and keeps the model in charge of title variants, location and filters as the brief asks.
- **Plan approval is on by default, toggleable per request** (`review_plan`) and by `SCOUT_REVIEW_PLAN`. It only applies to the first plan; broadening runs without asking so the retry loop stays automatic.
- **Broadening: two retries, three moves.** The brief lists title variants, wider location and longer dates but allows two retries, so step 1 is title variants and step 2 combines wider location with a 90-day window. Step 2 enforces `max_days_old >= 60` in Python if the model under-shoots, and both steps fall back to a deterministic search if the model fails, so a retry always means something.
- **"Enough postings" = 25 relevant postings.** Below that, pay and skill shares swing too much on single postings. The check runs on relevant postings, not raw results, so 200 "Data Entry" hits don't count as enough "Data Analyst" evidence.
- **Page cap 20 per run (about 1,000 postings), 4 per tool call.** Bounds API cost and latency; fetching also stops issuing searches once it holds 2x the 150-posting target.

## Data accuracy

- **LLM extracts, Python computes.** Extraction returns per-posting facts only. Counts, shares, medians, percentiles, recency and employer ranks are computed in `analysis/`. Insight wording is templated from those numbers.
- **Narrative number guard.** The summary and outlook reason are the only free text. A check rejects any number not present in the computed facts (plus 0 to 10 and 25/30/50/75); the rejection is fed back for one repair, then the fallback model, then a templated summary.
- **Extraction batches of 50.** About 50 x 1,500 characters fits comfortably in a fast model's context with room for output; `Send` runs batches in parallel. A failed batch is logged and those postings still count for demand and Adzuna pay.
- **Relevance: LLM over unique titles, rules as fallback.** Classifying unique titles (not postings) keeps it to one cheap call per ~150 titles. If the call fails, a title is kept when it contains every meaningful word of the role or a planned variant.
- **Dedupe on id, then normalised (title, company, location).** Adzuna lists the same job from several boards under different ids.
- **Skills.** The prompt asks for canonical names; a synonym map then merges variants deterministically (Postgres/PostgreSQL, JS/JavaScript, k8s/Kubernetes, ...) and drops soft skills. Each skill counts once per posting.

## Pay

- **Disclosed means: Adzuna salary with `salary_is_predicted == "0"`, or pay written in the description.** Adzuna's own figure wins when both exist. `"1"` (Adzuna's estimate) is excluded from the disclosed share and the band, and reported separately as "predicted, not disclosed".
- **Annualisation:** hour x 2,080 (40h x 52w), day x 260, week x 52, month x 12. Adzuna salaries are treated as annual, per its API.
- **Midpoint of min and max** per posting, so a range counts once.
- **Two outlier rules.** (1) Plausibility: annual pay outside 2,000 to 1,500,000 USD-equivalent is a parse error (a "12 LPA" left as 12, an hourly rate read as annual) and is dropped and counted. (2) Tukey's far-out fence, Q1 - 3xIQR to Q3 + 3xIQR, applied when n >= 8. 1.5xIQR cuts too much of a naturally right-skewed pay curve.
- **One currency.** Default is the market's own (INR for `in`, USD for `us`, GBP for `gb`). If the user asks for another, a static mid-2026 rate table converts it and the brief says so.
- **Percentiles** use linear interpolation between closest ranks (numpy's default), so results can be checked in a spreadsheet.

## Confidence and outlook

- **Confidence by n:** High at 30+ postings, Medium at 10 to 29, Low under 10. 30 is the usual rule of thumb for a stable median; under 10, one posting moves a share by 10 points or more.
- **Downgrade one level for inconsistent evidence:** pay with (P75 - P25)/median above 0.6 drops a level. Adzuna-predicted pay is capped at Medium because it is an estimate.
- **Outlook heuristic** (`analysis/outlook.py`): points for market volume (>= 1,000: +2, >= 200: +1), freshness (>= 30% posted in 7 days: +1), employer breadth (top 5 < 25% of postings: +1), pay spread (>= 0.6: +1) and seniority (>= 50% senior/lead: +1). 0 to 1 Favourable, 2 to 3 Competitive, 4+ Hard to fill. It measures demand only, because postings say nothing about candidate supply; the brief says this. Outlook confidence is Low under 10 postings or with no market volume, High only with 30+ postings and pay data.

## Persistence and memory

- **MemorySaver by default; SQLite behind `SCOUT_PERSIST`.** The SQLite checkpointer and Store share one file but use separate connections; sharing one connection caused "cannot commit - no transaction is active" in testing.
- **Store keyed `("prefs", user_id)`.** Remembers country, currency and work mode from the last completed run and fills only blank fields next time. A remembered currency applies even if the country changes (a CSM in India may want everything in INR); the brief notes the conversion.
- **The UI identifies a user by a random id in localStorage.** No accounts; enough to demonstrate the Store.

## Models

- `claude-haiku-5-5` for extraction and relevance (high volume, simple), `claude-sonnet-5-5` for clarify, planning and the narrative (judgement), `claude-opus-5-5` as fallback only after a failed repair. All set by env var.
- Temperature 0 everywhere: the same request should give the same plan and questions.
- Structured output uses LangChain's default (forced tool calling) with `include_raw=True`, so parse errors are visible and can be fed back.

## API and UI

- **Runs execute in a background thread; SSE replays an append-only event log.** A client can disconnect and reconnect with `?after=n` without losing events. The stream ends at each pause; the client reopens it after resuming.
- **Interrupted nodes emit a `paused` event, not `end`,** because LangGraph re-runs the node on resume; otherwise the timeline would tick a step as done while it waits.
- **Errors never reach the UI as traces.** Nodes store errors in state (shown under "Problems handled"); anything unexpected is logged server-side and the UI gets one plain sentence.
- **The typeface is bundled (`@fontsource-variable/schibsted-grotesk`), not loaded from Google Fonts,** so the UI looks the same offline or behind a proxy. Tabular figures are applied only to numeric elements: this face also makes punctuation tabular, which put a visible gap before every comma when it was set page-wide.
