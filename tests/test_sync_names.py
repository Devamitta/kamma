"""Every tool gets the procedure as `kamma` and the rules as `kamma-rules`."""

from __future__ import annotations

from pathlib import Path

import pytest

from test_sync_targets import run_sync

PROCEDURE_MARK = "exactly two stops in this flow"
RULES_MARK = "Spec gate — files on disk"

PROCEDURES = [
    ".claude/commands/kamma.md",
    ".gemini/skills/kamma/SKILL.md",
    ".opencode/commands/kamma.md",
    ".codex/skills/kamma/SKILL.md",
    ".kilocode/skills/kamma/SKILL.md",
    ".agents/skills/kamma/SKILL.md",
]
RULES = [
    f"{root}/skills/kamma-rules/SKILL.md"
    for root in (".claude", ".gemini", ".opencode", ".codex", ".kilocode", ".agents")
]


@pytest.fixture(scope="module")
def home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("home")
    (path / ".opencode" / "commands").mkdir(parents=True)
    result = run_sync(path)
    assert result.returncode == 0, result.stdout + result.stderr
    return path


@pytest.mark.parametrize("installed", PROCEDURES)
def test_kamma_is_the_procedure(home: Path, installed: str) -> None:
    assert PROCEDURE_MARK in (home / installed).read_text(encoding="utf-8")


@pytest.mark.parametrize("installed", RULES)
def test_kamma_rules_is_the_rules_skill(home: Path, installed: str) -> None:
    text = (home / installed).read_text(encoding="utf-8")
    assert RULES_MARK in text
    assert "name: kamma-rules\n" in text


def test_claude_gets_the_workflow_template(home: Path) -> None:
    assert (home / ".claude/templates/kamma/workflow.md").is_file()


def test_a_link_to_the_rules_no_longer_hides_the_command(tmp_path: Path) -> None:
    source = Path(__file__).resolve().parent.parent / "skills" / "kamma"
    link = tmp_path / ".claude" / "skills" / "kamma"
    link.parent.mkdir(parents=True)
    link.symlink_to(source)

    result = run_sync(tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert not link.is_symlink()
    assert (source / "SKILL.md").is_file()


@pytest.mark.parametrize("root", [".gemini", ".kilocode"])
@pytest.mark.parametrize("linked", ["folder", "file"])
def test_the_procedure_is_not_written_through_a_link(
    tmp_path: Path, root: str, linked: str
) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    source = elsewhere / "SKILL.md"
    source.write_text("mine\n", encoding="utf-8")
    skill = tmp_path / root / "skills" / "kamma"
    if linked == "folder":
        skill.parent.mkdir(parents=True)
        skill.symlink_to(elsewhere)
    else:
        skill.mkdir(parents=True)
        (skill / "SKILL.md").symlink_to(source)

    result = run_sync(tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert source.read_text(encoding="utf-8") == "mine\n"
    assert PROCEDURE_MARK in (skill / "SKILL.md").read_text(encoding="utf-8")


def test_a_real_skill_folder_holding_the_rules_is_kept(tmp_path: Path) -> None:
    skill = tmp_path / ".claude" / "skills" / "kamma" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: kamma-rules\n---\nmine\n", encoding="utf-8")

    result = run_sync(tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert skill.read_text(encoding="utf-8").endswith("mine\n")
