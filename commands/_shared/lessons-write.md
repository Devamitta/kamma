3. Append each observation as a one-liner to `kamma/lessons.md` (create if needed):
   ```
   - YYYY-MM-DD [TAG] Short description of what happened
   ```
   No headers, no preamble, no "no lessons" entries. Just the lines.
4. Read the full `kamma/lessons.md`. For each lesson that suggests a concrete, lasting improvement, classify it:
   - `local`: specific to this repo, its workflow, or its conventions
   - `global`: useful across projects
5. Write to the right target:
   - **Local** → repo root instruction file (prefer `AGENTS.md`, then `AGENT.md`, then `CLAUDE.md`; create `AGENTS.md` if none exist)
   - **Global** → use this discovery order, pick the first that exists:
     1. `~/.agents/AGENTS.md` (cross-agent shared instructions)
     2. The running agent's own global file:

        | CLI Agent    | Global instruction file              |
        |--------------|--------------------------------------|
        | Claude Code  | `~/.claude/CLAUDE.md`                |
        | Codex        | `~/.codex/AGENTS.md`                 |
        | Gemini CLI   | `~/.gemini/GEMINI.md`                |
        | Kilo Code    | `~/.config/kilocode/AGENTS.md`       |
        | OpenCode     | `~/.config/opencode/AGENTS.md`       |

     3. If neither exists, create `~/.agents/AGENTS.md`.
6. Keep additions minimal: one or two sentences per rule. Tell the user which file you updated and why.
7. If no improvements apply, say nothing and move on.
8. Recurring or cross-repo patterns (the same lesson repeating across threads or projects) are consolidated into the kamma framework itself by `/kamma:improve`, not here. Leave them in `lessons.md` for that pass.
