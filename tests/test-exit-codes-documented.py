#!/usr/bin/env python3
"""Every exit code `smokin status` can return has to be written down.

THE DEFECT, as the QA sweep of 2026-09-22 found it (F2, ruling D22). The exit
codes were documented in three places and no place had them all:

  README, the commands table   one code  — `1` = something is running
  README, under that table     five      — 0, 1, 2, 3, 4, headed by no command
  README, the `run` table      four      — 0, 3, 4, 5, headed as `run`'s
  CHANGELOG, the update policy five      — 0, 1, 3, 4, 5

`status` returns six. `5` appeared in no documentation that named `status`, and
`2` appeared in no table at all. Worse, the code a healthy plan actually returns
was labelled a fault: `3` read *"stuck — nothing running and nothing ready.
Something is wrong"*, and `smokin status ~/plans/qa-open-ends` printed
`3/9 verified · frontier: T4, T5, T9 · at rest — safe to update` and exited 3.
Three tasks ready, nothing wrong, and the exit code said otherwise.

WHY THIS HARNESS DERIVES RATHER THAN COPIES. A check that holds its own list of
six codes is a fourth place for the ladder to drift. This one reads the exit
codes out of `bin/smokin` itself, with `ast`, and reads the documented ones out
of README's table — so the only way to satisfy it is to make the document match
the code. A new `return` in the `status` branch fails this check until someone
writes the code down, which is the whole point.

It asserts nothing about what any code MEANS or RETURNS. D22 is a documentation
ruling: the ladder is correct and stays exactly as it is.

    python3 tests/test-exit-codes-documented.py
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SMOKIN = ROOT / "bin" / "smokin"
README = ROOT / "README.md"

fails = 0


def chk(label, got, want):
    global fails
    if got == want:
        print(f"  \033[32mPASS\033[0m  {label}")
    else:
        fails += 1
        print(f"  \033[31mFAIL\033[0m  {label} — want {want!r}, got {got!r}")


# ---------------------------------------------------------------- from the code

def ints_returned(node):
    """Every integer a `return` inside this node can hand back.

    Walks the returned EXPRESSION, not just its top level, because the live code
    returns `5 if unintegrated_branches(plan) else 0` — one statement, two codes.
    A check that read only `Return.value` as a constant would miss both.
    """
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Return) and n.value is not None:
            for c in ast.walk(n.value):
                if isinstance(c, ast.Constant) and isinstance(c.value, int) \
                        and not isinstance(c.value, bool):
                    out.add(c.value)
    return out


def test_of(node):
    return ast.unparse(node.test) if isinstance(node, ast.If) else ""


tree = ast.parse(SMOKIN.read_text())
main = next((f for f in ast.walk(tree)
             if isinstance(f, ast.FunctionDef) and f.name == "main"), None)

print("=== 1 · the source is readable at all ===")
chk("bin/smokin parses, and has a main()", main is not None, True)
if main is None:
    sys.exit(1)

# The branch that serves `status`. Found by its own condition, so renaming a
# variable or moving the block cannot silently empty this harness out.
branch = None
for node in ast.walk(main):
    t = test_of(node)
    if "a.cmd in" in t and "'status'" in t:
        branch = node
        break
chk("the status branch is found by its own condition", branch is not None, True)
if branch is None:
    sys.exit(1)

# `present` shares the branch and is a different command, so its own `return`
# does not count as one of `status`'s.
present_only = set()
for node in ast.walk(branch):
    if test_of(node) == "a.cmd == 'present'":
        present_only |= ints_returned(node)

branch_codes = ints_returned(branch) - (present_only - {0})

# Guards that run before any command is dispatched are reachable by every
# command, `status` included. Everything before the first `if a.cmd == …`.
pre = set()
for stmt in main.body:
    if test_of(stmt).startswith("a.cmd =="):
        break
    pre |= ints_returned(stmt)

chk("the pre-dispatch guards can only return 2", pre, {2})

from_code = sorted(branch_codes | pre)
print(f"\n  derived from bin/smokin: {from_code}")

# A floor on the derivation itself. If a refactor made the walk return nothing,
# every comparison below would pass vacuously — the failure mode that makes a
# check worse than no check.
chk("the derivation found a plausible number of codes", len(from_code) >= 5, True)
chk("1 is among them, since the update policy turns on it", 1 in from_code, True)

# ------------------------------------------------------------ from the document

body = README.read_text()
HEADING = "### What `smokin status` returns"
chk("README has one table, in one place, for status's codes",
    body.count(HEADING), 1)

section = body.split(HEADING, 1)[1] if HEADING in body else ""
section = section.split("\n## ", 1)[0]
documented = sorted({int(m) for m in re.findall(r"^\| `(\d+)` \|", section, re.M)})
print(f"  documented in README:    {documented}")

print("\n=== 2 · the document and the code agree ===")
chk("every code status can return is documented", documented, from_code)
undocumented = sorted(set(from_code) - set(documented))
chk("no code status can return is missing from the table", undocumented, [])
invented = sorted(set(documented) - set(from_code))
chk("the table invents no code the command cannot return", invented, [])

print("\n=== 3 · the table says which command it describes ===")
chk("the status table names status", "`smokin status`" in HEADING, True)
run_tbl = body.split("## It runs until it is somebody else's turn", 1)
chk("the run table is still there", len(run_tbl) == 2, True)
chk("...and now says it is run's",
    "**This table is `run`'s**" in run_tbl[1][:600], True)

print("\n=== 4 · 3 is not labelled a fault ===")
# D22 step 2: `3` is what a healthy plan with ready work returns. The old label
# called that "something is wrong" — in `status`'s table, it may not.
row3 = next((l for l in section.splitlines() if l.startswith("| `3` |")), "")
chk("the table has a row for 3", bool(row3), True)
chk("...which does not claim nothing is ready",
    "nothing ready" in row3 or "nothing is ready" in row3, False)
chk("...and does not call it a fault", "Something is wrong" in row3, False)
chk("...and tells the reader where the real answer is",
    "frontier" in row3, True)

print("\n=== 5 · the capability table is still a record, not a contract ===")
# D21 lives in DESIGN.md. The findings must survive, and the overstatement
# must not come back: the claim is demoted in words, nothing is deleted.
design = (ROOT / "DESIGN.md").read_text()
FIELDS = ("holds_credentials", "hook_scope", "global_config", "approval_flag",
          "approval_default", "sandbox_vocabulary", "wrapper_trap_reliable",
          "blocked_reportable", "fixed_port", "nested_multiplexer")
missing = [f for f in FIELDS if f not in design]
chk("all ten probe findings are still in DESIGN.md", missing, [])
chk("...and are called a research record, not a contract",
    "research record, not a contract" in design, True)
# The claim itself, measured: nothing outside the docs reads these fields.
readers = []
for f in FIELDS:
    for p in [SMOKIN, ROOT / "bin" / "smokin-run"]:
        if p.is_file() and f in p.read_text():
            readers.append((p.name, f))
chk("no executable reads any of them", readers, [])

print("\n=== 6 · SMOKIN.json, the file agents are told to read, has tick's codes ===")
# THE FILE AN AGENT IS SENT TO WAS THE WRONG ONE (2026-12-02, a real operator
# run). README's "For an agent reading this" says read SMOKIN.json instead of the
# README; its exitCodes listed 0-3 and its howToOperateIt said tick "until exit 0
# or 3", while tick also returns 4 (halted) and 5 (waiting on a person). Derived
# from bin/smokin's own `tick`, as above, so the file cannot drift again.
import json as _json
tick_fn = next((f for f in ast.walk(tree)
                if isinstance(f, ast.FunctionDef) and f.name == "tick"), None)
chk("bin/smokin has a tick()", tick_fn is not None, True)
tick_codes = sorted(ints_returned(tick_fn) | pre) if tick_fn else []
print(f"  derived from tick():      {tick_codes}")
chk("the derivation found tick's halted and waiting codes", {4, 5} <= set(tick_codes), True)
spec = _json.loads((ROOT / "SMOKIN.json").read_text())
listed = sorted(int(k) for k in spec["readThisIfYouAreAnAgent"]["exitCodes"])
chk("SMOKIN.json's exitCodes are exactly what tick can return", listed, tick_codes)
how = " ".join(spec["readThisIfYouAreAnAgent"]["howToOperateIt"])
chk("...and howToOperateIt names every code that ends the loop",
    [c for c in tick_codes if c not in (1, 2) and str(c) not in how], [])

print()
if fails:
    print(f"\033[31m{fails} failed\033[0m")
    sys.exit(1)
print("\033[32mall exit-code documentation checks passed\033[0m")
