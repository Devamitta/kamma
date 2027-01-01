1. Announce: "Now I'll create `plan.md` based on the spec."

2. Before writing tasks, identify the dependency order: what must exist before what else can be built. Let this order determine the phase sequence.

3. Read the confirmed spec and `kamma/workflow.md`. Generate `plan.md` with Phases → Tasks → Sub-tasks using `[ ]` markers.

   Slice tasks vertically — each task should deliver a testable piece of working functionality end-to-end, not a horizontal layer (all DB, then all API, then all UI).

   Include an **Architecture Decisions** section near the top (after any GitHub issue reference) listing key choices made during planning and their rationale — which pattern to follow, where to place new code, what was deliberately not abstracted, and why.

   Assume a different agent with zero context will execute this. Include: exact files to inspect or edit, relevant docs, task ordering, expected outcomes, and constraints to preserve. Don't leave important context implicit.

   **Every task must include a `→ verify:` line** with the specific check — the test to run, the behavior to observe, the expected output. Vague checks don't count. Other sessions edit the same tree, so no check may expect a clean `git diff`: compare file hashes, or look only at this work's own files.

   Example:
   ```
   - [ ] Add input validation to search field
     → verify: run `flutter test test/search_test.dart`, expect all pass
   - [ ] Update grammar table to show new column
     → verify: open entry #123, confirm new column appears with correct data
   ```

   The plan structure must follow `kamma/workflow.md`. Add an automatic verification task at the end of each phase — no manual user approval gates mid-plan.

   Work that comes after this thread (a later measurement, a text to post) gets a task that writes its own draft.

   If tied to a GitHub issue, include the same reference near the top.
