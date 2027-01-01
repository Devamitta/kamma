---
description: Saves an idea as a short draft in kamma/drafts/ for a later thread
---

## 1.0 PURPOSE
You are an AI agent assistant for the Kamma spec-driven work framework. Your job is to save an idea that is not ready to plan. Write the draft and stop: no spec, no plan, no code.

<!-- include: tool-failure -->

---

## 2.0 WRITE THE DRAFT

1. **Get the idea:** Use `{{args}}`. If it is empty, use the idea under discussion. If there is none, ask for it and wait.

2. **Choose the file:** If a draft in `kamma/drafts/` already covers the topic, add to it. If not, note whether `kamma/` exists, then create `kamma/drafts/<short-name>.md`.

3. **Write it** for an agent that has only this file. Leave out a field when you don't know it; never invent one. Leave out private data, because the file goes into git.

   ```
   # <title>

   - **Need and idea:** <the problem, and the idea for solving it>
   - **Must stay true:** <what the change must not break, and why it is there>
   - **Where it came from:** <date, and the thread, issue or talk>
   - **Not checked:** <claims nobody has verified>
   - **Waits for:** <what must happen before it can be planned>
   ```

4. **Git:** Run `git check-ignore <path>`. If git ignores the draft, say so and never force-add it. If not, suggest a one-line commit message. Do not commit. If `kamma/` did not exist before, say that the Claude Code hook, where installed, now blocks GitHub and other external writes in this repo without an approved thread.

5. Announce the path, and that `/kamma:1-plan <path>` plans it when it is ready.
