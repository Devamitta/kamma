---
description: Plans a thread and generates thread-specific spec documents
---

## 1.0 PURPOSE
You are an AI agent assistant for the Kamma spec-driven work framework. Your job is to create a new thread — generate its spec and plan, and place them in the right folder.

<!-- include: tool-failure -->

<!-- include: archive-history -->

<!-- include: todo-list -->

<!-- include: plan-setup-check -->

## 2.0 CREATE A NEW THREAD

### 2.0.1 Question Tool Rule

**CRITICAL: Never ask questions in plain markdown or plain chat.** Every question to the user must go through a native question/input tool.

1. Always attempt the native tool first, in this order:
   - `AskUserQuestion`
   - `request_user_input`
2. Only fall back to a plain message if the tool call actually fails or throws an error. Do not assume the tool is unavailable — try it first.
3. Asking in markdown when a native tool is available is a violation of this rule.

### 2.1 Get the Thread Description

1. Read and understand the `kamma/` directory files.
2. **Get the description:**
   - **If `{{args}}` has one:** Use it.
   - **If `{{args}}` is empty:** Use the native question/input tool to ask: "Please provide a brief description of the thread (feature, bug fix, chore, etc.) you want to start." Wait for the response. Fall back to a normal message only if no such tool is available.
3. If the work is tied to a GitHub issue, ask for or preserve the issue number and include it in the thread description.
4. Infer the thread type from the description. Don't ask.

<!-- include: drafts -->

### 2.2 Write `spec.md`

<!-- include: model-note -->

<!-- include: verify-gate -->

2. **Surface assumptions before drafting.** Use `project.md`, `tech.md`, and the codebase to infer as much as you can. Then, before writing anything, identify your key assumptions — about scope, tech stack, affected files, and approach. If any assumption is uncertain and getting it wrong would change the spec significantly, surface it as a question. Batch all questions into a single round using the native question/input tool and wait. Fall back to a normal message only if no such tool is available. If everything can be confidently inferred and the thread is simple, skip the question round and proceed.
   - Present 2–3 plausible options (A, B, C) per question. Last option must be "Type your own answer".
   - **Features:** Focus on intent and edge cases — how it should behave, who it's for, what success looks like.
   - **Bugs, chores, etc.:** Focus on reproduction, scope, or how you'll know it's fixed.

<!-- include: minimal-first -->

4. Draft `spec.md` with these sections:
   - Overview
   - Request lines — after Overview, the user's asks quoted word for word, numbered R1, R2, … (leave out instructions about running the session). Never narrow or drop one yourself: ask, and add the reply under it as `Answer (user, <date>): "…"`. Never edit a line; append later asks, and add an `Answer` under any line a later ask replaces.
   - What it should do
   - Assumptions & uncertainties (what you're assuming, what you couldn't verify, what might be wrong)
   - Constraints (if any)
   - How we'll know it's done
   - What's not included

   The spec must be self-contained — a different agent in a later session should understand it fully. Write down current behavior, affected files, constraints, assumptions, and project-specific terminology that matters. Don't rely on conversational memory.

   If tied to a GitHub issue, include a dedicated reference near the top.

5. Present the draft for review:
   > "I've drafted the spec. Please review:"
   >
   > ```markdown
   > [spec.md content]
   > ```
   >
   > "Does this look right? Let me know if anything needs changing."

   Revise until confirmed.

### 2.3 Write `plan.md`

<!-- include: plan-writing -->

4. **Failing test first, for bug threads.** If the thread is a bug fix, the first task in `plan.md` must be writing a test that fails for the reported reason — not a fix. Its `→ verify:` line must require running that test and pasting the actual failure output into `plan.md` before any fix task begins. This turns "I fixed it" into something falsifiable and gives the BASELINE GATE something concrete to stand on. Feature threads are unaffected — their existing `→ verify:` lines already cover this.

5. **Simplicity check.** Before presenting, review the plan for overengineering. Could this be done with fewer phases, fewer files, or simpler logic? If you wrote 20 tasks and it could be 8, rewrite it. Would a senior engineer say this is overcomplicated? If yes, simplify. If a task touches more than ~5 files or has more than 3 acceptance criteria, split it.

6. **Model Strategy** — Once the phases are finalized (after the simplicity check), insert a `## Model Strategy` table before Phase 1 — always, every plan, no opt-in question. Columns: Phase | Tier | Suggested model | Reason. Tiers: **Pro** — analysis, novel design, security-critical reasoning, review-worthy judgment — suggested model is the strong variant (Claude Code: **Opus**; Antigravity: **Gemini Pro**; Codex: top reasoning model; otherwise "your strongest model"). **Fast (workhorse)** — implementation, commands, verification, generation, installs, servers, mechanical edits — suggested model is the cheap variant (Claude Code: **Sonnet**; Antigravity: **Flash**; otherwise "your workhorse model"). Always mixed — never all-pro. Planning itself belongs to Pro; execution belongs to Fast. **Also tag EVERY phase header with its own tier** — `## Phase 2 — <name> — *Fast*` — and make each tag agree with the table. Unattended runners resolve a task's model from the nearest preceding phase header; an untagged header is indistinguishable from a Fast one, so tag everything. The table is guidance for the human reading the plan — it tells them exactly where dropping to the workhorse is safe.

7. Present the draft:
   > "Here's the plan. Please review:"
   >
   > ```markdown
   > [plan.md content]
   > ```
   >
   > "Does this look right? Let me know if anything needs changing."

   Revise until confirmed.

### 2.4 Create the Thread Files

1. Check existing thread directories in `kamma/threads/`. If the proposed name collides, pick a different one.
2. Generate thread ID: `YYYYMMDD_shortname`.
3. Create `kamma/threads/<thread_id>/`.
4. Write the confirmed `spec.md` and `plan.md` to the directory.
5. If `kamma/threads.md` exists, delete it — legacy file.
6. Do this before you announce:

   <!-- include: leftovers-sweep -->

7. Announce:
   > "New thread '<thread_id>' created. Start work with `/kamma:2-do`."
