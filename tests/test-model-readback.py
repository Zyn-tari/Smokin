#!/usr/bin/env python3
"""Record the model that actually ran — a requested model is a receipt.

THE GAP. Dispatch records the model it ASKED for (`worker_model`). Claude Code
2.1.332 steps `--model default` down to an older model when the newest is not
available instead of failing, and 2.1.323 only warns on stderr when settings
block the requested model. So a worker can run on a model nobody chose, exit 0,
and every record says the requested one. The envelope knows better: measured on
2.1.332 (cc-332-alignment T1) the model that answered is a KEY of `modelUsage`
— there is no top-level model field — and a session with side requests can
carry more than one key.

Under test, each against a control:

  1 · reading   the keys come back primary-first, ranked by output tokens; a
                row that declares no `model_from`, or no envelope, is None.
  2 · checking  an exact id is checked exactly and a step-down is a mismatch;
                an alias checks only its family and says so; no request is no
                verdict, not a match.
  3 · receipt   the receipt carries it; a mismatch is FLAGGED in the ledger and
                never fails anything; a pane says "not observed" instead of
                copying the request into the observed slot.

    python3 tests/test-model-readback.py
"""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EMIT = ROOT / "bin" / "smokin-emit"
TEMPLATE = ROOT / "templates" / "runtimes.json"
spec = importlib.util.spec_from_file_location("U", ROOT / "bin" / "smokin_usage.py")
U = importlib.util.module_from_spec(spec)
spec.loader.exec_module(U)
LAB = Path(tempfile.mkdtemp(prefix="smokin-model."))
fails = 0
ROW = json.loads(TEMPLATE.read_text())["claude"]      # the shipped descriptor, not a copy


def chk(label, got, want):
    global fails
    if got == want:
        print(f"  \033[32mPASS\033[0m  {label}")
    else:
        fails += 1
        print(f"  \033[31mFAIL\033[0m  {label} — want {want!r}, got {got!r}")


def envelope(mu):
    # Shape as the CLI printed it in T1 (2.1.332), trimmed of what nothing reads.
    return json.dumps({"type": "result", "subtype": "success", "is_error": False,
                       "result": "done", "modelUsage": mu})


ONE = envelope({"claude-opus-5-5": {"outputTokens": 900, "canonicalModel": "claude-opus-5-5"}})
SIDE = envelope({"claude-haiku-4-5": {"outputTokens": 12},
                 "claude-opus-5-5": {"outputTokens": 900}})
STEPPED = envelope({"claude-opus-5": {"outputTokens": 800}})

print("=== 1 · which models answered, primary first ===")
chk("one model reads as one", U.models_from(ONE, ROW), ["claude-opus-5-5"])
chk("a side request does not become the worker: ranked by output tokens",
    U.models_from("prose\n" + SIDE + "\n", ROW), ["claude-opus-5-5", "claude-haiku-4-5"])
chk("CONTROL: a row with no model_from reads as None", U.models_from(ONE, {}), None)
chk("CONTROL: no envelope reads as None", U.models_from("just prose\n", ROW), None)
chk("the shipped claude row declares model_from on modelUsage",
    (ROW.get("model_from") or {}).get("path"), "modelUsage")

print("\n=== 2 · requested against answered ===")
mc = U.model_check
chk("an exact id that answered is a match", mc("claude-opus-5-5", ["claude-opus-5-5"])["match"], True)
chk("a step-down to an older model of the same family is a MISMATCH",
    mc("claude-opus-5-5", ["claude-opus-5"])["match"], False)
chk("a context suffix does not make one model two",
    mc("claude-opus-5-5", ["claude-opus-5-5[1m]"])["match"], True)
a = mc("haiku", ["claude-haiku-5-5"])
chk("an alias is checked by family...", a["match"], True)
chk("...and says only the family could be checked", "only the family" in (a["note"] or ""), True)
chk("an alias answered by another family is a mismatch", mc("haiku", ["claude-sonnet-5"])["match"], False)
n = mc(None, ["claude-opus-5-5"])
chk("CONTROL: no request is no verdict — not a match", (n["match"], n["primary"]), (None, "claude-opus-5-5"))
chk("CONTROL: nothing observed is None", mc("claude-opus-5-5", None), None)
for alias in ("default", "opusplan"):
    r = mc(alias, ["claude-sonnet-5-5"])
    chk(f"N10: {alias!r} names no single model — no verdict, not a mismatch",
        (r["match"], "names no single model" in (r["note"] or "")), (None, True))
# R1 (T8/RECHECK.md): the `1` in `[1m]` made an alias read as an exact id, so the
# CLI's own aliases `opus[1m]`, `sonnet[1m]`, `fable[1m]` always recorded a
# mismatch; `best` and `opusplan[1m]` too.
for alias, ans in (("opus[1m]", "claude-opus-5-5"), ("sonnet[1m]", "claude-sonnet-5-5"),
                   ("fable[1m]", "claude-fable-5-2")):
    r = mc(alias, [ans])
    chk(f"R1: {alias!r} is an alias — checked by family, and {ans} matches",
        (r["match"], "only the family" in (r["note"] or "")), (True, True))
chk("R1: ...and still catches another family", mc("opus[1m]", ["claude-sonnet-5-5"])["match"], False)
for alias in ("best", "opusplan[1m]"):
    r = mc(alias, ["claude-fable-5-2"])
    chk(f"R1: {alias!r} names no single model — no verdict, not a mismatch",
        (r["match"], "names no single model" in (r["note"] or "")), (None, True))
# D6 (T13): a dated id and its undated form, `claude-` or not, name one model.
chk("D6: claude-haiku-4-5 answered by claude-haiku-4-5-20251001 is a match",
    mc("claude-haiku-4-5", ["claude-haiku-4-5-20251001"])["match"], True)
chk("D6: opus-5-5 answered by claude-opus-5-5 is a match", mc("opus-5-5", ["claude-opus-5-5"])["match"], True)
r = mc("inherit", ["claude-opus-5-5"])
chk("D6: 'inherit' names no single model", (r["match"], "names no single model" in (r["note"] or "")), (None, True))
chk("E7: two DIFFERENT dates are two models",
    (mc("claude-haiku-4-5-20251001", ["claude-haiku-4-5-20260101"])["match"],
     mc("claude-3-5-sonnet-20240620", ["claude-3-5-sonnet-20241022"])["match"]), (False, False))
chk("SILENT CONTROL: a dated id of an OLDER model is still a mismatch",
    mc("claude-opus-5-5", ["claude-opus-5-20260101"])["match"], False)
chk("SILENT CONTROL: an exact id with a suffix is still checked exactly",
    mc("claude-opus-5-5[1m]", ["claude-opus-5"])["match"], False)

print("\n=== 3 · the receipt, the ledger, and the pane ===")


def plan(name, transcript, requested, dispatch="inproc", rts=None):
    p = LAB / name
    (p / ".smokin" / "dispatch").mkdir(parents=True, exist_ok=True)
    t = p / "tasks" / "T1" / ".smokin"
    t.mkdir(parents=True, exist_ok=True)
    (p / "tasks" / "T1" / "FINDINGS.md").write_text("real findings\n")
    (t / "transcript.log").write_text(transcript)
    (p / ".smokin" / "dispatch" / "T1.json").write_text(json.dumps({
        "run": "rTEST", "seq": "rTEST:T1:1", "task": "T1", "attempt": 1,
        "dispatch": dispatch, "runtime": "claude", "started": "2026-01-01T00:00:00Z",
        "started_ns": 1, "started_epoch": 1, "budget_s": 60,
        "worker_model": {"model": requested, "source": "fixture"}}))
    (p / ".smokin" / "runtimes.json").write_text(json.dumps(rts or {"claude": ROW}))
    return p


def emit(p):
    subprocess.run([sys.executable, str(EMIT), "T1", "test"], input='{"terminal":"ok","exit":0}',
                   text=True, capture_output=True, env={"SMOKIN_PLAN": str(p), "PATH": "/usr/bin:/bin"})
    rc = json.loads((p / "tasks" / "T1" / "RECEIPT.json").read_text())
    led = p / ".smokin" / "ledger.jsonl"
    events = [json.loads(l).get("event") for l in led.read_text().splitlines()] if led.is_file() else []
    return rc, events


rc, ev = emit(plan("match", ONE, "claude-opus-5-5"))
chk("the receipt names the model that answered", (rc.get("model") or {}).get("primary"), "claude-opus-5-5")
chk("...and calls it a match", (rc.get("model") or {}).get("match"), True)
chk("SILENT CONTROL: a match writes no mismatch line", "model-mismatch" in ev, False)
rc, ev = emit(plan("stepped", STEPPED, "claude-opus-5-5"))
chk("a step-down reaches the receipt as a mismatch", (rc.get("model") or {}).get("match"), False)
chk("...and the ledger flags it", "model-mismatch" in ev, True)
chk("...and the receipt is otherwise a normal ok receipt — flagged, not failed",
    rc.get("terminal"), "ok")
rc, _ = emit(plan("pane", ONE, "claude-opus-5-5", dispatch="pane"))
chk("a pane says the model was not observed",
    ((rc.get("model") or {}).get("available"), (rc.get("model") or {}).get("reason")),
    (False, "pane-not-instrumented"))
chk("...and does not copy the request into an observed slot",
    ("primary" in (rc.get("model") or {}), "observed" in (rc.get("model") or {})), (False, False))
rc, _ = emit(plan("no-modelusage", json.dumps({"type": "result", "subtype": "success", "result": "x"}),
                  "claude-opus-5-5"))
chk("N9: an envelope that names no model writes no model key — the request is never copied in",
    ("model" in rc, "claude-opus-5-5" in json.dumps(rc.get("model"))), (False, False))
rc, _ = emit(plan("undeclared", ONE, "claude-opus-5-5",
                  rts={"claude": {k: v for k, v in ROW.items() if k != "model_from"}}))
chk("SILENT CONTROL: a row with no model_from writes no model key", "model" in rc, False)

print(f"\n{'ALL PASS' if not fails else str(fails) + ' FAILED'}  ({LAB})")
if not fails:
    shutil.rmtree(LAB, ignore_errors=True)
sys.exit(1 if fails else 0)
