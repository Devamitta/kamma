- **Verify the work is still there before listing it.** A concurrent session's commit, checkout, or reset can absorb or silently revert your changes, and `plan.md` saying something was changed, deleted, or untracked is not proof it still holds. Confirm each listed change against the tree (`git status --short`, plus `git ls-files` for a tracking change) and re-check that any deletion actually landed (`git show --stat`). If something has been reverted or swept into another commit, say so plainly instead of listing it as done.
- The list also holds the project docs and the leftovers thread that you wrote, unless git ignores them.
- `git status` hides ignored files. Run `git check-ignore <paths>` on the changed files and the archive, say which ones will not be in the commit, and never force-add them.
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
