"""Each prompt lives in its own .md file so it can be read and diffed on its own.
Placeholders use $name (string.Template) so JSON braces in prompts never break."""

from functools import cache
from pathlib import Path
from string import Template

_DIR = Path(__file__).parent


@cache
def _raw(name: str) -> str:
    return (_DIR / f"{name}.md").read_text(encoding="utf-8")


def render(name: str, **kw) -> str:
    return Template(_raw(name)).safe_substitute(**kw)
