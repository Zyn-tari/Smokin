"""
smokin_usage — what a run cost, read from what the runtime already printed.

THE INCIDENT. An operator watched six agents sit idle, each holding exactly the
context the next task needed, and opened a seventh pane. Context that cost real
tokens to build was thrown away. The obvious question — "does reusing an agent
save anything?" — turned out to be unanswerable, because nothing in the plan
directory records what a dispatch spent. The ledger has events and timestamps,
so wall-clock, retries and first-pass verdict rate were already derivable. Spend
was not. This module is the missing reading.

WHAT IT REFUSES TO DO. It never reads a vendor state directory. The numbers are
in ~/.claude/projects/*.jsonl and ~/.local/share/opencode/opencode.db, and taking
them from there would be easier and would break principle 14 the same way
`smokin-run`:61 already refuses to break it — a pointer to ~/.claude is not
reconstructable from the repository. So the only source here is the transcript
the wrapper already tees into the task folder. That buys one hard limit, stated
rather than hidden: PANES CAPTURE NOTHING in v1, because a pane's output is on a
screen and not in the transcript. The receipt says so out loud instead of
looking like a runtime that reported zero.

WHY THE TICK STILL HAS NO VENDOR BRANCH. Three runtimes print three different
shapes. If that difference lived in an `if runtime == "codewhale"` the whole
design claim — a runtime is a row, not a code path — would be forfeit for one
number. So the shape is DATA, declared in runtimes.json beside the flags that
produce it (DESIGN §4c: the only file that knows a vendor's flags), and this
module is one scanner that reads the declaration.

WHY IT SCANS AND NEVER SLICES. `smokin-run` runs two `tee` processes, one on
stdout and one on stderr, racing to append to the same file. CONFIRMED by probe:
a child that printed stdout first had its stderr line recorded first. "The last
line" and "the first line" of a transcript are therefore both unsafe. Every line
is tried; the last one that matches wins. A line that does not parse is skipped
in silence, because a torn interleaved write and a vendor banner are
indistinguishable from here and neither is a defect worth a log line.
"""
import json
import re
import math
import urllib.parse

# Only lines that look like a JSON object are worth a parse attempt. The
# transcript is mostly agent prose, and json.loads on every line of a large
# transcript is how a 2-second emitter budget gets spent on nothing.
_MAX_LINE = 1 << 20


def dig(obj, path: str):
    """Resolve a dotted path against nested dicts. Any miss returns None.

    Paths are resolved from the RECORD ROOT, not from a `usage_path` prefix.
    That is a deliberate departure from the shape triage sketched, and the
    reason is claude: its tokens are at `usage.input_tokens` and its cost is at
    top-level `total_cost_usd`. No single prefix addresses both, and a
    descriptor that needs an escape hatch for its own first runtime is the
    wrong descriptor.
    """
    cur = obj
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _matches(rec, want) -> bool:
    if not isinstance(rec, dict):
        return False
    for k, v in (want or {}).items():
        if rec.get(k) != v:
            return False
    return True


def scan(text: str, want):
    """Every JSON object in the transcript matching `want`, in file order, and
    the number of object-shaped lines that could not be parsed.

    This is the one primitive. `result` and `usage` are different readings of
    the same scan, which is why there is no second implementation of it.

    EVERY EXCEPTION, NOT `ValueError`. `json.loads` raises `RecursionError` on a
    deeply nested line — CONFIRMED, 9998 levels of `{"a":` in 59989 bytes, well
    under `_MAX_LINE` — and `RecursionError` is a `RuntimeError`, so a
    `except ValueError` let it out of the scanner, out of `reap()` and out of
    the tick. One transcript line ended the orchestrator for every OTHER task
    in the plan. A line this scanner cannot read is a line it skips; that was
    always the rule, and the narrow except was the rule not being implemented.

    THE DROP COUNT IS RETURNED, NOT LOGGED. `select: sum` adds one number per
    matching record, so a dropped record silently SUBTRACTS from the total and
    the receipt carries a confident, low number with nothing beside it to say
    so. The tee race in `smokin-run`:60-62 is a real and expected source of
    torn lines. A sum whose inputs may be incomplete has to be able to say so,
    the same way the pane path says `available: false` rather than reporting
    blindness as zero.
    """
    out, dropped = [], 0
    # `\n` ONLY (T16, the re-check's D1): `splitlines()` also splits at U+2028,
    # U+2029 and NEL, which JSON does not escape, so a valid one-line envelope
    # whose payload held one was cut in two, nothing lifted, and the pieces
    # reached the receipt.
    for line in text.split("\n"):
        line = line.strip()
        if not line.startswith("{") or len(line) > _MAX_LINE:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            dropped += 1                  # torn write or banner. Not a defect.
            continue
        if _matches(rec, want):
            out.append(rec)
    return out, dropped


def records(text: str, want):
    """`scan`, for the callers that do not care how many lines were unreadable."""
    return scan(text, want)[0]


def lift_result(text: str, row: dict):
    """The final assistant text, lifted out of a runtime's JSON envelope.

    THIS EXISTS BECAUSE OF A BUG THE FLAG CHANGE WOULD OTHERWISE CREATE. Two
    places fell back to the last 20 transcript lines when a fragment carried no
    `result`: the emitter and the reaper. The moment claude gains
    `--output-format json`, those 20 lines ARE the JSON envelope, and the
    receipt's most-read field starts carrying a machine blob where prose used
    to be. Both callers now come through here first.

    Returns None when the runtime declares no envelope or none was found, and
    the caller keeps its existing tail behaviour unchanged. That is what makes
    this inert for every runtime that did not change — the silent control.
    """
    spec = (row or {}).get("result_from")
    if not isinstance(spec, dict):
        return None
    path = spec.get("path")
    if not isinstance(path, str) or not path:
        return None
    hits = records(text, spec.get("match"))
    if not hits:
        return None
    if spec.get("select") == "join":
        # CODEWHALE STREAMS THE ANSWER IN TOKEN CHUNKS, CONFIRMED by probe: a
        # run asked to count to twenty emitted `content` events reading 'ele'
        # then 'ven'. Taking the last match there would put the word "twenty"
        # in the receipt and call it the result. opencode is the control — its
        # `text` part arrived WHOLE, one event of 131 chars — which is why that
        # row takes the last and this branch is not the default.
        # Order is file order, which for a single stdout stream is emission
        # order; the tee race reorders stdout against STDERR, not stdout
        # against itself.
        parts = [dig(h, path) for h in hits]
        joined = "".join(p for p in parts if isinstance(p, str))
        return joined or None
    val = dig(hits[-1], path)
    return val if isinstance(val, str) and val else None


def _number(v):
    """A token count is a finite, non-negative number. A bool is an int in
    Python and is not a count.

    `Infinity`, `-Infinity` and `NaN` are all accepted by `json.loads` on INPUT
    — `1e999` parses to `inf` — and `json.dumps` writes them back out as the
    bare tokens `Infinity` and `NaN`, which RFC 8259 does not allow. A single
    hostile or broken transcript line therefore made RECEIPT.json and
    ledger.jsonl unreadable to every parser that is not Python's, CONFIRMED
    against `node -e JSON.parse`. A count that is not a finite non-negative
    number is not a reading, and absent is this module's own honest answer for
    a reading it does not have."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if not math.isfinite(v) or v < 0:
        return None
    return v


def usage_from(text: str, row: dict):
    """Tokens, and cost only if the runtime actually reported one.

    TOKENS AND COST ARE NOT ONE CAPABILITY, and collapsing them is how an
    average gets poisoned. claude reports both. opencode reports both. codewhale
    reports tokens and NO cost anywhere — CONFIRMED twice, including one run
    with real tool use. A single `cost_usd` key would therefore be null for
    codewhale forever, and the only way to fill it would be a price table this
    repository would have to invent. Inventing one is exactly the unearned
    assertion CONTRIBUTING refuses. So when a runtime reports no cost, the key
    is ABSENT — not null, and above all not zero. An absent number and a zero
    are different facts and a zero survives every later `sum()`.

    Returns a dict of what was found, or None when nothing was. None means the
    runtime said nothing; it never means it said zero.
    """
    spec = (row or {}).get("usage")
    if not isinstance(spec, dict):
        return None
    mapping = spec.get("map")
    if not isinstance(mapping, dict):
        return None

    hits, dropped = scan(text, spec.get("match"))
    if not hits:
        return None

    paths = dict(mapping)
    cost_path = spec.get("cost_usd")
    if isinstance(cost_path, str) and cost_path:
        paths["cost_usd"] = cost_path

    out = {}
    if spec.get("select") == "sum":
        # Runtimes that report per-step rather than per-run. Summing is right
        # here and wrong for the others: claude's envelope already totals the
        # run, and summing a repeated total would double it.
        for name, path in paths.items():
            vals = [_number(dig(h, path)) for h in hits]
            vals = [v for v in vals if v is not None]
            if vals:
                out[name] = round(sum(vals), 10) if name == "cost_usd" else sum(vals)
        # ONLY on the summing path, and only when something was actually
        # dropped. `select: last` reads one record and a dropped line cannot
        # move its answer; a sum loses a whole step per dropped line and is
        # biased in one direction. The key is absent when the scan was clean,
        # so a receipt that carries it is a receipt saying its own number is a
        # floor.
        if out and dropped:
            out["dropped_records"] = dropped
    else:
        for name, path in paths.items():
            v = _number(dig(hits[-1], path))
            if v is not None:
                out[name] = v

    return out or None


# The fields of a refused call's input that say WHAT it was aimed at, in the order
# they are looked for. Never the rest: an Edit's `old_string`/`new_string` and a
# Write's `content` are the worker's payload, which may be large and may be a
# secret, and a receipt is read by anyone who can read the plan.
_DENIAL_PATH_KEYS = ("file_path", "notebook_path", "path")
_DENIAL_URL_KEYS = ("url",)
# FIELDS THAT ARE THEIR OWN PAYLOAD: recorded as the field's name and length,
# never a word of them. T10 kept a command's first word, and the re-check (T8,
# cc-332-alignment) showed the first word can BE the secret:
# `API_KEY=sk-SECRET-0123 curl …`, `PGPASSWORD='…'`, `cat>.env<<<…`. A Grep
# pattern or an MCP tool's `query` or `sql` is the same shape.
_DENIAL_OPAQUE_KEYS = ("command", "pattern", "query", "sql", "script", "code", "prompt")
_DENIAL_TARGET_KEYS = _DENIAL_PATH_KEYS + _DENIAL_URL_KEYS + _DENIAL_OPAQUE_KEYS
_DENIAL_TOOL_CAP = 64
_DENIAL_PATH_CAP = 200
_DENIAL_HOST_CAP = 100
# THE TOOLS WHOSE `path` IS A FILE PATH. Anywhere else — an MCP server's `path`
# — the field is whatever that server says it is: the re-check sent
# `/v1;token=…`, `/v1%3Ftoken=…` and `select(.pw=="…")` through it (T13, N4).
_FILE_TOOLS = {"Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "NotebookRead",
               "Glob", "Grep", "LS"}
# A path is kept only in this alphabet. Anything else — `%`, `;`, `&`, `?`, `=`,
# `@`, quotes, brackets — is how a token rides in something shaped like a path,
# and an unusual file name losing its target is the safe direction to be wrong.
_RE_PLAIN_PATH = re.compile(r"[A-Za-z0-9_./~+,-]+")   # no space (T16): "mysql -u root -pSECRET"
# Schemes a target is kept for. Any other "scheme" is just text before a colon —
# `SECRET:x@host/r` parsed as scheme `secret…` in T12.
_URL_SCHEMES = {"http", "https", "ws", "wss", "ftp", "ftps", "sftp", "ssh", "git",
                "file", "data", "mailto", "s3", "gs"}


def _size(val):
    """A length that never needs the value printed: a string's characters, else its JSON's."""
    if isinstance(val, str):
        return len(val)
    try:
        return len(json.dumps(val, default=str))
    except (TypeError, ValueError):
        return len(repr(val))


def _url_target(key, val):
    """`scheme://host` for a URL whose host can be named safely; else None.

    The authority must be a plain hostname (T16), which also withholds userinfo
    (`user:SECRET@host`) and `https://SECRET/part@github.com` (no dot in "SECRET").
    A scheme outside `_URL_SCHEMES` keeps nothing.
    """
    m = re.match(r"([A-Za-z][A-Za-z0-9+.-]{0,15}):", val.strip())
    if not m or m.group(1).lower() not in _URL_SCHEMES:
        return None
    scheme = m.group(1).lower()
    rest = val.strip()[m.end():]
    if scheme in ("data", "mailto") or not rest.startswith("//"):
        return f"{scheme}:"
    # AN `@` ANYWHERE WITHHOLDS THE HOST — restored (T18). T16 removed this as
    # covered by the hostname rule; T17 showed it is not: in
    # `https://tok.SECRET/part@github.com` the authority is a valid hostname by the
    # RFC, while other parsers read `tok.SECRET/part` as userinfo. Ambiguous, so
    # withheld. NOT SOLVED: a secret AS a host label (`https://SECRET.ngrok.io`) is
    # kept — the host is the call's target, and naming the target is the point.
    if "@" in rest:
        return f"{scheme}://(host withheld: '@' in the URL)"
    # A HOSTNAME OR NOTHING (T16): the re-check put a token into the "host"
    # through `;`, `%3F`, `%40`, `,`, `|` and a non-numeric port, and earlier
    # through userinfo (`user:SECRET@`), which this also withholds. The authority
    # must be letters, digits, dots and hyphens, with a dot and a letter TLD, and
    # an optional numeric port; anything else withholds it.
    auth = re.split(r"[/?#]", rest[2:], maxsplit=1)[0]
    m = re.fullmatch(r"((?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,63})(?::\d{1,5})?", auth)
    if not m:
        return f"{scheme}://(host withheld: not a plain hostname)"
    return f"{scheme}://{m.group(1).lower()[:_DENIAL_HOST_CAP]}"


def _denial_target(key: str, val, tool: str = ""):
    """What a refused call was aimed at, without what it carried.

    - a URL — in `url`, or in a path field that holds one — is its scheme and
      host only (`_url_target`);
    - a path is kept only for a FILE tool, only as a string in the plain-path
      alphabet, capped at 200; an MCP tool's `path` is field and length;
    - anything else is `field (N chars)`.
    NOT SOLVED: a token as a plain path segment of a file tool
    (`/srv/token/abc123`) is indistinguishable from a file name, and is kept.
    """
    if isinstance(val, str) and (key in _DENIAL_URL_KEYS or key in _DENIAL_PATH_KEYS):
        s = val.strip()
        if key in _DENIAL_URL_KEYS or "://" in s or s.startswith("//") or \
                re.match(r"(?i)(data|mailto):", s):
            return _url_target(key, s) or f"{key} ({_size(val)} chars)"
    if key in _DENIAL_PATH_KEYS:
        if not isinstance(val, str):
            return f"{key} (not a string, {_size(val)} chars)"
        if tool in _FILE_TOOLS and _RE_PLAIN_PATH.fullmatch(val):
            return val[:_DENIAL_PATH_CAP]
    return f"{key} ({_size(val)} chars)"


# A LINE THAT CAN BE COPIED when an envelope is about: one with no `"`, `{`, `}`,
# `[`, `]` or backslash. T14 dropped lines carrying a record's marks and kept the
# rest; the re-check found pieces that carried none of those marks and still held
# the payload — a pretty-printed array element, `key = \"SECRET\"`. Keeping only
# lines that cannot be part of a JSON value except as bare text is the safe side.
_RE_PLAIN_LINE = re.compile(r'[^"{}\[\]\\]*')
_RE_RECORD_START = re.compile(r'[{\[]\s*"')


def fallback_result(text: str, row: dict):
    """The receipt's `result` when nothing could be lifted: the 20-line tail — but
    when an envelope is about, only its plain lines.

    THE TAIL WAS THE ENVELOPE (T14, the re-check's D1): with nothing to lift, the
    tail that took the result's place was the raw envelope, a refused call's
    `tool_input` included. "An envelope is about" is the row declaring one
    (`result_from`) OR any line holding `{"` — T15 got the raw envelope through an
    unparseable runtimes.json and a row with no `result_from`. Then only lines
    with none of `"{}[]` or a backslash are kept, a note first saying so; the worker's prose stays,
    which tests/test-usage.py keeps on purpose. Split on `\n` only, like the
    scanner. A transcript with no envelope keeps the plain tail (the control).
    NOT SOLVED: a piece of a long value that holds none of those six characters.
    """
    lines = (text or "").split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    # `{` or `[` then optional space then `"` (T18): a pretty-printed or spaced
    # envelope (`{ "type"`) held no `{"` and, with no row to say so, went whole.
    envelope = (isinstance((row or {}).get("result_from"), dict)
                or any(_RE_RECORD_START.search(ln) for ln in lines))
    if not envelope:
        return "\n".join(lines[-20:])
    kept = [ln for ln in lines if _RE_PLAIN_LINE.fullmatch(ln)]
    tail = "\n".join(kept[-20:])
    if len(kept) < len(lines):
        tail = ("(lines that could be part of a machine record are not copied — see "
                ".smokin/transcript.log; an envelope can hold a refused call's input)"
                + ("\n" + tail if tail else ""))
    return tail


def denials_from(text: str, row: dict):
    """What the runtime refused the worker, from its envelope. None, or a list.

    MEASURED (cc-332-alignment T1, Claude Code 2.1.332): a headless worker whose
    Edit was refused exited 0 with `subtype: success` and `is_error: false`. The
    one place the refusal appeared was the envelope's `permission_denials` —
    `[{"tool_name": "Edit", "tool_use_id": ..., "tool_input": {...}}]`. A worker
    that could not do the work and a worker that did it looked the same until
    the done-command ran, and even then nothing said WHY.

    None when the row declares no `denials_from` or no envelope was found — the
    runtime said nothing. `[]` when the envelope said nothing was refused. The
    two are different facts, the same rule `usage_from` keeps for cost.
    """
    spec = (row or {}).get("denials_from")
    if not isinstance(spec, dict) or not isinstance(spec.get("path"), str):
        return None
    hits = records(text, spec.get("match"))
    if not hits:
        return None
    raw = dig(hits[-1], spec["path"])
    if not isinstance(raw, list):
        return None
    out = []
    for d in raw:
        if not isinstance(d, dict):
            continue
        inp = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
        key = next((k for k in _DENIAL_TARGET_KEYS if inp.get(k)), None)
        # CAPPED: the re-check passed a 100,000-character tool name through whole.
        # A STRING OR "?" (T16): a non-string tool_name was stringified, its first
        # 64 characters kept — a dict holding a secret included.
        tool = d.get("tool_name") if isinstance(d.get("tool_name"), str) else "?"
        out.append({"tool": tool[:_DENIAL_TOOL_CAP],
                    "target": _denial_target(key, inp[key], tool) if key else None})
    return out


def models_from(text: str, row: dict):
    """The models that answered, from the envelope, primary first. None, or a list.

    MEASURED (cc-332-alignment T1, Claude Code 2.1.332): the `-p` JSON envelope
    has NO top-level model field. The model that answered is a KEY of
    `modelUsage` — `{"claude-haiku-5-5": {...}}` for a run started with
    `--model haiku`. A session that makes side requests on a smaller model can
    carry more than one key, so the keys are ranked by the row's `rank_by`
    (output tokens for claude): the model that wrote the most is the worker.
    """
    spec = (row or {}).get("model_from")
    if not isinstance(spec, dict) or not isinstance(spec.get("path"), str):
        return None
    hits = records(text, spec.get("match"))
    if not hits:
        return None
    mu = dig(hits[-1], spec["path"])
    if not isinstance(mu, dict) or not mu:
        return None
    rank = spec.get("rank_by")

    def weight(k):
        v = mu.get(k)
        n = _number(v.get(rank)) if isinstance(v, dict) and rank else None
        return n if n is not None else -1
    return sorted((str(k) for k in mu), key=lambda k: (-weight(k), k))


def _family(model):
    m = (model or "").lower()
    return next((f for f in ("fable", "mythos", "opus", "sonnet", "haiku") if f in m), None)


def _bare(model):
    """One spelling per model: `claude-opus-5-5[1m]`, `claude-opus-5-5` and `opus-5-5`
    name one model, and so do `claude-haiku-4-5-20251001` and `claude-haiku-4-5`
    (the re-check's D6 had all three recorded as mismatches)."""
    m = re.sub(r"\[[^\]]*\]$", "", (model or "").strip().lower())
    return re.sub(r"^claude-", "", m)


_RE_DATED = re.compile(r"-\d{8}$")


def _same_model(a, b):
    """Exact, except that a dated id and its UNDATED form name one model. Two
    different dates are two models (T16: T14 stripped both, so
    `claude-3-5-sonnet-20240620` matched `…-20241022`)."""
    a, b = _bare(a), _bare(b)
    if a == b:
        return True
    if bool(_RE_DATED.search(a)) != bool(_RE_DATED.search(b)):
        return _RE_DATED.sub("", a) == _RE_DATED.sub("", b)
    return False


def model_check(requested, observed):
    """What was asked for against what answered. Never raises.

    A REQUESTED MODEL IS A RECEIPT; THE MODEL THAT ANSWERED IS THE VERDICT.
    Claude Code 2.1.332 steps `--model default` down to an older model when the
    newest is unavailable instead of failing, and 2.1.323 only WARNS on stderr
    when settings block the requested model — so the worker can run on a model
    nobody chose and exit 0. Dispatch already recorded what it asked for
    (`worker_model`); this is the other half.

    An alias (`opus`, `haiku`) names a family, not a version, so only the family
    can be checked and the note says so — a step-down WITHIN a family behind an
    alias is invisible by construction. An exact id is checked exactly.
    """
    if not observed:
        return None
    out = {"requested": requested, "observed": observed, "primary": observed[0],
           "match": None, "note": None}
    if not requested:
        out["note"] = "no model was requested; the runtime chose"
        return out
    req = _bare(requested)
    if req in ("default", "opusplan", "best", "inherit"):
        # NONE OF THEM NAMES A MODEL. `default` is whatever the account's default is
        # today — the step-down D26 cares about is invisible without knowing that
        # — and `opusplan` runs Opus in plan mode and Sonnet otherwise, so a
        # Sonnet answer is the alias working. T8 found both always flagged. `best`
        # is whichever model is most capable on the account; the re-check found it
        # always flagged, and `opusplan[1m]` too, until the suffix was stripped first.
        out["note"] = f"{requested!r} names no single model, so nothing can be compared"
        return out
    # ON THE BARE NAME: the `1` in `opus[1m]` made an alias read as an exact id,
    # so `opus[1m]` answered by `claude-opus-5-5` was a mismatch (re-check R1).
    if re.search(r"\d", req):
        out["match"] = _same_model(observed[0], requested)
        if not out["match"] and any(_same_model(o, requested) for o in observed):
            out["note"] = "the requested model answered, but not most of the turn"
    else:
        out["match"] = _family(observed[0]) == _family(requested)
        out["note"] = "an alias was requested, so only the family can be checked"
    return out


def load_runtimes(candidates, strict=False):
    """The capability table, from the first candidate path that exists.

    ONE loader, because there are now two readers. `smokin` needs it to launch
    and `smokin-emit` needs it to know what shape the transcript is in, and two
    copies of this would drift the day someone adds a key to one of them.

    `strict` is the only difference between the callers, and it is not
    cosmetic: `smokin` refuses to run against a broken table, because launching
    with a half-read one is how a task silently dispatches as
    "no-headless-mode". The emitter must never refuse anything — a receipt
    withheld because a JSON file had a trailing comma is a worker whose work
    is lost, and the missing usage number is the cheaper loss by far.
    """
    for p in candidates:
        try:
            if not p.is_file():
                continue
            raw = json.loads(p.read_text())
        except OSError:
            continue
        except ValueError as e:
            if strict:
                raise SystemExit(f"smokin: {p} is not valid JSON — {e}")
            return {}
        if not isinstance(raw, dict):
            if strict:
                raise SystemExit(f"smokin: {p} must be an object of runtime rows")
            return {}
        # The shipped template carries a `_comment` key whose value is a LIST,
        # and `doctor` walked every key and crashed on it.
        return {k: v for k, v in raw.items() if isinstance(v, dict)}
    return {}
