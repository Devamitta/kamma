- **Verify the work is still there before listing it.** A concurrent session's commit, checkout, or reset can absorb or silently revert your changes, and `plan.md` saying something was changed, deleted, or untracked is not proof it still holds. Confirm each listed change against the tree (`git status --short`, plus `git ls-files` for a tracking change) and re-check that any deletion actually landed (`git show --stat`). If something has been reverted or swept into another commit, say so plainly instead of listing it as done.
- Present all three:
  > **Commit message:** `<message>`
  > **Commit description:**
  > - bullet 1
  > - bullet 2
  > - ...
  >
  > **Files changed:**
  > - `path/to/file1`
  > - `path/to/file2`
  > - ...
