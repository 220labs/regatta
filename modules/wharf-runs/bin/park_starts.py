"""Finish-stop proofs and conditional landing puts for the shared park pass (S14).

The launcher owns the stop predicates and judges them again under its start lock. A put is
not a run: its reservation follows the queued job until a start or a confirmed refusal.
"""
from __future__ import annotations
import contextlib
import copy
import hashlib
import http.client
import json
import os
import re
import signal
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

STOP_ROWS = ("G1", "G1r", "no-landing", "nothing-to-land")
RESTART_ROWS = ("G11", "failed", "died", "workflow-scope")
STAND_ROWS = ("G4",)
ROWS = STOP_ROWS + RESTART_ROWS + STAND_ROWS
RETRY_FIELDS = ("id", "job_id", "tip", "park_gen", "finish", "host", "pin_kind", "args", "env", "needs",
                "after", "account", "force_attended", "force_vouched", "wf_refused", "wf_credential")
SEEN, SEEN_S = "redrive-sweep.json", 2 * 3600
_LAUNCHER = []
_REFUSALS = {}
_PROOF_UNTIL = {}
STAND_RESERVED = "AUTOFINISH_STAND_RESERVED"


class InspectionExpired(BaseException):
    """A pass deadline must escape a reader's ordinary error handlers."""


def _waits_locked(frame):
    """True while a caller of FRAME is inside Popen's own poll with its wait lock taken: raised there, the lock stays taken
    and the child's next wait() never ends."""
    while frame is not None:
        if frame.f_globals.get("__name__") == "subprocess" and frame.f_code.co_name in ("_wait", "_internal_poll"):
            lock = getattr(frame.f_locals.get("self"), "_waitpid_lock", None)
            return lock is not None and lock.locked() and frame.f_locals.get("timeout", 0) is not None
        frame = frame.f_back
    return False


def _read(until, fn, *args, **kw):
    left = until - time.monotonic()
    if left <= 0:
        raise InspectionExpired()
    def cut(_sig, frame):
        if _waits_locked(frame):
            signal.setitimer(signal.ITIMER_REAL, .01)
            return
        raise InspectionExpired()
    before = signal.signal(signal.SIGALRM, cut)
    timer = signal.setitimer(signal.ITIMER_REAL, left)
    began = time.monotonic()
    try:
        got = fn(*args, **kw)
        if time.monotonic() >= until:
            raise InspectionExpired()
        return got
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)
        if timer[0]:
            signal.setitimer(signal.ITIMER_REAL, max(.001, timer[0] - (time.monotonic() - began)), timer[1])


def expired(e):
    return e.get("park", {}).get("code") == "G4" and time.monotonic() >= _PROOF_UNTIL.get(_key(e), float("inf"))


def road_of(row: str) -> str:
    return "stand" if row in STAND_ROWS else "restart" if row in RESTART_ROWS else "stop"


def _key(e):
    return (e.get("job_id"), e.get("lease_n"), e.get("park_gen"), json.dumps(e.get("park"), sort_keys=True))


def refusal(e):
    return _REFUSALS.get(_key(e), "")


def workflow_right(repo):
    """An authoritative positive for the actual HTTPS push credential, otherwise no clearance: None where the reads show
    no right, "" where git, its credential helper or GitHub did not answer (a timeout, a rate limit, a 5xx, a cut body,
    a helper's own error, a second read that differs from the proved first).

    GitHub's X-OAuth-Scopes is the granted scope set; the repository read must also grant
    push. Fine-grained and app credentials with no informative scopes remain excluded.
    Only a digest leaves this reader; redirects and HTTP authorization overrides refuse.
    """
    def git(*a, data=None):  # cq: git-wrapper credential fill needs stdin and a bounded noninteractive environment
        return subprocess.run(["git", "-C", repo, *a], **({"input": data} if data is not None else {"stdin": subprocess.DEVNULL}),
                              capture_output=True, text=True, timeout=10, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **kw):
            return None
    try:
        p = git("remote", "get-url", "--push", "--all", "origin")
        url = p.stdout.strip()
        hit = re.fullmatch(r"https://(?:[^@/\s]+@)?github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?", url)
        if p.returncode:
            return ""
        headers = git("config", "--get-regexp", r"^http\..*extraheader$").returncode if hit else 0
        if headers != 1:
            return "" if headers else None
        slug = hit[1]
        def credential():
            p = git("-c", "credential.interactive=never", "credential", "fill", data="url=%s\n\n" % url)
            fields = dict(line.split("=", 1) for line in p.stdout.splitlines() if "=" in line)
            if not p.returncode and fields.get("password") and fields.get("username"):
                return fields, ""
            # git ends alike for a failed helper and for a login with no credential: only the helper's own words tell them apart
            own = [x for x in (p.stderr or "").splitlines() if x.strip() and not re.match(r"(?i)warning|hint|fatal: could not read ", x)]
            return None, "" if own else None
        cred, unread = credential()
        if not cred:
            return unread
        request = urllib.request.Request("https://api.github.com/repos/" + slug,
                                         headers={"Authorization": "Bearer " + cred["password"], "Accept": "application/vnd.github+json"})
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=15) as response:
            scopes = {s.strip() for s in response.headers.get("X-OAuth-Scopes", "").split(",")}
            body = json.load(response)
            if response.status != 200 or body.get("full_name", "").lower() != slug.lower() \
                    or body.get("permissions", {}).get("push") is not True or body.get("archived") or body.get("disabled") \
                    or "workflow" not in scopes or not ("repo" in scopes or "public_repo" in scopes and body.get("private") is False):
                return None
        return hashlib.sha256((url + "\0" + cred["username"] + "\0" + cred["password"]).encode()).hexdigest() if credential()[0] == cred else ""
    except urllib.error.HTTPError as x:
        limited = x.code == 429 or x.code == 403 and (x.headers.get("Retry-After") or x.headers.get("X-RateLimit-Remaining") == "0")
        return "" if x.code >= 500 or limited else None
    except (OSError, ValueError, subprocess.SubprocessError, http.client.HTTPException):
        return ""
    except (TypeError, AttributeError, RecursionError):
        return None


def origin_pair(load, t):
    """Read both live heads together, fetching only their missing objects, never installing drivers."""
    lm = load("landed.py")
    lm.forget_heads(str(t.primary), t.branch)
    try:
        main, tip = lm.heads(str(t.primary), t.branch)
    except lm.Unknown as x:
        raise ValueError("the origin pair did not read") from x
    if tip != t.tip:
        raise ValueError("origin left the stop's exact tip")
    return main, tip


def launcher(q):
    if not _LAUNCHER:
        _LAUNCHER.append(q.common.load_source("park_launcher", str(q.HERE / "autofinish-run")))
    return _LAUNCHER[0]


def vouches(common, qb, handlers, road, dry=False):
    """Only a named handler and a recent switched-on sweep vouch for a road. DRY, a pass or a listing that writes
    nothing: a switch at `dry` holds no proposal back, or the evidence read before arming would show no start."""
    if not road or not any(h.road == road for moves in handlers.values() for h in moves):
        return "no park handler serves the %s road" % (road or "unnamed")
    mode, bad = qb.parse_limit("wharf-runs/redrive", *common.config_read("wharf-runs/redrive"))
    if dry and not bad and mode == "dry":
        return None
    if bad or mode != "on":
        return "wharf-runs/redrive is not on here"
    try:
        age = time.time() - json.loads((Path.home() / "Library/Caches/run-seed/queue" / SEEN).read_text(encoding="utf-8"))["at"]
    except (OSError, ValueError, TypeError, KeyError):
        return "no sweep's park pass has run here"
    return None if -60 <= age <= SEEN_S else "no sweep's park pass has run here for %d min" % (age // 60)


def _origin_stand(m: Any, t: Any, stop: str) -> tuple[str, str]:
    """Live origin pair for a G4 finish: origin must stay at STOP, or within valid stand/mark commits STOP..t.tip."""
    lm = m.load_bin("landed.py")
    lm.forget_heads(str(t.primary), t.branch)
    try:
        main, tip = lm.heads(str(t.primary), t.branch)
    except lm.Unknown as x:
        raise ValueError("the origin pair did not read") from x
    if not tip:
        raise ValueError("origin has no such branch")
    if t.tip == stop:
        if tip != stop:
            raise ValueError("origin left the stop's exact tip")
    elif tip not in (stop, t.tip) and not (m.is_ancestor(t.path, stop, tip) and m.is_ancestor(t.path, tip, t.tip)):
        raise ValueError("origin left the stop's stand tip")
    return main, tip


def _is_stand_wait(m: Any, branch: str, line: str) -> bool:
    """True only for `autofinish-run lander stand`'s own confirmed `stands-at` wait line (nested `(steps marked (sha))` ok)."""
    prefix = "autofinish-run lander stand: %s — " % branch
    if not line.startswith(prefix):
        return False
    body = re.sub(r" \((?:[^()]|\([^()]*\))*\)$", "", line[len(prefix):])
    if not body.endswith(": the stand waits"):
        return False
    parts = body[:-len(": the stand waits")].split("; ")
    if not parts:
        return False
    for part in parts:
        doc, sep, dl = part.rpartition(" stands at ")
        if not sep or not doc.strip() or m._when(dl.strip()) is None:
            return False
    return True


def _stand_doc_check(m: Any, af: Any, t: Any, doc: str, until: float) -> tuple[str, str]:
    """Classify one G4 doc read-only: (`skip`|`owner`|`unknown`|`stands-at`|`due`, detail)."""
    st = _read(until, af.memo_status, t.path, doc, fetch=False)
    if st is None:
        text, rc = _read(until, m.keel_unread, af, t, doc)
        return ("owner" if rc == m.DEAD_ROAD_RC else "unknown"), text
    if not isinstance(st, dict):
        return "unknown", "%s status did not read: the stand road waits" % doc
    if st.get("verdict") == "blank":
        return "owner", "%s holds a scaffold blank: never stood" % doc
    items = st.get("items")
    if not isinstance(items, int) or isinstance(items, bool) or items < 0:
        return "unknown", "%s status has unreadable item count: the stand road waits" % doc
    if items == 0:
        return "skip", ""
    unanswered = st.get("unanswered")
    if not isinstance(unanswered, int) or isinstance(unanswered, bool) or unanswered < 0:
        return "unknown", "%s status has unreadable unanswered count: the stand road waits" % doc
    verdict = st.get("verdict")
    if not unanswered:
        if verdict == "taken":
            return "owner", "%s's answers were taken by keel yolo: never stood" % doc
        if verdict == "overruled":
            return "owner", "overruled: %s — %s" % (doc, st.get("reason") or "never stood")
        return "done", ""
    left = st.get("unstandable")
    if not isinstance(left, list):
        return "unknown", "%s status has unreadable unstandable list: the stand road waits" % doc
    if left:
        return "owner", "%s: %s" % (doc, ", ".join("%s %s" % tuple(x[:2]) if isinstance(x, list) and len(x) >= 2
                                                   else str(x) for x in left))
    if not isinstance(verdict, str) or not verdict:
        return "unknown", "%s status has no verdict: the stand road waits" % doc
    if verdict in ("due", "stands-at"):
        if "standable" in st and (not isinstance(st["standable"], list) or len(st["standable"]) < unanswered):
            return "unknown", "%s status has incomplete standable list: the stand road waits" % doc
        dl = st.get("deadline")
        if verdict == "stands-at":
            if not isinstance(dl, str) or m._when(dl) is None:
                return "unknown", "%s returned stands-at with no valid deadline: the stand road waits" % doc
            return "stands-at", "%s stands at %s" % (doc, dl)
        if dl is not None and (not isinstance(dl, str) or m._when(dl) is None):
            return "unknown", "%s returned due with an unreadable deadline: the stand road waits" % doc
        return "due", doc
    return "owner", "%s reads %s with %s open: keel never stands it" % (doc, verdict, unanswered)


def stand_inspect(m: Any, t: Any, until=None) -> tuple[str, str]:
    """Read-only mirror of `lander stand --dry`: (`owner`|`stuck`|`unknown`|`stands-at`|`due`, detail)."""
    until = time.monotonic() + 120 if until is None else until
    try:
        return _read(until, _stand_inspect, m, t, until)
    except InspectionExpired:
        return "unknown", "this pass's time for stand inspection was spent"


def _stand_inspect(m, t, until):
    read = lambda fn, *a, **kw: _read(until, fn, *a, **kw)
    prev = read(m.read_state, t)
    e, why = read(m.checked_lander_entry, t, "lander")
    if why:
        return ("stuck" if getattr(why, "rc", 3) == m.STUCK_RC else "unknown"), str(why)
    if read(m.lander_holds, t, e.get("hold")) or prev and (prev.get("hold") or prev.get("keel_hold")):
        return "owner", "its explicit lander hold goes first"
    why = read(m.lock_refusal, t, None, False)
    if why:
        return "unknown", why
    if prev and not prev.get("ended") and prev.get("session"):
        return "unknown", "a run on this worktree has not ended: the stand waits"
    e, why = read(m.settle_refused_spend, t, prev, e, "stand", True)
    if why:
        return "unknown", str(why)
    stop = m.road_stop(prev, e)
    if not stop or m.ran_elsewhere(stop) or stop.get("gate") in m.REFUSED_GATES:
        return "unknown", "no eligible local G4 stop to road"
    why = read(m.automerge_refusal, t)
    if why:
        return ("owner" if getattr(why, "rc", 3) == m.DEAD_ROAD_RC else "unknown"), str(why)
    gate, _, _ = (m.stop_line(t, stop) or "").partition(" ")
    if gate != "G4" or not m.stopped_at(stop, "G4"):
        return "unknown", "the branch's last autofinished line is no G4 stop"
    if m.road_spent(e, "stand") >= m.ROAD_CAPS["stand"]:
        return "stuck", "the stand road is spent on %s" % t.branch
    if any(os.path.exists(os.path.join(t.gitdir, x)) for x in m.GIT_BUSY):
        return "unknown", "a git operation is in progress in the worktree"
    why = read(m.moved_since_stop, t, stop, "stand")
    if why:
        return ("owner" if getattr(why, "rc", 3) == m.DEAD_ROAD_RC else "unknown"), str(why)
    af = read(m._lander)
    if af is None:
        return "unknown", "bin/autofinish did not load: the stand road cannot read keel now"
    would, fb_here = [], []
    steps, why = read(m.open_steps, af, t, mark=True, dry=True, would=would, here=fb_here)
    if why:
        return ("owner" if getattr(why, "rc", 3) == m.DEAD_ROAD_RC else "unknown"), str(why)
    docs, bad, why = read(m.stand_docs, af, t)
    if why:
        return "unknown", str(why)
    owners, waits, due, read_docs, unknown = ["%s does not parse" % d for d in bad], [], [], 0, ""
    held = read(m.scaffold_blanks, af, t)
    owners.extend("%s holds a scaffold blank: never stood" % d for d in held)
    for doc in docs:
        if doc in held:
            continue
        state, text = read(_stand_doc_check, m, af, t, doc, until)
        if state == "skip":
            continue
        read_docs += 1
        if state == "owner":
            owners.append(text)
        elif state == "unknown":
            unknown = unknown or text
        elif state == "stands-at":
            waits.append(text)
        elif state == "due":
            due.append(text)
    if steps:
        owners.append(steps[0][:200])
    if owners:
        return "owner", "the owner's — " + "; ".join(owners[:4])
    if unknown:
        return "unknown", unknown
    if waits:
        return "stands-at", "; ".join(waits) + ": the stand waits"
    if not read_docs and not would and not fb_here and not m.marked_after_stop(t, stop):
        return "owner", "no D-list doc on the branch keel reads items in, and no step marked since the stop"
    return "due", "would stand %s" % (", ".join(due) or "nothing (no item open)")


def _group_alive(pgid):
    """None is unread; zombies cannot write. A dead leader alone says nothing about its group."""
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return None
    try:
        r = subprocess.run(["ps", "-axo", "pgid=,stat="], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=2)
        if r.returncode:
            return None
        states = [parts[1] for line in r.stdout.splitlines() if len(parts := line.split()) == 2 and int(parts[0]) == pgid]
        if states:
            return any(not state.startswith("Z") for state in states)
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return False
        return None   # ps did not account for a group the kernel still sees
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


GROUP_END_S = 5


def _stop_preparation(p):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if _group_alive(p.pid) is False:
            return True
        with contextlib.suppress(OSError):
            os.killpg(p.pid, sig)
        with contextlib.suppress(subprocess.TimeoutExpired):
            p.communicate(timeout=1)
    until = time.monotonic() + GROUP_END_S   # a killed process closes its pipes before it reads as gone, and ps may miss once
    while _group_alive(p.pid) is not False:
        if time.monotonic() >= until:
            return False
        time.sleep(.05)
    return True


def preparation_live(q, held):
    """An uncertain local writer defeats orphan expiry until its entire group is proved quiescent."""
    path = q.qdir() / "stand-preparations" / (held["rid"] + ".json")
    try:
        rec = json.loads(path.read_text())
        if type(rec.get("pgid")) is not int or rec["pgid"] <= 1 or _group_alive(rec["pgid"]) is not False:
            return True
        path.unlink()
    except FileNotFoundError:
        return False
    except (OSError, ValueError, TypeError, AttributeError):
        return True
    return False


NOT_RUN, TIMED_OUT = "not-run", "timed-out"   # lander_stand's own ends, never a child's exit code: no child started; its whole group stopped


def lander_stand(q: Any, e: dict, authority=None, until=None) -> tuple[Any, str]:
    """Run `autofinish-run lander stand --worktree <wt>` for G4 preparation (park-wakes-redo S15): (rc, its last line).

    UNTIL, the pass's own deadline, bounds the start alone: the child stops opening writers once its reservation expires,
    and has LAND_PUT_TIMEOUT to end the one under way, so no doc is left written and uncommitted. rc None: its group may
    still be writing."""
    wt = q.worktree_of(str(q.repo_path(e.get("repo") or "/nonexistent")), e.get("branch") or "")
    if not wt:
        return NOT_RUN, "its worktree is absent here"
    cmd = q.lander_cmd() or []
    if not cmd:
        return NOT_RUN, "autofinish-run is unavailable here"
    env = {k: v for k, v in os.environ.items() if k not in q.LANDER_LOGIN_ENV}
    env[STAND_RESERVED] = "1"
    if until is not None and time.monotonic() >= until:
        return NOT_RUN, "its stand proof expired before preparation"
    marker, p = None, None
    try:
        rid = e["redrive"]["held"]["start"]["rid"]
        marker = q.qdir() / "stand-preparations" / (rid + ".json")
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("{}")   # a crash between spawn and publication is uncertain, never an expired non-start
        p = subprocess.Popen(cmd + ["lander", "stand", "--worktree", str(wt)],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, errors="replace", start_new_session=True, env=env)
        marker.write_text(json.dumps({"pgid": p.pid}))
        out, err = p.communicate(input=json.dumps(authority), timeout=q.LAND_PUT_TIMEOUT)
    except subprocess.TimeoutExpired:
        stopped = _stop_preparation(p)
        if stopped:
            marker.unlink(missing_ok=True)
        return (TIMED_OUT if stopped else None), "its stand preparation timed out; group " + ("stopped" if stopped else "unconfirmed")
    except (OSError, TypeError, KeyError) as x:
        stopped = p is None or _stop_preparation(p)
        if marker and stopped:
            marker.unlink(missing_ok=True)
        return (NOT_RUN if p is None else 127 if stopped else None), "its stand preparation did not complete (%s)" % type(x).__name__
    if _group_alive(p.pid) is not False and not _stop_preparation(p):
        return None, "its stand preparation left a child; group unconfirmed"
    marker.unlink(missing_ok=True)
    first, then = (err, out) if p.returncode else (out, err)
    lines = [ln for ln in (first or "").splitlines() if ln.strip()] or [ln for ln in (then or "").splitlines() if ln.strip()]
    return p.returncode, lines[-1] if lines else "exit %d" % p.returncode


def _record(q, e):
    """The exact ended local stop, or a refusal; never borrow a sibling worktree's run."""
    h, park = q.host_name(), q.park_of(e)
    if e.get("kind") != q.FINISH or park.get("wake") != "lander" or str(park.get("by") or "").lower() != h:
        return "only the park's own host proves this finish", False
    if not q._whole(e.get("park_gen")):
        return "its park predates the generation record: a person's put moves it", False
    if e.get("host") and e["host"].lower() != h:
        return "its pin names another host", False
    try:
        if q.branch_live_here(q.key_of(e["repo"], e["branch"]), q.records(strict=True, since=q._land_records_since(e))):
            return "a run of this branch is live here", False
    except (OSError, q.Torn):
        return "the host's run records did not read", False
    wt = q.worktree_of(str(q.repo_path(e["repo"])), e["branch"])
    if not wt:
        return "its worktree is absent here", False
    is_g4, ev = park.get("code") == "G4", bool(q._as_dict(e.get("finish")).get("evidence"))
    if not is_g4:   # before any word that offers the landing; a G4 stop's own stands are told apart below
        try:
            if q.held_here(str(q.repo_path(e["repo"])), e["branch"], quiet=True, evidence=ev):
                return "its local work or pending answers take precedence", False
        except (OSError, ValueError, RuntimeError):
            return "its local held work did not read", False
    m, rd = launcher(q), q.redrive_lib()
    t = m.Tree(str(wt))
    prev = m.read_state(t)
    stop = rd.stop_tip(q, e)
    local = m.lander_entry(t)
    if is_g4 and m.lander_holds(t, local.get("hold")) or q._as_dict(e.get("finish")).get("hold") or prev and (
            prev.get("hold") or prev.get("keel_hold") or m.stop_waits(prev, local.get("wait"))):
        return "its own hold or recorded answer road goes first", False
    if not is_g4 and re.search(r"(?:open for|waits for) the owner", q.hold_mod()._unquoted(e.get("line")), re.I):
        return "its finish waits for the owner", False
    sid = e.get("finish_session") or (q.history_of(e) or [{}])[-1].get("session")
    if not sid and e.get("outcome") == "failed":
        return "its queued start failed without a run: offer its landing", True
    if t.branch != e["branch"] or Path(t.primary).resolve() != q.repo_path(e["repo"]).resolve() \
            or not prev or prev.get("session") != sid or not prev.get("ended"):
        return "the latest ended local finish does not match this park", False
    code = prev.get("outcome") if prev.get("outcome") in ("failed", "died") else prev.get("gate")
    if park.get("code") != code:
        return "the latest local stop's code differs from this park", False
    ended = m._when(prev.get("ended"))
    if ended is None or ended.timestamp() > time.time() + 60:
        return "the local stop's clock did not read", False
    if is_g4:
        if stop not in (prev.get("tip"), prev.get("end_tip")):   # its own mark may have moved it: judged next
            return "its finish curated, pushed or moved past the recorded stop: offer its landing", True
        if t.tip != prev.get("tip"):
            why_moved = m.moved_since_stop(t, prev, "stand")
            if why_moved:
                text = str(why_moved)
                return (text, False) if "could not be" in text else ("its finish moved past the recorded stop: offer its landing", True)
    elif stop != t.tip or t.tip not in (prev.get("tip"), prev.get("pushed"), prev.get("end_tip")):
        return "its finish curated, pushed or moved past the recorded stop: offer its landing", True
    if not is_g4:
        return (m, t, prev), False
    try:
        if t.tip != stop:
            if q.held_here(str(q.repo_path(e["repo"])), e["branch"], prepared_only=True, quiet=True, evidence=ev):
                return "its local work or pending answers take precedence", False
            rc_s, dirty = q.git_in(str(wt), "--no-optional-locks", "status", "--porcelain", "--untracked-files=no", timeout=20)
            if rc_s != 0:
                return "its local held work did not read", False
            if dirty:
                return "its local work or pending answers take precedence", False
        elif q.held_here(str(q.repo_path(e["repo"])), e["branch"], quiet=True, evidence=ev):
            return "its local work or pending answers take precedence", False
    except (OSError, ValueError, RuntimeError):
        return "its local held work did not read", False
    return (m, t, prev), False


def judge(q, s, k, e, until):
    """(proof or reason, terminal): a terminal refusal asks without reserving another start."""
    if q.park_of(e).get("code") == "G4":
        try:
            return _read(until, _judge, q, s, k, e, until)
        except InspectionExpired:
            return "this pass's time for stand proofs was spent", False
    return _judge(q, s, k, e, until)


def _judge(q, s, k, e, until):
    rd = q.redrive_lib()
    if time.monotonic() >= until:
        return "this pass's time for proofs was spent", False
    got, terminal = _record(q, e)
    if isinstance(got, str):
        return got, terminal
    m, t, prev = got
    row = q.hold_mod().describe(e, q.park_of(e))["row"]
    road = road_of(row)
    if row == "G4":
        stop = rd.stop_tip(q, e)
        no = m.sweep_vouches("stand", bool(rd._DRY))
        if no:
            return "%s: the stand road waits" % no, False
        try:
            pair = _origin_stand(m, t, stop)
        except (OSError, ValueError) as x:
            return "the exact origin pair did not read: " + str(x), False
        kind, why = stand_inspect(m, t, until)
        if kind == "stuck":
            return why, True
        if kind not in ("stands-at", "due"):
            return why, False
        try:
            if _origin_stand(m, t, stop) != pair:
                return "origin changed after its stand proof", False
        except (OSError, ValueError) as x:
            return "the exact origin pair did not read again: " + str(x), False
        return {"tip": stop, "why": "the exact local finish's stand proof holds (%s)" % kind}, False
    held = ((e.get("redrive") or {}).get("held") or {}).get("start") or {}
    own = held.get("host") == q.host_name() and held.get("tip") == t.tip and held.get("park") == rd.mark(q, e)
    if road == "restart" and rd.spent(e, "tries", "restart", t.tip)["n"] > int(own):
        return "its one restart across G11, failed and died on this tip is spent", True
    credential = workflow_right(str(t.path)) if row == "workflow-scope" else None
    if credential == "":
        return "this host's push credential did not read", False
    if row == "workflow-scope" and not credential:
        return "this host's push credential has no verified workflow permission: offer its landing", not own   # own: the put's second read, not yet for good
    if credential and credential in q.workflow_denials(e):
        return "GitHub refused this very push credential after it was cleared: offer its landing", True
    t.sweep_credential, t.sweep_dry = credential, bool(rd._DRY)
    try:
        pair = origin_pair(m.load_bin, t)
        t.sweep_main = pair[0]
    except (OSError, ValueError) as x:
        return "the exact origin pair did not read: " + str(x), row in RESTART_ROWS and str(x) == "origin left the stop's exact tip"
    if road == "restart" or row == "nothing-to-land":
        cmd = [str(q.common.tool("list-merge")), "install", str(t.primary)] + (["--check"] if rd._DRY else [])
        try:
            unread = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=15).returncode
        except (OSError, subprocess.SubprocessError):
            unread = 1
        if unread:
            return "the clone's merge drivers are absent or unread", False
    # A no-tick host is sufficient: this road is vouched for by its own sweep.
    why = m.refusal(t, prev, "lander", road=road, dry=True)
    if why:
        text = str(why)
        terminal = getattr(why, "rc", 3) in (m.DEAD_ROAD_RC, m.STUCK_RC) or any(word in text for word in
                    ("no required check that was red", "recorded Actions run is gone", "no line of"))
        return text, terminal
    try:
        if origin_pair(m.load_bin, t) != pair:
            return "origin changed after its finish proof", False
    except (OSError, ValueError) as x:
        return "the exact origin pair did not read again: " + str(x), False
    return {"tip": t.tip, "why": "the exact local finish's %s proof holds" % road,
            **({"credential": credential} if credential else {})}, False


def prove(q, s, k, e, until):
    if q.park_of(e).get("code") == "G4":
        _PROOF_UNTIL[_key(e)] = until
    got, terminal = judge(q, s, k, e, until)
    if terminal:
        _REFUSALS[_key(e)] = got
    else:
        _REFUSALS.pop(_key(e), None)
    return got


def ask(q, s, k, e, until):
    rd = q.redrive_lib()
    row = q.hold_mod().describe(e, q.park_of(e))["row"]
    if rd.next_at(q, e, "tries", rd._tries_code(row, e["park"]["code"]), rd.stop_tip(q, e), rd._tries_max(row)) is None:
        return rd.ask_due(q, s, k, e, until)
    why, terminal = judge(q, s, k, e, until)
    if isinstance(why, dict) and rd._worn(q, e, "start"):
        why, terminal = rd._worn(q, e, "start") + ": offer its landing", True   # proved, but no start is left it
    if not terminal:
        _REFUSALS.pop(_key(e), None)
        return why if isinstance(why, str) else rd._NO_ASK_YET
    got = rd.ask_due(q, s, k, e, until, overdue=True)
    _REFUSALS[_key(e)] = why
    return dict(got, why=why) if isinstance(got, dict) else got


def put(q, cur, op):
    """Typed completion of one reserved start; all original placement and login constraints survive."""
    rd = q.redrive_lib()
    why = rd._fenced(q, cur, op)
    if why or q.moved_fields(op["was"], cur):
        return why or "moved"
    held = ((cur.get("redrive") or {}).get("held") or {}).get("start") or {}
    row = q.hold_mod().describe(cur, q.park_of(cur))["row"]
    same_tip = held.get("tip") == op["tip"] or (row == "G4" and bool(rd.SHA.fullmatch(str(op.get("tip") or ""))))
    if held.get("rid") != op["rid"] or held.get("host") != op["host"] or not same_tip \
            or held.get("credential") != op.get("credential"):
        return "stale"
    if str(q.park_of(cur).get("by") or "").lower() != op["host"] or cur.get("host") and cur["host"].lower() != op["host"]:
        return "refused: another host's finish"
    why = rd._kept(q, cur, dict(op, act="start"))
    if why:
        return why
    fin = op["finish"]
    if row not in ROWS or fin.get("by") != "lander" or fin.get("hold") or fin.get("road") != road_of(row):
        return "refused: wrong finish road"
    new = copy.deepcopy(cur)
    q.ledger_restart(new, False)
    if cur.get("died_n") and q.finish_ran(cur, op["tip"]):
        new["died_n"] = cur["died_n"]
    new.update(state="queued", id=op["rid"], actor=op["actor"], tip=op["tip"], finish=fin, put_at=op["at"],
               host=cur.get("host") or op["host"], lease_n=q.ledger_lease(cur, op))
    new["redrive"]["held"]["start"].update(put_id=new["id"], put_tip=new["tip"], finish=copy.deepcopy(fin))
    new["redrive"].pop("stand_wait", None)
    denied = q.workflow_denials(new)
    if denied:
        new["wf_denied"] = sorted(denied)   # retain an older denied slot before this proof replaces it
    if row == "workflow-scope":
        if not re.fullmatch(r"[0-9a-f]{64}", str(op.get("credential") or "")):
            return "refused: no verified credential"
        new["wf_credential"] = {"host": op["host"], "id": op["credential"]}
    else:
        clear = q._as_dict(new.get("wf_credential"))
        if clear.get("host") == op["host"] and not clear.get("denied"):
            new["wf_credential"] = dict(clear, reprove=True)   # peers keep the slot; the claim proves the present one
    if q.force_vouched(cur, fin.get("login")):
        new.update(account=fin["login"], force_attended=True)   # a resumed force, on the word its own entry holds
    why = q.finish_bad(new)
    if why:
        return "refused: " + why
    cur.clear()
    cur.update(new)
    return "queued"


def keep_retry(q, cur, held, at):
    """A queued start refunded as a wait keeps a fenced, uncharged retry template, not start permission."""
    if cur.get("id") != held.get("put_id", held["rid"]) or cur.get("job_id") != held["park"]["job"] \
            or cur.get("tip") != held.get("put_tip", held["tip"]) or cur.get("park_gen") != held["park"]["gen"] \
            or held.get("finish") and cur.get("finish") != held["finish"]:
        return   # the old try can be refunded, but grants no retry to a newer put or park
    rd = q.redrive_lib()
    code = held.get("bcode", held["park"]["code"])
    due = rd.next_at(q, dict(cur, park={"at": held["park"]["at"]}), "tries", code, held["tip"],
                     1 if code == "restart" else rd.TRIES)
    cur["not_before"] = max(q._whole(cur.get("not_before")), due or 0)
    rec = cur["redrive"]
    if "retry" in rec["held"]:
        q.redrive_lib()._let_go(rec, "retry")
    retry = copy.deepcopy(held)
    retry.update(rid=hashlib.sha256((held["rid"] + ":wait").encode()).hexdigest()[:32], at=at,
                 entry={f: copy.deepcopy(cur.get(f)) for f in RETRY_FIELDS})
    retry["park"]["lease"] = cur["lease_n"]
    rec["held"]["retry"] = retry


def reclaim(q, cur, op, lease):
    """Restore a refunded retry's charge and a new reservation atomically with its next claim."""
    rd = q.redrive_lib()
    rec = copy.deepcopy(cur.get("redrive") or {})
    retry = (rec.get("held") or {}).get("retry")
    if not retry:
        return ""
    try:
        if cur.get("kind") != q.FINISH or set(retry["entry"]) != set(RETRY_FIELDS) or lease <= retry["park"]["lease"] \
                or any(cur.get(f) != v for f, v in retry["entry"].items()) \
                or op["host"].lower() != retry["host"] or cur.get("job_id") != retry["park"]["job"] \
                or cur.get("tip") != retry.get("put_tip", retry["tip"]) or "start" in rec["held"] or retry["rid"] in rec.get("closed", []):
            return "refused: the refunded finish's authority changed"
        code = "restart" if retry["park"]["code"] in RESTART_ROWS else retry.get("bcode", retry["park"]["code"])
        at = op["at"]
        limit = 1 if code == "restart" else rd.TRIES
        due = rd.next_at(q, dict(cur, park={"at": retry["park"]["at"]}), "tries", code, retry["tip"], limit)
        if due is None:
            return "refused: the refunded finish's tries are spent"
        if at < max(due, q._whole(cur.get("not_before"))):
            return "taken"
        held = copy.deepcopy(retry)
        held.pop("entry")
        held.update(rid=hashlib.sha256((retry["rid"] + ":" + str(lease)).encode()).hexdigest()[:32], at=at, bcode=code,
                    put_id=cur["id"])
        held["park"]["lease"] = lease - 1
        if held["rid"] in rec.get("closed", []):
            return "refused: the refunded finish's claim is stale"
        r = rd.spent(cur, "tries", code, held["tip"])
        rec.setdefault("tries", {})["%s %s" % (held["tip"], code)] = dict(r, n=r["n"] + 1, at=at)
        rd._let_go(rec, "retry")
        rec["held"]["start"] = held
    except (LookupError, ValueError, TypeError, AttributeError):
        return "refused: the refunded finish does not read"
    cur["redrive"] = rec
    return ""


def retire_retry(new: dict, close: Callable[[dict, str], None]) -> None:
    """An accepted replacement, or a park answered since, has its own start authority; close only the superseded template."""
    with contextlib.suppress(LookupError, TypeError, AttributeError):
        rec = new["redrive"]
        retry = rec["held"]["retry"]
        if new.get("id") != retry["entry"]["id"] or new.get("tip") != retry.get("put_tip", retry["tip"]) \
                or new.get("job_id") != retry["entry"]["job_id"] or new.get("park_gen") != retry["entry"]["park_gen"]:
            close(rec, "retry")


def let_go(rec: dict, act: str, keep: int) -> None:
    """Move one reservation from held to the bounded closed-id record."""
    rec["closed"] = ((rec.get("closed") or []) + [rec["held"][act]["rid"]])[-keep:]
    del rec["held"][act]


def start_ended(e: dict, lease: int) -> bool:
    """A confirmed later attempt settles a start; a sessionless wait or expired pre-start claim still owes its refund."""
    return any(isinstance(a, dict) and isinstance(a.get("n"), int) and a["n"] > lease
               and (a.get("session") or a.get("cls") != "wait" and a.get("code") != "reservation expired")
               for a in e.get("history") or [])


def carried_record(e: dict, close: Callable[[dict, str], None]) -> Any:
    """Copy a job's recovery record, closing reservations settled by a confirmed later attempt."""
    rec = copy.deepcopy(e.get("redrive"))
    with contextlib.suppress(LookupError, TypeError, AttributeError):
        for act in ("start", "retry"):
            if act in rec.get("held", {}) and start_ended(e, rec["held"][act]["park"]["lease"]):
                close(rec, act)
    return rec


def carry(new: dict, cur: dict, read_record: Callable[[dict], Any], keep: int) -> None:
    """Carry the job's spend, reservations and closed ids; an older copy can refund or resurrect nothing."""
    gens = [e["park_gen"] for e in (new, cur) if isinstance(e.get("park_gen"), int)]
    if gens:
        new["park_gen"] = max(gens)
    was, own = read_record(cur), read_record(new)
    if was is None or own is None or was == own:
        if was is not None or own is not None:
            new["redrive"] = own if was is None else was
        return
    out = copy.deepcopy(was)
    try:
        if "unread" in was or "unread" in own:
            raise ValueError("one of them did not merge before")
        for book in ("tries", "relays"):
            rows = out.setdefault(book, {})
            for key, r in (own.get(book) or {}).items():
                rows[key] = {f: max(r[f], rows[key][f]) for f in r} if key in rows else copy.deepcopy(r)
        closed = [r for r in own.get("closed") or [] if r not in (was.get("closed") or [])]
        closed = (was.get("closed") or []) + closed
        if closed:
            out["closed"] = closed[-keep:]
        held = out["held"] = {a: h for a, h in (out.get("held") or {}).items() if h["rid"] not in closed}
        for act, h in (own.get("held") or {}).items():
            if h["rid"] in closed:
                continue
            if act not in held or (h["park"]["lease"], h["at"]) > (held[act]["park"]["lease"], held[act]["at"]):
                held[act] = copy.deepcopy(h)
        ends = [x["last"] for x in (was, own) if x.get("last")]
        if ends:
            out["last"] = copy.deepcopy(max(ends, key=lambda x: x["at"]))
        sws = [x["stand_wait"] for x in (was, own) if isinstance(x.get("stand_wait"), dict)]
        if sws:
            out["stand_wait"] = copy.deepcopy(max(sws, key=lambda x: x["at"]))
    except (LookupError, TypeError, ValueError, AttributeError):
        parts = []
        for x in (was, own):
            parts += [p for p in (x["unread"] if isinstance(x, dict) and isinstance(x.get("unread"), list) else [x]) if p not in parts]
        out = {"tries": None, "unread": parts}
    new["redrive"] = out


def effect(q, s, k, e, op):
    return q.land_put_step(s, k, e, q.host_name(), q.now(), redrive=op)


def kept(q, e, op):
    """The reservation still owns this exact park or dependency wait."""
    rd = q.redrive_lib()
    hold = ((e.get("redrive") or {}).get("held") or {}).get(op["act"]) or {}
    if hold.get("rid") != op["rid"]:
        return "its reservation is gone"
    if "dep" in op:
        if e.get("state") != "queued" or not rd.same_wait(e, hold.get("park"), rd.wait_mark(q, e, op["dep"])):
            return "its wait changed"
        return "a run of it may still be live" if e.get("running_on") or e.get("claimed_by") else ""
    if e.get("state") != q.PARKED or hold.get("park") != rd.mark(q, e):
        return "its park changed"
    d = q.hold_mod().describe(e, q.park_of(e))
    if not rd._mine(q, d):
        return "its park is no longer the pass's"
    return rd._unsafe(q, e, "start", d["row"]) if op["act"] == "start" else ""


def _stand_current(q, s, k, e, op, t, stop, pair):
    """Document inspection can wait on keel: re-read the reservation, local stop, scope and origin before preparing."""
    rd = q.redrive_lib()
    try:
        cur = s.entries().get(k) or {}
        if q.moved_fields(e, cur) or rd._kept(q, cur, op):
            return False
        got, _ = _record(q, cur)
        if isinstance(got, str):
            return False
        m, fresh, _ = got
        registry, unread = q.common.read_registry()
        return not unread and not rd._fenced_off(q, s, cur, registry or {}) \
            and fresh.tip == t.tip and _origin_stand(m, fresh, stop) == pair \
            and not q.moved_fields(cur, s.entries().get(k) or {})
    except (q.Unreachable, q.Torn, OSError, ValueError):
        return False


def preparation_refusal(q, t, authority):
    """The child re-reads the reserved entry at each writing boundary, accepting only its own valid stand/mark tips."""
    try:
        if not isinstance(authority, dict) or time.time() >= authority["expires"]:
            return "the stand reservation or its deadline did not read"
        s, e, op = q.store_of(authority["store"]), authority["entry"], authority["op"]
        if getattr(s, "url", "") != authority["url"] or q.park_of(e).get("code") != "G4":
            return "the stand reservation's store or row changed"
        got, _ = _record(q, e)
        if isinstance(got, str):
            return got
        m, fresh, _ = got
        stop = q.redrive_lib().stop_tip(q, e)
        pair = _origin_stand(m, fresh, stop)
        if pair[0] != authority["main"] or not _stand_current(q, s, authority["key"], e, op, t, stop, pair):
            return "the stand reservation's authority changed"
        return q.redrive_lib()._changed(q, "on") or q.lander_waits() or m.sweep_vouches("stand", False) or ""
    except (Exception, SystemExit):   # cq: broad-except an unread reservation never authorizes a document write
        return "the stand reservation's authority did not read"


def _put_stand(q: Any, s: Any, k: str, e: dict, op: dict) -> str:
    """Prepare G4 via `autofinish-run lander stand --worktree <wt>`, revalidate any tip change, then put `--road stand`."""
    rd = q.redrive_lib()
    if q.lander_waits():
        return "wait"
    got, terminal = _record(q, e)
    if isinstance(got, str):
        return "failed" if terminal else "wait"
    m, t, prev = got
    stop, before_tip = rd.stop_tip(q, e), t.tip
    try:
        pair = _origin_stand(m, t, stop)
    except (OSError, ValueError):
        return "wait"
    until = _PROOF_UNTIL.get(_key(e), time.monotonic() + q.LAND_PUT_TIMEOUT)
    kind, _ = stand_inspect(m, t, until)
    if kind == "unknown":
        return "wait"
    if kind in ("owner", "stuck"):
        return "failed"
    try:
        if not _read(until, _stand_current, q, s, k, e, op, t, stop, pair):
            return "wait"
    except InspectionExpired:
        return "wait"
    if rd._changed(q, "on") or q.lander_waits() or m.sweep_vouches("stand", False):
        return "wait"
    if time.monotonic() >= until:
        return "wait"
    authority = {"store": s.name, "url": getattr(s, "url", ""), "key": k, "entry": e, "op": op,
                 "main": pair[0], "expires": time.time() + until - time.monotonic()}
    rc, line = lander_stand(q, e, authority=authority, until=until)
    if rc is None:
        return "unconfirmed"   # a possibly writing descendant still owns this reservation
    if rc == 3 and _is_stand_wait(m, e["branch"], line or ""):
        t_now = m.Tree(str(t.path))
        if t_now.problem() or (t_now.tip != before_tip and (
                not m.is_ancestor(t_now.path, before_tip, t_now.tip) or m.moved_since_stop(t_now, prev, "stand"))):
            return "failed"
        return "stand-wait"
    if rc in (NOT_RUN, TIMED_OUT, m.STAND_UNWRITTEN_RC):
        return "wait"   # nothing ran, nothing was written, or its whole group is stopped: the next pass proves it afresh
    if rc != 0:
        return "failed"
    t_after = m.Tree(str(t.path))
    if t_after.problem() or t_after.branch != e["branch"] \
            or Path(t_after.primary).resolve() != q.repo_path(e["repo"]).resolve() \
            or not rd.SHA.fullmatch(str(t_after.tip or "")):
        return "failed"
    after_tip = t_after.tip
    if after_tip != before_tip and (not m.is_ancestor(t_after.path, before_tip, after_tip)
                                    or m.moved_since_stop(t_after, prev, "stand")):
        return "failed"
    got2, terminal2 = _record(q, e)
    if isinstance(got2, str):
        return "failed" if terminal2 else "wait"
    _, t_after, prev_after = got2
    if t_after.tip != after_tip:
        return "failed"
    try:
        _origin_stand(m, t_after, stop)
    except (OSError, ValueError):
        return "wait"
    no = m.refusal(t_after, prev_after, "lander", road="stand", dry=True)
    if no:
        return "failed" if getattr(no, "rc", 3) in (m.DEAD_ROAD_RC, m.STUCK_RC) else "wait"
    if rd._changed(q, "on") or q.lander_waits():
        return "wait"
    rc, _, spec = q.lander_put(e, road="stand")
    if not spec:
        return "wait" if rc is None else "failed"   # None: the judge did not answer; never interpret an arbitrary start exit 3 as a preparation wait
    fin = spec.get("finish") or {}
    if spec.get("tip") != after_tip or not spec.get("origin_has_tip") \
            or fin.get("by") != "lander" or fin.get("road") != "stand" or fin.get("hold"):
        return "failed"
    if m.git(str(t_after.path), "rev-parse", "HEAD") != after_tip or m.moved_since_stop(t_after, prev_after, "stand"):
        return "failed"
    try:
        origin_pair(m.load_bin, t_after)
    except (OSError, ValueError) as x:
        return "failed" if str(x) == "origin left the stop's exact tip" else "wait"   # a read that did not answer spends nothing
    if rd._changed(q, "on") or q.lander_waits():
        return "wait"
    registry, unread = q.common.read_registry()
    if unread:
        return "wait"
    if rd._fenced_off(q, s, e, registry or {}):
        return "failed"
    if fin.get("forced_resume") is True and q.forced_word(fin.get("forced_off")) and "login" not in fin:
        try:
            q.resume_force(fin, s, k, e["branch"], e["repo"], True)
        except q.Refused:
            return "wait"
    word = rd.operation(q, s, k, e, "put", rid=op["rid"], tip=after_tip, finish=fin)
    got = rd.commit(q, s, word)
    q.event("redrive-put", key="%s:%s" % (s.name, k), result=q.hold_mod().park_why(got, "G4"))
    if got == "unconfirmed":
        return got
    return "queued" if got == "queued" else "failed" if got.startswith("refused:") else "wait"


def put_step(q, s, k, e, op):
    """Generate normal landing rights, re-prove, then CAS the exact reservation; never outbox a start."""
    rd = q.redrive_lib()
    row = q.hold_mod().describe(e, q.park_of(e))["row"]
    if row == "G4":
        return _put_stand(q, s, k, e, op)
    road = road_of(row)
    if q.lander_waits():
        return "wait"
    got, terminal = _record(q, e)
    if isinstance(got, str):
        return "failed" if terminal else "wait"   # nothing went out: only a refusal for good keeps the charge
    rc, _, spec = q.lander_put(e, road=road)
    if not spec:
        return "wait" if rc == 3 else "failed"
    proof = prove(q, s, k, e, time.monotonic() + rd.FIRST_S)
    if isinstance(proof, str) and not refusal(e):
        return "wait"   # origin moved or did not answer between the two proofs
    if not isinstance(proof, dict) or proof["tip"] != op["tip"] or proof.get("credential") != op.get("credential") \
            or spec.get("tip") != op["tip"] or not spec.get("origin_has_tip"):
        return "failed"
    if rd._changed(q, "on") or q.lander_waits():
        return "wait"
    registry, unread = q.common.read_registry()
    if unread:
        return "wait"
    if rd._fenced_off(q, s, e, registry or {}):
        return "failed"
    fin = spec["finish"]
    if fin.get("forced_resume") is True and q.forced_word(fin.get("forced_off")) and "login" not in fin:
        try:
            q.resume_force(fin, s, k, e["branch"], e["repo"], True)   # cmd_enqueue's judge: the mark never reaches the store
        except q.Refused:
            return "wait"
    word = rd.operation(q, s, k, e, "put", rid=op["rid"], tip=op["tip"], finish=spec["finish"],
                        **({"credential": proof["credential"]} if proof.get("credential") else {}))
    got = rd.commit(q, s, word)
    q.event("redrive-put", key="%s:%s" % (s.name, k), result=q.hold_mod().park_why(got, row))
    if got == "unconfirmed":
        return got   # the put may have committed: reconcile its reservation from a fresh entry
    # only a refusal for good keeps the charge: a lost race (`moved`, `stale`, `busy …`) put nothing
    return "queued" if got == "queued" else "failed" if got.startswith("refused:") else "wait"


def reconcile(q, s, k, e):
    """Close an owned reservation from the run's own record; a lease increase alone proves no start. True: it wrote."""
    rd = q.redrive_lib()
    h = ((e.get("redrive") or {}).get("held") or {}).get("start") or {}
    if h.get("host") != q.host_name():
        return False
    if preparation_live(q, h):
        return False
    if rd._changed(q, "on"):
        return False
    newer = [a for a in q.history_of(e) if a.get("n", 0) > h["park"]["lease"]]
    mine = e.get("id") == h.get("put_id")
    if mine and e.get("state") not in ("queued", q.PARKED) and not e.get("session"):
        return False   # claimed again before this pass: the try belongs to that claim, whose own end settles it
    result = "started" if any(a.get("session") for a in newer) or e.get("session") and e.get("state") == "running" else \
        "wait" if newer and (newer[-1].get("cls") == "wait" or newer[-1].get("code") == "reservation expired") else "failed" if newer else ""
    if not result and e.get("state") == q.PARKED and q.now() - h["at"] >= 600:
        # Its put never took this park: closing first fences an orphaned late producer out. One that did, parked again
        # with no attempt of its own (unclaimed), ran nothing: its try comes back.
        result = "wait" if mine else "failed"
    return bool(result) and rd.settle(q, s, k, h["rid"], result) == "closed"
