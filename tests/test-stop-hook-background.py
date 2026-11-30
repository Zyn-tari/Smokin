#!/usr/bin/env python3
"""The Stop hook says when a verdict was taken with work still running.

THE GAP. `verify-on-stop.sh` discarded its stdin. Captured on Claude Code
2.1.332 (cc-332-alignment T5), a Stop that fires while a background command is
running carries

    "background_tasks": [{"id": "bp6m45b2k", "type": "shell", "status": "running",
                          "description": "Run sleep 45 in background", "command": "sleep 45"}]

and the next Stop, once it finished, carries []. A verdict taken while a
worker's background build or watcher is still going may be judging work that has
not landed, and the hook printed it as if it were the whole story. Since 2.1.329
a Monitor's script is listed as `monitor`, not `shell`; both count.

Under test, each against a control, by running the real hook with a stub
`smokin` on PATH:

  1 · a running task adds the caveat, on the pass and on the refuted path, naming
      the kinds; it never blocks and always exits 0.
  2 · CONTROLS: an empty list, finished tasks, no payload and a payload that is
      not JSON all print exactly what the hook printed before.
  3 · the notes that ride with it — the debrief wait, the env ceilings, the
      OpenTelemetry route — are where T5 says they are.

    python3 tests/test-stop-hook-background.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "templates" / "verify-on-stop.sh"
LAB = Path(tempfile.mkdtemp(prefix="smokin-stophook."))
fails = 0


def chk(label, got, want):
    global fails
    if got == want:
        print(f"  \033[32mPASS\033[0m  {label}")
    else:
        fails += 1
        print(f"  \033[31mFAIL\033[0m  {label} — want {want!r}, got {got!r}")


PLAN = LAB / "plan"
(PLAN / "tasks").mkdir(parents=True)
STUB = LAB / "bin"
STUB.mkdir()


def stub(verdict_lines):
    (STUB / "smokin").write_text("#!/bin/bash\nprintf '%s\\n' " +
                                 " ".join(f"'{l}'" for l in verdict_lines) + "\n")
    (STUB / "smokin").chmod(0o755)


def hook(payload):
    # HERMETIC (T8, N8). The first version passed os.environ through, so a caller
    # with SMOKIN_VERIFY_ON_STOP=0 made the hook exit early, and the controls
    # below then passed by comparing two EMPTY strings.
    env = {k: v for k, v in os.environ.items() if not k.startswith("SMOKIN_")}
    env.update(PATH=f"{STUB}:{os.environ['PATH']}", SMOKIN_PLAN=str(PLAN), SMOKIN_VERIFY_ON_STOP="1")
    r = subprocess.run(["bash", str(HOOK)], input=payload.encode("utf-8"), capture_output=True,
                       env=env, timeout=60)
    raw_bytes = r.stdout.strip()
    try:
        out = raw_bytes.decode("utf-8")              # strict: invalid UTF-8 is a failure
        msg = json.loads(out).get("systemMessage", "") if out else ""
        parsed = True
    except (ValueError, UnicodeDecodeError):
        out, msg, parsed = raw_bytes.decode("utf-8", "replace"), "", False
    return r.returncode, msg, parsed, out


def payload(tasks):
    return json.dumps({"hook_event_name": "Stop", "stop_hook_active": False,
                       "background_tasks": tasks})


RUNNING = {"id": "bp6m45b2k", "type": "shell", "status": "running",
           "description": "Run sleep 45 in background", "command": "sleep 45"}

print("=== 1 · work still running is said, never blocked on ===")
stub(["  verdict  T1  PASS", "1 of 1 verified · see PROGRESS.md"])
rc, msg, ok, raw = hook(payload([RUNNING]))
chk("the hook still exits 0", rc, 0)
chk("...and still prints valid JSON", ok, True)
chk("a running shell task adds the caveat, naming it", "1 still running: shell" in msg, True)
chk("...after the verdict, not instead of it", msg.startswith("smokin verify: 1 of 1 verified"), True)
chk("...and never as a block", "decision" in raw, False)
rc, msg, ok, _ = hook(payload([RUNNING, dict(RUNNING, id="m1", type="monitor")]))
chk("a monitor counts too (2.1.329), and the kinds are named", "2 still running: monitor, shell" in msg, True)
stub(["  verdict  T1  REFUTED", "0 of 1 verified · see PROGRESS.md"])
rc, msg, ok, _ = hook(payload([RUNNING]))
chk("the refuted path carries the caveat as well", ("REFUTED" in msg, "1 still running" in msg), (True, True))

print("\n=== 2 · CONTROLS: nothing running says exactly what it said before ===")
stub(["  verdict  T1  PASS", "1 of 1 verified · see PROGRESS.md"])
base_rc, base, _, _ = hook("")
chk("no payload: the old message, unchanged", base, "smokin verify: 1 of 1 verified · see PROGRESS.md")
chk("...and it is not empty, so the controls below compare something", bool(base), True)
for label, p in (("an empty background_tasks", payload([])),
                 ("finished tasks only", payload([dict(RUNNING, status="completed")])),
                 ("a payload that is not JSON", "{not json")):
    rc, msg, ok, _ = hook(p)
    chk(f"{label}: identical to the no-payload message", (rc, msg), (0, base))

print("\n=== 2b · T8's attacks: a large payload, and a type that is not ASCII ===")
big = json.dumps({"hook_event_name": "Stop", "last_assistant_message": "x" * 300_000,
                  "background_tasks": [RUNNING]})
rc, msg, ok, _ = hook(big)
chk("N6: a 300 KB payload still carries the caveat (an env string caps at 128 KiB)",
    (rc, "1 still running: shell" in msg), (0, True))
rc, msg, ok, _ = hook(payload([dict(RUNNING, type="€uro—" * 50)]))
chk("N7: a non-ASCII type still yields valid UTF-8 JSON", (rc, ok), (0, True))

print("\n=== 3 · the notes that ride with it ===")
deb = (ROOT / "bin" / "smokin-debrief").read_text()
chk("smokin-debrief keeps its wait, and says why (2.1.331)",
    ("2.1.331" in deb, "for _ in range(10)" in deb), (True, True))
env_note = json.loads((ROOT / "templates" / "runtimes.json").read_text())["claude"]["env_note"]
chk("the env note names the 10-minute -p background ceiling",
    ("CLAUDE_CODE_FORK_SUBAGENT=0" in env_note, "10-minute" in env_note), (True, True))
chk("...and the progress-summaries switch", "CLAUDE_CODE_DISABLE_AGENT_PROGRESS_SUMMARIES" in env_note, True)
chk("DESIGN names the OpenTelemetry route to pane tokens",
    "gen_ai.usage" in (ROOT / "DESIGN.md").read_text(), True)

print(f"\n{'ALL PASS' if not fails else str(fails) + ' FAILED'}  ({LAB})")
if not fails:
    shutil.rmtree(LAB, ignore_errors=True)
sys.exit(1 if fails else 0)
