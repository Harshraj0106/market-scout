"""Every routing decision in the graph. Nodes compute facts; these functions read them
and pick the next step, so the control flow can be read (and tested) in one file."""

from langgraph.types import Send

from scout import config


def route_after_assess(state) -> str:
    """Decision 1: is the request clear enough to search?"""
    if state.get("clear"):
        return "plan"
    if state.get("clarify_rounds", 0) >= config.MAX_CLARIFY_ROUNDS:
        return "plan"  # asked enough; assess has recorded its assumptions
    return "clarify" if state.get("questions") else "plan"


def route_after_plan(state) -> str:
    """Optional second pause: let the user approve or edit the searches."""
    want = state["request"].get("review_plan")
    want = config.REVIEW_PLAN if want is None else want
    return "review_plan" if want and not state.get("plan_approved") else "fetch"


def route_after_filter(state):
    """Decision 2: enough relevant postings? If not, broaden (max twice), else analyse.

    Analysis fans out: one Send per batch so batches run in parallel and a large pull
    (200+ postings) never has to fit in one context window."""
    relevant = state.get("relevant", [])
    short = len(relevant) < config.MIN_RELEVANT
    retries_left = state.get("broaden_step", 0) < config.MAX_BROADEN
    pages_left = state.get("pages", 0) < config.MAX_PAGES_TOTAL
    if short and retries_left and pages_left:
        return "broaden"
    if not relevant:
        return "analyse"  # nothing to extract; the brief will say evidence is missing
    role = state["request"]["role"]
    size = max(1, config.BATCH_SIZE)
    return [Send("extract_batch", {"batch": relevant[i:i + size], "batch_no": i // size + 1, "role": role})
            for i in range(0, len(relevant), size)]
