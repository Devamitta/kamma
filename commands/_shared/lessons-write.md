3. Append each observation to `kamma/lessons.md` as a one-liner (create the file if needed), also when it repeats an older line, because `/kamma:improve` counts repeats:
   ```
   - YYYY-MM-DD [TAG] Short description of what happened
   ```
   Only the lines: no headers, no "no lessons" entries.

   If the lesson is about kamma itself, write `- YYYY-MM-DD [TAG] [KAMMA] <prompt>: <problem>, <change wanted>` and skip steps 4 to 6 for it. Then count the ones in all repos since the last improve run:
   ```bash
   find "$HOME" -maxdepth 6 \( -name '.?*' -o -name Library -o -name node_modules \) -prune -o -type f \( -path '*/kamma/lessons.md' -o -path '*/kamma/improve.md' \) -exec grep -h '' {} + | awk '/^Last run: /{if($3>d)d=$3} /^- [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] .*\[KAMMA\]/{a[++n]=$2} END{for(i=1;i<=n;i++)if(a[i]>d)c++;print c+0}'
   ```
   At 10 or more, print one line: "<N> suggestions for kamma are waiting, run `/kamma:improve` when you like." Do not wait for an answer or start it yourself.
4. Classify each lesson you just added that suggests a lasting improvement:
   - `local`: specific to this repo
   - `global`: useful across projects
5. Write to the right target. If the rule is already there, sharpen it instead of adding it again:
   - **Local** → repo root instruction file (`AGENTS.md` > `AGENT.md` > `CLAUDE.md`; create `AGENTS.md` if none exist)
   - **Global** → the first that exists:
     1. `~/.agents/AGENTS.md`
     2. The running agent's own global file:

        | CLI Agent | Global instruction file |
        |---|---|
        | Claude Code | `~/.claude/CLAUDE.md` |
        | Codex | `~/.codex/AGENTS.md` |
        | Gemini CLI | `~/.gemini/GEMINI.md` |
        | Kilo Code | `~/.config/kilocode/AGENTS.md` |
        | OpenCode | `~/.config/opencode/AGENTS.md` |

     3. If neither exists, create `~/.agents/AGENTS.md`.
6. Keep additions to one or two sentences per rule. Name the file and the reason.
7. These files came after the privacy scan and the file list. Scan your new lines the same way, and tell the user to add each file that git does not ignore.
8. Leave recurring or cross-repo patterns in `lessons.md` for `/kamma:improve`.
