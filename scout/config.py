"""Settings and tunable constants. Everything numeric that shapes a brief lives here
so it can be read (and argued about) in one place. DECISIONS.md explains the values."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _flag(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# --- models ---
FAST_MODEL = os.getenv("SCOUT_FAST_MODEL", "claude-haiku-5-5")  # batch extraction, relevance
SMART_MODEL = os.getenv("SCOUT_SMART_MODEL", "claude-sonnet-5-5")  # clarify, plan, brief
FALLBACK_MODEL = os.getenv("SCOUT_FALLBACK_MODEL", "claude-opus-5-5")  # after a failed repair
LLM_TIMEOUT = _int("SCOUT_LLM_TIMEOUT", 90)

# --- adzuna ---
ADZUNA_APP_ID = os.getenv("ADZUNA_APP_ID", "")
ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY", "")
ADZUNA_TIMEOUT = _int("ADZUNA_TIMEOUT", 15)
ADZUNA_MAX_ATTEMPTS = 4  # per HTTP request, covers 429 / 5xx / timeouts
PER_PAGE = 50  # Adzuna's maximum results_per_page
MAX_PAGES_PER_CALL = 4  # one tool call never pages past this
MAX_PAGES_TOTAL = _int("SCOUT_MAX_PAGES", 20)  # hard cap for the whole run (~1000 postings)

# --- graph behaviour ---
MAX_CLARIFY_ROUNDS = 2  # first round + one follow-up if answers are still vague
MAX_BROADEN = 2  # retries of the fetch loop, per the brief
MIN_RELEVANT = _int("SCOUT_MIN_RELEVANT", 25)  # "enough postings" threshold
TARGET_POSTINGS = _int("SCOUT_TARGET_POSTINGS", 150)  # stop paging once we have this many
BATCH_SIZE = _int("SCOUT_BATCH_SIZE", 50)
REVIEW_PLAN = _flag("SCOUT_REVIEW_PLAN", True)  # second interrupt: approve/edit the plan

# --- persistence ---
PERSIST = _flag("SCOUT_PERSIST", False)  # SqliteSaver + SqliteStore instead of in-memory
DB_PATH = os.getenv("SCOUT_DB", "scout.db")
RUNS_DIR = Path(os.getenv("SCOUT_RUNS_DIR", "runs"))

# --- confidence thresholds (n = postings behind an insight) ---
HIGH_N = 30  # at least this many postings -> High, unless evidence is inconsistent
MEDIUM_N = 10  # 10..29 -> Medium, below 10 -> Low
WIDE_SPREAD = 0.6  # pay (P75-P25)/median above this counts as inconsistent -> downgrade

# --- pay normalisation ---
HOURS_PER_YEAR = 2080  # 40h x 52w
DAYS_PER_YEAR = 260  # 5d x 52w
WEEKS_PER_YEAR = 52
MONTHS_PER_YEAR = 12
OUTLIER_IQR_K = 3.0  # Tukey's "far out" fence; 1.5 drops too much of a skewed pay curve
