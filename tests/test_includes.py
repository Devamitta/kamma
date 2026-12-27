"""Shared rules are inserted into every installed prompt."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from test_sync_targets import run_sync

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from includes import expand_includes  # noqa: E402


def test_the_indent_of_the_marker_applies_to_every_line(tmp_path: Path) -> None:
    (tmp_path / "rule.md").write_text("one\n\n  two\n", encoding="utf-8")

    result = expand_includes("a\n   <!-- include: rule -->\nb\n", tmp_path)

    assert result == "a\n   one\n\n     two\nb\n"


def test_a_missing_shared_file_stops(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="missing shared rule file"):
        expand_includes("<!-- include: gone -->\n", tmp_path)


def test_no_installed_file_holds_a_marker(tmp_path: Path) -> None:
    result = run_sync(tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    installed = list(tmp_path.rglob("*.md"))
    assert installed
    assert [
        str(path)
        for path in installed
        if "<!-- include:" in path.read_text(encoding="utf-8")
    ] == []


@pytest.mark.parametrize(
    "line",
    ["<!-- include: rule --> ", "<!--include: rule -->", "<!-- include: my_rule -->"],
    ids=["trailing-space", "no-space", "underscore"],
)
def test_a_mistyped_marker_stops(tmp_path: Path, line: str) -> None:
    (tmp_path / "rule.md").write_text("one\n", encoding="utf-8")

    with pytest.raises(ValueError, match="marker"):
        expand_includes(f"{line}\n", tmp_path)


def test_a_marker_inside_a_shared_file_stops(tmp_path: Path) -> None:
    (tmp_path / "rule.md").write_text("<!-- include: rule -->\n", encoding="utf-8")

    with pytest.raises(ValueError, match="marker"):
        expand_includes("<!-- include: rule -->\n", tmp_path)
