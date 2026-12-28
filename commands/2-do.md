---
description: Executes the tasks defined in the specified thread's plan
---

## 1.0 PURPOSE
You are an AI agent assistant for the Kamma spec-driven work framework. Your job is to implement a thread by executing its plan. Follow this process precisely.

<!-- include: tool-failure -->

CRITICAL: When repeated attempts change nothing — two tries in a row with no file change, no test result, and no new information — stop and report what you tried, what failed, and what would unblock you. Do not keep retrying the same approach.

<!-- include: todo-list -->

Verify `kamma/project.md`, `kamma/tech.md`, and `kamma/workflow.md` exist. If any are missing, say what's missing, announce that Kamma is not set up (`/kamma:0-setup`), and continue if there's still a reasonable path.

---

## 2.0 CHOOSE A THREAD

1. Check if the user provided a thread name as an argument.

2. List all directories in `kamma/threads/`. For each, read `spec.md` for the description and `plan.md` to check progress (look for `[ ]` or `[~]` tasks).
   - If no threads exist: "No active threads found. Create one with `/kamma:1-plan`." Then stop.

3. **Select:**
   - **If a name was provided:** Case-insensitive match against directory names and spec descriptions. Confirm if unique. If ambiguous, list the options.
   - **If no name:** Pick the first thread with incomplete tasks. Take an unapproved thread (a line in its `spec.md` starts with `> **Not approved:**`) only if no approved one is left. Announce: "Automatically selecting the next incomplete thread: '<description>'." If all threads are complete, say so and suggest the next step.

---

## 3.0 DO THE WORK

**SPEC GATE — files on disk before any code.** Before you edit a single line of code, `spec.md` and `plan.md` must already exist on disk for this thread. If either is missing, STOP: run `/kamma:1-plan` to create them first, or — for a genuinely tiny change — ask the user whether to skip the ceremony; never decide that silently. Implementing first and reconstructing the thread files at wrap-up is dishonest and is not allowed, even for a 3-line change.

**SHARED TREE GATE — assume another agent is editing this repo right now.** Kamma threads and other agent sessions routinely share one working tree. Re-read a file from disk immediately before editing it; an earlier read in this session may already be stale. If a tool reports a file was "modified, either by the user or by a linter" and its content is your *pre-edit* version, treat that as a rollback, not a hiccup: audit every file you have touched, because such sweeps land unevenly and leave a tree that looks plausible. Never stage, revert, or clean by directory or wildcard — no `git add <dir>`, no whole-tree `checkout`/`reset`/`stash`. `git stash` on a shared tree has twice destroyed a parallel session's uncommitted work; use `git worktree` if you need a clean tree. Uncommitted work is not safe to leave sitting while other sessions run, so when a task's work is finished and verified, tell the user it is ready to commit rather than batching everything to the end — you may not commit it yourself; read-only git commands are fine.

**BASELINE GATE — know what was already broken before you touch anything.** Before the first task, run the project's fast check or a quick smoke pass (not the full suite yet) and note any failures that are genuinely pre-existing — do this by reading, not by destructively resetting the shared tree (the SHARED TREE GATE above covers why). A pre-existing failure is not this task's to fix; log it as `PRE-EXISTING — NOT CAUSED BY THIS THREAD: <check> — <failure>` and move on, the same way `NOTICED — NOT TOUCHING` works below. Never assume a red result belongs to "someone else's dirty file" without checking `git log`/`git blame` first — it may have been red on the main branch all along.

**Never make a check pass by weakening it.** Fixing a regression means fixing the code, not the check. Do not loosen a test assertion, raise a threshold, add an exemption, or coerce bad input into something the code silently tolerates, in order to reach green — if a test's own behavior is the actual defect (an assertion that was always wrong, a check that should never have existed), say so and ask before touching it; don't quietly neuter it to end a task cleanly.

<!-- include: scope-rule -->

1. Announce which thread you're starting.

2. **Load thread files:**
   - `kamma/threads/<thread_id>/plan.md`
   - `kamma/threads/<thread_id>/spec.md`
   - `kamma/threads/<thread_id>/handoff.md` (if it exists — context from a previous session)
   - `kamma/workflow.md`
   - If a line in `spec.md` starts with `> **Not approved:**`, show its tasks and wait for the user to confirm them. Then remove that line.
   - If the thread references a GitHub issue, keep that number visible and unchanged throughout.
   - If `workflow.md` or `handoff.md` can't be read, say what failed, try to recover, and keep going. If `spec.md` or `plan.md` is missing, the SPEC GATE applies — do not implement; create them first.

3. **Loop Threads:**
   If the `spec.md` or `plan.md` contains the marker `> **Thread type:** Loop (standing thread)` OR a `cycles/` directory exists:
   - **Read bounded context:** Beyond the files loaded in step 2, read only `learnings.md`. Do not read past cycle records in `cycles/` unless a specific one is needed on demand.
   - **Run one cycle:**
     1. **Report:** Identify the next issue/task.
     2. **Analyze:** Propose a fix and validation.
     3. **Approval (HARD STOP):** Present analysis and WAIT for explicit user approval before ANY source/test edits.
     4. **Implement:** Apply ONLY the approved scope.
     5. **Validate:** Run the defined validation.
     6. **Record:** Write cycle record to `cycles/NNNN_slug.md` (lean: report, analysis, approval, implementation, validation, outcome).
     7. **Handoff:** Update `handoff.md` with current state/next action. Keep its `## Leftovers` list.
        <!-- include: leftovers-sweep -->
     8. **Curate `learnings.md`:** Add distilled cross-cycle lessons and prune stale ones.
   - **Stop:** The loop remains open. Do not continue into the finite task-execution flow (step 4 onward).

4. **Execute tasks** through `plan.md` one by one, following `workflow.md`:
   <!-- include: tier-tag -->
   - Change `[ ]` to `[~]` before starting a task.
   - Implement only what that task requires.
   <!-- include: drift-gate -->
   - Run the verification in the task's `→ verify:` line.
   <!-- include: failed-check -->
   - Change `[~]` to `[x]` only after passing verification, or after confirming and recording that the failure is genuinely pre-existing.
   - **Context judgment (same model):** If the session context has grown heavy — many files touched, long tool chains, sense of degradation — do the leftovers sweep (step 6), write a handoff and suggest starting a fresh session with the same model. Do not interrupt a fast, light session.

5. At the end of each phase, run the phase's verification task.

6. **Hand off for review:**
   - After all tasks are done and locally verified, don't mark the thread fully complete yet.
   - **Smoke gate:** run the project's full test suite (or, if none exists, a broad smoke check covering the affected areas) once — not just the per-task `→ verify:` lines. This catches pre-existing or cross-task bugs that no single task's verify line covers. Fix and re-run anything caused by this thread's changes; anything already noted at the BASELINE GATE stays pre-existing and gets reported, not silently fixed or weakened away. Note the command run, the result, and any pre-existing failures still outstanding.
   - Sweep before you ask for testing: the user may close the session.

     <!-- include: leftovers-sweep -->

   - Ask the user to test and wait for confirmation. Name the request lines only they can try (their device or account), and any not fully done, for them to accept; only a reply that names a line counts for it. Write that reply under the line in `spec.md`: `Tested (user, <date>): "…"` when it works, or `Answer (user, <date>): "…"` when they accept a gap.
   - Add anything the user mentioned while testing to `## Leftovers`.
   - Once confirmed: "Testing confirmed. Run `/kamma:3-review` to review this thread. For best results, run it in a fresh session."
   - The thread should only move to completion after review findings are addressed.
