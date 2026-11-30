#!/usr/bin/env bash
# verify-on-stop.sh — re-run the gate the moment an agent says it is finished.
#
# WHY THIS EXISTS. Across five trials and five real jobs, one pattern held: the
# planning gate got run and `smokin verify` did not. The difference was never
# the idea — people who had never read the README re-invented "check the claim
# with something that did not do the work" on their own. The difference was that
# the gate has a pre-commit hook putting it IN THE PATH, and verify was a command
# you had to remember at the exact moment the tempting alternative is to glance
# at the output and believe it.
#
# So: tools get run when they are in the path, not when they are on the shelf.
# This is verify's hook. It fires on Stop — the moment the agent claims done —
# and re-runs each task's own done-command itself.
#
# WHAT IT WILL NOT DO. It does not block, it does not edit your TASK.md, it does
# not start anything, and it always exits 0. A hook that can wedge a session is
# worse than no hook: it gets deleted, and it takes the useful part with it.
# See "MAKING IT BLOCK" at the foot of this file if you want teeth, and read the
# loop warning there first.
#
# INSTALL — in your settings.json (see hooks.json.template):
#   "Stop": [{ "hooks": [{ "type": "command",
#              "command": "~/.claude/hooks/verify-on-stop.sh" }] }]
#
# TUNING, by environment variable:
#   SMOKIN_VERIFY_ON_STOP=0   turn it off without unwiring it
#   SMOKIN_PLAN=<dir>         verify this, instead of searching upward from cwd
#   SMOKIN_VERIFY_TIMEOUT=60  seconds before it gives up (default 60)
set -uo pipefail

[ "${SMOKIN_VERIFY_ON_STOP:-1}" = "0" ] && exit 0
command -v smokin >/dev/null 2>&1 || exit 0

# WAS ANYTHING STILL RUNNING? Captured on Claude Code 2.1.332 (cc-332-alignment
# T5): a Stop fired while a background command ran carries
#   "background_tasks": [{"id": ..., "type": "shell", "status": "running",
#                         "description": ..., "command": "sleep 45"}]
# and the next Stop, after it finished, carries []. A verdict taken while a
# worker's background build or watcher is still going may be judging work that
# has not landed yet, and the message has to say so. `monitor` is a second type
# since 2.1.329 (a Monitor's script used to be listed as `shell`); both count.
# Read only if python3 is there; without it the hook says what it said before.
#
# THE WHOLE PAYLOAD, THROUGH A FILE. Not an environment variable: Linux refuses
# any single env string over 131,072 bytes (E2BIG), and T8 measured the caveat
# vanishing once `last_assistant_message` — which comes BEFORE background_tasks
# in the real payload — passed about 128 KiB. Not `head -c` either: a 1 MiB cut
# leaves half a JSON document, and the re-check lost the caveat at 1,048,577
# bytes, silently. If no temp file can be made, python reads the pipe itself
# rather than the caveat being dropped (the re-check's R5).
# `python3 -I`: isolated, so a `json.py` in the directory the hook is started in
# is not imported in place of the real one (R4 — `python3 -` puts cwd first).
PYBG="$(cat <<'PY'
import json, re, sys
try:
    src = sys.stdin.buffer if sys.argv[1] == "-" else open(sys.argv[1], "rb")
    tasks = json.loads(src.read().decode("utf-8", "replace")).get("background_tasks") or []
except Exception:
    tasks = []
kinds = []
for b in tasks if isinstance(tasks, list) else []:
    k = None
    if isinstance(b, dict) and b.get("status", "running") == "running":
        k = b.get("type") or "task"
    elif isinstance(b, str):
        k = b
    if k is not None:
        kinds.append(re.sub(r"[^A-Za-z0-9_-]", "", str(k))[:20] or "task")
if kinds:
    print(f"{len(kinds)} still running: {', '.join(sorted(set(kinds)))}")
PY
)"
bg=""
if command -v python3 >/dev/null 2>&1; then
  pf="$(mktemp 2>/dev/null || true)"
  if [ -n "$pf" ] && cat > "$pf" 2>/dev/null; then
    bg="$(python3 -I -c "$PYBG" "$pf" </dev/null 2>/dev/null)" || bg=""
  elif [ -z "$pf" ]; then
    bg="$(python3 -I -c "$PYBG" - 2>/dev/null)" || bg=""
  fi
  [ -n "$pf" ] && rm -f "$pf"
fi
# Whatever is left, consumed, so the caller never blocks on a full pipe.
cat >/dev/null 2>&1 || true

# ── find something to verify ────────────────────────────────────────────────
# A lone TASK.md counts. That is the whole point of dropping the precondition:
# the moment worth checking is usually one delegated task, not a plan.
target="${SMOKIN_PLAN:-}"
if [ -z "$target" ]; then
  d="$PWD"
  # Test the directory BEFORE deciding to stop. A walk that breaks on reaching
  # the root without testing it never checks the root — Grillin's own pre-commit
  # hook shipped that bug and a plan at the repository root went ungated.
  while true; do
    if [ -d "$d/tasks" ] || [ -f "$d/TASK.md" ]; then target="$d"; break; fi
    [ "$d" = "/" ] || [ -z "$d" ] && break
    d="$(dirname "$d")"
  done
fi
[ -n "$target" ] || exit 0

# ── run it ──────────────────────────────────────────────────────────────────
t="${SMOKIN_VERIFY_TIMEOUT:-60}"
if command -v timeout >/dev/null 2>&1; then
  out="$(timeout "$t" smokin verify "$target" 2>&1)"; rc=$?
else
  out="$(smokin verify "$target" 2>&1)"; rc=$?
fi

# 124 is timeout's. Say so rather than reporting a pass that never happened —
# silence that resembles success is the thing this whole tool is against.
if [ "$rc" = "124" ]; then
  printf '{"systemMessage":"smokin verify: gave up after %ss. Raise SMOKIN_VERIFY_TIMEOUT, or the done-commands are doing more than checking."}\n' "$t"
  exit 0
fi

# Nothing to say when there was nothing to check.
printf '%s' "$out" | grep -q 'verdict' || exit 0

refuted="$(printf '%s\n' "$out" | grep -c 'REFUTED' || true)"
tally="$(printf '%s\n' "$out" | grep -m1 'verified' || true)"

# Only ever emit characters we chose. The output contains task ids and a count;
# it must not be able to break out of the JSON string it is being put inside.
# VALID UTF-8, byte for byte. `tr` and `cut` work on bytes, and `·—` in the set
# let a task folder named `T€1` through as `T\342 1` — a stray lead byte, not
# UTF-8, so not JSON (the re-check's N7). Now the two marks verify prints become
# one-byte placeholders, everything outside ASCII is dropped, the cut lands on
# placeholders, and only then do the marks come back — whole, never half.
clean() {
  local a b; a="$(printf '\001')"; b="$(printf '\002')"
  printf '%s' "$1" | LC_ALL=C sed "s/·/$a/g; s/—/$b/g" \
    | LC_ALL=C tr -cd "A-Za-z0-9 ,.:_/$a$b-" | cut -c1-300 \
    | LC_ALL=C sed "s/$a/·/g; s/$b/—/g"
}

# Said once, after the verdict, so a reader cannot take the verdict for the
# whole story. It is a caveat, not a block: the hook still never blocks.
caveat=""
[ -n "$bg" ] && caveat=" Taken with background work $(clean "$bg") — its result may not be in this verdict yet."

if [ "${refuted:-0}" -gt 0 ]; then
  names="$(printf '%s\n' "$out" | awk '/REFUTED/{printf "%s ", $2}')"
  printf '{"systemMessage":"⚠ smokin verify: %s REFUTED — %s. The claim of done did not survive re-running the task'"'"'s own done-command.%s"}\n' \
    "$(clean "$refuted")" "$(clean "$names")" "$caveat"
else
  printf '{"systemMessage":"smokin verify: %s%s"}\n' "$(clean "$tally")" "$caveat"
fi
exit 0

# ── MAKING IT BLOCK, and why it is not the default ──────────────────────────
# A Stop hook can return {"decision":"block","reason":"..."} to push the agent
# back to work. Tempting, and it is a loop generator: the agent fixes, stops,
# the gate still refutes, it is sent back, forever — burning tokens with nobody
# watching. If you want it, bound it, and make the bound visible:
#
#   marker="${target}/.smokin/verify-on-stop.count"
#   n=$(( $(cat "$marker" 2>/dev/null || echo 0) + 1 ))
#   echo "$n" > "$marker"
#   if [ "$refuted" -gt 0 ] && [ "$n" -le 2 ]; then
#     printf '{"decision":"block","reason":"smokin verify refuted %s. Re-read the done-command and make it true, or say plainly that you cannot."}\n' "$names"
#     exit 0
#   fi
#
# Two attempts, then it reports and lets the session end. An unbounded retry is
# not persistence, it is an outage you are paying for by the token.
