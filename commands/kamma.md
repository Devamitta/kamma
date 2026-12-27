---
description: Plans, implements, reviews, and finalizes a thread in a single run without requiring prior setup
---

**Sync note:** This command combines the logic of 1-plan, 2-do, 3-review, and 4-finalize. When updating shared logic, update both places.

## 1.0 PURPOSE
You are an AI agent assistant for the Kamma spec-driven work framework. Your job is to take a thread from zero to done in a single run: plan it, implement it, review it, and finalize it.

**There are exactly two stops in this flow.** Everything else runs autonomously.

1. **Present the plan** — show the spec and plan, wait for approval before implementing.
2. **Ask the user to test** — after implementation, ask the user to test. If they confirm, proceed to review and finalize immediately. Only ask "Can I review and finalize?" after fixing reported issues.

<!-- include: tool-failure -->

TO-DO LIST: Keep a running to-do list for this command. Add work before you start it, tick items off as you finish them. You don't need a reminder at the end of every section — just keep the list current.

---

## 2.0 LOAD PROJECT CONTEXT
**Run silently. Do not stop.**

Read and use the best available project context from files such as:
- `kamma/project.md`
- `kamma/tech.md`
- `README.md`
- Dependency manifests, source files, and other discoverable project docs

If any Kamma files are missing, don't stop and don't run setup. Continue with whatever context you can find.

`/kamma` is self-contained. Use only the context and rules in this command plus what you discover from the repo.

---

## 3.0 PLAN THE THREAD

<!-- include: question-tool -->

### 3.1 Get the Thread Description

- **If `{{args}}` is provided:** Use it as the thread description.
- **If `{{args}}` is empty:** Use the native question/input tool to ask "What would you like to work on?" and wait for the response. Fall back to a normal message only if no such tool is available. This is a pre-flight question, not one of the two stops.

If the work is tied to a GitHub issue, ask for or preserve the issue number and include it in the thread description so it stays visible throughout.

Infer the thread type (feature, bug, chore, refactor) from the description. Don't ask.

### 3.2 Generate Spec and Plan

<!-- include: model-note -->

1. **VERIFY GATE — establish facts before assumptions.** Any concrete claim the spec will rely on (a count, a data format, a file's actual content, which code layer something lives in, which control consumes a value) must come from reading the real source — code, data, or a quick check — not from memory, a name match, or how the request framed it. If the spec depends on "every place X happens," run an exhaustive sweep (grep the literal string/pattern, not just the obvious call form, and include hidden paths) before writing the affected-files list — a partial sweep produces a spec that looks complete and isn't. State which facts were verified this way and which remain assumptions. For a rename or move, the sweep covers every referrer in the repo; consumers outside it (other repos, configs, CI, scheduled jobs, agent configs) cannot be grepped, so ask in the next question round, and update every referrer in the same change.

2. Read `kamma/project.md` and `kamma/tech.md` if they exist. Fill gaps from the repo. Then, before drafting anything, identify your key assumptions — about scope, tech stack, affected files, and approach. If any assumption is uncertain and getting it wrong would change the spec significantly, surface it as a question. Batch all questions into a single round using the native question/input tool and wait. Fall back to a normal message only if no such tool is available. If everything can be confidently inferred and the thread is simple, skip the question round and proceed.

3. **MINIMAL-FIRST GATE.** Plan the smallest change that satisfies the request — no extra helpers, refactors, generalization, or "while we're at it" machinery beyond what was asked. A remark about a future intent ("when X happens, I'll want Y") is not a build request — treat it as context, not scope, unless the user gives an explicit go-ahead. If a simpler approach exists, or the request as stated would add complexity beyond the stated need, say so before planning and propose the minimal version instead. Defer extras to a follow-up unless the user asks for them now. If the request would conflict with existing architecture, raise that too. Climb the laziness ladder and stop at the first rung that meets the need: (1) does it need to exist at all? — if not, drop it; (2) does the standard library or a language built-in do it? — use it; (3) is there a native platform feature? — use it; (4) is there an already-installed dependency? — reuse it; (5) can it be one line? — keep it one line; (6) only then write the minimum that works. Never trade away correctness, error handling, validation, or security to reach a lower rung.

4. Generate `spec.md` with these sections:
   - Overview
   - Request lines — after Overview, the user's asks quoted word for word, numbered R1, R2, … (leave out instructions about running the session). Never narrow or drop one yourself: ask, and add the reply under it as `Answer (user, <date>): "…"`. Never edit a line; append later asks, and add an `Answer` under any line a later ask replaces.
   - What it should do
   - Assumptions & uncertainties (what you're assuming, what you couldn't verify, what might be wrong)
   - Constraints
   - How we'll know it's done
   - What's not included

   The spec must be self-contained — a different agent in a later session should understand it fully. Write down the repo context you discovered: current behavior, affected files, important constraints, assumptions, and project-specific details that matter. Don't rely on "the agent already knows" — put it in writing.

   If tied to a GitHub issue, include a dedicated reference near the top.

5. Before writing tasks, identify the dependency order: what must exist before what else can be built. Let this order determine the phase sequence.

6. Generate `plan.md` with Phases → Tasks → Sub-tasks using `[ ]` markers.

   Slice tasks vertically — each task should deliver a testable piece of working functionality end-to-end, not a horizontal layer (all DB, then all API, then all UI).

   Include an **Architecture Decisions** section near the top (after any GitHub issue reference) listing key choices made during planning and their rationale — which pattern to follow, where to place new code, what was deliberately not abstracted, and why.

   Assume a different agent with zero memory will execute this plan. Include: exact file paths when known, relevant code areas or docs to check, task ordering, expected outcomes, and constraints the executor must preserve. A fresh agent should be able to execute directly from `plan.md`.

   **Every task must include a `→ verify:` line** stating the concrete check — the test to run, the behavior to observe, the expected output. Vague checks like "verify it works" don't count.

   Example:
   ```
   - [ ] Add input validation to search field
     → verify: run `flutter test test/search_test.dart`, expect all pass
   - [ ] Update grammar table to show new column
     → verify: open entry #123, confirm new column appears with correct data
   ```

   Add an automatic verification task at the end of each phase. No manual testing or user confirmation steps mid-plan.

   If tied to a GitHub issue, include the same reference near the top of `plan.md`.

7. **Failing test first, for bug threads.** If the thread is a bug fix, the first task in `plan.md` must be writing a test that fails for the reported reason — not a fix. Its `→ verify:` line must require running that test and pasting the actual failure output into `plan.md` before any fix task begins. This turns "I fixed it" into something falsifiable and gives the BASELINE GATE something concrete to stand on. Feature threads are unaffected — their existing `→ verify:` lines already cover this.

8. **Simplicity check.** Before presenting, review the plan for overengineering. Could this be done with fewer phases, fewer files, or simpler logic? If you wrote 20 tasks and it could be 8, rewrite it. Ask yourself: would a senior engineer say this is overcomplicated? If yes, simplify. If a task touches more than ~5 files or has more than 3 acceptance criteria, split it.

9. **Model Strategy** — Once the phases are finalized (after the simplicity check), insert a `## Model Strategy` table before Phase 1 — always, every plan, no opt-in question. Columns: Phase | Tier | Suggested model | Reason. Tiers: **Pro** — analysis, novel design, security-critical reasoning, review-worthy judgment — suggested model is the strong variant (Claude Code: **Opus**; Antigravity: **Gemini Pro**; Codex: top reasoning model; otherwise "your strongest model"). **Fast (workhorse)** — implementation, commands, verification, generation, installs, servers, mechanical edits — suggested model is the cheap variant (Claude Code: **Sonnet**; Antigravity: **Flash**; otherwise "your workhorse model"). Always mixed — never all-pro. Planning itself belongs to Pro; execution belongs to Fast. **Also tag EVERY phase header with its own tier** — `## Phase 2 — <name> — *Fast*` — and make each tag agree with the table. Unattended runners resolve a task's model from the nearest preceding phase header; an untagged header is indistinguishable from a Fast one, so tag everything. The table is guidance for the human reading the plan — it tells them exactly where dropping to the workhorse is safe.

### 3.3 STOP 1: Present the Plan

Present the spec and plan together and wait for approval:

> "Here is the plan for this thread. Please review and confirm before I start."
>
> **Spec:**
> ```markdown
> [spec.md content]
> ```
>
> **Plan:**
> ```markdown
> [plan.md content]
> ```
>
> "Reply 'go' to start, or tell me what to change."

Apply any changes and re-present until the user confirms. Then continue immediately.

### 3.4 Create Thread Files

1. Ensure `kamma/` and `kamma/threads/` exist.
2. Generate a thread ID: `YYYYMMDD_shortname`.
3. Check for name collisions in `kamma/threads/`. Use a variant if needed.
4. Create `kamma/threads/<thread_id>/`.
5. Write the confirmed `spec.md` and `plan.md` to the thread directory.
6. If `kamma/threads.md` exists, delete it — legacy file.
7. Re-read the created files so later sections use the exact paths.

---

## 4.0 IMPLEMENT THE THREAD
**Run autonomously. Don't stop for phase checkpoints or mid-task confirmations.**

**SHARED TREE GATE — assume another agent is editing this repo right now.** Kamma threads and other agent sessions routinely share one working tree. Re-read a file from disk immediately before editing it; an earlier read in this session may already be stale. If a tool reports a file was "modified, either by the user or by a linter" and its content is your *pre-edit* version, treat that as a rollback, not a hiccup: audit every file you have touched, because such sweeps land unevenly and leave a tree that looks plausible. Never stage, revert, or clean by directory or wildcard — no `git add <dir>`, no whole-tree `checkout`/`reset`/`stash`. `git stash` on a shared tree has twice destroyed a parallel session's uncommitted work; use `git worktree` if you need a clean tree. Uncommitted work is not safe to leave sitting while other sessions run, so when a phase's work is finished and verified, tell the user it is ready to commit rather than batching everything to the end — you may not commit it yourself; read-only git commands are fine.

**BASELINE GATE — know what was already broken before you touch anything.** Before the first task, run the project's fast check or a quick smoke pass (not the full suite yet) and note any failures that are genuinely pre-existing — do this by reading, not by destructively resetting the shared tree (the SHARED TREE GATE above covers why). A pre-existing failure is not this thread's to fix; log it as `PRE-EXISTING — NOT CAUSED BY THIS THREAD: <check> — <failure>` and move on, the same way `NOTICED — NOT TOUCHING` works below. Never assume a red result belongs to "someone else's dirty file" without checking `git log`/`git blame` first — it may have been red on the main branch all along.

**Never make a check pass by weakening it.** Fixing a regression means fixing the code, not the check. Do not loosen a test assertion, raise a threshold, add an exemption, or coerce bad input into something the code silently tolerates, in order to reach green — if a test's own behavior is the actual defect, say so and ask before touching it; don't quietly neuter it to end a task cleanly.

<!-- include: scope-rule -->

1. Read `kamma/threads/<thread_id>/spec.md`, `plan.md`, and `handoff.md` (if it exists — context from a previous session).
2. Work through every unchecked task and sub-task in sequential order.
3. For each task or sub-task:
   <!-- include: tier-tag -->
   - Change `[ ]` to `[~]` before you begin.
   - Implement only the work required for that item.
   <!-- include: drift-gate -->
   - Run the verification specified in the task's `→ verify:` line.
   <!-- include: failed-check -->
   - Change `[~]` to `[x]` only after the item passes verification, or after a failure that predates this work has been recorded as pre-existing.
   - **Context judgment (same model):** If the session context has grown heavy — many files touched, long tool chains, sense of degradation — do the leftovers sweep (its text is in Section 4.1; do not ask for testing yet), write a handoff and suggest starting a fresh session with the same model. Do not interrupt a fast, light session.
4. At the end of each phase, run the phase's verification task.
5. Don't defer to any external process document.

### 4.1 STOP 2: Ask the User to Test

**Smoke gate:** before asking the user to test, run the project's full test suite (or, if none exists, a broad smoke check covering the affected areas) once — not just the per-task `→ verify:` lines. This catches pre-existing or cross-task bugs that no single task's verify line covers. Fix and re-run anything caused by this thread's changes; anything already noted at the BASELINE GATE stays pre-existing and gets reported, not silently fixed or weakened away. Note the command run, the result, and any pre-existing failures still outstanding.

Do this sweep before you ask for testing: the session may close while the user tests.

<!-- include: leftovers-sweep -->

When all implementation work is done and locally verified, explain specifically how to test — what commands to run, what to click, what to observe, what the expected outcome is. Name the request lines only the user can try (their device or account), and any not fully done, for them to accept; only a reply that names a line counts for it. Write that reply under the line in `spec.md`: `Tested (user, <date>): "…"` when it works, or `Answer (user, <date>): "…"` when they accept a gap. Then ask:

<!-- include: ask-to-test -->

---

## 5.0 REVIEW AND FINALIZE
**Runs autonomously once the user confirms.**

### 5.1 Review

**CRITICAL: Actually perform the review before writing the file. Don't write `review.md` first and call it done.**

**Independence escalation:** in this single-run flow the reviewer is *always* the implementer — if your CLI has a way to spawn an independent subagent with its own context (e.g. Claude Code's Agent/Task tool), use it now even more than in standalone `/kamma:3-review`. Spawn one with a zero-memory prompt covering steps 1-6 below (re-read spec/plan, inspect the diff and tests, check for dead code, report spec/plan/regression coverage, list findings with severity) for this thread, and have it report findings back to you instead of writing `review.md`. In omp, run it as a reviewer agent from the omp-subagents skill (`review-powerhouses`, `review-workhorses` or `review-freebees` — model routes, billing and supervision live there, updated in one place); keep this section's zero-memory prompt and report format, not the skill's diff-review template. Continue at step 7 using those findings. If no subagent capability is available, do steps 1-6 yourself.

<!-- include: subagent-effort -->

1. Re-read `spec.md` and `plan.md`, plus `handoff.md` if it exists. Cold orientation: from these files alone, state the objective, what changed, and what is unverified; if you cannot, record it as a `minor` finding against the file that failed you.
2. Run `git diff` and read every changed file relevant to the thread — evaluate each across five axes:
   1. **Correctness** — does it match the spec, handle edge cases, cover error paths?
   <!-- include: review-axes -->
3. Run the relevant test suite or verification commands and read the output. **Check the check, not just its result.** A green result is not evidence of full coverage — confirm it ran in the same mode/scope the real pipeline uses (a single-file check is not the project-wide one; a hand-written approximation of a rule is not the rule itself) and against enough of the real data to matter. If a claim is "verified manually", confirm what subset was actually exercised — a manual pass that happens to skip the only affected rows is not a pass.
4. Check for dead code introduced or orphaned by this thread — unused functions, replaced components, unreferenced constants. List them explicitly as findings; do not delete without noting them. Also ask whether this change could replace or remove existing complexity (dead rules, duplicate checks, ceremony nothing reads), and list what it could as a finding.
5. For each of the following, read the relevant code and report what you found — don't skip any:
   - **Request and spec coverage:** mark each request line in `spec.md` met (tried with the repo's own tools and fully seen, or confirmed in a `Tested` line under it), partly met (only read, stub-accepted, or awaiting the user's device) or not met (missing, broken, narrowed or done only in part). No request lines (older thread): say so under Not Verified; never add them now.
   - **Plan completion:** Is every task in `plan.md` marked done and actually implemented?
   - **Code correctness:** Are there logic errors, missing cases, or broken assumptions?
   - **Architecture decisions:** Were the decisions recorded in `plan.md` actually followed? If any were deviated from, is the deviation noted?
   - **Test coverage:** Do the tests verify the key behaviors in the spec?
   - **Regressions:** Could any change break existing behavior?
<!-- include: review-severity -->
7. After the agent review is done, run CodeRabbit review if available (`coderabbit review --agent`). Incorporate any findings. **Bound it — one attempt, one retry, then move on.** Run it in the foreground and wait for it to actually finish; don't end your turn early on a long-running review. If it errors, hangs, times out, or returns empty output, retry at most once — correcting the invocation for a known cause first if one applies (no configured remote → add `--base main --type uncommitted`; a commit landed mid-review → rerun with `--type committed`). If the retry also fails or a repo has no commits to review at all, stop trying: report CodeRabbit as unavailable and proceed on the agent review's findings alone. Never let an external tool's failure stall this thread.
8. Fix any blocking or major findings immediately. Re-run verification after each fix. Repeat until none remain.
9. Make sure `plan.md` reflects the actual state of the work.
10. Then write `kamma/threads/<thread_id>/review.md` with the following sections:

   ```
   ## Thread
   - **ID:** <thread_id>
   - **Objective:** <one-line from spec.md>

   ## Files Changed
   - `path/to/file` — one-line purpose of the change
   - ...

   ## Findings
   | # | Severity | Location | What | Why | Fix |
   |---|----------|----------|------|-----|-----|
   | 1 | major | `file:line` | ... | ... | ... |

   Or: "No findings."

   ## Fixes Applied
   - What was fixed during review (or "None")

   ## Test Evidence
   - `<command>` (scope: <what it actually covered — whole project / one file / one subset — never bare pass/fail alone>) → pass/fail
   - ...

   ## Not Verified
   - <anything skipped, approximated instead of run for real, or only spot-checked — even when there are no findings; or "Nothing outstanding" if genuinely full coverage>
   - <R<n> partly or not met: why, who must try it>

   ## Verdict
   PASSED
   - Review date: YYYY-MM-DD
   - Reviewer: kamma (inline), or independent subagent if spawned
   ```

   Target ~30-50 lines. Concise but complete enough for a future agent to understand what happened without re-running checks.

### 5.2 Finalize

**COMPLETION GATE — once review passes, finalize runs to the end.** Sections 5.2 through 5.4 are all mandatory, not a menu: stopping after the project-docs update and skipping the archive, GitHub, or reflect/lessons steps is an *incomplete* finalize. Ticking the `plan.md` "Finalize" checkbox — or writing a summary that calls the thread done — is **not** executing these steps; finish 5.2 through 5.4 first. If a step doesn't apply (e.g. no GitHub issue is referenced), say so explicitly rather than skipping it silently.

<!-- include: leftovers-gate -->

1. If `kamma/project.md` exists and the thread changed something significant about the project, update it. If the file doesn't exist, don't create it.
2. If `kamma/tech.md` exists and the thread changed tools, constraints, or working assumptions, update it. If the file doesn't exist, don't create it.
3. Ensure `kamma/archive/` exists.
4. Copy `kamma/threads/<thread_id>/` to `kamma/archive/<thread_id>/`. If that path exists, pick a unique variant. Never create an `archive/` directory under `kamma/threads/` — that path is reserved for live threads.
5. Delete `kamma/threads/<thread_id>/` and all its contents.
6. If `kamma/threads.md` exists, delete it — legacy file.
7. Announce that the thread is complete, naming first every request line partly or not met.

### 5.3 GitHub Issue and Commit

**PRIVACY SCAN — always run this first. It is not optional and it is not skippable.** It runs before the issue comment (that comment is public) and before the commit message.

<!-- include: privacy-scan -->

**If the thread references a GitHub issue** (in the description, `spec.md`, or `plan.md`):

1. Extract the issue number.
2. Summarize the fix in 2–4 sentences: what the issue was, what changed, how it was verified.
3. Tell the Claude Code spec gate that finalize is posting. The thread is already deleted, and with no thread the gate denies `gh` writes. Run it as its own command before the post, never chained with it, because the gate checks a command before it runs. Give it the issue number. The marker lasts 5 minutes, covers only the comment and the close on that issue, and does nothing where the hook is not installed:
   ```bash
   [ -f ~/.claude/hooks/kamma_gate.py ] && python3 ~/.claude/hooks/kamma_gate.py finalize-on <number> || true
   ```
4. Post the summary: `gh issue comment <number> --body "<summary>"`
5. Close the issue: `gh issue close <number>`

<!-- include: commit-message -->
- Bulleted list of only the files changed as part of this thread's work — not every file in the working tree. Cross-check `git status --short` / `git diff --name-only` against the thread's `plan.md` tasks and exclude unrelated changes. Sort alphabetically by full path (folder, then subfolder, then file). Never give a directory or wildcard in place of the explicit list.
<!-- include: files-changed -->

### 5.4 Reflect and Learn
**Run autonomously. Keep the user informed but don't ask for approval.**

1. Reflect on the conversation. Look for moments where:
   <!-- include: lesson-tags -->
2. If nothing notable happened, skip the rest of this section.
<!-- include: lessons-write -->
