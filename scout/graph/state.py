"""Graph state. Plain dicts/lists (not Pydantic objects) so every checkpoint serialises
cleanly to SQLite and to the API as JSON. Fields with `add` reducers accumulate across
nodes (and across parallel Send branches); everything else is overwritten."""

from operator import add
from typing import Annotated, TypedDict


class State(TypedDict, total=False):
    # --- intake ---
    request: dict  # HiringRequest as a dict; refined in place as clarify answers come in
    prefs: dict  # what the Store remembered for this user, so the run notes can show what was applied

    # --- clarify (HITL #1) ---
    clear: bool  # assess node's verdict; read only by the route_after_assess edge
    questions: list[str]  # questions waiting to be asked; the clarify node interrupts with these
    clarify_rounds: int  # rounds already asked; capped at MAX_CLARIFY_ROUNDS so vague answers can't loop forever
    qa: Annotated[list[dict], add]  # every question with the user's answer, for the run notes
    assumptions: list[str]  # guesses made instead of asking; assess rewrites it each round (latest reading wins),
    #                         analyse appends currency notes. Overwrite, not add, so re-assessing can't duplicate.

    # --- plan (HITL #2) ---
    plan: list[dict]  # search_jobs calls chosen by the model (or edited by the user), executed by fetch
    plan_log: Annotated[list[dict], add]  # every call ever executed, so the brief shows the full search trail
    plan_approved: bool  # set by the review node so a resume never re-asks

    # --- fetch loop ---
    postings: list[dict]  # deduplicated postings from all fetches so far
    fetched: int  # raw results received before dedupe, for run notes
    duplicates: int  # how many results dedupe threw away
    pages: int  # Adzuna pages used so far; enforces MAX_PAGES_TOTAL across retries
    market_volume: int  # Adzuna's total `count` for the first search: market size, not our sample size
    verdicts: dict  # title -> relevant? cached so a re-fetch only classifies new titles
    relevant: list[dict]  # postings that passed the relevance check; what gets analysed
    dropped: int  # postings filtered out as off-target
    broaden_step: int  # retries used; route_after_filter stops broadening at MAX_BROADEN
    broaden_log: Annotated[list[str], add]  # what each broadening step changed, for run notes

    # --- analysis ---
    facts: Annotated[list[dict], add]  # per-posting LLM extraction, appended by parallel batch workers
    stats: dict  # numbers computed in Python from relevant postings + facts
    outlook: dict  # rating + signals from the heuristic; the LLM only writes the reason

    # --- output ---
    brief: dict  # final MarketBrief as a dict
    errors: Annotated[list[str], add]  # every survived failure; shown in run notes instead of crashing


class BatchInput(TypedDict):
    """What one parallel extraction worker receives through Send."""
    batch: list[dict]  # up to BATCH_SIZE postings
    batch_no: int  # for error messages
    role: str  # context for the extraction prompt
