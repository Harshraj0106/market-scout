# Demo walkthrough (2–3 minutes)

## Talk track

**0:00 – 0:20 · What it is.** Open the UI with a finished "Data Analyst, Bangalore" brief. "This turns a hiring request into a market brief a CSM can hand a client. The thing I cared most about: every number on this page is computed in Python from real postings, and each insight links to them." Expand one evidence list.

**0:20 – 0:50 · The graph.** Show the Mermaid diagram in the README, then `scout/graph/build.py`. "Twelve small nodes. The dotted edges are the decisions: clarify or plan, review or fetch, broaden or analyse. All routing lives in `edges.py`; nodes never decide where to go." Open `edges.py`, point at `route_after_filter`: broaden while under 25 relevant postings and fewer than 2 retries, otherwise fan out with `Send`.

**0:50 – 1:10 · State.** Open `graph/state.py`. "Every field says why it exists. Reducers only where parallel workers or loops append, like `facts` and `errors`."

**1:10 – 1:45 · Human in the loop, live.** Start "Engineer, Texas" in the UI. Timeline runs, then the clarify card appears. "That's `interrupt()` in the `clarify` node. It's separate from `assess` because LangGraph re-runs the interrupted node on resume, so the pausing node has to be cheap." Answer, then the plan card appears. "These are the model's own `search_jobs` tool calls. I can edit them." Edit one title, run it.

**1:45 – 2:20 · Accuracy.** While it runs, open `analysis/pay.py`: predicted salaries excluded from disclosed pay, hourly to annual at 2,080 hours, the plausibility and 3xIQR outlier rules. Then `nodes.write_brief`: the number guard that rejects any number the model wasn't given, with one repair, then a fallback model.

**2:20 – 2:45 · Result and robustness.** Back in the UI: outlook, salary band, confidence chips, "How this brief was made" with questions, searches, retries and problems handled. "If Adzuna rate-limits, a batch fails or answers are vague, it shows up here instead of crashing." Mention `uv run pytest`: interrupt/resume, retry cap, 400 postings with a failed batch, all with fakes.

## Files to have open, in order

1. README.md (diagram)
2. scout/graph/build.py
3. scout/graph/edges.py
4. scout/graph/state.py
5. scout/graph/nodes.py (`clarify`, `plan`/`_tool_calls`, `write_brief`)
6. scout/analysis/pay.py and outlook.py
7. tests/test_graph.py

## Likely interview questions

**Why are assess and clarify separate nodes?** On resume LangGraph re-executes the node that called `interrupt()` from the top. If the LLM call lived in the same node, every resume would call the model again and could ask different questions.

**How does resume find the right run?** The checkpointer stores state per `thread_id`. Resuming is `graph.invoke(Command(resume=value), {"configurable": {"thread_id": ...}})`; the interrupt returns `value` inside the node. With SQLite it works across restarts.

**Where does the model actually choose tools?** In `plan` and `broaden`: `bind_tools([search_jobs], tool_choice="any")`. Its tool calls are validated and clamped (`_clean_call`), shown for approval, and executed by `fetch`.

**How do you know the numbers are right?** The LLM never produces a number. It extracts per-posting facts; `analysis/` computes everything and is unit tested; insight sentences are templates over those values; the narrative is checked for unknown numbers. Each insight carries n and posting ids.

**Why 25 postings as "enough", and the confidence thresholds?** Under ~25 a single posting moves shares by 4+ points. Confidence: 30+ High (stable median), 10–29 Medium, under 10 Low, one level down for a wide pay spread. All constants in `config.py`, reasoning in DECISIONS.md.

**What does `salary_is_predicted` change?** "1" means Adzuna estimated it. Those are excluded from disclosed share and the band, and reported separately with an "estimate" label.

**What happens with 1,000 postings?** Page cap of 20 bounds fetching; relevant postings are split into batches of 50 and sent in parallel with `Send`; results merge through the `facts` add-reducer before `analyse`.

**What if one batch fails?** `extract_batch` catches it, records the error, and returns nothing for that batch. Those postings still count for demand and Adzuna pay; the run notes say how many lost skill data.

**What if Claude returns malformed output?** `llm.structured`: validation error fed back for one repair, then the fallback model; callers have deterministic fallbacks (search as typed, title rules, templated summary).

**How is the outlook decided?** A points rule in `analysis/outlook.py`: market volume, 7-day freshness, employer breadth, pay spread, seniority mix. The LLM only writes the one-line reason. It's a demand-side proxy because postings don't show candidate supply.

**What's the weakest part?** Truncated Adzuna descriptions undercount skills, and Indian postings rarely disclose pay, so bands there often carry Low or Medium confidence.

**What does the Store remember?** Country, currency and work mode per user id, applied only to blank fields on the next run.
