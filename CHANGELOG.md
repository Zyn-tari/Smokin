# Changelog

## Unreleased — an answered question brings its task back; one task can be reset · 2026-12-02

Found by a real operator's run, reproduced with a fake worker before anything changed
(`operator-run-findings/tools/answer-repro.sh`).

**A worker that asked was refuted, and the answer never brought it back.** It wrote `QUESTIONS.md` and exited;
smokin-emit filed its receipt as `blocked`; the tick graded that like a claim of done, the done-command failed, and the
task was `refuted`. The open-question check sat in the dispatch loop, which only sees ready tasks, so `run` printed
"WAITING ON A PERSON" and then, the moment the person answered, "STUCK". The README's "carries on by itself the moment
the answer lands" was true only for a question written by hand on a task nothing had dispatched — which is the only
case the suite tested. Now such a task is `asked`, then `answered`, and runs again as a new attempt: the asking
attempt is set aside under `tasks/<ID>/.smokin/attempts/<n>/` (emit lock included), the seq carries the attempt number,
and the dispatch line tells the worker `ANSWER.md` is waiting. A question and an answer are scoped to the attempt by
content (`questions_before`/`answer_before` on the dispatch record) — without that, the re-run's own receipt read as
answered again and the task was re-dispatched on every tick, which this change's first repro run caught (ten
dispatches in one `run`). A second question needs a new answer. `smokin wait` returns 5 on an asked task.
`tests/test-continuity.py` §7d2: the WORKER writes the question.

**`reset --task <ID>`**: one task's work retired, every other task as it was — the operator otherwise had to choose
between resetting three verified tasks and moving files by hand (and the hand path missed the emit lock, which
silently dropped the next receipt). Refused while the task may still be running, for an unknown task, and with
`--all`; a verified dependant is named. `tests/test-reset-scope.py` §11.

**Docs.** `SMOKIN.json`, the file agents are told to read instead of the README, listed exit codes 0–3 and said tick
"until 0 or 3"; tick also returns 4 and 5 — now listed, and derived from `tick()` by
`tests/test-exit-codes-documented.py` §6. The README now states the default budget (900 s, also the in-process
maximum) and that a budget is when Smokin stops waiting, not when the worker stops: an over-budget worker keeps running
and spending, and `run` can say STUCK while it does. Whether the reaper should stop an in-process worker it launched is
left with the owner.

## Unreleased — the claim file, finished · 2026-12-01

cc-332-alignment's last health round left the claim file with one gap and four behaviours nothing probed (round 6, rows
17-18). **The read now takes regular files only**, asked of the open descriptor: an empty FIFO already read as empty,
but one a live writer had filled with a valid claim was read like a file. **A symlink claim file is replaced, not
refused** — a departure from T18's wording, kept on purpose and recorded (D37): refusing leaves no claim, and the reader
refuses a link too, so a planted link would make the worktree look free. New checks for each, plus "writing into a
worktree it cannot write raises nothing" and "a 2 GiB claim file is asked for at most CLAIM_MAX + 1 bytes" (the old
check could not tell a bounded read from a swallowed MemoryError). `tests/test-dispatch-add-dir.py`: 5 new checks.

## Unreleased — Haiku 5.5 workers get the effort their task declares · 2026-12-01

`EFFORT_UNSUPPORTED` was `("haiku",)` — the family. Right while Haiku 4.5 was the only Haiku; but Haiku 5.5 takes an
effort (`low`–`max`, default `medium`) and the alias `haiku` resolves to it (measured on 2.1.332: `--model haiku
--effort high` answered as `claude-haiku-5-5`, no error). So every current Haiku worker ran at `medium` whatever its task
declared, and the record said the parameter was rejected. Grillin narrowed the same list to Haiku 4.x and older in
cc-332-alignment T7; Smokin now uses that list and rule character for character (`effort_unsupported`). Haiku 4.5 is
still not passed one. `tests/test-subagent-pin-and-integration.py`: 5 new checks.

## Unreleased — a field in a sentence is not a field · 2026-12-01

TASK.md fields were read from the first place they appeared, anywhere. Fields a header usually leaves out were the
exposed ones: a Steps sentence saying "never set **Interrupt:** yes" routed the task to a pane, and one naming
"**Branch:**" held a finished plan at NOT COMPLETE. Every field pattern now matches only at a line start or after the
` · ` that joins header fields — the multi-field lines `RE_FIELD`'s comment warns about still read — and an empty field
no longer takes the next line as its value. Same rule as Grillin's, same day; `RE_MODEL` and `RE_PERSONA` stay
character-for-character with the gate. `tests/test-continuity.py` D35: 3 behaviour checks and one per pattern.

## Unreleased — the adversary's eight, answered · 2026-12-01

qa-open-ends T8 held **59 of 69** claims and found eleven defects; eight are Smokin's. D24: fix-only, each with its
own mutation probe, then a final health round.

- **`verify` on a plan it cannot write tallies what it just took** (defect 3, rows 18–19): it printed `PASS` and
  then `0 of 1 verified · see PROGRESS.md` and exited 1 whatever the gates said. Now the count is the in-memory
  verdicts, the exit code follows the gates, and no pointer at a file that was never written.
- **`invariants --recapture` on such a plan refuses with exit 2** (defect 1) instead of a traceback; **`verify`
  takes no baseline there** and says so (the same crash, found while closing defect 1).
- **`present` says once that it could not record** (row 20).
- **A task that cannot be read is named, not a traceback** (defect 2): `status`, `invariants`, `memory` survive a
  `TASK.md` or folder at mode 000, and no command calls the plan complete while one exists.
- **A refutation written after the last claim cannot strand the plan** (defect 4, row 32): before the tick reports
  STUCK it re-judges each refuted verdict once. A real refutation survives and the task becomes BLOCKED.
- **`reset` knows every run the plan has a trace of** (defects 5, 6): `run.json`, `HALT.json` and spool pointers
  name runs too, so the live run can be reset before it dispatches and a run known only by its pointers is
  cleanable. **A task another run also has work in is kept** (defect 7). **`--all --run` is refused** (defect 8).

## Unreleased — the worker side, closed · 2026-12-01

The scoped re-check of the release below (cc-332-alignment T17) held **9 of 20**: T14's three regressions now hold,
count-once holds as worded, and four worker-side holes did not. D34: fix-only, then close.

- **The claim file cannot stop the tick** (F1, E2): a worker could end or hang every task's tick with `{"plan": 1}`,
  200,000 `[`, a 3 MB path, a sparse 1 TiB file or a FIFO. Now: no link followed, no FIFO blocked on, 64 KiB at most,
  fields type-checked, any failure "no holder"; written by atomic replace, so a hard link's other name is untouched.
- **The calibration marker is read from the first bytes only** (R3): a sparse 1 TiB `CLAUDE.md` raised MemoryError.
- **The `@` rule is back** (F3): T16 removed it as covered; `https://tok.SECRET/part@github.com` proved it was not.
  A secret as a host label is kept, documented — the host is the target.
- **An envelope is recognised by `{` or `[`, optional space, `"`** (D1): a spaced envelope escaped the fallback.
- **git's top level is compared exactly; the folder needs a `.git` of its own, not a link** (row T2).
- **TASK.md is read raw for the worktree rule**: a lone CR no longer starts a field line.
- **Mode, author side:** `bash -c` / `eval` / `env -S`, a backslash-newline and a lone CR are unresolved; the fallback
  flag's `=` form is read; `--workload` and `--plan-mode-instructions` take a value.
- **Records corrected:** DESIGN on variadic flags; E5 (a repository containing the plan is granted) documented.

Harnesses: add-dir 167, permission mode 87, calibration 41, model 37, stop hook 42, serialisation 27. The plan's
`tools/t18-mutrun.sh`: 39 mutants, each killed by its own check, silent control on all six. Run 1 left one survivor
— the claim reader's broad `except` — because both nested-JSON fixtures were over the 64 KiB cap, which refused them
before `json.loads` ran; fixtures under the cap kill it. A regular-file test in the claim reader was removed as dead:
the non-blocking open and the broad `except` already make a FIFO or a directory "no holder".

## Unreleased — count-once, and a stated threat model · 2026-12-01

The fresh re-check of the release below (cc-332-alignment T15) held **7 of 17**, the fourth round in a row
that did not converge, and found three regressions that release introduced. D33 changes the approach.

- **A stated threat model** (DESIGN): TASK.md is the plan owner's — trusted, careless; everything a worker
  can write is untrusted.
- **Count-once** (N3): `**Worktree:**` must occur exactly once in the raw file, on a line beginning
  `**Worktree:**` or `**Branch:**`; a second mention anywhere grants nothing. The Markdown parser is gone.
- **Regressions fixed:** a pane string with unquoted shell syntax records its mode as unresolved (T14's
  operator-stopping reader got seven commands wrong); short clusters read as the CLI reads them (`-dn`,
  `-nn`); the Stop hook answers with a closed stdin.
- **Mode:** variadic options and `--append-subagent-system-prompt` take the next token;
  `--inherit-permission-mode` supplies a mode; the row's note on variadics was wrong and is corrected.
- **Untrusted data:** the scanner and the `result` fallback split on `\n` only (U+2028 split a valid
  envelope); the fallback keeps only lines with no `"{}[]\`, whenever an envelope is present; a URL host
  must be a plain hostname; file-tool paths have no spaces; a non-string tool name is `?`; nothing raises
  (RecursionError, RuntimeError); claim files never land in `$HOME` or the plan root or through a link;
  a FIFO at `CLAUDE.md` is left alone; a claim holding `[]` is no holder.
- **Stop hook:** no here-document (bash ≤ 5.0 wrote it to a temp file); UTF-16, doubled BOMs, raw control
  characters, trailing bytes, huge numbers and `Running` keep the caveat.
- **Aliases:** two different dates are two models; a date is dropped only against an undated id.
- **Records corrected** (T15 E4): the D1 line below, DESIGN's `result` and pane-mode paragraphs, and the
  `value_flags_note`.
- **Not solved, documented:** a lone declaration inside a fence or comment is still read (author trust);
  a path swapped for a link between check and launch; a value fragment with none of `"{}[]\`; the real mode
  is not read back from the CLI; nesting deep enough to exhaust Python's recursion loses the caveat.

Harnesses: add-dir 152, permission mode 65, model 37, stop hook 42, calibration 40, serialisation 27. The plan's
`tools/t16-mutrun.sh`: 102 mutants, each killed by its own check, silent control on all six. Run 1 found two dead
rules (a `\r` strip the segment strip already did; an `@` test the hostname rule already covered — both removed)
and a literal U+FEFF in the hook where the escape was meant.

## Unreleased — the header's worktree · 2026-11-30

The fresh re-check of the release below (cc-332-alignment T13) held **8 of 17**. D32: answer all of it.

- **The `**Worktree:**` is the header's** (N3). T12 matched it anywhere in TASK.md, first match winning,
  so a prose line set the grant — "no prose is read" was false. Now: header block only, outside
  fences, comments and quotes, as a `·` segment starting with the field; two declarations grant nothing.
- **git decides what a work tree is** (row T2): `rev-parse --show-toplevel` run in the folder must name
  it. A repository containing `$HOME` is refused (D5). Nothing raises (R3).
- **The calibration copy obeys the grant** (D2) and never writes through a symlink; the worktree claim
  resolves plan-relative.
- **No payload through `result`** (D1): with nothing to lift from an envelope, the emitter and the
  reaper drop the transcript lines that look like a machine record. *(Corrected by T16: this line
  first said "a sentence pointing at the transcript, never its tail", which is not what shipped.)*
- **Refusal targets** (N4): a path only for a file tool, only in a plain alphabet; a URL with an `@`
  after the scheme withholds its host; unknown schemes keep nothing; host capped.
- **Mode** (N5): `-pn` clusters, `--permission-prompt-tool` and `--max-turns`, pane strings stop at a shell
  operator, `$MODE` is unresolved, and the record says settings can override the requested mode.
- **Stop hook** (R5, D4, D8): the payload is read straight from the pipe, nothing written; no
  `grep -q` on a pipe under `pipefail`; the tally is read byte-wise; a byte-order mark is accepted.
- **Aliases** (D6): dated and unprefixed ids name one model; `inherit` names none.
- **Not solved, documented:** a directory swapped for a link between check and launch (D3); a token as
  a plain path segment of a file tool; the worker's own prose echoing a payload; settings overriding a
  requested mode.

Harnesses: add-dir 120, permission mode 47, model 36, stop hook 34, calibration 39, serialisation 27.
The plan's `tools/t14-mutrun.sh`: 77 mutants across six harnesses, silent control on all six. Run 1 had
one survivor and three kills for the wrong reason — each a check masked by a sibling rule (the
segment anchor hid the header boundary; the bare-path rule hid the anchor; a harness crash hid the
NUL check; a payload under the write cap hid the temp-file check); each fixture was isolated.

## Unreleased — the grant is the worktree · 2026-11-30

A fresh re-check of the answers below (cc-332-alignment T8/RECHECK.md, Opus 5.5 at high) found
**8 of 19** holding. Decision D31 and T12 close it.

- **A headless worker is granted its declared `**Worktree:**` and nothing else** (N1, N2, N3, R2,
  R3). No prose is read: two adversary rounds bypassed every rule that read a grant out of `## What
  you own`. The worktree resolves plan-relative, must after `realpath` be an existing git work-tree
  root itself (a `.git` git would recognise — an empty one or one pointing nowhere no longer
  counts), and not the plan, `/` or `$HOME`. Anything else grants nothing, and the note says why.
  `owned_paths`, its grant rules and the candidate walk are deleted. `place_calibration` resolves the
  worktree the same way (it used the runner's cwd). `**Worktree:** /` is no longer read as "none".
  Not solved, documented: symlinks inside the worktree, the calibration copy, Bash.
- **No secret in a refusal** (N4). A command, pattern or query is its field name and length; a URL
  its scheme and host; a path is kept only if it is a string, without a query. Tool names capped.
- **The mode recorded is the mode that ran** (N5). The headless record reads the whole launched argv;
  reading stops at `--`; a token with whitespace is never a flag; the new `value_flags` row key
  (read from `claude --help`) keeps a flag's value from being read as a flag. T8's
  `pane-reads-template` mutant is killed.
- **`opus[1m]`, `sonnet[1m]`, `fable[1m]`, `opusplan[1m]` and `best` are aliases** (R1), not exact ids.
- **Stop hook** (N7, R4, R5, T5 row): `python3 -I`; the whole payload goes to the temp file (no 1 MiB
  cut); without a temp file python reads the pipe; `clean()` can no longer emit a stray UTF-8 byte.

Harnesses 73 / 38 / 32 / 27 checks. The plan's `tools/t12-mutrun.sh`: 44 mutants, all killed by their
own checks, silent control passing on all four. Its first run was 43 of 44: once `clean()` was
fixed it masked the python-side kinds sanitiser, so the "valid UTF-8" check passed with the
sanitiser removed; a check isolating what only the sanitiser does now kills it.

## Unreleased — answering the adversary · 2026-11-30

A fresh adversary (cc-332-alignment T8, Opus 5.5 at xhigh, no shared context) re-measured this
release's claims from exports: **52 of 57 survived**, five were refuted, and it found N1–N14.
Every finding was a defect in work shipped the same day; all are answered here.

- **The grant under-claims now** (N1, N2, N3, N13). The first version fed Grillin's ownership list —
  built to over-claim, safely, for a collision check — straight into a WRITE grant, so `/tmp`,
  `/etc`, `/usr/bin` and a symlink target's folder could be granted. A grant is now a strict subset
  of Grillin's list (no "T3 owns it", "hands off", or disclaimed list items), inside a git work tree,
  never the plan / `/` / `$HOME`, never through a symlink; a declared worktree is the whole grant.
- **No payload in a refusal** (N4). For Bash the `command` IS the payload: it is now recorded as its
  first word and its length; a URL without its query string.
- **The mode recorded is the mode that ran** (N5). Last `--permission-mode` wins, `--flag=value`
  reads, and `--dangerously-skip-permissions` (a new `permission_overrides` row key) records
  `bypassPermissions`. "None passed" no longer asserts auto mode as fact.
- **`default` and `opusplan` are not mismatches** (N10): neither names one model.
- **The Stop hook survives a large payload and prints UTF-8** (N6, N7): the payload goes through a
  temp file (an env string caps at 128 KiB, silently), and task kinds are reduced to ASCII.
- **Its harness is hermetic** (N8): `SMOKIN_*` is stripped from the environment, and the controls
  assert the baseline message is not empty — before, they could pass comparing two empty strings.
- **Recorded, not changed:** a same-line disclaimer drops the owned path beside it (N12, Grillin's
  line rule, the safe direction); the grant bounds file tools only, not Bash (N14).

Harnesses 46 / 26 / 25 / 18 checks. `tools/t10-mutrun.sh`: 16 new mutants and six T2–T5 mutants
re-anchored on the new code (one had drifted onto the wrong function and read as a false SURVIVED),
all 22 killed by their own checks; silent control passes on all four.

## Unreleased — a headless worker can reach the repository it changes · 2026-11-30

**Measured first, on Claude Code 2.1.332** (cc-332-alignment T1). A headless worker starts in the
plan directory, and a Smokin plan is not the repository its tasks change. Its Edit to a file there
was **refused**, and the run still exited 0 with `subtype: success` and `is_error: false`; the only
trace was the envelope's `permission_denials`. Read-only git and a plain `rm` in that repository ran
— the changelog lines that predicted their refusal did not apply in this shape. So the worker could
do everything except the work, and a worker that could not and a worker that did not looked alike.

- **The grant.** The claude row names `dir_flag: "--add-dir {DIR}"`. `task_dirs` turns each absolute
  path under the task's `## What you own` — read exactly as Grillin's `_owned_paths` reads it, the
  harness asserts the two agree — into the narrowest directory around it. Never `/` or `$HOME`; a
  declared `**Worktree:**` whole. The dispatch record's `add_dirs` names what was granted and what
  was not, and why.
- **The `--`.** `--add-dir` takes several values. Placed before the dispatch line it read the line as
  one more directory and the CLI exited 1. The grant is now followed by `--`. A row with no
  `dir_flag` gets neither, so every other runtime's argv is unchanged.
- **The refusal.** A new row descriptor, `denials_from`, lifts `permission_denials` into
  RECEIPT.json as tool + target — never the payload. `[]` means nothing was refused; no key means
  the runtime cannot say.

**The pane worker's permission mode is declared, not inherited.** Claude Code 2.1.284 made a session
with no `--permission-mode` start in auto mode — re-measured on 2.1.332 — and the pane row passed
none, so pane workers had run under auto mode's classifier and headless workers in `acceptEdits`,
with the dispatch record silent on both. The pane row now says `--permission-mode auto` explicitly
(what panes had actually run in, so nothing running changes), the row names `permission_flag`, and
every dispatch record carries `permission_mode`, read out of the command that was sent.
`tests/test-pane-permission-mode.py` — 18 checks; six mutants killed, silent control passes.

**The model that answered is recorded beside the one requested.** Claude Code 2.1.332 steps
`--model default` down to an older model instead of failing, and 2.1.323 only warns on stderr when a
model is blocked. A new descriptor, `model_from`, reads the keys of the envelope's `modelUsage` —
there is no top-level model field (measured) — ranked by output tokens so a side request cannot pose
as the worker. The receipt's `model` says requested, answered, and whether they match: exactly for an
id, by family for an alias. A mismatch writes a `model-mismatch` ledger line and fails nothing. A pane
records `pane-not-instrumented` instead of echoing the request.
`tests/test-model-readback.py` — 22 checks; six mutants killed, silent control passes.

**The Stop hook says when a verdict was taken with work still running.** Captured on 2.1.332: a Stop
that fires while a background command runs carries `background_tasks: [{"type": "shell", "status":
"running", ...}]`. `verify-on-stop.sh` now reads the payload it used to discard and adds *"Taken with
background work 1 still running: shell — its result may not be in this verdict yet."* `monitor`
(2.1.329) counts too. It still never blocks and always exits 0.
`smokin-debrief`'s transcript wait is kept, with a note that SubagentStop waits for the last reply
from 2.1.331 and a terminal worker's Stop does not. The claude row's env note now names
`CLAUDE_CODE_FORK_SUBAGENT=0`'s 10-minute `-p` background ceiling and
`CLAUDE_CODE_DISABLE_AGENT_PROGRESS_SUMMARIES`; DESIGN §2a notes OpenTelemetry spans as a route to pane
tokens. `tests/test-stop-hook-background.py` — mutation-probed with a silent control.

`tests/test-dispatch-add-dir.py` — 30 checks including an end-to-end run through `smokin-run` and
`smokin-emit`; seven mutants, each killed by the check aimed at it, and a silent control.

Found while measuring and **not** changed: headless `claude -p` waits 3 s for stdin when stdin is
open, but `smokin-run` starts the worker with `&` in a non-interactive script, so it already gets
`/dev/null`.

## Unreleased — the exit codes and the capability table say what is true · 2026-11-03

**Documentation only. No exit code changed its value or its meaning**, and nothing was deleted.

`smokin status` returns six codes. They were documented in four places and no place had them all:
the commands table gave one, the paragraph under it gave five and was headed by no command at all,
the `run` table gave four and was headed as `run`'s, and this file's update policy gave five.
**`5` appeared in nothing that named `status`, and `2` appeared in no table anywhere.** Worse, the
code a healthy plan actually returns was labelled a fault — `3` read *"stuck — nothing running
and nothing ready. Something is wrong"*, while `smokin status ~/plans/qa-open-ends` printed
`3/9 verified · frontier: T4, T5, T9 · at rest — safe to update` and exited 3. Three tasks ready,
nothing wrong, and the exit code said otherwise.

Now there is **one table, in one place** — README, *What `smokin status` returns* — carrying all
six. `run`'s table stays and now says it is `run`'s, because the two ladders overlap in value and
differ in meaning: `run` has ticked before it answers and `status` never does, which is exactly why
its `3` is the weaker claim. `3` is relabelled *"at rest, not finished"* and points the reader at
the `frontier:` on the line it just printed, which is where the real answer is. The update policy
in this file no longer keeps a list of its own; two lists of one ladder is how a ladder goes wrong
in one place only. (QA sweep 2026-09-22 F2, D22.)

**The runtime capability table in DESIGN §4c is a research record, not a contract.**
`holds_credentials`, `hook_scope`, `global_config`, `approval_flag`, `approval_default`,
`sandbox_vocabulary`, `wrapper_trap_reliable`, `blocked_reportable`, `fixed_port` and
`nested_multiplexer` were presented as probe-discovered and load-bearing. They are
probe-discovered. **No code reads any of them** — `doctor` reads `headless`, `pane` and `env`;
`load_runtimes` carries the rest through untouched. Three of the ten are carried in
`templates/runtimes.json` and are still read by nothing. Every finding stays, including
`wrapper_trap_reliable: false`, which §4e is built on; what changed is the claim about them.
(D21.)

New harness `tests/test-exit-codes-documented.py`, 19 checks, registered in `tests/run-tests.sh`.
It **derives** the codes from `bin/smokin` with `ast` instead of holding a list of its own, since a
list of its own would be a fifth place to drift; it also walks the returned expression rather than
its top level, because the live code returns `5 if unintegrated_branches(plan) else 0` — one
statement, two codes. Six mutants: a new reachable code documented nowhere, the `5` row deleted,
the false label restored, the demotion reworded back into a claim, and two findings deleted — all
killed; plus a silent control that adds unrelated prose to both README and DESIGN and must not
fire, which it does not.

## Unreleased — a verdict on disk was a one-way door · 2026-11-03

`verify` re-ran a task's done-command unconditionally. The tick re-ran it only `if ... and not
plan.verdict(tid)`, so **a verdict already on disk was never refreshed by the loop.** That guard
looked thrifty and was a trap, because the loop was already scoped to what the tick had drained or
reaped — it bought nothing except a state the plan could not leave on its own.

`templates/verify-on-stop.sh` runs `smokin verify` over the **whole plan** on every agent Stop, so
a refuting verdict for a task nobody has started yet is the ordinary case, not an odd one. Once
that task's worker genuinely finished and emitted its receipt, the tick skipped it, `Plan.state`
read the stale refutation beside the fresh claim as `refuted`, and `run` reported *"nothing in
flight and nothing ready — the plan is STUCK"* with the work sitting there done. Only a person
typing `verify` by hand could clear it. A loop that needs a human to leave a state it entered by
itself is not a loop. (QA sweep 2026-09-22 §3, D18.)

**The scope is the claim, not the plan.** A task nobody claimed or reaped this tick is still not
re-run, so the cost is one done-command re-run per claim — not per task, and not per tick.

`tests/test-continuity.py` is **253 checks** (was 242). The new ones plant a refuting verdict
beside work that is really done and assert the tick clears it with no person in the loop, against
a control task identical in every respect except that nothing claimed it — whose verdict would
flip too if the fix re-judged everything it could see. Both halves were probed: restoring the
guard kills the re-judge checks, and widening the loop to every task kills the control.

## Unreleased — a set named READ_ONLY that wrote · 2026-09-23

Five of the six commands `bin/smokin` listed in `READ_ONLY` wrote to the plan. All of them reached
`Plan.run_id()`, which minted a run id and **saved** it — inventing a run as a side effect of being
asked a question, and creating `.smokin/` to do it. On a plan the caller could not write that
raised `PermissionError`, uncaught, and `status` exited **1** — the one code the update policy
reserves for "work is in flight, do not upgrade", so the crash read as *wait*. Grillin's gate reads
the same plan and returns a clean verdict. (QA sweep 2026-09-22, D17.)

**One name was doing two jobs**, which is how it ended up describing a property it did not have:

| | what it means |
|---|---|
| `LONE_TASK_OK` | may run against a single `TASK.md` with no plan around it. The original meaning; says nothing about writing |
| `WRITES_NOTHING` | `status`, `invariants`, `memory`. Asking changes nothing, on any plan |

**`run_id()` no longer invents a run.** On a read-only plan with no `run.json` it returns `None` —
the honest answer to "which run is this" before any run exists — and an unreadable `run.json` is
not a run id either. `ledger()` is a no-op on a read-only plan: the ledger records what happened
here, and nothing is happening here.

**`status` no longer writes**, and that is a behaviour change on purpose: it used to refresh
`PROGRESS.md` and `STATUS.json` as a side effect of being asked. `present` and `tick` re-render.

**Three commands stay outside the contract, because a file is what they produce** — a verdict, the
re-rendered human surface, §3g's committed environment record. Making them write-free would delete
them, not make them honest. What they owe instead is never to crash: on a plan they cannot write
they re-run, re-render and re-probe as usual, print the answer, record nothing, and say once that
they could not. `present` no longer reads `PROGRESS.md` back after rendering it, so it works where
there is no file to read.

**The suite caught the one that mattered.** Marking `invariants` read-only silently disabled
`invariants --recapture`: `run_id()` returned `None`, the baseline was stamped `run: null`, the
next tick saw a mismatch and **re-captured** — taking the "before" reading *after* the change it
existed to catch. A tier-1 breach stopped halting and every file involved still existed. The
baseline's run id is now checked directly, because the first version of that check asserted the
file existed and the mutant sailed past it.

`tests/test-readonly-commands.py`, new: 36 checks, registered in `run-tests.sh`. Nine mutations,
each caught. Full suite 45 passed, 0 failed.

## Unreleased — `reset --run <id>` means that run · 2026-09-22

A QA sweep found the one defect in either tool that destroys work (D16).

**`--run` was accepted, documented, and never read.** `reset(plan, run)` did not reference its own
parameter. It globbed every dispatch record, drained the whole spool, and unlinked `RECEIPT.json`,
`VERDICT.json`, `.smokin/emit.lock`, `MEMORY.md`, `FINDINGS.md`, `CHANGES.md` and `QUESTIONS.md`
for **every** task, then set every status to NOT STARTED — whatever id was passed. A completed
plan lost its verified work to `--run totally-fake-run-id-999`, an id that had never existed, and
was told `reset: removed N artefact(s) … all tasks back to NOT STARTED`. Meanwhile `--help`
promised "a run's receipts" and DESIGN.md's risk row 14 called it "the ceremony" for a run id.

**Now:** a task belongs to a run if its dispatch record or its receipt says so, and only those
tasks are touched. Dispatch records and spool pointers are filtered the same way — the pointer
carries the run inside its `seq`, `<run>:<task>:<attempt>`.

**An id this plan has no trace of changes nothing and exits 2**, printing the ids that do exist.
That is the case that cost the work, and it is now the cheapest possible failure.

**A whole-plan reset has to be asked for by name.** `--all` does what `reset` used to do; bare
`reset` refuses and says how to ask. This is a breaking change on purpose: the destructive reading
should not be the default one, and three harnesses that meant "reset everything" now say `--all`.

**What is KEPT is unchanged.** Rulings are still retired rather than deleted and `memory.jsonl`
still survives — both for the reasons in the comments there. A *scoped* reset retires only the
rulings of the tasks it reset, so `reset --run <other>` cannot be used to erase an inconvenient
judgement. The baseline, the halt and the run cursor belong to the current run and go only when
the reset covers it: resetting an older run must not clear the halt the live one is sitting behind.

`tests/test-reset-scope.py`, new: 24 checks, registered in `run-tests.sh`. Seven mutations, each
caught — including one that survived the first pass, because the rulings-scope branch had no probe
until a check was written for it. Full suite 44 passed, 0 failed.

## Unreleased — the receipt check's own `is_file()` could raise · 2026-09-22

The adversarial review of `f17b759` (T26 in the suite-timing plan) upheld the receipt work except
for one gap in the rule it stated, and one characterisation.

**`Plan.receipt` does raise.** The `is_file()` test sat *before* the `try`, and on python 3.12
`Path.is_file()` does not swallow EACCES. A task directory that becomes unsearchable while the loop
is running raised `PermissionError` straight out of `status` — and `smokin run` rebuilds
`Plan(root)` on every pass, so a mid-run permission change reaches it. This is the same
`Path.is_file()` trap Grillin was refuted for two rounds ago. It is inside the `try` now, and reads
as stale.

**The >4 GiB write window is bounded, not rare.** The note said it was "not a real hazard". With the
harness's 50 ms settle removed, a one-byte in-place write into a 5 GiB artifact read **fresh 20
times out of 20**. It is bounded — it needs a write inside the same ~4 ms granule as the emitter's
stat, on a file over 4 GiB — and the alternative it replaced was watching such a file with nothing
at all. DESIGN.md, the code comment and the harness comment now say that.

`test-continuity.py`: 242 checks (was 241).

## Unreleased — the receipt check reads safely, and watches what it could not hash · 2026-09-22

The adversarial review of `939ab09` (T23 in the suite-timing plan) found that an artifact too large
to hash was watched by nothing, that a key inside RECEIPT.json could overwrite the staleness verdict
reached about it, and that several shapes of unreadable receipt crashed `status` and `tick` instead
of reading as stale.

**A measurement changed the plan.** The decision taken first (D13) was to record each artifact's
identity — device, inode, size, mtime, ctime — and skip the hash whenever it was unchanged.
Building it produced two numbers that refuted the premise, so the owner narrowed it to D14:

- hashing every artifact of this plan costs **0.19 ms** per pass; stat-ing them costs **0.16 ms**.
  The saving is 0.03 ms a tick, because artifacts are small text files and the cost is the syscall.
- this filesystem's mtime granularity is ~4 ms: **193 of 200** back-to-back same-size rewrites
  shared one `mtime_ns`. Device, inode and size are unchanged too, so the receipt would have read
  fresh on a rewritten file — the one thing the check exists to catch.

So: **every artifact that can be hashed still is, on every check.** `artifact_ids` is recorded for
all of them and consulted only where there is no hash to compare — an artifact over 4 GiB. Those
are now watched; they were not before. Identities are compared for **equality only**, never
ordered: this box's wall clock steps backwards, so a recorded stamp in the future and one in the
past are both simply different.

**Nothing inside a receipt decides its own verdict.** `{"stale": True, **r}` let a `"stale": false`
key in RECEIPT.json overwrite the reading the check had just reached. The spread order was the whole
bug; it is `{**r, "stale": True, …}` now, in all three places.

**`Plan.receipt` cannot crash a tick.** It runs for every task on every `status` and `tick`, so one
bad file must not stall the rest. Unreadable, not a JSON object, larger than a receipt can be
(1 MiB, checked *before* the read), invalid UTF-8, nested past the recursion limit, or an
`artifacts` that is not an object: all read as stale.

**A regular file that states size 0 is not necessarily empty.** Every file under `/proc` is one, and
`st_size` is the only bound available before reading. `file_sha` now gives those reads their own,
smaller ceiling and names the refusal (`reports size 0 but keeps reading`) instead of following the
file. The grow-while-reading branch has a check for both ceilings.

`test-continuity.py`: 241 checks (was 200). Seven mutations, each caught.

## Unreleased — the hashing closes the second review's findings · 2026-09-17

The adversarial review of `12b63ef` and `60e3cee` (T20 in the suite-timing plan) upheld 30 of 39
claims. Its five refutations of the hashing work, all correct, are fixed here, with one decision.

- **A size cap of 4 GiB (decided by the owner).** Hashing never blocked, but its time grew with
  size: an 8 GiB sparse artifact made every `smokin status` take ~22s. `file_sha` now refuses a file
  over 4 GiB from `fstat`, before reading, and stops if a file grows past it while being read.
- **`file_sha` never raises.** A path containing NUL, or an unencodable surrogate, raised past the
  `OSError` handler; it is now `"unhashable: not an openable path"`. That also closes the crash it
  caused: an artifact name with NUL in RECEIPT.json killed `smokin status` and `tick`, and stalled a
  healthy task beside it.
- **A hash is the whole string.** `HASH_RE` ended in `$`, which also matches before a trailing
  newline, so `"sha256:<hex>\n"` as `findings_before` read an untouched file as done. `is_hash()`
  uses `fullmatch`.
- **Empty artifacts are watched again.** `12b63ef` recorded an empty artifact as null, so filling it
  later no longer made the receipt stale — and `60e3cee` then read receipts from older emitters,
  which recorded `sha256(empty)`, as stale "missing" on an unchanged empty file. Artifacts are
  recorded and re-checked as `sha256(empty)` again; only `findings_before` treats an empty
  FINDINGS.md as null. FINDINGS.md is still read once per emit.
- **A recorded value that is not a real hash makes a receipt stale.** Compared as a string,
  `"unhashable: not a regular file"` equalled what a FIFO hashes to now, and read as fresh.

`test-continuity.py` gains "what T20 found in the hashing", 17 checks. Continuity 183 → 200. Each
fix was undone in a copy and its checks failed: the old regex 2, no exception guard 7, no cap 2,
empty-as-null 1, the recorded-value check 2. Suite 43 passed, 0 failed.

## Unreleased — the receipt check reads no artifact whole · 2026-09-17

`Plan.receipt` re-hashes every artifact a receipt lists, on every `status` and `tick`, and it read
each one whole with `read_bytes()`: a large artifact cost its full size in memory on every pass,
and one larger than memory killed the command — the hazard the review of the content gate found in
dispatch, in a second place. It now hashes through `smokin_digest`. A missing, unhashable or
changed artifact still makes the receipt stale, and the reason now says which.

**Corrected before commit:** the first version of this fix, and its tests, claimed a FIFO where an
artifact had been hung `status`. It did not — the old code checked `is_file()` first and skipped
non-regular files. A mutation run (the old read put back) showed the FIFO checks passing on the old
code, so they were not evidence. The check that tells old from new is a 1 GiB sparse artifact under
a 600 MiB address-space limit: the old code dies with `MemoryError`; the new one answers.

`test-continuity.py` gains "a receipt check reads no artifact whole" (unchanged, changed, missing,
FIFO, 1 GiB). Continuity 172 → 183 checks; the old read fails three of them. Suite 43 passed,
0 failed.

## Unreleased — the docs say what the emitter and retries really do · 2026-09-17

Decided by the owner after the older issues were confirmed against the code. No behaviour changes.

- **The emitter has no time limit, and now says so.** Its header and DESIGN.md §3d promised a hard
  two-second budget; the constant for it (`BUDGET_S`) was declared and never read. It is removed,
  not enforced: enforcing it would let a slow disk cost a finished task its receipt, and a hung
  emitter is already reaped at the task's budget, like a hung worker.
- **Retries go through `smokin reset`, and only through it.** `Plan.state` never returns a
  dispatched task to ready, so Smokin never retries on its own. DESIGN.md §3i and `smokin --help`
  now say so, and say why hand-deleting a task's files is unsupported (a leftover
  `.smokin/emit.lock` makes the next emitter leave without a receipt) and why `attempt` and `seq`
  are always 1.
- DESIGN.md §3i no longer says the reaper measures against the wall clock; it has used the
  monotonic stamp since the clock change.

Suite 43 passed, 0 failed.

## Unreleased — the content gate cannot hang, crash, or be fooled · 2026-09-17

The adversarial review of the content-based completion gate (T16 in the suite-timing plan) upheld
17 of 19 claims and broke dispatch in two ways, both introduced by that change:

- **A FIFO named FINDINGS.md hung `smokin tick`**, and a file larger than memory — or a symlink to
  `/dev/zero` — killed it with `MemoryError`. Dispatch read the path whole with `read_bytes()`.
  A healthy task in the same tick was not dispatched either, and the plan stayed stuck.
- **A malformed `findings_before`** (a number, a list, an upper-case hash, an empty string — nine
  forms tried) was treated as "different", so an untouched FINDINGS.md read as `done`.

Fixed:

- **New `bin/smokin_digest.py`.** `file_sha()` opens with `O_NONBLOCK`, checks with `fstat` that it
  opened a regular file, and hashes in 1 MiB chunks. It returns a `sha256:` hash, None for an
  absent or empty file, or `"unhashable: <why>"` — never a guess, never a hang. Dispatch records the
  result; `_findings_hash` also catches anything unexpected so a dispatch cannot fail on it.
- **The emitter uses the content rule only when `findings_before` is null or a real hash.**
  Anything else falls back to the mtime rule, and `produced_by` names the unusable value.
- **The emitter's artifact hashes go through the same helper**, which also fixes an older hang on a
  FIFO among the artifacts, and FINDINGS.md is now read once per emit instead of twice.

`test-continuity.py`: a FIFO, a link to `/dev/zero`, a directory and an unreadable file at
FINDINGS.md each leave the tick unstalled, dispatch both T1 and a healthy T2, and record
"unhashable"; six unusable `findings_before` values no longer read an untouched file as done; a
FIFO does not hang the emitter. Continuity 143 → 172 checks. Putting the whole-file read back
fails five of them (the FIFO stalls the tick and the healthy task beside it); trusting any
`findings_before` as a hash fails twelve. Suite 43 passed, 0 failed, 100.4s — the new cases run
real ticks.

Still open, and older than any of this (T16): the emitter's 2.0s budget is declared but not
enforced; a leftover `emit.lock` means a retry gets no receipt; `attempt` and `seq` are always 1.

## Unreleased — "produced" is decided by content, not by clock · 2026-09-16

The emitter's completion gate decided a task had produced its FINDINGS.md by comparing the file's
mtime with the dispatch record's `started_ns`. Both are wall-clock readings. On a machine whose
clock is stepped back — measured the same day, about 2.2s every few minutes — work written just
after dispatch had an mtime older than `started_ns` and was recorded as `claim: partial`,
`terminal: no-artefact`. Found by the adversarial review of the monotonic-clock change; it predates
that change.

- **The dispatch record holds `findings_before`**: FINDINGS.md's `sha256:` at dispatch, in the
  receipt's own form, or null when it was absent or empty. It is taken before the worker starts;
  nothing deletes or rewrites the file.
- **The gate:** FINDINGS.md exists, is non-empty, and differs from `findings_before`. A record
  without the key keeps the old mtime rule. Receipts name the rule in `produced_by`.
- **The deliberate cost:** a retry that writes byte-identical findings produced nothing new, and
  reads as `partial`.

`test-continuity.py` gains "fresh work is not made stale by a clock step" — new work after a
backward step, the old-rule control, unchanged and changed retries, an empty file, a malformed
`findings_before`, and real dispatches with and without an existing file. Continuity 133 → 143
checks; the old rule fails four of them, and a dispatch that stops recording the hash fails two.
DESIGN.md §3c and §3e describe the new gate.

## Unreleased — the clock change, finished after review · 2026-09-16

An adversarial review of the monotonic-clock change (T14 in the suite-timing plan) upheld 16 of 18
claims and refuted two. Both were real, and so were three smaller findings. Fixed here:

- **Two harnesses still timed on the wall clock** — `test-wait-race.py` and
  `test-subagent-pin-and-integration.py`. Worse than before: `wait`'s deadline had moved to the
  monotonic clock while test-wait-race still measured it on the wall clock, so a backward step
  during a wait made the measured time come out short and could fail `el >= 1.4`, `el >= 0.9` or
  `el_bug >= 4`. All their timers are now `time.monotonic()`.
- **A hand-edited `started_mono` that is not a finite number** (`"x"`, `true`, `NaN`) raised
  inside `reap()` and aborted the pass for every task, or reaped wrongly. It now falls back to the
  wall clock and says why — the module's own promise was never to be a new failure.
- **STATUS.json's `elapsed_s` had no check**; putting it back on the wall clock passed everything.
  It now does, and each row names its clock in `elapsed_clock`.
- DESIGN.md's receipt example shows the `clock` key.

Continuity 123 → 133 checks; undoing the STATUS and tampered-start fixes fails five of them. Suite
43 passed, 0 failed.

**Refuted and not fixed here, because it predates the change and needs a design decision:** the
emitter decides a task produced its FINDINGS.md by comparing the file's modified time with the
dispatch record's `started_ns` (`bin/smokin-emit`, the completion gate). Both are wall-clock times,
so a backward step soon after dispatch makes a freshly written file look stale — `claim: partial`,
`terminal: no-artefact`. Receipts' `started`/`ended` stay wall-clock too, so "ended before started"
can still appear; only `wall_s` is now safe.

## Unreleased — three calibration sections poll every 0.1s · 2026-09-16

`tests/run-tests.sh` §1 (happy path), §3 (idempotency) and §5 (emitter mutex) ran `smokin run`
with `--interval 1`. The wait ends when a file moves, and since the `since` fix it wakes for a
result that lands mid-tick, so a one-second poll only added latency. Now `--interval 0.1`; nothing
else changed, no sleep included. Suite 96.6s → 91.4s (monotonic, one run each — same-commit runs
earlier varied by about 3s), 43 passed, 0 failed.

## Unreleased — a stepped wall clock no longer moves a reap · 2026-09-16

Every elapsed-time decision Smokin made subtracted two `time.time()` readings: the reap budget,
a receipt's `wall_s`, STATUS.json's `elapsed_s`, and `wait`'s deadline. The wall clock is not a
stopwatch. On the WSL machine this was found on it is stepped back about 2.2 seconds every few
minutes (`systemd-journald: Time jumped backwards`; `timesyncd` reports an offset of −2.2s against a
Windows host clock that is not synced), and a step inside a budget moves the reap — backwards and
a dead worker is reaped late, forwards and a live one is reaped early.

**It was hiding in plain sight.** Two intermittent suite failures that day were this, not the
`since` fix they were first suspected of: a reaping tick saw under 3s pass across a step and did
not reap, and `test-continuity`'s `held` timer came up one step short. One receipt came out with
`ended` before `started` and `wall_s: -1.0`. Found by an adversarial review that ran a clock
monitor beside its measurements.

- **`bin/smokin_clock.py`** stamps each dispatch record with a monotonic start
  (`CLOCK_BOOTTIME`, which counts suspend like the budget always meant; plain monotonic where
  that clock does not exist) and the boot it was taken in. `elapsed()` measures from it, and falls
  back to the old wall-clock difference — saying so — when the record has no stamp, comes from
  another boot, used another clock, or gives a negative difference. Falling back is the old
  behaviour, never a new failure. `started_epoch` and the ISO times stay, for people.
- **Reaped and emitted receipts carry `clock`**, naming what measured their `wall_s`.
- `wait`'s deadline and the emitter's own `emit_ms` use `time.monotonic()`.
- Not changed: `started_ns`, which orders records rather than timing them.

`test-continuity.py` gains a section, "a wall-clock step does not move a reap": forward and
backward steps, a record from another boot, a negative difference, the emitter, and a real
dispatch carrying the stamp — each with a control decided the old way. Its four timers moved to
`time.monotonic()`. Continuity 108 → 123 checks; with the reap put back on the wall clock, six of
them fail. Suite: 43 passed, 0 failed.

## Unreleased — a result that lands mid-tick wakes the loop · 2026-09-16

`smokin run` could sit out its whole wait ceiling — 30 seconds — for a result that was already on
disk. After each tick the loop waits for the plan to move, and the wait read its baseline when it
STARTED, which is after the tick. A worker that finished while the tick was still running had its
receipt inside that baseline, so nothing differed afterwards and the wait ran to its cap. It never
hung, because the wait is capped; every occurrence was the next task starting up to 30s late.

**Found by timing the suite, not by a user.** `tests/test-reuse.py` ran in 12.5s most times and
~40s on 3 of 14. An instrumented copy logged every wait: 1 in 105 timed out at 30.1s with an
unreaped `RECEIPT.json` already present when it began — the thing it was waiting for had already
happened. Four other waits started in the same state and woke only because some other file moved.

**The fix is a second baseline, taken before the tick.** `plan_pulse(external_only=True)` reads
only what arrives from outside the tick — receipts, spooled claims, questions, answers, a halt —
and `run` takes it before each pass and hands it to `wait` as `since`. Anything outside the tick
that moved since then wakes the wait at once. The old comparison stays, so a person editing a
`TASK.md` mid-wait still wakes it. The worst case is one extra tick, which is idempotent.

**The obvious fix was rejected as unsafe:** "skip the wait if an unreaped receipt exists". The tick
only takes a verdict for a task it claimed or reaped in that pass and never re-judges a task that
already has one, so a retry's fresh receipt would read as unreaped on every pass and the loop
would spin through `--max-ticks` instead of waiting.

New harness `tests/test-wait-race.py`, 19 checks. The race is CAUSED, not waited for: the worker
only sleeps, and a tick wrapper writes the result at the end of the first pass. The real `run`
then finishes well inside its ceiling, and the identical run with `since` removed at its one seam
sits the ceiling out — the defect, reproduced on demand. Plus the external pulse in both
directions, a person's edit still waking the wait, and `since` with nothing new still waiting.

**And then the suite got faster.** With the race closed, `test-reuse.py` and `test-memory.py` poll
at `--interval 0.1` instead of 1: 21.3s → 12.4s (15 runs, no outliers) and 21.2s → 4.1s. Before
the fix the same change made `test-reuse.py` erratic — 12.5s usually, ~40s on 3 runs of 14 —
because a faster loop hit the race more often. Suite: 117s → **91s**, 43 passed, 0 failed, with one more harness than before.

## Unreleased — the instruction reaches the pane · 2026-09-15

A pane-dispatched task started its agent with **no instruction at all**. Every task gets a
dispatch line — `read tasks/<ID>/TASK.md and follow it` — and the pane path only delivers it when
the runtime's `pane` template contains `{LINE}`, which `launch()` substitutes. Not one shipped row
did. The line was built and thrown away, the agent sat at an empty prompt, and the task was reaped
at its full budget with claim `partial` and nothing to show.

**Measured before it was changed**, one fixture and one variable, the plan directory and run id
held constant:

```
pane: "bash demo-agent.sh"           -> bash smokin-run T1 -- bash demo-agent.sh
pane: "bash demo-agent.sh {LINE}"    -> bash smokin-run T1 -- bash demo-agent.sh 'read tasks/T1/TASK.md and follow it'
```

and the consequence, not just the string: the first task ended `terminal: "reaped"`,
`claim: "partial"`, `artifacts: {}`, after 60.4s of a 60s budget.

**Not a regression.** The row has read `"pane": "claude"` since `f65386c` (2026-08-05), the
commit that first shipped the runtimes table; the `{MODEL_FLAG}` and `{EFFORT_FLAG}` added on
2026-09-11 went into a string that already had no
`{LINE}`. This is a capability nobody had exercised, which is why nothing caught it — every
fixture in `tests/` declares `{LINE}` in its own `pane` row, so the one existing assertion about a
pane command (`test-memory.py`, "the pane command quotes the dispatch line") proves QUOTING and
never DELIVERY.

**It was already on the record, misread.** `EXPERIMENTS.md` Q1 dispatched a codewhale pane with no
line and reported the TUI alive at `❯ Write a task or use /.` — with "receipt while TUI alive:
False" annotated *correct, it has not finished*. Q1's conclusion is right and stands: the wrapper
emits. What nobody asked was why the agent never did any work. The experiment is left exactly as
written; this is the reading it did not get.

**The fix is per-vendor, because the vendors disagree.** Read from each `--help` on this machine:

| row | positional | `{LINE}` |
|---|---|---|
| `claude` | `claude [options] [command] [prompt]`, interactive by default | **added** |
| `codewhale` | `codewhale [OPTIONS] [PROMPT]` | **added** |
| `opencode` | the pane row is the TUI, whose positional is `[project]` — a PATH | declined |
| `aider` | positionals are FILES to add to the chat | declined |
| `codex` | not installed; nothing here has measured it | declined |

Adding `{LINE}` uniformly would have produced two launch strings that run and are wrong, which is
worse than one that fails loudly. The three declining rows say why in their own `note`, because an
absence with no reason beside it is indistinguishable from the defect.

- **`smokin doctor` reports `pane_drops_dispatch_line`** for any pane row without the placeholder,
  and prints it. It is the sibling of `swallows_dispatch_line`, which has protected the same
  invariant on the headless path since it shipped: the instruction must reach the worker.
- **`--fix` will not repair it**, and the refusal is in `doctor_fix`'s own list. Whether a runtime
  takes a positional prompt is a fact about the vendor, not about this file.
- **Decided by the user, 2026-09-15:** seed every pane identically. Clauses 1-3 route to a pane
  because a person is there to watch or interrupt — not because the agent should wait to be told
  what to do.

New harness `tests/test-pane-dispatch-line.py` — 19 checks: the mutation, the silent control that
differs from it by the instruction and nothing else, doctor in both directions, the shipped table
read at run time rather than restated, and the terminal state an agent that was told nothing
actually reaches.

It runs with `--max-wait 1`, and that flag is worth 113 seconds. After each tick `run` waits for a
file to move, capped at `MAX_WAIT_S` (30s). The harness's stub herdr RECORDS the dispatch and
never executes it — deliberately, since a real pane with no instruction sits there rather than
exiting — so in that fixture nothing ever moves and every iteration burns the whole ceiling; four
pane tasks serialised by `PANE_CEILING`=1 cost 4 x 30s. Measured 120.8s at the default against
8.5s capped, with T1's receipt identical either way. Inproc fillers were measured too and are
worth nothing once the wait is capped (8.2s vs 8.3s), so the fixture keeps its four pane tasks.

## Unreleased — the worker runs at its declared effort · 2026-09-11

Grillin requires every agent task to declare an **Effort:** of `high` or above — the misses that
cost most in its history were on work priced as routine — and nothing passed it to the worker. The
floor was a declaration nothing applied: the same shape as the model, one field over.

- **`effort_flag`** (`--effort {EFFORT}` for claude) is appended to `headless` before the dispatch
  line, and `{EFFORT_FLAG}` in `pane` expands to it. `claude --help` on 2.1.263 lists
  `--effort <level> (low, medium, high, xhigh, max)` — all five, so a declared `max` reaches the
  worker. Anything else is refused, not passed.
- **Not on Haiku.** The API rejects the parameter for Haiku 4.5 and the CLI drops it for models
  without effort support, so passing one would be harmless at runtime and false on paper: the
  record would claim an effort that was never applied. The dispatch record's new `worker_effort`
  says it was withheld and why. Grillin already refuses an Effort on a Haiku task; this is the
  half for a plan that reaches the runner without passing the gate.
- **From the task's Effort only, not the persona file.** The model reads the persona file first
  because it was asked for and Grillin checks the two agree. A second place to declare effort
  would need its own agreement check, and a declaration nothing checks is what this closes.
- `doctor` counts a claude row without `effort_flag` as incomplete; `--fix` copies it.

Pin, merge & debrief harness 43 → 53 checks.

The one suite failure seen on the way — "tick 2 takes the one that was held" — was a race in
`test-agent-serialisation.py`, not in the tool: it assumed a detached `true` runtime had
finished before tick 2 and never waited. It now waits for the first task's `RECEIPT.json`.


## Unreleased — the worker runs on its persona's model · 2026-09-11

Decided by the user the same day as the pin: the persona's model governs the worker, not only
its helpers. `{MODEL}` used to be substituted in `judge` alone, and the runtimes table recorded
every worker's pairing as "REQUESTED and not applied" — honest, and once subagents were pinned
it meant a Haiku persona was Opus doing the work with Haiku helpers.

- **`model_flag`** in a runtimes row (`"--model {MODEL}"` for claude) is appended to `headless`
  before the dispatch line, and `{MODEL_FLAG}` in `pane` expands to it. The model is resolved
  once — persona file `model:`, else the task's **Model:** — and the same value launches the
  worker and pins its subagents, so the two cannot disagree. No model means no flag, never an
  empty `--model`; a non-identifier is not passed; a row with no `model_flag` passes nothing, and
  the dispatch record's new `worker_model` says which of those happened.
- `doctor` counts a claude row without `model_flag` as incomplete, and `--fix` copies it.
- **`doctor --fix` no longer clobbers.** It assigned `env` unconditionally, so a row with
  customised caps that was only missing the pin key would have had its caps replaced with the
  shipped ones. Each key is now copied only when it is missing.
- **The debrief hook, installed on the machine it was written on, would have done nothing.**
  `smokin` was not on PATH, so the hook found no `smokin-debrief` and exited 0 — silently.
  `SMOKIN_DEBRIEF_BIN` now names it and wins. And since it is installed globally and Stop fires
  at every turn-end in every session, a Stop outside a Smokin dispatch is dropped in the shell
  before anything is spawned.

`tests/test-subagent-pin-and-integration.py` 34 → 43 checks; 41 passed.


## Unreleased — the pin, the merge, the debrief · 2026-09-11

**A correction first, because it matters most.** The 2026-09-07 entry below says the shipped
`claude` row pins subagents to `claude-sonnet-5` via `CLAUDE_CODE_SUBAGENT_MODEL_FORCE`. It did
not. Read out of the installed bundle, FORCE is only ever tested for being *set* — it removes the
Agent tool's `model` parameter — and the model name comes from `CLAUDE_CODE_SUBAGENT_MODEL`, which
the row never set. For four days every worker's subagents inherited their parent's model while
the row said Sonnet. The test asserted the string reached the child environment, which proves
delivery and nothing about effect. That entry stays as written; this is the record of it being
wrong.

### The subagent model is pinned per task, from the persona

FORCE is now `1`, the switch it is. The row names the variable that carries a model —
`subagent_model_env`, still the only place a vendor's variable is named — and Smokin fills it
per dispatch: the persona file's `model:` first, the task's **Model:** second. A Haiku persona's
helpers run on Haiku and an Opus persona's on Opus, and neither can ask for another; escalating
is a change to the contract, where it is visible. The dispatch record says what was pinned and
from where. A value that is not a model identifier is refused rather than exported, and a row
with no pin key pins nothing and says so. `doctor` treats a cappable row without the key as
uncapped; `--fix` copies both.

### "Every task verified" is not "complete" while a branch is unmerged

`tick` and `status` both return `5` — at rest, waiting on a person — when every task has
verified but a declared **Branch:** has no `**Kind:** integration` task downstream. Every contract
says "Do NOT merge", so in that state all of the work is still on branches, and "complete" is
what an operator reads as "it landed". Decided from TASK.md fields alone, no git call. A merge
done by hand is recorded as a person-owned integration task, because the plan cannot see a merge
nobody told it about. Grillin's `check_integration` is the gate's half; this is for the plan
that arrives without passing through it.

### Every finished agent is debriefed

Asked for directly. `bin/smokin-debrief` and `templates/debrief-on-subagent-stop.sh`: every
subagent and fan-out agent that finishes is summarised by `claude-haiku-4-5` into four sections
— **Key points of success** · **Unfinished business, marked defects or failures** · **Important
notes** · **Full chat workflow flaws** — in the task's `debriefs/` folder, or beside the
transcript when there is no task. Wired to SubagentStop always, and to Stop only inside a Smokin
dispatch — never the user's own session.

- **Never blocks.** The hook reads its payload, starts the debrief detached, and exits: measured
  under 2 s while a 4 s summariser ran.
- **Never recurses.** The summariser runs with `SMOKIN_DEBRIEF_ACTIVE` set, and both the hook and
  the script check it first.
- **Never fails silently.** A summariser error still writes the file, saying why.
- **A note, not a verdict** — SUSPECTED, grading nothing. `doctor` warns when no settings file
  wires the hook, because a prerequisite nothing reports is a preference.

The first live run debriefed the research agent that started this change — a 1.6 MB transcript,
27 s on Haiku — and found the same two gaps in that run that were found by hand. It also marked
"did not spot-check its own report" as a workflow flaw, which is the self-verification Claude 5
retires; the prompt now says declining to re-check finished work is not a flaw, while acting on
something never checked still is.

41 passed in the harness, up from 40. `tests/test-subagent-pin-and-integration.py`, 34 checks.


## Unreleased — `doctor --fix` · 2026-09-08

**One repair, and the refusals are the design.** `--fix` was carried for a while as
a general repair for whatever doctor reports. Almost nothing doctor reports is
repairable by editing a file: a declared runtime that is not installed needs a
binary (a `--fix` that shelled out to a package manager would be the most dangerous
line in this repository), a launch string ending in a variadic flag needs to know
what the author meant to put last, and the filesystem and herdr lines are facts
about the host. All three are refused in `doctor_fix`'s docstring so the question
is closed rather than re-asked.

What it does fix is a gap **this repository created yesterday**. `load_runtimes`
takes the first candidate file that exists and does not merge, so a plan shipping
its own `.smokin/runtimes.json` gets nothing from the shipped table — including the
`env` block — and silently runs on Claude Code's own defaults of 20 concurrent
subagents at spawn depth 3. A plan with no runtimes.json of its own was never
affected: it falls through to the template and gets the caps for free.

- `doctor` warns on any cappable row with no `env`, naming the real defaults and
  the no-merge rule that caused it. Detection reads the launch string, not the row
  name, so a claude row called `impl` is not uncapped by accident.
- `--fix` copies the block from the shipped table **read at run time**, so it
  cannot drift from what a fresh plan would inherit. Backs up to
  `runtimes.json.bak`, reports what it changed, and goes in the ledger.
- Idempotent, refuses a lone task, and leaves a runtime this tool has no opinion
  about entirely alone rather than inventing caps for it.

`tests/test-doctor-fix.py`, 26 checks. The four values are read from the template
rather than restated, because a test that hardcoded them would pass on the day
somebody changed it and be wrong about what a fresh plan inherits.


## Unreleased — Claude 5 · 2026-09-07

Two mechanisms, added together because they answer the same question from opposite ends: **what
does a worker get, beyond the words in its task file?** 39 checks in the harness, up from 38.

**Nothing about verification changed, and that is the entry.** Anthropic's guidance for this model
generation says to strip explicit verification instructions out of prompts because Opus 5 already
verifies its own work. That guidance is about prompts; a verdict is `subprocess.run` executing a
done-command and reading an exit code. It costs zero prompt tokens and produces the same answer
whether the worker is diligent, tired, lying or dead. The reading to be careful of is the
opposite one: **a model that verifies its own work unprompted produces more confident receipts,
not fewer.** A receipt has never been worth more than the mechanism that checks it, and it is
worth slightly less now. Written up under README § "Receipt vs verdict".

### The calibration file reaches the worktree

Grillin authors `tasks/<ID>/CLAUDE.md` — how to behave, as opposed to TASK.md's what to do. It is
authored in the task folder where the gate can see it and **read** from the worktree, which is a
different directory. Only a dispatch knows both paths. `place_calibration` copies it, and:

- **It refuses to clobber.** A worktree is a checkout of a real repository which may have its own
  `CLAUDE.md`. Overwriting it would be invisible — same name, same place, different instructions
  — so a destination without this tool's marker is left alone and the refusal goes on the record.
- **It overwrites its own marked copy without asking**, because a persona's worktree persists
  across that persona's tasks and stale calibration is worse than none: specific, plausible, wrong.
- Skipped on a dry run, for the same reason `MEMORY.md` is.

### A runtimes row may carry `env`

The only place in this tool that names a vendor's environment variables — same rule as the launch
strings: a runtime is a row, not a code path. It exists because `Do NOT spawn sub-agents` sat in
Grillin's task template as a line nothing could check, and the shipped defaults it was up against
are higher than anyone expects: read out of the installed bundle (2.1.263),
`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` falls back to **20** and
`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` to **3**.

The shipped `claude` row sets concurrency 2, depth 1, six per session, and pins subagents to
`claude-sonnet-5` via `CLAUDE_CODE_SUBAGENT_MODEL_FORCE`. Those four numbers are a **judgment,
not a measurement**, and the row says so; depth 1 is the load-bearing one, because it lets a task
fan out once and stops the fan-out from fanning out.

> **A dispatch inherits the operator's environment.** `env = dict(os.environ, ...)`, so a worker
> receives whatever the shell that ran `smokin tick` was carrying, and the same plan run from two
> different shells is two different plans. The row is an **override**, not a set-from-nothing.
> This was found by the test written to prove the opposite — the session running it had
> `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=2` exported — and it is now asserted in both directions.

Keys are validated against `^[A-Z][A-Z0-9_]*$`, values shell-quoted where the pane path builds a
command, and a key that fails is dropped and **named** on the dispatch record. The record
publishes key names only: a value can be a token, and a dispatch record is readable by anyone who
can read the plan.

---

## The policy, before the entries

**Do not update Smokin while a plan is running.**

A running plan has state on disk that the binary you are replacing wrote: receipts,
verdicts, dispatch records, invariant baselines, the standing rulings. Swapping the
tool underneath a tick is the one upgrade that can lose work, and nothing in the design
protects you from it — the whole point is that state survives the *process*, not that it
survives a change of schema.

```bash
smokin status <plan>     # 1 = work in flight. Anything else is a plan at rest.
git pull                 # then update
```

Exit **`1` is the only one that means do not update** — something is running right now. Wait
for it, or `smokin reap <plan>` first and let the reaper close the dispatches out properly.
Every other code is a plan at rest and safe to upgrade on, including `2`, which means you
pointed it at something that is not a plan. The command prints which in words, so you do not
have to hold the ladder in your head — and the codes themselves live in **one table**, in
README under *What `smokin status` returns*, not in this file. This policy used to keep its own
list beside that one; two lists of the same ladder is how a ladder goes wrong in one place only.

`_RULINGS.toml` and `_INVARIANTS.toml` are read at every tick. If a version changes what
they accept, an in-flight plan halts loudly rather than running on a half-understood
config — which is the designed behaviour, and still not a thing you want mid-job.

---


## v1.3.1 — 2026-08-23

**The receipt now honours a worker's declared block.** `smokin-emit` set `claim = "blocked"` only
when `QUESTIONS.md` was present. A worker that wrote `**Status:** BLOCKED` in its own TASK.md and
stopped was recorded as `partial` — retryable — and the task was quietly handed to the next runtime.

### `**Status:** BLOCKED` was written by workers and read by nothing

There are two honest ways for a worker to stop: it writes `QUESTIONS.md` (a decision it may not make),
or it sets `**Status:** BLOCKED` in its TASK.md. `emit` read only the first. The second reached the gate
as `partial`, so the frontier treated a declared block as unfinished work and dispatched it onward — which
made writing `QUESTIONS.md` the *only* lever that actually parked a task. A signal you have to bypass the
declared one to send is a gap, and it was found by a worker taking the declared path and being ignored.

`emit` now reads the Status field, and a declared `BLOCKED` flips the claim exactly as an open
`QUESTIONS.md` does. A self-declared block only ever *downgrades* a claim — it can never manufacture a
`done` the gate did not witness — so honouring it adds no way to fake success. Dispatch resets Status to
`IN PROGRESS` before the worker runs, so a stale `BLOCKED` from a prior verdict cannot leak into a fresh
receipt.

## v1.3.0 — 2026-08-21

**`smokin status` now returns a meaningful exit code.** It always returned 0. A script written
as `smokin status <plan> && ...` will now branch differently — which is the point, and why this
is a minor bump rather than a patch.

### `smokin status` never answered the question its own policy asks

The update policy at the top of this file has always said *"exit 1 means work is in flight"* —
the check that exists to stop the one upgrade that can lose work, swapping the binary under a
running tick. **`status` returned 0 unconditionally.** Anyone who followed the instruction got
a green light over a live fleet.

Found by following it, on a box with six real plans on it, while upgrading that box.

`status` now returns the same ladder `tick` does, read from the same `STATUS.json` so the two
cannot disagree: `0` complete · `1` in flight · `3` idle · `4` halted · `5` waiting on a
person. It still starts nothing and asks nobody, and it prints "IN FLIGHT — do not update" or
"at rest — safe to update" in words.

**A first draft returned `1` for ready-but-not-started**, which is the same false alarm in the
other direction — it would have refused a safe upgrade on four of the six plans that found the
original bug. Ready-but-unstarted is a plan at rest.

`present` is unchanged and still exits 0: it is a renderer, not a question.

## v1.2.0 — 2026-08-20

**The default behaviour of `smokin run` changed.** It no longer exits when a person is
needed; it holds and resumes by itself. If you drive it from cron or CI, add `--no-wait` to
get the old exit-5 behaviour back — otherwise it will wait for an answer that is not coming.

### The loop does not end because a person is needed

A person is not a worker with a task — they are the answer to a question the plan could not
settle. Exiting on one made the operator the scheduler: notice, act, remember to re-run.

`QUESTIONS.md` → `ANSWER.md`. The answer file existing is the entire signal, so there is nothing
to parse, no marker to remember, and the question survives verbatim beside its answer. An open
question parks its own branch and nothing else; `smokin run` holds and resumes by itself.

It says it is holding **once**. An earlier revision re-ticked on every wait timeout and
reprinted the banner every few seconds for as long as somebody was away — nothing is in flight
in that state, so there is no worker to reap and nothing a bare tick would learn.

`--no-wait` restores the exit for cron and CI. Two existing checks asserted the old contract and
were updated rather than deleted, so the trade is visible in the test file.

## v1.1.0 — 2026-08-20

**One new exit code, and it is not an error.** `smokin run` now exits **5** when a task is
owned by a person and everything a runtime could take has been taken. A caller that treats
any non-zero as failure will read it as one; nothing is wrong, and the plan is waiting for
you. `0` complete · `3` stuck · `4` halted · `5` waiting on a person.

**A task a person owns is no longer dispatched to a model at all** — Grillin's
`is_human_owned` decides that, copied character for character and contract-tested against the
live file.

New subcommand: `smokin wait [--task T]`. Also: `smokin tick --close <plan>` works for the
first time (it exited 2 without ticking in v1.0.0), and `smokin run` no longer loops on a
halt.

### Running to a stop — 2026-08-20

**The evidence was two case studies of a real repository** — five plans, 38 tasks, grillin
installed as a `pre-commit` hook. They used `smokin verify` and never once ran the dispatch
half, while the gate's own PASS text advertises it: *"`smokin tick` enforces it where it
can."* Asking why found two defects and a shipped CLI bug.

- **A task a person owns was dispatched to a model.** `route()` had no human clause, so a
  task whose `**Owner:**` is a person went to a runtime like every other. Grillin has decided
  who counts as a person since v1.0.0 and Smokin never asked. Now it does, using Grillin's
  `is_human_owned` **character for character** — patterns and behaviour both asserted against
  the live file, because `RE_READER` diverged in exactly this way and an adversary found it,
  not a test. `**Workers:** human` in PLAN.md widens it to a plan of people with job titles.
- **Such a task is PARKED, not blocking.** The BPMN reading: a token on a user task blocks its
  own branch, not the process. The tick carries on with every other ready task; the plan comes
  to rest only when the only work left is somebody's. Status is deliberately untouched — a
  tick noticing you is not you starting. New exit code **5, waiting on a person**, distinct
  from `3` stuck because nothing is wrong and the operator's next move is different.
- **`smokin run` looped on a halt.** It stopped on `0` and `3` and slept on everything else,
  so a tier-1 invariant breach — the tick refusing to add work on top of a broken machine —
  was re-asked every three seconds up to 200 times. Mutation-proven: reverting the loop
  re-ticks a halted plan 5 of 5 times.
- **`smokin tick --close <plan>` did not work, and never had.** `parse_args` takes positionals
  in contiguous chunks, so the path arrived after a flag as an *unrecognized argument* and the
  command exited 2 without ticking. Every usage line in the file that shows a flag puts it
  before the plan. Now `parse_intermixed_args`. Present since v1.0.0.
- **`smokin wait [--task T]`** — the curator's primitive, which operators were writing per
  site as a `wait-for-agent.sh` and backgrounding one shell per agent. Waiting on a worker is
  *execution*, so under the boundary rule it is Smokin's to answer and Grillin's only to point
  at. It blocks until the task settles and returns on the **event**, not the clock; `5` at
  once for a person's task, `4` if the plan halts under it, `3` on timeout. `run` now watches
  the plan through the same primitive instead of a blind sleep — **capped**, because a worker
  that dies without emitting moves no file, and the tick that reaps it on budget must still
  happen. That cap is a regression check: an uncapped wait turned `run` into a hang for one
  revision during this work.

`bash tests/run-tests.sh` — 35 checks (was 34); `tests/test-continuity.py` adds 77.

**Token capture at dispatch.** The receipt gains an optional `usage` key carrying what the
runtime itself reported: tokens always, cost only from a runtime that reports one.

*The incident.* An operator watched six agents sit idle, each holding exactly the context the
next task needed, and opened a seventh pane. The ledger could already answer how long that
took, how many retries it cost and how often a first pass survived its gate; it could not
answer what it **spent**, so "does reusing an agent's context save anything" had no
measurement behind it.

- Three rows in `templates/runtimes.json` gained an output flag and a descriptor, each verified
  by a real invocation recorded in its `verified` field: `claude -p … --output-format json`,
  `codewhale exec --auto --output-format stream-json`, `opencode run --format json`. **`codex`
  and `aider` were deliberately not touched** — codex is not installed and aider is untested,
  and declaring a shape for either would assert something nobody ran.
- The shapes are **data, not code**. `result_from` and `usage` are `{select, match, map}`
  descriptors in the capability table, so the tick still has no branch on any vendor. One
  scanner reads all three, and a parser with an `if runtime == "codewhale"` in it would have
  forfeited the design claim for one number.
- **A number the runtime did not report is absent — never `null`, never `0`.** Codewhale
  reports tokens and no cost anywhere, and the only way to fill a `cost_usd` column for it
  would be a price table this repository invents.
- **Panes capture nothing, and say so.** A pane receipt carries
  `usage: {"available": false, "reason": "pane-not-instrumented"}` rather than omitting the
  key, so a reader can tell *this runtime said nothing* from *this path cannot see it*. The
  numbers are on disk in `~/.claude/projects` and `~/.local/share/opencode`, and reading them
  is barred by the ruling `smokin-run` already carries: a pointer to `~/.claude` is not
  reconstructable from the repository (principle 14). DESIGN §10 Q6.

**Fixed, in the same change, because the flags above would have caused it.** Two places fell
back to the last twenty transcript lines when no `result` was supplied — `smokin-emit` and the
reaper in `smokin`. The moment claude gained `--output-format json` those twenty lines were the
JSON envelope, and the receipt's most-read field would have started carrying a machine blob
where prose used to be. Both now lift the declared field first and fall back to the tail
unchanged. **A runtime that declares no envelope produces a byte-identical receipt**, which is
the silent control for the whole change.

**Also fixed:** the reader now **scans** the transcript instead of slicing its tail.
`smokin-run` runs two racing `tee` processes and stdout and stderr are confirmed to interleave
out of order, so neither end of the file is a safe place to look.

**Pane reuse, default-deny, and the persona that decides it.** The other half of the same
incident. Token capture said what a dispatch **spent**; this is what stops the spending. Before
this, `launch()` called `herdr pane split` unconditionally, so every pane task got a new pane
whether or not an agent holding exactly the right context was sitting there — which is precisely
the behaviour the operator was complaining about.

- **`**Agent:**` is now read.** It is the persona, and `grep RE_AGENT` returned nothing before
  this change; a persona is a label, not an addressable worker, and a pane id is what turns it
  into one. It **defaults to absent** — 9 of the 20 `TASK.md` shipped across both repositories
  declare it, and the largest fixture declares it on none of its eight tasks — so every
  mechanism downstream degrades to doing nothing, with one ledger line saying so. A reuse
  mechanism whose declines are silent is indistinguishable from one that was never built.
- **The adversarial pass is FORBIDDEN reuse, and this is an enforced rule rather than a
  preference.** Grillin's gate already fails an adversarial task that does not declare
  `**Context:** fresh — not a subagent of the orchestrator, not a continued session`, and a
  reused agent **is** a continued session. Reusing there would have made Smokin the thing that
  quietly breaks the plan's highest-yield check while the task still carried the declaration
  saying it did not. The **health** reader is the opposite case and is PREFERRED: Grillin calls
  its contamination "required, not disqualifying". Everything else is permitted.
- **Reuse punches a hole in containment, and the hole is written down** — DESIGN §2f, the tick's
  own output, and `PROGRESS.md`. A wrong belief formed in task A now survives into task B, and
  task B's own done-command cannot see it.
- **One question of the filesystem, one attempt at the world.** The candidate must have left a
  `RECEIPT.json`; nothing asks whether a pane is *alive*, because `herdr agent list` reported two
  bare login shells as idle agents on this machine. Then `herdr pane run` is simply sent, and a
  non-zero return falls back to a fresh split — CONFIRMED, `herdr pane run w99:p99` exits 1 with
  `pane_not_found`. An attempt's result is a fact; a lifecycle label is an opinion.
- **Measured as panes opened per run**, on `STATUS.json` and in `PROGRESS.md`. Not tokens: token
  capture only sees the headless path and reuse only happens in panes, and closing that gap would
  mean reading the vendor state directories principle 14 bars. A count of dispatch records needs
  no vendor parsing and is the direct measurement of the incident, which was a pane being opened.
- **No new store**, no daemon, no pooling, no idle timeout, no cross-run reuse. The dispatch
  records already survived completion; this only reads them, and `smokin reset` still clears them.

**Also fixed:** `smokin verify` and `smokin tick` treated **any** `**Reader:**` declaration as
adversarial, so the health reader — whose contamination is required — was being told its
independence was unverified. The two roles have opposite contamination rules and one sentence
cannot be true of both.

**Retracted:** DESIGN §7 non-negotiable 6 claimed `**Agent:**` "is unique across the plan". It was
never implemented in Grillin and Grillin's own shipped example contradicts it — `minimal-passing-plan`
declares `implementer` on two tasks. Uniqueness would also make reuse impossible by construction.

`bash tests/run-tests.sh` — 34 checks. `tests/test-usage.py` adds 74 and `tests/test-reuse.py`
adds 96, each mutation-proven separately: fifteen mutations of the parse, the role table, the
history lookup, the census, the fallback and the ledger, every one failing only its own checks.
Every fixture uses Grillin's real field register — `**Agent:**` sharing a line with `**Model:**`
and `**Effort:**` — because a fixture that put the field on its own line would prove the parse
against a plan nobody writes. Two of the loud checks were found to be passing for the wrong
reason by the mutation run, and were rewritten.

**Agent memory — an observation, the command that produced it, and nothing else.** The same
incident read a third time. Token capture said what a dispatch spent. Pane reuse keeps a context
alive across a task boundary — but only while the pane exists, only inside one run, and never on
the headless path, where a fresh subprocess per task is where `inproc`'s containment comes from.
So the observation the sixth agent had already paid for still died with its process everywhere
reuse could not reach.

- **The guard is the feature.** Every entry carries the task it came from, the observation, and
  **the command that produced it**. `"be careful with async"` carries none of those and is refused
  at write time, with a non-zero exit and nothing appended — not stored-and-flagged, because a
  flagged entry is still an entry and still gets recalled. The silent control is the **same
  sentence** with a task, an observation and a command attached: accepted, because a reader can now
  go and find out whether it is true. The guard is structural, not semantic — nothing here grades
  prose, and a mechanism that pretended to would be the unearned assertion this project refuses.
- **The guard does not weaken for a `fact`.** A fact with no command behind it is the same defect
  wearing a more confident word, and the tick is refused by its own guard when a task has no
  `## Done means` to cite.
- **The tick writes one thing automatically: a REFUTED gate.** A gate that passed teaches the next
  occupant nothing two other files do not already say. Nothing harvests sentences out of
  `FINDINGS.md`. The obvious second source — the rulings layer — is **deliberately not wired**,
  because a judgement has a `because` and no command, so it is refused by this same guard. That is
  the guard being right, not inconvenient.
- **Recall is SUSPECTED, bounded, exact and scoped to the run.** `tasks/<ID>/MEMORY.md` says in its
  first paragraph that the running system outranks it and that nothing auto-applies. At most five
  entries, exact match on the persona name — no similarity, no widening — and only from the current
  run, because the world moves between runs and `_INVARIANTS.toml` already confesses that shape.
  **Every recall is in the ledger, including every declined one**: this is the one mechanism that
  can hand a worker a wrong belief *from the orchestrator itself*, and the worker's own gate cannot
  see it.
- **Five personas is a REPORT.** The same observation from five different personas is announced as
  a skill candidate and **no skill is written** — asserted by counting the files the run created,
  not by reading the sentence that says so.
- **It degrades to nothing, measured exactly.** A plan whose gates all pass writes no store, no
  `MEMORY.md`, no `PROGRESS.md` section; a plan declaring no `**Agent:**` writes nothing and says
  why. In both cases **the dispatch line is byte-identical** to the one this tool sent before the
  feature existed — a comparison of the bytes the worker received, not a claim about intent.
- **`smokin verify` writes no memory**, for the same reason it does not touch `TASK.md`. It is the
  door people adopt first *because* it is read-only.
- **`smokin reset` keeps the entries and drops the recalls**, the same trade that retires rulings
  rather than deleting them. Nothing leaks forward: recall filters on the run id and reset takes
  the run id away.

**Amended:** DESIGN §4a said the dispatch line names the task path "and nothing else". It now names
paths inside the task's **own folder** and nothing else, and only gains the second one when there is
something to recall.

**Also fixed, and it is the harness lying about itself.** `run-tests.sh` counted its
sub-harnesses' checks with `grep -c PASS`, which also matches a check whose *label* contains the
word — `...and the summary AGREES with the verdict`, and the verdict lines. Three sections were
reporting one more check than they ran. The counts above and in `CONTRIBUTING.md` are the
corrected ones, so earlier entries citing 75 spend checks and 79 ruling checks were each one
high. A calibration harness that overstates its own count is the same defect as prose that
overstates, in the one file whose whole job is to be trusted about numbers.

`bash tests/run-tests.sh` — **34 checks**, up from the 31 v1.0.0 shipped, and the last of them is
this. `tests/test-usage.py` adds 95, `tests/test-reuse.py` adds 117 and `tests/test-memory.py`
adds 143, each mutation-proven separately: fourteen mutations of the guard, the recall, the
render, the census, the reset and the ledger, every one failing only its own checks. One of them
**survived** the first version of the harness — a fuzzy persona match, because the fixture's
near-miss name was `implementor` and `"implementer"` is not a substring of it either. The fixture
is now `implementer-2` and the mutant dies. That check had been passing for the wrong reason.

---

### The adversarial pass — 2026-08-19

The build phase for the three mechanisms above finished and the adversarial phase had never run.
It has now. Everything below was **reproduced first and fixed second**, and every fix carries a
check that fails without it. Counts: `test-usage.py` 74 → 95, `test-reuse.py` 98 → 117,
`test-memory.py` 109 → 143.

**Blocking — arbitrary command execution from a `**Agent:**` field.** The memory recall clause
interpolated the persona name into the command string the pane path hands to `herdr pane run`,
unquoted. A task declaring ``**Agent:** `impl; touch /tmp/PWNED #` `` with one recalled entry ran
the second command — confirmed end to end, with a silent control showing the name entered the
command **only** when a recall existed, so this feature is what introduced it. The comment three
lines above the injection asserted the clause was "fixed text plus a task id" while `{t.agent}` sat
in the same f-string, and the test that was meant to cover it regexed the output of a *benign*
persona name — it asserted a property of the fixture, not of the code path, and passed while the
property was false. Three independent repairs: the persona is validated at parse time and a value
that is not a persona name is treated as no persona; the dispatch line no longer carries it at all
(`MEMORY.md`'s own H1 already does); and the line is `shlex.quote`d where it is substituted into
the pane command. The fixture is now hostile and the assertion is about the file the second command
would have created.

**Blocking — the role gate was enforced on one channel of two.** `reuse_class` refuses the
adversary a pane; recall consulted only `t.agent` and never `t.reader`, so the adversary refused a
pane was handed the same persona's entries as a **file** — `kind: lesson` included, which is
precisely the "merely concluded" half the containment rule says must not carry forward. Recall now
declines with the same sentence the pane refusal writes, because it is the same rule.

**Serious — Smokin and Grillin disagreed about what an adversary is.** Grillin's gate captures the
leading run of letters; Smokin took the first whitespace token and compared with `==`. `adversary.`,
`adversary,` and `adversary-fresh` were all ADVERSARY to the gate — which then demanded the "not a
continued session" declaration — and ordinary work to Smokin, which handed them a **reused** pane.
Smokin's `RE_READER` is now Grillin's regex character for character, anchored to line start the same
way, so an earlier `**Reader:**` sharing a field line can no longer shadow the real declaration for
one program only. The test's fixture table is every divergent input.

**Serious — a stored entry could rewrite the document Smokin signs.** A claim containing newlines
escaped its `## ` heading and rendered as top-level markdown; a command containing ` ``` ` closed
its own fence. Either put a `# VERIFIED AGAINST THE RUNNING SYSTEM` section, in Smokin's own file,
under Smokin's own header saying the opposite. `check` now refuses a claim with a line break, and
`render` flattens the claim into its heading and opens each fence wider than the longest backtick
run inside it — two independent guards, because `render` is also reachable with entries an older
build wrote.

**Serious — the field the count-not-bytes rationale forgot.** `claim` was capped and `observation`
truncated; `command` was unbounded, so two recalled entries produced a **53 KB** `MEMORY.md` that
the ledger recorded as `"n": 2`. A `COMMAND_MAX` refusal and a `RECALL_BYTES` budget landed, and
the ledger now carries `bytes` beside `n` so the diagnosis path measures what is actually spent.

**Serious — the guard's prose overstated the guard.** "Unfalsifiable advice is rejected at write
time" is not what ships: four non-empty strings and a shape check. The module docstring, DESIGN
§2g and the new §2h now say what it is. Two cheap structural checks were added rather than
claimed — an observation that is its own claim retyped is refused, and `--task T999` naming no task
in this plan is refused, which was invented provenance stored happily.

**Serious — one transcript line killed the orchestrator.** `records()` caught `ValueError` only,
and `json.loads` raises `RecursionError` on a deeply nested line — 9998 levels in 59,989 bytes,
well under the scanner's own 1 MiB bound. It escaped the scanner, `reap()` and the tick, so one
task's transcript denied a **healthy** second task its receipt and ended `smokin run`. The scanner
now skips any line it cannot read whatever the reason, and both `lift_result` callers are guarded
the way `usage_from` already was.

**Serious — a hostile usage payload wrote `Infinity` into RECEIPT.json and the ledger.** `1e999`
parses to `inf`, `json.dumps` writes the bare token, and RFC 8259 has no such token: both files
became unreadable to every parser that is not Python's. `_number` now rejects non-finite and
negative values; absent is the honest answer for a reading that is not one.

**Serious — a `select: sum` total was silently short.** A dropped line removes a whole step, and
the receipt carried a confident low number. It now carries `dropped_records` beside it when the
scan was not clean, and nothing at all when it was.

**Serious — pane reuse was not scoped to the run,** while its sibling mechanism refuses cross-run
recall on principle. A pane from a previous run was offered and, if herdr still had it, a whole
previous run's context was inherited silently. Two halves of one feature disagreeing with no note
anywhere; now they agree.

**Serious — a REAPED receipt was read as the worker saying it stopped.** It is the reaper saying
the worker did **not** — `terminal: "reaped"`, `source: "reaper"`, `exit: null`. `pane_history`
treated it as a free pane and sent a second agent into it. A reaped task is now `pending`.

**Serious — an ordinary task could inherit the ADVERSARY's pane.** Only the arriving task's reader
was consulted. Containment now holds in both directions.

**Serious — `verify` held both halves of a proof and never joined them.** A task declaring
`**Reader:** adversary` whose own dispatch record says `reuse.used: true` now **FAILS** with the
pane and the task it inherited from named, and a non-zero exit, instead of a note saying its
independence is "unverified". It reads only files, starts nothing and spends no model call.

**Not fixed, and stated as a limit rather than left implicit** (DESIGN §2h): a persona is a name a
task claims, so any task declaring `**Agent:** recon` inherits `recon`'s pane and entries. Binding
a persona to a task would break Grillin's own shipped example, where `implementer` appears on two
tasks, and reuse needs a repeated persona to have anything to reuse.

**Corrected rather than changed:** `reap --close` closes the tab of a task the reaper had to give
up on, never of one that finished — and that is deliberate, because closing a finished task's tab
would delete the pane reuse this same release added. The help text said "tidies panes" and implied
otherwise; it now says what it does.

---

## v1.0.0 — 2026-08-18

First public release. Everything below already existed; this is the point it got a number
so you can pin it.

**The tick** — reap, drain, gate, dispatch, render, then exit. No resident process; every
fact it needs is a file in the plan directory, so compaction, `Ctrl-C`, a dropped SSH
session and a closed terminal are all no-ops on the plan.

**`smokin verify`** — re-runs each task's own done-command and tells you which tasks are
*verified* rather than merely *claimed*. Starts nothing, edits no `TASK.md`, spends no
model calls. **Works on a lone `TASK.md`** — no plan directory required.

**The hook** — `templates/verify-on-stop.sh` fires when an agent says it has finished and
re-runs the gate itself. Never blocks, always exits 0.

**The delegation node** — `_RULINGS.toml`, opt-in. The frontier advances on rulings, not
receipts. An unreachable judge halts, and that is not configurable.

**Plan-level invariants** — `_INVARIANTS.toml`, opt-in. Readings that must not move while
the plan runs. A break is a halt, not a warning.

31 checks in `tests/run-tests.sh`, including `kill -9` recovery from a separate later
process.

### Known limits, stated rather than discovered

- A baseline taken late records the damage as normal, a probe is trusted to be read-only,
  and an unchanged reading is not a *correct* reading — only the same one.
- One worker, one machine: `verify` is the part worth having. The fleet half assumes you
  actually have a fleet.
- `herdr` is optional. Without it, panes are unavailable and everything else works.
