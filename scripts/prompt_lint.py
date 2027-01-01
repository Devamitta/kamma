"""Lint Kamma command prompts: broken section refs, unknown slash commands, duplicated gate text."""

import io
import re
import sys
from pathlib import Path

from includes import expand_includes

# Characters after expansion: today's size plus about 10%. Raise a limit on purpose.
SIZE_LIMITS = {
    "0-setup": 8000,
    "1-plan-egm": 33000,
    "1-plan": 13000,
    "2-do": 13000,
    "3-review": 14500,
    "4-finalize": 19500,
    "draft": 2000,
    "eval": 10000,
    "handoff": 3000,
    "improve": 16500,
    "kamma": 45000,
    "loop": 6000,
    "quick": 34500,
    "SKILL": 16500,
}


def check_list_numbers(text: str) -> list[str]:
    """Each item of an ordered list starts at 1 or follows the one before it."""
    problems = []
    last: dict[int, int] = {}
    fence = ""
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            if not fence:
                fence = stripped[:3]
            elif stripped.startswith(fence):
                fence = ""
        if not fence and re.match(r"#{1,6} ", line):
            last = {}
        match = re.match(r"( *)(\d+)\. ", line)
        if fence or not match:
            continue
        indent, number = len(match[1]), int(match[2])
        if number != 1 and number != last.get(indent, 0) + 1:
            problems.append(f"list number {number} out of order: {stripped[:50]!r}")
        last = {depth: n for depth, n in last.items() if depth < indent}
        last[indent] = number
    return problems


def tool_names(labels: list[str]) -> set[str]:
    return {re.split(r"[ (]", label.strip())[0].lower() for label in labels}


# A message may quote prompt text that a Windows console cannot print.
if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(errors="backslashreplace")

repo = Path(sys.argv[1])
cmds = sorted((repo / "commands").glob("*.md"))
known = {p.stem for p in cmds} | {"kamma"}
slash_known = set()
for s in known:
    slash_known.add(s)

problems = []
for p in cmds:
    try:
        text = expand_includes(p.read_text(encoding="utf-8"), repo / "commands/_shared")
    except ValueError as error:
        problems.append((p.name, str(error)))
        continue
    problems.extend((p.name, message) for message in check_list_numbers(text))
    headings = set(re.findall(r"^#{1,4}\s+(\d+\.\d+)\b", text, re.M))
    # references like "Section 4.0", "§5.2", "sections 3.0 through 6.0"
    for m in re.finditer(
        r"(?:Section|Sections|section|sections|§)\s*(\d+\.\d+)(?:\s*(?:through|–|-|and|to)\s*(\d+\.\d+))?",
        text,
    ):
        for ref in filter(None, m.groups()):
            if ref not in headings:
                problems.append(
                    (p.name, f"section ref {ref!r} has no heading in this file")
                )
    for m in re.finditer(r"`/kamma(?::([a-z0-9-]+))?", text):
        name = m.group(1)
        if name and name not in known:
            problems.append(
                (p.name, f"slash command /kamma:{name} has no file in commands/")
            )
    # heading numbers in order
    nums = re.findall(r"^##\s+(\d+\.\d+)\b", text, re.M)
    fl = [float(n) for n in nums]
    if fl != sorted(fl):
        problems.append((p.name, f"top-level section numbers not ascending: {nums}"))
    if len(nums) != len(set(nums)):
        problems.append((p.name, f"duplicate section number in {nums}"))
for p in [*cmds, repo / "skills/kamma/SKILL.md"]:
    name = p.stem
    text = p.read_text(encoding="utf-8")
    try:
        size = len(expand_includes(text, repo / "commands/_shared"))
    except ValueError as error:
        if p not in cmds:  # the loop above already reported a command's error
            problems.append((p.name, str(error)))
        continue
    limit = SIZE_LIMITS.get(name)
    if limit is None:
        problems.append((p.name, "has no size limit in SIZE_LIMITS"))
    elif size > limit:
        problems.append((p.name, f"{size} characters, over the size limit of {limit}"))

# README "Supported Tools" line against the tools sync installs into
readme = (repo / "README.md").read_text(encoding="utf-8")
sync_text = (repo / "scripts/sync.py").read_text(encoding="utf-8")
syncers = re.search(r"^SYNCERS = \{(.*?)^\}", sync_text, re.M | re.S)
listed = re.search(r"^## Supported Tools\n+(.+?)(?=\n\n|\Z)", readme, re.M | re.S)
if not syncers or not listed:
    problems.append(("README.md", "cannot find the tool list to compare"))
else:
    real = tool_names(re.findall(r'"([^"]+)":', syncers[1]))
    named = tool_names(re.sub(r"\([^)]*\)", "", listed[1]).split(","))
    if real != named:
        problems.append(
            ("README.md", f"tool list differs from sync.py: {sorted(real ^ named)}")
        )

print(f"commands scanned: {len(cmds)}")
for f, msg in problems:
    print(f"  {f}: {msg}")
print(f"problems: {len(problems)}")
missing_total = 0

# README table and AGENTS/CLAUDE layout list should name every command
for doc in ("README.md", "AGENTS.md", "skills/kamma/SKILL.md"):
    t = (repo / doc).read_text(encoding="utf-8")
    missing = [
        s
        for s in sorted(known)
        if s != "kamma"
        and not re.search(rf"/kamma:{re.escape(s)}(?![\w-])|`{re.escape(s)}`", t)
    ]
    print(f"{doc}: commands not mentioned by name -> {missing}")
    missing_total += len(missing)

# verbatim paragraph duplication across commands and SKILL.md
files = cmds + [repo / "skills/kamma/SKILL.md"]
paras = {}
for f in files:
    for para in re.split(r"\n\s*\n", f.read_text(encoding="utf-8")):
        para = " ".join(para.split())
        if len(para) >= 200:
            paras.setdefault(para, set()).add(
                f.name if f.parent.name == "commands" else "SKILL.md"
            )
dups = {k: v for k, v in paras.items() if len(v) > 1}
print(f"paragraphs >=200 chars appearing verbatim in 2+ files: {len(dups)}")
print(f"  chars in those paragraphs (counted once): {sum(len(k) for k in dups)}")
total = sum(len(f.read_text(encoding="utf-8")) for f in files)
print(f"  total prompt chars in {len(files)} files: {total}")
sys.exit(1 if problems or missing_total else 0)
