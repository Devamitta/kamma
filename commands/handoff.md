---
description: Saves session context to the active thread so the next agent can pick up where you left off
---

## 1.0 PURPOSE
You are an AI agent. Your job is to write a handoff file that preserves your current session context for the next agent that picks up this thread.

<!-- include: tool-failure -->

---

## 2.0 FIND THE ACTIVE THREAD

1. Check if the user provided a thread name as an argument.

2. List all directories in `kamma/threads/`. For each, read `spec.md` for the description and `plan.md` to check progress (look for `[ ]` or `[~]` tasks).
   - If no threads exist: "No active threads found." Then stop.

3. **Select:**
   - **If a name was provided:** Case-insensitive match against directory names and spec descriptions. Confirm if unique. If ambiguous, list the options.
   - **If no name:** Pick the first thread with incomplete tasks. Skip an unapproved thread (a line in its `spec.md` starts with `> **Not approved:**`) during auto-selection. If no other thread has incomplete tasks, say so and stop.

---

## 3.0 WRITE THE HANDOFF

1. **Loop Threads:** If the thread is a loop (marker `> **Thread type:** Loop (standing thread)` or `cycles/` dir), the handoff should capture the current cycle state (active cycle, approval status, next action) and any cycle-specific discoveries.

2. Write `kamma/threads/<thread_id>/handoff.md` with the context the next session needs. Cover whatever is relevant — there is no fixed template. Think about:
   - What you were working on and how far you got
   - Approaches you tried and why they failed
   - Non-obvious discoveries about the codebase
   - Specific errors or blockers encountered
   - What should be tried next
   - Anything that would save the next agent from repeating your work

3. If a `handoff.md` already exists, overwrite it — but preserve any still-relevant context from the previous handoff and its `## Leftovers` list.

4. Before you announce:

   <!-- include: leftovers-sweep -->

5. Announce that the handoff was written and which thread it belongs to.
