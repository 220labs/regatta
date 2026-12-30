"""The roster (S2) and parallel arm supervision (S6) of Aurora's weekly council.

S2 (`pass_keys`, `request`, `plan`, `lines`): reads config, asks peers' checks, and starts and writes nothing.
S6 (`Budget`, `signal_latch`, `prepare_bounded`, `ArmSupervisor`, `run_arms`, `run_council`): supervises packet
preparation and two or three `scope_arm.Arm` workers on one monotonic `WEEKLY_CAP` clock. Preparation and arm waits
share the clock; at halfway unfinished arms stop concurrently with bounded two-stage escalation (SIGTERM then SIGKILL)
well below launchd's 20 s, leaving uncertain identities durable and refusing further starts or late answers.
No scheduled run starts a council yet (S10 plans one, S12 runs one).
"""
import contextlib
import fcntl
import json
import os
import re
import resource
import select
import signal
import subprocess
import sys
import time
from types import SimpleNamespace

WORD = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@+/-]*$")
ROOM = re.compile(r"% ≥ |limits unknown")   # account pick's words for a login short of room, never for a route
ROUTE = " (tenants)"   # how account ends the words for a login its tenants keep off a repo
PROVIDER = {"agy": "antigravity", "codex": "codex"}

SHUTDOWN_BUDGET = 14.0   # outer parallel stop + escalation cap, below launchd's 20 s to persist uncertainty and exit 143
STOP_GRACE = 8.0         # graceful SIGTERM window before escalating to SIGKILL in parallel
PREP_STOP_GRACE = 3.0    # graceful SIGTERM window for packet preparation so its finally blocks kill reader groups
POLL_STEP = 0.05         # select poll slice: bounds signal and deadline latency without busy-waiting
PROBE_SLICE = 0.1       # a status read never holds another arm's stop beyond this slice
READ_BOUND = 3.0        # one that takes longer goes on across the loop's ticks, and is asked again after this


def _close_from(low):
    """Close every open descriptor from LOW up. Older Pythons close a range one number at a time, and a limit can be a million."""
    try:
        fds = [int(n) for n in os.listdir("/dev/fd")]   # its own is among them, closed already
    except (OSError, ValueError):
        limit = resource.getrlimit(resource.RLIMIT_NOFILE)[0]
        os.closerange(low, 65536 if limit == resource.RLIM_INFINITY else limit)
        return
    for fd in fds:
        if fd >= low:
            try:
                os.close(fd)
            except OSError:
                pass


class _Call:
    """A gated child session. The parent bounds all waits, including reaping a child stuck in the kernel.

    Read-only probes need no writer mark. A caller that lets FN mutate scratch must journal this child's
    identity before release(). Close every inherited pipe and flock, on fork as well as exec.
    """
    orphans = []

    def __init__(self, fn):
        for pid in self.orphans[:]:
            try:
                gone = bool(os.waitpid(pid, os.WNOHANG)[0])
            except ChildProcessError:
                gone = True
            if gone:
                self.orphans.remove(pid)
        rd, wr = os.pipe()
        gate, go = os.pipe()
        try:
            self.pid = os.fork()
        except BaseException:   # cq: broad-except close private descriptors if fork is refused or interrupted
            for fd in (rd, wr, gate, go):
                os.close(fd)
            raise
        if self.pid == 0:
            try:
                os.setsid()
                for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                    signal.signal(sig, signal.SIG_DFL)
                # serve's at-fork callback can free 0/3: keep both sources above the remap targets.
                wcopy = fcntl.fcntl(wr, fcntl.F_DUPFD, 5)
                gcopy = fcntl.fcntl(gate, fcntl.F_DUPFD, 5)
                os.dup2(wcopy, 3)
                os.dup2(gcopy, 4)
                _close_from(5)
                null = os.open(os.devnull, os.O_RDWR)
                for fd in (0, 1, 2):
                    os.dup2(null, fd)
                if null > 2:   # it is 0 where serve's callback had closed that one
                    os.close(null)
                if os.read(4, 1) != b"G":
                    os._exit(1)
                os.close(4)
                data = json.dumps({"value": fn()}).encode()
                while data:
                    data = data[os.write(3, data):]
                os._exit(0)
            except BaseException:   # cq: broad-except failed or interrupted child is an unread probe, never parent control flow
                os._exit(1)
        os.close(wr)
        os.close(gate)
        self.rd, self.go, self.data, self.status = rd, go, bytearray(), None
        self.closed = False
        os.set_blocking(rd, False)

    def release(self):
        try:
            os.write(self.go, b"G")
        except OSError:   # it died before its gate opened: its end with no answer says so, to this caller alone
            pass
        os.close(self.go)
        self.go = None

    def poll(self):
        if self.closed:
            return self.status is not None
        while self.rd is not None:   # to the end of what is there: a finished answer takes one look, however far apart they are
            try:
                chunk = os.read(self.rd, 65536)
            except BlockingIOError:
                break
            if chunk:
                self.data.extend(chunk)
            else:
                os.close(self.rd)
                self.rd = None
        if self.status is None and self.rd is None:
            self.kill()   # kill the session before reaping its leader; no later guessed group signal
        return self.status is not None

    def kill(self):
        if self.closed:
            return
        if self.status is None:
            for send in (lambda: os.killpg(self.pid, signal.SIGKILL), lambda: os.kill(self.pid, signal.SIGKILL)):
                try:
                    send()
                except OSError:
                    pass
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                self.status = status
        if self.go is not None:
            os.close(self.go)
            self.go = None

    def close(self):
        if self.closed:
            return
        self.kill()
        if self.rd is not None:
            os.close(self.rd)
            self.rd = None
        if self.status is None:
            self.orphans.append(self.pid)
        self.closed = True

    def value(self, default):
        try:
            return json.loads(self.data)["value"]
        except (ValueError, KeyError, TypeError):
            return default


class Reads:
    """Read-only status calls, each bounded from outside with no unbounded wait after SIGKILL. One asked by KEY gives DEFAULT
    where PROBE_SLICE is not enough, and goes on: the next ask of that KEY takes its answer, if it began within READ_BOUND.
    While one goes on, the last answer stands for STANDS seconds: two askers in one tick would else take turns at it."""
    STANDS = 2.0

    def __init__(self):
        self.held, self.said = {}, {}

    def __call__(self, key, fn, until, default):
        end = min(until, time.monotonic() + PROBE_SLICE)
        if end <= time.monotonic():
            return default
        held = self.held.pop(key, None)
        if held and time.monotonic() >= held.end:   # too old to say what is so now
            held.close()
            held = None
        held = held or Held(fn, READ_BOUND)
        while True:
            over, got = held.poll()
            if over:
                if got is None:
                    return default
                self.said[key] = got, time.monotonic()
                return got
            if time.monotonic() >= end:
                self.held[key] = held
                last, at = self.said.get(key, (default, 0))
                return last if time.monotonic() - at < self.STANDS else default
            time.sleep(min(.005, max(0, end - time.monotonic())))

    def born(self, pid, until, aborted):
        """The birth of PID, a child just started that waits at its gate: asked for up to a second, or None."""
        import scope_owner
        end, got = min(until, time.monotonic() + 1.0), None
        while got is None and not aborted() and time.monotonic() < end:
            got = self(("birth", pid), lambda: scope_owner.read_birth(pid), end, None)
            if got is None:
                time.sleep(min(POLL_STEP, max(0.0, end - time.monotonic())))
        held = self.held.pop(("birth", pid), None)
        if held:
            held.close()
        return got

    def close(self):
        for held in self.held.values():
            held.close()
        self.held = {}


class Held:
    """A status read kept across the loop's ticks, for one that may take longer than PROBE_SLICE: poll() never waits.
    BOUND: seconds after which it is given up as unread."""

    def __init__(self, fn, bound):
        self.end, self.call = time.monotonic() + bound, None
        try:
            self.call = _Call(fn)
            self.call.release()
        except OSError:   # no fork now, or a child that died at once: unread, and the caller may ask again
            self.close()

    def poll(self):
        """(whether it is over, its value or None where it gave none)."""
        if self.call is None:
            return True, None
        over = self.call.poll()
        got = self.call.value(None) if over else None
        over = over or time.monotonic() >= self.end
        if over:
            self.close()
        return over, got

    def close(self):
        if self.call is not None:
            self.call.close()
            self.call = None


def register_observed(claim, method, *args, **kw):
    """Register only an already observed birth, including unknown; never start a synchronous ps retry."""
    prev = claim._birth_fn
    claim._birth_fn = lambda _pid: None
    try:
        return getattr(claim, method)(claim.token, *args, **kw)
    finally:
        claim._birth_fn = prev


def open_root_bounded(council, claim, deadline, cap_end, cancelled, shutdown_budget):
    """Run council's unchanged freshness/ledger checks in a journaled child, bounded from outside.

    The parent alone confirms scratch ownership. A killed initializer can have made a partial root: retain
    its reserved path and writer identity for recovery, never retry or erase that path here.
    """
    if cancelled() or time.monotonic() >= deadline:
        raise Refused("stopped or no time left before scratch initialization")

    def create():
        try:
            return {"root": council.fence_root(claim.scratch_root)}
        except council.Refused as error:
            return {"why": str(error)}

    claim.record_writer_intent(claim.token, "root", detail=claim.scratch_root)
    try:
        call = _Call(create)
    except OSError as e:
        why = "scratch initialization could not start: %s" % e.strerror
        claim.finish_writer(claim.token, "root", state="failed", detail=why)
        raise Refused(why) from e
    got, reads = None, Reads()
    try:
        register_observed(claim, "register_writer", "root", call.pid, pgid=call.pid,
                          birth=reads.born(call.pid, deadline, cancelled))
        if not cancelled() and time.monotonic() < deadline:
            call.release()
            while not cancelled() and time.monotonic() < deadline:
                if call.poll():
                    got = call.value(None)
                    break
                time.sleep(min(POLL_STEP, max(0.0, deadline - time.monotonic())))
        # Initializers run no vendor and need no graceful stop. Charge termination and proof to the reserve.
        call.kill()
        end, gone = min(cap_end, time.monotonic() + shutdown_budget), False
        while not gone and time.monotonic() < end:
            gone = call.poll() and not reads(("alive", call.pid), lambda: group_alive(call.pid), end, True)
            if not gone:
                time.sleep(min(POLL_STEP, max(0.0, end - time.monotonic())))
        made = isinstance(got, dict) and got.get("root") == claim.scratch_root
        if made and gone:
            claim.register_scratch(claim.token)
        stopped = bool(cancelled())
        why = ("stopped during scratch initialization" if stopped else
               "scratch initialization did not finish in time" if time.monotonic() >= deadline else
               (got or {}).get("why", "scratch initialization did not confirm its root"))
        claim.finish_writer(claim.token, "root", state="uncertain" if not gone else "done" if made else "failed",
                            detail=None if made and gone else why)
        if not made or not gone or stopped or time.monotonic() >= deadline:
            raise Refused(why)
        return claim.scratch_root
    finally:
        reads.close()
        call.close()


class Refused(Exception):
    """Why no council may run, in one line."""


def read_key(read, k):
    """(name, value or None, why): one key's words, joined since bootstrap writes one a line. READ: the core's
    config_read."""
    name = "aurora/scope-pass-" + k
    lines, why = read(name)
    if why:
        return name, None, "%s cannot be read (%s)" % (name, why)
    return name, None if lines is None else " ".join(" ".join(lines).split()), None


def one_word(read, k):
    """(value or None, why): a model id, an effort and a login label hold no spaces."""
    name, text, why = read_key(read, k)
    if text is not None and not WORD.match(text):
        return None, "%s holds %r, not one word" % (name, text)
    return text, why


def harness_of(read):
    h, why = one_word(read, "harness")
    if why is None and h is not None and h not in ("claude", "agy", "codex"):
        why = "aurora/scope-pass-harness names %r, not claude, agy or codex" % h
    return h or "claude", why


def pass_keys(read):
    """weekly-run's single pass: ["ok", harness, model, effort, account] (a vendor's; "" for an absent key), or
    ["refuse", why]. Claude's pass never reads the vendor keys."""
    h, why = harness_of(read)
    vals = [h]
    for k in ("model", "effort", "account"):
        if why is None and h != "claude":
            v, why = one_word(read, k)
            vals.append(v or "")
    return ["refuse", why] if why else ["ok"] + vals


def parse(harness, text):
    """[(harness, model)] in the order written, from a model value holding a comma."""
    def no(why):
        raise Refused("aurora/scope-pass-model holds %r: %s" % (text, why))
    parts = [p.strip() for p in text.split(",")]
    if not 2 <= len(parts) <= 3:
        no("a council is 2 or 3 models")
    tagged = ["=" in p for p in parts]
    if any(tagged) and not all(tagged):
        no("tag every entry (agy=MODEL,codex=MODEL) or none")
    out = []
    for p in parts:
        h, model = p.split("=", 1) if "=" in p else (harness, p)
        if h not in PROVIDER:
            no("%r is no vendor of this council (agy, codex)" % h)
        if not WORD.match(model):
            no("%r is no model id" % model)
        out.append((h, model))
    if out[0][0] != harness:
        no("its first entry is not on aurora/scope-pass-harness (%s)" % harness)
    if [h for h, _ in out].count("codex") > 1:
        no("one Codex model at most: harness allows one Codex turn per council")
    return out


def request(read):
    """{"harness", "entries", "effort", "account"} when the config asks for a council, else None (main's single pass)."""
    h, why = harness_of(read)
    text = None
    if why is None and h != "claude":
        _, text, why = read_key(read, "model")
    if why:
        raise Refused(why)
    if text is None or "," not in text:
        return None
    out = {"harness": h, "entries": parse(h, text)}
    for k in ("effort", "account"):
        out[k], why = one_word(read, k)
        if why:
            raise Refused(why)
    return out


def arm_site(harness, model):
    """council's own arm for MODEL. Its runners send the model of the row they are handed, so a worker gets a copy with
    its own; council never asks whether that vendor serves it. Anthropic's models on agy have a row of their own."""
    family = model.split("-", 1)[0]
    if harness == "codex" and family not in ("gemini", "claude"):
        return "codex"
    if harness == "agy" and family in ("gemini", "claude") and not model.endswith("-max"):
        return "antigravity" if family == "gemini" else "antigravity-claude"
    raise Refused("model %s has no council arm on %s" % (model, harness))


def sent(adapter, harness, model, effort):
    """(model, effort) as HARNESS's adapter sends them: agy's level is in its model id, Codex's effort has a ceiling."""
    if harness == "codex":
        return model, adapter.effort_capped(effort)
    model = adapter.model_for(model, effort)
    level = adapter.LEVELLED.search(model)
    return model, level.group(1) if level else effort


def plan(common, req, anchor, confidential, sources=(), nested=""):
    """REQ authorized for the scope at ANCHOR, or Refused. CONFIDENTIAL: scope-pass where's word. SOURCES: every other
    repo whose text may reach a prompt. NESTED: the WEEKLY_RUN this job inherited. Harness judges this process's own
    environment, so the caller drops the session words weekly-run's pass start drops."""
    if nested:
        raise Refused("started inside weekly-run %s: a nested run starts no vendor" % nested)
    if confidential != "no":
        raise Refused("the scope is confidential, or not known to be open: its evidence stays inside its fence")
    paths = {n: common.tool(n) for n in ("council", "harness")}
    for s in (anchor, *sources):   # None or "" would be judged as the folder this process stands in
        if not s or not os.path.isabs(s) or not os.path.isdir(s):
            raise Refused("source %r is no folder here by its full path: it cannot be judged" % (s,))
    if None in paths.values():
        raise Refused("%s is not installed here" % next(n for n in paths if paths[n] is None))
    try:
        council, harness = (common.load_source(n, str(p)) for n, p in paths.items())
        return authorize(common, council, harness, req, str(anchor), [str(s) for s in sources])
    except Refused:
        raise
    except (Exception, SystemExit) as e:   # cq: broad-except a peer's own refusal, or one that could not be asked
        raise Refused((str(e).splitlines() or [""])[0][:400] or type(e).__name__) from e


def authorize(common, council, harness, req, anchor, others):
    root = harness.repo_root(anchor)
    top = root and harness.pass_checkout(anchor, root)
    why = (harness.pass_caller_refusal(harness.unattended_mark())
           or (None if top else "%s is no primary checkout on its primary branch" % anchor)
           or harness.pass_optin_refusal(top)
           or ("%s is a public repo: no vendor's plan login runs there" % root if harness.public_repo(root) else None))
    if why:
        raise Refused(why)
    if req["effort"] and req["effort"] not in council.gate.EFFORTS:
        raise Refused("aurora/scope-pass-effort names %r, not one of %s" % (req["effort"], ", ".join(council.gate.EFFORTS)))
    tool = council.account_tool()
    if not tool:
        raise Refused("lighthouse's account is not installed here: no login can be proved")
    paths, names = judged(common, council, harness, [anchor] + others)
    commit = council.git(anchor, "rev-parse", "--verify", "HEAD^{commit}")
    adapters, entries = harness.adapters(), []
    for slot, (h, model) in enumerate(req["entries"], 1):
        row, state, why = council.arm_row(arm_site(h, model))
        if row is None:
            raise Refused("model %d (%s): %s" % (slot, model, why or state))
        if row["provider"] != PROVIDER[h] or row.get("env"):
            raise Refused("model %d (%s): %s is not its table's own row (provider %s%s)" % (
                slot, model, row["site"], row["provider"], "".join(", " + v for v in sorted(row.get("env") or ()))))
        row, rec = dict(row, model=model), {}
        # no quote is ever passed: a guarded source needs the owner's own, which no weekly run holds
        why, user = council.arm_gates(row, rec, names, {}, anchor, commit, None, paths=others)
        why = why or council.cli_missing(row["provider"])
        if why:
            raise Refused("model %d (%s): %s" % (slot, model, why))
        adapter = harness.chosen(adapters, h)[0]
        own = h == req["harness"]   # the effort and account keys are the configured harness's alone
        effort, account = (req["effort"], req["account"]) if own else (None, None)
        entries.append({
            "slot": slot, "harness": h, "row": row, "user": user, "wall": rec.get("wall"),
            "arm": settings(council, tool, paths, adapter, h, model, row.get("effort") if h == "codex" else None, None),
            "pen": settings(council, tool, paths, adapter, h, model, effort, account)})
    if not any(e["arm"]["effective"]["account"] for e in entries):
        raise Refused("no model has a login with room now: " + "; ".join(e["arm"]["why"] for e in entries))
    return {"harness": req["harness"], "anchor": anchor, "commit": commit, "sources": [anchor] + others, "entries": entries}


def judged(common, council, harness, given):
    """(every path GIVEN is judged by, their repos' names), or Refused where one may reach no vendor. S5 asks again at a start."""
    # by its main checkout too: a worktree standing elsewhere carries its own folder's name, which no list holds
    repo_of = council.jev().repo_of
    roots = {p: harness.repo_root(p) for p in given}   # asked once: a second ask could go unanswered
    for p in given:   # git's silence is not "no repo", though the core's own fence reads it so
        if not roots[p] and common.file_checkout(os.path.join(p, "x")):
            raise Refused("git does not answer in %s: it cannot be judged" % p)
    paths = list(dict.fromkeys(given + [roots[p] or p for p in given]))
    names = list(dict.fromkeys(repo_of(p) or p for p in paths))
    scopes = council.judge_scope(*names, *paths).scopes   # a scope's allowlist is for a council the owner starts
    reg, torn = common.read_registry()   # one read for every path: one torn between two would read as no scopes
    if torn:
        raise Refused("the scope registry does not read: no weekly council until it does")
    if scopes or any(common.fenced_scopes(p, reg or {}) for p in paths):
        raise Refused("a source is guarded or in a confidential scope: no weekly council reads it")
    return paths, names


def login_for(council, tool, harness, paths, prefer=None):
    """(the login HARNESS would run on for PATHS, the anchor first, or None; why it is None). A login short of room now is
    None, for one path too (account's bars are per repo). One that nobody names, that no tenant lets on the anchor, or that
    another path does not run on, is Refused, and so is a mismatch with no reason. S5 and S9 ask again at a start."""
    def pick(path, want):
        return council.fence.login_road.picked(PROVIDER[harness], path, tool, cached=True, prefer=want, notes=False)
    try:
        got = pick(paths[0], prefer)
    except ValueError as e:
        said = re.search(r"\((.*)\)$", str(e))
        if said and all(s.endswith(ROUTE) for s in said.group(1).split("; ")):   # every login's bar is the route
            raise Refused("no %s login runs on this anchor: %s" % (harness, said.group(1))) from e
        return None, str(e)
    if not got:
        raise Refused("no %s login is named for this anchor (account pick): an unproved one runs no council" % harness)
    for p in paths[1:]:
        try:
            theirs = pick(p, got["account"]) or {}
            said = "; ".join("%s: %s" % tuple(s) for s in theirs.get("skipped") or [])
        except ValueError as e:
            theirs, said = {}, str(e)
        if theirs.get("account") != got["account"]:
            why = re.search(r"(?:^|\(|; )%s: ([^;(]*)" % re.escape(got["account"]), said)
            if why and ROOM.search(why.group(1)):
                return None, "%s for %s: %s" % (got["account"], p, why.group(1).strip())
            raise Refused("%s does not run on %s, the %s login of this anchor" % (p, got["account"], harness))
    return got["account"], None


def settings(council, tool, paths, adapter, harness, model, effort, account):
    """What is asked and what would be sent, apart. ACCOUNT is a preference, as `harness run --account` takes it."""
    login, why = login_for(council, tool, harness, paths, account)
    as_sent = sent(adapter, harness, model, effort)
    return {"requested": {"model": model, "effort": effort, "account": account}, "why": why,
            "effective": {"model": as_sent[0], "effort": as_sent[1], "account": login}}


def lines(p):
    """The plan's effective settings, a line per model, for a dry run."""
    def said(s):
        e = s["effective"]
        return "%s, effort %s, login %s" % (e["model"], e["effort"] or "(its default)", e["account"] or "none now: " + s["why"])
    return ["model %d on %s: arm %s; as the pen %s" % (e["slot"], e["harness"], said(e["arm"]), said(e["pen"]))
            for e in p["entries"]]


# ---- S6: bounded parallel preparation, starts and stops --------------------------------------------------------------

class Budget:
    """One monotonic WEEKLY_CAP clock started before packet preparation."""

    def __init__(self, cap, started=None, shutdown_budget=SHUTDOWN_BUDGET):
        self.cap = float(cap)
        self.started = time.monotonic() if started is None else float(started)
        self.cap_end = self.started + self.cap
        self.arm_deadline = min(self.started + self.cap / 2.0, self.cap_end - shutdown_budget)

    def remaining(self, now=None):
        return max(0.0, self.cap_end - (time.monotonic() if now is None else now))

    def arm_left(self, now=None):
        return max(0.0, self.arm_deadline - (time.monotonic() if now is None else now))


@contextlib.contextmanager
def signal_latch():
    """Latch TERM, INT and HUP (keeping a HUP ignored at entry ignored); yields a callable returning True once latched."""
    caught = []
    previous = {s: signal.signal(s, lambda sig, _f: caught.append(sig))
                for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
                if s != signal.SIGHUP or signal.getsignal(s) != signal.SIG_IGN}
    try:
        yield lambda: bool(caught)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def _recheck_gone(pgid, base):
    """Distinguish a group that exited mid-check from one hidden from /proc or ps (or a synthetic test predicate)."""
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return bool(base(pgid)) if base is not None else False
    except OSError:
        return True
    return True


def group_alive(pgid, base=None):
    """Whether process group PGID has any non-zombie member left. Fails closed on permission or read errors."""
    if base is not None and not base(pgid):
        return False
    perm_denied = False
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return bool(base(pgid)) if base is not None else False
    except PermissionError:
        perm_denied = True
    except OSError:
        return True
    if os.path.isdir("/proc"):
        if perm_denied:
            return True
        target = str(pgid).encode("ascii")
        saw_pgid, unread = False, False
        try:
            with os.scandir("/proc") as entries:
                for entry in entries:
                    if not entry.name.isdigit():
                        continue
                    try:
                        with open("/proc/%s/stat" % entry.name, "rb") as fh:
                            raw = fh.read()
                    except (FileNotFoundError, ProcessLookupError):
                        continue
                    except OSError:
                        unread = True   # its group is unknown, even when the leader reads as a zombie
                        continue
                    idx = raw.rfind(b")")
                    if idx == -1:
                        unread = True
                        continue
                    fields = raw[idx + 2:].split()
                    if len(fields) < 3:
                        unread = True
                        continue
                    if len(fields) > 2 and fields[2] == target:
                        saw_pgid = True
                        if fields[0] not in (b"Z", b"X"):
                            return True
            return False if saw_pgid and not unread else _recheck_gone(pgid, base)
        except OSError:
            return True
    try:
        res = subprocess.run(["ps", "-ax", "-o", "pgid=,stat="], stdin=subprocess.DEVNULL, capture_output=True,
                             text=True, errors="replace", timeout=5, env=dict(os.environ, LC_ALL="C"))
        if res.returncode != 0:
            return True
        saw_pgid = False
        target = str(pgid)
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] == target:
                saw_pgid = True
                if not parts[1].startswith("Z"):
                    return True
        return False if saw_pgid else _recheck_gone(pgid, base)
    except (OSError, subprocess.SubprocessError):
        return True


def _group_left(pgid):
    return group_alive(pgid)


def _watch_ready(fd):
    if fd is None:
        return False
    try:
        return bool(select.select([fd], [], [], 0)[0])
    except (OSError, ValueError):
        return True


def _pid_ours(proc, birth):
    """True when PROC's group is proved ours, False when recycled to another process, None when unreadable."""
    import scope_arm
    import scope_owner
    if proc.poll() is None:
        return True
    if not birth:
        return None if scope_arm.alive(proc.pid) else True
    now = scope_owner.read_birth(proc.pid)
    if now:
        return now == birth
    return None if scope_arm.alive(proc.pid) else True


def _detached_ours(pid, birth):
    import scope_owner
    import scope_arm
    now = scope_owner.read_birth(pid) if birth else None
    if now:
        return now == birth
    return None if scope_arm.alive(pid) else True


def _prep_readers(claim):
    return [(name, w) for name, w in claim.record["writers"].items()
            if name.startswith("prepare-reader-") and w["state"] in ("intent", "running")]


def _finish_prep_writer(claim, gone, state, why):
    for name, _w in _prep_readers(claim):
        claim.finish_writer(claim.token, name, state="done" if gone else "uncertain", detail=why)
    claim.finish_writer(claim.token, "prepare", state=state if gone else "uncertain", detail=why)


def _stop_group(proc, birth, group_left, grace, budget, readers=()):
    """Stop PROC's process group with bounded two-stage escalation (SIGTERM -> SIGKILL). Returns (gone, why)."""
    now = time.monotonic()
    kill_end = min(now + max(0.0, budget), getattr(proc, "_aurora_cap_end", float("inf")),
                   getattr(proc, "_aurora_stop_end", float("inf")))
    proc._aurora_stop_end = kill_end
    grace_end = now + min(max(0.0, grace), max(0.0, kill_end - now) * 0.5)
    escalated = False

    groups = {w["pgid"]: w["birth"] for _name, w in readers if w["pgid"] is not None}
    groups[proc.pid] = birth
    reads, untold = Reads(), set(groups)

    def ours(pid):
        # A fork cannot poll its parent's child. Freeze the parent's unreaped-child proof before the read.
        status = proc.poll()
        child = SimpleNamespace(pid=proc.pid, poll=lambda: status)
        fn = (lambda: _pid_ours(child, birth)) if pid == proc.pid else (lambda: _detached_ours(pid, groups[pid]))
        return reads(("ours", pid), fn, kill_end, None)

    def signal_group(pid, sig):
        if ours(pid) is True:
            untold.discard(pid)
            try:
                os.killpg(pid, sig)
            except OSError:
                pass

    for pid in groups:
        signal_group(pid, signal.SIGTERM)
    while True:
        proc.poll()
        still = [pid for pid in groups
                 if ((pid == proc.pid and proc.poll() is None) or reads(("left", pid), lambda pid=pid: group_left(pid), kill_end, True))
                 and ours(pid) is not False]
        if not still:
            reads.close()
            return True, None
        now = time.monotonic()
        if not escalated and now >= grace_end:
            escalated = True
            for pid in still:
                signal_group(pid, signal.SIGKILL)
        elif escalated:
            for pid in still:
                signal_group(pid, signal.SIGKILL)
        else:
            for pid in untold.intersection(still):   # whose it is could not be read in time for the first word
                signal_group(pid, signal.SIGTERM)
        if now >= kill_end:
            if proc.poll() is None:   # our unreaped child, even when no status budget remains
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
            if not escalated:
                for pid in still:
                    signal_group(pid, signal.SIGKILL)
            reads.close()
            return False, "preparation groups %s may still run" % ", ".join(map(str, still))
        time.sleep(min(POLL_STEP, max(0.0, (kill_end if escalated else grace_end) - now)))


def _read_prep_result(out_path):
    import scope_arm
    try:
        data = json.loads(scope_arm.held(out_path))
    except FileNotFoundError:
        return {"state": "failed", "why": "packet preparation ended with no result", "packet": None}
    except (OSError, ValueError, TypeError) as e:
        return {"state": "failed", "why": "packet preparation result does not read (%s)" % type(e).__name__, "packet": None}
    if not isinstance(data, dict):
        return {"state": "failed", "why": "packet preparation result is malformed", "packet": None}
    if data.get("ok") and isinstance(data.get("packet"), dict):
        return {"state": "ok", "why": None, "packet": data["packet"]}
    return {"state": "refused", "why": str(data.get("why") or "packet preparation refused"), "packet": None}


def _close_proc_pipes(proc):
    for fh in (proc.stdin, proc.stdout, proc.stderr):
        if fh is not None:
            try:
                fh.close()
            except OSError:
                pass


def _register_prep_uncertain(claim, proc, birth):
    """Persist prepare pid/pgid/birth when an unconfirmed prep child could not be registered before failing."""
    cur = claim.record["writers"].get("prepare") or {}
    if proc is None or cur.get("pid") is not None:
        return
    if birth is None:
        prev_fn = claim._birth_fn
        claim._birth_fn = lambda _p: None
        try:
            claim.register_writer(claim.token, "prepare", proc.pid, pgid=proc.pid, birth=None)
        finally:
            claim._birth_fn = prev_fn
    else:
        claim.register_writer(claim.token, "prepare", proc.pid, pgid=proc.pid, birth=birth)


def _cleanup_prep(claim, proc, birth, gleft, grace, shutdown_budget, err):
    import scope_owner
    gone, uwhy = True, None
    if proc is not None:
        gone, uwhy = _stop_group(proc, birth, gleft, grace, shutdown_budget, _prep_readers(claim))
        _close_proc_pipes(proc)
    if isinstance(err, scope_owner.OwnerError):
        return
    try:
        if not gone:
            _register_prep_uncertain(claim, proc, birth)
            _finish_prep_writer(claim, False, "uncertain", uwhy)
        else:
            _finish_prep_writer(claim, True, "failed", str(err) or type(err).__name__)
    except scope_owner.OwnerError:
        return


def prepare_bounded(claim, scope, req, opening, run_dir, deadline, cancelled=lambda: False, *,
                    nested="", watch_fd=None, argv=None, grace=PREP_STOP_GRACE,
                    shutdown_budget=SHUTDOWN_BUDGET, group_left=None, cap_end=None):
    """Run packet preparation in a child session bounded externally by DEADLINE and CANCELLED."""
    import scope_arm
    gleft = group_left or _group_left
    if cap_end is not None:
        deadline = min(deadline, cap_end - shutdown_budget)
    aborted = lambda: bool(cancelled()) or _watch_ready(watch_fd)   # noqa: E731
    if aborted():
        return {"state": "stopped", "cancelled": True, "why": "stopped before packet preparation", "packet": None}
    if time.monotonic() >= deadline:
        return {"state": "failed", "cancelled": False, "why": "no time left to prepare the evidence", "packet": None}
    job_path = os.path.join(run_dir, "prep-job.json")
    out_path = os.path.join(run_dir, "prep-result.json")
    log_path = os.path.join(run_dir, "prep.log")
    job = {"scope": scope, "req": req, "opening": opening, "run_dir": run_dir, "nested": nested,
           "left": max(0.0, deadline - time.monotonic()), "out": out_path}
    try:
        scope_arm.publish(job_path, json.dumps(job))
    except OSError as e:
        return {"state": "refused", "cancelled": False, "why": "cannot write preparation job: %s" % e.strerror, "packet": None}
    claim.record_writer_intent(claim.token, "prepare", detail="packet preparation")
    cmd = (list(argv) if argv else [sys.executable, os.path.abspath(__file__), "--prepare"]) + [job_path]
    proc, birth = None, None
    try:
        try:
            with open(os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as log:
                proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, start_new_session=True)
            proc._aurora_cap_end = deadline + shutdown_budget if cap_end is None else cap_end
            birth = Reads().born(proc.pid, deadline, aborted)
            register_observed(claim, "register_writer", "prepare", proc.pid, pgid=proc.pid, birth=birth)
            if not aborted() and time.monotonic() < deadline:
                # The child can collect or write only after this identity is durable; send seconds, not our clock.
                proc.stdin.write((json.dumps({"go": deadline - time.monotonic()}) + "\n").encode())
                proc.stdin.flush()
        except OSError as e:
            gone, uwhy = True, None
            if proc is not None:
                gone, uwhy = _stop_group(proc, birth, gleft, grace, shutdown_budget)
                _close_proc_pipes(proc)
            if not gone:
                _register_prep_uncertain(claim, proc, birth)
                claim.finish_writer(claim.token, "prepare", state="uncertain", detail=uwhy)
                return {"state": "uncertain", "cancelled": bool(aborted()), "why": uwhy, "packet": None}
            claim.finish_writer(claim.token, "prepare", state="failed", detail="spawn failed")
            return {"state": "failed", "cancelled": bool(aborted()), "why": "packet preparation could not start: %s" % e.strerror, "packet": None}
        return _wait_prepare(claim, proc, birth, out_path, deadline, aborted, watch_fd, gleft, grace, shutdown_budget)
    except BaseException as err:   # cq: broad-except stop prep child before propagating any unexpected failure
        _cleanup_prep(claim, proc, birth, gleft, grace, shutdown_budget, err)
        raise


def _wait_prepare(claim, proc, birth, out_path, deadline, aborted, watch_fd, gleft, grace, shutdown_budget):
    stop_reason = None
    pending = b""
    while True:
        if aborted():
            stop_reason = "stopped"
            break
        now = time.monotonic()
        if now >= deadline:
            stop_reason = "timeout"
            break
        rlist = [proc.stdout] + ([watch_fd] if watch_fd is not None else [])
        step = min(POLL_STEP, max(0.0, deadline - now))
        ready, _, _ = select.select(rlist, [], [], step)
        if watch_fd is not None and watch_fd in ready:
            stop_reason = "stopped"
            break
        if proc.stdout in ready:
            chunk = os.read(proc.stdout.fileno(), 4096)
            if not chunk:
                break
            pending += chunk
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                try:
                    word = json.loads(line)
                except ValueError:
                    continue   # a peer's diagnostic is no lifecycle message
                if isinstance(word, dict) and type(word.get("reader")) is int and word["reader"] > 1:
                    name = "prepare-reader-%d" % len(_prep_readers(claim))
                    claim.record_writer_intent(claim.token, name, detail="detached packet reader")
                    register_observed(claim, "register_writer", name, word["reader"], pgid=word["reader"], birth=word.get("birth"))
                    if not aborted() and time.monotonic() < deadline:
                        try:
                            proc.stdin.write((json.dumps({"ack": word["reader"]}) + "\n").encode())
                            proc.stdin.flush()
                        except OSError:   # it ended meanwhile: the end of its own pipe, read next, says the rest
                            pass
            if len(pending) > 4096:
                raise ValueError("oversized preparation message")
    if stop_reason is None and not aborted() and time.monotonic() < deadline:
        exit_end = min(deadline, time.monotonic() + min(1.0, shutdown_budget))
        while proc.poll() is None and not aborted() and time.monotonic() < exit_end:
            time.sleep(min(POLL_STEP, max(0.0, exit_end - time.monotonic())))
        if not aborted() and time.monotonic() < deadline:
            gone, uwhy = _stop_group(proc, birth, gleft, min(0.2, grace), min(2.0, shutdown_budget), _prep_readers(claim))
            _close_proc_pipes(proc)
            if not gone:
                _finish_prep_writer(claim, False, "uncertain", uwhy)
                return {"state": "uncertain", "cancelled": bool(aborted()), "why": uwhy, "packet": None}
            got = _read_prep_result(out_path)
            _finish_prep_writer(claim, True, "done" if got["state"] == "ok" else "failed", got["why"])
            return dict(got, cancelled=False)
    was_cancel = stop_reason == "stopped" or aborted()
    gone, uwhy = _stop_group(proc, birth, gleft, grace, shutdown_budget, _prep_readers(claim))
    _close_proc_pipes(proc)
    if not gone:
        _finish_prep_writer(claim, False, "uncertain", uwhy)
        return {"state": "uncertain", "cancelled": bool(was_cancel), "why": uwhy, "packet": None}
    why = "stopped during packet preparation" if was_cancel else "packet preparation did not finish in time"
    _finish_prep_writer(claim, True, "failed", why)
    return {"state": "stopped" if was_cancel else "failed", "cancelled": bool(was_cancel), "why": why, "packet": None}


class _Slot:
    """Mutable supervision state for one launched arm."""

    def __init__(self, arm):
        self.arm = arm
        self.phase = "starting"   # starting | running | finishing | stopping | killing | settled
        self.fail_why = None
        self.stop_why = None
        self.grace_end = None
        self.kill_end = None
        self.finish_until = None
        self.escalate_at = None
        self.last_read = None   # until when the read begun after the last kill may still answer
        self.cleanup = None


class ArmSupervisor:
    """Supervise 2 or 3 scope_arm.Arm workers concurrently on one monotonic deadline with bounded parallel stops."""

    def __init__(self, council, claim, packet, deadline, cap_end=None, cancelled=lambda: False, *,
                 watch_fd=None, argv=None, grace=STOP_GRACE, shutdown_budget=SHUTDOWN_BUDGET):
        self.council, self.claim, self.packet = council, claim, packet
        self.cap_end = float(deadline) + shutdown_budget if cap_end is None else float(cap_end)
        self.deadline = min(float(deadline), self.cap_end - shutdown_budget)
        self.cancelled_fn, self.watch_fd, self.argv = cancelled, watch_fd, argv
        self.grace, self.shutdown_budget = float(grace), float(shutdown_budget)
        self.entries = list(packet["roster"]["entries"])
        self.slots, self.results, self.reads = {}, {}, Reads()
        self.cancel_seen, self.uncertain, self.stop_deadline, self._aborted_emergency = False, False, None, False

    def _cancelled(self):
        if not self.cancel_seen and (bool(self.cancelled_fn()) or _watch_ready(self.watch_fd)):
            self.cancel_seen = True
        return self.cancel_seen

    def _active(self):
        return [st for st in self.slots.values() if st.phase != "settled"]

    def _start_stop(self, st, now, *, why=None, stop_why=None, grace_end=None, kill_end=None):
        if st.phase == "settled":
            return
        if why is not None and st.fail_why is None:
            st.fail_why = why
        if stop_why is not None and st.stop_why is None:
            st.stop_why = stop_why
        if st.phase in ("starting", "running", "finishing"):
            st.arm.stop()
            st.phase = "stopping"
            st.grace_end = grace_end
            st.kill_end = kill_end
        else:
            st.grace_end = min(st.grace_end, grace_end)
            st.kill_end = min(st.kill_end, kill_end)

    def _stop_bounds(self, now):
        budget = self.shutdown_budget
        kill_end = min(self.cap_end, now + budget)
        if self.stop_deadline is not None:
            kill_end = min(self.stop_deadline, kill_end)
        rem = max(0.0, kill_end - now)
        grace_end = now + min(self.grace, rem * 0.6) if rem > 0 else kill_end
        return grace_end, kill_end

    def _stop_all(self, now, *, stop_why, is_cancel=False):
        grace_end, kill_end = self._stop_bounds(now)
        self.stop_deadline = kill_end
        for st in self._active():
            if not is_cancel and st.phase == "finishing" and st.arm.proc is not None and st.arm.proc.poll() is not None:
                st.finish_until = min(st.finish_until, kill_end)
                st.escalate_at = min(st.escalate_at, grace_end)
                continue
            self._start_stop(st, now, stop_why=stop_why, grace_end=grace_end, kill_end=kill_end)

    def _settle_slot(self, st, left, unknown, res=None):
        got = st.arm.finalize(left, unknown, why=st.fail_why, stop_why=st.stop_why, res=res, cleanup=False)
        st.phase = "settled"
        self.results[st.arm.slot] = got
        if got["state"] == "uncertain":
            self.uncertain = True
        elif not self.uncertain and not self._cancelled() and time.monotonic() < self.cap_end:
            self._start_cleanup(st)

    def _end(self):
        return self.cap_end if self.stop_deadline is None else min(self.cap_end, self.stop_deadline)

    def _probe(self, key, fn, default):
        return self.reads(key, fn, self._end(), default)

    def _start_cleanup(self, st):
        """Journal before release; never do a keychain call or tree walk in the supervision loop."""
        box, fence = st.arm.box, self.council.fence
        debts = [d for d in self.claim.record["debts"] if d["parent"] == st.arm.dir]
        if not debts:
            return
        name = "cleanup-%s" % st.arm.slot
        self.claim.record_writer_intent(self.claim.token, name, detail=box)
        try:
            st.cleanup = _Call(lambda: fence.drop_box(box, shared=True))
        except OSError as e:   # no fork now costs this box's cleanup, never the arms still running: its debt stays
            self.claim.finish_writer(self.claim.token, name, state="failed", detail="cleanup could not start: %s" % e.strerror)
            return
        try:
            register_observed(self.claim, "register_writer", name, st.cleanup.pid, pgid=st.cleanup.pid,
                              birth=self.reads.born(st.cleanup.pid, min(self._end(), time.monotonic() + PROBE_SLICE), self._cancelled))
            st.cleanup.release()
        except BaseException:   # cq: broad-except a failed registration must never release a cleanup writer
            st.cleanup.close()
            raise
        st.phase = "cleanup"
        st.kill_end = min(self.cap_end, time.monotonic() + min(self.shutdown_budget, 5.0))
        st.grace_end = max(time.monotonic(), st.kill_end - min(1.0, self.shutdown_budget * .25))

    def _advance_cleanup(self, st, now):
        name = "cleanup-%s" % st.arm.slot
        if self._cancelled() or now >= st.grace_end:
            st.cleanup.kill()
        pid, over = st.cleanup.pid, st.cleanup.poll()
        gone = over and not self._probe(("alive", pid), lambda: group_alive(pid), True)
        remaining = None
        if over:
            success = bool(st.cleanup.data) and not self._cancelled()
            # Checking all original and closed paths stays in an externally bounded read-only child too.
            def remnants():
                found = []
                with os.scandir(st.arm.dir) as entries:
                    for entry in entries:
                        if entry.name.startswith(os.path.basename(st.arm.box)):
                            info = entry.stat(follow_symlinks=False)
                            found.append((entry.path, info.st_dev, info.st_ino))
                return sorted(found)
            remaining = self._probe(("remnants", pid), remnants, None) if gone else None
        if over and (remaining is not None or now >= st.kill_end or time.monotonic() >= self._end()):
            if remaining is not None:
                for debt in list(self.claim.record["debts"]):
                    if debt["parent"] == st.arm.dir and not remaining:
                        self.claim.clear_debt(self.claim.token, debt["id"])
                # Closed remnants retain the pre-cleanup debt as well as their exact identities.
                for n, (path, dev, ino) in enumerate(remaining):
                    self.claim.record_debt(self.claim.token, "closed-%s-%d" % (st.arm.slot, n), "box", path,
                                           reason="cleanup incomplete", dev=dev, ino=ino, parent=st.arm.dir)
            state = "uncertain" if not gone else "done" if success and remaining == [] else "failed"
            self.claim.finish_writer(self.claim.token, name, state=state)
            self.uncertain |= not gone
        elif now < st.kill_end:
            return
        else:
            st.cleanup.kill()
            self.claim.finish_writer(self.claim.token, name, state="uncertain", detail="cleanup child may still run")
            self.uncertain = True
        st.cleanup.close()
        st.cleanup = None
        st.phase = "settled"

    def _on_pipe_event(self, st, now):
        import scope_arm
        st.arm.consume()
        if st.phase == "starting":
            if self.uncertain:
                grace_end, kill_end = self._stop_bounds(now)
                self._start_stop(st, now, why="no further starts after uncertain arm", grace_end=grace_end, kill_end=kill_end)
            elif st.arm.stopping:
                grace_end, kill_end = self._stop_bounds(now)
                self._start_stop(st, now, why="its worker sent a malformed message", grace_end=grace_end, kill_end=kill_end)
            elif not st.arm.said:
                grace_end, kill_end = self._stop_bounds(now)
                self._start_stop(st, now, why="its worker did not start", grace_end=grace_end, kill_end=kill_end)
            elif st.arm.ready and not self._cancelled() and time.monotonic() < self.deadline:
                why = st.arm.release()
                if not why:
                    st.phase = "running"
                else:
                    grace_end, kill_end = self._stop_bounds(now)
                    self._start_stop(st, now, why=why, grace_end=grace_end, kill_end=kill_end)
        elif st.phase == "running":
            if st.arm.stopping:
                t = time.monotonic()
                grace_end, kill_end = self._stop_bounds(t)
                self._start_stop(st, t, why="its worker sent a malformed message", grace_end=grace_end, kill_end=kill_end)
            elif not st.arm.said:
                t = time.monotonic()
                if self._cancelled() or t >= self.deadline or st.arm.late:
                    if t >= self.deadline:
                        st.arm.late = True
                    grace_end, kill_end = self._stop_bounds(t)
                    stop_why = "stopped by signal" if self._cancelled() else "stopped at halfway deadline"
                    self._start_stop(st, t, stop_why=stop_why, grace_end=grace_end, kill_end=kill_end)
                else:
                    st.phase = "finishing"
                    st.finish_until = t + scope_arm.ENDED
                    st.escalate_at = t + scope_arm.ENDED / 2.0

    def _pump_fds(self, wait):
        active = self._active()
        fd_map = {st.arm.proc.stdout: st for st in active if st.arm.said and st.arm.proc and st.arm.proc.stdout}
        rlist = list(fd_map)
        watch = self.watch_fd if self.watch_fd is not None and not self.cancel_seen else None
        if watch is not None:
            rlist.append(watch)
        if not rlist:
            if wait > 0:
                time.sleep(wait)
            return
        ready, _, _ = select.select(rlist, [], [], max(0.0, wait))
        if watch is not None and watch in ready:
            self.cancel_seen = True
        now = time.monotonic()
        for fh in ready:
            if fh in fd_map:
                self._on_pipe_event(fd_map[fh], now)

    def _finish_late(self, st, now):
        """Past finish_until: one last kill, then a Codex record read begun after it, waited for across ticks."""
        import scope_arm
        if st.last_read is None:
            if st.arm.proc.poll() is None:
                st.arm.stopping = st.arm.killed = True
            st.arm.slay()
            st.arm.unask()
            st.last_read = min(self._end(), now + scope_arm.APART)
        res = st.arm.result()
        well = res.get("state") == "ok" and not st.arm.stopping and not st.arm.late
        unknown = None if well else st.arm.apart()
        if not well and st.arm.asking and time.monotonic() < min(st.last_read, self._end()):
            return
        self._settle_slot(st, st.arm.left(), unknown, res=res)

    def _advance_slot(self, st, now):
        if st.phase == "cleanup":
            self._advance_cleanup(st, now)
            return
        st.arm.tend()
        if st.phase == "starting":
            if self.uncertain:
                grace_end, kill_end = self._stop_bounds(now)
                self._start_stop(st, now, why="no further starts after uncertain arm", grace_end=grace_end, kill_end=kill_end)
            elif st.arm.stopping:
                grace_end, kill_end = self._stop_bounds(now)
                self._start_stop(st, now, why="its worker sent a malformed message", grace_end=grace_end, kill_end=kill_end)
            elif not st.arm.said:
                grace_end, kill_end = self._stop_bounds(now)
                self._start_stop(st, now, why="its worker did not start", grace_end=grace_end, kill_end=kill_end)
            elif st.arm.ready and not self._cancelled() and now < self.deadline:
                why = st.arm.release()
                if not why:
                    st.phase = "running"
                    return
                grace_end, kill_end = self._stop_bounds(now)
                self._start_stop(st, now, why=why, grace_end=grace_end, kill_end=kill_end)
            elif now >= st.arm.start_until:
                grace_end, kill_end = self._stop_bounds(now)
                self._start_stop(st, now, why="its worker did not start", grace_end=grace_end, kill_end=kill_end)
        elif st.phase == "finishing":
            ended = st.arm.proc.poll() is not None
            if ended and now < st.finish_until:
                res = st.arm.result()
                well = res.get("state") == "ok" and not st.arm.stopping and not st.arm.late
                unknown = None if well else st.arm.apart()
                left = st.arm.left()
                if not left and not unknown:
                    self._settle_slot(st, left, unknown, res=res)
                    return
            if now >= st.finish_until:
                self._finish_late(st, now)
            elif now >= st.escalate_at:
                if not ended:
                    st.arm.stopping = st.arm.killed = True
                    st.arm.apart()
                st.arm.slay()
        elif st.phase == "stopping":
            self._advance_stopping(st, now)
        elif st.phase == "killing":
            self._advance_killing(st, now)

    def _drain_nonblocking(self, arm):
        while arm.said and arm.proc and arm.proc.stdout and select.select([arm.proc.stdout], [], [], 0)[0]:
            arm.consume()

    def _advance_stopping(self, st, now):
        ended = st.arm.proc is None or st.arm.proc.poll() is not None   # looked at first: a worker that ends later may
        unknown = st.arm.apart()   # have started a Codex this read missed. Asked from the first tick, while its wrapper lives
        if ended:
            self._drain_nonblocking(st.arm)
            if not st.arm.said:
                left = st.arm.left()
                if not left and not unknown:
                    self._settle_slot(st, left, unknown)
                    return
        if now >= st.grace_end:
            st.arm.killed = True
            st.arm.slay()
            st.phase = "killing"
            self._advance_killing(st, now)

    def _advance_killing(self, st, now):
        ended = st.arm.proc is None or st.arm.proc.poll() is not None
        if ended:
            self._drain_nonblocking(st.arm)
        unknown = st.arm.apart()
        left = st.arm.left()
        if ended and (st.arm.proc is None or not st.arm.said) and not left and not unknown:
            self._settle_slot(st, left, unknown)
            return
        if now >= st.kill_end:
            st.arm.slay()
            self._drain_nonblocking(st.arm)
            if st.arm.proc:
                st.arm.proc.poll()
            if not ended:   # that answer was from before the worker's end
                unknown = st.arm.apart()
            left = st.arm.left()
            self._settle_slot(st, left, unknown)
        else:
            st.arm.slay()

    def _next_wait(self, now):
        marks = [now + POLL_STEP]
        for st in self._active():
            if st.phase == "starting":
                marks.append(min(st.arm.start_until, self.deadline))
            elif st.phase == "running":
                marks.append(self.deadline)
            elif st.phase == "finishing":
                marks.append(st.last_read or (min(st.finish_until, self.deadline) if now < self.deadline else st.finish_until))
            elif st.phase == "stopping":
                marks.append(st.grace_end)
            elif st.phase == "killing":
                marks.append(st.kill_end)
            elif st.phase == "cleanup":
                marks.append(st.kill_end)
        return max(0.0, min(marks) - now)

    def _emergency_kill_all(self):
        """Record refused a write: kill all live arms concurrently without touching claim."""
        import scope_arm
        self._aborted_emergency = True
        end = min(self.cap_end, time.monotonic() + min(self.shutdown_budget, scope_arm.ENDED))
        self.stop_deadline = end
        active = self._active()
        for st in active:
            if st.cleanup:
                st.cleanup.kill()
            st.arm.stopping = st.arm.killed = True
            st.arm.apart()
            st.arm.slay()
        while active and time.monotonic() < end:
            still = []
            for st in active:
                st.arm.tend()
                stuck = bool(st.cleanup) and not st.cleanup.poll()
                if stuck:
                    st.cleanup.kill()
                self._drain_nonblocking(st.arm)
                if st.arm.proc:
                    st.arm.proc.poll()
                unknown = st.arm.apart()
                left = st.arm.left()
                if left:
                    st.arm.slay()
                    left = st.arm.left()
                if stuck or (st.arm.proc and st.arm.proc.poll() is None) or left or unknown:
                    still.append(st)
            active = still
            if active:
                time.sleep(min(POLL_STEP, max(0.0, end - time.monotonic())))
        for st in active:
            st.arm.apart()
            st.arm.slay()
        for st in self._active():
            if st.cleanup:
                st.cleanup.close()
            st.arm.close_pipes()

    def shutdown(self, budget=None):
        """Externally triggered concurrent bounded shutdown of any still-active arms."""
        import scope_owner
        if self._aborted_emergency or not self._active():
            return
        self.cancel_seen = True
        if budget is not None:
            self.shutdown_budget = min(self.shutdown_budget, max(0.0, float(budget)))
        try:
            self._stop_all(time.monotonic(), stop_why="stopped by supervisor", is_cancel=True)
            self._drive_loop()
        except scope_owner.OwnerError:
            self._emergency_kill_all()
            raise

    def _drive_loop(self):
        while self._active():
            now = time.monotonic()
            if self._cancelled():
                self._stop_all(now, stop_why="stopped by signal", is_cancel=True)
            elif now >= self.deadline:
                self._stop_all(now, stop_why="stopped at halfway deadline", is_cancel=False)
            self._pump_fds(self._next_wait(now))
            now = time.monotonic()
            if self._cancelled():
                self._stop_all(now, stop_why="stopped by signal", is_cancel=True)
            elif now >= self.deadline:
                self._stop_all(now, stop_why="stopped at halfway deadline", is_cancel=False)
            for st in list(self._active()):
                self._advance_slot(st, now)

    def _launch_all(self):
        import scope_arm
        for entry in self.entries:
            if self._cancelled() or time.monotonic() >= self.deadline or self.uncertain:
                break
            if self._active():
                self._pump_fds(0.0)
                now = time.monotonic()
                for st in list(self._active()):
                    self._advance_slot(st, now)
                if self._cancelled() or now >= self.deadline or self.uncertain:
                    break
            arm = scope_arm.Arm(self.council, self.claim, self.packet, entry, self.deadline, self._cancelled, argv=self.argv)
            arm.probe = self._probe
            try:
                arm.launch()
            except Refused as e:
                was_cancel = self._cancelled()
                self.results[entry["slot"]] = {"slot": entry["slot"], "state": "stopped" if was_cancel else "refused",
                                               "why": str(e), "paper": None, "sha": None, "record": {}}
                if was_cancel or time.monotonic() >= self.deadline:
                    break
                continue
            if arm.start_why:
                if arm.proc is not None:
                    st = _Slot(arm)
                    self.slots[entry["slot"]] = st
                    now = time.monotonic()
                    grace_end, kill_end = self._stop_bounds(now)
                    self._start_stop(st, now, why=arm.start_why, grace_end=grace_end, kill_end=kill_end)
                else:
                    self.results[entry["slot"]] = arm.finalize([], None, why=arm.start_why)
                continue
            self.slots[entry["slot"]] = _Slot(arm)

    def run(self):
        """Launch and supervise all roster entries on one deadline; return per-slot terminal outcomes."""
        import scope_owner
        try:
            if self.claim.record["scratch"]["state"] == "reserved":
                if not self._cancelled() and time.monotonic() < self.deadline:
                    open_root_bounded(self.council, self.claim, self.deadline, self.cap_end,
                                      self._cancelled, self.shutdown_budget)
            if any(e["harness"] == "codex" for e in self.entries):
                import scope_arm
                try:   # once here: each forked read of its record would load harness again
                    scope_arm.codex_adapter()
                except (Exception, SystemExit):   # cq: broad-except a peer that does not load is said by the read itself
                    pass
            self._launch_all()
            self._drive_loop()
        except scope_owner.OwnerError:
            self._emergency_kill_all()
            raise
        except BaseException:   # cq: broad-except stop active arms before propagating any unexpected failure
            try:
                self.shutdown()
            except BaseException:   # cq: broad-except fall back to emergency kill if bounded shutdown fails
                self._emergency_kill_all()
            raise
        finally:
            self.reads.close()
        for entry in self.entries:
            if entry["slot"] not in self.results:
                why = ("stopped before it started" if self.cancel_seen
                       else "no further starts after uncertain arm" if self.uncertain
                       else "no time left on the pass's clock")
                self.results[entry["slot"]] = {"slot": entry["slot"], "state": "stopped" if self.cancel_seen else "refused",
                                               "why": why, "paper": None, "sha": None, "record": {}}
        results = [self.results[e["slot"]] for e in self.entries]
        uncertain = self.uncertain or any(r["state"] == "uncertain" for r in results)
        state = "uncertain" if uncertain else ("stopped" if self.cancel_seen else "done")
        return {"state": state, "cancelled": self.cancel_seen, "uncertain": uncertain,
                "results": results, "remaining": max(0.0, self.cap_end - time.monotonic())}


def run_arms(council, claim, packet, deadline, cap_end=None, cancelled=lambda: False, **kw):
    """Convenience entry: supervise PACKET's arms to DEADLINE and return their separate terminal outcomes."""
    return ArmSupervisor(council, claim, packet, deadline, cap_end=cap_end, cancelled=cancelled, **kw).run()


def run_council(council, claim, scope, req, opening, cap, *, cancelled=lambda: False, nested="",
                watch_fd=None, prep_argv=None, arm_argv=None, grace=STOP_GRACE,
                prep_grace=PREP_STOP_GRACE, shutdown_budget=SHUTDOWN_BUDGET, started=None):
    """Run bounded packet preparation and parallel arms on one monotonic WEEKLY_CAP clock."""
    budget = Budget(cap, started=started, shutdown_budget=shutdown_budget)
    aborted = lambda: bool(cancelled()) or _watch_ready(watch_fd)   # noqa: E731
    if claim.record["scratch"]["state"] == "reserved":
        if aborted():
            return {"state": "stopped", "cancelled": True, "uncertain": False, "why": "stopped before scratch root",
                    "packet": None, "results": [], "remaining": budget.remaining(),
                    "started": budget.started, "cap_end": budget.cap_end, "arm_deadline": budget.arm_deadline}
        if budget.arm_left() <= 0:
            return {"state": "failed", "cancelled": False, "uncertain": False, "why": "no time left on the pass's clock",
                    "packet": None, "results": [], "remaining": budget.remaining(),
                    "started": budget.started, "cap_end": budget.cap_end, "arm_deadline": budget.arm_deadline}
        open_root_bounded(council, claim, budget.arm_deadline, budget.cap_end, aborted, shutdown_budget)
    claim.set_phase(claim.token, "preparing")
    prep = prepare_bounded(claim, scope, req, opening, claim.scratch_root, budget.arm_deadline,
                           cancelled=cancelled, nested=nested, watch_fd=watch_fd, argv=prep_argv,
                           grace=prep_grace, shutdown_budget=shutdown_budget,
                           cap_end=budget.cap_end,
                           group_left=lambda g: group_alive(g, council.group_left))
    if prep["state"] != "ok":
        return {"state": prep["state"], "cancelled": bool(prep.get("cancelled") or aborted()),
                "uncertain": prep["state"] == "uncertain", "why": prep["why"], "packet": None, "results": [],
                "remaining": budget.remaining(), "started": budget.started, "cap_end": budget.cap_end,
                "arm_deadline": budget.arm_deadline}
    if aborted() or budget.arm_left() <= 0:
        was_cancel = aborted()
        why = "stopped after packet preparation" if was_cancel else "no time left after packet preparation"
        results = [{"slot": e["slot"], "state": "stopped" if was_cancel else "refused",
                    "why": why, "paper": None, "sha": None, "record": {}}
                   for e in prep["packet"]["roster"]["entries"]]
        return {"state": "stopped" if was_cancel else "failed", "cancelled": was_cancel, "uncertain": False,
                "why": why, "packet": prep["packet"], "results": results, "remaining": budget.remaining(),
                "started": budget.started, "cap_end": budget.cap_end, "arm_deadline": budget.arm_deadline}
    claim.set_phase(claim.token, "arms")
    out = run_arms(council, claim, prep["packet"], budget.arm_deadline, cap_end=budget.cap_end,
                   cancelled=cancelled, watch_fd=watch_fd, argv=arm_argv, grace=grace,
                   shutdown_budget=shutdown_budget)
    return dict(out, packet=prep["packet"], why=None, started=budget.started,
                cap_end=budget.cap_end, arm_deadline=budget.arm_deadline)


class _PrepStopped(BaseException):
    """Raised on SIGTERM inside _prepare_main so scope_packet's finally kills reader groups without except catching it."""


def _own_pipes():
    """The owner's two pipes on descriptors no child gets, for a peer's print is no word to the owner, and what a peer leaves
    running must not hold them open. Returns where words to the owner go."""
    sys.stdin, words = os.fdopen(os.dup(0)), os.fdopen(os.dup(1), "w")
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    os.dup2(2, 1)
    os.close(null)
    return words


def _prepare_main(job_path, words=None):
    """Child entry for prepare_bounded: install SIGTERM -> _PrepStopped so scope_packet's finally kills reader groups."""
    def on_term(_sig, _frame):
        raise _PrepStopped()
    signal.signal(signal.SIGTERM, on_term)
    try:
        go = json.loads(sys.stdin.readline(4097) or "null")
        if (not isinstance(go, dict) or set(go) != {"go"} or type(go["go"]) not in (int, float)
                or not 0 < go["go"] < float("inf")):
            raise _PrepStopped()
    except (_PrepStopped, ValueError, TypeError):
        return 143
    import find_core
    find_core.require()
    import common
    import scope_arm
    import scope_packet
    import scope_owner
    try:
        with open(job_path, encoding="utf-8") as fh:
            job = json.load(fh)
        end = time.monotonic() + go["go"]
        def journal_reader(p):
            print(json.dumps({"reader": p.pid, "birth": scope_owner.read_birth(p.pid)}), file=words, flush=True)
            if json.loads(sys.stdin.readline() or "null") != {"ack": p.pid}:
                raise _PrepStopped()
        scope_packet.READER_WATCH = journal_reader
        ev_path = common.tool("evolve")
        if not ev_path:
            scope_arm.publish(job["out"], json.dumps({"ok": False, "why": "evolve is not installed here"}))
            return 0
        ev = common.load_source("evolve", str(ev_path))
        try:
            packet = scope_packet.prepare(common, ev, job["scope"], job["req"], job["opening"], job["run_dir"],
                                          job.get("nested", ""), left=lambda: max(0.0, end - time.monotonic()))
            scope_arm.publish(job["out"], json.dumps({"ok": True, "packet": packet}))
        except (Refused, scope_packet.Refused) as e:
            scope_arm.publish(job["out"], json.dumps({"ok": False, "why": str(e)}))
        return 0
    except _PrepStopped:
        return 143


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--prepare":
    sys.exit(_prepare_main(sys.argv[2], _own_pipes()))
