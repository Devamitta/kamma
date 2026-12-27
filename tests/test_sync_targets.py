"""Run scripts/sync.py as a subprocess against an empty temporary home."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def run_sync(home: Path) -> subprocess.CompletedProcess[str]:
    env = {
        name: value
        for name, value in os.environ.items()
        if name
        not in (
            "USERPROFILE",
            "HOMEDRIVE",
            "HOMEPATH",
            "APPDATA",
            "LOCALAPPDATA",
        )
    }
    env["HOME"] = str(home)
    env["USERPROFILE"] = str(home)
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "sync.py"), "--create"],
        env=env,
        capture_output=True,
        text=True,
    )


def test_create_succeeds_in_empty_home(tmp_path: Path) -> None:
    result = run_sync(tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr


def snapshot(directory: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


@pytest.mark.parametrize(
    "content",
    [b'{"model": "x",', b'["not", "an", "object"]\n'],
    ids=["broken-json", "list"],
)
def test_unusable_claude_settings_are_left_alone(
    tmp_path: Path, content: bytes
) -> None:
    claude = tmp_path / ".claude"
    stale = claude / "commands" / "kamma" / "old.md"
    stale.parent.mkdir(parents=True)
    stale.write_text("old\n", encoding="utf-8")
    (claude / "settings.json").write_bytes(content)
    before = snapshot(claude)

    result = run_sync(tmp_path)

    assert result.returncode == 1, result.stdout + result.stderr
    assert snapshot(claude) == before
