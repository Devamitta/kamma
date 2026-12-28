"""Tests for hooks/kamma_gate.py.

The gate is driven as a subprocess with JSON on stdin — the same path Claude Code
uses. Importing spec_gate() directly would prove the plumbing, not the behaviour
the hook is installed for.

Every test runs with HOME redirected into tmp_path. The hook keeps its quick-run
markers under ~/.cache/kamma/, and a leaked marker on a real repo path would
silently switch the gate off.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
GATE = REPO_ROOT / "hooks" / "kamma_gate.py"
SESSION = "test-session-0001"


@pytest.fixture(autouse=True)
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)
    return home


def run_gate(
    cwd: Path,
    tool_name: str = "Write",
    tool_input: dict | None = None,
    session_id: str = SESSION,
    subcommand: str = "spec-gate",
) -> tuple[str, int]:
    """Run the gate with a PreToolUse-shaped payload. Returns (stdout, returncode)."""
    payload = {
        "session_id": session_id,
        "cwd": str(cwd),
        "hook_event_name": "PreToolUse",
        "tool_name": tool_name,
        "tool_input": tool_input if tool_input is not None else {},
    }
    return run_gate_raw(json.dumps(payload), subcommand)


def run_gate_raw(raw: str, subcommand: str = "spec-gate") -> tuple[str, int]:
    proc = subprocess.run(
        [sys.executable, str(GATE), subcommand],
        input=raw,
        capture_output=True,
        text=True,
    )
    return proc.stdout, proc.returncode


def is_denied(stdout: str) -> bool:
    if not stdout.strip():
        return False
    data = json.loads(stdout)
    decision = data.get("hookSpecificOutput", {}).get("permissionDecision")
    return decision == "deny"


def deny_reason(stdout: str) -> str:
    return json.loads(stdout)["hookSpecificOutput"]["permissionDecisionReason"]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A scratch repo with kamma set up and an empty threads directory."""
    root = tmp_path / "repo"
    (root / "kamma" / "threads").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text("x = 1\n")
    return root


def make_thread(repo: Path, name: str, files: tuple[str, ...]) -> Path:
    d = repo / "kamma" / "threads" / name
    d.mkdir(parents=True)
    for f in files:
        (d / f).write_text(f"# {f}\n")
    return d


@pytest.fixture
def half_repo(repo: Path) -> Path:
    """A repo whose only thread has spec.md and no plan.md: the case the gate enforces."""
    make_thread(repo, "20260914_halfdone", ("spec.md",))
    return repo


def quick(repo: Path, subcommand: str) -> int:
    return subprocess.run([sys.executable, str(GATE), subcommand], cwd=repo).returncode


# --- a repo that does not use kamma ----------------------------------------


def test_repo_without_kamma_is_untouched(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    stdout, rc = run_gate(
        tmp_path, "Write", {"file_path": str(tmp_path / "src" / "app.py")}
    )
    assert stdout == ""
    assert rc == 0


def test_shell_write_in_a_repo_without_kamma_is_untouched(tmp_path: Path) -> None:
    """The no-kamma bail must cover the Bash branch too, not just file edits."""
    stdout, rc = run_gate(tmp_path, "Bash", {"command": "gh label delete old-label"})
    assert stdout == ""
    assert rc == 0


# --- an empty threads directory passes on purpose --------------------------


def test_empty_threads_lets_a_write_through(repo: Path) -> None:
    """Finalize deletes the thread before it comments on and closes the issue.

    A deny here would block Kamma's own finalize, so the gate leaves it alone.
    """
    stdout, rc = run_gate(repo, "Write", {"file_path": str(repo / "src" / "app.py")})
    assert rc == 0
    assert stdout == ""


@pytest.mark.parametrize(
    "command", ["gh issue close 42", "gh issue comment 42 --body hi"]
)
def test_finalize_can_comment_and_close_after_the_thread_is_archived(
    repo: Path, command: str
) -> None:
    """Finalize writes the marker first, so its own post and close still pass."""
    assert quick(repo, "finalize-on") == 0
    stdout, rc = run_gate(repo, "Bash", {"command": command})
    assert rc == 0
    assert stdout == ""


@pytest.mark.parametrize(
    "command",
    [
        "gh issue close 42",
        "gh issue comment 42 --body hi",
        "gh issue edit 42 --add-label bug",
        "gh label delete old-label",
        "gh api -X DELETE repos/owner/repo/labels/bug",
    ],
)
def test_no_thread_and_no_finalize_marker_denies_a_shell_write(
    repo: Path, command: str
) -> None:
    """The 2026-09-14 incident: many `gh` writes with no thread at all."""
    stdout, rc = run_gate(repo, "Bash", {"command": command})
    assert rc == 0
    assert is_denied(stdout)


def test_no_thread_deny_message_names_both_ways_out(repo: Path) -> None:
    stdout, _ = run_gate(repo, "Bash", {"command": "gh issue close 42"})
    reason = deny_reason(stdout)
    assert "/kamma:1-plan" in reason
    assert "/kamma:quick" in reason


def test_no_thread_still_lets_a_read_only_shell_command_through(repo: Path) -> None:
    stdout, rc = run_gate(repo, "Bash", {"command": "gh issue list"})
    assert rc == 0
    assert stdout == ""


def test_finalize_marker_expires_after_five_minutes(
    repo: Path, isolated_home: Path
) -> None:
    assert quick(repo, "finalize-on") == 0
    markers = list((isolated_home / ".cache" / "kamma").glob("finalize-*"))
    assert len(markers) == 1
    stdout, _ = run_gate(repo, "Bash", {"command": "gh issue close 42"})
    assert not is_denied(stdout), (
        "the fresh marker must allow it, or expiry proves nothing"
    )
    old = markers[0].stat().st_mtime - 301
    os.utime(markers[0], (old, old))
    stdout, _ = run_gate(repo, "Bash", {"command": "gh issue close 42"})
    assert is_denied(stdout)


def test_finalize_marker_belongs_to_one_session(repo: Path) -> None:
    """Another agent in the same tree must not borrow this session's marker."""
    assert quick(repo, "finalize-on") == 0
    stdout, _ = run_gate(repo, "Bash", {"command": "gh issue close 42"})
    assert not is_denied(stdout), "the owning session must be allowed"
    stdout, _ = run_gate(
        repo, "Bash", {"command": "gh issue close 42"}, session_id="other-session"
    )
    assert is_denied(stdout)


def test_finalize_marker_without_a_session_id_is_repo_wide(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Known trade-off: a host that hides the session id gets a shared marker.

    The quick marker works the same way. This test pins the behaviour so a change
    to it is a decision, not an accident.
    """
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    assert quick(repo, "finalize-on") == 0
    stdout, _ = run_gate(
        repo, "Bash", {"command": "gh issue close 42"}, session_id="any-session"
    )
    assert not is_denied(stdout)


def finalize_on(repo: Path, number: str | None = None) -> int:
    args = [sys.executable, str(GATE), "finalize-on"] + ([number] if number else [])
    return subprocess.run(args, cwd=repo).returncode


@pytest.mark.parametrize(
    "command",
    [
        "gh issue close 42",
        "gh issue comment 42 --body 'fixed; checked | passed && done'",
        'gh issue comment 42 --body "line one\nline two"',
        "gh issue comment 42 --body 'Fixed `parse()` and `$(not run)`'",
        "gh issue comment 42 --body 'fixes #42, costs $5'",
        'gh issue comment 42 --body "line one\n# heading"',
    ],
)
def test_marker_with_a_number_allows_comment_and_close_on_that_issue(
    repo: Path, command: str
) -> None:
    assert finalize_on(repo, "42") == 0
    stdout, _ = run_gate(repo, "Bash", {"command": command})
    assert not is_denied(stdout)


@pytest.mark.parametrize(
    "command",
    [
        "gh issue close 43",
        "gh issue delete 42",
        "gh issue edit 42 --add-label x",
        "gh label delete old-label",
        "gh issue close 42 && gh issue delete 9",
        "gh issue close 42; gh issue delete 9",
        "gh issue close 42 | tee out.txt",
        "gh issue close 42\ngh issue delete 9",
        'gh issue comment 42 --body "$(gh issue delete 9)"',
        'gh issue comment 42 --body "`gh issue delete 9`"',
        """gh issue comment 42 --body "${x#'"'}"; gh issue delete 9 #'""",
        "gh issue close 42 > out.txt",
        "gh issue close 42 -c a#b; gh issue delete 9",
        "gh issue close 42 # it's\ngh issue delete 9 # it's",
        "gh issue close 42 -c $'\\'' ; gh issue delete 9 #'",
        "git push --force origin main",
    ],
)
def test_marker_with_a_number_allows_nothing_else(repo: Path, command: str) -> None:
    """The marker covers finalize's two commands on one issue, not every write."""
    assert finalize_on(repo, "42") == 0
    stdout, _ = run_gate(repo, "Bash", {"command": command})
    assert is_denied(stdout)


def test_marker_does_not_unlock_a_file_edit_in_a_half_made_thread(
    half_repo: Path,
) -> None:
    assert finalize_on(half_repo, "42") == 0
    stdout, _ = run_gate(half_repo, "Write", {"file_path": str(half_repo / "a.py")})
    assert is_denied(stdout)


def test_finalize_can_post_while_another_thread_is_half_made(half_repo: Path) -> None:
    """A second session may be mid-plan. That must not block this finalize."""
    assert finalize_on(half_repo, "42") == 0
    stdout, _ = run_gate(half_repo, "Bash", {"command": "gh issue close 42"})
    assert not is_denied(stdout)
    stdout, _ = run_gate(half_repo, "Bash", {"command": "gh label delete old-label"})
    assert is_denied(stdout)


@pytest.mark.parametrize(
    "command",
    [
        "gh -R owner/repo issue close 42",
        "gh --repo owner/repo issue close 42",
        "gh --repo=owner/repo issue close 42",
        "gh issue --repo owner/repo close 42",
        "gh -R owner/repo label delete old-label",
        "gh -R owner/repo pr merge 7",
    ],
)
def test_a_gh_flag_before_the_subcommand_does_not_hide_a_write(
    half_repo: Path, command: str
) -> None:
    stdout, _ = run_gate(half_repo, "Bash", {"command": command})
    assert is_denied(stdout)


@pytest.mark.parametrize(
    "command",
    [
        "gh issue list",
        "gh -R owner/repo issue list --label close",
        "gh issue view 42 --repo owner/repo",
        "gh pr checkout 7",
    ],
)
def test_a_gh_flag_does_not_make_a_read_look_like_a_write(
    half_repo: Path, command: str
) -> None:
    stdout, _ = run_gate(half_repo, "Bash", {"command": command})
    assert not is_denied(stdout)


def test_kamma_without_a_threads_folder_is_gated_like_an_empty_one(
    tmp_path: Path,
) -> None:
    (tmp_path / "kamma").mkdir()
    stdout, _ = run_gate(tmp_path, "Bash", {"command": "gh issue close 42"})
    assert is_denied(stdout)
    stdout, _ = run_gate(tmp_path, "Write", {"file_path": str(tmp_path / "a.py")})
    assert not is_denied(stdout)


def test_finalize_on_says_so_when_it_cannot_write_the_marker(
    repo: Path, tmp_path: Path
) -> None:
    not_a_folder = tmp_path / "file"
    not_a_folder.write_text("x")
    proc = subprocess.run(
        [sys.executable, str(GATE), "finalize-on", "42"],
        cwd=repo,
        env={**os.environ, "HOME": str(not_a_folder)},
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert "could not write the finalize marker" in proc.stderr


def test_half_made_thread_deny_text_does_not_urge_deleting_it(repo: Path) -> None:
    make_thread(repo, "20260914_halfdone", ("spec.md",))
    stdout, _ = run_gate(repo, "Write", {"file_path": str(repo / "src" / "app.py")})
    assert "delete the thread directory" not in deny_reason(stdout)


def test_incomplete_thread_deny_message_names_the_thread(repo: Path) -> None:
    make_thread(repo, "20260914_halfdone", ("spec.md",))
    stdout, _ = run_gate(repo, "Write", {"file_path": str(repo / "src" / "app.py")})
    reason = deny_reason(stdout)
    assert "20260914_halfdone" in reason
    assert "plan.md" in reason


# --- the pull request permit -----------------------------------------------


def test_no_thread_denies_a_pull_request_and_names_the_permit(repo: Path) -> None:
    stdout, _ = run_gate(repo, "Bash", {"command": "gh pr create --fill"})
    reason = deny_reason(stdout)
    assert "pr-on" in reason
    assert "--body-file" in reason


def test_other_denied_writes_do_not_name_the_permit(repo: Path) -> None:
    stdout, _ = run_gate(repo, "Bash", {"command": "gh pr merge 7"})
    assert "pr-on" not in deny_reason(stdout)


@pytest.mark.parametrize(
    "command",
    [
        "gh pr create --fill",
        "gh pr create --title 'fix: a; b' --body-file /tmp/body.md",
        "gh pr create --title x --body 'uses `code` && more\nline two'",
        "gh pr create --title x --body ''",
        "gh pr create --title x --body 'set ${HOME} first'",
        "gh pr new --fill",
    ],
)
def test_permit_allows_exactly_one_pull_request(repo: Path, command: str) -> None:
    assert quick(repo, "pr-on") == 0
    stdout, _ = run_gate(repo, "Bash", {"command": command})
    assert not is_denied(stdout)
    stdout, _ = run_gate(repo, "Bash", {"command": command})
    assert is_denied(stdout), "the permit must be used up"


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 7",
        "gh pr close 7",
        "gh issue close 42",
        "gh label delete old-label",
        "gh pr create --fill && gh pr merge 7",
        "gh pr create --fill; gh issue delete 9",
        "gh pr create --fill | tee out.txt",
        "gh pr create --fill\ngh issue delete 9",
        'gh pr create --title x --body "$(gh issue delete 9)"',
        # To bash, the quotes inside `${...}` are part of the pattern, so the
        # `;` is live. A plain quote tracker reads it as quoted text.
        """gh pr create --title "${x#'"'}"; gh issue delete 9 #'""",
    ],
)
def test_permit_allows_nothing_else_and_is_not_used_up(
    repo: Path, command: str
) -> None:
    assert quick(repo, "pr-on") == 0
    stdout, _ = run_gate(repo, "Bash", {"command": command})
    assert is_denied(stdout)
    stdout, _ = run_gate(repo, "Bash", {"command": "gh pr create --fill"})
    assert not is_denied(stdout)


def test_permit_expires_after_five_minutes(repo: Path, isolated_home: Path) -> None:
    assert quick(repo, "pr-on") == 0
    markers = list((isolated_home / ".cache" / "kamma").glob("pr-*"))
    assert len(markers) == 1
    old = markers[0].stat().st_mtime - 301
    os.utime(markers[0], (old, old))
    stdout, _ = run_gate(repo, "Bash", {"command": "gh pr create --fill"})
    assert is_denied(stdout)


def test_permit_belongs_to_one_session(repo: Path) -> None:
    assert quick(repo, "pr-on") == 0
    command = {"command": "gh pr create --fill"}
    stdout, _ = run_gate(repo, "Bash", command, session_id="other-session")
    assert is_denied(stdout)
    stdout, _ = run_gate(repo, "Bash", command)
    assert not is_denied(stdout)


def test_finalize_marker_does_not_cover_a_pull_request(repo: Path) -> None:
    assert finalize_on(repo, "42") == 0
    stdout, _ = run_gate(repo, "Bash", {"command": "gh pr create --fill"})
    assert is_denied(stdout)


def test_pr_on_says_so_when_it_cannot_write_the_marker(
    repo: Path, tmp_path: Path
) -> None:
    not_a_folder = tmp_path / "file"
    not_a_folder.write_text("x")
    proc = subprocess.run(
        [sys.executable, str(GATE), "pr-on"],
        cwd=repo,
        env={**os.environ, "HOME": str(not_a_folder)},
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert "could not write the pull request marker" in proc.stderr


def test_quick_off_also_ends_the_permit(repo: Path) -> None:
    """A quick run is never gated, so the gate cannot use the permit up there."""
    assert quick(repo, "quick-on") == 0
    assert quick(repo, "pr-on") == 0
    assert quick(repo, "quick-off") == 0
    stdout, _ = run_gate(repo, "Bash", {"command": "gh pr create --fill"})
    assert is_denied(stdout)


def test_denied_pull_request_says_where_the_repo_option_goes(repo: Path) -> None:
    assert quick(repo, "pr-on") == 0
    stdout, _ = run_gate(repo, "Bash", {"command": "gh -R owner/repo pr create"})
    assert "after `gh pr create`" in deny_reason(stdout)
    command = {"command": "gh pr create -R owner/repo --fill"}
    stdout, _ = run_gate(repo, "Bash", command)
    assert not is_denied(stdout)


@pytest.mark.parametrize("group", ["issue", "pr", "release", "repo", "gist"])
def test_the_new_alias_of_create_is_a_write(repo: Path, group: str) -> None:
    stdout, _ = run_gate(repo, "Bash", {"command": f"gh {group} new x"})
    assert is_denied(stdout)


# --- a thread nobody approved ----------------------------------------------


def make_unapproved_thread(repo: Path) -> None:
    """The shape `commands/_shared/leftovers-gate.md` tells finalize to write."""
    d = make_thread(repo, "20261201_a_leftovers", ("spec.md", "plan.md"))
    (d / "spec.md").write_text(
        "> **Not approved:** confirm with the user before you start.\n\n# Leftovers\n"
    )


def test_an_unapproved_thread_does_not_unlock_a_shell_write(repo: Path) -> None:
    make_unapproved_thread(repo)
    stdout, _ = run_gate(repo, "Bash", {"command": "gh issue delete 5"})
    assert is_denied(stdout)


def test_deny_for_an_unapproved_thread_names_it_and_the_way_on(repo: Path) -> None:
    make_unapproved_thread(repo)
    stdout, _ = run_gate(repo, "Bash", {"command": "gh issue delete 5"})
    reason = deny_reason(stdout)
    assert "20261201_a_leftovers" in reason
    assert "/kamma:2-do" in reason


@pytest.mark.parametrize(
    "line",
    ["\ufeff> **Not approved:** x", " > **Not approved:** x", ">**not approved:** x"],
)
def test_a_hand_edited_marker_still_counts(repo: Path, line: str) -> None:
    d = make_thread(repo, "20261201_a_leftovers", ("spec.md", "plan.md"))
    (d / "spec.md").write_text(line + "\n", encoding="utf-8")
    stdout, _ = run_gate(repo, "Bash", {"command": "gh issue delete 5"})
    assert is_denied(stdout)


def test_an_approved_thread_beside_an_unapproved_one_unlocks_it(repo: Path) -> None:
    make_unapproved_thread(repo)
    make_thread(repo, "20261210_b", ("spec.md", "plan.md"))
    stdout, _ = run_gate(repo, "Bash", {"command": "gh issue delete 5"})
    assert not is_denied(stdout)


def test_an_unapproved_thread_does_not_block_a_file_edit(repo: Path) -> None:
    make_unapproved_thread(repo)
    stdout, _ = run_gate(repo, "Write", {"file_path": str(repo / "src" / "app.py")})
    assert not is_denied(stdout)


def test_a_spec_that_only_mentions_the_marker_counts_as_approved(repo: Path) -> None:
    d = make_thread(repo, "20261228_c", ("spec.md", "plan.md"))
    (d / "spec.md").write_text("A line that starts with `> **Not approved:**`.\n")
    stdout, _ = run_gate(repo, "Bash", {"command": "gh issue delete 5"})
    assert not is_denied(stdout)


# --- hole 2: shell commands are never checked ------------------------------


def test_shell_write_command_is_denied(repo: Path) -> None:
    """A destructive external write must be gated like a file edit."""
    make_thread(repo, "20260914_halfdone", ("spec.md",))
    stdout, rc = run_gate(repo, "Bash", {"command": "gh label delete old-label"})
    assert rc == 0
    assert is_denied(stdout), "a shell write command must be gated like a file edit"


# --- paired allow cases ----------------------------------------------------


def test_write_inside_kamma_is_allowed_when_the_thread_is_incomplete(
    half_repo: Path,
) -> None:
    """The gate must not deadlock: the agent has to be able to write the thread."""
    target = half_repo / "kamma" / "threads" / "20260921_new" / "spec.md"
    stdout, rc = run_gate(half_repo, "Write", {"file_path": str(target)})
    assert rc == 0
    assert stdout == "", "writing the thread that unblocks the gate must be allowed"


def test_file_edit_is_allowed_when_a_complete_thread_exists(repo: Path) -> None:
    make_thread(repo, "20260921_done", ("spec.md", "plan.md"))
    stdout, rc = run_gate(repo, "Write", {"file_path": str(repo / "src" / "app.py")})
    assert rc == 0
    assert stdout == ""


def test_shell_write_is_allowed_when_a_complete_thread_exists(repo: Path) -> None:
    make_thread(repo, "20260921_done", ("spec.md", "plan.md"))
    stdout, rc = run_gate(repo, "Bash", {"command": "gh label delete old-label"})
    assert rc == 0
    assert stdout == ""


def test_target_outside_the_repo_is_ignored(half_repo: Path, tmp_path: Path) -> None:
    outside = tmp_path / "somewhere-else.txt"
    stdout, rc = run_gate(half_repo, "Write", {"file_path": str(outside)})
    assert rc == 0
    assert stdout == ""


# --- path handling ---------------------------------------------------------


def test_a_relative_target_resolves_against_the_payload_cwd(half_repo: Path) -> None:
    stdout, _ = run_gate(half_repo, "Write", {"file_path": "src/app.py"})
    assert is_denied(stdout), "a relative path must be resolved, not skipped"


def test_a_relative_target_inside_kamma_is_allowed(half_repo: Path) -> None:
    stdout, _ = run_gate(half_repo, "Write", {"file_path": "kamma/threads/x/spec.md"})
    assert stdout == ""


def test_a_dotdot_escape_out_of_kamma_is_still_denied(half_repo: Path) -> None:
    stdout, _ = run_gate(half_repo, "Write", {"file_path": "kamma/../src/app.py"})
    assert is_denied(stdout), "a .. path must be judged on where it lands"


def test_notebook_path_is_read_like_a_file_path(half_repo: Path) -> None:
    stdout, _ = run_gate(
        half_repo,
        "NotebookEdit",
        {"notebook_path": str(half_repo / "src" / "nb.ipynb")},
    )
    assert is_denied(stdout), "NotebookEdit is in the matcher and must be gated"


# --- the shell denylist ----------------------------------------------------

WATCHED = [
    "gh issue create --title x",
    "gh issue edit 42 --add-label bug",
    "gh issue delete 42",
    "gh issue close 42",
    "gh issue reopen 42",
    "gh issue transfer 42 owner/other",
    "gh issue comment 42 --body hi",
    "gh label create nu --color ff0000",
    "gh label delete old-label",
    "gh label edit bug --description x",
    "gh label clone owner/other",
    "gh pr create --fill",
    "gh pr merge 7 --squash",
    "gh pr close 7",
    "gh pr edit 7 --title x",
    "gh pr review 7 --approve",
    "gh release create v1.0",
    "gh release delete v1.0",
    "gh release upload v1.0 dist/app.zip",
    "gh repo create owner/repo",
    "gh repo delete owner/repo",
    "gh repo rename newname",
    "gh project item-create 1 --title x",
    "gh project item-edit --id X --field-id Y",
    "gh project field-create 1 --name Priority",
    "gh project item-delete 1 --id X",
    "gh secret set TOKEN",
    "gh variable delete FOO",
    "gh gist create notes.md",
    "gh workflow run deploy.yml",
    "gh run cancel 12345",
    "gh cache delete abc",
    "gh alias set co 'pr checkout'",
    # -X with and without a space, and the --method=VALUE spelling.
    "gh api -X DELETE repos/owner/repo/labels/bug",
    "gh api -XDELETE repos/owner/repo/labels/bug",
    "gh api --method POST repos/owner/repo/issues",
    "gh api --method=POST repos/owner/repo/issues",
    "gh api repos/owner/repo/issues -f title=hello",
    "gh api graphql -f query='mutation { addLabel { id } }'",
    "gh api graphql --input mutation-body.json",
    "gh api graphql -F query=@body.graphql",
    # A long command split across lines with a trailing backslash.
    "gh api \\\n  -X DELETE repos/owner/repo/labels/bug",
    "curl -X POST https://example.com/api",
    "curl -XPOST https://example.com/api",
    "curl --request DELETE https://example.com/api",
    "curl --request=DELETE https://example.com/api",
    # curl POSTs for these with no -X at all.
    "curl -d name=x https://example.com/api",
    "curl --data-binary @body.json https://example.com/api",
    "curl --data-urlencode a=b https://example.com/api",
    "curl -F file=@x.png https://example.com/upload",
    "curl --form file=@x.png https://example.com/upload",
    "curl -T file.txt https://example.com/upload",
    "curl --upload-file f https://example.com/x",
    "git push --force origin main",
    "git push -f",
    "git push --delete origin oldbranch",
    "npm publish",
    "uv publish",
    "cargo publish",
    "twine upload dist/*",
]

NOT_WATCHED = [
    "gh issue list",
    "gh issue view 42",
    "gh label list",
    "gh pr view 7",
    "gh pr list --state open",
    "gh release list",
    "gh repo view",
    "gh run list",
    "gh workflow list",
    "gh api repos/owner/repo/labels",
    "gh api /repos/owner/repo --jq .name",
    # A read-only call whose OUTPUT is piped into something using -F.
    "gh api repos/owner/repo/issues | grep -F bug",
    "gh api graphql -f query='query { viewer { login } }'",
    # curl -f is --fail and -t is a telnet option; neither writes.
    "curl -f https://example.com/read.json",
    "curl https://example.com/x",
    "curl -s -o out.json https://example.com/x",
    "git push origin main",
    "git status --short",
    "git log --oneline -5",
    "ls -la",
    "cat README.md",
    "grep -rn foo src/",
    "just test",
    "uv run pytest",
]


@pytest.mark.parametrize("command", WATCHED)
def test_watched_shell_commands_are_denied(half_repo: Path, command: str) -> None:
    stdout, rc = run_gate(half_repo, "Bash", {"command": command})
    assert rc == 0
    assert is_denied(stdout), f"expected the gate to watch: {command}"


@pytest.mark.parametrize("command", NOT_WATCHED)
def test_read_only_shell_commands_are_ignored(half_repo: Path, command: str) -> None:
    stdout, rc = run_gate(half_repo, "Bash", {"command": command})
    assert rc == 0
    assert stdout == "", f"the gate must stay silent on: {command}"


# --- the /kamma:quick exemption --------------------------------------------


def test_quick_marker_suppresses_the_deny(half_repo: Path) -> None:
    assert quick(half_repo, "quick-on") == 0
    try:
        stdout, rc = run_gate(
            half_repo, "Write", {"file_path": str(half_repo / "src" / "app.py")}
        )
        assert rc == 0
        assert stdout == "", "/kamma:quick is the no-spec path and is never gated"
        stdout, _ = run_gate(
            half_repo, "Bash", {"command": "gh label delete old-label"}
        )
        assert stdout == "", "/kamma:quick is never gated for shell writes either"
    finally:
        quick(half_repo, "quick-off")


def test_quick_off_restores_the_deny(half_repo: Path) -> None:
    try:
        quick(half_repo, "quick-on")
        quick(half_repo, "quick-off")
        stdout, _ = run_gate(
            half_repo, "Write", {"file_path": str(half_repo / "src" / "app.py")}
        )
        assert is_denied(stdout)
    finally:
        quick(half_repo, "quick-off")


def test_quick_marker_does_not_leak_to_another_session(half_repo: Path) -> None:
    """Two agents share one tree. One session's quick run must not ungate the other."""
    assert quick(half_repo, "quick-on") == 0
    try:
        stdout, _ = run_gate(
            half_repo,
            "Write",
            {"file_path": str(half_repo / "src" / "app.py")},
            session_id="a-different-session",
        )
        assert is_denied(stdout), (
            "the exemption must be scoped to the session that set it"
        )
    finally:
        quick(half_repo, "quick-off")


def test_quick_on_from_a_subdirectory_still_marks_the_repo(half_repo: Path) -> None:
    """quick-on walks up to the repo root, so it cannot orphan its own marker."""
    assert quick(half_repo / "src", "quick-on") == 0
    try:
        stdout, _ = run_gate(
            half_repo, "Write", {"file_path": str(half_repo / "src" / "app.py")}
        )
        assert stdout == ""
    finally:
        quick(half_repo / "src", "quick-off")


def test_an_expired_quick_marker_does_not_suppress_the_deny(half_repo: Path) -> None:
    assert quick(half_repo, "quick-on") == 0
    try:
        sys.path.insert(0, str(REPO_ROOT / "hooks"))
        try:
            import kamma_gate

            marker = kamma_gate.quick_marker_path(half_repo.resolve(), SESSION)
            assert marker.is_file()
            stale = marker.stat().st_mtime - (kamma_gate.QUICK_MARKER_TTL_SECONDS + 60)
            os.utime(marker, (stale, stale))
        finally:
            sys.path.pop(0)
        stdout, _ = run_gate(
            half_repo, "Write", {"file_path": str(half_repo / "src" / "app.py")}
        )
        assert is_denied(stdout), "an abandoned quick run must not disable the gate"
    finally:
        quick(half_repo, "quick-off")


# --- the hook must never raise ---------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "not json at all",
        "[1, 2, 3]",
        '"a string"',
        "{}",
        '{"cwd": "/definitely/does/not/exist"}',
    ],
)
def test_malformed_input_exits_quietly(raw: str) -> None:
    stdout, rc = run_gate_raw(raw)
    assert rc == 0
    assert stdout == ""


def test_missing_tool_input_exits_quietly(half_repo: Path) -> None:
    stdout, rc = run_gate_raw(json.dumps({"cwd": str(half_repo), "tool_name": "Write"}))
    assert rc == 0
    assert stdout == ""


def test_bash_payload_with_no_command_exits_quietly(half_repo: Path) -> None:
    stdout, rc = run_gate(half_repo, "Bash", {})
    assert rc == 0
    assert stdout == ""


def test_tool_input_of_the_wrong_type_exits_quietly(half_repo: Path) -> None:
    stdout, rc = run_gate_raw(
        json.dumps({"cwd": str(half_repo), "tool_name": "Bash", "tool_input": "oops"})
    )
    assert rc == 0
    assert stdout == ""


def test_a_huge_command_does_not_hang_the_gate(half_repo: Path) -> None:
    """The patterns must stay linear — a hook that hangs blocks the tool call."""
    import time

    command = "gh api graphql " + ("x" * 2_000_000)
    started = time.monotonic()
    stdout, rc = run_gate(half_repo, "Bash", {"command": command})
    assert time.monotonic() - started < 10
    assert rc == 0
    assert stdout == ""


# --- heredoc bodies are data, not commands ---------------------------------

HEREDOC_ALLOWED = [
    # A commit message that merely names a watched command. This blocked real
    # commits before the fix.
    "git commit -F - <<'MSGEOF'\nfix: the gate\n- covers gh, curl and git push --force\nMSGEOF\n",
    # Writing a document that quotes a watched command.
    "cat > notes.md <<'EOF'\nrun gh label delete old-label\nEOF\n",
    "cat > notes.md <<EOF\ngh issue edit 42 --add-label bug\nEOF\n",
    "cat > notes.md <<-EOF\nnpm publish\n\tEOF\n",
    # A double-quoted delimiter, with a watched command quoted in the body.
    'cat > body.md <<"END"\ncurl -X POST https://x/y\nEND\n',
]

HEREDOC_DENIED = [
    # `<<` as a left shift is not a heredoc, so what follows is still scanned.
    "python3 -c 'x = 1 << 2' ; gh label delete old-label",
    # A watched command before a heredoc.
    "gh label delete old-label && cat > n.md <<'EOF'\nhi\nEOF\n",
    # A watched command after the heredoc terminator.
    "cat > n.md <<'EOF'\nhi\nEOF\ngh label delete old-label",
    # The heredoc body is ignored, but the command feeding it is a write in its
    # own right and is still denied.
    'gh issue comment 1 --body-file - <<"END"\nhello\nEND\n',
]


@pytest.mark.parametrize("command", HEREDOC_ALLOWED)
def test_a_heredoc_body_is_not_scanned(half_repo: Path, command: str) -> None:
    stdout, rc = run_gate(half_repo, "Bash", {"command": command})
    assert rc == 0
    assert stdout == "", f"a heredoc body is data, not a command: {command!r}"


@pytest.mark.parametrize("command", HEREDOC_DENIED)
def test_commands_around_a_heredoc_are_still_scanned(
    half_repo: Path, command: str
) -> None:
    stdout, rc = run_gate(half_repo, "Bash", {"command": command})
    assert rc == 0
    assert is_denied(stdout), f"expected the gate to watch: {command!r}"


# --- started from a subfolder ------------------------------------------------


@pytest.mark.parametrize(
    "tool_name, tool_input",
    [
        ("Bash", {"command": "gh issue close 4"}),
        ("Edit", {"file_path": "app.py"}),
    ],
    ids=["shell-write", "file-edit"],
)
def test_the_gate_works_from_a_subfolder(
    half_repo: Path, tool_name: str, tool_input: dict
) -> None:
    stdout, rc = run_gate(half_repo / "src", tool_name, tool_input)
    assert rc == 0
    assert is_denied(stdout)


def test_a_folder_that_merely_contains_a_kamma_folder_is_not_the_root(
    half_repo: Path,
) -> None:
    """`skills/kamma/` in this repo is a skill, not a Kamma setup."""
    (half_repo / "skills" / "kamma").mkdir(parents=True)
    stdout, rc = run_gate(half_repo / "skills", "Edit", {"file_path": "app.py"})
    assert rc == 0
    assert is_denied(stdout)


def test_the_stop_hook_works_from_a_subfolder(repo: Path) -> None:
    thread = make_thread(repo, "20261226_done", ("spec.md",))
    (thread / "plan.md").write_text("- [x] 1.1 Done\n")

    _, rc = run_gate(repo / "src", subcommand="stop-gate")

    assert rc == 2


# --- a checkout of this repo is not a project's kamma folder -----------------


@pytest.fixture
def beside_checkout(tmp_path: Path) -> Path:
    """A folder holding a Kamma checkout and a project that does not use Kamma."""
    work = tmp_path / "work"
    (work / "kamma" / "scripts").mkdir(parents=True)
    (work / "kamma" / "scripts" / "sync.py").write_text("")
    (work / "project" / "src").mkdir(parents=True)
    return work


@pytest.mark.parametrize(
    "folder",
    ["project", "project/src", "."],
    ids=["project", "project-subfolder", "containing-folder"],
)
def test_a_kamma_checkout_does_not_gate_its_neighbours(
    beside_checkout: Path, folder: str
) -> None:
    stdout, rc = run_gate(
        beside_checkout / folder, "Bash", {"command": "gh issue close 4"}
    )
    assert rc == 0
    assert stdout == ""


# --- searches ----------------------------------------------------------------


@pytest.mark.parametrize(
    "command",
    ["rg 'gh issue close' commands/", "gh gist clone abc"],
)
def test_a_search_or_a_gist_clone_is_allowed(half_repo: Path, command: str) -> None:
    stdout, rc = run_gate(half_repo, "Bash", {"command": command})
    assert rc == 0
    assert stdout == ""


@pytest.mark.parametrize(
    "command",
    [
        "rg x && gh issue close 4",
        "rg x; gh issue close 4",
        "rg -l x | xargs gh issue close 4",
        "for i in $(rg -l x); do gh issue close $i; done",
        'rg "$(gh issue close 4)"',
        "rg x # it's\ngh issue close 4",
        "rg x # it's\ngh issue close 4 # it's",
        "rg issue#4 notes.md; gh issue close 4",
        "rg $'\\'' ; gh issue close 4 #'",
        "git grep -lO'gh issue close 4' x",
        "git grep --open='gh issue close 4' x",
        "rg --hostname-bin 'gh issue close 4' x",
        "grep --filter='*:gh issue close 4' x",
        "grep --pager='gh issue close 4' x",
        "grep --view='gh issue close 4' x",
        "git grep --${opt:-open-files-in-pager}='gh issue close 4' x",
        "git grep --{open-files-in-pager,no-color}='gh issue close 4' x",
    ],
    ids=[
        "and",
        "semicolon",
        "pipe",
        "loop",
        "substitution",
        "after-comment",
        "between-comments",
        "hash-inside-a-word",
        "ansi-c-quote",
        "clustered-pager-flag",
        "shortened-pager-flag",
        "rg-hostname-command",
        "ugrep-filter",
        "ugrep-pager",
        "ugrep-view",
        "variable-expansion",
        "brace-expansion",
    ],
)
def test_a_write_next_to_a_search_is_denied(half_repo: Path, command: str) -> None:
    stdout, rc = run_gate(half_repo, "Bash", {"command": command})
    assert rc == 0
    assert is_denied(stdout), f"expected the gate to watch: {command!r}"
