"""Regenerate the Mermaid diagram in README.md from the compiled graph, so the picture
can't drift from the code. Run after changing nodes or edges."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout.graph.build import mermaid  # noqa: E402

readme = ROOT / "README.md"
text = readme.read_text(encoding="utf-8")
block = f"<!-- graph:start -->\n```mermaid\n{mermaid().strip()}\n```\n<!-- graph:end -->"
new, n = re.subn(r"<!-- graph:start -->.*?<!-- graph:end -->", block, text, flags=re.S)
if not n:
    sys.exit("README.md has no <!-- graph:start --> / <!-- graph:end --> markers")
readme.write_text(new, encoding="utf-8")
print("README graph updated")
