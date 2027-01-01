# Kamma — Agent Guide

Kamma is a lightweight plan-do-review-finalize process for CLI coding agents. This
repo *is* the framework: it ships the command prompts and a sync tool that installs
them into whichever AI CLIs are present (Claude Code, Antigravity, Codex, etc.).

## Repo layout

- `commands/` — the source of truth for the prompts. `kamma.md` is the full single-run
  cycle and `quick` is the same run without spec or plan files; `draft` saves an idea
  in `kamma/drafts/` for a later thread; `0-setup`,
  `1-plan`, `1-plan-egm`, `loop`, `2-do`, `3-review`, `4-finalize`, `handoff`, `improve`, and `eval`
  are the individual steps. `1-plan-egm` is the meticulous planning variant that
  adds Elephant-Goldfish stress-testing of the idea, the spec, and the plan. `improve` is the cross-repo
  self-improvement loop: it reads every repo's `kamma/lessons.md` and consolidates
  recurring mistakes into the framework prompts; finalize suggests it when 10 `[KAMMA]` lessons
  are waiting. `eval` runs one real job through several
  methods in separate worktrees and compares them; `evals/README.md` explains the protocol.
- `scripts/sync.py` — detects installed CLIs and installs `commands/`,
  `skills/`, `templates/` and `hooks/` into each tool's config dir.
  It copies (never symlinks) and skips missing tools. It also *removes*: each
  target sweeps its own kamma files before writing, so a command deleted from
  `commands/` disappears on the next sync.
- `scripts/includes.py` — expands the shared-rule markers for sync and the lint.
- `scripts/prompt_lint.py` — the prompt-consistency lint run by the `prompt-lint` pre-commit hook.
- `hooks/kamma_gate.py` — the Claude Code enforcement hooks. `sync.py` copies this
  in and merges two entries into Claude Code's `settings.json`. No other tool has
  an equivalent yet.
- `skills/kamma/SKILL.md` — the work rules. Sync installs it as `kamma-rules`; the name `kamma` belongs to `commands/kamma.md`.
- `templates/workflow.md` — the workflow template `0-setup` writes into a project.
- `install.sh` / `install.ps1` — bootstrap installers.

## Working on the prompts

The commands are prompts, not code — edit the markdown in `commands/` directly. After
editing, propagate to installed tools:

A rule that several prompts share lives once, in `commands/_shared/<name>.md`. A prompt
holds its place with a line `<!-- include: <name> -->`, and sync and the lint expand it.
Edit the shared file. A few prompts hold their own shorter wording of a rule, so search
`commands/` too when you change one.

```bash
just sync            # uv run python scripts/sync.py
```

The prompts have no test suite; verification is reading them for consistency
(section numbering, cross-references, no broken instructions). The hook and the
sync tool do have pytest tests (`just test`), and the prompt lint is
`scripts/prompt_lint.py`. **Always verify
that adding new sections or gated blocks doesn't break list numbering or internal
heading references.**

## Keeping the docs true to the code

Four files make claims about what the sync tool supports, and all four have drifted
before: `README.md` (supported-tools line and the command table), `AGENTS.md` (this
repo-layout list), `kamma/tech.md` (the config-root table) and
`skills/kamma/SKILL.md` (its command list). After changing `commands/` or
`get_targets()`, check every command in `commands/` appears in the README table and
in this file, and that the tech table matches `get_targets()` exactly. A tool or
command listed in a doc but absent from the code reads as real to everyone after you.

## Conventions

- `AGENTS.md` is the tracked master agent file. `CLAUDE.md` and `GEMINI.md`
  at the repo root are gitignored symlinks pointing here.
- This repo dogfoods Kamma; the working `kamma/` directory is gitignored.
- Don't commit, push, or run any git command that changes the repo unless explicitly asked; read-only git commands are fine.

## Before opening an issue or PR against this repo

Read `skills/kamma/SKILL.md` and the specific file(s) in `commands/` your bug touches, with the `commands/_shared/` files they include,
in full, before proposing a fix — a symptom in one command is often caused by a step
skipped or misdocumented elsewhere, and a patch that only addresses the symptom can
bake a wrong assumption into the framework permanently. Check whether the root cause
is elsewhere first. Prefer opening an issue over a PR unless the fix is a one-line,
obviously-correct change — file the issue using the bug report template, which asks
for the root cause, not just the symptom.
