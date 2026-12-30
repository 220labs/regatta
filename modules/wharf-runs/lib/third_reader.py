"""Third blind reader (Antigravity Neon xhigh): shared constants, receipt helpers, and the bounded turn beside a Claude
build's first round, or beside the review of its replacement (`build-review third-reader`,
docs/third-reader-redo-2026-12-26.md S3, docs/early-redesign-2026-12-16.md S24)."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

LIMIT_KEY = "wharf-runs/third-reader"
DEFAULT_LIMIT = 30
LIMIT_MAX = 1000
DEFAULT_MODEL = "gemini-4-neon-xhigh"
DEFAULT_EFFORT = "xhigh"
DEFAULT_TIMEOUT = 1500   # s of the reader's own turn, and the most it takes
WALL_S = 1650            # s of the whole verb, its checks and its stop included: dispatch cuts a Bash call at 1800
GRACE_S = 25             # s council has after SIGTERM to end agy and drop its box, before SIGKILL
ARM_OVER_S = 90          # s council takes past its arm's timeout: agy's own 60, the copy and the record
STATUS_S, HEADROOM_S, PLAN_S, CHECK_S, PICK_S = 90, 30, 120, 150, 60   # s each question before the turn may take
REPORT_MAX = 60_000      # characters of a report: a longer one could fail the merge's model call, and the Claude pair with it
THIRD_ROLE = "third-reader"
PROMPT_ROLE = "code-review"
THIRD_CLI = "antigravity"
# the states of a third reader that was never started; any other round it did not run on is a failed attempt
NOT_STARTED = frozenset("off skipped cap no-room failing unsent refused".split())
EFFORT_SUFFIX_RE = re.compile(r"-(low|medium|high|xhigh|max)$", re.I)
_NAME = r"(?<![a-z0-9])(?:third[-_]reader|antigravity|agy)(?![a-z0-9])"
NAMED_RE = re.compile(_NAME, re.I)
# a whole note that the third reader did not run (`no third-reader`, `third-reader (skipped)`, S3's own states), its
# name in it; words past the state (`none found`) are no such note
_NOT_RUN = (r"(?:was\s+|is\s+)?(?:skipped|off|omitted|none|not run|did not run|unavailable|cap|no-room|failing|unsent|refused"
            r"|timeout|failed|off-format)")
NOT_RUN_RE = re.compile(r"\b(?:no|not|without)\s+(?:an?\s+|the\s+)?%s|%s\s*[(\[]\s*(?:%s\s+)?%s\s*(?:[:;,][^()\[\]]*)?[)\]]"
                        r"|%s[\s:]+%s(?=\s*(?:[()\[\]+;,/&]|and\b|$))" % (_NAME, _NAME, _NAME, _NOT_RUN, _NAME, _NOT_RUN), re.I)
# a Claude reader's label, and what may stand before the third reader's name in its bracket for that name to be who read
CLAUDE_LEAD_RE = re.compile(r"(?:reviewer|code[-_]review(?:er)?)\b[^()\[\]]*[(\[]([^()\[\]]*)$", re.I)
READ_BY = frozenset("by via on through using from to as".split())
READER_WORDS = frozenset("council vendor gemini neon claude opus sonnet haiku fable xhigh high medium low max run ran".split())
EFFORT_LEAD_RE = re.compile(r"\s*(?:xhigh|high|medium|low|max)\b", re.I)
REVIEW_WORD_RE = re.compile(r"review|verif|codex|" + _NAME, re.I)
WRAPPED_RE = re.compile(r"([^()\[\]]*)[(\[](.*)[)\]]\s*", re.S)
PART_RE = re.compile(r"[(\[]|[)\]]|\s*(?:[+;/&]|\band\b)\s*", re.I)


def _utf8(text: str) -> str:
    """TEXT with a lone surrogate replaced: the fleet push encodes a log row as UTF-8 and drops one it cannot."""
    return text.encode("utf-8", "replace").decode("utf-8")


def _clean_why(text: Any) -> Optional[str]:
    if not text:
        return None
    cleaned = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", _utf8(str(text))).split())
    return cleaned[:240] if cleaned else None


def _nonempty_str(val: Any, default: str) -> str:
    return _utf8(val.strip()) if isinstance(val, str) and val.strip() else default


def _finite_float(val: Any) -> Optional[float]:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError, OverflowError):
        return None
    return f if math.isfinite(f) else None


def _effort_from_model(model: Optional[str], explicit: Any = None) -> str:
    if isinstance(explicit, str) and explicit.strip():
        return _utf8(explicit.strip().lower())
    if isinstance(model, str):
        m = EFFORT_SUFFIX_RE.search(model.strip())
        if m:
            return m.group(1).lower()
    return DEFAULT_EFFORT


def _clean_tokens(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    return {_utf8(k): v for k, v in raw.items() if isinstance(k, str) and _finite_float(v) is not None}


def parse_receipt(path: Optional[str]) -> Optional[Dict[str, Any]]:
    """Read a third-reader receipt file written by `build-review third-reader --out`, or None."""
    if not path:
        return None
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or "ran" not in data:
        return None
    return data


def sanitize_meta(meta: Any, findings: Optional[int] = None) -> Dict[str, Any]:
    """Safe-to-log third-reader metadata (no report path, no finding prose, finite-safe numbers)."""
    d = meta if isinstance(meta, dict) else {}
    ran = d.get("ran") is True
    secs_f = _finite_float(d.get("seconds"))
    secs_val = round(secs_f, 1) if secs_f is not None else None
    model = _nonempty_str(d.get("observed_model"), "") or _nonempty_str(d.get("model"), DEFAULT_MODEL)
    out: Dict[str, Any] = {
        "ran": ran,
        "state": _nonempty_str(d.get("state"), "ok" if ran else "failed"),
        "why": _clean_why(d.get("why")),
        "role": THIRD_ROLE,
        "prompt_role": _nonempty_str(d.get("prompt_role"), PROMPT_ROLE),
        "cli": _nonempty_str(d.get("cli"), THIRD_CLI),
        "model": model,
        "effort": _effort_from_model(model, d.get("effort")),
        "seconds": secs_val,
        "tokens": _clean_tokens(d.get("tokens")),
    }
    if findings is not None and not isinstance(findings, bool) \
            and _finite_float(findings) is not None and findings >= 0:
        out["findings"] = int(findings)
    elif isinstance(d.get("findings"), int) and not isinstance(d.get("findings"), bool) \
            and _finite_float(d.get("findings")) is not None and d["findings"] >= 0:
        out["findings"] = d["findings"]
    return out


def _parts(text: str) -> List[str]:
    """TEXT cut at `+ ; / &` and `and`, never inside a bracket."""
    out, depth, start = [], 0, 0
    for m in PART_RE.finditer(text):
        if m.group(0) in ("(", "["):
            depth += 1
        elif m.group(0) in (")", "]"):
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(text[start:m.start()])
            start = m.end()
    return [p.strip() for p in out + [text[start:]] if p.strip()]


def _rejoined(labels: List[str]) -> List[str]:
    """LABELS with a bracket the caller's comma cut opened put together again, where it holds the third reader's name."""
    out, i = [], 0
    while i < len(labels):
        whole, j = labels[i], i + 1
        while j < len(labels) and _left_open(whole):
            whole, j = whole + ", " + labels[j], j + 1
        if j > i + 1 and not _left_open(whole) and NAMED_RE.search(whole):
            out.append(whole)
            i = j
        else:
            out.append(labels[i])
            i += 1
    return out


def _left_open(text: str) -> bool:
    depth = 0
    for ch in text:
        depth = depth + 1 if ch in "([" else max(0, depth - 1) if ch in ")]" else depth
    return depth > 0


def split_labels(labels: Any, wrapped: bool = True) -> Tuple[List[str], List[str]]:
    """A round's --reviewers LABELS as (what is left without the third reader, the parts that name it).

    A label that never names it is handed back whole, so its reading is no business of this file. A Claude reader's name
    beside it in one part (`code-reviewer (antigravity)`) goes with it; a verifier's label, a remark on it (`reviewer
    (agrees with third-reader)`) and a note that it did not run do not; its name before a colon takes the whole label,
    unless an effort follows (`antigravity:xhigh + ...`)."""
    kept, third = [], []
    for raw in _rejoined([x for x in labels or () if isinstance(x, str) and x.strip()]):
        if not NAMED_RE.search(raw):
            kept.append(raw)
            continue
        text = re.sub(r"[(\[]\s*[)\]]", " ", NOT_RUN_RE.sub(" ", " ".join(raw.split()))).strip()
        if re.match(r"codex\b", text, re.I):
            kept.append(text)
            third.extend([text] if NAMED_RE.search(text) else [])
            continue
        head, colon, tail = text.partition(":")
        if colon and NAMED_RE.match(head) and not EFFORT_LEAD_RE.match(tail) and len(_parts(head)) == 1:
            third.append(text)
            continue
        for part in _parts(text):
            name = NAMED_RE.search(part)
            wrap = WRAPPED_RE.fullmatch(part) if wrapped else None
            claude = CLAUDE_LEAD_RE.match(part[:name.start()]) if name else None
            words = re.findall(r"[a-z0-9]+", claude.group(1).lower()) if claude else []
            if words and words[-1] not in READ_BY and not READER_WORDS.issuperset(words):
                kept.append(NAMED_RE.sub(" ", part))   # a remark that names it: the label is still the Claude reader's
            elif name is None or "verif" in part[:name.start()].lower():
                kept.append(part)
            elif wrap and not REVIEW_WORD_RE.search(wrap.group(1)):
                more = split_labels(_parts(wrap.group(2)), wrapped=False)
                kept.extend(more[0])
                third.extend(more[1])
            else:
                third.append(part)
    return kept, third


def round_ran(rnd: Any) -> bool:
    """Single canonical predicate: did the third blind reader run on round record RND?"""
    tr = rnd.get("third_reader") if isinstance(rnd, dict) else None
    return isinstance(tr, dict) and tr.get("ran") is True


def round_started(rnd: Any) -> bool:
    """Whether a third reader was started on round record RND, ran or not: its turn cost the build its time."""
    tr = rnd.get("third_reader") if isinstance(rnd, dict) else None
    return isinstance(tr, dict) and (tr.get("ran") is True or tr.get("state") not in NOT_STARTED)


def limit_read(common: Any) -> Tuple[int, Optional[str]]:
    """(the rounds the trial takes over the fleet, why the value does not read): LIMIT_KEY through COMMON's config_read,
    DEFAULT_LIMIT with no file, and 0, the trial off, for anything but a whole number from 0 to LIMIT_MAX."""
    try:
        rows, why = common.config_read(LIMIT_KEY)
    except Exception as e:  # noqa: BLE001  # cq: broad-except no core, or one that will not read the key, is off
        return 0, "does not read (%s)" % type(e).__name__
    if why:
        return 0, str(why)
    if rows is None:
        if os.path.lexists(Path(common.CONFIG) / LIMIT_KEY):   # the core reads a link to nothing as no file
            return 0, "is a link to nothing"
        return DEFAULT_LIMIT, None
    words = re.split("[#(]", " ".join(rows), maxsplit=1)[0].split()
    if len(words) == 1 and re.fullmatch(r"[0-9]{1,4}", words[0]) and int(words[0]) <= LIMIT_MAX:
        return int(words[0]), None
    return 0, "is no whole number from 0 to %d" % LIMIT_MAX


# ---- the turn (S3): every road out of it writes a receipt and exits 0, so the build's round goes on with its own two readers

class NotRun(Exception):
    """Why no third reader's report comes back: (the receipt's state, its words)."""


class Stopped(Exception):
    """This verb was told to stop: (its words, what the child had printed). `run` knows whether the reader had started."""


_LIVE: List[Any] = []      # the one child at work
_STOPPED: List[int] = []   # the signals this verb was sent


def _on_stop(signum: int, _frame: Any) -> None:
    """Pass a stop on to the child, which ends what it started; this process goes on to its receipt."""
    _STOPPED.append(signum)
    for p in _LIVE:
        p.terminate()


def _run(argv: List[str], until: float) -> Tuple[int, str, str, bool]:
    """(exit, stdout, stderr, whether it was cut) of ARGV, ended at UNTIL on the monotonic clock: SIGTERM, GRACE_S, SIGKILL."""
    p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    _LIVE[:] = [p]
    if _STOPPED:   # sent before the child was there to pass it on to
        p.terminate()
    cut = False
    try:
        out, err = p.communicate(timeout=max(0.1, until - time.monotonic()))
    except subprocess.TimeoutExpired:
        cut = True
        p.terminate()
        try:
            out, err = p.communicate(timeout=GRACE_S)
        except subprocess.TimeoutExpired:
            p.kill()
            try:
                out, err = p.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                out = err = ""   # something it started holds the pipes: nothing more is read
    _LIVE.clear()
    if _STOPPED:
        raise Stopped("stopped by signal %d" % _STOPPED[0], out)
    return p.returncode if p.returncode is not None else -9, out, err, cut


def _said(out: str) -> Dict[str, Any]:
    """The JSON object OUT is, or {}."""
    try:
        got = json.loads(out)
    except (ValueError, RecursionError):
        return {}
    return got if isinstance(got, dict) else {}


def _last(*texts: str) -> str:
    return next((ln.strip() for t in texts for ln in reversed(t.splitlines()) if ln.strip()), "no words")


def _arm_seconds(asked: Any, deadline: float) -> int:
    """The turn's own timeout: ASKED where it is a number above 0, DEFAULT_TIMEOUT else and at most, less where council
    would end past the DEADLINE."""
    try:
        want = float(asked)
    except (TypeError, ValueError, OverflowError):
        want = 0.0
    want = min(want, DEFAULT_TIMEOUT) if math.isfinite(want) and want > 0 else DEFAULT_TIMEOUT
    return int(min(max(want, 1), deadline - GRACE_S - 5 - ARM_OVER_S - time.monotonic()))


def _vendor_loop(br: Any, rec: Dict[str, Any], branch: str, session: str) -> bool:
    """Whether a vendor builds here: by this process's own marks, or by this session's record. Another session's record
    (a vendor build that died on the branch) says nothing of this one."""
    common = br.core()
    marker = common.unattended() if hasattr(common, "unattended") else (
        os.environ.get("REGATTA_UNATTENDED") or os.environ.get("CLAUDE_UNATTENDED"))
    return (marker == "vendor-build" or os.environ.get("REGATTA_BUILD_AGENT") in br.VENDORS
            or session.partition(":")[0] in br.VENDORS
            or rec.get("agent") in br.VENDORS and (rec.get("branch"), rec.get("session", "")) == (branch, session))


def _replacement(br: Any, wt: str, record: Path, branch: str, session: str, commit: str) -> bool:
    """Whether WT, at COMMIT, is the copy whose review `rebuild --finish` asked this SESSION for, by the state it keeps beside
    the build's RECORD. Its whole diff is new code, so it is a first look, whatever round it answers."""
    ruled, kept = (br.load(record.with_name(name)) or {} for name in ("approach.json", "rebuild.json"))
    return ((ruled.get("action"), ruled.get("branch"), ruled.get("session")) == ("rebuild", branch, session)
            and (kept.get("said") or {}).get("action") == "review" and kept.get("tip") == commit
            and kept.get("reservation") == (ruled.get("reservation") or {}).get("tip")
            and bool(kept.get("folder")) and os.path.realpath(kept["folder"]) == os.path.realpath(wt))


def _may_start(br: Any, wt: str, base: str, phase: str, start: float, owner: str = "", commit: str = "") -> None:
    """NotRun unless a third reader starts here now: a Claude build's first whole round that plans both Claude readers, in
    a repo no confidential scope holds, with the trial open over the fleet and room on this host. The questions that cost
    nothing come first. With OWNER, the build's worktree, WT is the copy of its replacement at COMMIT: that review stands
    in the first round's place, and all else is asked of the build, since the copy has no record, project or scope."""
    at = owner or wt
    session = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if phase != "build" or br.landing_session(at, session):
        raise NotRun("skipped", "a build's round alone takes a third reader, never a landing's or an attended one")
    path, branch, repo = br.where(at)
    rec = br.load(path) or {}
    if _vendor_loop(br, rec, branch, session):
        raise NotRun("skipped", "a vendor's build keeps its own readers")
    if owner:
        if not _replacement(br, wt, Path(path), branch, session, commit):
            raise NotRun("skipped", "%s is no replacement of this session's build that waits for its review" % wt)
    elif (rec.get("branch"), rec.get("session", "")) == (branch, session) and rec.get("rounds"):
        raise NotRun("skipped", "round 1 alone takes a third reader, and this session's loop has one recorded")
    common = br.core()
    cap, why = limit_read(common)
    if not cap:
        raise NotRun("off", "%s %s" % (LIMIT_KEY, why or "is 0"))
    gate = common.tool("review-gate")
    if not gate:
        raise NotRun("skipped", "wharf's review-gate is not installed here")
    rc, out, err, cut = _run([sys.executable, str(gate), "plan", "--repo", wt, *(["--as", owner] if owner else []), "--base", base,
                              "--phase", "build", "--json"], start + PLAN_S)
    plan = _said(out)
    if rc or cut or not plan:
        raise NotRun("skipped", "review-gate plan did not answer: %s" % ("out of time" if cut else _last(err, out)))
    slots = [plan.get(k) if isinstance(plan.get(k), dict) else {} for k in ("reviewer", "code_review")]
    if not all(s.get("agent") and s.get("provider", "claude") == "claude" for s in slots):
        raise NotRun("skipped", "this round's plan does not name both Claude readers")
    queue = br.park_tool("BUILD_REVIEW_QUEUE", br.HERE / "dispatch-queue")
    if not queue:
        raise NotRun("skipped", "dispatch-queue is missing, and it keeps the trial's count")
    rc, out, err, cut = _run([sys.executable, queue, "trial", "status", "--json", "--repo", repo], time.monotonic() + STATUS_S)
    got = _said(out)
    state = got["state"] if isinstance(got.get("state"), str) and not cut else "unread"
    if rc or state != "open":
        why = ("out of time" if cut else got.get("why") or ("%s of %s rounds" % (got.get("count"), got.get("cap")) if state == "cap" else
                                                            _last(err) if rc else ""))
        raise NotRun(state if not rc and state in NOT_STARTED else "skipped", "the trial is %s%s" % (state, ": %s" % why if why else ""))
    headroom = br.park_tool("BUILD_REVIEW_HEADROOM", br.HERE / "headroom")
    if headroom:   # any other end of it is no reading of this host, and starts as dispatch does
        rc, out, _, cut = _run([sys.executable, headroom, "check", "--no-log"], time.monotonic() + HEADROOM_S)
        if rc == 3 and not cut:
            raise NotRun("no-room", _last(out))


def _intent(br: Any, wt: str, given: str) -> List[str]:
    """--intent's words for council: the file GIVEN, else the brief `prepare` saved, else none."""
    saved = Path(br.git(wt, "rev-parse", "--absolute-git-dir") or ".") / "claude" / "landing-brief.md"
    found = next((str(p) for p in ([Path(given)] if given else []) + [saved] if p.is_file()), None)
    return ["--intent", os.path.abspath(found)] if found else []


def _arm(out: str) -> Dict[str, Any]:
    arms = _said(out).get("arms")
    arm = arms.get(THIRD_CLI) if isinstance(arms, dict) else None
    return arm if isinstance(arm, dict) else {}


def _same_login(br: Any, wt: str, owner: str) -> None:
    """NotRun unless lighthouse's `account` picks one login for the copy WT and for its build's worktree OWNER. Council picks by
    the copy's own path, and a tenant's glob on how a path ends (`*-site`) holds the build's repo and not the copy under it.
    No `account`: council starts the one native login for any path."""
    tool = br.park_tool("BUILD_REVIEW_ACCOUNT", br.core().tool("account"))
    if not tool:
        return
    picks = []
    for at in (owner, wt):
        rc, out, _, cut = _run([str(tool), "pick", "--provider", THIRD_CLI, "--repo", at, "--json", "--cached", "--no-notes"],
                               time.monotonic() + PICK_S)
        if cut:
            raise NotRun("refused", "account did not say in %d s which login %s takes" % (PICK_S, at))
        picks.append((rc, _said(out).get("account")))
    if picks[0] != picks[1]:
        raise NotRun("refused", "the login picked for the replacement's copy is not the one its build's repo takes")


def _ready(br: Any, wt: str, base: str, given: str, commit: str, deadline: float, owner: str = "") -> List[str]:
    """Council's read of COMMIT as its command, its timeout's value to come, once council's own check says ready. A reader
    council refuses there was never started, whatever word council has for it; a check that hangs or breaks is a failed
    attempt, so that five in a row end the trial."""
    council = br.park_tool("BUILD_REVIEW_COUNCIL", br.core().tool("council"))
    if not council:
        raise NotRun("skipped", "wharf's council is not installed here")
    if owner:
        _same_login(br, wt, owner)
    argv = [sys.executable, council, "read", "--home", wt, "--commit", commit, "--base", base, "--role", PROMPT_ROLE,
            "--arms", THIRD_CLI, "--json", *_intent(br, owner or wt, given), "--timeout"]
    rc, out, err, cut = _run([*argv, str(DEFAULT_TIMEOUT), "--check"], min(time.monotonic() + CHECK_S, deadline - GRACE_S - 5))
    arm = _arm(out)
    if cut:
        raise NotRun("timeout", "council read --check did not answer in %d s" % CHECK_S)
    if rc or arm.get("state") != "ready":
        state = arm.get("state") or ("refused" if rc == 2 else "failed")
        raise NotRun(state if state in ("failed", "timeout") or state in NOT_STARTED else "refused", arm.get("why") or _last(err, out))
    return argv


def _turn(br: Any, argv: List[str], asked: Any, deadline: float, got: Dict[str, Any]) -> None:
    """Council's one read, ARGV, into GOT, the receipt, or NotRun with council's own state and words; a turn agy ended at its
    own limit is `timeout`, which council calls `failed`, or a report with no list."""
    secs = _arm_seconds(asked, deadline)
    if secs < 1:
        raise NotRun("timeout", "no time was left for the turn")
    began = time.monotonic()
    rc, err, cut, stop = 1, "", False, None
    try:
        rc, out, err, cut = _run([*argv, str(secs)], began + secs + ARM_OVER_S)
    except Stopped as e:   # what the turn cost until then is kept
        stop, out = e, e.args[1]
    arm = _arm(out)
    asked_for, seen, cost = (arm.get(k) if isinstance(arm.get(k), dict) else {} for k in ("requested", "observed", "cost"))
    took = _finite_float(arm.get("seconds"))
    took = time.monotonic() - began if took is None else took
    got.update(model=asked_for.get("model") or DEFAULT_MODEL, effort=asked_for.get("effort"), observed_model=seen.get("model"),
               seconds=round(took, 1), tokens=_clean_tokens(cost.get("usage")),
               report=arm.get("report"), run=_said(out).get("run"))
    if stop:
        raise stop
    if cut:
        raise NotRun("timeout", "council read did not end in %d s" % (secs + ARM_OVER_S))
    if (arm.get("state") != "ok" or arm.get("off_format")) and took >= max(secs - 15, secs * 0.9):   # council's own rule for a cut answer
        raise NotRun("timeout", arm.get("why") or arm.get("off_format") or _last(err, out))
    if arm.get("state") != "ok":
        state = arm.get("state") or ("refused" if rc == 2 else "failed")
        raise NotRun(state, arm.get("why") or _last(err, out))
    if arm.get("off_format"):
        raise NotRun("off-format", arm["off_format"])
    text = Path(got["report"]).read_text(encoding="utf-8", errors="replace")
    if len(text) > REPORT_MAX:
        raise NotRun("off-format", "its report is %d characters, over the %d the merge takes" % (len(text), REPORT_MAX))
    if br.gate_module().parse_code_review(text, strict=True) is None:   # the merge's own reading, narrower than council's
        raise NotRun("off-format", "the merge reads no findings list in its report")


def run(br: Any, wt: str, out: str, base: str = "", intent: str = "", timeout: Any = None, phase: str = "build",
        owner: str = "") -> int:
    """`build-review third-reader`: one third read of WT's HEAD where the trial takes this round, its receipt at OUT, exit 0
    whatever happened. OWNER (--as): the build's worktree, where WT is the copy of its replacement. The receipt's states: third_reader.NOT_STARTED for a reader that never started."""
    start = time.monotonic()
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        if signal.getsignal(s) is not signal.SIG_IGN:   # nohup's stays
            signal.signal(s, _on_stop)
    got: Dict[str, Any] = {"version": 1, "ran": False, "state": "skipped", "why": None, "role": THIRD_ROLE,
                           "prompt_role": PROMPT_ROLE, "cli": THIRD_CLI, "model": DEFAULT_MODEL, "effort": DEFAULT_EFFORT,
                           "commit": "", "base": base, "seconds": 0.0, "tokens": {}, "report": None}
    fault = stopped = "skipped"
    try:
        Path(out).unlink(missing_ok=True)   # an earlier round's: never read as this one's
        wt = br.git(wt, "rev-parse", "--show-toplevel") or wt
        owner = owner and (br.git(owner, "rev-parse", "--show-toplevel") or owner)
        got["base"] = base = base or br.base_ref(wt, br.where(wt)[2])
        got["commit"] = br.git(wt, "rev-parse", "--verify", "HEAD^{commit}") or ""
        if not got["commit"] or not br.git(wt, "rev-parse", "--verify", "-q", base + "^{commit}"):
            raise NotRun("skipped", "HEAD or the base %s names no commit" % base)
        _may_start(br, wt, base, phase, start, owner, got["commit"])
        fault = "failed"
        argv = _ready(br, wt, base, intent, got["commit"], start + WALL_S, owner)
        stopped = "failed"
        _turn(br, argv, timeout, start + WALL_S, got)
        got.update(ran=True, state="ok")
    except NotRun as e:
        got.update(state=str(e.args[0]), why=_clean_why(e.args[1]))
    except Stopped as e:
        got.update(state=stopped, why=e.args[0])
    except (Exception, SystemExit) as e:  # noqa: BLE001  # cq: broad-except whatever breaks here costs the build its third reader alone
        got.update(state=fault, why=_clean_why("%s: %s" % (type(e).__name__, e)))
    try:
        path = Path(out)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(".%s.%d" % (path.name, os.getpid()))
        tmp.write_text(json.dumps(got, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except (OSError, ValueError) as e:
        print("build-review: the third reader's receipt was not written (%s)" % e, file=sys.stderr)
    said = ("ran (%s, %.0f s): %s" % (got["observed_model"] or got["model"], got["seconds"], out) if got["ran"] else
            "did not run (%s: %s): the round is its two readers'" % (got["state"], got["why"] or "no words"))
    print("build-review: third-reader %s" % _utf8(said))
    return 0
