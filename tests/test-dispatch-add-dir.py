#!/usr/bin/env python3
"""A headless worker can reach the repository its task owns, and a refusal is visible.

THE DEFECT, measured on Claude Code 2.1.332 (cc-332-alignment T1). A headless
worker starts with cwd = the plan root, and a Smokin plan is not the repository
its tasks change. The worker's Edit to a file in that repository was REFUSED —
"you haven't granted it yet" — and the run still exited 0 with `subtype:
success`, `is_error: false`. Only the envelope's `permission_denials` said so.
Read-only git and `rm` there ran. So the worker could do everything except the
work, and a worker that could not and a worker that did not looked the same.

Two halves, each with its own control:

  1 · reach   the directories the contract owns outside the plan go to the
              worker through the row's `dir_flag`, the narrowest directory per
              owned path, followed by `--`. The `--` is measured too: without
              it `--add-dir` took the dispatch line as one more directory and
              the CLI exited 1. A row with no `dir_flag` is byte-for-byte as
              before — that is the silent control.
  2 · refusal the envelope's `permission_denials` reaches RECEIPT.json, as
              tool + target only, never the payload. A row with no
              `denials_from` writes no key at all, and an envelope that says
              nothing was refused writes `[]` — absent and empty are different.

    python3 tests/test-dispatch-add-dir.py
"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SMOKIN = ROOT / "bin" / "smokin"
TEMPLATE = ROOT / "templates" / "runtimes.json"
LAB = Path(tempfile.mkdtemp(prefix="smokin-adddir."))
fails = 0

spec = importlib.util.spec_from_loader(
    "smokinmod", importlib.machinery.SourceFileLoader("smokinmod", str(SMOKIN)))
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)
uspec = importlib.util.spec_from_file_location("U", ROOT / "bin" / "smokin_usage.py")
U = importlib.util.module_from_spec(uspec)
uspec.loader.exec_module(U)


def chk(label, got, want):
    global fails
    if got == want:
        print(f"  \033[32mPASS\033[0m  {label}")
    else:
        fails += 1
        print(f"  \033[31mFAIL\033[0m  {label} — want {want!r}, got {got!r}")


# A repository OUTSIDE the plan, as in every real plan this tool runs.
REPO = LAB / "repo"
for d in ("bin", "tests", "secret", "docs"):
    (REPO / d).mkdir(parents=True, exist_ok=True)
(REPO / ".git").mkdir(exist_ok=True)
(REPO / "bin" / "tool").write_text("x\n")
OTHER = LAB / "other"
OTHER.mkdir(exist_ok=True)


def task_md(tid, owns, extra=""):
    return "\n".join([
        f"# {tid} — fixture", "", "**Status:** NOT STARTED",
        f"**Owner:** worker-{tid}", "**Blocked by:** — · **Blocks:** —",
        "**Dispatch:** inproc · **Runtime:** `fake`",
        "**Budget:** 60 · **Interrupt:** no · **Watch:** no", extra,
        "", "## What you own", *owns,
        "", "## Steps", "1. work",
        "", "## Done means", "```", f"test -s tasks/{tid}/FINDINGS.md", "```",
        "", "## Do NOT", "- Do NOT stray."]) + "\n"


def mkplan(name, owns, rts, extra=""):
    p = LAB / name
    shutil.rmtree(p, ignore_errors=True)
    (p / ".smokin" / "dispatch").mkdir(parents=True)
    (p / "tasks" / "T1").mkdir(parents=True)
    (p / "tasks" / "T1" / "TASK.md").write_text(task_md("T1", owns, extra))
    (p / "PLAN.md").write_text("# plan\n\n| ID | Task | Blocked by |\n|---|---|---|\n| T1 | x | — |\n")
    (p / ".smokin" / "runtimes.json").write_text(json.dumps(rts))
    return p


print("=== 1 · which directories a contract owns, read the way Grillin reads them ===")
OWNS = [f"`{REPO}/bin/tool`",                          # a file  -> its folder
        f"`{REPO}/tests/new/test_x.py` (new)",          # new file, new folder -> nearest that exists
        f"`{REPO}/secret/` — do NOT touch this",        # disclaimed
        f"`{OTHER}/notes.md` (read-only)",              # cited, not claimed
        "`tasks/T1/REPORT.md`",                          # inside the plan
        "`~/smokin-test-not-a-real-file.md`",            # nearest existing dir is $HOME
        "`<repo>/placeholder.py`"]                       # a template placeholder
p = mkplan("dirs", OWNS, {"fake": {"headless": "bash w.sh"}})
plan = S.Plan(p)
dirs, notes = S.task_dirs(plan, plan.tasks["T1"])
chk("an owned file grants its own folder, an owned new file the nearest folder that exists",
    sorted(dirs), sorted([str(REPO / "bin"), str(REPO / "tests")]))
chk("a disclaimed path is not granted", str(REPO / "secret") in dirs, False)
chk("a read-only citation is not granted", str(OTHER) in dirs, False)
chk("the repository root is NOT granted when the contract owns nothing at its root",
    str(REPO) in dirs, False)
chk("a path whose nearest folder is $HOME is refused, and the note says why",
    any("wider than the contract owns" in n for n in notes), True)
chk("...and $HOME itself is not in the grant", str(Path.home()) in dirs, False)

p = mkplan("wt", [f"`{REPO}/bin/tool`"], {"fake": {"headless": "bash w.sh"}},
           extra=f"**Worktree:** {REPO}")
plan = S.Plan(p)
dirs, _ = S.task_dirs(plan, plan.tasks["T1"])
chk("a declared worktree is granted whole, and swallows the narrower path inside it",
    dirs, [str(REPO)])

# GRILLIN AGREES. The two tools must read one list the same way; if Grillin is
# beside the checkout, ask it rather than restate it.
G = Path(os.environ.get("GRILLIN_HOME", Path.home() / "grillin")) / "scripts" / "validate-plan.py"
if G.is_file():
    gspec = importlib.util.spec_from_loader(
        "grillinmod", importlib.machinery.SourceFileLoader("grillinmod", str(G)))
    Gm = importlib.util.module_from_spec(gspec)
    gspec.loader.exec_module(Gm)
    text = task_md("T1", OWNS)
    chk("Smokin's owned paths are exactly Grillin's", S.owned_paths(text), Gm._owned_paths(text))
else:
    print("  (grillin not beside this checkout — the agreement check did not run)")


print("\n=== 2 · the argv: the grant, then `--`, then the line — and nothing for a row without it ===")


def headless_argv(rts):
    p = mkplan("argv", [f"`{REPO}/bin/tool`"], rts)
    cap = {}

    class FakePopen:
        def __init__(self, argv, **kw):
            cap["argv"] = list(argv)
            self.pid = 4242
    real = S.subprocess.Popen
    S.subprocess.Popen = FakePopen
    try:
        plan = S.Plan(p)
        S.launch(plan, plan.tasks["T1"], S.runtimes(plan))
    finally:
        S.subprocess.Popen = real
    rec = json.loads((p / ".smokin" / "dispatch" / "T1.json").read_text())
    return cap.get("argv") or [], rec


with_, rec_w = headless_argv({"fake": {"headless": "bash w.sh", "dir_flag": "--add-dir {DIR}"}})
without, rec_wo = headless_argv({"fake": {"headless": "bash w.sh"}})
chk("both arms actually launched something", bool(with_) and bool(without), True)
chk("the grant reaches the worker", ["--add-dir", str(REPO / "bin")] in
    [with_[i:i + 2] for i in range(len(with_))], True)
chk("`--` sits immediately before the dispatch line, which is last",
    with_[-2] == "--" and "TASK.md" in with_[-1], True)
chk("SILENT CONTROL: a row with no dir_flag gets no --add-dir and no `--`",
    ("--add-dir" in without, "--" in without[4:]), (False, False))
chk("...and is otherwise the identical argv",
    without, [a for a in with_ if a not in ("--add-dir", str(REPO / "bin"))][:-2] + [with_[-1]]
    if with_[-2] == "--" else None)
chk("the dispatch record names what was granted", rec_w["add_dirs"]["granted"], [str(REPO / "bin")])
chk("...and, for a row that cannot pass it, says the worker was given nothing and why",
    (rec_wo["add_dirs"]["granted"], rec_wo["add_dirs"]["how"]),
    ([], "this runtime row names no dir_flag"))
tpl = json.loads(TEMPLATE.read_text())
chk("the shipped claude row declares dir_flag", tpl["claude"].get("dir_flag"), "--add-dir {DIR}")
chk("...and denials_from", (tpl["claude"].get("denials_from") or {}).get("path"), "permission_denials")


print("\n=== 3 · a refusal reaches the receipt, without the payload ===")
# The envelope line, trimmed of fields nothing reads, otherwise as the CLI
# printed it in T1's run A2 (2.1.332).
SECRET = "sk-not-a-real-key-but-a-payload"
ENV_DENIED = json.dumps({"type": "result", "subtype": "success", "is_error": False,
                         "result": "5. REFUSED", "permission_denials": [
                             {"tool_name": "Edit", "tool_use_id": "toolu_01",
                              "tool_input": {"file_path": "/tmp/t1lab/repo-a/a.txt",
                                             "old_string": "hello", "new_string": SECRET,
                                             "replace_all": False}}]})
ENV_CLEAN = json.dumps({"type": "result", "subtype": "success", "is_error": False,
                        "result": "done", "permission_denials": []})
row = {"denials_from": {"select": "last", "match": {"type": "result"}, "path": "permission_denials"}}
d = U.denials_from("prose\n" + ENV_DENIED + "\nmore prose\n", row)
chk("a refused Edit is read as tool + target", d, [{"tool": "Edit", "target": "/tmp/t1lab/repo-a/a.txt"}])
chk("...and the worker's payload is not carried", SECRET in json.dumps(d), False)
chk("SILENT CONTROL: an envelope that refused nothing reads as [] — not as absent",
    U.denials_from(ENV_CLEAN, row), [])
chk("a row that declares no denials_from reads as None", U.denials_from(ENV_DENIED, {}), None)
chk("no envelope at all reads as None", U.denials_from("just prose\n", row), None)

# End to end: a real dispatch through smokin-run and smokin-emit.
WORKER = r'''#!/bin/bash
# Records the argv it was given, does the work, prints an envelope.
printf '%s\n' "$@" > "$SMOKIN_TASK_DIR/argv.txt"
echo ok > "$SMOKIN_TASK_DIR/FINDINGS.md"
cat "$SMOKIN_PLAN/envelope.json"
'''


def run_e2e(name, rts, envelope):
    p = mkplan(name, [f"`{REPO}/bin/tool`"], rts)
    (p / "w.sh").write_text(WORKER)
    (p / "envelope.json").write_text(envelope + "\n")
    r = subprocess.run([str(SMOKIN), "run", str(p), "--interval", "1", "--max-ticks", "10",
                        "--max-wait", "1"], capture_output=True, text=True, timeout=120)
    rc = json.loads((p / "tasks" / "T1" / "RECEIPT.json").read_text())
    argv = (p / "tasks" / "T1" / "argv.txt").read_text().splitlines()
    return r.returncode, rc, argv


# result_from AS THE SHIPPED claude ROW HAS IT. Without it the receipt's `result`
# falls back to the transcript tail, which IS the envelope — payload included.
# That fallback is older than this file and documented ("a runtime that declares
# no envelope reaches the tail exactly as before"); the first run of this
# harness tripped over it and blamed `permission_denials`, which was clean.
FULL = {"fake": {"headless": "bash w.sh", "dir_flag": "--add-dir {DIR}",
                 "result_from": {"select": "last", "match": {"type": "result"}, "path": "result"},
                 **row}}
code, rc, argv = run_e2e("e2e-denied", FULL, ENV_DENIED)
chk("end to end: the run completes", code, 0)
chk("...the worker really received the grant and the `--`",
    argv[:3], ["--add-dir", str(REPO / "bin"), "--"])
chk("...and RECEIPT.json carries the refusal", rc.get("permission_denials"),
    [{"tool": "Edit", "target": "/tmp/t1lab/repo-a/a.txt"}])
chk("...without the payload, in the refusal or anywhere else in the receipt",
    (SECRET in json.dumps(rc.get("permission_denials")), SECRET in json.dumps(rc)), (False, False))
chk("...and `result` is the worker's answer, lifted, not the envelope", rc.get("result"), "5. REFUSED")
code, rc, argv = run_e2e("e2e-clean", FULL, ENV_CLEAN)
chk("SILENT CONTROL end to end: nothing refused is recorded as []", rc.get("permission_denials"), [])
code, rc, argv = run_e2e("e2e-inert", {"fake": {"headless": "bash w.sh"}}, ENV_DENIED)
chk("SILENT CONTROL end to end: a row with neither key writes no permission_denials",
    "permission_denials" in rc, False)
chk("...and its worker got no --add-dir", "--add-dir" in argv, False)

print(f"\n{'ALL PASS' if not fails else str(fails) + ' FAILED'}  ({LAB})")
if not fails:
    shutil.rmtree(LAB, ignore_errors=True)
sys.exit(1 if fails else 0)
