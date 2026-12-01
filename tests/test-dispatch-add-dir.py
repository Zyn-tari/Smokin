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


# REPOSITORIES MADE BY GIT (T14). The grant now asks git whether a folder is a
# work-tree root, so a hand-built `.git` would test the imitation, not git.
GENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
GENV.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null")


def git(*a, cwd=None):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main",
                        *a], cwd=cwd, env=GENV, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"fixture git {a}: {r.stderr}")
    return r.stdout


def gitrepo(p):
    p.mkdir(parents=True, exist_ok=True)
    git("init", "-q", str(p))
    git("-C", str(p), "commit", "-q", "--allow-empty", "--no-verify", "-m", "init")
    return p


# A repository OUTSIDE the plan, as in every real plan this tool runs.
REPO = gitrepo(LAB / "repo")
for d in ("bin", "tests", "secret", "docs"):
    (REPO / d).mkdir(parents=True, exist_ok=True)
(REPO / "bin" / "tool").write_text("x\n")
OTHER = LAB / "other"
OTHER.mkdir(exist_ok=True)
VAULT = gitrepo(LAB / "vault")            # another repository: a symlink's target
(VAULT / "key.txt").write_text("k\n")
(VAULT / "other.txt").write_text("o\n")
(REPO / "link.txt").symlink_to(VAULT / "key.txt")
WT = LAB / "worktree-x"                   # a linked worktree: `.git` is a file (not "wt": a plan fixture of that name exists)
git("-C", str(REPO), "worktree", "add", "-q", "-b", "wx", str(WT))
# FOLDERS T12'S HAND CHECK ACCEPTED AND GIT DOES NOT (the re-check's G-cases).
BARE = LAB / "bare.git"
git("init", "-q", "--bare", str(BARE))
JUNK_HEAD = gitrepo(LAB / "junk-head")
(JUNK_HEAD / ".git" / "HEAD").write_text("junk\n")
FMT99 = gitrepo(LAB / "format-99")
git("-C", str(FMT99), "config", "core.repositoryformatversion", "99")
AWAY = gitrepo(LAB / "worktree-away")
git("-C", str(AWAY), "config", "core.worktree", str(LAB / "other"))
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


def task_md(tid, owns, extra="", steps=("1. work",)):
    return "\n".join([
        f"# {tid} — fixture", "", "**Status:** NOT STARTED",
        f"**Owner:** worker-{tid}", "**Blocked by:** — · **Blocks:** —",
        "**Dispatch:** inproc · **Runtime:** `fake`",
        "**Budget:** 60 · **Interrupt:** no · **Watch:** no", extra,
        "", "## What you own", *owns,
        "", "## Steps", *steps,
        "", "## Done means", "```", f"test -s tasks/{tid}/FINDINGS.md", "```",
        "", "## Do NOT", "- Do NOT stray."]) + "\n"


def mkplan(name, owns, rts, extra="", base=None, steps=("1. work",)):
    p = (base or LAB) / name
    shutil.rmtree(p, ignore_errors=True)
    (p / ".smokin" / "dispatch").mkdir(parents=True)
    (p / "tasks" / "T1").mkdir(parents=True)
    (p / "tasks" / "T1" / "TASK.md").write_text(task_md("T1", owns, extra, steps))
    (p / "PLAN.md").write_text("# plan\n\n| ID | Task | Blocked by |\n|---|---|---|\n| T1 | x | — |\n")
    (p / ".smokin" / "runtimes.json").write_text(json.dumps(rts))
    return p


print("=== 1 · D31: the declared worktree is the whole grant, and prose is never read ===")


def grant(owns, wt=None, base=None, extra=None, steps=("1. work",)):
    if extra is None:
        extra = f"**Worktree:** {wt}" if wt is not None else ""
    p = mkplan("g", owns, {"fake": {"headless": "bash w.sh"}}, extra=extra, base=base, steps=steps)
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
CALIB_WT = gitrepo(LAB / "calib-wt")      # the copy goes only where the grant would (T14)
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
    (calib.get("placed"), calib.get("path")), (True, str(CALIB_WT / "CLAUDE.md")))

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
        ("a bare repository", str(BARE), "not the root"),
        ("a repository whose HEAD is junk", str(JUNK_HEAD), "not the root"),
        ("repository format 99", str(FMT99), "not the root"),
        ("a repository whose core.worktree is elsewhere", str(AWAY), "not the root"),
        ("an unreadable place — no raise", "/root/smokin-test-wt", "not granted"),
        ("a 300-character name — no raise", "/tmp/" + "n" * 300, "not granted"),
        ("the plan itself", ".", "inside the plan"),
        ("$HOME", str(Path.home()), "/ or $HOME"),
        ("/", "/", "/ or $HOME")]:
    try:
        d, n = grant([], wt=wt)
    except Exception as e:                 # R3: a raise here would end a real tick
        d, n = f"raised {type(e).__name__}", []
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

# NEVER RAISES (T14, R3): a NUL byte in the field raised ValueError out of T12's
# task_dirs, and launch() would have ended the tick for every task.
try:
    d, n = grant([], wt="/tmp/a\x00b")
    raised = None
except Exception as e:
    d, n, raised = None, [], type(e).__name__
chk("R3: a NUL byte in the worktree raises nothing and grants nothing", (raised, d), (None, []))

# WIDER THAN $HOME (T14, D5): with HOME inside a repository, T12 granted the
# repository's root, which contains HOME.
(REPO / "home-inside").mkdir(exist_ok=True)
old_home = os.environ.get("HOME")
os.environ["HOME"] = str(REPO / "home-inside")
try:
    d, n = grant([], wt=str(REPO))
finally:
    os.environ["HOME"] = old_home
chk("D5: a repository that CONTAINS $HOME is not granted", d, [])
chk("...and the note says it is above $HOME", any("or above it" in x for x in n), True)

# THE FIELD IS THE HEADER'S (T14, N3). Each of these granted under T12: an
# unanchored match, anywhere in the file, first one wins.
for label, kw in [
        ("a Steps line 'Do NOT set **Worktree:** …'",
         {"steps": (f"1. Do NOT set `**Worktree:** {REPO}` — it is the main checkout.",)}),
        ("'T3 declares **Worktree:** …' in the header's prose",
         {"extra": f"T3 declares **Worktree:** {REPO}"}),   # ends on a bare path: only anchoring refuses it
        ("a `>` quote", {"extra": f"> **Worktree:** {REPO}"}),
        ("an empty field with a path on the next line", {"extra": f"**Worktree:**\n{REPO}"}),
        # T15's, each a lone mention that is not on a field line (count-once, D33):
        ("a quoted Branch-first line", {"extra": f"> **Branch:** t1 · **Worktree:** {REPO}"}),
        ("prose holding a Branch-first run",
         {"extra": f"Do NOT set any of these: **Branch:** main · **Worktree:** {REPO} · anything else."}),
        ("an inline code span", {"extra": f"`**Worktree:** {REPO}`"}),
        ("an indented code block", {"extra": f"    **Worktree:** {REPO}"}),
        ("a bullet", {"extra": f"- **Worktree:** {REPO}"}),
        ("a U+2028 inside a prose line", {"extra": f"see x\u2028**Worktree:** {REPO}"})]:
    d, n = grant([], **kw)
    chk(f"N3: {label} grants nothing", d, [])
# COUNT-ONCE (D33): a second mention ANYWHERE costs the grant — loudly — rather
# than being parsed away. Each of these granted the prose's path under T14 or T15.
for label, kw in [
        ("prose in Steps", {"extra": f"**Worktree:** {WT}", "steps": (f"1. Never use `**Worktree:** {REPO}`.",)}),
        ("a `~~~` fence", {"extra": f"**Worktree:** {WT}\n~~~\n**Worktree:** {REPO}\n~~~"}),
        ("a mid-line comment", {"extra": f"**Worktree:** {WT} <!-- not **Worktree:** {REPO} -->"}),
        ("a setext heading's body", {"extra": f"**Worktree:** {WT}", "steps": ("Notes", "=====", f"**Worktree:** {REPO}")}),
        ("a lower-case mention", {"extra": f"**Worktree:** {WT}", "steps": (f"1. no **worktree:** {REPO} here",)})]:
    d, n = grant([], **kw)
    chk(f"N3: a second mention in {label} grants NEITHER", d, [])
    chk("...and the note counts them", any("appears 2 times" in x for x in n), True)
# AN AUTHOR-TRUST LIMIT, said rather than hidden: a LONE declaration on a field
# line is read wherever it sits — a fence, a comment, a body section.
for label, kw in [("in a fence", {"extra": f"```\n**Worktree:** {REPO}\n```"}),
                  ("in a body section", {"steps": ("1. work", "", "## Notes", f"**Worktree:** {REPO}")})]:
    d, n = grant([], **kw)
    chk(f"D33 limit: a lone field-line declaration {label} is read", d, [str(REPO)])
d, n = grant([], extra=f"**Worktree:** {REPO}\r")
chk("SILENT CONTROL: a CRLF line's declaration is read (the \\r is not part of the path)", d, [str(REPO)])
d, n = grant([], extra=f"**Worktree:** {WT}\n**Worktree:** {REPO}")
chk("N3: a header that declares two worktrees grants neither...", d, [])
chk("...and the note says it was not guessed", any("2 times" in x for x in n), True)
# NEVER RAISES, whatever the error (T15): a chain of 1000 symlinks raised
# RecursionError, HOME='~' RuntimeError.
prev = REPO
for k in range(1000):
    lk = LAB / f"chain-{k}"
    if not lk.is_symlink():
        lk.symlink_to(prev)
    prev = lk
try:
    d, n = grant([], wt=str(prev))
    raised = None
except Exception as e:
    d, raised = None, type(e).__name__
chk("R3: a 1000-link symlink chain raises nothing", raised, None)
old_home = os.environ.get("HOME")
os.environ["HOME"] = "~"
try:
    d, n = grant([], wt=str(REPO))
    raised = None
except Exception as e:
    d, raised = None, type(e).__name__
finally:
    os.environ["HOME"] = old_home
chk("R3: HOME='~' raises nothing", raised, None)
# $HOME COMPARED AFTER realpath (health row 14): HOME is a LINK into the repository.
(REPO / "home-real").mkdir(exist_ok=True)
HOME_LINK = LAB / "home-link"
if not HOME_LINK.is_symlink():
    HOME_LINK.symlink_to(REPO / "home-real")
os.environ["HOME"] = str(HOME_LINK)
try:
    d, n = grant([], wt=str(REPO))
finally:
    os.environ["HOME"] = old_home
chk("health row 14: with HOME a link into the repository, the repository is still refused", d, [])
# GIT'S ANSWER, EXACTLY, AND A .git OF ITS OWN (T17, row T2; health round 5 row 16).
SP = gitrepo(LAB / "sp")
git("-C", str(SP), "config", "core.worktree", str(SP) + " ")
d, n = grant([], wt=str(SP))
chk("row T2: a core.worktree of the same path plus a space is not granted", d, [])
PAR = gitrepo(LAB / "par")
(PAR / "sec").mkdir(exist_ok=True)
git("-C", str(PAR), "config", "core.worktree", str(PAR / "sec"))
d, n = grant([], wt=str(PAR / "sec"))
chk("row T2: a folder with no .git that a parent's core.worktree names is not granted", d, [])
SYMGIT = LAB / "symgit"
SYMGIT.mkdir(exist_ok=True)
if not (SYMGIT / ".git").is_symlink():
    (SYMGIT / ".git").symlink_to(REPO / ".git")
d, n = grant([], wt=str(SYMGIT))
chk("row T2: a .git that is a symlink to the main checkout's is not granted", d, [])
os.environ["GIT_DIR"] = str(REPO / ".git")
try:
    d, n = grant([], wt=str(FAKE_DIR))
finally:
    del os.environ["GIT_DIR"]
chk("E8: an exported GIT_DIR does not make a folder with a fake .git a root", d, [])
PR_REAL = LAB / "pr-real"
PR_REAL.mkdir(exist_ok=True)
PR_LINK = LAB / "pr-link"
if not PR_LINK.is_symlink():
    PR_LINK.symlink_to(PR_REAL)
pp = mkplan("p", [], {"fake": {"headless": "bash w.sh"}}, base=PR_LINK,
            extra=f"**Worktree:** {PR_REAL / 'p' / 'inner'}")
gitrepo(PR_REAL / "p" / "inner")
plan_l = S.Plan(pp)
d, n = S.task_dirs(plan_l, plan_l.tasks["T1"])
chk("E8: a repository inside the plan, the plan reached through a symlink, is still inside the plan", d, [])
d, n = grant([], extra=f"see x\r**Worktree:** {REPO}")
chk("E4: a lone CR inside a prose line does not start a field line", d, [])
os.environ["HOME"] = "~"
try:
    p = mkplan("g", [], {"fake": {"headless": "bash w.sh"}}, extra=f"**Worktree:** {REPO}")
    plan = S.Plan(p)
    hc, raised = S.worktree_claim_path(plan, plan.tasks["T1"]), None
except Exception as e:
    hc, raised = None, type(e).__name__
finally:
    os.environ["HOME"] = old_home
chk("R3: HOME='~' raises nothing out of the claim path either", raised, None)
d, n = grant([], extra=f"**Branch:** `t1/x` · **Worktree:** `{REPO}`")
chk("Grillin's template shape (`**Branch:** … · **Worktree:** `…``) is read", d, [str(REPO)])

# THE CLAIM IS KEYED THE SAME WAY (T14): plan-relative, from any cwd.
os.chdir(DEEP)
try:
    p = mkplan("g", [], {"fake": {"headless": "bash w.sh"}}, extra="**Worktree:** ../repo")
    plan = S.Plan(p)
    claim = S.worktree_claim_path(plan, plan.tasks["T1"])
finally:
    os.chdir(here)
chk("a worktree claim resolves against the plan, not the cwd", claim, os.path.realpath(REPO))
# THE CLAIM FILE (T15, E2): never $HOME, never the plan root, never through a link.
p = mkplan("g", [], {"fake": {"headless": "bash w.sh"}}, extra="**Worktree:** .")
plan = S.Plan(p)
chk("E2: no claim on the plan root", S.worktree_claim_path(plan, plan.tasks["T1"]), "")
os.environ["HOME"] = str(REPO)
try:
    p = mkplan("g", [], {"fake": {"headless": "bash w.sh"}}, extra=f"**Worktree:** {REPO}")
    plan = S.Plan(p)
    hc = S.worktree_claim_path(plan, plan.tasks["T1"])
finally:
    os.environ["HOME"] = old_home
chk("E2: no claim on $HOME", hc, "")
CLW = gitrepo(LAB / "claim-wt")
outside_claim = LAB / "claim-outside.json"
(CLW / S.WORKTREE_CLAIM).symlink_to(outside_claim)
p = mkplan("g", [], {"fake": {"headless": "bash w.sh"}}, extra=f"**Worktree:** {CLW}")
plan = S.Plan(p)
S.claim_worktree(str(CLW), plan, plan.tasks["T1"])
chk("E2: a claim file that is a symlink is not written through", outside_claim.exists(), False)
(CLW / S.WORKTREE_CLAIM).unlink()
(CLW / S.WORKTREE_CLAIM).write_text("[]")
try:
    held = S.worktree_holder(str(CLW))
    raised = None
except Exception as e:
    held, raised = None, type(e).__name__
chk("E2: a claim holding [] is no holder, and raises nothing", (held, raised), (None, None))
# EVERY SHAPE T17 USED (F1): the claim file is the worker's to write.
bad = []
for label, content in (("{plan: 1}", '{"plan": 1}'), ("null", "null"),
                       ("task_dir a number", '{"plan": "/tmp", "task_dir": 5, "task": "T1"}'),
                       # UNDER the 64 KiB cap, so json.loads really runs and raises
                       # RecursionError (not a ValueError) — over it, the cap answers first.
                       ("30,000 [", "[" * 30_000),
                       ("3,000 nested objects, closed", '{"a":' * 3_000 + "1" + "}" * 3_000), ("a 3 MB path", '{"plan": "' + "a" * 3_000_000 + '"}'),
                       ("a task that is not a string", json.dumps({"plan": str(p), "task_dir": str(p / "tasks" / "T1"), "task": 5})),
                       ("a valid claim padded past the size cap",
                        json.dumps({"plan": str(p), "task_dir": str(p / "tasks" / "T1"), "task": "T1"}) + " " * S.CLAIM_MAX)):
    (CLW / S.WORKTREE_CLAIM).unlink(missing_ok=True)
    (CLW / S.WORKTREE_CLAIM).write_text(content)
    try:
        if S.worktree_holder(str(CLW)) is not None:
            bad.append((label, "held"))
    except BaseException as e:
        bad.append((label, type(e).__name__))
chk("F1: no claim-file content raises out of worktree_holder or is taken as a holder", bad, [])
(CLW / S.WORKTREE_CLAIM).unlink()
(CLW / S.WORKTREE_CLAIM).write_text(json.dumps({"plan": str(p), "task_dir": str(p / "tasks" / "T1"), "task": "T1"}))
chk("SILENT CONTROL: the same claim, unpadded, IS a holder", (S.worktree_holder(str(CLW)) or {}).get("task"), "T1")
(CLW / S.WORKTREE_CLAIM).unlink()
with open(CLW / S.WORKTREE_CLAIM, "wb") as fh:
    fh.truncate(2 ** 31)                         # sparse: no disk, 2 GiB to a reader
chk("F1: a sparse 2 GiB claim file is no holder, and is not read", S.worktree_holder(str(CLW)), None)
(CLW / S.WORKTREE_CLAIM).unlink()
os.mkfifo(CLW / S.WORKTREE_CLAIM)
import signal as _sig
class _Hung(BaseException):               # not an OSError: the code's `except Exception` must not swallow it
    pass
def _alarm(*_):
    raise _Hung
_sig.signal(_sig.SIGALRM, _alarm)
_sig.alarm(5)
try:
    h1 = S.worktree_holder(str(CLW))
    S.claim_worktree(str(CLW), plan, plan.tasks["T1"])
    fifo_res = (h1, "fifo" if (CLW / S.WORKTREE_CLAIM).is_fifo() else "replaced")
except _Hung:
    fifo_res = "hung"
finally:
    _sig.alarm(0)
chk("F1: a FIFO claim file hangs neither the read nor the write, and is left alone", fifo_res, (None, "fifo"))
(CLW / S.WORKTREE_CLAIM).unlink()
VICTIM = LAB / "claim-victim.txt"
VICTIM.write_text("untouched\n")
os.link(VICTIM, CLW / S.WORKTREE_CLAIM)
S.claim_worktree(str(CLW), plan, plan.tasks["T1"])
chk("F1: a claim file that is a HARD link is replaced, its other name untouched", VICTIM.read_text(), "untouched\n")
chk("SILENT CONTROL: ...and the claim is really written", json.loads((CLW / S.WORKTREE_CLAIM).read_text()).get("task"), "T1")
# D37 (cc-332 health round 6, rows 17-18): the four behaviours that had no check.
CLAIM_OK = json.dumps({"plan": str(p), "task_dir": str(p / "tasks" / "T1"), "task": "T1"})
(CLW / S.WORKTREE_CLAIM).unlink(missing_ok=True)
os.mkfifo(CLW / S.WORKTREE_CLAIM)
_wfd = os.open(CLW / S.WORKTREE_CLAIM, os.O_RDWR | os.O_NONBLOCK)   # a live writer, claim already in the pipe
os.write(_wfd, CLAIM_OK.encode())
try:
    _h = S.worktree_holder(str(CLW))
finally:
    os.close(_wfd)
chk("D37: a FIFO a live writer filled with a valid claim is no holder — regular files only", _h, None)
(CLW / S.WORKTREE_CLAIM).unlink()
CL_TARGET = LAB / "claim-elsewhere.json"
CL_TARGET.write_text(CLAIM_OK)
os.symlink(CL_TARGET, CLW / S.WORKTREE_CLAIM)
chk("D37: a claim file that is a symlink to a valid claim is no holder — the read follows no link",
    S.worktree_holder(str(CLW)), None)
S.claim_worktree(str(CLW), plan, plan.tasks["T1"])
chk("D37: ...and the writer REPLACES the link with a real claim, leaving its target alone",
    ((CLW / S.WORKTREE_CLAIM).is_symlink(),
     json.loads((CLW / S.WORKTREE_CLAIM).read_text()).get("task") if (CLW / S.WORKTREE_CLAIM).is_file() else None,
     CL_TARGET.read_text() == CLAIM_OK),
    (False, "T1", True))
(CLW / S.WORKTREE_CLAIM).unlink()
os.chmod(CLW, 0o555)
try:
    S.claim_worktree(str(CLW), plan, plan.tasks["T1"])
    _wr = None
except Exception as e:
    _wr = type(e).__name__
finally:
    os.chmod(CLW, 0o755)
chk("D37: writing a claim into a worktree it cannot write raises nothing", _wr, None)
with open(CLW / S.WORKTREE_CLAIM, "wb") as fh:
    fh.truncate(2 ** 31)
_asked, _real_read = [], os.read
def _spy(fd, n):
    _asked.append(n)
    return _real_read(fd, min(n, 1 << 20))    # never actually pull 2 GiB, even under a mutant
S.os.read = _spy
try:
    S.worktree_holder(str(CLW))
finally:
    S.os.read = _real_read
chk("D37: the 2 GiB claim file is asked for at most CLAIM_MAX + 1 bytes — never read whole",
    (bool(_asked), max(_asked or [0]) <= S.CLAIM_MAX + 1), (True, True))
(CLW / S.WORKTREE_CLAIM).unlink()


# A PLAN THAT LIVES INSIDE ITS OWN REPOSITORY — the common case — may name that
# repository's root: the grant contains the plan, and that is fine.
d, n = grant([], wt=str(REPO), base=REPO / "plans")
chk("a plan inside the repository may name the repository root", d, [str(REPO)])


print("\n=== 2 · the argv: the grant, then `--`, then the line — and nothing for a row without it ===")


def headless_argv(rts):
    p = mkplan("argv", [f"`{REPO}/bin/tool`"], rts, extra=f"**Worktree:** {REPO}")
    cap = {}

    real = S.subprocess.Popen

    class _Launched:
        pid = 4242

    def FakePopen(argv, **kw):
        # git PASSES THROUGH: the grant asks it whether the worktree is a root.
        if list(argv)[:1] == ["git"]:
            return real(argv, **kw)
        cap["argv"] = list(argv)
        return _Launched()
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
    ("WebFetch", {"url": "https://user:SECRET@host.test/x"}, "https://(host withheld: '@' in the URL)"),
    ("WebFetch", {"url": "https://host.test/tok/SECRET/x?a=SECRET#SECRET"}, "https://host.test"),
    ("WebFetch", {"url": "data:text/plain,SECRET"}, "data:"),
    ("Grep", {"pattern": "SECRET-[0-9]+"}, "pattern (13 chars)"),
    ("mcp__db__run", {"query": "INSERT INTO t VALUES('SECRET')"}, "query (30 chars)"),
    ("mcp__api__get", {"path": "/v1?token=SECRET"}, "path (16 chars)"),
    ("Edit", {"file_path": {"nested": "SECRET"}}, None),
]
env_leaks = json.dumps({"type": "result", "permission_denials": [
    {"tool_name": tool, "tool_use_id": f"t{i}", "tool_input": inp}
    for i, (tool, inp, _) in enumerate(LEAKS)]})
dl = U.denials_from(env_leaks, row) or []
chk("N4: none of the re-check's ten payloads reaches the receipt", "SECRET" in json.dumps(dl), False)
# T13'S PAYLOADS, through the path fields and the URL parse (T13/RECHECK.md, N4).
LEAKS2 = [
    ("Read", {"file_path": "postgres://u:SECRET@host/db"}),
    ("Read", {"file_path": "https://u:SECRET@github.com/o/r"}),
    ("Read", {"file_path": "data:text/plain,SECRET"}),
    ("Read", {"file_path": "/v1;token=SECRET"}),
    ("Read", {"file_path": "/v1%3Ftoken=SECRET"}),
    ("Read", {"file_path": "/v1&token=SECRET"}),
    ("Grep", {"path": 'select(.pw=="SECRET")'}),
    ("Read", {"file_path": "//u:SECRET@srv/share"}),
    ("mcp__x__y", {"path": "/v1/token/SECRET"}),
    ("WebFetch", {"url": "https://SECRET/part@github.com"}),
    ("WebFetch", {"url": "SECRET:x@host/r"}),
    ("WebFetch", {"url": "https://SECRET#@github.com"}),
    ("WebFetch", {"url": "https://SECRET?@github.com"}),
]
env2 = json.dumps({"type": "result", "permission_denials": [
    {"tool_name": tool, "tool_input": inp} for tool, inp in LEAKS2]})
dl2 = U.denials_from(env2, row) or []
leaked = [LEAKS2[i][1] for i, x in enumerate(dl2) if "secret" in json.dumps(x).lower()]
chk("N4: none of T13's thirteen path- and URL-shaped payloads reaches the receipt", leaked, [])
dl3 = U.denials_from(json.dumps({"type": "result", "permission_denials": [
    {"tool_name": "Read", "tool_input": {"file_path": "/srv/" + "p" * 300}},
    {"tool_name": "WebFetch", "tool_input": {"url": "https://" + "a" * 60 + "." + "b" * 60 + ".test/x"}},
    {"tool_name": "Edit", "tool_input": {"file_path": "/repo/src/a_b,c+d~.py"}}]}), row) or [{}, {}, {}]
chk("a file tool's plain path is capped at 200", len(dl3[0].get("target") or ""), 200)
chk("a URL's host is capped at 100", len((dl3[1].get("target") or "").split("://", 1)[-1]), 100)
chk("SILENT CONTROL: a file tool's plain path is kept whole", dl3[2].get("target"), "/repo/src/a_b,c+d~.py")
# T15'S, through the URL host and the file-tool path (T15/RECHECK.md, N4).
LEAKS3 = [("WebFetch", {"url": u}) for u in (
    "https://api.x.com;token=SECRET/p", "https://api.x.com%3Ftoken=SECRET/p", "https://api.x.com&token=SECRET/p",
    "https://SECRET%40github.com/o/r", "https://u%3ASECRET%40github.com/", "https://h,SECRET/",
    "https://h|SECRET", "https://SECRET:x/")] + [
    ("Read", {"file_path": "mysql -u root -pSECRET db"}), ("Read", {"file_path": "Bearer SECRET"}),
    ({"name": "SECRET"}, {"file_path": "/tmp/x"})]
env3 = json.dumps({"type": "result", "permission_denials": [
    {"tool_name": tool, "tool_input": inp} for tool, inp in LEAKS3]})
dl5 = U.denials_from(env3, row) or []
leaked = [LEAKS3[i] for i, x in enumerate(dl5) if "secret" in json.dumps(x).lower()]
chk("N4: none of T15's eleven host-, path- and tool-shaped payloads reaches the receipt", leaked, [])
chk("...and a tool name that is not a string is '?'", (dl5[-1:] or [{}])[0].get("tool"), "?")
# T17'S, and T16's regression (F3): an `@` the RFC does not read as userinfo.
LEAKS4 = [("WebFetch", {"url": u}) for u in (
    "https://tok.SECRETVALUE/part@github.com", "https://tok.SECRETVALUE#@github.com",
    "https://tok.SECRETVALUE?@github.com", "https://u.p.SECRET/x@h")] + [
    ("Read", {"file_path": "//host/share/SECRET"})]
dl6 = U.denials_from(json.dumps({"type": "result", "permission_denials": [
    {"tool_name": a, "tool_input": b} for a, b in LEAKS4]}), row) or []
chk("F3: an `@` anywhere after the scheme withholds the host again; a //host path is not kept",
    [LEAKS4[i] for i, x in enumerate(dl6) if "secret" in json.dumps(x).lower()], [])
dl4 = U.denials_from(json.dumps({"type": "result", "permission_denials": [
    {"tool_name": "Read", "tool_input": {"file_path": "https://example.test/x?k=v"}}]}), row) or [{}]
chk("a URL in a path field is read as a URL — scheme and host", dl4[0].get("target"), "https://example.test")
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

# D1 (T13): A REFUSED PAYLOAD THROUGH `result`. With nothing to lift — an empty
# result, an error envelope with no `result` key — the old fallback was the
# transcript tail, which for an envelope runtime IS the envelope.
D1_SECRET = "sk-D1-PAYLOAD-SECRET"
DEN = [{"tool_name": "Write", "tool_input": {"file_path": "/repo/.env", "content": f"KEY={D1_SECRET}"}}]
TORN = json.dumps({"type": "result", "subtype": "success", "result": "", "permission_denials": DEN})
for label, tr in [
        ('result: ""', json.dumps({"type": "result", "subtype": "success", "result": "",
                                  "permission_denials": DEN})),
        ("error_max_turns, no result key", json.dumps({"type": "result", "subtype": "error_max_turns",
                                                       "permission_denials": DEN})),
        ("a torn envelope, its tail on the next line", "prose first\n" + TORN[:70] + "\n" + TORN[70:]),
        ("an envelope run on after prose on one line", "warning: slow disk" + TORN),
        ("pretty-printed, the secret an array element",
         '{\n  "type": "result",\n  "permission_denials": [\n    "' + D1_SECRET + '"\n  ]\n}'),
        ("a torn fragment holding quotes", 'prose\nkey = \\"' + D1_SECRET + '\\"')]:
    pe = LAB / "d1-emit"
    shutil.rmtree(pe, ignore_errors=True)
    (pe / ".smokin" / "dispatch").mkdir(parents=True)
    (pe / "tasks" / "T1" / ".smokin").mkdir(parents=True)
    (pe / "tasks" / "T1" / "FINDINGS.md").write_text("ok\n")
    (pe / "tasks" / "T1" / ".smokin" / "transcript.log").write_text(tr + "\n")
    (pe / ".smokin" / "dispatch" / "T1.json").write_text(json.dumps({
        "run": "r", "seq": "r:T1:1", "task": "T1", "attempt": 1, "dispatch": "inproc",
        "runtime": "fake", "started": "2026-01-01T00:00:00Z", "started_ns": 1,
        "started_epoch": 1, "budget_s": 60}))
    (pe / ".smokin" / "runtimes.json").write_text(json.dumps(FULL))
    subprocess.run([sys.executable, str(ROOT / "bin" / "smokin-emit"), "T1", "test"],
                   input='{"terminal":"ok","exit":0}', text=True, capture_output=True,
                   env={"SMOKIN_PLAN": str(pe), "PATH": "/usr/bin:/bin"})
    rr = json.loads((pe / "tasks" / "T1" / "RECEIPT.json").read_text())
    chk(f"D1: emitter, {label} — the payload is nowhere in the receipt", D1_SECRET in json.dumps(rr), False)
    chk("...and `result` says where the transcript is", "transcript.log" in (rr.get("result") or ""), True)
TAIL30 = [f"line {i} [ok]" for i in range(30)]
chk("SILENT CONTROL: a transcript with no envelope keeps the 20-line tail, brackets included",
    U.fallback_result("\n".join(TAIL30), {}).split("\n"), TAIL30[-20:])
chk("E: an envelope in a row that declares none is still filtered (runtimes.json unreadable, T15)",
    D1_SECRET in U.fallback_result("prose\n" + TORN, {}), False)
SPACED = ('{ "type": "result",\n  "permission_denials": [ { "tool_input": { "content":\n    "'
          + D1_SECRET + '" } } ] }')
chk("D1 (T17): a spaced envelope with no `{\"` anywhere, in a row that declares none, is still filtered",
    D1_SECRET in U.fallback_result("prose\n" + SPACED, {}), False)
# THE `[` HALF OF THE RECORD MARK (T18 step 4; cc-332 health round 6, row 18c): no
# fixture depended on it. Here `[ "` is the ONLY mark — no `{` anywhere — so only the
# `[` in `[{\[]\s*"` can say an envelope is about. (The silent control above has
# brackets, `[ok]`, but never `["`, and keeps its tail.)
ARRAY_ONLY = '[ "permission_denials", "' + D1_SECRET + '" ]'
chk("D1 (row 18c): an envelope marked only by `[ \"`, in a row that declares none, is still filtered",
    D1_SECRET in U.fallback_result("prose\n" + ARRAY_ONLY, {}), False)
# U+2028 (T15, D1): a VALID one-line envelope whose payload holds one. JSON does
# not escape it; `splitlines()` split there, nothing lifted, the pieces leaked.
ENV_LS = json.dumps({"type": "result", "subtype": "success", "result": "Done.",
                     "permission_denials": [{"tool_name": "Write", "tool_input": {
                         "file_path": "/repo/a", "content": "x\u2028" + D1_SECRET + "\u2029y\x85z"}}]},
                    ensure_ascii=False)
chk("D1: a U+2028 inside a valid envelope: the result is still lifted",
    U.lift_result(ENV_LS + "\n", FULL["fake"]), "Done.")
chk("...and the refusal is still read", (U.denials_from(ENV_LS + "\n", row) or [{}])[0].get("tool"), "Write")
chk("...and if it ever reaches the fallback, no piece of it is copied",
    D1_SECRET in U.fallback_result(ENV_LS + "\n", {}), False)
# TORN PIECES, each carrying the secret and each caught by ONE mark only, so no
# mark hides behind another (probe shape nine).
for label, frag in (('a value\'s closing `"}`', f'KEY={D1_SECRET}"}}]}}'),
                    ('a `"key":` pair', f'{D1_SECRET}", "x": 1'),
                    ('a record torn after `{"`', f'note {{"{D1_SECRET}')):
    chk(f"D1: a torn piece marked only by {label} is not copied",
        D1_SECRET in U.fallback_result("prose\n" + frag, FULL["fake"]), False)
chk("...and an envelope row keeps the prose before the envelope",
    U.fallback_result("worker said this\n" + TORN, FULL["fake"]).splitlines()[1:], ["worker said this"])
# THE REAPER, the second place the tail became an envelope: a worker past its
# budget with no receipt, whose transcript is an envelope with nothing to lift.
pr = LAB / "d1-reap"
shutil.rmtree(pr, ignore_errors=True)
(pr / ".smokin" / "dispatch").mkdir(parents=True)
(pr / "tasks" / "T1" / ".smokin").mkdir(parents=True)
(pr / "tasks" / "T1" / "TASK.md").write_text(task_md("T1", []))
(pr / "PLAN.md").write_text("# plan\n\n| ID | Task | Blocked by |\n|---|---|---|\n| T1 | x | — |\n")
(pr / "tasks" / "T1" / ".smokin" / "transcript.log").write_text(json.dumps(
    {"type": "result", "subtype": "error_during_execution", "permission_denials": [
        {"tool_name": "Write", "tool_input": {"content": D1_SECRET}}]}) + "\n")
(pr / ".smokin" / "runtimes.json").write_text(json.dumps(FULL))
rec0 = {"run": "r", "seq": "r:T1:1", "task": "T1", "attempt": 1, "dispatch": "inproc",
        "runtime": "fake", "started": "2026-01-01T00:00:00Z", "started_ns": 1,
        "started_epoch": 1, "budget_s": 1, "pid_or_pane": None}   # no monotonic stamp: wall time, decades over
(pr / ".smokin" / "dispatch" / "T1.json").write_text(json.dumps(rec0))
try:
    S.reap(S.Plan(pr))
except Exception as e:
    print(f"  (reap raised {type(e).__name__}: {e})")
rp = pr / "tasks" / "T1" / "RECEIPT.json"
rr = json.loads(rp.read_text()) if rp.is_file() else {}
chk("D1: the reaper wrote a receipt for the over-budget worker", rr.get("source"), "reaper")
chk("...and the payload is nowhere in it", D1_SECRET in json.dumps(rr), False)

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
