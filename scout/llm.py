"""Model access. Two tiers (fast for bulk extraction, smart for judgement calls) plus a
fallback model, all chosen by env var. `structured` is the one place LLM output is
validated: parse -> one repair attempt with the validation error -> fallback model."""

import logging

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel

from scout import config

log = logging.getLogger("scout.llm")


def get_llm(kind: str = "smart", max_tokens: int = 4096):
    name = {"fast": config.FAST_MODEL, "smart": config.SMART_MODEL,
            "fallback": config.FALLBACK_MODEL}[kind]
    return ChatAnthropic(model=name, max_tokens=max_tokens, temperature=0,
                         default_request_timeout=config.LLM_TIMEOUT, max_retries=2)


class LLMFailed(Exception):
    pass


def structured(schema: type[BaseModel], prompt: str, kind: str = "smart",
               max_tokens: int = 4096, check=None) -> BaseModel:
    """Call a model and return a validated `schema` instance.

    `check(obj) -> str | None` adds a semantic check on top of the schema (e.g. "the
    summary used a number we never gave it"); a returned string counts as a failure
    and is fed back in the repair attempt just like a validation error.
    """
    errors = []
    for tier in (kind, "fallback"):
        try:
            llm = get_llm(tier, max_tokens).with_structured_output(schema, include_raw=True)
        except Exception as e:  # bad model name, missing key
            errors.append(f"{tier}: {e}")
            continue
        msgs = [HumanMessage(prompt)]
        for attempt in range(2):  # first try + one repair
            try:
                out = llm.invoke(msgs)
            except Exception as e:  # network / API error: no point repairing, move tiers
                errors.append(f"{tier}: {type(e).__name__}: {e}")
                break
            obj, err = out.get("parsed"), out.get("parsing_error")
            if obj is not None and err is None:
                problem = check(obj) if check else None
                if not problem:
                    return obj
                err = problem
            if obj is None and err is None:
                err = "no structured output returned"
            errors.append(f"{tier} attempt {attempt + 1}: {str(err)[:200]}")
            log.warning("structured output rejected (%s): %s", tier, err)
            raw = out.get("raw")
            msgs = [HumanMessage(prompt)]
            if isinstance(raw, AIMessage) and not raw.tool_calls:
                msgs.append(raw)  # plain-text answer: show it back so the model can fix it
            msgs.append(HumanMessage(
                f"Your previous answer was rejected: {str(err)[:600]}\n"
                f"Answer again, fixing exactly that problem, as a valid {schema.__name__}."))
    raise LLMFailed("; ".join(errors))
