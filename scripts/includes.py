"""Expand shared-rule markers in command prompts.

This stays apart from sync.py because the prompt lint runs without sync's
dependencies.
"""

from __future__ import annotations

import re
from pathlib import Path

LOOKS_LIKE_MARKER = re.compile(r"^[ \t]*<!--\s*include\b.*$", re.MULTILINE)
MARKER = re.compile(r"^([ \t]*)<!-- include: ([a-z0-9-]+) -->$", re.MULTILINE)


def expand_includes(text: str, shared_dir: Path) -> str:
    """Replace each marker line with its shared file, at the marker's indent.

    A missing shared file raises, so that no prompt installs with a rule gone.
    """

    def insert(match: re.Match[str]) -> str:
        indent, name = match.groups()
        path = shared_dir / f"{name}.md"
        if not path.is_file():
            raise ValueError(f"missing shared rule file: {path}")
        lines = path.read_text(encoding="utf-8").rstrip("\n").split("\n")
        return "\n".join(indent + line if line else "" for line in lines)

    result = MARKER.sub(insert, text)
    left = LOOKS_LIKE_MARKER.search(result)
    if left:
        raise ValueError(f"include marker not expanded: {left[0].strip()!r}")
    return result
