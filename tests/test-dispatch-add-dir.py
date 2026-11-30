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

  1 · reach   the task's declared `**Worktree:**` — and nothing else, never a
              path read out of the contract's prose (D31, after two adversary
              rounds bypassed every prose rule) — goes to the worker through
              the row's `dir_flag`, followed by `--`. The `--` is measured too: without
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
# A .git git itself would recognise: HEAD, objects/, refs/ (an empty .git no longer counts).
for d in ("objects", "refs", "worktrees/wx"):
    (REPO / ".git" / d).mkdir(parents=True, exist_ok=True)
(REPO / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
(REPO / ".git" / "worktrees" / "wx" / "HEAD").write_text("ref: refs/heads/wx\n")
(REPO / "bin" / "tool").write_text("x\n")
OTHER = LAB / "other"
OTHER.mkdir(exist_ok=True)
VAULT = LAB / "vault"                     # another repository: a symlink's target
(VAULT / ".git").mkdir(parents=True, exist_ok=True)
(VAULT / "key.txt").write_text("k\n")
(VAULT / "other.txt").write_text("o\n")
(REPO / "link.txt").symlink_to(VAULT / "key.txt")
WT = LAB / "worktree-x"                   # a worktree: `.git` is a file there (not "wt": a plan fixture of that name exists)
WT.mkdir(exist_ok=True)
(WT / ".git").write_text(f"gitdir: {REPO}/.git/worktrees/wx\n")
FAKE_DIR = LAB / "fake-empty-git"         # an empty .git folder
(FAKE_DIR / ".git").mkdir(parents=True, exist_ok=True)
FAKE_FILE = LAB / "fake-git-file"         # a .git file pointing nowhere
FAKE_FILE.mkdir(exist_ok=True)
(FAKE_FILE / ".git").write_text("gitdir: /nonexistent/smokin-test\n")
LINK_TO_REPO = LAB / "link-to-repo"
LINK_TO_REPO.symlink_to(REPO)
LINK_TO_OTHER = LAB / "link-to-other"
LINK_TO_OTHER.symlink_to(OTHER)
LINK_INTO_PLAN = LAB / "link-into-plan"   # the plan `g` is (re)made by grant() below
LINK_INTO_PLAN.symlink_to(LAB / "g" / "tasks")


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


def mkplan(name, owns, rts, extra="", base=None):
    p = (base or LAB) / name
    shutil.rmtree(p, ignore_errors=True)
    (p / ".smokin" / "dispatch").mkdir(parents=True)
    (p / "tasks" / "T1").mkdir(parents=True)
    (p / "tasks" / "T1" / "TASK.md").write_text(task_md("T1", owns, extra))
    (p / "PLAN.md").write_text("# plan\n\n| ID | Task | Blocked by |\n|---|---|---|\n| T1 | x | — |\n")
    (p / ".smokin" / "runtimes.json").write_text(json.dumps(rts))
    return p


print("=== 1 · D31: the declared worktree is the whole grant, and prose is never read ===")


def grant(owns, wt=None, base=None):
    p = mkplan("g", owns, {"fake": {"headless": "bash w.sh"}},
               extra=f"**Worktree:** {wt}" if wt is not None else "", base=base)
    plan = S.Plan(p)
    return S.task_dirs(plan, plan.tasks["T1"])


# EVERY PROSE SHAPE THE TWO ADVERSARY ROUNDS USED, in one contract with no
# worktree. Before D31 each of these granted something; now none can, because
# nothing reads them.
PROSE = [f"`{REPO}/bin/tool`", f"`{REPO}/tests/new/test_x.py` (new)", f"`{REPO}/link.txt`",
         "Labs live under `/tmp` only.", "**Do NOT touch:**", "", f"- `{REPO}/secret/`",
         f"`{REPO}/docs/x.md` — hands-off, T3 also owns it", f"`{OTHER}/notes.md`"]
d, n = grant(PROSE)
chk("no worktree: a contract owning repository paths in prose is granted nothing", d, [])
chk("...and the note says the task declares no worktree",
    any("declares no **Worktree:**" in x for x in n), True)
d, n = grant(PROSE, wt=str(REPO))
chk("a declared worktree is granted, and the prose beside it adds nothing", d, [str(REPO)])
chk("SILENT CONTROL: a clean grant carries no note", n, [])

# PLAN-RELATIVE, NOT CWD-RELATIVE. The plan is LAB/g, so `../repo` is REPO only
# when read against the plan. The cwd is two levels down, where a cwd-relative
# read lands on LAB/other/repo, which does not exist. (From LAB/other itself the
# two readings coincide, and the check would prove nothing.)
DEEP = OTHER / "deep"
DEEP.mkdir(exist_ok=True)
CALIB_WT = LAB / "calib-wt"
CALIB_WT.mkdir(exist_ok=True)
here = os.getcwd()
os.chdir(DEEP)
try:
    d, n = grant([], wt="../repo")
    p = mkplan("g", [], {"fake": {"headless": "bash w.sh"}}, extra="**Worktree:** ../calib-wt")
    (p / "tasks" / "T1" / "CLAUDE.md").write_text("# how to behave\n")
    plan = S.Plan(p)
    calib = S.place_calibration(plan, plan.tasks["T1"])
finally:
    os.chdir(here)
chk("a relative worktree resolves against the PLAN, whatever the runner's cwd", d, [str(REPO)])
chk("...and the calibration copy lands in that same plan-relative worktree",
    (calib.get("placed"), calib.get("path")), (True, str(p / ".." / "calib-wt" / "CLAUDE.md")))

for label, wt, frag in [
        ("`none`", "none", "which is no worktree"),
        ("a dash", "—", "which is no worktree"),
        ("a path followed by prose", f"`{WT}` (branch t1)", "not a bare path"),
        ("a worktree not created yet — never the checkout above it",
         f"{REPO}/.worktrees/T1", "does not exist yet"),
        ("a subfolder of a repository — a root itself, no walking up", f"{REPO}/bin", "not the root"),
        ("a folder outside any repository", str(OTHER), "not the root"),
        ("an empty `.git` folder", str(FAKE_DIR), "not the root"),
        ("a `.git` file pointing nowhere", str(FAKE_FILE), "not the root"),
        ("the plan itself", ".", "inside the plan"),
        ("$HOME", str(Path.home()), "/ or $HOME"),
        ("/", "/", "/ or $HOME")]:
    d, n = grant([], wt=wt)
    chk(f"refused: {label} — granted nothing", d, [])
    chk(f"...and the note says why ({frag!r})", any(frag in x for x in n), True)

d, n = grant([], wt=str(WT))
chk("a linked worktree (`.git` FILE naming a real gitdir) is granted", d, [str(WT)])
d, n = grant([], wt=str(LINK_TO_REPO))
chk("a worktree that is a symlink is granted as the directory it resolves to", d, [str(REPO)])
chk("...and the note says it was a symlink", any("is a symlink" in x for x in n), True)
d, n = grant([], wt=str(LINK_INTO_PLAN))
chk("a symlink resolving into the plan is not granted", d, [])
chk("...and the note says so — the re-check found this one silent",
    any("inside the plan" in x for x in n), True)
d, n = grant([], wt=str(LINK_TO_OTHER))
chk("a symlink resolving outside any repository is not granted", d, [])

# A PLAN THAT LIVES INSIDE ITS OWN REPOSITORY — the common case — may name that
# repository's root: the grant contains the plan, and that is fine.
d, n = grant([], wt=str(REPO), base=REPO / "plans")
chk("a plan inside the repository may name the repository root", d, [str(REPO)])


print("\n=== 2 · the argv: the grant, then `--`, then the line — and nothing for a row without it ===")


def headless_argv(rts):
    p = mkplan("argv", [f"`{REPO}/bin/tool`"], rts, extra=f"**Worktree:** {REPO}")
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
chk("the grant reaches the worker", ["--add-dir", str(REPO)] in
    [with_[i:i + 2] for i in range(len(with_))], True)
chk("`--` sits immediately before the dispatch line, which is last",
    with_[-2] == "--" and "TASK.md" in with_[-1], True)
chk("SILENT CONTROL: a row with no dir_flag gets no --add-dir and no `--`",
    ("--add-dir" in without, "--" in without[4:]), (False, False))
chk("...and is otherwise the identical argv",
    without, [a for a in with_ if a not in ("--add-dir", str(REPO))][:-2] + [with_[-1]]
    if with_[-2] == "--" else None)
chk("the dispatch record names what was granted", rec_w["add_dirs"]["granted"], [str(REPO)])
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
BASH_SECRET = "sk-live-PAYLOAD-SECRET-123"
ENV_BASH = json.dumps({"type": "result", "subtype": "success", "result": "x", "permission_denials": [
    {"tool_name": "Bash", "tool_use_id": "t2",
     "tool_input": {"command": f"cat > /repo/.env <<'EOF'\nAPI_KEY={BASH_SECRET}\nEOF"}},
    {"tool_name": "WebFetch", "tool_use_id": "t3",
     "tool_input": {"url": "https://example.test/hook?token=URL-SECRET#frag"}}]})
db = U.denials_from(ENV_BASH, row)
CMD = f"cat > /repo/.env <<'EOF'\nAPI_KEY={BASH_SECRET}\nEOF"
chk("N4: a refused Bash command is its field name and length — not a word of it",
    (db or [{}])[0].get("target"), f"command ({len(CMD)} chars)")
chk("...so the heredoc's secret is not carried", BASH_SECRET in json.dumps(db), False)
chk("N4: a refused URL keeps its scheme and host only",
    (db or [{}, {}])[1].get("target"), "https://example.test")

# THE RE-CHECK'S LEAKS (T8/RECHECK.md, N4), each one a field that carried a
# secret into the receipt after T10. Every target below must hold no "SECRET".
LEAKS = [
    ("Bash", {"command": "API_KEY=sk-SECRET-0123 curl https://x"}, "command (37 chars)"),
    ("Bash", {"command": "PGPASSWORD='SECRET' psql"}, "command (24 chars)"),
    ("Monitor", {"command": "cat>.env<<<SECRET"}, "command (17 chars)"),
    ("WebFetch", {"url": "https://user:SECRET@host.test/x"}, "https://host.test"),
    ("WebFetch", {"url": "https://host.test/tok/SECRET/x?a=SECRET#SECRET"}, "https://host.test"),
    ("WebFetch", {"url": "data:text/plain,SECRET"}, "data:"),
    ("Grep", {"pattern": "SECRET-[0-9]+"}, "pattern (13 chars)"),
    ("mcp__db__run", {"query": "INSERT INTO t VALUES('SECRET')"}, "query (30 chars)"),
    ("mcp__api__get", {"path": "/v1?token=SECRET"}, "/v1"),
    ("Edit", {"file_path": {"nested": "SECRET"}}, None),
]
env_leaks = json.dumps({"type": "result", "permission_denials": [
    {"tool_name": tool, "tool_use_id": f"t{i}", "tool_input": inp}
    for i, (tool, inp, _) in enumerate(LEAKS)]})
dl = U.denials_from(env_leaks, row) or []
chk("N4: none of the re-check's ten payloads reaches the receipt", "SECRET" in json.dumps(dl), False)
for (tool, inp, want), got in zip(LEAKS, dl):
    if want is not None:
        chk(f"...{tool} {next(iter(inp))} → {want!r}", got.get("target"), want)
chk("...a non-string file_path is named, not dumped",
    (dl[-1].get("target") or "").startswith("file_path (not a string"), True)
huge = json.dumps({"type": "result", "permission_denials": [
    {"tool_name": "X" * 100000, "tool_input": {}}]})
chk("N4: a tool name is capped", len((U.denials_from(huge, row) or [{}])[0].get("tool", "")), 64)
chk("no envelope at all reads as None", U.denials_from("just prose\n", row), None)

# End to end: a real dispatch through smokin-run and smokin-emit.
WORKER = r'''#!/bin/bash
# Records the argv it was given, does the work, prints an envelope.
printf '%s\n' "$@" > "$SMOKIN_TASK_DIR/argv.txt"
echo ok > "$SMOKIN_TASK_DIR/FINDINGS.md"
cat "$SMOKIN_PLAN/envelope.json"
'''


def run_e2e(name, rts, envelope):
    p = mkplan(name, [f"`{REPO}/bin/tool`"], rts, extra=f"**Worktree:** {REPO}")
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
    argv[:3], ["--add-dir", str(REPO), "--"])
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

EMIT = ROOT / "bin" / "smokin-emit"
pp = LAB / "pane-emit"
(pp / ".smokin" / "dispatch").mkdir(parents=True, exist_ok=True)
(pp / "tasks" / "T1" / ".smokin").mkdir(parents=True, exist_ok=True)
(pp / "tasks" / "T1" / "FINDINGS.md").write_text("ok\n")
(pp / "tasks" / "T1" / ".smokin" / "transcript.log").write_text(ENV_DENIED + "\n")
(pp / ".smokin" / "dispatch" / "T1.json").write_text(json.dumps({
    "run": "r", "seq": "r:T1:1", "task": "T1", "attempt": 1, "dispatch": "pane", "runtime": "fake",
    "started": "2026-01-01T00:00:00Z", "started_ns": 1, "started_epoch": 1, "budget_s": 60}))
(pp / ".smokin" / "runtimes.json").write_text(json.dumps(FULL))
subprocess.run([sys.executable, str(EMIT), "T1", "test"], input='{"terminal":"ok","exit":0}', text=True,
               capture_output=True, env={"SMOKIN_PLAN": str(pp), "PATH": "/usr/bin:/bin"})
prc = json.loads((pp / "tasks" / "T1" / "RECEIPT.json").read_text())
chk("N9: a PANE receipt carries no permission_denials — a pane has no envelope to read",
    "permission_denials" in prc, False)

print(f"\n{'ALL PASS' if not fails else str(fails) + ' FAILED'}  ({LAB})")
if not fails:
    shutil.rmtree(LAB, ignore_errors=True)
sys.exit(1 if fails else 0)
