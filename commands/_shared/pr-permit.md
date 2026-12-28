**If the user asks for a pull request**, the Claude Code spec gate denies it when the repo has no approved thread, which is normal after the work is finished. Once the branch is pushed, run this as its own command, never chained. It lets through one `gh pr create` in the next 5 minutes, and nothing else. Set it only when the user asked:
```bash
[ -f ~/.claude/hooks/kamma_gate.py ] && python3 ~/.claude/hooks/kamma_gate.py pr-on || true
```
Then run `gh pr create` alone, with options such as `-R` after those words. Give the description with `--body-file` or in single quotes, because the gate refuses `$(...)` and `${...}`.
