# Sample runs

These must come from real API calls, so they are generated rather than written:

```bash
uv run python scripts/run_samples.py          # answer the clarifying questions yourself
uv run python scripts/run_samples.py --auto   # keyword answers, see AUTO in the script
```

That creates:

- `clear/` – "Data Analyst, Bangalore": goes straight through (plan approved automatically)
- `ambiguous/` – "Engineer, Texas": triggers the clarifying pause

Each folder: `brief.json`, `brief.md`, `transcript.md` (questions asked, answers given, plan approval) and `run.log` (terminal output).
