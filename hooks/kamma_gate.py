#!/usr/bin/env python3
"""Kamma Claude Code hooks: spec-gate (PreToolUse) and stop-gate (Stop).

Repo-agnostic: reads `cwd` from stdin and checks that directory for a kamma/
setup. Exits 0 silently wherever kamma is not in use. Never raises — a hook
that crashes must not turn into a blocked tool call.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import sys
import time
from pathlib import Path

LOOP_MARKER = "> **Thread type:** Loop (standing thread)"

# Older finalize runs wrote this line into leftovers threads. It must start a line, since
# a spec about the marker itself mentions it in running text.
UNAPPROVED_MARKER = re.compile(
    r"^[ \t]*>[ \t]*\*\*not approved:\*\*", re.MULTILINE | re.IGNORECASE
)

# A /kamma:quick run marks itself here. The marker expires so an abandoned run
# cannot leave the gate switched off forever.
QUICK_MARKER_TTL_SECONDS = 4 * 60 * 60

# Finalize deletes the thread and only then posts to GitHub. It writes this
# marker first, so its own post and close pass. Five minutes is far longer than
# those two commands need and short enough that a stray marker does not linger.
FINALIZE_MARKER_TTL_SECONDS = 5 * 60

# A pull request comes after finalize, when the thread is already gone. The user
# asks for it, the agent sets this marker, and one `gh pr create` uses it up.
PR_MARKER_TTL_SECONDS = 5 * 60

# Used when the host exposes no session id to the shell.
SHARED_SESSION_KEY = "shared"

# Shell commands that write to a live external system. The gate treats these
# like a file edit. Read-only commands (`gh issue list`, `gh api` with no write
# flag) deliberately match nothing. This list is a treadmill and is meant to be
# extended rather than made clever.
_GH_WRITE_SUBCOMMANDS = (
    r"issue\s+(create|new|edit|delete|close|reopen|transfer|comment|lock|unlock|pin|unpin)",
    r"label\s+(create|delete|edit|clone)",
    r"pr\s+(create|new|merge|close|edit|reopen|comment|review|ready)",
    r"release\s+(create|new|delete|edit|upload)",
    r"repo\s+(create|new|delete|rename|edit|fork|archive|unarchive)",
    r"project\s+(create|delete|edit|close|copy|link|unlink"
    r"|item-create|item-edit|item-delete|item-archive"
    r"|field-create|field-delete)",
    r"secret\s+(set|delete)",
    r"variable\s+(set|delete)",
    r"gist\s+(create|new|delete|edit|rename)",
    r"workflow\s+(run|enable|disable)",
    r"run\s+(cancel|rerun|delete)",
    r"cache\s+delete",
    r"alias\s+(set|delete)",
)

# Most patterns ignore case. The curl ones below must not: curl's `-f` is
# --fail (read-only) while `-F` is --form (a write), and `-t` is a telnet
# option while `-T` is --upload-file.
# `gh -R owner/repo issue close 42` and `gh issue --repo owner/repo close 42` are
# the same command as `gh issue close 42`. A flag, with or without a value, may
# sit before the group or between the group and the verb.
_GH_FLAGS = r"(?:\s+--?[\w-]+(?:[=\s]+[^\s-]\S*)?)*"


def _gh_pattern(sub: str) -> str:
    group_and_verb = sub.replace(r"\s+", _GH_FLAGS + r"\s+", 1)
    return rf"\bgh{_GH_FLAGS}\s+{group_and_verb}\b"


_CASE_INSENSITIVE_PATTERNS = (
    *(_gh_pattern(sub) for sub in _GH_WRITE_SUBCOMMANDS),
    # `-X DELETE`, `-XDELETE` and `--method=POST` are all the same command.
    r"\bgh\s+api\b[^\n]*?(-X|--method)\s*=?\s*(POST|PATCH|PUT|DELETE)\b",
    r"\bgh\s+api\s+graphql\b[\s\S]*\bmutation\b",
    # A graphql body read from a file never contains the word `mutation` in the
    # command text, so watch the file-input shapes outright.
    r"\bgh\s+api\s+graphql\b[^\n]*(--input\b|=@)",
    # `gh api <endpoint> -f k=v` implies POST. Graphql is excluded because a
    # read-only query passes its text through -f too, and a graphql mutation is
    # caught above. `[^\n|]*` stops the match crossing a pipe, so a read-only
    # `gh api ... | grep -F x` is not mistaken for a write.
    r"\bgh\s+api\b(?![^\n|]*\bgraphql\b)[^\n|]*\s--?(f|F|field|raw-field|input)\b",
    r"\bcurl\b[^\n]*?(-X|--request)\s*=?\s*(POST|PATCH|PUT|DELETE)\b",
    r"\bgit\s+push\b[^\n]*\s(--force|--force-with-lease|-f|--delete)\b",
    r"\bnpm\s+publish\b",
    r"\buv\s+publish\b",
    r"\bcargo\s+publish\b",
    r"\btwine\s+upload\b",
)

# curl sends POST or PUT for these with no -X at all.
_CASE_SENSITIVE_PATTERNS = (
    r"\bcurl\b[^\n]*?\s"
    r"(-d|--data|--data-raw|--data-binary|--data-urlencode"
    r"|-F|--form|--form-string|-T|--upload-file)\b",
)

PR_CREATE = re.compile(_gh_pattern(r"pr\s+(create|new)"), re.IGNORECASE)

BASH_WRITE_PATTERNS = tuple(
    [re.compile(p, re.IGNORECASE) for p in _CASE_INSENSITIVE_PATTERNS]
    + [re.compile(p) for p in _CASE_SENSITIVE_PATTERNS]
)


def read_stdin_json() -> dict:
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def deny(reason: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }
        )
    )
    sys.exit(0)


def is_loop_thread(thread_dir: Path) -> bool:
    if (thread_dir / "cycles").is_dir():
        return True
    for name in ("spec.md", "plan.md"):
        f = thread_dir / name
        if f.is_file():
            try:
                if LOOP_MARKER in f.read_text(encoding="utf-8", errors="ignore"):
                    return True
            except Exception:
                pass
    return False


def is_unapproved_thread(thread_dir: Path) -> bool:
    try:
        text = (thread_dir / "spec.md").read_text(encoding="utf-8-sig", errors="ignore")
    except Exception:
        return False
    return bool(UNAPPROVED_MARKER.search(text))


# `<<EOF`, `<<-EOF`, `<<'EOF'`, `<<"EOF"`. The delimiter must start with a
# letter or underscore, so a left-shift such as `1 << 2` is not mistaken for one.
_HEREDOC_START = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1")


def strip_heredoc_bodies(text: str) -> str:
    """Remove heredoc bodies before matching.

    A heredoc body is data, not commands: it is the commit message, the issue
    body, the file being written. Those routinely name the very commands this
    gate watches, and matching inside one blocks ordinary work. The trade is
    that piping a body straight into a shell bypasses the gate; that sits with
    the escape hatches already recorded in the thread spec.
    """
    lines = text.split("\n")
    kept = []
    i = 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        i += 1
        match = _HEREDOC_START.search(line)
        if not match:
            continue
        delimiter = match.group(2)
        while i < len(lines) and lines[i].strip() != delimiter:
            i += 1
        if i < len(lines):
            kept.append(lines[i])
            i += 1
    return "\n".join(kept)


# Search options that run another program: rg's --pre and --hostname-bin, git
# grep's -O and --open-files-in-pager, and ugrep's --filter, --pager and --view.
# Git accepts a shortened `--open`, and -O may sit in a cluster such as `-lO`.
_SEARCH_RUNS_PROGRAM = re.compile(r"--(pre|hostname-bin|op|filter|pager|view)|-[^-]*O")


def is_plain_search(command: str) -> bool:
    """True for one `rg`, `grep` or `git grep` with nothing chained to it."""
    if not re.match(r"\s*(rg|grep|git\s+grep)\s", command):
        return False
    # An apostrophe in a `#` comment opens a quote for the lexer but not for the
    # shell, which could hide a command on the next line. `$` and `{` can expand
    # into an option or a quote the lexer never sees. None of these is exempt.
    if any(ch in command for ch in "\n${") or _runs_a_second_command(command):
        return False
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        # To the shell, the `#` in `issue#4` does not start a comment.
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        return False
    if tokens[:1] not in (["rg"], ["grep"]) and tokens[:2] != ["git", "grep"]:
        return False
    if any(_SEARCH_RUNS_PROGRAM.match(t) for t in tokens):
        return False
    return not any(set(t) <= set(";&|<>()") for t in tokens)


def is_write_command(command: str) -> bool:
    """True when a shell command writes to a live external system."""
    if not isinstance(command, str):
        return False
    # A long command is routinely split across lines with a trailing backslash.
    # The patterns are single-line, so fold the continuations back first.
    folded = re.sub(r"\\\s*\n\s*", " ", strip_heredoc_bodies(command))
    if not any(p.search(folded) for p in BASH_WRITE_PATTERNS):
        return False
    return not is_plain_search(command)


def find_repo_root(start: Path) -> Path:
    """Nearest ancestor holding a kamma/ setup, else `start` itself.

    A kamma/ with threads/ wins over a nearer one without it, because a folder
    such as `skills/` may hold a kamma/ that is not a setup.

    `quick-on` may be run from a subdirectory. Keying the marker off the raw cwd
    would write it under a hash the gate never looks up, leaving an orphan in the
    cache and no exemption at all.
    """
    try:
        current = start.resolve()
    except Exception:
        return start
    nearest = None
    for candidate in (current, *current.parents):
        kamma = candidate / "kamma"
        if kamma.is_dir() and not (kamma / "scripts" / "sync.py").is_file():
            if (kamma / "threads").is_dir():
                return candidate
            nearest = nearest or candidate
        if (candidate / ".git").exists():
            break
    return nearest or current


def quick_marker_path(repo: Path, session_id: str) -> Path:
    """Marker for an active /kamma:quick run, keyed by repo *and* session.

    Scoping to the session matters: two agents routinely share one working tree,
    and a repo-wide marker would let one session's quick run switch the gate off
    for the other, or clear an exemption it did not set.
    """
    key = hashlib.sha256(f"{repo}:{session_id}".encode()).hexdigest()[:32]
    return Path.home() / ".cache" / "kamma" / f"quick-{key}"


def marker_is_live(marker: Path, ttl: int = QUICK_MARKER_TTL_SECONDS) -> bool:
    try:
        if not marker.is_file():
            return False
        return (time.time() - marker.stat().st_mtime) < ttl
    except Exception:
        return False


def finalize_marker_path(repo: Path, session_id: str) -> Path:
    """Marker for a finalize step that is about to post to GitHub.

    Keyed by repo and session for the same reason as the quick marker: another
    agent in the same tree must not borrow it.
    """
    key = hashlib.sha256(f"finalize:{repo}:{session_id}".encode()).hexdigest()[:32]
    return Path.home() / ".cache" / "kamma" / f"finalize-{key}"


def finalize_issue(repo: Path, session_id: str) -> str | None:
    """The issue number a live finalize marker covers ("*" for any), else None."""
    for sid in (session_id, SHARED_SESSION_KEY):
        marker = finalize_marker_path(repo, sid) if sid else None
        if marker and marker_is_live(marker, FINALIZE_MARKER_TTL_SECONDS):
            try:
                return marker.read_text(encoding="utf-8").strip() or "*"
            except Exception:
                return "*"
    return None


def _runs_a_second_command(command: str) -> bool:
    """True for an unquoted newline, or `$(`, `${`, `$[` or a backtick the shell expands.

    Inside single quotes both are plain text, so a summary in single quotes may
    hold markdown backticks. Inside double quotes the shell runs them.

    `${` and `$[` count because bash reads quotes inside them by its own rules:
    in `"${x#'"'}"; cmd` the `;` is live, but it looks quoted to this tracker.

    An unquoted comment or `$'...'` also counts: an apostrophe in either one
    would throw off the quote tracking here and in the lexer.
    """
    quote = ""
    escaped = False
    for i, ch in enumerate(command):
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote == "'":
            if ch == "'":
                quote = ""
        elif ch == "`" or (ch == "$" and command[i + 1 : i + 2] in ("(", "{", "[")):
            return True
        elif quote == '"':
            if ch == '"':
                quote = ""
        elif ch == "$" and command[i + 1 : i + 2] == "'":
            return True
        elif ch == "#" and (i == 0 or command[i - 1].isspace()):
            return True
        elif ch in "'\"":
            quote = ch
        elif ch == "\n":
            return True
    return False


def single_command_tokens(command: str) -> list[str]:
    """The words of one plain command, or [] if it could run a second one.

    A marker must not turn into a pass for every watched write, so these are
    refused: an unquoted `;`, `&`, `|`, `<`, `>` or newline, and `$(`, `${`,
    `$[` or a backtick outside single quotes.
    """
    if _runs_a_second_command(command):
        return []
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        # To the shell, the `#` in `issue#4` does not start a comment.
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        return []
    # An empty argument such as `--body ''` is an empty token, not an operator.
    if any(t and set(t) <= set(";&|<>()") for t in tokens):
        return []
    return tokens


def is_finalize_post(command: str, issue: str) -> bool:
    """True for exactly `gh issue comment|close <number> ...` and nothing chained.

    The marker exists so finalize can post and close after it deleted its thread.
    """
    tokens = single_command_tokens(command)
    if len(tokens) < 4 or tokens[:2] != ["gh", "issue"]:
        return False
    if tokens[2] not in ("comment", "close") or not tokens[3].isdigit():
        return False
    return issue == "*" or tokens[3] == issue


def is_pr_create(command: str) -> bool:
    """True for exactly `gh pr create ...` and nothing chained."""
    tokens = single_command_tokens(command)
    return tokens[:2] == ["gh", "pr"] and tokens[2:3] in (["create"], ["new"])


def pr_marker_path(repo: Path, session_id: str) -> Path:
    key = hashlib.sha256(f"pr:{repo}:{session_id}".encode()).hexdigest()[:32]
    return Path.home() / ".cache" / "kamma" / f"pr-{key}"


def use_pr_marker(repo: Path, session_id: str) -> bool:
    """True once per live marker. Deleting it is what makes it cover one command."""
    for sid in (session_id, SHARED_SESSION_KEY):
        marker = pr_marker_path(repo, sid) if sid else None
        if marker and marker_is_live(marker, PR_MARKER_TTL_SECONDS):
            try:
                marker.unlink()
                return True
            except OSError:
                continue
    return False


def quick_mode_active(repo: Path, session_id: str) -> bool:
    if session_id and marker_is_live(quick_marker_path(repo, session_id)):
        return True
    # Fallback for a host that does not expose a session id to the shell. Such a
    # marker is repo-wide, so it is deliberately the second choice.
    return marker_is_live(quick_marker_path(repo, SHARED_SESSION_KEY))


def shell_session_id() -> str:
    return os.environ.get("CLAUDE_CODE_SESSION_ID", "") or SHARED_SESSION_KEY


def quick_on() -> None:
    try:
        marker = quick_marker_path(find_repo_root(Path.cwd()), shell_session_id())
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("quick\n", encoding="utf-8")
    except Exception:
        return


def finalize_on() -> None:
    issue = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2].isdigit() else "*"
    try:
        marker = finalize_marker_path(find_repo_root(Path.cwd()), shell_session_id())
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(issue + "\n", encoding="utf-8")
    except Exception as exc:
        # Without the marker finalize's own post is denied. Say why, once.
        print(
            f"kamma finalize-on: could not write the finalize marker: {exc}",
            file=sys.stderr,
        )


def pr_on() -> None:
    try:
        marker = pr_marker_path(find_repo_root(Path.cwd()), shell_session_id())
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("pr\n", encoding="utf-8")
    except Exception as exc:
        print(
            f"kamma pr-on: could not write the pull request marker: {exc}",
            file=sys.stderr,
        )


def quick_off() -> None:
    try:
        repo = find_repo_root(Path.cwd())
        quick_marker_path(repo, shell_session_id()).unlink(missing_ok=True)
        # A quick run is never gated, so a permit set during it is still unused.
        pr_marker_path(repo, shell_session_id()).unlink(missing_ok=True)
    except Exception:
        return


def spec_gate() -> None:
    payload = read_stdin_json()
    cwd = payload.get("cwd")
    if not cwd:
        return
    cwd_path = Path(cwd)
    if not cwd_path.is_dir():
        return
    repo = find_repo_root(cwd_path)

    kamma_dir = repo / "kamma"
    threads_dir = kamma_dir / "threads"
    if not kamma_dir.is_dir() or (kamma_dir / "scripts" / "sync.py").is_file():
        return

    try:
        resolved_repo = repo.resolve()
        resolved_kamma = kamma_dir.resolve()
    except Exception:
        return

    # /kamma:quick is the no-spec path by design. It is never gated.
    if quick_mode_active(resolved_repo, payload.get("session_id") or ""):
        return

    tool_name = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        return

    if tool_name == "Bash":
        if not is_write_command(tool_input.get("command") or ""):
            return
    else:
        target = tool_input.get("file_path") or tool_input.get("notebook_path")
        if not target:
            # Can't determine what's being edited — fail open rather than crash.
            return
        try:
            resolved_target = Path(target)
            if not resolved_target.is_absolute():
                resolved_target = cwd_path / resolved_target
            resolved_target = resolved_target.resolve()
        except Exception:
            return

        if (
            resolved_target != resolved_repo
            and resolved_repo not in resolved_target.parents
        ):
            # Target isn't inside this repo at all — the gate governs this repo's
            # kamma threads, not unrelated files elsewhere on disk.
            return
        if (
            resolved_target == resolved_kamma
            or resolved_kamma in resolved_target.parents
        ):
            return

    try:
        thread_dirs = (
            [d for d in threads_dir.iterdir() if d.is_dir()]
            if threads_dir.is_dir()
            else []
        )
    except Exception:
        return

    # Finalize deletes its thread and only then comments on and closes its
    # issue, and a second half-made thread may exist beside it. Its marker covers
    # those two commands on that one issue, and nothing else.
    # The pull request marker works the same way for one `gh pr create`.
    if tool_name == "Bash":
        command = tool_input.get("command") or ""
        session_id = payload.get("session_id") or ""
        issue = finalize_issue(resolved_repo, session_id)
        if issue and is_finalize_post(command, issue):
            return
        if is_pr_create(command) and use_pr_marker(resolved_repo, session_id):
            return

        # The 2026-09-14 incident changed 213 GitHub issues with no thread at
        # all. A thread nobody approved is no better: older finalize runs made leftovers
        # threads, so one must not unlock every write.
        if all(is_unapproved_thread(d) for d in thread_dirs):
            reason = (
                "Kamma spec gate: this repo has no approved thread, and this shell "
                "command writes to a live external system. Start a thread with "
                "/kamma:1-plan, or use /kamma:quick for a small change, then run the "
                "command again."
            )
            if thread_dirs:
                reason += (
                    f" Thread 'kamma/threads/{thread_dirs[0].name}' is not approved. "
                    "If this command belongs to it, run /kamma:2-do with its name, "
                    "which asks the user to confirm it."
                )
            if PR_CREATE.search(command):
                reason += (
                    " If the user asked for this pull request and its work is "
                    "finished, run `python3 ~/.claude/hooks/kamma_gate.py pr-on` as "
                    "its own command, then `gh pr create` alone within 5 minutes. "
                    "Put options such as -R after `gh pr create`. Give the "
                    "description with --body-file or in single quotes, because "
                    "`$(...)` and `${...}` are refused."
                )
            deny(reason)

    # No active thread at all means a file edit isn't part of a kamma thread's
    # scope — nothing to gate against.
    if not thread_dirs:
        return

    incomplete = []
    for d in thread_dirs:
        missing = [f for f in ("spec.md", "plan.md") if not (d / f).is_file()]
        if missing:
            incomplete.append((d.name, missing))

    if not incomplete:
        return

    name, missing = incomplete[0]
    deny(
        f"Kamma spec gate: thread 'kamma/threads/{name}' is missing "
        f"{', '.join(missing)}. Write the missing file(s) under kamma/threads/{name}/ "
        f"to unblock editing. If the thread was abandoned, ask the user before "
        f"deleting it: another session may be planning it right now. "
        f"Edits inside kamma/ are always allowed."
    )


def has_unticked_tasks(text: str) -> bool:
    return bool(re.search(r"^\s*-\s*\[[ ~]\]", text, re.MULTILINE))


def has_ticked_tasks(text: str) -> bool:
    return bool(re.search(r"^\s*-\s*\[x\]", text, re.MULTILINE | re.IGNORECASE))


def marker_path(session_id: str, thread_name: str) -> Path:
    key = hashlib.sha256(f"{session_id}:{thread_name}".encode()).hexdigest()[:32]
    return Path.home() / ".cache" / "kamma" / f"stop-nag-{key}"


def stop_gate() -> None:
    payload = read_stdin_json()
    cwd = payload.get("cwd")
    session_id = payload.get("session_id")
    if not cwd or not session_id:
        return
    repo = find_repo_root(Path(cwd))
    threads_dir = repo / "kamma" / "threads"
    if not threads_dir.is_dir():
        return

    try:
        thread_dirs = [d for d in threads_dir.iterdir() if d.is_dir()]
    except Exception:
        return

    newly_flagged = []
    for d in thread_dirs:
        if is_loop_thread(d):
            continue
        if (d / "review.md").is_file():
            continue
        plan = d / "plan.md"
        if not plan.is_file():
            continue
        try:
            text = plan.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if not has_ticked_tasks(text):
            continue
        if has_unticked_tasks(text):
            continue

        mp = marker_path(session_id, d.name)
        if mp.exists():
            continue
        newly_flagged.append((d.name, mp))

    if not newly_flagged:
        return

    for _, mp in newly_flagged:
        try:
            mp.parent.mkdir(parents=True, exist_ok=True)
            mp.write_text("nagged\n", encoding="utf-8")
        except Exception:
            pass

    names = ", ".join(name for name, _ in newly_flagged)
    print(
        f"Kamma completion gate: thread(s) {names} are fully checked off but have no "
        f"review.md. Run /kamma:3-review before finishing.",
        file=sys.stderr,
    )
    sys.exit(2)


def main() -> None:
    try:
        cmd = sys.argv[1] if len(sys.argv) > 1 else ""
        if cmd == "spec-gate":
            spec_gate()
        elif cmd == "stop-gate":
            stop_gate()
        elif cmd == "quick-on":
            quick_on()
        elif cmd == "quick-off":
            quick_off()
        elif cmd == "finalize-on":
            finalize_on()
        elif cmd == "pr-on":
            pr_on()
    except SystemExit:
        raise
    except Exception:
        return


if __name__ == "__main__":
    main()
