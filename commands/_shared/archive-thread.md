- If `kamma/archive/<thread_id>` exists, pick a unique name first: `mv` would put the thread inside it.
- **Find what names this folder before you move it.** Run both from the repo root:
  ```bash
  git grep --untracked -nF '<thread_id>' -- ':(exclude)kamma/threads/<thread_id>'
  grep -rnF '<thread_id>' kamma --exclude-dir=archive --exclude-dir='<thread_id>'
  ```
  Change each link to the archive path, in other live threads too; a bare name can stay. If git ignores the archive, say that the link works only here. If a script reads or writes there, stop and settle it with the user before the move.
- Move it in one step: `mkdir -p kamma/archive && mv kamma/threads/<thread_id> kamma/archive/<thread_id>`. Never create an `archive/` directory under `kamma/threads/` — that path is reserved for live threads.
- If `kamma/threads.md` exists, delete it (legacy).
