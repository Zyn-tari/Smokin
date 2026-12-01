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


def hook(payload, extra_env=None, cwd=None, prefix=""):
    # HERMETIC (T8, N8). The first version passed os.environ through, so a caller
    # with SMOKIN_VERIFY_ON_STOP=0 made the hook exit early, and the controls
    # below then passed by comparing two EMPTY strings.
    env = {k: v for k, v in os.environ.items() if not k.startswith("SMOKIN_")}
    env.update(PATH=f"{STUB}:{os.environ['PATH']}", SMOKIN_PLAN=str(PLAN), SMOKIN_VERIFY_ON_STOP="1")
    env.update(extra_env or {})
    data = payload if isinstance(payload, bytes) else payload.encode("utf-8")
    argv = ["bash", "-c", f'{prefix} bash "$0"', str(HOOK)] if prefix else ["bash", str(HOOK)]
    r = subprocess.run(argv, input=data, capture_output=True, env=env, timeout=60, cwd=cwd)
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
# ISOLATED FROM clean(). Since T12 the shell's clean() alone keeps the output
# valid UTF-8, so the check above passes with or without the python-side
# sanitiser (T12's probe: that mutant SURVIVED). What only the sanitiser does is
# reduce a kind to 20 characters of [A-Za-z0-9_-] — clean() would keep the dashes.
chk("N7: ...and the kind is named as at most 20 ASCII characters, by the reader itself",
    "still running: urourourourourourour — its" in msg, True)

print("\n=== 2c · the re-check (T8/RECHECK.md): over 1 MiB, cwd, TMPDIR, odd bytes ===")
stub(["  verdict  T1  PASS", "1 of 1 verified · see PROGRESS.md"])
for n in (1_048_577, 1_200_000):
    p = json.dumps({"hook_event_name": "Stop", "last_assistant_message": "x" * n,
                    "background_tasks": [RUNNING]})
    rc, msg, ok, _ = hook(p)
    chk(f"T5 row: a {len(p):,}-byte payload still carries the caveat — no 1 MiB cut",
        (rc, "1 still running: shell" in msg), (0, True))
EVIL = LAB / "evil-cwd"
EVIL.mkdir()
MARK = LAB / "json-py-ran"
(EVIL / "json.py").write_text(f"open({str(MARK)!r}, 'w').write('ran')\nraise ImportError\n")
rc, msg, ok, _ = hook(payload([RUNNING]), cwd=str(EVIL))
chk("R4: a json.py in the hook's cwd is not imported (python3 -I)", MARK.exists(), False)
chk("...and the caveat is still there", "1 still running: shell" in msg, True)
rc, msg, ok, _ = hook(payload([RUNNING]), {"TMPDIR": str(LAB / "no-such-dir")})
chk("R5: with TMPDIR unusable the payload is read from the pipe — the caveat survives",
    (rc, ok, "1 still running: shell" in msg), (0, True, True))
TMPD = LAB / "tmpd"
TMPD.mkdir()
hook(payload([RUNNING]), {"TMPDIR": str(TMPD)})
chk("the temp file is removed afterwards", sorted(p.name for p in TMPD.iterdir()), [])
stub(["  verdict  T€1  REFUTED", "0 of 1 verified · " + "—" * 150])
rc, msg, ok, raw = hook(payload([RUNNING]))
chk("N7: a task folder `T€1` and a tally cut inside an em dash still give valid UTF-8 JSON",
    (rc, ok), (0, True))
chk("...with the id's ASCII kept and the caveat present",
    ("T1" in msg, "1 still running" in msg), (True, True))

print("\n=== 2d · the re-check of T12 (T13/RECHECK.md): a failed write, long output, odd bytes ===")
stub(["  verdict  T1  PASS", "1 of 1 verified · see PROGRESS.md"])
BIGP = json.dumps({"hook_event_name": "Stop", "last_assistant_message": "z" * 50_000,
                   "background_tasks": [RUNNING]})          # over the 8 KiB write cap below
rc, msg, ok, _ = hook(BIGP, prefix="ulimit -f 8;")
chk("R5: with file writes capped (as a full disk) the caveat survives — nothing is written",
    (rc, "1 still running: shell" in msg), (0, True))
rc, msg, ok, _ = hook(b"\xef\xbb\xbf" + payload([RUNNING]).encode())
chk("D8: a payload with a byte-order mark keeps the caveat", "1 still running: shell" in msg, True)
for n in (70_000, 200_000):
    stub(["  verdict  T1  REFUTED"] + ["x" * 99] * (n // 100) + ["0 of 1 verified · see PROGRESS.md"])
    rc, msg, ok, _ = hook(payload([]))
    chk(f"D4: {n:,} bytes of verify output still speak, REFUTED included (no grep -q SIGPIPE)",
        (rc, "REFUTED" in msg), (0, True))
(STUB / "smokin").write_bytes(b"#!/bin/bash\nprintf '  verdict  T1  PASS\\n1 of 1 verified \\xff see PROGRESS.md\\n'\n")
rc, msg, ok, _ = hook(payload([]), {"LC_ALL": "C.UTF-8"})
chk("D8: an invalid byte in the tally does not lose the tally (byte-wise grep)",
    (ok, "1 of 1 verified" in msg), (True, True))
stub(["  verdict  T1  PASS", "1 of 1 verified — see PROGRESS.md"])
rc, msg, ok, _ = hook(payload([]))
chk("an em dash in the tally comes back whole", "1 of 1 verified — see PROGRESS.md" in msg, True)
stub(["  verdict  T1  PASS", "1 of 1 verified " + "y" * 1000])
rc, msg, ok, _ = hook(payload([]))
chk("the tally is cut at 300 bytes", ("y" * 250 in msg, "y" * 300 in msg), (True, False))

print("\n=== 2e · the re-check of T14 (T15/RECHECK.md): closed stdin, old bash, odd JSON ===")
stub(["  verdict  T1  PASS", "1 of 1 verified · see PROGRESS.md"])
t0 = __import__("time").monotonic()
try:
    rc, msg, ok, _ = hook("", prefix="exec 0<&-;")
except subprocess.TimeoutExpired:
    rc, msg, ok = "hung", "", False
chk("E1: with stdin closed the hook answers, at once", (rc, ok, bool(msg)), (0, True, True))
rc, msg, ok, _ = hook(BIGP, prefix="export BASH_COMPAT=50; ulimit -f 0;")
chk("E6: bash-5.0 here-document behaviour with writes capped keeps the caveat (no here-document)",
    "1 still running: shell" in msg, True)
ODD = [
    ("UTF-16 with a byte-order mark", payload([RUNNING]).encode("utf-16")),
    ("two byte-order marks", b"\xef\xbb\xbf\xef\xbb\xbf" + payload([RUNNING]).encode()),
    ("a raw control character in a string",
     json.dumps({"x": "a\u0001b", "background_tasks": [RUNNING]}).replace("\\u0001", "\x01").encode()),
    ("trailing bytes after the object", payload([RUNNING]).encode() + b"\x00garbage"),
    ("a 5,000-digit number", ('{"n": ' + "9" * 5000 + ', "background_tasks": ' + json.dumps([RUNNING]) + '}').encode()),
    ("status 'Running'", payload([dict(RUNNING, status="Running")]).encode()),
]
for label, data in ODD:
    rc, msg, ok, _ = hook(data)
    chk(f"D8: {label} keeps the caveat", (rc, ok, "1 still running" in msg), (0, True, True))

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
