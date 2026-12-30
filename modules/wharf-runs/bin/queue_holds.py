"""queue_holds — does dispatch's queue hold a branch's next step: the one reader autofinish's `queue_hold`,
helm's stalls (`poll_queue`) and sextant's soundings (`in_dispatch_queue`) share (dispatch-queue S4, carried
from S3's third landing review, item 7: three lookups with three timeouts, and soundings' one `has` per entry).

    h = queue_holds.Holds(<dispatch-queue or a stand-in>)
    h.why(repo, branch, here=None)   # why the queue holds it, or None
    h.parked(repo)                   # the repo's parked entries (wharf's `repos --branches`)

One `dispatch-queue list --all --json` per Holds, read at the first question (most passes ask none) and
kept: a hung home costs one TIMEOUT, not one per branch. REPO is a path, or a name as stalls keeps one; an
entry is the branch's by its branch and its repo as the entry names it (dispatch-queue's repo_word: relative
to the projects folder, else absolute), since branch names repeat across repos by design (AGENTS.md). HERE,
this host's name: a `running` entry on it is the branch's own run, not a next step (autofinish's rule).

The readers' rule: a queue that does not answer holds every branch ("has an entry"). Since S4 a torn
node-local store holds only the branches whose keys it names (the list's `bad_stores`: its file names, read
when a file is not) — one torn local store held every branch in the fleet before (S3's in-round review 1).
By key, not by the repo's scope: route() also puts an open repo dispatched from a confidential checkout
there, and a registry read here could name a scope first that route() did not (the landing review). The
fleet ref, a local store that names no keys, and an answer with no `bad_stores` (an older dispatch-queue)
hold every branch, as before; `_spawn` is a local store like any (`local=_spawn`), holding by its keys, and a scope's
shared store (`scope=<marker hex>`, scope-queue) whose repo did not answer holds every branch routing could place there:
cached keys prove presence only. A confidential repo exclusive to another scope stays outside that store; an open
repo may carry a spawn from it, so a missing key never proves absence. key_of
is dispatch-queue's, copied: loading that file here would start its core and registry in every reader, and a
case in test_priority.sh fails the moment the two differ. No dispatch-queue at all: nothing held. Python 3.9, stdlib only.
"""
import json
import os
import re
import signal
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
TIMEOUT = 90   # list's fetch may wait 45 s for the clone's lock and 30 s for the home (S3's review, item 10)


_COMMON = []


# holdcode.SWEEP_WAKES (park-prevention S2): the wakes a sweep proves; a copy, as this reader loads in helm without
# wharf-runs' bin on its path (test_queue_keeps holds the two equal)
SWEEP_WAKES = ("ci",)

# The lander's done road (lander-done-builds): a build-review loop held for one of these closed reasons is a transient
# fault no person decides; a reason that names one beside a decision is still a hold (fullmatch). autofinish-run reads
# its DONE_TRANSIENT from here, and dispatch-queue's parked_put judges a `review-held` park by done_held_park.
DONE_TRANSIENT = re.compile(r"(?:main moved(?: twice)?|(?:the )?check gave no verdict(?: \(exit \d+\))?"
                            r"|(?:host|network) (?:loss|lost|unreachable)|connection (?:lost|reset|timed out))", re.I)
# build-review's gate line, which dispatch carries as the park's reason (dispatch's review_failure)
REVIEW_HELD = re.compile(r"its review loop ended held: (.+)")


def done_held_park(e, tip=None):
    """True when ledger job E is a build parked `review-held` because its loop ended held for a DONE_TRANSIENT reason,
    at TIP where both name one: the park the lander's `--road done` finish takes (dispatch-queue's parked_put), since
    under the ledger a loop held "main moved twice" parks there and is carded, never handed over (the build review).
    Today a build's park carries no tip (dispatch's review_failure sets none), so the tip test holds only where one is
    written; the lander's put stays pinned to its own host and meets the origin gate's moved-tip refusal."""
    if not isinstance(e, dict) or not e.get("job_id") or e.get("kind") == "finish" or e.get("state") != "parked":
        return False
    park = e.get("park") if isinstance(e.get("park"), dict) else {}
    if park.get("code") != "review-held":
        return False
    if tip and e.get("tip") and e.get("tip") != tip:
        return False
    m = REVIEW_HELD.fullmatch(" ".join(str(park.get("reason") or "").split()))
    return bool(m) and bool(DONE_TRANSIENT.fullmatch(m.group(1).strip()))


def _common():
    """The regatta core, loaded once (None without one): its PROJECTS names a repo relative to it."""
    if not _COMMON:
        try:
            sys.path.insert(0, str(HERE.parent / "lib"))
            import core_path  # noqa: PLC0415
            core_path.add()
            import common  # noqa: PLC0415
            _COMMON.append(common)
        except Exception:
            _COMMON.append(None)
    return _COMMON[0]


def topic_of(branch):
    """dispatch-queue's topic_of and key_of, the same lines (a case in test_priority.sh compares them)."""
    return re.sub(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-", "", branch.rsplit("/", 1)[-1])


def key_of(repo, branch):
    return re.sub(r"[^A-Za-z0-9._-]", "_", "%s--%s" % (os.path.basename(str(repo).rstrip("/")), topic_of(branch)))


def retryable_finish_death(e):
    """Only the first death park is the sweep's existing automatic same-tip retry."""
    park = e.get("park") if isinstance(e.get("park"), dict) else {}
    return (bool(e.get("job_id")) and e.get("kind") == "finish" and e.get("state") == "parked" and e.get("outcome") == "died"
            and e.get("died_n") == 1 and park.get("code") == "died" and park.get("cls") == "unfinished")


def swept_attempt(e: dict, sid: str, host: str, job: str, lease: int) -> bool:
    """The exact swept build its launcher can still settle, for both the landing judge and the queue."""
    if (not sid or not host or not job or job != e.get("job_id") or not e.get("id")
            or type(lease) is not int or lease <= 0 or lease != e.get("lease_n") or e.get("kind") == "finish"
            or e.get("session") or e.get("running_on") or e.get("claimed_by")):
        return False
    rows = e.get("history")
    last = rows[-1] if isinstance(rows, list) and rows else None
    if (not isinstance(last, dict) or last.get("swept_id") != e["id"] or last.get("outcome") != "died"
            or last.get("session") != sid or last.get("host") != host.lower() or last.get("n") != lease
            or last.get("step") != (e.get("step") or 1) or last.get("by") == "retire"
            or type(last.get("end")) is not int or type(e.get("put_at", 0)) is not int
            or last["end"] < e.get("put_at", 0)):
        return False
    if e.get("state") == "queued":
        # Only the breaker can release the sweep's exact evidence park without a new decision.
        return not last.get("swept_park") or (not e.get("park") and
                last.get("swept_release") == [e.get("park_gen"), e.get("put_at")])
    # Two parks can have the same time and code. Only the unchanged park created by this death qualifies.
    return (e.get("state") == "parked" and bool(e.get("park"))
            and last.get("swept_park") == [e.get("park_gen"), e["park"]])


def _own_sweep(e: dict, sid: str, here: str) -> bool:
    """A launcher names its own store, job and lease in the environment inherited by autofinish."""
    job = os.environ.get("DISPATCH_QUEUE_JOB", "").split()
    lease = os.environ.get("DISPATCH_QUEUE_LEASE", "").split()
    if len(job) < 2 or job[0] != e.get("qid") or isinstance(e.get("next"), dict) or isinstance(e.get("replace"), dict):
        return False
    n = str(e.get("lease_n"))
    if (lease and lease != [job[0], n]) or (not lease or len(job) > 2) and job[2:] != [n]:
        return False
    return (swept_attempt(e, sid, here, job[1], e.get("lease_n"))
            and not e["history"][-1].get("swept_resume"))   # the answer takes precedence like a live replacement


def holds_no_step(e):
    """True when queue entry E holds no step its branch waits for: a finish's tombstone, a build kept relayed for its
    answer, or a ledger job done or parked built (`land`), whose landing's put is the park's own wake (queue-no-eat S3:
    the run's end parks the job there, so a reader that held the branch for it would never hand the landing on)."""
    st = e.get("state")
    if st in ("ended", "relayed", "done") or retryable_finish_death(e):
        return True
    park = e.get("park") if isinstance(e.get("park"), dict) else {}
    return st == "parked" and park.get("code") in ("land", "launch-declined", "no-handover")


def holds_finish(e):
    """True when ledger job E would refuse its branch's finish put: relayed for an answer, or parked for any reason but
    `land` (the landing's put is that park's own wake). The queue answers such a put `busy parked`, so a sweep that
    let the branch land would put and be refused every tick (queue-no-eat S3's landing review, round 2). Only a
    reader about to land the branch asks this (autofinish); helm's stalls and sextant's soundings keep holds_no_step."""
    if not e.get("job_id"):
        return False
    if retryable_finish_death(e):
        return False
    st = e.get("state")
    if st == "relayed":
        return True
    park = e.get("park") if isinstance(e.get("park"), dict) else {}
    return st == "parked" and park.get("code") not in ("land", "launch-declined", "no-handover")


class Holds:
    def __init__(self, q=None, timeout=TIMEOUT):
        self.q = str(q) if q else str(HERE / "dispatch-queue")
        self.timeout = timeout
        self._lock = threading.Lock()
        self._got = None

    def read(self):
        """(entries, bad stores, why-unreadable): entries None when the queue gave no answer at all."""
        with self._lock:
            if self._got is None:
                self._got = self._read()
            return self._got

    def _read(self):
        if not Path(self.q).exists():
            return [], [], None
        cmd = [self.q] if os.access(self.q, os.X_OK) and not str(self.q).endswith(".py") else [sys.executable, self.q]
        # its own session, the whole group stopped at the timeout: a kill of the list's Python alone frees the queue
        # clone's lock while its git fetch child goes on writing the clone (ship-queue's fifth landing review)
        try:
            p = subprocess.Popen(cmd + ["list", "--all", "--json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 text=True, start_new_session=True)
        except OSError:
            return None, [], "dispatch's queue gave no answer"
        try:
            out, err = p.communicate(timeout=self.timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            # never a bare communicate(): a descendant that left the group (or sits in the kernel) holds the pipes
            # open, and the read would wait as long as it lives (ship-queue's fix round, its build review)
            for f in (p.stdout, p.stderr):
                try:
                    f.close()
                except OSError:
                    pass
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            return None, [], "dispatch's queue gave no answer"
        r = subprocess.CompletedProcess(p.args, p.returncode, out, err)
        if r.returncode != 0:
            said = (r.stderr or r.stdout or "").strip().splitlines()[:1]
            return None, [], "dispatch's queue could not tell (exit %d%s)" % (r.returncode, ": " + said[0] if said else "")
        try:
            d = json.loads(r.stdout)
        except ValueError:
            d = None
        if not isinstance(d, dict):
            return None, [], "dispatch's queue gave no answer"
        entries = [e for e in d.get("entries") or [] if isinstance(e, dict)]
        why = "dispatch's queue does not read (%s)" % ("; ".join(map(str, d.get("why") or [])) or "unreadable")
        if not d.get("unreadable"):
            return entries, [], None
        bad = [b for b in d.get("bad_stores") or [] if isinstance(b, dict) and b.get("store")]
        return entries, bad or [{"store": "*"}], why

    def why(self, repo, branch, here=None, except_session=None, put_holds=False, finish_holds=False):
        """PUT_HOLDS: the caller is about to put a plain build (dispatch's typed-send road), so a ledger job relayed or
        parked, whatever its park, holds the branch: a plain put over it is refused `busy parked` (`busy built` over built
        work, park-prevention S5; queue-no-eat S3's
        landing review), so that caller keeps the road where the refusal reaches the person typing. FINISH_HOLDS: the
        caller is about to land the branch (autofinish), so a ledger job holds_finish() reads holds it (round 2)."""
        entries, bad, why = self.read()
        if entries is None:
            return "%s: a queued step counts as there" % why
        if bad and self._store_holds(repo, branch, bad):
            return "%s: a queued step counts as there" % why
        for e in self._of(repo, branch):
            if finish_holds and except_session and here and _own_sweep(e, except_session, here):
                continue
            if put_holds and e.get("job_id") and e.get("state") == "relayed":
                return "its job is relayed in dispatch's queue (%s: its answer, or a person's --person, starts it)" % (e.get("qid") or "an entry")
            if put_holds and e.get("job_id") and e.get("state") == "parked":
                park = e.get("park") if isinstance(e.get("park"), dict) else {}
                return "its job is parked in dispatch's queue (%s: %s)" % (e.get("qid") or "an entry", park.get("reason") or "a person's word clears it")
            if finish_holds and holds_finish(e):
                park = e.get("park") if isinstance(e.get("park"), dict) else {}
                return "its job is %s in dispatch's queue (%s: %s)" % (
                    e.get("state"), e.get("qid") or "an entry",
                    "its answer, or a person's --person, starts it" if e.get("state") == "relayed"
                    else park.get("reason") or "a person's word clears it")
            if holds_no_step(e):
                # a finish's tombstone is no next step (ended() reads it), nor a build kept `relayed` for its
                # skipper's answer (dispatch-queue's RELAYED, ask-resume-road S1): only the answer starts it again;
                # nor a ledger job done, or parked built for its landing's put (queue-no-eat S3): that put is the wake
                continue
            if except_session and e.get("session") == except_session:
                continue
            if here and e.get("state") == "running" and (e.get("running_on") or "").lower() == here.lower():
                continue
            if e.get("state") == "parked":
                park = e.get("park") if isinstance(e.get("park"), dict) else {}
                if park.get("wake") in SWEEP_WAKES:
                    # park-prevention S2 (R8): a park its sweep wakes is no person's yet; the queue cards it once the
                    # wake stays unproved past holdcode's WAKE_BOUND
                    return "its job waits on its wake `%s` in dispatch's queue (%s: %s)" % (
                        park["wake"], e.get("qid") or "an entry", park.get("reason") or "its sweep proves it")
                return "its job is parked in dispatch's queue (%s: %s)" % (e.get("qid") or "an entry", park.get("reason") or "a person's word clears it")
            kind = "its finish" if e.get("kind") == "finish" else "its next step"
            hold = (e.get("start_hold") or e.get("wip_hold")) if e.get("state") == "queued" else None
            return "%s waits in dispatch's queue (%s %s)%s" % (kind, e.get("qid") or "an entry", e.get("state") or "?",
                                                               "; " + hold if isinstance(hold, str) and hold else "")
        return None

    def ended(self, repo, branch):
        """The branch's finish tombstone (dispatch-queue's finish-as-task: state ended, its tip, the host it ran on,
        its outcome once recorded), or None: one run per tip, read by the sweep of every host. An unreadable queue
        answers None here: why() holds the branch then. A ledger finish made done (a person's cancel, its `landed` end:
        queue-no-eat S3) is read as its tombstone, its proof's road the outcome, as dispatch-queue's ledger_put judges a
        put of its tip, so the sweep waits for a new commit rather than putting a tip the queue refuses each tick."""
        entries = self.read()[0]
        for e in self._of(repo, branch) if entries else ():
            if e.get("kind") != "finish":
                continue
            if e.get("state") == "ended" or retryable_finish_death(e):
                return e
            if e.get("state") == "done" and e.get("job_id"):
                road = (e.get("proof") if isinstance(e.get("proof"), dict) else {}).get("road")
                return dict(e, outcome=road or e.get("outcome") or "done",
                            gate=None if road == "cancelled" else e.get("gate"))
        return None

    def parked(self, repo):
        """REPO's parked entries, longest parked first ([] too where the queue gave no answer: read()'s why says so): what
        a listing of branches must name whatever a branch's age, since the park's own commit makes its tip young."""
        got = [e for e in self._of(repo) if e.get("state") == "parked" and isinstance(e.get("branch"), str)]
        return sorted(got, key=lambda e: (self.park_of(e)["at"], e["branch"]))

    @staticmethod
    def park_of(e):
        """{reason, at} of parked entry E, readable whatever its park holds: one line, at 0 for none."""
        park = e.get("park") if isinstance(e.get("park"), dict) else {}
        at = park.get("at")
        reason = " ".join(str(park.get("reason") or park.get("code") or "").split())
        return {"reason": reason or "no reason recorded",
                "at": at if isinstance(at, (int, float)) and not isinstance(at, bool) else 0}

    def _of(self, repo, branch=None):
        """The entries of REPO's BRANCH, or of every branch."""
        words = self._words(repo)
        name = None if "/" in str(repo) else str(repo)
        for e in self.read()[0] or []:
            if not isinstance(e, dict) or branch is not None and e.get("branch") != branch:
                continue
            er = str(e.get("repo") or "")
            if er not in words and not (name and os.path.basename(er) == name):
                continue
            yield e

    @staticmethod
    def _words(repo):
        words = {str(repo)}
        if "/" in str(repo):
            p = Path(str(repo)).resolve()
            words.add(str(p))
            c = _common()
            try:
                words.add(str(p.relative_to(c.PROJECTS.resolve())))
            except (ValueError, AttributeError):
                pass
        return words

    @staticmethod
    def _store_holds(repo, branch, bad, registry=None):
        """An unread shared store holds every branch it could route, even when its cached keys omit that branch."""
        k = key_of(repo, branch)
        scoped = []
        for b in bad:
            store = str(b["store"])
            if k in (b.get("keys") or []):
                return True
            if store.startswith("scope="):
                scoped.append(store)
            elif not (store.startswith("local=") and b.get("keys")):
                return True
        if not scoped:
            return False
        c = _common()
        try:
            reg, torn = c.read_registry() if registry is None else registry
            if torn:
                return True
            scopes = c.confidential_scopes(reg=reg or {})
            path = Path(str(repo))
            if not path.is_absolute():
                path = c.PROJECTS / path
            inside, split = c.scope_resolver(reg or {}).target(path)
            if split or not inside:
                return True   # an open target may be a spawn from any scope; unknown never proves absence
            for store in scoped:
                names = {n for n in scopes if c.scope_marker(n) == c.SCOPE_MARK + store[len("scope="):]}
                if not names or names & inside:
                    return True
            return False
        except Exception:   # no core, no registry or no routing verdict: a next step still counts as there
            return True
