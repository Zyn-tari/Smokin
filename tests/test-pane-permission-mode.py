#!/usr/bin/env python3
"""A pane worker's permission mode is declared, not inherited — and recorded.

THE DRIFT. Claude Code 2.1.284 changed interactive sessions with no
`--permission-mode` to start in AUTO MODE, on every plan and provider.
Re-measured on 2.1.332 (cc-332-alignment T1): the footer read "auto mode on"
with nothing in any settings file asking for it. Smokin's pane row passed no
mode, so from 2.1.284 every pane worker ran under auto mode's classifier while
every headless worker ran in `acceptEdits` — two permission regimes, and the
dispatch record named neither.

What is under test, each against a control:

  1 · reading   `permission_mode` reads the mode out of the command that was
                SENT, using the row's `permission_flag` to know what to look
                for; it says so plainly when the row cannot say, or passed none.
  2 · recording both dispatch paths write it into the dispatch record, before
                the launch, like every other field there.
  3 · shipping  the shipped claude pane row declares a mode, it is not
                `bypassPermissions`, and the headless row still reads as
                `acceptEdits` — the table read at run time, not restated.

    python3 tests/test-pane-permission-mode.py
"""
import importlib.machinery
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SMOKIN = ROOT / "bin" / "smokin"
TEMPLATE = ROOT / "templates" / "runtimes.json"
LAB = Path(tempfile.mkdtemp(prefix="smokin-permmode."))
fails = 0

spec = importlib.util.spec_from_loader(
    "smokinmod", importlib.machinery.SourceFileLoader("smokinmod", str(SMOKIN)))
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)
FLAG = "--permission-mode {MODE}"


def chk(label, got, want):
    global fails
    if got == want:
        print(f"  \033[32mPASS\033[0m  {label}")
    else:
        fails += 1
        print(f"  \033[31mFAIL\033[0m  {label} — want {want!r}, got {got!r}")


print("=== 1 · the mode is read from the command that was sent ===")
pm = S.permission_mode
chk("a declared mode is read", pm({"permission_flag": FLAG},
    "claude --permission-mode auto --model x 'line'")["mode"], "auto")
chk("...wherever it sits in the command", pm({"permission_flag": FLAG},
    "claude -p --output-format json --permission-mode acceptEdits")["mode"], "acceptEdits")
none = pm({"permission_flag": FLAG}, "claude --model x 'line'")
chk("CONTROL: a command that passes none reads as None...", none["mode"], None)
chk("...and says the runtime's own default applies", "own default" in none["source"], True)
cant = pm({}, "claude --permission-mode auto 'line'")
chk("CONTROL: a row with no permission_flag cannot say, and says that",
    (cant["mode"], "does not say how" in cant["source"]), (None, True))
chk("a look-alike flag is not read as the flag",
    pm({"permission_flag": FLAG}, "claude --permission-modes auto")["mode"], None)
R = {"permission_flag": FLAG, "permission_overrides": {"--dangerously-skip-permissions": "bypassPermissions"}}
chk("N5: the LAST --permission-mode wins, as the CLI reads it",
    pm(R, "claude --permission-mode acceptEdits -p --permission-mode plan")["mode"], "plan")
chk("N5: --permission-mode=plan is read", pm(R, "claude --permission-mode=plan 'x'")["mode"], "plan")
chk("N5: a doubled space does not hide the flag", pm(R, "claude --permission-mode  auto 'x'")["mode"], "auto")
ov = pm(R, "claude --dangerously-skip-permissions --permission-mode auto 'x'")
chk("N5: a row-declared override is recorded as the mode it forces",
    (ov["mode"], "overrides" in ov["source"]), ("bypassPermissions", True))
chk("N5: 'none passed' no longer asserts auto mode as fact",
    "unless settings set" in pm(R, "claude 'x'")["source"], True)

# THE RE-CHECK'S FOUR (T8/RECHECK.md, N5), each measured against the CLI's own
# Stop payload: the CLI ran acceptEdits every time, and T10 recorded otherwise.
VF = dict(R, value_flags=["--append-system-prompt", "--model"])
H = "claude -p --permission-mode acceptEdits "
chk("N5: a quoted value holding '--permission-mode=plan …' is a value, not a flag",
    pm(R, H + "--append-system-prompt '--permission-mode=plan is never used here'")["mode"], "acceptEdits")
chk("N5: the value of a value-taking flag is not read as a flag, whatever it looks like",
    pm(VF, H + "--append-system-prompt --dangerously-skip-permissions")["mode"], "acceptEdits")
chk("N5: nothing after `--` is an option — an override there forces nothing",
    pm(R, H + "-- --dangerously-skip-permissions")["mode"], "acceptEdits")
chk("N5: ...and a mode there is not the mode", pm(R, H + "-- --permission-mode=plan")["mode"], "acceptEdits")
chk("N5: a quoted mode is read unquoted — the pane string is tokenised as its shell will",
    pm(R, "claude --permission-mode 'plan' x")["mode"], "plan")
chk("N5: an argv LIST is read as launched — no re-splitting of a value with spaces",
    pm(R, ["claude", "-p", "--permission-mode", "acceptEdits", "--append-system-prompt",
           "be brief --permission-mode plan"])["mode"], "acceptEdits")
chk("SILENT CONTROL: a mode after a value-taking flag's value IS read",
    pm(VF, H + "--model opus --permission-mode plan")["mode"], "plan")

# THE RE-CHECK OF T12 (T13/RECHECK.md, N5), each against the CLI's Stop payload.
VN = dict(R, value_flags=["-n", "--permission-prompt-tool"])
chk("N5: a short cluster ending in a value flag (-pn) takes its value — CLI ran acceptEdits",
    pm(VN, H + "-pn --dangerously-skip-permissions")["mode"], "acceptEdits")
chk("N5: --permission-prompt-tool takes a value — CLI ran acceptEdits",
    pm(VN, H + "--permission-prompt-tool --permission-mode=plan")["mode"], "acceptEdits")
# SHELL SYNTAX IS NOT READ (D33): T14 stopped at the first operator, and seven
# commands a shell runs differently came out wrong (T15). Each is unresolved now.
for label, cmd in (("`; true`", "claude --permission-mode auto; true"),
                   ("a comment", "claude --permission-mode auto # --permission-mode plan"),
                   ("`&& echo`", "claude --permission-mode auto && echo --permission-mode plan"),
                   ("a pipe", "claude --permission-mode auto | tee --permission-mode=plan"),
                   ("`</dev/null` (CLI ran bypass)", "claude </dev/null --dangerously-skip-permissions"),
                   ("`>log` (CLI ran bypass)", "claude --permission-mode auto >log --dangerously-skip-permissions"),
                   ("`2>&1`", "claude 2>&1 --permission-mode plan"),
                   ("`cd … &&`", "cd /tmp && claude --permission-mode plan"),
                   ("`$( )`", "claude --model $(echo opus) --permission-mode plan"),
                   ("a brace", "claude --permission-mode {plan,auto}"),
                   ("a newline", "claude --permission-mode auto\nclaude --permission-mode plan")):
    r = pm(R, cmd)
    chk(f"N5: shell syntax — {label} — is unresolved, never a guess",
        (r["mode"], r["source"].startswith("unresolved")), (None, True))
chk("SILENT CONTROL: quoting is not syntax — a quoted value hides what is in it",
    pm(R, "claude --permission-mode auto 'line; with | syntax $X'")["mode"], "auto")
chk("SILENT CONTROL: a `#` inside a word is not a comment", pm(R, "claude --permission-mode a#b")["mode"], "a#b")
# CLUSTERS AS THE CLI READS THEM (T15): the rest of a cluster is a value-taking
# letter's value; only the LAST letter takes the next token.
VC = dict(R, value_flags=["-n", "--allowedTools", "--append-subagent-system-prompt"],
          optional_value_flags=["-d"], permission_fallback_flag="--inherit-permission-mode")
for label, cmd, want in (("-dn (CLI ran plan)", "-dn --permission-mode=plan", "plan"),
                         ("-nn (CLI ran plan)", "-nn --permission-mode=plan", "plan"),
                         ("-pn (CLI ran acceptEdits)", "-pn --permission-mode=plan", "acceptEdits"),
                         ("a variadic takes the next token (CLI ran acceptEdits)",
                          "--allowedTools --permission-mode=plan", "acceptEdits"),
                         ("--append-subagent-system-prompt (CLI ran acceptEdits)",
                          "--append-subagent-system-prompt --permission-mode=plan", "acceptEdits")):
    chk(f"N5: {label}", pm(VC, H + cmd)["mode"], want)
chk("N5: --inherit-permission-mode supplies the mode when none is passed (CLI ran plan)",
    pm(VC, "claude -p --inherit-permission-mode plan x")["mode"], "plan")
chk("N5 (T17): ...in its `=` form too (CLI ran plan)", pm(VC, "claude -p --inherit-permission-mode=plan x")["mode"], "plan")
chk("N5 (T17): ...and --permission-mode beside it still wins (record matched the CLI)",
    pm(VC, "claude -p --permission-mode acceptEdits --inherit-permission-mode plan x")["mode"], "acceptEdits")
u = pm(R, "claude --permission-mode $MODE x")
chk("N5: a mode that is a shell expansion is recorded as unresolved, not as '$MODE'",
    (u["mode"], "unresolved" in u["source"]), (None, True))
chk("N5: a backtick expansion is unresolved too", pm(R, "claude --permission-mode `m` x")["mode"], None)
chk("N5: `$` inside double quotes still expands — unresolved", pm(R, 'claude --permission-mode "$M" x')["mode"], None)
chk("N5: a backtick inside double quotes still expands — unresolved", pm(R, 'claude --permission-mode "`m`" x')["mode"], None)
chk("N5: `~` at a word start is expanded by the shell — unresolved",
    pm(R, "claude --settings ~/s.json --permission-mode plan")["mode"], None)
for c in "(){}*?[]":
    chk(f"N5: shell syntax character {c!r} outside quotes is unresolved",
        pm(R, f"claude --permission-mode plan x{c}y")["mode"], None)
chk("N5: an unclosed quote does not tokenise — unresolved", pm(R, 'claude --permission-mode "plan')["mode"], None)
# T17: A STRING HANDED TO ANOTHER INTERPRETER, A LINE CONTINUATION, A LONE CR.
for label, cmd in (("bash -c", "bash -c 'claude --permission-mode plan x'"),
                   ("bash -lc", 'bash -lc "claude --dangerously-skip-permissions x"'),
                   ("sh -c", "sh -c 'claude --permission-mode plan x'"),
                   ("env -S", "env -S 'claude --permission-mode plan x'"),
                   ("eval", "eval claude --permission-mode plan x"),
                   ("a backslash-newline (bash hands the CLI plan)", "claude --permission-mode auto \\\n--permission-mode plan x"),
                   ("a lone CR", "claude --permission-mode auto\r--permission-mode plan x")):
    r = pm(R, cmd)
    chk(f"F2: {label} is unresolved, not 'none passed'", (r["mode"], r["source"].startswith("unresolved")), (None, True))
chk("SILENT CONTROL: a pane row that runs a script with arguments is still read",
    pm(R, "bash w.sh --permission-mode auto 'line'")["mode"], "auto")
chk("N5: a read mode says settings can override it, and the record cannot see them",
    "disableAutoMode" in pm(R, "claude --permission-mode auto x")["source"], True)


print("\n=== 2 · both dispatch paths record it, before the launch ===")


def task_md(watch, extra=""):
    return "\n".join([
        "# T1 — fixture", "", "**Status:** NOT STARTED", "**Owner:** worker-T1", extra,
        "**Blocked by:** — · **Blocks:** —", "**Dispatch:** pane · **Runtime:** `demo`",
        f"**Budget:** 60 · **Interrupt:** no · **Watch:** {watch}",
        "", "## What you own", "`tasks/T1/`", "", "## Steps", "1. work",
        "", "## Done means", "```", "test -s tasks/T1/FINDINGS.md", "```",
        "", "## Do NOT", "- Do NOT stray."]) + "\n"


def dispatch(name, row, watch, extra=""):
    p = LAB / name
    shutil.rmtree(p, ignore_errors=True)
    (p / ".smokin" / "dispatch").mkdir(parents=True)
    (p / "tasks" / "T1").mkdir(parents=True)
    (p / "tasks" / "T1" / "TASK.md").write_text(task_md(watch, extra))
    (p / "PLAN.md").write_text("# plan\n\n| ID | Task | Blocked by |\n|---|---|---|\n| T1 | x | — |\n")
    (p / ".smokin" / "runtimes.json").write_text(json.dumps({"demo": row}))
    cap = {}

    class FakePopen:
        def __init__(self, argv, **kw):
            cap["argv"] = list(argv); self.pid = 4242
    real_sh, real_pane, real_popen = S.sh, S.herdr_pane, S.subprocess.Popen
    S.sh = lambda argv, timeout=20: (cap.__setitem__("argv", list(argv)),
                                     type("R", (), {"returncode": 0})())[1]
    S.herdr_pane = lambda plan, t: {"pane": "wSTUB:pZ", "tab": "tZ", "workspace": "w9"}
    S.subprocess.Popen = FakePopen
    try:
        plan = S.Plan(p)
        S.launch(plan, plan.tasks["T1"], S.runtimes(plan))
    finally:
        S.sh, S.herdr_pane, S.subprocess.Popen = real_sh, real_pane, real_popen
    rec = json.loads((p / ".smokin" / "dispatch" / "T1.json").read_text())
    return rec, cap.get("argv") or []


ROW = {"headless": "bash w.sh --permission-mode acceptEdits",
       "pane": "bash w.sh --permission-mode auto {LINE}", "permission_flag": FLAG}
rec, argv = dispatch("pane", ROW, "yes")
chk("the fixture really took the pane path", rec.get("dispatch"), "pane")
chk("a pane dispatch records the mode it sent", (rec.get("permission_mode") or {}).get("mode"), "auto")
chk("...and the command really carries it", "--permission-mode auto" in (argv[-1] if argv else ""), True)
rec, argv = dispatch("headless", ROW, "no")
chk("the fixture really took the headless path", rec.get("dispatch") != "pane", True)
chk("a headless dispatch records the mode it sent",
    (rec.get("permission_mode") or {}).get("mode"), "acceptEdits")
# READ FROM THE COMMAND, NOT FROM A CONSTANT. T8's surviving mutants hard-coded
# the shipped modes; an unusual mode in each row is what tells the two apart.
rec, _ = dispatch("pane-odd", {"headless": "bash w.sh --permission-mode plan",
                               "pane": "bash w.sh --permission-mode dontAsk {LINE}", "permission_flag": FLAG}, "yes")
chk("N5: a pane row passing dontAsk records dontAsk — read from the command sent",
    (rec.get("permission_mode") or {}).get("mode"), "dontAsk")
rec, _ = dispatch("headless-odd", {"headless": "bash w.sh --permission-mode plan",
                                   "pane": "bash w.sh --permission-mode dontAsk {LINE}", "permission_flag": FLAG}, "no")
chk("N5: a headless row passing plan records plan — not the pane row's, not a constant",
    (rec.get("permission_mode") or {}).get("mode"), "plan")
rec, _ = dispatch("pane-none", {"headless": "bash w.sh", "pane": "bash w.sh {LINE}",
                                "permission_flag": FLAG}, "yes")
chk("SILENT CONTROL: a pane row passing no mode records None, not a guess",
    (rec.get("permission_mode") or {}).get("mode"), None)

# THE COMPOSED COMMAND, NOT THE TEMPLATE AND NOT `head`. A row's effort_flag or
# persona_flag can carry a mode too; what the worker runs in is the last one in
# what was sent. T8's `pane-reads-template` mutant survived until this check.
ADD = {"headless": "bash w.sh --permission-mode acceptEdits",
       "pane": "bash w.sh --permission-mode auto {EFFORT_FLAG} {LINE}", "permission_flag": FLAG,
       "effort_flag": "--effort {EFFORT} --permission-mode plan"}
rec, argv = dispatch("pane-added", ADD, "yes", "**Effort:** high")
chk("N5: a pane records the mode its row's effort_flag added — read from the sent command",
    (rec.get("permission_mode") or {}).get("mode"), "plan")
rec, argv = dispatch("headless-added", ADD, "no", "**Effort:** high")
chk("N5: a headless dispatch records the mode its effort_flag added — the whole argv, not head",
    (rec.get("permission_mode") or {}).get("mode"), "plan")
chk("...and that argv really ends the way the record says", argv[-4:-1], ["high", "--permission-mode", "plan"])
PER = {"headless": "bash w.sh --permission-mode acceptEdits", "permission_flag": FLAG,
       "persona_flag": "--agent {PERSONA} --permission-mode plan"}
rec, argv = dispatch("headless-persona", PER, "no", "**Agent:** `implementer`")
chk("N5: the re-check's persona_flag case — `--agent {PERSONA} --permission-mode plan` records plan",
    (rec.get("permission_mode") or {}).get("mode"), "plan")


print("\n=== 3 · the shipped table, read rather than restated ===")
tpl = json.loads(TEMPLATE.read_text())["claude"]
# THE PANE TEMPLATE AS DISPATCH COMPOSES IT — placeholders filled, the line
# quoted — because `{…}` in the raw template is shell syntax to the reader.
import shlex as _shlex
composed = (tpl["pane"].replace("{MODEL_FLAG}", "--model claude-opus-5-5").replace("{EFFORT_FLAG}", "--effort high")
            .replace("{LINE}", _shlex.quote("Read tasks/T1/TASK.md and follow it")))
pane_mode = pm(tpl, composed)["mode"]
chk("the claude row says how a mode is passed", tpl.get("permission_flag"), FLAG)
chk("the claude pane row declares a mode", pane_mode is not None, True)
chk("...and it is not bypassPermissions", pane_mode != "bypassPermissions", True)
chk("...it is auto, what panes have run in since 2.1.284", pane_mode, "auto")
chk("the headless row still reads as acceptEdits", pm(tpl, tpl["headless"])["mode"], "acceptEdits")
chk("the row's note says why", "2.1.284" in (tpl.get("permission_note") or ""), True)
# EVERY LISTED FLAG, ONE AT A TIME: the re-check removed `-n`, `--agent` and
# `--effort` from the row singly and no check noticed (T13, D7).
# Checked against a list read from `claude --help` here, so dropping a flag from
# the row is caught, not just a flag that is listed and mis-read.
HELP_REQUIRED = ["--agent", "--agents", "--append-system-prompt", "--effort", "--model", "-n", "--name",
                 "--output-format", "--settings", "--system-prompt", "--permission-prompt-tool", "--max-turns",
                 # variadics take the next token too (T15), and one hidden flag T15 measured
                 "--add-dir", "--allowedTools", "--allowed-tools", "--disallowedTools", "--disallowed-tools",
                 "--betas", "--file", "--mcp-config", "--tools", "--append-subagent-system-prompt",
                 "--workload", "--plan-mode-instructions"]            # T17 measured both
bad = [vf for vf in HELP_REQUIRED
       if pm(tpl, tpl["headless"] + f" {vf} --dangerously-skip-permissions")["mode"] != "acceptEdits"]
chk("value_flags: each required-value flag keeps its value from being read as a flag", bad, [])
chk("the shipped row reads -rn and -wn as optional-value clusters (rest is the value)",
    (pm(tpl, tpl["headless"] + " -rn --permission-mode=plan")["mode"],
     pm(tpl, tpl["headless"] + " -wn --permission-mode=plan")["mode"]), ("plan", "plan"))
chk("the shipped row reads -dn and --inherit-permission-mode as the CLI does",
    (pm(tpl, tpl["headless"] + " -dn --permission-mode=plan")["mode"],
     pm(tpl, "claude -p --inherit-permission-mode plan x")["mode"]), ("plan", "plan"))
chk("the shipped row's value_flags keep a swallowed --dangerously-skip-permissions out",
    pm(tpl, tpl["headless"] + " --append-system-prompt --dangerously-skip-permissions")["mode"],
    "acceptEdits")
chk("the claude row declares the skip-permissions override",
    (tpl.get("permission_overrides") or {}).get("--dangerously-skip-permissions"), "bypassPermissions")

print(f"\n{'ALL PASS' if not fails else str(fails) + ' FAILED'}  ({LAB})")
if not fails:
    shutil.rmtree(LAB, ignore_errors=True)
sys.exit(1 if fails else 0)
