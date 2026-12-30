"""check's --ci road; internal, never a second command. No caller's whole suites run on this machine once the repo
declares CI (checks-ci-only, 2026-12-22; the owner: "all sessions should run any massive checks via CI by default";
six whole suites at once had put a Mac at load 70 to 250, one of them a fallback that outlived its session by two hours). So a
road with no verdict ends one of three ways, its reason in <out>/ci-unavailable:

  75 (NO_ANSWER)  CI gave no verdict (the --ci-wait window, gh gone quiet, no PR, a job GitHub never started, a bug
                  here): check says `PENDING CI — <why>` and exits 75, neither a pass nor a red.
  77 (NO_ROAD)    this checkout has no CI road at all (NoRoad: a confidential or guarded scope main's CI does not
                  answer for, no pull_request workflow, an origin that is not GitHub, no required checks, or a branch that
                  switches the CI provider): check runs its local line, the only check it has. `check_ci.py road <checkout>` answers the same question with nothing run.
  78 (UNFIT)      the checkout's own state keeps CI from judging it (Unfit: uncommitted work, not a claude/* branch, a
                  branch already landed, no gh): waiting changes nothing, so check refuses, naming what to do first.

--builder (CHECK_CI_BUILDER, a vendor build's check; builder-ci-only, 2026-11-28) was the first caller under this rule
and keeps its own words: its `PENDING CI` line says the queue looks at CI again by itself (76 here, 75 from check). Why:
a vendor build's fallback to the local line took hours on a loaded node and failed on main's own reds
(the issue loop's S2 and S5 builds, 2026-11-27). A refused gh read on the road is tried again (patient) before it reads
PENDING. A local input that already failed on this tree is a red, FAILED, whatever CI then says, for every caller. No "main's red" excuse: a red on a suite main's nightly fails too stays this branch's (issue
[builder-main-reds]: check-linux runs only the suites a change reaches, so "a suite the change does not reach" is
never a red one).

A PR GitHub reads DIRTY (it conflicts with main) runs no CI (dirty-pr-ci-wait, 2026-12-03: four issue-loop runs each
waited out the 120-minute window on one, then ran the whole line locally until their lifetime cut them). check reads the
PR's REST mergeable_state (before a push a read of its own, where one that does not answer is no DIRTY and main's road
goes on; in the wait, the head read's own reply) and says it at
once, never after the window: where main moved and the PR
reads DIRTY before any push (a ready PR, or under --ci-no-merge when the PR already holds this head), or where it reads DIRTY with no required context reported yet and this head
lacks the fetched main on two PR probes a minute or more apart (GitHub computes the state after a push, so a head that holds
main reads past a stale DIRTY, and a second probe past one read just as main moved on).
Where the caller owns the branch (the PR carries check's mark, a hold note, or /finish's curation, and is no unheld
launch, whose armed automerge would land a new head unreviewed; its head is in this checkout), check takes main once
and waits on the new head: a /finish-curated PR is rebased onto origin/main and pushed with a lease on the head it read;
a build's PR merges main, its own road (a rebase would rewrite the checkpoints build-review's prepare proves against
its raw backup). A conflict is aborted and named, FAILED. Under --ci-no-merge (the curated tip /finish and the build
loop rebase themselves) a clean moved head starts as it stands without merging main, and a DIRTY PR (at the start on
the same head, or in the wait) is `FAILED main moved; …` at once. Anyone else's PR is no verdict (PENDING)
with the DIRTY reason named; a vendor build never rebases a /finish-curated PR (PENDING, as on main).
A required run cancelled whole (every non-green job cancelled by a person or a newer run, or before any step ended:
check-linux's suites, their logs empty) is no verdict either, never FAILED: no CI verdict, said as such once every
other required context has ended (PENDING; builder-ci-only's landing found
it, 2026-12-02). When every red was cancelled before any step ended, check reruns each linked Actions run's failed
jobs once and keeps waiting inside the same window. A second unrun cancel or a refused rerun is no
verdict; a job that ran before cancellation is never rerun. A job GitHub cancelled past its timeout-minutes
(its annotation says so) stays a red.
Under --ci-pending (CHECK_CI_PENDING, an unattended finish's window in seconds from check's start, CHECK_CI_T0;
finish-two-phase S1) the wait ends at that window, and once the head is pushed with its PR open (complete() entered) a
CI with no answer (the window, a refused or timed-out read, a caught error of this helper's own) ends the summary `PENDING CI —
<why>: local inputs passed, the head's verdict is owed` and exits PENDING, which check turns into its 4: GitHub answers
on that head whoever waits. A red read inside the window, CI's or a local input's, is FAILED as before; a required job
GitHub never started, a DIRTY PR, a run cancelled whole and a red whose judgement the window cut owe no verdict by
themselves: they read as any other no-answer (75), as every no-answer before the push does.

All subprocess output is captured: a refused remote may echo credentials. Only check names and
failed CI log lines are printed. A CI green never populates the local pass memory (different hosts).
"""
import calendar
import contextlib
import fcntl
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import check_quality
import core_path
import ghpoll
import planmerge

MARK = "<!-- wharf-runs check --ci -->"
CI_ASKED = "ci-asked"
# ci-churn S1 (2026-12-13; the owner: "patches should only run affected tests, not everything. Finish runs everything
# anyways"): an ask is a round unless /finish's marker or --ci-full says full. A round labels the PR ci-round before its
# push; check-linux then runs only the suites the change since an earlier judged head reaches and posts ROUND_CTX, a
# status no rule requires, so a round green never lands a PR: a mistake stalls at finish. A round wait takes ROUND_CTX
# where the head has it, else the required Linux context (a PR whose check-linux.yml predates S1 ignores the label and
# judges the whole scope, which a round accepts). A full ask takes the label off before a push of its own; /finish
# pushes before its check, so its `pr ask-ci --full` takes it off first, and its check says --ci-full.
CI_ROUND = "ci-round"
ROUND_CTX = "check-linux: round"
# The Mac's half (mac-rounds-lighter): a round that leaves suites out is `check (round)`, which no rule requires, never
# `check`. .github/ci/round.py looks for the next line, as it is, in main's copy before it lets a round be lighter.
MAC_ROUND_CTX = "check (round)"
LINUX_CTX = "ci/circleci: check-linux"
ROUND_CTXS = {LINUX_CTX: ROUND_CTX, "check": MAC_ROUND_CTX}   # a required context, and what stands for it in a round
FINISHING_TTL = 2 * 3600   # wharf's checkpoint hook's: an older /finish marker is an abandoned finish
CI_ASKED_PIN = "<!-- ci-asked: %s -->"
CI_ASKED_PIN_LINE_RE = re.compile(r"<!-- ci-asked: ([0-9a-f]{40,64}) -->")
OWNED_HEADS_MAX = 20   # dispatch-queue's OWNED_HEADS_MAX / pr's READY_HEADS_MAX
AF_STATE_RW_LOCK = "autofinish.json.rw.lock"   # shared flock beside autofinish.json (pr, check_ci, autofinish-run)
CURATED = "curated by `/finish`"
# check owns this explicit list: CI has no private word list and no overlay marker. Match contract commands
# exactly, never infer local work from a filename. These cheap commands run beside CI: the
# publish gate, the core's overlay_refs lint, whose name kind reads the caller's marker (coding-deps-test),
# lighthouse's private-name scan, which reads the overlay's own list (coding-scope S4), and
# 220labs.dev's private-word scan, which reads helloworld's word list (private-word-scan, 2026-11-27).
LOCAL_COMMANDS = ("python3 modules/helloworld/bin/helloworld check . --ref HEAD",
                  "python3 modules/regatta/tests/overlay_refs.py .",
                  "python3 modules/lighthouse/libexec/private_names.py .",
                  "python3 scripts/private_words.py")


def _knob(name, default):
    """Seconds from the environment (the suites' knob), the default on anything that does not read."""
    try:
        values = tuple(float(v) for v in (os.environ.get(name) or "").split())
    except ValueError:
        values = ()
    return values if values and all(v >= 0 for v in values) else default


# --builder's bound on each local-input command, from its start (builder-ci-only: the lint read as 25 to 90 min was
# the CI wait it ran beside, as its time was stamped once that wait ended; it takes seconds). Past it the command is
# stopped and the check is PENDING, never a red nor a pass.
LOCAL_BOUND = _knob("CHECK_CI_LOCAL_BOUND", (1800.0,))[0] or 1800.0
NO_ANSWER, NO_ROAD, UNFIT = 75, 77, 78   # the module's header: check reads the reason in ci-unavailable
PENDING = 76   # check_ci's own: check says nothing more and exits 75 (EX_TEMPFAIL)
REFUSED_TRIES = 3   # refused gh reads in a row tried again on the road (patient)
# On the road (--builder's alone until checks-ci-only, 2026-12-22): a refusal that clears by itself (GitHub's rate limits, an HTTP 5xx, the network) is waited out
# while the --ci-wait window lasts, never counted against REFUSED_TRIES (vendor-ci-wait, 2026-12-15: of the stall alerts
# of 2026-12-01..15 that quoted PENDING CI, most named `gh pr checks` or `gh pr view` refused on a rate limit, each a
# vendor build ended PENDING and requeued for half an hour although GitHub answered again within minutes). An
# unclassified refusal keeps REFUSED_TRIES, then PENDING with its cause, as an auth one does that is no blip
# (SignInRefused). A rate limit pauses longer: GitHub's secondary limits ask a minute or more, and a quicker
# poll only feeds it
TRANSIENT_REFUSALS = ("rate limit", "server error", "network")
REFUSED_SHAPE_RE = re.compile(r"^command refused: gh .*\(exit -?\d+, ([a-z ]+)(?:, HTTP \d{3})?\)$")
# s a sign-in refused in the middle of a check is waited out, refusals in a row, inside the --ci-wait window
# (ci-wait-auth-blip, 2026-12-24: two builds ended PENDING on one after hours of answered reads, and lost 40 to 90 min
# to the requeue). A Linux builder's sign-in is renewed by its queue sweep (dispatch-rc's builder_gh_refresh), so one
# whose token expires mid-build is refused until the next sweep
AUTH_BOUND = _knob("CHECK_CI_AUTH_BOUND", (900.0,))[0]


# One call's timeout, and the pauses before a timed-out call is tried again (the last repeats).
CALL_TIMEOUT = _knob("CHECK_CI_CALL_TIMEOUT", (60.0,))[0] or 60.0
# Each call of the ci-asked cleanup a check runs as it ends without a verdict (a signal, a refusal, an early exit):
# bounded, so a dying check never hangs on GitHub (ci-asked-sticks, logbook 2643).
UNASK_TIMEOUT = _knob("CHECK_CI_UNASK_TIMEOUT", (15.0,))[0] or 15.0
BACKOFF = _knob("CHECK_CI_BACKOFF", (15.0, 30.0, 60.0))
RATE_BACKOFF = _knob("CHECK_CI_RATE_BACKOFF", (60.0, 120.0, 300.0))
RATE_PAUSE_MAX = _knob("CHECK_CI_RATE_PAUSE_MAX", (float("inf"),))[0]   # the suites' cap on run()'s one wait
# The wait's cadence (ghpoll.cadence says each one); one knob pins the polls for clock-driven suites.
POLL, POLL_END, POLL_TAIL, STATUS_PROBE, POLL_JITTER, HEAD_PROBE = ghpoll.cadence(_knob)
# A hosted job queued this long with no runner never started (hosted-ci-never-blocks): GitHub's pool gives one a
# runner in seconds. A self-hosted queue is our runners' own load and is waited for (the core's job_not_started).
QUEUE_BOUND = _knob("CHECK_CI_QUEUE_BOUND", (600.0,))[0]
QUEUE_PROBE = 120.0   # s between reads of a pending required job's queue: a read per row, kept rare
REBASE_TIMEOUT = 600.0   # a long branch's rebase on a loaded laptop; one past it is no answer, never a conflict
# s between the ready road's reads of an UNKNOWN merge state: GitHub computes it lazily after main moves, so a first
# read is often UNKNOWN (docs/stuck-ships-2026-10-31/evidence.md: 46 of 49 PRs at one read); two more reads, then as before
MERGE_STATE_RETRY = _knob("CHECK_CI_MERGE_STATE_RETRY", (5.0,))[0]
WHOLE_START_S = _knob("CHECK_CI_WHOLE_START_S", (60.0,))[0]   # a full ask's wait for the run a label's removal starts
UNSURE_STATES = ("", "UNKNOWN")   # mergeable_state not computed yet: no DIRTY and no clean either
PR_FRESH = 15.0   # s a PR answer stays fresh enough to confirm a conflict: the checks read after it may be waited out
DIRTY_PROBE = 60.0   # s between fetches that judge a DIRTY read in the wait; two in a row confirm it (a stale one)
GREEN = ("success", "skipped", "neutral")
TERMINAL = {"pass", "fail", "cancel", "skipping"}
PAGES = 10   # a history listing past 1,000 rows reads as not read: the red stands
RUN_RE = re.compile(r"/actions/runs/(\d+)(?:/job/(\d+))?")


WAIT_EXPIRED = "no CI verdict within --ci-wait"


class Unavailable(Exception):
    pass


class NoRoad(Unavailable):
    """This checkout has no CI road, whenever it is asked: its local line is the only check it has. Raised only for a
    lasting property of the repo, never for a call that did not answer (that is no verdict, PENDING)."""


class Unfit(Unavailable):
    """The checkout's own state keeps CI from judging it, and only the caller can change it: check refuses."""


class HeadMoved(Unavailable):
    """A pushing ask that read the PR's live head and found the push could not land: no label or pin was written."""


class Timeout(Unavailable):
    """A call that did not answer in time: the one transient failure (a swapping laptop's gh, #648's
    landing, 2026-11-10). Refused commands, unreadable answers, auth errors and the rest stay final, bar
    the refused gh reads on the road, tried REFUSED_TRIES times in a row or waited out by their shape (patient)."""


class Deadline(Unavailable):
    """The --ci-wait window ended before a call started: propagated past non-fatal API catchers like Timeout."""


class WaitedOut(Deadline):
    """The --ci-wait window ended while patient() waited out a refusal that clears by itself (TRANSIENT_REFUSALS, or a
    sign-in's blip): the
    window's end, as a Deadline is to every reader, its words the refusal's (vendor-ci-wait's landing review: raised as a
    plain refusal, a cancelled run's red stood FAILED where the window's end leaves it PENDING)."""


class SignInRefused(Unavailable):
    """GitHub refused the sign-in of a gh read, in words that name no missing permission: a blip where an earlier read
    of this check was answered (patient). A write's refusal is never one: it may not be tried twice."""


class RateLimited(Unavailable):
    def __init__(self, why, pause):
        super().__init__(why)
        self.pause = pause


class Dirty(Unavailable):
    """The PR reads DIRTY and GitHub runs no CI for it: no verdict will come, so no wait (dirty-pr-ci-wait)."""


class PushUncertain(Unavailable):
    """A lease push timed out and ls-remote could not answer whether it landed: keep the rebase."""


TIMED_OUT_RE = re.compile(r"exceeded the maximum execution time", re.I)   # GitHub's words on a job past timeout-minutes
RED_LINE_RE = re.compile(r"FAIL|error|Error|Assertion|Traceback|not ok|expected|fatal:")
# A job log's line as Actions stores it: the API's has its stamp alone, `--log-failed` puts the job and step before it
STAMP = r"\ufeff?(?:\d{4}-\d\d-\d\dT[\d:.]+Z ?)?"
STAMP_RE = re.compile("^" + STAMP)
FAILED_LINE_RE = re.compile(r"^(?:([^\t]*)\t[^\t]*\t)?" + STAMP + "(.*)$")
ESCAPES_RE = re.compile(r"(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
# a workflow step's own script, which Actions echoes into the whole job's log: no output of it
ECHOED_RE = re.compile(r"^##\[group\]Run .*?^##\[endgroup\]", re.M | re.S)
# a shell suite's case line, or unittest's -v
CASE_RE = re.compile(r"(?:ok|not ok|FAIL|PASS|skip)\b.*\w|test\w* \(")
PASSED_RE = re.compile(r"ok\b|test\w* \(.*\.\.\. ok$")   # a passing case's words are no failure's
FAILED_RE = re.compile(r"(?:FAIL|not ok)\b|ERROR: |##\[error\]")   # a failure's own line, before loose words
# excerpt-only passes, pytest -v's `<id> PASSED [ 9%]` and xdist's `[gw0] [ 9%] PASSED <id>` too; keep PASSED_RE for job_words
EXCERPT_PASSED_RE = re.compile(r"PASS\b|--- PASS:(?:\s|$)|(?:\[gw\d+\] (?:\[ *\d+%\] )?)?PASSED\s"
                               r"|\S+\.py::.* PASSED(?:\s+\[ *\d+%\])?$")
EXPLICIT_RE = re.compile(r"--- FAIL:(?:\s|$)|FAILED ")   # extra explicit failure leaders alongside FAILED_RE
CI_RECORD_RE = re.compile(r"^([^\t\r\n\u2028\u2029]*)\t[^\t\r\n\u2028\u2029]*\t" + STAMP)
# share.sh's lines, which last_case reads: a pooled command says `started`, and its log comes whole once it ended
SHARE_STARTED_RE = re.compile(r"=== started (\S+)$")
SHARE_ENDED_RE = re.compile(r"=== (?:rc=\d+ \d+s$|\S+ ended with no end file)")
SHARE_NOTE_RE = re.compile(r"=== (?:commands|scope): ")
SHARE_DONE_RE = re.compile(r"=== the [\w' ]+: \d+ failed\b")   # its closing table follows: `PASS 3s  <id>` is no case
# a cancelled share's stop_pool (`===`), and the suites' own TERM traps (`==`: each lane or part, an ended one too)
SECTION_RE = re.compile(r"=== (\S+) \((interrupted|ended)\)$")
PART_RE = re.compile(r"== (\S+) \((?:interrupted(, the rest)?|cut short)\)$")
# unittest leaves its line open while a case runs (`test_x (…) ... `, or its row of marks): the next header lands on it
OPEN_LINE_RE = re.compile(r"(\. ?|^[.sFExu]+)(={2,3} \S+ \((?:interrupted(?:, the rest)?|cut short|ended)\)|"
                          r"=== rc=\d+ \d+s)$", re.M)
CUT_RE = re.compile(r"##\[error\](?:The operation was cancell?ed|.*has timed out after \d+ min|.*exceeded the maximum "
                    r"execution time)", re.I)   # the runner's own closing words, never a case's that quotes them
# gh's own last line: `gh: HTTP 404` (the log's blob is not there), `gh: Not Found (HTTP 404)`
NO_LOG_RE = re.compile(r"^gh: .*\bHTTP (404|410)\b", re.M)
API_RED_LINES = 20   # a whole job's log quotes its last ones: --log-failed gives the failed step alone
RUN_LOG_JOBS = 5   # jobs of a run-link red whose logs are read one by one


def _decode_pipe(data: bytes, newline: "str | None") -> str:
    with io.TextIOWrapper(io.BytesIO(data), newline=newline) as reader:
        return reader.read()


def failure_line(line: str) -> bool:
    """Shared failure predicate on stripped text; a passing case's description is no failure."""
    s = line.strip()
    return bool((RED_LINE_RE.search(s) or FAILED_RE.match(s)) and not PASSED_RE.match(s))


def excerpt_failure(line: str) -> tuple:
    """Return (matched, explicit) for CI indices and local logs, rejecting PASS, Go --- PASS: and pytest PASSED."""
    s = ESCAPES_RE.sub("", line).strip()
    if not failure_line(s) or EXCERPT_PASSED_RE.match(s):
        return False, False
    return True, bool(FAILED_RE.match(s) or EXPLICIT_RE.match(s))


def _match_lines(lines: list, *, mask_echoed: bool = False) -> list:
    cleaned = [ESCAPES_RE.sub("", s) for s in lines]
    if mask_echoed and cleaned:
        cleaned = ECHOED_RE.sub(lambda m: "\n" * m[0].count("\n"), "\n".join(cleaned)).split("\n")
    return [[i, exp] for i, s in enumerate(cleaned) for ok, exp in (excerpt_failure(s),) if ok]


def failure_line_indices(log: str, *, mask_echoed: bool = False) -> list:
    """Matched [line_index, explicit] pairs in source order, ignoring ANSI escapes and skipping CI parsing."""
    return _match_lines(log.splitlines(), mask_echoed=mask_echoed)


def _valid_failure_index(data: object, line_count: int) -> "list | None":
    if not isinstance(data, list) or type(line_count) is not int or line_count < 0:
        return None
    pairs, prev = [], -1
    for item in data:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return None
        pos, explicit = item
        if type(pos) is not int or type(explicit) is not bool or pos <= prev or pos >= line_count:
            return None
        pairs.append([pos, explicit])
        prev = pos
    return pairs


def read_failure_index(path: object, line_count: int) -> "list | None":
    """Read and validate a ci-NN.failures JSON index; None when missing, unreadable or invalid."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return _valid_failure_index(data, line_count)


def _trim_outer(raw: str) -> str:
    stripped = raw.strip()
    if not stripped:
        return ""
    start = raw.find(stripped)
    end = start + len(stripped)
    while start > 0 and raw[start - 1] in " \t":
        start -= 1
    while end < len(raw) and raw[end] in " \t":
        end += 1
    return raw[start:end]


def index_failed_log(raw_log: str, scrub: object, expected_lines: int) -> "list | None":
    """Return [[display_line, explicit], ...] for a raw `--log-failed` capture, or None on misalignment."""
    trimmed = _trim_outer(raw_log)
    if not trimmed:
        return [] if expected_lines == 0 else None
    records = trimmed.split("\n")
    groups, pos, last = {}, 0, len(records) - 1
    for rec_i, rec in enumerate(records):
        if rec_i < last and rec.endswith("\r"):
            rec = rec[:-1]
        first, sep, rest = rec.partition("\r")
        m = CI_RECORD_RE.match(first)
        job, payload = (m[1].lstrip("\ufeff"), first[m.end():] + sep + rest) if m else (None, rec)
        cleaned = scrub(ESCAPES_RE.sub("", payload)).replace("\r", "\n")
        bucket = groups.setdefault(job, [])
        for line in (cleaned + "\n").splitlines():
            bucket.append((pos, line))
            pos += 1
    if pos != expected_lines:
        return None
    matches = [[bucket[rel][0], exp] for bucket in groups.values()
               for rel, exp in _match_lines([line for _, line in bucket], mask_echoed=True)]
    matches.sort(key=lambda pair: pair[0])
    return matches


def index_api_logs(entries: list, scrub: object, expected_lines: int) -> "list | None":
    """Return [[display_line, explicit], ...] for API fallback job bodies, or None on misalignment."""
    matches, offset = [], 0
    for name, body in entries:
        offset += len((scrub("== job %s" % name) + "\n").splitlines())
        body_lines = (scrub(body) + "\n").splitlines()
        matches += [[offset + rel, exp] for rel, exp in _match_lines(body_lines, mask_echoed=True)]
        offset += len(body_lines)
    return matches if offset == expected_lines else None


def unrun_cancel(job: object) -> bool:
    """A job cancelled before any step ended: no test ran, so no verdict whatever cancelled it."""
    if not isinstance(job, dict) or job.get("status") != "completed" or job.get("conclusion") != "cancelled":
        return False
    return not any(isinstance(st, dict) and st.get("conclusion") in ("success", "failure")
                   for st in job.get("steps") or ())


def dirty_why(number: object) -> str:
    return "PR #%s reads DIRTY: it conflicts with main, and GitHub runs no CI for it" % number


def _transient_wait(e: Unavailable) -> bool:
    return isinstance(e, (Timeout, Deadline)) or str(e) == WAIT_EXPIRED


def refused_shape(e: BaseException) -> "str | None":
    """The fixed shape (refused_why's) of a refused gh call's Unavailable, or None: a timeout, a git call, no shape."""
    m = REFUSED_SHAPE_RE.match(str(e)) if isinstance(e, Unavailable) and not isinstance(e, Timeout) else None
    return m[1] if m else None


# Fixed shapes for a refused gh call (vendor-pending-retry, 2026-12-05): rate limit before auth (GitHub's primary and
# secondary rate limits answer HTTP 403), never a slice of stderr itself, which may hold a token, URL or scope name.
GH_REFUSALS = (
    ("rate limit", re.compile(
        r"rate limit|abuse detection|too many requests|\bhttp(?:/\d+(?:\.\d+)?)?\s+429\b", re.I)),
    ("auth", re.compile(
        r"gh auth login|not logged into|authentication failed|bad credentials|requires authentication"
        r"|(?<!\.)\b(?:invalid|expired|revoked)\s+(?:oauth\s+|access\s+)?token\b"
        r"|\btoken\s+(?:is\s+|was\s+|has\s+(?:been\s+)?)?(?:invalid|expired|revoked)\b"
        r"|insufficient[_ ]scopes|resource not accessible"
        r"|saml enforcement|\bhttp(?:/\d+(?:\.\d+)?)?\s+40[13]\b", re.I)),
    ("server error", re.compile(
        r"\bhttp(?:/\d+(?:\.\d+)?)?\s+5\d\d\b|bad gateway|service unavailable|gateway timeout"
        r"|internal server error|something went wrong while executing your query", re.I)),
    ("network", re.compile(
        r"error connecting to|could not resolve host|no such host|connection refused"
        r"|connection reset|tls handshake timeout|i/o timeout|network is unreachable", re.I)),
)
# An auth refusal that says what the sign-in lacks: the same token is refused again, so it is no blip
NO_PERMISSION_RE = re.compile(
    r"resource not accessible|insufficient[_ ]scopes|required scopes|needs the .{1,80} scope|must have admin rights"
    r"|\bsaml\b", re.I)
AUTH_STATUS_RE = re.compile(r"\bhttp(?:/\d+(?:\.\d+)?)?\s+(4\d\d)\b", re.I)


def gh_refusal(stderr: object) -> object:
    """A fixed shape for gh's refusal from STDERR, or None: stderr itself is never echoed."""
    text = str(stderr or "")
    if not text:
        return None
    for shape, pat in GH_REFUSALS:
        if pat.search(text):
            return shape
    return None


def refused_why(args: tuple, returncode: int, stderr: object = "") -> str:
    """A refused command's Unavailable message: the call words, exit code, and gh's fixed refusal shape when known, an
    auth one with the last HTTP status gh said (401 or 403 tells a refused sign-in from a refused request)."""
    shape = gh_refusal(stderr) if args and Path(str(args[0])).name == "gh" else None
    if shape:
        status = AUTH_STATUS_RE.findall(str(stderr)) if shape == "auth" else ()
        if status:
            shape += ", HTTP " + status[-1]
        return "command refused: %s (exit %d, %s)" % (ghpoll.call_words(args), returncode, shape)
    return "command refused: %s (exit %d)" % (ghpoll.call_words(args), returncode)


def refusal(args: tuple, returncode: int, stderr: object = "") -> Unavailable:
    """The exception a refused command raises: SignInRefused for a gh read whose sign-in alone was refused."""
    why = refused_why(args, returncode, stderr)
    blip = (refused_shape(Unavailable(why)) == "auth" and ghpoll.is_read(args)
            and not NO_PERMISSION_RE.search(str(stderr or "")))
    return SignInRefused(why) if blip else Unavailable(why)


def internal(e: BaseException) -> str:
    """An exception check_ci did not expect, as its type and where it was raised (`KeyError at check_ci.py:<n> in
    hold`), never its message, which may hold a remote URL. The innermost frame in this module's own files,
    so a json or subprocess frame never stands for the line of ours that called it."""
    frames = traceback.extract_tb(e.__traceback__)
    root = Path(__file__).resolve().parents[1]
    ours = [f for f in frames if root in Path(f.filename).resolve().parents]
    f = (ours or frames or [None])[-1]
    where = " at %s:%d in %s" % (Path(f.filename).name, f.lineno, f.name) if f else ""
    return "internal error: %s%s" % (type(e).__name__, where)


def url_pr(text: "str | None") -> "int | None":
    """The PR number in the URL `gh pr create` prints, or None."""
    m = re.search(r"/pull/(\d+)\b", text or "")
    return int(m[1]) if m else None


def wip_title(branch):
    """Match checkpoint's WIP titles, which helm reads as a running build."""
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1]).replace("-", " ")
    return "WIP: " + (topic or branch)


def _pin_of(line: str) -> "str | None":
    """The sha a body line pins, read as check-linux.yml's jq reads it: split on "\n", one trailing "\r" dropped."""
    m = CI_ASKED_PIN_LINE_RE.fullmatch(line[:-1] if line.endswith("\r") else line)
    return m.group(1) if m else None


def ask_pin(body: object) -> "str | None":
    """The newest pinned head SHA in a PR body's `<!-- ci-asked: <sha> -->` line, or None."""
    pins = [p for p in map(_pin_of, str(body or "").split("\n")) if p]
    return pins[-1] if pins else None


def strip_ask_pin(body: object) -> str:
    """Return BODY with standalone `<!-- ci-asked: <sha> -->` lines removed; a body holding none is returned as it is."""
    lines = str(body or "").split("\n")
    if not any(map(_pin_of, lines)):
        return str(body or "")
    kept = []
    for ln in lines:
        if _pin_of(ln):
            while kept and not kept[-1].strip():
                kept.pop()
            continue
        kept.append(ln)
    while kept and not kept[0].strip():
        kept.pop(0)
    return "\n".join(kept).rstrip()


def set_ask_pin(body: object, head: str) -> str:
    """Return BODY with any old `<!-- ci-asked: ... -->` line replaced by one pinning HEAD."""
    cleaned = strip_ask_pin(body)
    pin = CI_ASKED_PIN % head
    return (cleaned + "\n\n" + pin) if cleaned else pin


class CI:
    def __init__(self, wt, out, minutes, merge_main):
        self.wt, self.out = Path(wt), Path(out)
        self.minutes, self.merge_main = minutes, merge_main
        # the --ci-wait window in seconds; CHECK_CI_WAIT_S stands in for the suites (minutes are too long for a case),
        # as check's CHECK_PENDING_SECONDS does for --ci-pending
        self.window_s = _knob("CHECK_CI_WAIT_S", (minutes * 60.0,))[0]
        self.slug = None
        self.deadline = None
        self.local_head = None
        self.quality_checked = None
        self.ci_passed = 0
        self.defer_failure = False
        self.failure = None
        self.existing_red = False
        self.skip = [c for c in os.environ.get("CHECK_CI_SKIP", "").splitlines() if c.strip()]
        self.started = time.monotonic()   # check() sets it again at its start
        self.window_end = None   # wait()'s deadline, kept for the reads that confirm its verdict
        self.common = None   # the core, from fence(); _core() loads it for a caller that skipped check()
        self.queue_probed = None
        self.builder = bool(os.environ.get("CHECK_CI_BUILDER"))
        self.on_road = False   # CI is this branch's road: check()'s gates are behind it
        self.jobs = []   # complete()'s local inputs: a signal to this helper stops their groups too (main())
        self.refused = 0   # refused gh reads tried again on the road (patient)
        self.read_answered = False   # a gh read of this check was answered: its sign-in worked
        self.auth_since = None   # when the sign-in refusals in a row began, on the monotonic clock (patient)
        self.rate_waited = False   # one rate-limit wait for the whole CI road, never an outer retry loop
        self.polls = ghpoll.Polls(self.rest_read)
        self.pr_merge_state = None   # same_head's PR also answers the wait's conflict probe
        self.pr_read_at = 0.0   # when that PR answered, on the monotonic clock
        self.local_red = []   # complete()'s local inputs that exited non-zero by themselves within their bound: a red
        self.dirty_probed = None
        self.head_unread = False   # the wait's red was told although its last PR read did not answer
        self.dirty_unsure = False   # the last probe could not tell (UNKNOWN, or main's tip unread)
        self.dirty_since = None   # the head a first probe found DIRTY and lacking main: a second probe confirms it
        self.skipped_said = False
        self.retaken = False   # main taken once on a DIRTY PR; a second DIRTY read is no further retake
        self.void_cancels = {}   # (head, name, bucket, link, attempt) -> "<name> (run <id>)", judged once per head
        self.cancel_jobs = {}   # the jobs behind each cached void cancel, for the narrower unrun-only rerun
        self.whole_starts = set()   # heads whose whole Mac share this run started again
        self.cancel_reruns = {}   # (head, run_id) -> attempt requested once; stale cancelled rows keep waiting
        self.run_attempts = {}   # run_id -> run_attempt from run_going, so a fast rerun misses void_cancels
        self.local_all_passed = False   # complete()'s local inputs all exited 0, set once its whole fold ran
        self.red_judging = False   # a required red read, its void-cancel judgement still going: no ci-local-passed
        self.local_commands_seen = []   # complete()'s local inputs: the UNRUN lines leave them out
        self.pushed = False   # confirmed publication: the head is on GitHub with its PR open, so CI answers on it
        self.pushed_head = ""
        self.live_ready_head = ""   # head on origin of an open ready PR (waited/published), so its ask owes CI
        self.pending = None   # --ci-pending's window end, on the monotonic clock; None: the flag is off
        self.dirty_read = False   # a DIRTY read on the PR since complete() last entered: no verdict owed, no PENDING
        self.pr_draft = False   # PR is still a draft (pr ready failed or not yet called): GitHub runs no CI on it
        self.no_verdict_end = False   # CI cancelled whole or never started ended the wait: no verdict owed
        self.ci_green = False   # CI already answered green on this head (reused or wait() 0) before any later stop
        self.asked_ci = False   # this run added ci-asked and clears it once wait() returns a verdict
        self.asked_head = None   # the head SHA this run's ask pinned (unask_ci leaves a newer head's ask alone)
        self.asked_heads = set()   # every head this run asked for (retake adds a new head before push)
        self.asked_pre_heads = set()   # pre-push remote heads where ci-asked was absent: partial label adds still clear
        self.asked_pr = None   # the PR number of that ask: release_ask() clears it on an end that owes no verdict
        self.ask_label_ensured = False
        self.active_proc = None   # in-flight subprocess in _run_once(), stopped on signal before release_ask()
        self.reds = []   # red_rows()' rows not yet in the summary, said by stop() where a signal ends the reading
        self.round = self.round_asked()
        self.had_round = False   # check() reads the PR's ci-round label before hold() rewrites its labels
        self.head_moved = False   # set when wait() exits on same_head() False: never strip a newer push's ci-asked
        if os.environ.get("CHECK_CI_PENDING"):
            try:
                secs, t0 = float(os.environ["CHECK_CI_PENDING"]), float(os.environ.get("CHECK_CI_T0") or 0)
            except ValueError:
                secs, t0 = 0.0, 0.0
            self.pending = time.monotonic() + max(0.0, secs - (time.time() - t0 if t0 else 0.0))

    def run(self, *args, ok=(0,), timeout=None, raw=False, cleanup=False):
        try:
            return self._run_once(*args, ok=ok, timeout=timeout, raw=raw, cleanup=cleanup)
        except RateLimited as e:
            # Only reads are replayed (gh's multi-request writes may have partially landed), and a cleanup call never
            # waits: neither may spend the one wait or sleep before it is refused anyway.
            if self.rate_waited or cleanup or not ghpoll.is_read(args):
                raise
            self.rate_waited = True
            end = min(d for d in (self.deadline, self.window_end,
                                  self.pending if self.on_road else None,
                                  self.started + self.window_s) if d is not None)
            pause = min(e.pause, RATE_PAUSE_MAX)
            if pause >= end - time.monotonic():
                # the window ends on a rate limit: named as one, as patient()'s WaitedOut is (vendor-ci-wait)
                raise WaitedOut(str(e)) from None
            print("check: GitHub rate limit; waiting once for %ds" % round(pause), flush=True)
            time.sleep(pause)
        return self._run_once(*args, ok=ok, timeout=timeout, raw=raw, cleanup=cleanup)

    def _run_once(self, *args, ok=(0,), timeout=None, raw=False, cleanup=False):
        timeout = CALL_TIMEOUT if timeout is None else timeout
        if not cleanup:
            deadline = self.deadline
            if self.on_road and self.pending is not None:
                # Setup and final verification share the linger, even after complete() cleared wait's deadline.
                deadline = min(d for d in (deadline, self.pending, self.window_end) if d is not None)
            if deadline is not None:
                timeout = min(timeout, deadline - time.monotonic())
                if timeout <= 0:
                    raise Deadline(WAIT_EXPIRED)
        # Only local recovery calls opt out; abort/reset still have their own bounded timeout.
        raw_bytes = args[:3] == ("gh", "run", "view") and "--log-failed" in args
        proc = None
        try:
            proc = subprocess.Popen(args, cwd=self.wt, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=not raw_bytes, stdin=subprocess.DEVNULL, start_new_session=True,
                                    env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GH_PROMPT_DISABLED="1",
                                             **({"GH_DEBUG": "api"} if args[0] == "gh" else {})))
            self.active_proc = proc
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.stop_local(proc)
            raise Timeout("command could not answer: %s (timed out)" % ghpoll.call_words(args)) from None
        except OSError as e:
            if proc is not None and proc.returncode is None:
                self.stop_local(proc)
            raise Unavailable("command could not answer: %s (%s)" % (ghpoll.call_words(args), type(e).__name__)) from None
        finally:
            if proc is not None and self.active_proc is proc:
                self.active_proc = None
        if raw_bytes:
            if isinstance(stdout, bytes):
                stdout = _decode_pipe(stdout, "")
            if isinstance(stderr, bytes):
                stderr = _decode_pipe(stderr, None)
        p = subprocess.CompletedProcess(args, proc.returncode, stdout, stderr)
        ghpoll.record_reply(args, p.stdout, self._core)
        if args[0] == "gh" and p.returncode:
            pause = ghpoll.rate_pause(p.stdout + "\n" + p.stderr, time.time())
            if pause is not None:
                raise RateLimited(refused_why(args, p.returncode, "rate limit"), pause)
        if p.returncode not in ok:
            # the call, exit code and fixed gh shape only: output stays captured (a refused remote may echo credentials)
            raise refusal(args, p.returncode, p.stderr)
        if not p.returncode and ghpoll.is_read(args):
            self.read_answered = True
        return p if raw else p.stdout.strip()

    def patient(self, call, *args, **kwargs):
        """call(*args) again after a timeout, pausing BACKOFF's 15, 30, then 60 s, while the --ci-wait
        window lasts (wait()'s deadline, kept after it for the head check that confirms a green; else
        --ci-wait from check's start); past it, the timeout stands
        and the check has no verdict. Only idempotent calls come here: reads (pr list, pr view,
        pr checks, the protection API), fetch, and the push of this one head, never forced (a push that
        landed before its timeout answers up to date). PR writes (label create, pr edit, pr create,
        pr ready) are never tried again: one may have landed unseen, and gh's answer to a repeat is unread."""
        tries = 0
        waited_out = None   # the transient refusal this call is waiting out: the window's end says it, not the window
        while True:
            try:
                answer = call(*args, **kwargs)
                self.refused = 0   # an answer ends the run of refusals: only refusals in a row end the road
                self.auth_since = None
                return answer
            except Unavailable as e:
                if isinstance(e, Deadline) and waited_out is not None:
                    raise WaitedOut(str(waited_out)) from None
                # on the road a refused gh read is tried again too, REFUSED_TRIES times in a row, so a blip
                # never ends a check PENDING; one that clears by itself (TRANSIENT_REFUSALS: a rate limit, a
                # 5xx, the network) while the window lasts, as a timeout is (vendor-ci-wait), and a sign-in refused
                # after an answered read for AUTH_BOUND of it (ci-wait-auth-blip): each try starts gh afresh, which
                # reads the sign-in as it then stands
                road = self.on_road and str(e).startswith("command refused: gh ")
                shape = refused_shape(e) if road else None
                blip = road and self.read_answered and isinstance(e, SignInRefused)
                if blip:
                    if self.auth_since is None:
                        self.auth_since = time.monotonic()
                    auth_left = self.auth_since + AUTH_BOUND - time.monotonic()
                    if auth_left <= 0:
                        raise
                transient = blip or shape in TRANSIENT_REFUSALS
                if isinstance(e, RateLimited) and not road:
                    raise   # run() already spent this call's one rate-limit wait; the road reads
                    # it again below while the window lasts, as every transient refusal (vendor-ci-wait)
                if not isinstance(e, Timeout) and not transient and not (road and self.refused < REFUSED_TRIES):
                    raise
                if not isinstance(e, Timeout) and not transient:
                    self.refused += 1
                # a call the window's end cut short is a timeout of the window's making: it keeps the refusal waited out
                waited_out = e if transient else waited_out if isinstance(e, Timeout) else None
                end = next(e for e in (self.deadline, self.window_end, self.started + self.window_s)
                           if e is not None)
                if self.pending is not None:
                    end = min(end, self.pending)
                left = end - time.monotonic()
                if left <= 0:
                    if waited_out is not None:
                        raise WaitedOut(str(waited_out)) from None
                    raise
                steps = RATE_BACKOFF if shape == "rate limit" else BACKOFF
                pause = min(steps[min(tries, len(steps) - 1)], left, *([auth_left] if blip else []))
                print("check: a CI call %s; trying again in %ds" % (
                    "did not answer" if isinstance(e, Timeout) else "was refused (%s)" % shape if transient
                    else "was refused", round(pause)), flush=True)
                time.sleep(pause)
                tries += 1

    def git(self, *args, **kwargs):
        return self.run("git", *args, **kwargs)

    def gh(self, *args, **kwargs):
        return self.run("gh", *args, "--repo", self.slug, **kwargs)

    def data(self, *args, **kwargs):
        try:
            return json.loads(self.gh(*args, **kwargs))
        except ValueError:
            raise Unavailable("CI response did not read: " + ghpoll.call_words(("gh",) + args)) from None

    def rest_read(self, *args, **kwargs):
        p = self.run(*args, ok=(0, 1), **kwargs)
        if p.returncode:
            try:
                status, _, _ = ghpoll.response(p.stdout)
            except ValueError:
                status = None
            if status != 304:
                raise refusal(args, p.returncode, p.stderr)
        return p

    def rest(self, path, timeout=None):
        try:
            data, _ = self.polls.get("repos/%s/%s" % (self.slug, path), timeout)
            if not isinstance(data, dict):
                raise ValueError()
            return data
        except (ValueError, KeyError, TypeError):
            raise Unavailable("CI response did not read: gh api") from None

    def checks(self, number, timeout=None, head=None, names=None):
        try:
            head = head or self.rest("pulls/%s" % number, timeout)["head"]["sha"]
            return ghpoll.checks(self.polls, self.slug, head, timeout,
                                 required=(lambda rows: self.judged_names(names, rows)) if names is not None else None,
                                 status_interval=STATUS_PROBE if names is not None else 0.0, now=time.monotonic)
        except (ValueError, KeyError, TypeError):
            raise Unavailable("CI response did not read: gh api") from None

    def _core(self):
        if self.common is None and core_path.add():
            import common
            self.common = common
        return self.common

    def _api(self, path):
        body = json.loads(self.patient(self.run, "gh", "api", path))
        if not isinstance(body, dict):
            raise ValueError()
        return body

    def never_started(self, row, queued=False):
        """Why the Actions job behind a required row never started on a runner, or "" when it ran, runs, may yet
        run, or the job cannot be read: a red whose job will not read stays a red, never no verdict. A job
        link is that job; a run link (a status a workflow posted) is every job of its run, and only when each
        failed one never started. The judgement is the core's job_not_started (hosted-ci-never-blocks, 2026-11-29),
        its shape alone (no steps, no runner) enough when the annotations are absent or do not read: this road only
        runs the line locally and lands nothing, while pr merge's landing road needs GitHub's words (D1-A)."""
        core = self._core()
        m = RUN_RE.search(str(row.get("link") or ""))
        if not m or not hasattr(core, "job_not_started"):
            return ""
        if queued and m[2] and (self.slug, m[2]) in self.polls.started_jobs:
            return ""   # a job id already seen running cannot have never started; reruns get new ids
        bound = QUEUE_BOUND if queued else None
        try:
            if m[2]:
                jobs = [self._api("repos/%s/actions/jobs/%s" % (self.slug, m[2]))]
            else:
                # a run still going (one job rerun) is hosted CI answering: no judgement on its carried failures
                if not queued and self._api("repos/%s/actions/runs/%s" % (self.slug, m[1])).get("status") != "completed":
                    return ""
                jobs = self._pages("repos/%s/actions/runs/%s/jobs?per_page=100" % (self.slug, m[1]), "jobs")
                # every job of the run that ended other than green: a cancel or a timeout ran (or was someone's
                # choice), so job_not_started reads it "" and it keeps the red (the build review's round 1)
                jobs = [j for j in jobs if isinstance(j, dict)
                        and (j.get("status") != "completed" if queued
                             else j.get("status") == "completed" and j.get("conclusion") not in GREEN)]
            whys = []
            for job in jobs:
                if queued and m[2] and (job.get("status") == "in_progress" or job.get("steps")):
                    self.polls.started_jobs.add((self.slug, m[2]))   # no reuse when judging a terminal red
                notes = ()
                if job.get("status") == "completed" and job.get("conclusion") in ("failure", "startup_failure") \
                        and not job.get("steps") and job.get("id"):
                    try:
                        notes = json.loads(self.patient(self.run, "gh", "api",
                                                        "repos/%s/check-runs/%s/annotations" % (self.slug, job["id"])))
                    except Unavailable as e:
                        if _transient_wait(e):
                            raise
                        notes = ()
                    except ValueError:
                        notes = ()
                    notes = notes if isinstance(notes, list) else ()
                why = core.job_not_started(job, notes, queue_bound=bound)
                # a rerun GitHub never started clears no red an earlier attempt's test made (round 2, 2026-12-01)
                if why and job.get("status") == "completed" and self.earlier_ran(job):
                    why = ""
                if queued and why:
                    return why
                if not queued and not why:
                    return ""
                whys.append(why)
        except Unavailable as e:
            if _transient_wait(e):
                raise
            return ""
        except (ValueError, TypeError, AttributeError):
            return ""
        if not whys:
            return ""
        if queued:
            return next((w for w in whys if w), "")
        return whys[0] if all(whys) else ""

    def void_cancel(self, job: object) -> bool:
        """A cancel that is no verdict on the tree: a job cancelled before any step ended, or one that ran and was
        cancelled by a person or a newer run (check-linux's suites, cancelled whole at once). A job GitHub cancelled past
        its own timeout-minutes (its annotation says it exceeded the maximum execution time) is a red a test made, as
        is a ran-and-cancelled job whose annotations do not read."""
        if unrun_cancel(job):
            return True
        if not isinstance(job, dict) or job.get("status") != "completed" or job.get("conclusion") != "cancelled" \
                or not job.get("id"):
            return False
        if any(isinstance(s, dict) and s.get("conclusion") == "failure" for s in job.get("steps") or ()):
            return False   # a step failed before the cancel (an always() step after it): a red a test made
        try:
            notes = json.loads(self.patient(self.run, "gh", "api",
                                            "repos/%s/check-runs/%s/annotations" % (self.slug, job["id"])))
        except Unavailable as e:
            if _transient_wait(e):
                raise
            return False
        except ValueError:
            return False
        if not isinstance(notes, list):
            return False
        return not any(isinstance(a, dict) and TIMED_OUT_RE.search(str(a.get("message") or "")) for a in notes)

    def earlier_ran(self, job, cancels_too=True):
        """True when an earlier attempt of this job (its run, its name) ran and ended other than green, or that history
        will not read; False for a first attempt. The jobs API answers the newest attempt alone unless asked for all.
        With cancels_too False (cancelled_whole), an earlier cancel that is no verdict (void_cancel) is no red either."""
        try:
            n = int(job.get("run_attempt") or 1)
        except (TypeError, ValueError):
            return True
        if n <= 1:
            return False
        # every page: three whole runs of check-linux list past 100 jobs (the landing review's S1, 2026-12-01)
        jobs = self._pages("repos/%s/actions/runs/%s/jobs?filter=all&per_page=100" % (self.slug, job.get("run_id")), "jobs")
        return any(isinstance(j, dict) and j.get("name") == job.get("name") and int(j.get("run_attempt") or 1) < n
                   and j.get("status") == "completed" and j.get("conclusion") not in GREEN
                   and (j.get("steps") or j.get("runner_name") or j.get("runner_id"))
                   and (cancels_too or not self.void_cancel(j)) for j in jobs)

    def _pages(self, path, key):
        """Every row of a paged listing (`path` asks per_page=100); ValueError when a page does not read or the rows
        run past PAGES pages: a history read counts only when it is whole."""
        rows = []
        for page in range(1, PAGES + 1):
            body = json.loads(self.patient(self.run, "gh", "api", "%s&page=%d" % (path, page)))
            got = body.get(key) if isinstance(body, dict) and key else body if key is None else None
            if not isinstance(got, list):
                raise ValueError()
            rows += got
            total = body.get("total_count") if isinstance(body, dict) else None
            if (isinstance(total, int) and len(rows) >= total) or len(got) < 100:
                return rows
        raise ValueError()

    def history_ran(self, row, head, cancels_too=True):
        """With cancels_too False (cancelled_whole), an earlier cancel that is no verdict (void_cancel) is no red either.
        True when an earlier run of this required row's context on head ran and ended other than green, back to its
        newest green, or that history will not read: a later run GitHub never started (a reopen, a draft toggle, a
        push back to this sha) hides no red a test made (the landing review's S1, 2026-12-01). False with no head."""
        m = RUN_RE.search(str(row.get("link") or ""))
        if not head or not m:
            return bool(head)
        import urllib.parse
        try:
            if m[2]:
                runs = self._pages("repos/%s/commits/%s/check-runs?check_name=%s&filter=all&per_page=100"
                                   % (self.slug, head, urllib.parse.quote(str(row.get("name")), safe="")), "check_runs")
                runs = sorted((r for r in runs if isinstance(r, dict) and r.get("conclusion") != "skipped"
                               and str(r.get("id")) != m[2]), key=lambda r: r.get("id") or 0, reverse=True)
                for r in runs:
                    if r.get("status") != "completed":
                        return True
                    if r.get("conclusion") in GREEN:
                        return False
                    job = self._api("repos/%s/actions/jobs/%s" % (self.slug, r.get("id")))
                    if not cancels_too and self.void_cancel(job):
                        continue
                    if job.get("steps") or job.get("runner_name") or job.get("runner_id"):
                        return True
                return False
            judged = {m[1]}
            for y in self._pages("repos/%s/commits/%s/statuses?per_page=100" % (self.slug, head), None):
                if not isinstance(y, dict) or y.get("context") != row.get("name") or y.get("state") == "pending":
                    continue
                if y.get("state") == "success":
                    return False
                n = RUN_RE.search(str(y.get("target_url") or ""))
                if not n or n[2]:
                    return True
                if n[1] in judged:
                    continue
                judged.add(n[1])
                if self._api("repos/%s/actions/runs/%s" % (self.slug, n[1])).get("status") != "completed":
                    return True
                for j in self._pages("repos/%s/actions/runs/%s/jobs?per_page=100" % (self.slug, n[1]), "jobs"):
                    if (isinstance(j, dict) and j.get("status") == "completed" and j.get("conclusion") not in GREEN
                            and (cancels_too or not self.void_cancel(j))
                            and (j.get("steps") or j.get("runner_name") or j.get("runner_id"))):
                        return True
            return False
        except Unavailable as e:
            if _transient_wait(e):
                raise
            return True
        except (ValueError, TypeError, AttributeError):
            return True

    def run_going(self, row):
        """True when a red row links a whole run (a status a workflow posted) that is still going: check-linux's gather
        posts its verdict seconds before its own job ends, and a job rerun by hand reopens the run. Such a red is no
        verdict yet, read as pending until the run ends (the finish review's round 2). A read that fails says False."""
        m = RUN_RE.search(str(row.get("link") or ""))
        if not m or m[2]:
            return False
        try:
            run = self._api("repos/%s/actions/runs/%s" % (self.slug, m[1]))
            self.run_attempts[m[1]] = run.get("run_attempt")
            return run.get("status") != "completed"
        except Unavailable as e:
            if _transient_wait(e):
                raise
            return False
        except (ValueError, TypeError, AttributeError):
            return False

    def rerun_job(self, row: dict, head: "str | None") -> dict:
        """Resolve an accepted rerun's job before history judges an old cancelled check URL.
        An absent or running replacement is pending; completed replacements supply their own link and verdict."""
        m = RUN_RE.search(str(row.get("link") or ""))
        previous = self.cancel_reruns.get((head, m[1])) if m and m[2] else None
        if previous is None or row.get("bucket") != "cancel":
            return row
        try:
            old = self._api("repos/%s/actions/jobs/%s" % (self.slug, m[2]))
            jobs = self._pages("repos/%s/actions/runs/%s/jobs?per_page=100" % (self.slug, m[1]), "jobs")
            newer = [j for j in jobs if isinstance(j, dict) and old.get("name")
                     and j.get("name") == old["name"] and int(j.get("run_attempt") or 1) > previous]
            if not newer:
                return dict(row, bucket="pending")
            job = max(newer, key=lambda j: (int(j["run_attempt"]), int(j["id"])))
            link = row["link"][:m.start(2)] + str(job["id"]) + row["link"][m.end(2):]
            bucket = "pending"
            if job.get("status") == "completed" and job.get("conclusion"):
                bucket = ghpoll.bucket(job["conclusion"])   # the table every other row is read by
            return dict(row, bucket=bucket, link=link)
        except (ValueError, TypeError, KeyError, AttributeError):
            raise Unavailable("CI rerun jobs did not read") from None

    def rerun_run(self, row: dict, head: "str | None") -> dict:
        """A run-link red (check-linux's gather status) of a run this check reran: pending while the run has not
        moved past the rerun attempt or its newest attempt holds no non-green job. The status poster lags the run, and
        a run read mid-restart says completed, then queued, within one poll; neither is a verdict on the rerun."""
        m = RUN_RE.search(str(row.get("link") or ""))
        if not m or m[2] or row.get("bucket") not in ("fail", "cancel"):
            return row
        previous = self.cancel_reruns.get((head, m[1]))
        if previous is None:
            return row
        try:
            run = self._api("repos/%s/actions/runs/%s" % (self.slug, m[1]))
            self.run_attempts[m[1]] = run.get("run_attempt")
            if run.get("status") != "completed" or int(run.get("run_attempt") or 1) <= previous:
                return dict(row, bucket="pending")
            jobs = self._pages("repos/%s/actions/runs/%s/jobs?per_page=100" % (self.slug, m[1]), "jobs")
            # only a finished non-green job of a newer attempt is a verdict: the jobs list can lag the run (an
            # attempt-1 cancel still listed, or the new attempt's job still queued)
            if not any(isinstance(j, dict) and j.get("status") == "completed" and j.get("conclusion") not in GREEN
                       and int(j.get("run_attempt") or 1) > previous for j in jobs):
                return dict(row, bucket="pending")
        except (ValueError, TypeError, AttributeError):
            raise Unavailable("CI rerun run did not read") from None
        return row

    def pend_going(self, rows, head=None):
        """Resolve accepted job reruns, then read failed rows whose run is still going as pending (run_going)."""
        rows = [self.rerun_run(self.rerun_job(r, head), head) for r in rows]
        return [dict(r, bucket="pending") if r.get("bucket") == "fail" and self.run_going(r) else r for r in rows]

    def not_started(self, rows, head=None):
        """The reason when every failed required row is a job GitHub never started ("" when any ran and failed,
        was cancelled or skipped: those stay red), and no earlier run of it on head ran and failed (history_ran)."""
        whys = []
        for row in rows:
            why = self.never_started(row) if row.get("bucket") == "fail" else ""
            if why and self.history_ran(row, head):
                why = ""
            if not why:
                return ""
            whys.append("%s — %s" % (row.get("name"), why))
        return "; ".join(dict.fromkeys(whys))

    marks_lock = threading.RLock()   # the red and DIRTY flags beside the ci-local-passed marker (one helper per process)

    @property
    def existing_red(self) -> bool:
        return self.__dict__.get("_existing_red", False)

    @existing_red.setter
    def existing_red(self, red: bool) -> None:
        # a red read withdraws ci-local-passed at once: check's kill road (a helper killed while it fetches the red's
        # logs, before FAILED is said) then reads as no verdict owed rather than end PENDING on a head CI judged red
        # under marks_lock, as mark_inputs_passed's test and write are: a watcher never writes the marker back
        # between the flag and its withdrawal
        with self.marks_lock:
            self.__dict__["_existing_red"] = red
            if red and getattr(self, "pending", None) is not None:
                self.unmark("ci-local-passed")

    def red_why(self, reds, head=None):
        """not_started over required reds read on this tree: a lookup that runs out of time (a Timeout, the --ci-wait
        Deadline) leaves the red standing, so main() says FAILED rather than no verdict (round 2)."""
        try:
            return self.not_started(reds, head)
        except Unavailable:
            self.existing_red = True
            raise

    def say(self, line):
        line = self.scrub(line)
        print(line, flush=True)
        with (self.out / "summary").open("a") as f:
            f.write(line + "\n")

    @staticmethod
    def scrubber():
        """scrub with the environment read once: an index scrubs each of a log's records by itself."""
        values = [value for key, value in os.environ.items()
                  if re.search(r"TOKEN|SECRET|PASSWORD", key, re.I) and len(value) >= 4]

        def scrub(text):
            for value in values:
                text = text.replace(value, "***")
            return text
        return scrub

    @staticmethod
    def scrub(text):
        return CI.scrubber()(text)

    def failed(self, why):
        self.failure = why
        if not self.defer_failure:
            self.say("FAILED " + why)
        return 1

    def fence(self, probe=False):
        # One snapshot, every scope, judged by the core's own fence: the worktree and its main
        # checkout (a bare `<repo>/.bare` layout included), and guarded repos too.
        try:
            if not core_path.add():
                raise Unavailable("core missing; cannot judge confidentiality")
            import common
            reg, bad = common.read_registry()
            if bad:
                raise Unavailable("scope registry does not read")
            fenced = common.fenced_scopes(str(self.wt), reg)
        except (ImportError, OSError, ValueError, TypeError, AttributeError):
            raise Unavailable("scope registry could not be judged") from None
        if not fenced:
            return common
        if "guarded" in fenced:
            raise NoRoad("confidential scope")
        # A confidential scope's repo whose code and PR CI are on GitHub either way (the owner, 2026-11-27: "ci
        # yes"): CI where main says its PR CI runs the whole check line, as main_runs_line judges; else local.
        why = self.main_runs_line()
        if why:
            raise NoRoad("confidential scope, and " + why)
        if not probe:
            print("check: a confidential scope, and main's PR CI runs its whole check line (.github/ci/line): "
                  "CI may answer", flush=True)
        return common

    def main_show(self, ref: str, path: str) -> "str | None":
        """PATH's text at REF, a link followed one level inside the tree (check's AGENTS.md rule), else None."""
        mode = self.git("ls-tree", ref, "--", path, ok=(0, 128)).split(" ", 1)[0]
        if not mode:
            return None
        text = self.git("show", "%s:%s" % (ref, path), ok=(0, 128), raw=True)
        if text.returncode:
            return None
        if mode != "120000":
            return text.stdout
        target = os.path.normpath(os.path.join(os.path.dirname(path), text.stdout.strip()))
        if not text.stdout.strip() or os.path.isabs(text.stdout.strip()) or target == ".." or target.startswith("../"):
            return None
        linked = self.git("show", "%s:%s" % (ref, target), ok=(0, 128), raw=True)
        return None if linked.returncode else linked.stdout

    def main_runs_line(self) -> "str | None":
        """None where main (origin/main, else main: what check reads unattended, never this branch, which may not
        widen it) holds a pull_request workflow and a .github/ci/line declaring every command of its AGENTS.md check
        line, each exactly (check's ci_declared rule); else what is missing, for the reason said. Before any
        fetch: the main this checkout last saw. Full ref names, read once to a sha, so a local branch or tag named
        origin/main is never what is judged, and every read below is of one commit."""
        for name in ("refs/remotes/origin/main", "refs/heads/main"):
            ref = self.git("rev-parse", "-q", "--verify", name + "^{commit}", ok=(0, 1, 128))
            if ref:
                break
        else:
            return "no main to read"
        agents = self.main_show(ref, "AGENTS.md") or ""
        raw = next((l for l in agents.splitlines() if l.startswith("- check:")), "")
        match = re.match(r"- check: *`([^`]+)`", raw)
        commands = {c.strip() for c in match[1].split(" && ") if c.strip()} if match else set()
        declared = {l.strip() for l in (self.main_show(ref, ".github/ci/line") or "").splitlines()
                    if l.strip() and not l.strip().startswith("#")}
        if not commands:
            return "main's AGENTS.md has no check command line"
        if not commands <= declared:
            return "main's .github/ci/line does not cover its whole check line"
        # -z: a name is printed whole, never quoted (core.quotePath) where it holds a non-ASCII byte
        names = self.git("ls-tree", "-z", "--name-only", ref, "--", ".github/workflows/", ok=(0, 128), raw=True).stdout
        if not any(n.endswith((".yml", ".yaml")) and self.pull_request_on(self.main_show(ref, n) or "")
                   for n in names.split("\0")):
            return "main holds no pull_request workflow"
        return None

    def protection(self) -> str:
        """main's required checks as GitHub's rule holds them. An unprotected main ("Branch not protected", HTTP
        404), one protected with no check required ("Required status checks not enabled") or a plan with no protection
        (403, "Upgrade to GitHub") is a repo with no required checks, whenever it is asked. A bare "Not Found" is no such
        answer: GitHub says it of a protected main too, to a login that is no admin, whom the branch itself tells."""
        # gh api takes a repository in its endpoint, not a --repo option.
        args = ("gh", "api", "repos/%s/branches/main/protection/required_status_checks" % self.slug)
        p = self.run(*args, ok=(0, 1), raw=True)
        if p.returncode:
            said = p.stderr or ""
            if re.search(r"Branch not protected|Required status checks not enabled|Upgrade to GitHub", said):
                raise NoRoad("no required checks")
            if "HTTP 404" in said:
                return self.branch_rule()
            raise refusal(args, p.returncode, said)
        return p.stdout

    def branch_rule(self) -> str:
        """The required checks main's branch row names, which any reader of the repo may ask."""
        row = json.loads(self.run("gh", "api", "repos/%s/branches/main" % self.slug))
        if row["protected"] is False:
            raise NoRoad("no required checks")
        rule = (row.get("protection") or {}).get("required_status_checks")
        if not isinstance(rule, dict):
            raise Unfit("main is protected and this login may not read its required checks: commit "
                        ".github/main-protection.json to main, or sign gh in as an admin")
        return json.dumps(rule)

    def required(self):
        # Main's rule, never the branch's: a branch may not narrow what its green means.
        try:
            text = self.git("show", "origin/main:.github/main-protection.json", ok=(0, 128))
            if text:
                rule = json.loads(text)["required_status_checks"]
            else:
                rule = json.loads(self.patient(self.protection))
            names = list(dict.fromkeys([r["context"] for r in rule.get("checks", [])] + rule.get("contexts", [])))
            if not names:
                raise NoRoad("no required checks")
            if not all(isinstance(n, str) and n for n in names):
                raise ValueError()
        except (OSError, ValueError, KeyError, TypeError):
            raise Unavailable("required checks do not read") from None
        self.provider_switch(names)
        return names

    def provider_switch(self, names):
        """NoRoad where this branch switches the CI provider (ci-provider --to): since its fork from main, its own
        main-protection.json dropped a name main still requires and added another, so nothing on its head reports
        the dropped one and the wait could only run out. The local line then runs whole; GitHub goes on requiring
        main's names, so this narrows no green. Judged from the fork, never against main's file alone: a branch that
        is only behind a switch main made changed nothing itself, and takes main's CI. A name only added or only
        dropped, or a file that is missing or does not read, is no switch."""
        def contexts(text):
            rule = json.loads(text)["required_status_checks"]
            return {r["context"] for r in rule.get("checks", [])} | set(rule.get("contexts", []))
        try:
            own = contexts((self.wt / ".github/main-protection.json").read_text())
            base = self.git("merge-base", "origin/main", "HEAD", ok=(0, 1, 128)).strip()
            text = self.git("show", base + ":.github/main-protection.json", ok=(0, 128)) if base else ""
            fork = contexts(text) if text else set(names)   # no file at the fork: the rule came from the API
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return
        if (fork & set(names)) - own and own - fork:
            raise NoRoad("main still requires the previous CI's check")

    @staticmethod
    def pull_request_on(text: str) -> bool:
        """Whether a workflow's text runs on pull_request.
        Recognise the ordinary event block, scalar and flat list without a YAML dependency.
        An unfamiliar flow mapping is no answer; never mistake a nested branch name for an event."""
        block = False
        indent = None
        for line in text.splitlines():
            line = line.split("#", 1)[0].rstrip()
            if not line.strip():
                continue
            on = re.fullmatch(r'''(?:on|'on'|"on"): *(.*)''', line)
            if on:
                value = on[1].strip()
                if value.strip("'\"") == "pull_request":
                    return True
                if value.startswith("[") and value.endswith("]"):
                    if "pull_request" in [v.strip().strip("'\"") for v in value[1:-1].split(",")]:
                        return True
                block = not value
                continue
            if block:
                depth = len(line) - len(line.lstrip())
                if depth == 0:
                    block = False
                else:
                    if indent is None:
                        indent = depth
                    if depth == indent and re.fullmatch(r'''(?:pull_request|'pull_request'|"pull_request"):.*''', line.strip()):
                        return True
        return False

    def workflow(self) -> None:
        try:
            for path in (self.wt / ".github/workflows").glob("*"):
                if path.suffix in {".yml", ".yaml"} and self.pull_request_on(path.read_text()):
                    return
        except (OSError, ValueError):
            raise Unavailable("PR workflow does not read") from None
        raise NoRoad("no PR workflow")

    @staticmethod
    def contract_commands(text):
        """The commands a contract text's check line names, in its order."""
        for line in text.splitlines():
            if line.startswith("- check:"):
                match = re.match(r"- check: `([^`]+)`", line)
                if not match:
                    raise Unavailable("check contract is not a command line")
                return [c.strip() for c in match[1].split(" && ") if c.strip()]
        raise Unavailable("no check contract")

    @staticmethod
    def script_of(command):
        """The relative script a command runs (check's script_of, for the words check_ci's list holds)."""
        for w in shlex.split(command):
            if ("/" in w or w.endswith((".py", ".sh"))) and not w.startswith(("/", "~", "$")):
                return w
        return None

    def local_commands(self):
        own = self.contract_commands((self.wt / "AGENTS.md").read_text())
        judged = own
        if os.environ.get("CLAUDE_UNATTENDED"):
            text = self.git("show", "origin/main:AGENTS.md", ok=(0, 128))
            if not text:
                text = self.git("show", "main:AGENTS.md")
            judged = self.contract_commands(text)
        check_quality.run(self, judged)
        # Only listed local inputs may also come from the branch unattended.
        kept, said = [], self.__dict__.setdefault("absent_said", set())
        for c in dict.fromkeys(judged + own):
            if c not in LOCAL_COMMANDS:
                continue
            if c in self.skip:   # --builder's landing-only commands (check decides which): said SKIP, never run here
                continue
            s = self.script_of(c)
            # A command only main's line names, whose script this branch predates, is ABSENT, as on check's
            # local road (bin/check): python3 on a missing file exits 2, which would read as a failed gate.
            if c not in own and s and not (self.wt / s).exists():
                if c not in said:
                    said.add(c)
                    self.say("ABSENT %s — main's line names it, this branch has no %s" % (c, s))
                continue
            kept.append(c)
        return kept

    def refresh_inputs(self):
        """Read the current contract and replace the local inputs owed, including after taking main."""
        self.local_all_passed = False
        if self.pending is not None:
            self.unmark("ci-local-passed")
            self.unmark("ci-local-commands")   # a failed refresh must not leave the old list vouching for this tree
        commands = self.local_commands()
        self.local_commands_seen = list(commands)
        if self.pending is not None:
            self.mark("ci-local-commands", "\n".join(commands))
        return commands

    def green(self, pr, names):
        """Read only: reuse a green on this exact tree, including a curated commit rewrite."""
        if not pr or pr.get("isDraft"):
            return False
        head = pr.get("headRefOid")
        if not head or not re.fullmatch(r"[0-9a-f]{40,64}", head):
            return False
        tree = self.git("rev-parse", "HEAD^{tree}")
        if self.git("rev-parse", head + "^{tree}", ok=(0, 128)) != tree:
            return False
        rows = self.pend_going(self.patient(self.checks, pr["number"], head=head), head)
        groups = [[r for r in rows if r.get("name") == n] for n in self.judged_names(names, rows)]
        green = all(g and all(r.get("bucket") == "pass" for r in g) for g in groups)
        reds = [r for g in groups for r in g if r.get("bucket") in {"fail", "cancel", "skipping"}]
        red = bool(reds) and not self._void_reds(reds, head)
        if (green or red) and self.patient(self.same_head, pr["number"], head):
            self.existing_red = red
            return green
        return False

    def _red_key(self, head: str, row: dict) -> tuple:
        m = RUN_RE.search(str(row.get("link") or ""))
        attempt = self.run_attempts.get(m[1]) if m and not m[2] else None
        return (head, row.get("name"), row.get("bucket"), row.get("link"), attempt)

    def _void_reds(self, reds: list, head: str) -> str:
        """Judge uncached reds: raise Unavailable on unstarted hosted CI, cache and return void-cancel labels when
        every red is a void cancel (reusing prior verdicts on this head), or "" when a real red stands."""
        red_keys = {self._red_key(head, r) for r in reds}
        self.void_cancels = {k: v for k, v in self.void_cancels.items() if k[0] == head and k in red_keys}
        self.cancel_jobs = {k: v for k, v in self.cancel_jobs.items() if k in self.void_cancels}
        fresh = [r for r in reds if self._red_key(head, r) not in self.void_cancels]
        if fresh:
            why = self.red_why(fresh, head)
            if why:
                # the newest read wins, as below: an earlier read that could not tell keeps no red (round 2)
                self.existing_red = False
                raise Unavailable("hosted CI did not start: " + why)
            if not self.cancelled_whole(fresh, head):
                # ci-mixed-no-verdict (logbook #915): reds each either a job GitHub never started or a run cancelled
                # whole (check-linux cancelled by hand beside a job billing never started) are no verdict either:
                # the never-started road, as when every red is one. Judged a row at a time, only past both whole reads
                unstarted = []
                for r in fresh if len(fresh) > 1 else ():
                    why = self.red_why([r], head)
                    if why:
                        unstarted.append(why)
                    elif not self.cancelled_whole([r], head):
                        return ""
                if not unstarted:
                    return ""
                self.existing_red = False
                raise Unavailable("hosted CI did not start: %s (beside a run cancelled whole)" % "; ".join(unstarted))
            for r in fresh:
                m = RUN_RE.search(str(r.get("link") or ""))
                self.void_cancels[self._red_key(head, r)] = "%s (run %s)" % (r.get("name"), m[1])
        return "; ".join(dict.fromkeys(self.void_cancels[self._red_key(head, r)] for r in reds))

    def complete(self, number, head, names, commands, reused=False, unavailable=None):   # cq: long-function main's complete held 100 lines before S1's five calls and its pass count
        jobs, ended, codes, unbounded = [], {}, {}, []
        common = self._core()
        dirty = False
        self.mark_entered(head)
        self.local_commands_seen = list(commands)
        self.defer_failure = True
        for command in self.skip if not self.skipped_said else ():
            self.say("SKIP %s — vendor builder: landing runs this command" % command)
        self.skipped_said = True   # a retake's second complete() says them no more

        def watch(p: subprocess.Popen, start: float, command: str) -> None:
            # Enforce each bound while CI waits, and stamp the job's own end rather than CI's later answer.
            codes[p.pid] = self.join_local(p, start, command, unbounded)
            ended[p.pid] = time.monotonic()
            self.mark_inputs_passed(codes, commands)
        self.mark_inputs_passed(codes, commands)   # none to run: passed at once
        try:
            for i, command in enumerate(commands, 1):
                name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(self.script_of(command) or "local").stem)
                log = (self.out / ("local-%02d-%s.log" % (i, name))).open("w")
                try:
                    # its own group, so a bound past its start stops what it started too; its gh is the gate's to judge
                    p = subprocess.Popen(shlex.split(command), cwd=self.wt, stdout=log, stderr=log,
                                         stdin=subprocess.DEVNULL, start_new_session=True,
                                         env=getattr(common, "gated_env", lambda: None)())
                finally:
                    log.close()
                start = time.monotonic()
                self.jobs.append(p)
                worker = threading.Thread(target=watch, args=(p, start, command), daemon=True)
                try:
                    worker.start()
                except RuntimeError:
                    worker = None
                    watch(p, start, command)   # no thread available: enforce the bound before waiting on CI
                jobs.append((command, p, start, worker, Path(log.name).name))
            if unavailable is not None:
                raise unavailable   # publication succeeded but PR setup failed: still judge every local input
            if reused:
                self.ci_passed = len(names)
                self.ci_green = True
                self.say("PASSED " + time.strftime("%Y-%m-%d %H:%M") + " CI")
                rc = 0
            else:
                try:
                    rc = self.wait(number, head, names, finish=False)
                except Dirty:
                    dirty = True
                    raise
                self.ci_green = not rc
                if rc and not self.head_moved:
                    # Failure-log retrieval may outlive this head. Keep a newer push's ask, and keep the red
                    # verdict if the cleanup's head read cannot answer.
                    try:
                        unchanged = self.same_head(number, head)
                    except Unavailable:
                        unchanged = False
                    else:
                        if not unchanged and self.head_unread:
                            self.moved_head()   # the red was told with the head unread: this answer corrects it
                    if unchanged:
                        self.unask_ci(number, head)   # else release_ask() judges the ask by the live pin
        finally:
            # Even an unavailable CI verdict must leave no private gate running in the background.
            local_passed = 0
            self.local_all_passed = False   # an error mid-fold leaves it so: no input unjudged reads as passed (R1)
            if dirty:
                # the inputs run again on a new head if main is taken (retake): stop them; one that already failed by
                # itself keeps its red for main() where no retake follows (retake clears it once the tree changes)
                for command, p, start, worker, logname in jobs:
                    ended_by_itself = p.poll()
                    if ended_by_itself is None:   # a reaped input's pid may be another group's by now
                        self.stop_local(p)
                    if p in self.jobs:
                        self.jobs.remove(p)
                    if worker is not None:
                        worker.join()
                    if ended_by_itself is not None and ended_by_itself > 0 and command not in unbounded:
                        self.local_red.append(command)
                jobs = []
                self.dirty_read = True   # no CI on a DIRTY PR: a retake that fails is no verdict owed (main())
            # judged only where every input started: one an error kept from starting is no pass (R1); set once the
            # whole fold ran, so an error inside it (a log row that cannot be written) leaves it False
            all_ok = len(jobs) == len(commands)
            for command, p, start, worker, logname in jobs:
                if worker is not None:
                    worker.join()
                code = codes[p.pid]
                local_passed += code == 0
                all_ok = all_ok and code == 0
                if code > 0 and command not in unbounded:
                    # a code below 0 is a kill from outside (the low-memory killer), no verdict on the tree
                    self.local_red.append(command)
                took = ended[p.pid] - start
                # check_compare's map from a summary line to its log (check --main-red), written before the line
                with (self.out / ".check-commands.tsv").open("a") as rows:
                    rows.write("%d\t%s\t%s\n" % (code, logname, command))
                self.say(time.strftime("%H:%M") + " rc=%d %ds %s" % (code, took, command))
            self.local_all_passed = all_ok
            self.defer_failure = False
            self.deadline = None
        if unbounded:
            bound = ("a local input did not end before --ci-pending's window: " if self.pending is not None else
                     "a local input did not end within %ds: " % LOCAL_BOUND) + "; ".join(unbounded)
            if rc or self.local_red:
                # a red already read (CI's or another input's) stays that red, the unbounded input said beside it
                return self.failed("%s; %s" % (self.failure or "a local input failed (%s)" % "; ".join(self.local_red),
                                               bound))
            # no verdict from a local input: PENDING (main()), as a CI with no answer, never a red nor a pass
            raise Unavailable(bound)
        if rc:
            if commands:
                return self.failed("%d/%d checks passed; %s" %
                                   (self.ci_passed + local_passed, len(names) + len(commands), self.failure))
            return self.failed(self.failure or "CI checks failed")
        if not self.patient(self.same_head, number, head) or self.git("status", "--porcelain"):
            return self.failed("CI head moved or worktree changed; rerun check")
        # after the green's last head read: the removal runs past the deadline (cleanup), so before that read it could
        # spend --ci-pending's window and turn an exact-tree green into PENDING (ci-solid S13's build review)
        self.unask_ci(number, head)
        passed, total = self.ci_passed + local_passed, len(names) + len(commands)
        if passed != total:
            return self.failed("%d/%d checks passed (local inputs included)" % (passed, total))
        unrun = self.say_unrun(commands)
        self.say("DONE %d/%d" % (passed, total))
        return 3 if unrun else 0

    def say_unrun(self, commands: list) -> list:
        """The UNRUN lines (check's commands neither CI's line nor these local inputs run), said before a green's DONE
        and a PENDING alike: the finish runs them by hand either way."""
        unrun = list(dict.fromkeys(c for c in os.environ.get("CHECK_CI_UNRUN", "").splitlines()
                                  if c.strip() and c not in commands and c not in self.skip
                                  and c not in self.__dict__.get("absent_said", ())))
        for command in unrun:
            self.say("UNRUN " + command)
        return unrun

    def rehead(self) -> None:
        """check wrote .check-run.json before this run merged origin/main: the run judges the merged HEAD, so the meta
        says so (check_compare.py rehead). Never fails the check: a meta left at the old head makes --main-red stop."""
        timeout = 120
        if self.pending is not None:
            timeout = min(timeout, min(d for d in (self.pending, self.deadline, self.window_end) if d is not None)
                          - time.monotonic())
            if timeout <= 0:
                return
        try:
            subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "check_compare.py"), "rehead",
                            "--worktree", str(self.wt), "--out", str(self.out)], capture_output=True, timeout=timeout)
        except (OSError, subprocess.SubprocessError):
            pass

    def mark_inputs_passed(self, codes: dict, commands: list) -> None:
        """--ci-pending: every local input started and ended 0 on a tree with no red read, said to check, whose kill
        road (the helper killed while CI is owed) ends PENDING only on it (R1: "local inputs passed")."""
        with self.marks_lock:
            if self.pending is not None and not self.existing_red and not self.dirty_read and not self.red_judging \
                    and len(codes) == len(commands) and all(c == 0 for c in list(codes.values())):
                self.mark("ci-local-passed", str(len(commands)))

    def mark_entered(self, head: str) -> None:
        """HEAD is published with its PR open: under --ci-pending, no answer after local inputs pass is PENDING.
        A retake (a DIRTY PR rebased) enters again on a new head, whose
        inputs an earlier head's pass vouches for none of; once pushed, ci-pushed names the head for check, which reads
        it where this helper ends with no answer of its own (killed): the head is on origin, its PR open."""
        self.pushed = True
        self.pushed_head = head
        self.dirty_read = False   # entered on this head: a DIRTY read before it was retake's, settled by this push
        self.no_verdict_end = False
        self.ci_green = False
        self.local_all_passed = False   # this head's inputs are judged by this entry's fold alone
        if self.pending is None:
            return
        self.unmark("ci-local-passed")
        self.mark("ci-pushed", head)

    def unmark(self, name: str) -> None:
        """Withdraw a marker: one left standing would vouch for what no longer holds."""
        try:
            (self.out / name).unlink(missing_ok=True)
        except OSError as ex:
            print("check: %s not cleared (%s)" % (name, ex.__class__.__name__), file=sys.stderr)

    def mark(self, name: str, text: str) -> bool:
        """A marker check reads beside the summary (--ci-pending's: ci-local-commands, ci-pushed,
        ci-local-passed); unwritten, check takes the road with no marker, which owes no verdict."""
        try:
            (self.out / name).write_text(text + "\n")
            return True
        except OSError as ex:
            print("check: %s not written (%s)" % (name, ex.__class__.__name__), file=sys.stderr)
            return False

    def join_local(self, p: subprocess.Popen, start: float, command: str, unbounded: list) -> int:
        """A local input's exit code; stop its group at the builder's per-input bound or the finish's linger.
        An input stopped by either bound is named in `unbounded`, and never counts as a pass."""
        deadline = start + LOCAL_BOUND if self.builder else self.pending
        if deadline is None:
            return p.wait()
        try:
            return p.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            pass
        unbounded.append(command)
        return self.stop_local(p) or -signal.SIGTERM   # even a TERM handler that exits 0 supplied no verdict

    @staticmethod
    def stop_local(p: subprocess.Popen) -> int:
        """Stop the whole input group, including TERM-ignoring children whose parent exits first."""
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        finally:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        # bounded too: from the signal handler, the main thread's own p.wait() below it may hold Popen's lock (the
        # no-thread road), and an untimed wait would block on it for good; a timed one only polls
        try:
            return p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            return -signal.SIGKILL

    def find_pr(self, branch, state="open"):
        try:
            rows = self.patient(ghpoll.pulls, self.polls, self.slug, branch, state)
        except (ValueError, KeyError, TypeError):
            raise Unavailable("CI response did not read: gh api") from None
        rows = [r for r in rows if r.get("baseRefName") == "main" and r.get("isCrossRepository") is False]
        if len(rows) > 1:
            raise Unavailable("ambiguous PR")
        return rows[0] if rows else None

    @staticmethod
    def launched(pr):
        """Ready, curated by `/finish`'s `pr ready`, and no `hold` label on it."""
        return (not pr.get("isDraft") and "curated by `/finish`" in (pr.get("body") or "")
                and not any(label.get("name") == "hold" for label in pr.get("labels") or []))

    def hold(self, pr, common):
        original = body = pr.get("body") or ""
        owned = any(note in body for note in common.HOLD_NOTES)
        held = any(label.get("name") == "hold" for label in pr.get("labels", []))
        args = ["pr", "edit", str(pr["number"]), "--add-label", "hold"]
        if not held and not owned:
            # A pre-existing unmarked hold belongs to its owner. Claim only the label CI adds,
            # so /finish can release it without releasing a manual brake.
            body = body.rstrip() + "\n\n" + common.CI_HOLD_NOTE
        if (pr.get("isDraft") or not held) and MARK not in body:
            # Persist CI provenance before readying a checkpoint draft. The next check may
            # need to merge main again; a ready PR without MARK looks curated by /finish.
            body = body.rstrip() + "\n\n" + MARK
        if body != original:
            body_file = self.out / "ci-pr.md"
            body_file.write_text(body + "\n")
            args += ["--body-file", str(body_file)]
        self.gh(*args)
        labels = [l for l in (pr.get("labels") or []) if isinstance(l, dict) and l.get("name") != "hold"]
        labels.append({"name": "hold"})
        pr.update(body=body, labels=labels)

    def ensure_ask_label(self):
        if not self.ask_label_ensured:
            self.gh("label", "create", CI_ASKED, "--color", "0E8A16",
                    "--description", "check asked for CI on a held PR", ok=(0, 1))
            self.ask_label_ensured = True

    @staticmethod
    def labelled(pr, name: str) -> bool:
        return bool(pr and any(isinstance(l, dict) and l.get("name") == name for l in pr.get("labels") or []))

    def round_asked(self) -> bool:
        """A round, unless CHECK_CI_FULL is set (check's --ci-full) or the worktree's git dir holds claude/finishing,
        the marker /finish sets before its check (its step 6). A git dir that will not read is full: the safe side."""
        if os.environ.get("CHECK_CI_FULL"):
            return False
        try:
            gd = subprocess.run(["git", "-C", str(self.wt), "rev-parse", "--absolute-git-dir"], capture_output=True,
                                text=True, timeout=30, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return False
        if gd.returncode != 0 or not gd.stdout.strip():
            return False
        marker = os.path.join(gd.stdout.strip(), "claude", "finishing")
        try:   # one older than the checkpoint hook's FINISHING_TTL (2 h) is an abandoned /finish: a round again
            return time.time() - os.path.getmtime(marker) >= FINISHING_TTL
        except OSError:
            return True

    def round_label(self, pr):
        """Before a push: a round puts ci-round on the PR, a full ask takes it off (a failed removal is a red road:
        the label left would make check-linux judge a round where a full verdict is owed)."""
        has = self.had_round or self.labelled(pr, CI_ROUND)
        if self.round:
            self.ensure_round_label()
            self.gh("pr", "edit", str(pr["number"]), "--add-label", CI_ROUND)
            if not has:
                pr["labels"] = [l for l in (pr.get("labels") or []) if isinstance(l, dict)] + [{"name": CI_ROUND}]
        elif has:
            self.gh("pr", "edit", str(pr["number"]), "--remove-label", CI_ROUND)
            pr["labels"] = [l for l in (pr.get("labels") or []) if not (isinstance(l, dict) and l.get("name") == CI_ROUND)]

    def create_labels(self) -> str:
        """A new PR's labels, each made first where the repo lacks it: held and asked, and ci-round in a round."""
        self.ensure_ask_label()
        if self.round:
            self.ensure_round_label()
        return "hold," + CI_ASKED + ("," + CI_ROUND if self.round else "")

    def ensure_round_label(self):
        self.gh("label", "create", CI_ROUND, "--color", "C5DEF5",
                "--description", "check-linux runs only what this round's change reaches", ok=(0, 1))

    def judged_names(self, names, rows):
        """The names a verdict is read under: in a round, a required context of ROUND_CTXS under its round's name where the
        head has that row, unless its own row decides: a green one, and for `check` a red or a going one too (ci_wake's
        rule: a whole Mac share is started on a round's head only to judge it)."""
        has = {r.get("name") for r in rows} if self.round else set()
        own = {r.get("name") for r in rows if r.get("bucket") in (("pass", "fail", "pending") if r.get("name") == "check" else ("pass",))}
        return [ROUND_CTXS[n] if ROUND_CTXS.get(n) in has and n not in own else n for n in names]

    def claim_ask(self, head: "str | None", number: object = None, pre_head: "str | None" = None) -> None:
        """This run owns the ask pinned to HEAD on PR NUMBER: unask_ci clears it once wait() returns a verdict, and
        release_ask() on any other end (ci-asked-sticks)."""
        self.asked_ci, self.asked_head = True, head
        if head:
            self.asked_heads.add(head)
        if pre_head:
            self.asked_pre_heads.add(pre_head)
        if number is not None:
            self.asked_pr = number

    def keep_ask(self) -> None:
        """Give up this run's claim, the ask cleared or left where it is: release_ask() then has nothing to clear."""
        self.asked_ci, self.asked_head, self.asked_pr = False, None, None
        self.asked_heads.clear()
        self.asked_pre_heads.clear()

    def verdict_owed(self) -> bool:
        """True only when this run's asked head is live on an open ready PR and still waits for a CI verdict."""
        return bool(self.asked_ci and self.asked_head and self.live_ready_head == self.asked_head
                    and not self.dirty_read and not self.pr_draft
                    and not self.no_verdict_end and not self.red_judging and not self.ci_green)

    def release_ask(self) -> None:
        """Clear the `ci-asked` this run added or claimed when the run ends owing no CI verdict: a refusal (a gh rate
        limit), a timeout, an early exit after the ask, a signal. Left on, the label made every later push of the held
        PR run the whole Linux line (logbook 2643). On a moved head too: the live pin says whose ask it is. A PENDING
        end whose verdict is actually owed keeps it so the asked run does not skip. Bounded and fail-open: a rate
        limit still in force leaves it for the next check."""
        if not self.asked_ci or self.asked_pr is None:
            return
        try:
            self.unask_ci(self.asked_pr, timeout=UNASK_TIMEOUT, live=True)
        except (Unavailable, OSError, ValueError, TypeError, KeyError, AttributeError):
            self.keep_ask()   # a stale ci-asked fails open; the next check on that head claims and clears it

    @classmethod
    def asked_for(cls, pr: "dict | None") -> bool:
        """True when PR carries `ci-asked` and its body pin is absent (legacy or manual) or its own head (pr's
        `asked_for_head`)."""
        pin = ask_pin(pr.get("body")) if pr else None
        return cls.labelled(pr, CI_ASKED) and (not pin or pin == pr.get("headRefOid"))

    def ask_ci(self, pr, head=None, pushing=True, expect_head=None):
        """Label the PR `ci-asked` and pin it to HEAD in the body before a push so check-linux runs on a held PR
        only for the asked head (ci-linux-scope S5 / ci-solid S13 / ci-ask-pin)."""
        head = head or self.local_head or pr.get("headRefOid")
        # The body, labels and head are read live: `pr` may be as old as a whole --ci-wait (a DIRTY retake), and a
        # body written from it would undo an edit made meanwhile (the board's hold, which strips CI's hold note).
        live = self.patient(self.data, "pr", "view", str(pr["number"]), "--json", "body,headRefOid,labels")
        if not isinstance(live, dict):
            raise Unavailable("CI response did not read: gh pr view")
        # the live head decides the bounce and, on a pushing road, refuses a push that cannot land (expect_head: the
        # lease's sha; else ancestry); the caller's dict keeps the head check() judged, so a push from elsewhere
        # during the wait still fails it with "CI head moved"
        live_head = live.get("headRefOid") or pr.get("headRefOid")
        if not pushing and head and live_head and live_head != head:
            # PR already moved off HEAD and no push follows (lander-hold wait): leave the newer head's ask intact;
            # wait()'s same_head immediately fails "CI head moved".
            return
        if pushing and expect_head:
            if live_head and live_head != expect_head:
                raise HeadMoved("the PR's head is %s, no longer %s (no push was tried)" % (
                    str(live_head)[:12], str(expect_head)[:12]))
        elif pushing and head and live_head and live_head != head and re.fullmatch(r"[0-9a-f]{40,64}", str(live_head)):
            if (self.git("rev-parse", "--is-shallow-repository", ok=(0, 1, 128)).strip() != "true"
                    and self.git("merge-base", "--is-ancestor", live_head, head, ok=(0, 1, 128), raw=True).returncode != 0):
                raise HeadMoved("PR head %s is not in this branch's history: the push cannot fast-forward" % (
                    str(live_head)[:12]))
        pr.update(body=live.get("body") or "", labels=live.get("labels") or [])
        original = pr.get("body") or ""
        prev_pin = ask_pin(original)
        body = (set_ask_pin(original, head)
                if head and prev_pin != head and re.fullmatch(r"[0-9a-f]{40,64}", str(head)) else original)
        body_args = []
        if body != original:
            body_file = self.out / "ci-pr.md"
            body_file.write_text(body + "\n")
            body_args = ["--body-file", str(body_file)]
        had_label = any(isinstance(l, dict) and l.get("name") == CI_ASKED for l in pr.get("labels") or [])
        if had_label and not body_args:
            # Already ci-asked and already pinned to HEAD (e.g. build-review's preparation_ask or a rerun after
            # --ci-pending): leave the in-flight run undisturbed and still claim cleanup once wait() finishes.
            self.claim_ask(head, pr["number"])
            return
        self.ensure_ask_label()
        # Claim before mutating the PR so a signal or partial refusal mid-edit still releases any added ci-asked;
        # record a pre-push live head when ci-asked was absent so even an unpinned label add still clears cleanly.
        self.claim_ask(head, pr["number"], pre_head=live_head if not had_label and live_head != head else None)
        # Write the body pin in its own gh pr edit call BEFORE --add-label ci-asked (matching wharf/libexec/pr): gh
        # pr edit is not atomic across --add-label and --body-file, so a partial add before the pin would leave an
        # unpinned (or older-pinned) ci-asked on the held PR. On a live-head bounce, take ci-asked off first so a
        # failure partway leaves either no label or the old pin, never HEAD's pin under a label that fired nothing.
        if had_label and head and live_head == head and prev_pin and prev_pin != head:
            self.gh("pr", "edit", str(pr["number"]), "--remove-label", CI_ASKED)
        if body_args:
            self.gh("pr", "edit", str(pr["number"]), *body_args)
            pr["body"] = body
        self.gh("pr", "edit", str(pr["number"]), "--add-label", CI_ASKED)
        labels = [l for l in (pr.get("labels") or []) if isinstance(l, dict)]
        if not any(l.get("name") == CI_ASKED for l in labels):
            labels.append({"name": CI_ASKED})
        pr.update(body=body, labels=labels)

    def unask_ci(self, number, head=None, timeout=None, live=False):
        """Remove `ci-asked` and its body pin once wait() returned a verdict (red or green); keep a newer head's ask,
        and fail open on a failed cleanup. LIVE (release_ask's road, no head check before it) reads the PR's labels
        and head too: no label, nothing to do; an unpinned label (a hand add, an asker older than the pin) only
        while the PR's head is still the one asked for."""
        if not self.asked_ci:
            return
        target = head or self.asked_head
        if self.asked_pr is None:
            self.asked_pr = number
        if self.asked_head is None and target:
            self.asked_head = target
        pins = self.asked_heads | ({target} if target else set())
        try:
            try:
                view = self.data("pr", "view", str(number), "--json", "body,headRefOid,labels" if live else "body",
                                 timeout=timeout, cleanup=True)
            except Unavailable:
                return   # unreadable PR body: fail open and never strip an ask that may belong to another head
            if not isinstance(view, dict):
                return   # unreadable PR view: fail open rather than reading fields off None or []
            body = view.get("body")
            pin = ask_pin(body)
            if pin and pins and pin not in pins:
                return   # another head's ask superseded ours: leave both its label and pin intact
            has_label = self.labelled(view, CI_ASKED)
            pre = ({target} if target else set()) | self.asked_pre_heads
            if live and not has_label and not (pin and pins and pin in pins):
                return
            if live and has_label and not pin and view.get("headRefOid") not in pre:
                return   # an unpinned label on a head we did not ask for may be that head's ask
            args = ["pr", "edit", str(number)]
            if not live or has_label:
                args += ["--remove-label", CI_ASKED]
            if pin and isinstance(body, str):
                cleaned = strip_ask_pin(body)
                if cleaned != body:
                    body_file = self.out / "ci-pr.md"
                    body_file.write_text((cleaned + "\n") if cleaned else "")
                    args += ["--body-file", str(body_file)]
            if len(args) <= 3:
                return
            try:
                self.gh(*args, ok=(0, 1), timeout=timeout, cleanup=True)
            except Unavailable:
                return   # stale ci-asked fails open; never turns a CI verdict into a failure or no verdict
        finally:
            # Clear ownership only after cleanup finishes (or fails) so a signal mid-unask still runs release_ask().
            self.keep_ask()

    def merge_state(self, number: object) -> str:
        """GitHub's mergeable_state for the PR, a read of its own for the roads before a push (the wait takes same_head's):
        "" when it does not answer or read (a refusal is no DIRTY, and the road goes on as before), the --ci-wait
        window's end excepted, which stands."""
        refused = self.refused
        try:
            pr = self.patient(self.rest, "pulls/%s" % number)
        except Unavailable as e:
            if isinstance(e, (Deadline, RateLimited)) or str(e) == WAIT_EXPIRED:
                raise
            self.refused = refused   # its refusals are no refusals on the road: --builder's budget is the road's
            return ""
        return str(pr.get("mergeable_state") or "unknown").upper()

    def read_merge_state(self, number: object) -> str:
        """PR mergeable_state, retrying UNKNOWN twice (GitHub computes it lazily after main moves)."""
        state = self.merge_state(number)
        for _ in range(2):
            if state != "UNKNOWN":
                break
            pause = MERGE_STATE_RETRY
            if self.pending is not None:
                left = self.pending - time.monotonic()
                if left <= 0:
                    raise Deadline(WAIT_EXPIRED)
                pause = min(pause, left)
            time.sleep(pause)
            state = self.merge_state(number)
        return state

    def same_head(self, number, head, timeout=None):
        pr = self.rest("pulls/%s" % number, timeout)
        # Reuse this response for conflict detection too, keeping absent checks on the same PR-read cadence.
        self.pr_merge_state = str(pr.get("mergeable_state") or "").upper()
        self.pr_read_at = time.monotonic()
        return (pr.get("state") == "open" and (pr.get("head") or {}).get("sha") == head
                and self.git("rev-parse", "HEAD") == (self.local_head or head))

    def head_glance(self, number: object, head: str) -> "bool | None":
        """same_head read once, waiting out no refusal (nor run()'s one rate-limit wait): None when it does not answer.
        For an answer already in hand, which only a head read as moved may replace."""
        waited, self.rate_waited = self.rate_waited, True
        try:
            return self.same_head(number, head)
        except Unavailable:
            return None
        finally:
            self.rate_waited = waited

    def hold_reds(self, failures: list) -> None:
        """The red rows for stop() to say, before any of their logs is read."""
        rows = sorted(failures, key=lambda r: r.get("bucket") == "fail")
        self.reds = [[row, "its log was not read; " + (row.get("link") or "no link")] for row in rows]

    def red_rows(self, failures: list) -> None:
        """The red rows in the summary, the failed ones last: run-vendor's fix turn gives spare room to the last logs
        first, so a cancelled job's context and tail are cut before a failed one's. They are read first, as the cancelled take more calls and the
        wait may end meanwhile; what was read is said however this ends, stop() included. The n-th line's log is
        ci-<n>.log."""
        self.hold_reds(failures)
        try:
            for i, red in sorted(enumerate(self.reds, 1), key=lambda n: n[1][0].get("bucket") != "fail"):
                red[1] = self.failure_lines(red[0], i)
        finally:
            self.say_reds()

    def say_reds(self) -> None:
        while self.reds:
            row, said = self.reds.pop(0)
            self.say(time.strftime("%H:%M") + " rc=1 0s CI " + row["name"] + " — " + said)

    def failure_lines(self, row, index):
        """What a red row's summary line quotes of its log, the whole of it kept in ci-NN.log. `--log-failed` gives
        nothing for a job whose step never reported or was cancelled (exit 0, empty) and may be refused, so the job's
        own log is then read through the API: a red nobody can read stopped a landing (logbook #1154)."""
        self.clear_index(index)
        link = row.get("link") or ""
        match = RUN_RE.search(link)
        if not match:
            return "failed log unavailable" + ("; " + link if link else "")
        args = ["run", "view", match[1], "--log-failed"]
        if match[2]:
            args += ["--job", match[2]]
        try:
            got = self.gh(*args, raw=True)
            raw_log = got.stdout if isinstance(got, subprocess.CompletedProcess) else got
        except (Unavailable, ValueError):   # ValueError: a log whose bytes do not decode
            raw_log = ""
        display = raw_log.replace("\r\n", "\n").replace("\r", "\n").strip()
        if not display:
            return self.api_failure_lines(row, index, match)
        log = self.keep_log(index, ESCAPES_RE.sub("", display))
        saved_lines = (log + "\n").splitlines()
        matches = index_failed_log(raw_log, self.scrubber(), len(saved_lines))
        if matches is not None:
            self.keep_index(index, matches, len(saved_lines))
        lines = [s.strip() for s in log.splitlines() if RED_LINE_RE.search(s)]
        jobs, name = {}, ""   # a run link's text holds every failed job's: one that was cut speaks for itself alone
        for m in map(FAILED_LINE_RE.match, log.splitlines()):
            name = name if m[1] is None else m[1]   # what follows a carriage return has no prefix of its own
            jobs.setdefault(name, []).append(m[2])
        texts = {k: "\n".join(v) for k, v in jobs.items()}
        cut = [("job %s " % k if len(jobs) > 1 else "") + self.last_case(t) for k, t in texts.items() if self.was_cut({}, t)]
        return " | ".join(cut + (lines or log.splitlines()[-5:]))

    def keep_log(self, index: int, log: str) -> str:
        log = self.scrub(log)
        (self.out / ("ci-%02d.log" % index)).write_text(log + "\n", encoding="utf-8", errors="replace")
        return log

    def index_path(self, index: int) -> Path:
        return self.out / ("ci-%02d.failures" % index)

    def clear_index(self, index: int) -> None:
        with contextlib.suppress(OSError):
            self.index_path(index).unlink(missing_ok=True)

    def keep_index(self, index: int, matches: list, line_count: int) -> None:
        pairs = _valid_failure_index(matches, line_count)
        if pairs is None:
            return
        path = self.index_path(index)
        tmp = path.with_name(".%s.%d.%d.tmp" % (path.name, os.getpid(), threading.get_ident()))
        try:
            tmp.write_text(json.dumps(pairs, separators=(",", ":")) + "\n", encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            with contextlib.suppress(OSError):
                tmp.unlink(missing_ok=True)

    def api_failure_lines(self, row: dict, index: int, match: "re.Match") -> str:
        """failure_lines from the jobs' own logs: each asked once, since the red is already in hand (run()'s one wait on
        a rate limit stands). A job whose log is refused is counted and the next is read; a call out of time ends it."""
        self.clear_index(index)
        said, entries, jobs, unlisted = [], [], [], 0
        try:
            if match[2]:
                jobs = [self.red_job(row, match[2])]
            else:
                path = "repos/%s/actions/runs/%s/jobs?per_page=100" % (self.slug, match[1])
                body = json.loads(self.run("gh", "api", path))
                unlisted = max(0, int(body.get("total_count") or 0) - len(body["jobs"]))
                jobs = [j for j in body["jobs"] if j.get("status") == "completed" and j.get("conclusion") not in GREEN]
                jobs.sort(key=lambda j: j.get("conclusion") == "cancelled")   # those cancelled beside a red come last
            for job in jobs[:RUN_LOG_JOBS]:
                try:
                    log, gone = self.job_log(job["id"])
                except (Timeout, Deadline, RateLimited):
                    break
                except (Unavailable, ValueError):
                    continue
                if log:
                    entries.append((job.get("name"), log))
                said.append(self.job_words(job, log, gone))
        except (Unavailable, ValueError, TypeError, KeyError, AttributeError):
            pass   # the jobs did not read: what was read before is still said
        if entries:
            saved = self.keep_log(index, "\n".join("== job %s\n%s" % (name, log) for name, log in entries))
            saved_lines = (saved + "\n").splitlines()
            matches = index_api_logs(entries, self.scrubber(), len(saved_lines))
            if matches is not None:
                self.keep_index(index, matches, len(saved_lines))
        more = len(jobs) - len(said)
        if not said:
            said.append("failed log unavailable")
        if more and not match[2]:
            said.append("%d more red job(s) not read" % more)
        if unlisted:
            said.append("%d more job(s) of the run not listed" % unlisted)
        return self.scrub(" || ".join(said)) + "; " + row["link"]

    def red_job(self, row: dict, job_id: str) -> dict:
        """The job behind a red row, or its id and the row's name where the job does not read."""
        try:
            job = json.loads(self.run("gh", "api", "repos/%s/actions/jobs/%s" % (self.slug, job_id)))
            if isinstance(job, dict):
                return dict(job, id=job_id, name=job.get("name") or row.get("name"))
        except (Unavailable, ValueError):
            pass
        return dict(id=job_id, name=row.get("name"))

    def job_log(self, job_id: object) -> tuple:
        """(the job's log, "") or ("", the HTTP status of a log that is not there); a refusal raises. gh refuses a
        response holding terminal escapes, as nearly every job log does, unless told to pass them; a gh too old for
        the flag has no such refusal. They are taken out here, so none reaches a terminal or hides a secret."""
        path = "repos/%s/actions/jobs/%s/logs" % (self.slug, job_id)
        p = self.run("gh", "api", path, "--allow-escape-sequences", ok=(0, 1), raw=True)
        if p.returncode and "unknown flag" in p.stderr:
            p = self.run("gh", "api", path, ok=(0, 1), raw=True)
        if p.returncode:
            gone = NO_LOG_RE.search(p.stderr)
            if not gone:
                raise refusal(("gh", "api"), p.returncode, p.stderr)
            return "", gone[1]
        text = ESCAPES_RE.sub("", p.stdout)
        return "\n".join(STAMP_RE.sub("", s, count=1).rstrip() for s in text.splitlines()).strip(), ""

    def job_words(self, job: dict, log: str, gone: str) -> str:
        """One red job in words. A log that is not there is its own case and names no cause: neither the runner's nor
        the branch's."""
        name = "job %s" % (job.get("name") or job.get("id"))
        ran = "%s (%s) %s" % (name, job.get("conclusion") or "unread", self.ran_for(job))
        if gone and not job.get("conclusion"):   # a login that may not see the job gets the same 404
            return "%s: neither the job nor its log could be read (HTTP %s): the red stands, its cause unread" % (
                name, gone)
        if gone:
            return "%s and %s (HTTP %s): the red stands, its cause unread" % (
                ran, "left no log" if gone == "404" else "its log is no longer kept", gone)
        if not log:
            return ran + " and its log is empty: the red stands, its cause unread"
        lines = [s.strip() for s in ECHOED_RE.sub("", log).splitlines() if s.strip()]
        reds = [i for i, s in enumerate(lines) if failure_line(s)]
        # a green suite's words (`fatal: …`, `no proposal (ValueError)`) only fill what the failures leave
        reds = sorted(reds, key=lambda i: (not FAILED_RE.match(lines[i]), -i))[:API_RED_LINES]
        quoted = " | ".join([lines[i] for i in sorted(reds)] or lines[-5:])
        return "%s | %s%s" % (ran, self.last_case(log) + " | " if self.was_cut(job, log) else "", quoted)

    @staticmethod
    def ran_for(job: dict) -> str:
        try:
            began, ended = (time.strptime(job[k], "%Y-%m-%dT%H:%M:%SZ") for k in ("started_at", "completed_at"))
        except (KeyError, TypeError, ValueError):
            return "ran for a time that did not read"
        minutes = (calendar.timegm(ended) - calendar.timegm(began)) // 60
        started = job.get("steps") or job.get("runner_name") or job.get("runner_id")
        return ("ran " if started else "got no runner in ") + (   # GitHub may stamp the end a second before the start
            "%d min" % minutes if minutes > 0 else "under a minute")

    @staticmethod
    def was_cut(job: dict, log: str) -> bool:
        """True when the job was stopped, by its time cap or a cancel, or a step of it never reported its end."""
        return (job.get("conclusion") in ("cancelled", "timed_out")
                or any(isinstance(s, dict) and s.get("status") != "completed" for s in job.get("steps") or ())
                or any(map(CUT_RE.match, log.splitlines())))

    @staticmethod
    def last_case(log: str) -> str:
        """Where a cut job was, as its log (stamps off) tells it, never by a case of a command that had ended. What was
        interrupted is named by the traps, each part with its last case (a part may have ended: its header does not
        say). A pool that died with no trap printed nothing of what ran, so its started commands are named instead."""
        parts, outer, part = {}, "", None   # outer: stop_pool's section, None in one that ended
        started, ended, block, case = [], 0, "", ""   # block: the command whose log is being printed
        share = False   # a line only share.sh prints was seen: in any other log each `=== ` header opens a block
        for line in map(str.strip, OPEN_LINE_RE.sub(r"\1\n\2", log).splitlines()):
            # stop_pool speaks between two printed logs, never inside one
            section, piece = None if block else SECTION_RE.match(line), PART_RE.match(line)
            if section:
                outer = part = section[1] if section[2] == "interrupted" else None
                if part:
                    parts[part] = ""
            elif piece and outer is not None:
                before = (parts.get(outer) if outer else case) if piece[2] else ""
                part = (outer + "/" if outer else "") + piece[1]
                parts[part] = before or ""
            elif CASE_RE.match(line):
                if part:
                    parts[part] = line
                elif outer is not None:
                    case = line
            elif outer != "" or not line.startswith("=== "):
                continue
            elif SHARE_ENDED_RE.match(line):
                share, ended, block, part = True, ended + bool(block), "", None
                if started or line.startswith("=== rc=0 "):
                    parts.clear()   # it had ended: a trap's words in it, and its cases, are not where the job was
                    case = ""
            elif SHARE_DONE_RE.match(line) and not block:
                break
            elif not block and SHARE_STARTED_RE.match(line):
                share = True
                started.append(SHARE_STARTED_RE.match(line)[1])
            elif not block and line.endswith(": no log"):
                ended += 1
            elif not block and SHARE_NOTE_RE.match(line):
                share = True
            elif not block or not share:
                block, case, part = line[4:], "", None
                parts.clear()
        if parts:
            named = [(k, c) for k, c in parts.items() if not any(o.startswith(k + "/") for o in parts)]
            return "cut; the last case it printed: " + "; ".join("%s in %s" % (c or "none", k) for k, c in named)
        if started[ended:]:
            return "cut; started and not seen to end: " + ", ".join(started[ended:])
        if case:
            return "cut; the last case it printed: " + case
        if block:
            return "cut; in `%s`, which had printed no case" % block
        return "cut; every command it printed had ended" if ended else "cut; its log names no case"

    def moved_head(self) -> int:
        self.head_moved = True
        return self.failed("CI head moved or PR closed; rerun check for the current head")

    def wait(self, number, head, names, finish=True):
        try:
            return self.wait_checks(number, head, names, finish)
        except Unavailable as err:
            if isinstance(err, (Deadline, Dirty)):
                raise   # no read past the window, or after a confirmed conflict
            if self.head_glance(number, head) is not False:
                raise   # an unread head keeps the original no-answer reason
            return self.moved_head()

    def wait_checks(self, number, head, names, finish):
        self.head_moved = self.head_unread = False
        began = time.monotonic()
        deadline = began + self.window_s
        if self.pending is not None:
            deadline = min(deadline, self.pending)   # --ci-pending: the window from check's start
        self.deadline = self.window_end = deadline
        print("check: CI PR #%s, head %s; waiting up to %s min" % (number, head[:12], self.minutes), flush=True)
        check_due, head_due, self.tail_at = began, began, ghpoll.tail_start(began, deadline)
        last_check, interval = None, POLL
        probe_pending = False   # a PR observation not yet judged against fresh required contexts
        while time.monotonic() < deadline:
            # Reads are tried again after a timeout (patient); the unrun-cancel rerun write is tried once.
            # run() keeps each call inside the deadline, and a real red is returned after one try at the head.
            probe_head = (time.monotonic() >= head_due or
                          (not probe_pending and (self.dirty_since is not None or self.dirty_unsure) and
                           self.dirty_probed is not None and
                           time.monotonic() >= check_due and
                           time.monotonic() >= self.dirty_probed + DIRTY_PROBE))
            if probe_head and not self.patient(self.same_head, number, head):
                return self.moved_head()
            if probe_head:
                probe_pending = True
                head_due = time.monotonic() + HEAD_PROBE
                if self.pr_merge_state not in ("DIRTY",) + UNSURE_STATES:
                    self.dirty_since = None
                if last_check is not None:
                    # A PR-only response can lower the allowance before the next checks read.
                    check_due = max(check_due, self.next_check(last_check, interval))
            if time.monotonic() < check_due:
                # Conflict confirmation needs this poll's absence of required contexts too.
                # Wait for fresh checks without shortening their allowance backoff.
                self.wait_pause(check_due, head_due, deadline)
                continue
            # Empty REST lists mean no checks yet. Missing contexts wait; an unreadable response is unavailable.
            tail = time.monotonic() >= self.tail_at   # no names: every read there takes fresh statuses
            rows = self.pend_going(self.patient(self.checks, number, head=head, names=None if tail else names), head)
            groups = [[r for r in rows if r.get("name") == n] for n in self.judged_names(names, rows)]
            # A required failure is already a red verdict, even with another context pending
            # or absent. Waiting for both would let a timeout erase it as no verdict.
            reds = [r for g in groups for r in g if r.get("bucket") in {"fail", "cancel", "skipping"}]
            failed = bool(reds)
            if failed:
                # a red read withdraws ci-local-passed before its judgement's own reads (a helper killed meanwhile
                # falls back, never PENDING on a red head); only reds judged void cancels clear the flag
                with self.marks_lock:
                    self.red_judging = True
                    if self.pending is not None:
                        self.unmark("ci-local-passed")
                cancelled = self._void_reds(reds, head)
                if cancelled:
                    self.red_judging = False
                    if all(g and all(r.get("bucket") in TERMINAL for r in g) for g in groups):
                        self.existing_red = False
                        if not self.patient(self.same_head, number, head):
                            return self.moved_head()
                        accepted = any((head, m[1]) in self.cancel_reruns
                                       for m in (RUN_RE.search(str(r.get("link") or "")) for r in reds) if m)
                        try:
                            retrying = self.rerun_cancelled(reds, head)
                        except Unavailable as e:
                            if accepted and _transient_wait(e):
                                raise   # a rerun accepted on an earlier poll is running: no reason to stop waiting
                            raise Unavailable("CI run cancelled whole: %s; rerun unavailable (%s)" % (cancelled, e)) from None
                        if not retrying:
                            raise Unavailable("CI run cancelled whole: %s; rerun it" % cancelled)
                    # no verdict from it (the newest read wins, so no red an earlier read kept): the other required
                    # contexts are waited for, and a red there stays a red
                    self.existing_red = failed = False
            else:
                self.void_cancels = {}
            if not failed:
                if not any(groups):
                    if probe_pending:
                        # An allowance pause or a checks read waited out leaves the PR's answer minutes old: ask once
                        # more before confirming a conflict. No answer leaves the DIRTY already read standing.
                        if (self.dirty_since is not None and
                                (not probe_head or time.monotonic() - self.pr_read_at > PR_FRESH) and
                                self.head_glance(number, head) is False):
                            return self.moved_head()
                        self.dirty_seen(number, head, self.pr_merge_state)
                else:
                    self.dirty_since, self.dirty_unsure = None, False
                self.queued_too_long(groups)
            probe_pending = False   # consume each PR observation once, including when checks are present
            if failed or (not reds and all(g and all(r.get("bucket") in TERMINAL for r in g) for g in groups)):
                return self.wait_verdict(number, head, names, rows, groups, failed, finish)
            ghpoll.start_whole(self, number, head, names, rows, time.monotonic() - began >= WHOLE_START_S)
            last_check = time.monotonic()
            interval = ghpoll.wait_interval(self.judged_names(names, rows), rows, POLL, POLL_END, POLL_JITTER)
            try:
                import ci_capture
                ci_capture.observe(self, number, head, names, rows, until=min(self.next_check(last_check, interval), head_due))
            except Exception:  # cq: broad-silent capture is advisory, the check's normal verdict still runs
                pass
            # Advisory work uses the existing pause, rather than postponing the next required checks read.
            check_due = self.next_check(last_check, interval)
            self.wait_pause(check_due, head_due, deadline)
        raise Deadline(WAIT_EXPIRED)

    def wait_verdict(self, number: object, head: str, names: list, rows: list, groups: list,
                     failed: bool, finish: bool) -> int:
        # The newest verdict read is the one kept: only a read green clears an earlier red, never pending.
        self.existing_red = failed
        judged = self.judged_names(names, rows)
        failures = [r for r in rows if (r.get("bucket") in {"fail", "cancel"} and (r.get("name") in judged
                                         or r.get("name") not in (LINUX_CTX, *ROUND_CTXS.values())))
                    or (r.get("name") in judged and r.get("bucket") == "skipping")]
        # A red is a verdict already: a PR read that does not answer must not hold it, nor lose its rows, nor may a
        # signal during that read (stop() says them).
        if failed:
            self.hold_reds(failures)
            try:
                import ci_capture
                ci_capture.observe(self, number, head, names, rows, failed=True)
            except Exception:  # cq: broad-silent capture cannot turn a failed check into a different verdict
                pass
        held = self.head_glance(number, head) if failed else self.patient(self.same_head, number, head)
        self.head_unread = held is None   # complete() reads it again
        if held is False:
            self.reds = []   # another head's
            return self.moved_head()
        passed = sum(bool(g) and all(r["bucket"] == "pass" for r in g) for g in groups)
        self.ci_passed = passed
        if passed == len(names):
            for n in judged:
                self.say(time.strftime("%H:%M") + " rc=0 0s CI " + n)
            if finish:
                self.say("DONE %d/%d" % (passed, len(names)))
            return 0
        self.red_rows(failures)
        return self.failed("%d/%d CI checks passed" % (passed, len(names)))

    def next_check(self, last_check: float, interval: float) -> float:
        pause = self.polls.pause(time.time(), time.monotonic() - last_check)
        return ghpoll.next_check(last_check, interval, pause, POLL_TAIL, self.tail_at)

    def wait_pause(self, check_due, head_due, deadline):
        wake = min(check_due, head_due, deadline)
        time.sleep(max(0, wake - time.monotonic()))

    def dirty_seen(self, number: object, head: str, state: str) -> None:
        """Dirty when two probes DIRTY_PROBE s apart, each with no required context, read the PR DIRTY and find this
        head lacking main's fetched tip. A head that holds main cannot conflict with it, so that DIRTY is the state
        before this push; and one probe alone may meet a stale DIRTY just as main moves on (a probe that reads
        otherwise, or a poll with a context, starts the count again: wait()). A state GitHub has not computed yet says
        neither: it keeps a first probe's DIRTY and is read again at the next checks poll, not at the next routine PR read."""
        now = time.monotonic()
        if self.dirty_probed is not None and now - self.dirty_probed < DIRTY_PROBE:
            return
        self.dirty_probed = now
        self.dirty_unsure = state in UNSURE_STATES   # not computed yet: read again at the next checks poll
        if state != "DIRTY":
            if not self.dirty_unsure:
                self.dirty_since = None
            return
        try:
            self.patient(self.git, "fetch", "--no-tags", "origin", "+refs/heads/main:refs/remotes/origin/main")
        except Unavailable as e:
            if _transient_wait(e):
                raise
            self.dirty_since, self.dirty_unsure = None, True   # main's tip unread: no DIRTY told, asked again
            return
        if self.git("merge-base", "--is-ancestor", "origin/main", head, ok=(0, 1, 128), raw=True).returncode == 0:
            self.dirty_since = None
            return
        if self.dirty_since != head:
            self.dirty_since = head
            return
        self.existing_red = False
        # DIRTY confirmed: no verdict is owed from here, so the passed marker goes at once, not at retake() (a helper
        # killed between them would leave check's kill road saying PENDING on a PR GitHub runs no CI for)
        with self.marks_lock:
            self.dirty_read = True
            if self.pending is not None:
                self.unmark("ci-local-passed")
        raise Dirty(dirty_why(number))

    def cancelled_whole(self, reds: list, head: "str | None") -> str:
        """The reds named, "<context> (run <id>)", when every required red is a run or job cancelled whole: each failed
        job behind it a cancel that is no verdict (void_cancel; a status a workflow posted links its run, whose poster
        may be green), no earlier attempt of it (earlier_ran) nor earlier run of it on head (history_ran) ran and
        failed; else "". Such a cancel is no verdict on this tree (dirty-pr-ci-wait); a job past its timeout, a cancel
        beside a failure, or a lookup that does not read keeps the red. wait() reads the names once every other
        required context has ended."""
        named = []
        listed = False   # this row's jobs read all cancelled: past that, a read cut short is no verdict, before it a red
        try:
            for at, row in enumerate(reds):
                listed = False
                m = RUN_RE.search(str(row.get("link") or ""))
                if not m:
                    return ""
                if m[2] and row.get("bucket") != "cancel":
                    # a job's own row: GitHub buckets a cancelled job "cancel", so any other red is no cancel, and
                    # no further read may let the window's end drop it (a real red stays FAILED, as on main)
                    return ""
                if m[2]:
                    jobs = [self._api("repos/%s/actions/jobs/%s" % (self.slug, m[2]))]
                else:
                    if self._api("repos/%s/actions/runs/%s" % (self.slug, m[1])).get("status") != "completed":
                        return ""
                    jobs = [j for j in self._pages("repos/%s/actions/runs/%s/jobs?per_page=100" % (self.slug, m[1]),
                                                   "jobs")
                            if isinstance(j, dict) and j.get("conclusion") not in GREEN]
                if not jobs or any(not isinstance(j, dict) or j.get("status") != "completed"
                                   or j.get("conclusion") != "cancelled" for j in jobs):
                    return ""
                listed = True
                if any(isinstance(s, dict) and s.get("conclusion") == "failure"
                       for j in jobs for s in j.get("steps") or ()):
                    return ""   # a step failed before the cancel: a red no read is needed for, judged before any read
                if not all(self.void_cancel(j) for j in jobs):
                    return ""
                if any(self.earlier_ran(j, cancels_too=False) for j in jobs) \
                        or self.history_ran(row, head, cancels_too=False):
                    return ""
                self.cancel_jobs[self._red_key(head, row)] = jobs
                named.append("%s (run %s)" % (row.get("name"), m[1]))
        except Unavailable as e:
            if _transient_wait(e):
                # A timeout or deadline mid-read on jobs already read all cancelled never proved a test failure: no
                # red. Before that read a `fail` row may be a suite that ran and failed: its red stands, as red_why's
                # (a lookup that runs out of time never clears a red; the landing review, 2026-12-03)
                # the same for a `fail` row not reached yet: a red behind this read stands too (the narrow round)
                if (not listed and row.get("bucket") == "fail") \
                        or any(r.get("bucket") == "fail" for r in reds[at + 1:]):
                    self.existing_red = True
                raise
            return ""
        except (ValueError, TypeError, AttributeError):
            return ""
        return "; ".join(dict.fromkeys(named))

    def rerun_cancelled(self, reds: list, head: str) -> bool:
        """Rerun only unrun cancels, once per run, then wait for a new attempt's verdict. False says no verdict.
        Validate every job the workflow-wide write can restart, including nonrequired jobs. Cached rows stay pending
        until the jobs or run attempt advance; invalidating them makes the next poll read the new jobs. The write is never
        retried after a timeout, since GitHub may already have accepted it."""
        runs = {}
        for row in reds:
            jobs = self.cancel_jobs.get(self._red_key(head, row), [])
            if not jobs or not all(unrun_cancel(j) for j in jobs):
                return False
            m = RUN_RE.search(str(row.get("link") or ""))
            runs.setdefault(m[1], []).extend(jobs)
        pending = []
        try:
            for run_id, jobs in runs.items():
                run = self._api("repos/%s/actions/runs/%s" % (self.slug, run_id))
                if run.get("head_sha") != head:
                    return False   # gather may link a waited-on older head's run: rerunning it tests that head
                attempt = int(run.get("run_attempt") or 1)
                job_attempt = max(int(j.get("run_attempt") or 1) for j in jobs)
                previous = self.cancel_reruns.get((head, run_id))
                if previous is not None:
                    if run.get("status") == "completed" and attempt > previous and job_attempt > previous:
                        return False   # the rerun was cancelled before starting too
                elif attempt != 1 or job_attempt != 1:
                    return False   # already rerun, even by another check or a person
                elif run.get("status") == "completed":
                    all_jobs = self._pages("repos/%s/actions/runs/%s/jobs?per_page=100" % (self.slug, run_id), "jobs")
                    if not all_jobs or any(not isinstance(j, dict) or j.get("status") != "completed" for j in all_jobs):
                        return False
                    candidates = [j for j in all_jobs if j.get("conclusion") not in GREEN]
                    if not candidates or not all(unrun_cancel(j) and int(j.get("run_attempt") or 1) == attempt
                                                 for j in candidates):
                        return False
                    pending.append((run_id, attempt))
                # A reopened run or a stale job row is no new cancel verdict. Drop its cached judgement so the
                # next poll sees the newest attempt, including a rerun that completed between two polls.
                if previous is not None or run.get("status") != "completed":
                    # a run link's key moves with its attempt (_red_key), but a judgement made from jobs no newer
                    # than the rerun attempt (a lagging jobs list) must not outlive its poll
                    stale = previous is not None and job_attempt <= previous
                    for row in reds:
                        rm = RUN_RE.search(str(row.get("link") or ""))
                        if rm[1] == run_id and (rm[2] or stale):
                            self.void_cancels.pop(self._red_key(head, row), None)
        except (ValueError, TypeError, AttributeError):
            return False
        for run_id, attempt in pending:
            self.cancel_reruns[head, run_id] = attempt
            self.gh("run", "rerun", run_id, "--failed")
            print("check: CI run %s cancelled before any step ended; rerunning failed jobs once" % run_id, flush=True)
        return True

    def owns(self, pr: dict, remote: "str | None") -> str:
        """"" when this caller owns the PR's branch for a retake of main, else why not: an unheld launch's armed
        automerge would land a new head unreviewed; a PR with none of check's mark, a hold note or /finish's
        curation is someone else's; a remote head this checkout lacks would be lost to a rewrite."""
        body = pr.get("body") or ""
        if self.launched(pr):
            return "a PR /finish launched is unheld; `pr restack` or /finish's rebase first"
        if not (MARK in body or CURATED in body or any(n in body for n in getattr(self._core(), "HOLD_NOTES", ()))):
            return "not a PR check or /finish opened"
        if self.builder and CURATED in body:
            return "a vendor build never rebases a PR /finish curated"   # run-vendor holds it PENDING, as main did
        if not remote or self.git("merge-base", "--is-ancestor", remote, "HEAD",
                                  ok=(0, 1, 128), raw=True).returncode != 0:
            return "its head holds commits this checkout lacks"
        return ""

    def retake(self, pr: dict, remote: "str | None", names: list, why: str) -> int:
        """Say the DIRTY read at once, then, where the caller owns the branch, take main once and wait on the new head
        (the header). Anyone else's PR, or a second DIRTY read, is Dirty: check's PENDING names it."""
        print("check: " + why, flush=True)
        # GitHub runs no CI on a DIRTY PR: until complete() enters on a new head, no verdict is owed (no PENDING)
        with self.marks_lock:
            self.dirty_read = True
            if self.pending is not None:
                self.unmark("ci-local-passed")
        if self.retaken:
            raise Dirty(why + ", again after main was taken")
        if self.merge_main == "never":
            # "main moved;" first: run-vendor reads that prefix as a moved main to prepare again, never a red tree;
            # before owns(), whose refusals matter only to a retake that writes (a curated PR under --builder)
            # a local input already red is named: a caller that takes a moved main for no verdict must not miss it
            red = "a local input failed (%s); " % "; ".join(self.local_red) if self.local_red else ""
            return self.failed("main moved; %s%s; use /finish to rebase before CI" % (red, why))
        not_ours = self.owns(pr, remote)
        if not_ours:
            raise Dirty("%s (%s)" % (why, not_ours))
        if self.git("status", "--porcelain") or self.git("rev-parse", "HEAD") != self.local_head:
            # the wait may have lasted hours: a session's edit or commit since is never rebased or merged around
            return self.failed("CI head moved or worktree changed; rerun check")
        self.retaken = True
        self.window_end = time.monotonic() + self.window_s   # retake's own calls get a window, not the spent one
        common = self._core()
        branch = self.git("symbolic-ref", "--quiet", "--short", "HEAD")
        self.hold(pr, common)   # before any push: held already where check or /finish took it, else held now
        if CURATED in (pr.get("body") or ""):
            print("check: rebasing onto origin/main, then pushing with a lease on %s" % remote[:12], flush=True)
            self.commit_as(common)
            try:
                self.git("-c", "core.editor=true", "rebase", "--no-autostash", "origin/main", timeout=REBASE_TIMEOUT)
            except Deadline:
                raise   # run() refused to start it: no rebase exists to abort
            except Timeout:
                try:
                    self.git("rebase", "--abort", cleanup=True)
                except Unavailable:
                    return self.failed("rebase onto origin/main could not be aborted; inspect the worktree")
                raise
            except Unavailable:
                files = self.git("diff", "--name-only", "--diff-filter=U", cleanup=True).splitlines()
                try:
                    self.git("rebase", "--abort", cleanup=True)
                except Unavailable:
                    return self.failed("rebase onto origin/main could not be aborted; inspect the worktree")
                return self.failed("rebase onto origin/main conflicted: %s (%s)" % (", ".join(files) or "?", why))
            self.local_red = []   # the inputs judged a tree main has now changed; they run again on the new head
            self.existing_red = False
            step = "inputs"
            try:
                commands = self.refresh_inputs()
                head = self.git("rev-parse", "HEAD")
                step = "label"
                self.round_label(pr)   # a full ask must not leave a round's label for its new head (the S1 review)
                self.ask_ci(pr, head, expect_head=remote)   # right before push: avoids spurious labeled run on old tip or leak on rebase conflict
                step = "push"
                self.push_lease(branch, remote, head)
            except PushUncertain:
                self.record_finish_push(branch, head)
                print("check: the lease push timed out and origin could not be read; keeping the rebase", flush=True)
                raise
            except (Unavailable, check_quality.Failed) as e:
                # a rebased branch no PR holds would diverge from origin for good: back to the head it read
                try:
                    self.git("reset", "--keep", self.local_head, cleanup=True)
                except Unavailable:
                    return self.failed("lease push refused, and the rebase could not be undone; inspect the worktree")
                # the step that failed, named by where it failed, never by its text (wharf-runs-ask-ci-line, logbook
                # #2136: a refused ci-asked label read as a failed push that was never tried; a timed-out label write
                # or the window's end read as the inputs, the landing review)
                print("check: %s; the rebase is undone" % (
                    "the --ci-wait window ended before the push (no push was tried)"
                    if isinstance(e, Deadline) and step != "push"
                    else "the lease push did not land" if step == "push"
                    else str(e) if isinstance(e, (HeadMoved, check_quality.Failed))
                    else "a label on the PR did not land (no push was tried)" if step == "label"
                    else "the contract's inputs did not read (no push was tried)"), flush=True)
                raise
            self.record_finish_push(branch, head)
            self.local_head = head
            self.mark_entered(head)
            self.rehead()   # the run now judges the rebased head (check --main-red's meta, as check()'s merge)
        else:
            print("check: merging origin/main, then pushing", flush=True)
            failed = self.merge_origin_main(common)
            if failed is not None:
                return failed
            self.local_red = []   # the inputs judged a tree main has now changed; they run again on the new head
            self.existing_red = False
            self.rehead()   # before the inputs, as in check()
            commands = self.refresh_inputs()
            head = self.local_head = self.git("rev-parse", "HEAD")
            self.round_label(pr)
            self.ask_ci(pr, head)   # right before push: avoids spurious labeled run on old tip or leak on merge conflict
            self.push_judged(branch, head)
            self.mark_entered(head)
        return self.waited(pr, head, names, commands)   # a second DIRTY read: retaken, said, no verdict

    def push_judged(self, branch: str, head: str) -> None:
        """Push the one head check judged, tried again after a timeout, and record it as the landing's own only where
        this push may have sent it: a head origin's branch already held (the checkpoint hook's push, anyone's) was not
        sent here and still parks (R5). Origin is read before the push, never from its last answer: a try that landed
        before its timeout answers up to date. A read that fails vouches for nothing; a push still unanswered when the
        window ends may have landed, so it is recorded as an uncertain lease push is; a refused one never is."""
        fresh = self.finish_state() is not None and self.origin_lacks(branch, head)
        timed_out = False

        def push():
            nonlocal timed_out
            try:
                self.git("push", "origin", head + ":refs/heads/" + branch)
            except Timeout:
                timed_out = True
                raise

        try:
            self.patient(push)
        except Unavailable:
            if fresh and timed_out:
                self.record_finish_push(branch, head)
            raise
        if fresh:
            self.record_finish_push(branch, head)

    def origin_lacks(self, branch: str, head: str) -> bool:
        """Whether origin answers, and its branch does not name head."""
        try:
            return self.git("ls-remote", "origin", "refs/heads/" + branch).split()[:1] != [head]
        except Unavailable:
            return False

    def finish_state(self) -> "Path | None":
        """The autofinish.json of the live landing this session is, else None."""
        sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
        if not sid:
            return None
        try:
            gd = subprocess.run(["git", "-C", str(self.wt), "rev-parse", "--absolute-git-dir"], capture_output=True,
                                text=True, timeout=30, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return None
        git_dir = gd.stdout.strip() if gd.returncode == 0 else ""
        if not os.path.isabs(git_dir):
            return None
        path = Path(git_dir) / "claude" / "autofinish.json"
        try:
            pre = json.loads(path.read_text())
        except (OSError, ValueError):
            return None
        if not isinstance(pre, dict) or pre.get("session") != sid or pre.get("ended"):
            return None
        return path

    def record_finish_push(self, branch: str, head: str) -> None:
        """Record a head check --ci pushed in the owning finish's protected state (ci-push-head-owned).
        Serialized with pr ready and autofinish-run on autofinish.json.rw.lock so concurrent writes never clobber."""
        path = self.finish_state()
        if path is None or not branch or not re.fullmatch(r"[0-9a-f]{40}", head or ""):
            return
        sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
        lock_path = path.with_name(AF_STATE_RW_LOCK)
        try:
            with open(lock_path, "a") as lk:
                fcntl.flock(lk.fileno(), fcntl.LOCK_EX)
                try:
                    state = json.loads(path.read_text())
                except (OSError, ValueError):
                    return
                if not isinstance(state, dict) or state.get("session") != sid or state.get("ended"):
                    return
                same = state.get("ci_pushed_branch") == branch
                heads = [h for h in (state.get("ci_pushed_heads") or [])
                         if isinstance(h, str) and re.fullmatch(r"[0-9a-f]{40}", h)] if same else []
                heads = [h for h in heads if h != head][-(OWNED_HEADS_MAX - 1):] + [head]
                state.update(ci_pushed_branch=branch, ci_pushed_heads=heads)
                tmp = path.with_name(".%s.%d.%d" % (path.name, os.getpid(), threading.get_ident()))
                try:
                    tmp.write_text(json.dumps(state) + "\n")
                    os.replace(tmp, path)
                except OSError:
                    with contextlib.suppress(OSError):
                        tmp.unlink()
                    raise
        except OSError:
            return

    def push_lease(self, branch: str, remote: str, head: str) -> None:
        """Push head over the PR's head with a lease on the sha read: never tried again blind (a forced push is no
        idempotent read); a push that did not answer counts only where origin's branch now names head."""
        try:
            self.git("push", "--force-with-lease=refs/heads/%s:%s" % (branch, remote), "origin",
                     head + ":refs/heads/" + branch)
        except Timeout:
            try:
                said = self.patient(self.git, "ls-remote", "origin", "refs/heads/" + branch).split()
            except Unavailable as check_err:
                raise PushUncertain("lease push timed out, and origin could not be read (%s)" % check_err) from None
            if said[:1] != [head]:
                raise

    def queued_too_long(self, groups):
        """Unavailable when a pending required job has sat in GitHub's hosted queue past QUEUE_BOUND with no runner;
        read every QUEUE_PROBE s at most. A job that is running, or queued for a self-hosted runner, is waited for:
        slow CI is never a reason to leave it (hosted-ci-never-blocks)."""
        now = time.monotonic()
        if self.queue_probed is not None and now - self.queue_probed < QUEUE_PROBE:
            return
        self.queue_probed = now
        for row in (r for g in groups for r in g if r.get("bucket") == "pending"):
            why = self.never_started(row, queued=True)
            if why:
                # a red read on this tree earlier (green()) stands: a rerun still queued is no verdict (round 2)
                raise Unavailable("hosted CI did not start: %s — %s" % (row.get("name"), why))

    def road(self, probe=False):
        """The core and this checkout's GitHub slug, or NoRoad. Before gh, a fetch, a push or any PR mutation; with
        PROBE nothing is printed either (`check_ci.py road`, what check asks before it lets a local option run)."""
        common = self.common = self.fence(probe)
        self.workflow()
        url = self.git("remote", "get-url", "origin", ok=(0, 2, 128))   # 2: git's exit for a remote that is not there
        self.slug = common.repo_slug(url) if url else None
        if not self.slug:
            raise NoRoad("origin is not a GitHub repo")
        return common

    def check(self):
        self.started = time.monotonic()
        common = self.road()
        if not shutil.which("gh"):
            raise Unfit("no gh on this host: install it and sign in, then run check again")
        branch = self.git("symbolic-ref", "--quiet", "--short", "HEAD", ok=(0, 1))
        if not branch.startswith("claude/"):
            raise Unfit("CI judges a claude/* branch of its own, and this checkout is on %s: run check from the "
                        "branch's worktree" % (branch or "no branch"))
        if self.git("status", "--porcelain"):
            raise Unfit("uncommitted work is not on the CI head: commit first, then run check again")
        names = self.required()
        # every gate a repo with no CI road for this checkout fails is above: no answer from here on is no verdict
        self.on_road = True
        commands = self.refresh_inputs()
        self.local_head = self.git("rev-parse", "HEAD")
        pr = self.find_pr(branch)
        pr_head = pr.get("headRefOid") if pr else None
        has_asked = self.asked_for(pr)
        self.had_round = self.labelled(pr, CI_ROUND)   # read here: hold() rewrites the labels before round_label()
        reuse = self.green(pr, names)
        # same_head also read mergeability. A cached verdict can predate a conflict with main.
        if ((reuse or self.existing_red) and self.builder and self.merge_main == "never"
                and pr_head == self.local_head and self.pr_merge_state == "DIRTY"):
            self.patient(self.git, "fetch", "--no-tags", "origin", "+refs/heads/main:refs/remotes/origin/main")
            if self.git("merge-base", "origin/main", "HEAD") != self.git("rev-parse", "origin/main"):
                return self.retake(pr, pr_head, names, dirty_why(pr["number"]))
        if reuse:
            if has_asked:
                self.claim_ask(pr_head, pr["number"])
            return self.complete(pr["number"], pr["headRefOid"], names, commands, reused=True)
        if self.existing_red:
            if has_asked:
                self.claim_ask(pr_head, pr["number"])
            return self.waited(pr, pr["headRefOid"], names, commands)
        if not pr and self.find_pr(branch, state="merged"):
            # A spent worktree must not recreate its deleted branch or open a stale PR.
            raise Unfit("branch already landed: start a new one for new work")
        self.patient(self.git, "fetch", "--no-tags", "origin", "+refs/heads/main:refs/remotes/origin/main")
        names = self.required()
        base = self.git("merge-base", "origin/main", "HEAD")
        needs_merge = base != self.git("rev-parse", "origin/main")
        if needs_merge:
            if self.merge_main == "never":
                if pr and pr.get("headRefOid") == self.local_head:
                    if self.read_merge_state(pr["number"]) == "DIRTY":
                        return self.retake(pr, pr.get("headRefOid"), names, dirty_why(pr["number"]))
                needs_merge = False
            else:
                body = (pr or {}).get("body") or ""
                ready = pr and not pr.get("isDraft") and ("curated by `/finish`" in body
                         or (MARK not in body and common.HOLD_NOTE not in body))
                if ready and not self.merge_main:
                    if self.read_merge_state(pr["number"]) == "DIRTY":
                        return self.retake(pr, pr.get("headRefOid"), names, dirty_why(pr["number"]))
                    raise Unfit("PR readied by /finish and main moved: rebase it on origin/main, then run check again")
        if pr and self.launched(pr) and not self.merge_main:
            # A PR `/finish` launched: `pr ready` spent CI's hold, and nothing would take a new one
            # off, so holding it again turns automerge off for good. Its own head is only waited on;
            # a newer local tip is held first by `pr hold` (/finish 11.2), or checked here.
            if pr.get("headRefOid") == self.local_head:
                # A lander road's `lander-hold` (no `hold`, so launched() still reads it so) makes check-linux skip a
                # push nobody asked for: ask on this head, or the wait is for a status that never comes (ci-solid
                # S13's build review). The label event runs the trigger on the current tip; unask_ci clears it.
                if any(isinstance(l, dict) and l.get("name") == "lander-hold" for l in pr.get("labels") or []):
                    self.ask_ci(pr, pr["headRefOid"], pushing=False)
                return self.waited(pr, pr["headRefOid"], names, commands)
            raise Unfit("PR launched by /finish is unheld; `pr hold` first")
        # Ensure the label exists; an already-existing label returns nonzero. hold()/create
        # must themselves succeed, so a network/auth failure cannot leave a ready PR unheld.
        self.gh("label", "create", "hold", "--color", "B60205", "--description", "automerge stays off while set", ok=(0, 1))
        if pr:
            self.hold(pr, common)  # before any push: an existing ready PR must not automerge
        if needs_merge:
            failed = self.merge_origin_main(common)
            if failed is not None:
                return failed
            self.rehead()   # before the inputs: a quality red on the merged tree is that head's
        commands = self.refresh_inputs()   # a build merge or fetched main may have changed the contract
        head = self.local_head = self.git("rev-parse", "HEAD")
        if pr:
            self.round_label(pr)   # before ci-asked: its labeled event starts the trigger, which reads ci-round live
            self.ask_ci(pr, head)  # right before push: held PR's synchronize (or no-op push's labeled) needs ci-asked on
        self.push_judged(branch, head)   # the head judged, never a later commit
        if pr:
            return self.published(pr, head, names, commands, common)
        if not pr:
            body_file = self.out / "ci-pr.md"
            body_file.write_text("Build check through PR CI. `/finish` still curates and lands this branch.\n\n"
                                 + MARK + "\n\n" + common.CI_HOLD_NOTE + "\n\n" + (CI_ASKED_PIN % head) + "\n")
            # gh labels in a second call; a failed label call must leave a draft, never arm automerge.
            self.claim_ask(head, branch)   # before the create: one cut short may have made the PR; gh finds it by branch
            created = self.gh("pr", "create", "--draft", "--head", branch, "--base", "main", "--label",
                              self.create_labels(), "--title", wip_title(branch), "--body-file", str(body_file))
            self.claim_ask(head, url_pr(created))   # by gh's URL, else still the branch
            pr = self.find_pr(branch)
        if not pr:
            raise Unavailable("no open PR")
        return self.published(pr, head, names, commands, common)

    def published(self, pr: dict, head: str, names: list, commands: list, common: object) -> int:
        """Record the confirmed push before further PR operations; their failure still owes local-input verdicts."""
        if self.asked_ci:
            self.asked_pr = pr["number"]   # a created draft whose URL gh did not print was claimed by its branch
        self.mark_entered(head)
        self.pr_draft = bool(pr.get("isDraft"))
        if not self.pr_draft:
            self.live_ready_head = head
        try:
            self.hold(pr, common)
            if pr.get("isDraft"):
                self.gh("pr", "ready", str(pr["number"]))   # held before leaving draft
                self.pr_draft = False
                pr["isDraft"] = False
                self.live_ready_head = head
        except (Unavailable, OSError, ValueError, TypeError, KeyError, AttributeError) as err:
            if self.pending is None:
                raise
            return self.complete(pr["number"], head, names, commands, unavailable=err)
        return self.waited(pr, head, names, commands)

    def waited(self, pr: dict, head: str, names: list, commands: list) -> int:
        """complete() on head; a DIRTY read in its wait is retake()'s, its local inputs already stopped."""
        if not pr.get("isDraft"):
            self.live_ready_head = head
        try:
            return self.complete(pr["number"], head, names, commands)
        except Dirty as e:
            return self.retake(pr, head, names, str(e))

    def abort_timed_merge(self, before: str) -> bool:
        """A merge that ran out of time undone: True only once the checkout is as it stood before it (HEAD is BEFORE, no
        index.lock, no MERGE_HEAD, `status --porcelain` empty: the CI road refuses any dirt before it merges). A git
        killed by the timeout (SIGKILL) may leave a stale lock and part of main's tree as untracked files, or a merge
        already committed; those read False, "inspect the worktree", never no answer (S1's landing review, probed)."""
        try:
            self.git("merge", "--abort", cleanup=True)
        except Unavailable:
            pass   # nothing in progress to abort (killed before it began, or after it committed): judged below
        try:
            head = self.git("rev-parse", "HEAD", cleanup=True)
            lock = self.git("rev-parse", "--git-path", "index.lock", cleanup=True)
            started = self.git("rev-parse", "-q", "--verify", "MERGE_HEAD", ok=(0, 1), cleanup=True)
            changed = self.git("status", "--porcelain", cleanup=True)
        except Unavailable:
            return False
        lock = lock if os.path.isabs(lock) else os.path.join(self.wt, lock)
        return head == before and not os.path.exists(lock) and not started and not changed

    def commit_as(self, common: object) -> None:
        """What a merge or a rebase here writes on the branch names no confidential scope in an open repo: the core's
        commit_names, set once for this process's git calls (planmerge's too)."""
        if hasattr(common, "commit_names"):   # else a core from before the rule
            os.environ.update(common.commit_names(self.wt, "check"))

    def merge_origin_main(self, common: object) -> "int | None":
        """Merge origin/main into this branch (planmerge settles plan headers); None when merged, else failed()'s rc."""
        before_merge = self.git("rev-parse", "HEAD")
        merging = self.git("rev-parse", "origin/main")   # the sha merged, read once: a fetch may move the name
        self.commit_as(common)
        try:
            # -m: git's own subject names the branch, and so its host (node-identity-redo R7)
            self.git("merge", "--no-edit", "-m", "Merge origin/main: the check runs on current main", "origin/main")
        except Deadline:
            raise   # run() refused to start it: no merge exists to abort
        except Timeout:
            # out of time, not a conflict (the window caps the call: S1's landing review): abort, then no answer
            if not self.abort_timed_merge(before_merge):
                return self.failed("merge of origin/main could not be aborted; inspect the worktree")
            raise
        except Unavailable:
            # Read before settle stages them: a commit refused after it still names the files (the landing's review)
            files = self.git("diff", "--name-only", "--diff-filter=U", cleanup=True).splitlines()
            try:
                if not planmerge.settle(self.wt, common):
                    raise
                # strip: MERGE_MSG's "# Conflicts:" lines never reach a settled merge's message
                self.git("commit", "--no-edit", "--cleanup=strip")
            except (Timeout, Deadline):
                # the settled commit ran out of time: no conflict to report, the merge is aborted and no answer read
                if not self.abort_timed_merge(before_merge):
                    return self.failed("merge of origin/main could not be aborted; inspect the worktree")
                raise
            except Unavailable:
                try:
                    self.git("merge", "--abort", cleanup=True)
                except Unavailable:
                    return self.failed("merge of origin/main could not be aborted; inspect the worktree")
                return self.failed("merge of origin/main conflicted: " + ", ".join(files))
        if not planmerge.recount(self.wt, common, before_merge, merging):
            # "merge of origin/main" first: run-vendor reads that prefix as a hold, never a red check
            return self.failed("merge of origin/main: its plan headers could not be recounted")
        return None


def road(wt: str) -> int:
    """`check_ci.py road <checkout>`: `ci`, or `local — <why>` for a checkout with no CI road. An answer that did not
    read is `ci`: check refuses a whole local run there, never the other way round."""
    try:
        CI(wt, wt, 0, "never").road(probe=True)
    except NoRoad as e:
        print("local — %s" % e)
        return 0
    except (Unavailable, OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    print("ci")
    return 0


def main():
    if sys.argv[1:2] == ["road"]:
        return road(sys.argv[2])
    merge = "never" if sys.argv[4] == "never" else sys.argv[4] == "1"
    ci = CI(sys.argv[1], sys.argv[2], int(sys.argv[3]), merge)

    def stop(sig, frame):
        # each local input runs in a group of its own (complete()), which a kill of check's group no longer reaches:
        # stop those groups here, then die of the signal as before. A second signal mid-cleanup (run-vendor's group
        # TERM, then check's trap's own) is ignored: run again, the handler found the leader reaped and died before
        # the first call's SIGKILL reached a TERM-ignoring child; and each group is stopped, its leader reaped or not
        for other in caught:
            signal.signal(other, signal.SIG_IGN)
        for p in ci.jobs:
            ci.stop_local(p)
        p = ci.active_proc
        ci.active_proc = None
        if p is not None and p.returncode is None:
            ci.stop_local(p)
        with contextlib.suppress(OSError, RuntimeError):   # RuntimeError: the signal met a print half done
            ci.say_reds()
        if ci.asked_ci:
            ci.unmark("ci-local-passed")   # its ask goes: check must not say this head's verdict is still owed
        ci.release_ask()   # a killed check owes no verdict: its ask goes with it (ci-asked-sticks)
        signal.signal(sig, signal.SIG_DFL)
        os.kill(os.getpid(), sig)
    caught = []
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        # never one ignored at the start: nohup's SIGHUP, and SIGINT for a background job of bash, stay ignored, so a
        # hangup never ends a helper bin/check (which cannot trap them either) would outlive and read as no answer
        if signal.getsignal(sig) != signal.SIG_IGN:
            signal.signal(sig, stop)
            caught.append(sig)
    rc = None
    try:
        rc = settle(ci)
    finally:
        if rc != PENDING or not ci.verdict_owed():
            # a refusal, a timeout or an early exit after the ask owes no verdict (including a --builder PENDING end
            # where push, draft, dirty, cancelled-whole or already-green left no verdict owed); a PENDING whose
            # asked head is live on an open ready PR keeps `ci-asked` so its CI run does not skip (ci-asked-sticks)
            ci.release_ask()
    return rc


def settle(ci: "CI") -> int:
    """ci.check()'s answer, or the one its Unavailable or error turns into (main()'s road)."""
    try:
        return ci.check()
    except check_quality.Failed as e:
        return ci.failed(str(e))
    except (Unavailable, OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        # Do not echo arbitrary exception messages (subprocess errors may contain a remote URL): an Unavailable
        # says its own reason, anything else its type and line, so a bug never reads as an outage (ci-fallback-why).
        why = str(e) if isinstance(e, Unavailable) else internal(e)
        if isinstance(e, Dirty):
            ci.dirty_read = True
        elif why.startswith(("CI run cancelled whole", "hosted CI did not start")):
            ci.no_verdict_end = True
        if ci.existing_red:
            # A red already read on this exact tree stays red: CI going quiet after it (a timeout,
            # an unreadable answer) must never turn it into a local green.
            ci.defer_failure = False
            return ci.failed("CI was red on this tree, then could not answer (%s)" % why)
        if ci.local_red:
            # a local input that failed on this tree is a red the caller can fix whatever CI then does, never PENDING
            ci.defer_failure = False
            return ci.failed("a local input failed (%s), then CI could not answer (%s)" % ("; ".join(ci.local_red), why))
        if ci.pending is not None and ci.pushed and ci.local_all_passed and not ci.dirty_read \
                and not ci.pr_draft and not ci.red_judging and not isinstance(e, Dirty) \
                and not why.startswith(("hosted CI did not start", "CI run cancelled whole")):
            # (a PR reading DIRTY runs no CI, and a run cancelled whole answers only once rerun: no verdict is owed
            # there, as on a job GitHub never started: check's own PENDING, exit 75)
            # --ci-pending: the head is pushed and its PR open, so a required check answers on it whoever waits:
            # never FAILED; the summary says the verdict is owed and check exits 4 (the header)
            ci.defer_failure = False
            # a red read since taken back (a cancelled run, rerun) had withdrawn the mark; `lander handover` reads both
            ci.mark("ci-pushed", ci.pushed_head or "?")
            ci.mark("ci-local-passed", str(len(ci.local_commands_seen)))
            ci.say_unrun(ci.local_commands_seen)
            ci.say("PENDING CI — %s: local inputs passed, the verdict on head %s (on origin, its PR open) is owed"
                   % ("no CI verdict within the window" if why == WAIT_EXPIRED else why, (ci.pushed_head or "?")[:12]))
            return PENDING
        if ci.builder and not isinstance(e, NoRoad) and (ci.on_road or not isinstance(e, Unfit)):
            # --builder: CI is this branch's road and gave no verdict; no local line, never FAILED (the header).
            ci.defer_failure = False
            # Its last words say what follows (vendor-ci-wait, 2026-12-15: "held until it is dispatched again" was
            # never so since vendor-pending-retry: dispatch's queue requeues the step for a later look at CI, then
            # parks it on its `ci` wake, which a sweep proves on the tip's checks; a stall card quoted the old words)
            ci.say("PENDING CI — %s: no verdict on this tree, and a vendor build runs no local line; the queue "
                   "looks at CI again by itself" % why)
            return PENDING
        # check says the line: one writer for it
        try:
            (ci.out / "ci-unavailable").write_text(why + "\n")
        except OSError:
            pass   # check says a generic reason
        return NO_ROAD if isinstance(e, NoRoad) else UNFIT if isinstance(e, Unfit) else NO_ANSWER


if __name__ == "__main__":
    sys.exit(main())
