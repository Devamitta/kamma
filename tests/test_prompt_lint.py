"""The prompt lint fails on each fault it claims to find."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    for name in ("commands", "skills", "scripts"):
        shutil.copytree(ROOT / name, tmp_path / name)
    for name in ("README.md", "AGENTS.md"):
        shutil.copy(ROOT / name, tmp_path / name)
    return tmp_path


def lint(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(repo / "scripts" / "prompt_lint.py"), str(repo)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_the_real_prompts_pass(repo: Path) -> None:
    result = lint(repo)

    assert result.returncode == 0, result.stdout + result.stderr


def test_a_skipped_list_number_fails(repo: Path) -> None:
    with (repo / "commands" / "handoff.md").open("a", encoding="utf-8") as file:
        file.write("\n## 9.0 END\n\n1. one\n3. three\n")

    result = lint(repo)

    assert result.returncode == 1
    assert "list number" in result.stdout


@pytest.mark.parametrize(
    "old, new",
    [("Codex CLI, omp", "Codex CLI"), ("Codex CLI, omp", "Codex CLI, omp, Pi")],
    ids=["missing", "extra"],
)
def test_a_wrong_tool_list_fails(repo: Path, old: str, new: str) -> None:
    edit(repo / "README.md", old, new)

    result = lint(repo)

    assert result.returncode == 1
    assert "tool list" in result.stdout


def test_a_broken_include_is_reported(repo: Path) -> None:
    with (repo / "commands" / "handoff.md").open("a", encoding="utf-8") as file:
        file.write("\n<!-- include: nope -->\n")

    result = lint(repo)

    assert result.returncode == 1
    assert "missing shared rule file" in result.stdout


def test_an_oversized_prompt_fails(repo: Path) -> None:
    with (repo / "commands" / "handoff.md").open("a", encoding="utf-8") as file:
        file.write("\n" + "x" * 20_000 + "\n")

    result = lint(repo)

    assert result.returncode == 1
    assert "size limit" in result.stdout
