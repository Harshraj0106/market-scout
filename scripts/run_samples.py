"""Produce samples/ from REAL runs (real Adzuna + real Claude). Needs a filled-in .env.

    uv run python scripts/run_samples.py            # you answer the clarifying questions
    uv run python scripts/run_samples.py --auto     # answers chosen by keyword (below)

Each sample folder gets brief.json, brief.md, transcript.md (questions, answers, plan
approval) and run.log (the terminal output)."""

import contextlib
import io
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout import cli, config  # noqa: E402

# Keyword answers for the ambiguous run, matched against whatever the model asks.
AUTO = [
    "engineer|kind|type|discipline|field|domain=Software engineer (general software development, backend and full stack)",
    "city|state|statewide|area|metro|location|where=The whole state of Texas",
    "seniority|level|experience=All levels",
    "remote|onsite|on-site|hybrid=Any",
]

SAMPLES = [
    ("clear", ["Data Analyst", "Bangalore", "--country", "in", "--yes"]),
    ("ambiguous", ["Engineer", "Texas", "--yes"]),
]


class Tee(io.TextIOBase):
    def __init__(self, *outs):
        self.outs = outs

    def write(self, s):
        for o in self.outs:
            o.write(s)
        return len(s)


def main():
    auto = "--auto" in sys.argv
    for name, argv in SAMPLES:
        thread = f"sample-{name}"
        args = argv + ["--thread", thread, "--user", "samples"]
        if auto and name == "ambiguous":
            for a in AUTO:
                args += ["--answer", a]
        print(f"\n===== {name}: {' '.join(argv[:2])} =====")
        log = io.StringIO()
        with contextlib.redirect_stdout(Tee(sys.__stdout__, log)):
            code = cli.main(args)
        if code != 0:
            sys.exit(f"{name} run failed (exit {code}); nothing copied.")
        out = ROOT / "samples" / name
        out.mkdir(parents=True, exist_ok=True)
        for f in ("brief.json", "brief.md", "transcript.md"):
            shutil.copy(config.RUNS_DIR / thread / f, out / f)
        (out / "run.log").write_text(log.getvalue(), encoding="utf-8")
        print(f"-> samples/{name}/")


if __name__ == "__main__":
    main()
