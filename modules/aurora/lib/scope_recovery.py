"""Recovery of a scope whose weekly council's owner died (council-pass-redo S7), from its owner record alone: no config, day
or roster is read, so a switch to one model changes nothing here.

    scope_recovery.py recover <scope>     0 no mark, or settled and gone; 1 held, the mark stays; 3 an owner still lives;
                                          143 told to stop. The state on stdout, private reasons on stderr.
    scope_recovery.py show <scope>        the mark, for the owner alone
    scope_recovery.py release <scope> --mark ID --why TEXT      the mark gone on the owner's word, and nothing else

`recover` works in three parts, each on the record before the next: what the dead owner left running is stopped (`stop`), its
private scratch is erased (`clean`), the record goes last. A process is signalled only where its number still has the
birth on the record; one that cannot be told from another, or a group with no leader left, is waited for and then kept as
`uncertain`. Nothing is erased while one is. Only the scratch root goes, and only where it is the very folder the record
names. No proof is asked, no Git is run and nothing outside that root is written, moved or removed, whatever stands there.

`show` and `release` refuse an unattended caller. `release` erases no scratch: it says what it leaves.
"""
import argparse
import calendar
import contextlib
import hashlib
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import time

import find_core

find_core.require()
import common  # noqa: E402
import scope_arm  # noqa: E402
import scope_council  # noqa: E402
import scope_owner as owner  # noqa: E402

JUDGE = 10.0    # seconds to tell whether the old owner and its record writers ended
LOOK = 1.0      # one handle's step may take, its reads bounded further by Reads
CLEAN = 120.0   # and to erase the scratch
CODEX_SLACK = 3600.0   # seconds before the claim that harness's Codex records are read from
CLEANUP = "cleanup-root"
EXITS = {"clear": 0, "settled": 0, "held": 1, "busy": 3}


class Kept(Exception):
    """Why the mark stays."""


class Lives(Exception):
    """Who still owns the scope."""


def load_council():
    path = common.tool("council")
    if not path:
        raise Kept("council is not installed here, and its boxes are its own to remove")
    try:
        return common.load_source("council", str(path))
    except (Exception, SystemExit) as e:   # cq: broad-except a peer that does not load leaves the scratch and the mark as they are
        raise Kept("council does not load here (%s)" % type(e).__name__) from e


def scratch_writer(name):
    """Whether writer NAME makes or removes scratch alone. Each waits at a gate until it is on the record, and may be
    stopped; any other may be writing a real record, and is never signalled."""
    return name in ("root", "prepare") or name.startswith(("prepare-reader-", "cleanup-"))


# ---- what still runs -------------------------------------------------------------------------------------------------

def individual_status(pid):
    """Observe an identity-matching process individually, retaining uncertainty when its status cannot be read."""
    try:
        res = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], stdin=subprocess.DEVNULL, capture_output=True,
                             text=True, errors="replace", timeout=5, env=dict(os.environ, LC_ALL="C"))
    except (OSError, subprocess.SubprocessError):
        return "unread"
    words = res.stdout.split()
    if res.returncode or len(words) != 1:
        return "unread"
    return "gone" if words[0].startswith(("Z", "X")) else "ours"


def look(pid, pgid, birth):
    """What became of PID, recorded with BIRTH: "ours" (it runs), "gone" (it and group PGID ended) or "unread"."""
    if not scope_arm.alive(pid):
        # the group's members may be its own, or another's that took the number since: nothing says which
        return "unread" if pgid and scope_council.group_alive(pgid) else "gone"
    now = owner.read_birth(pid)
    if not now or not birth or now.startswith("proc:") != birth.startswith("proc:"):   # /proc's and ps's words for one birth differ
        return "unread"
    if now == birth:
        if pgid is None:
            return individual_status(pid)
        return "ours" if pgid != pid or scope_council.group_alive(pgid) else "gone"   # a zombie alone runs nothing
    # another process has the number, which no system gives again while a group of that number has a member
    return "unread" if pgid not in (None, pid) and scope_council.group_alive(pgid) else "gone"


class Process:
    """One recorded process and its group. A handle: `step(until, sig)` never waits, sends SIG where that is proved safe
    (None: only looks) and answers (whether it ended, why not). Scope_pen's (S9) has the same form.

    SEEN: this run found it to be the recorded one. A group whose leader ends after that is still its own while it has a
    member, for no system gives its number away till then. LAST: the newest look taken, by its number. Reads may give one
    answer twice, and a signal sent on the second could meet another process: each look is good for one signal. ENDED: it was
    seen gone, and is not asked about again."""

    def __init__(self, reads, pid, pgid, birth):
        self.reads, self.pid, self.pgid, self.birth = reads, pid, pgid, birth
        self.sent, self.seen, self.ended, self.asked, self.last = None, False, False, 0, 0

    def step(self, until, sig=None):
        if self.ended:
            return True, None
        self.asked += 1
        n, seen = self.asked, self.seen and self.pgid == self.pid

        def read():
            got = look(self.pid, self.pgid, self.birth)
            if got == "unread" and seen and not scope_arm.alive(self.pid) and scope_council.group_alive(self.pgid):
                got = "ours"
            return got, n
        got, at = self.reads(("look", id(self)), read, until, ("unread", 0))
        fresh, self.last = at > self.last, max(at, self.last)
        if got == "gone":
            self.ended = True
            return True, None
        self.seen = self.seen or got == "ours"
        if got == "ours" and fresh and sig and (sig != self.sent or sig == signal.SIGKILL):
            self.sent = sig
            with contextlib.suppress(OSError):
                (os.killpg if self.pgid == self.pid else os.kill)(self.pid, sig)
        return False, "process %d %s" % (self.pid, "still runs" if got == "ours" else "cannot be told from another's")


def codex_record(council_id, since, runs):
    """scope_arm.codex_groups, bar that a folder or a record that does not read raises: harness's own reader takes either
    for no run. RUNS: the HARNESS_RUNS_DIR the worker had. For a forked read alone, whose environment is its own."""
    os.environ.pop("HARNESS_RUNS_DIR", None)
    if runs:
        os.environ["HARNESS_RUNS_DIR"] = runs
    adapter, horizon = scope_arm.codex_adapter(), max(CODEX_SLACK, time.time() - since)
    folder, records = adapter._runs_dir(), []
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if name.startswith("codex-") and name.endswith(".json") and os.path.getmtime(path) >= time.time() - horizon:
            rec = adapter._load(path)
            if rec is None:
                raise OSError("%s does not read" % path)
            if rec.get("mode") == "research":
                records.append(rec)
    found, more = scope_arm.codex_groups(council_id, horizon, records=records)
    # a run its wrapper never closed, whose leader ended: what is left of its group runs on, and nothing proves whose it is
    orphaned = any(rec.get("council") == council_id and not rec.get("ended") and isinstance(rec.get("pid"), int) and rec["pid"] > 0
                   and not scope_arm.alive(rec["pid"]) and scope_council.group_alive(rec["pid"]) for rec in records)
    return found, more or orphaned


class Worker:
    """An arm's worker, the groups it told of, and for Codex those harness's own record names."""

    def __init__(self, reads, doc, w, persist=None):
        self.reads, self.pid, self.until, births = reads, w["pid"], None, w.get("detached_births") or {}
        self.persist, self.saved = persist, {g: births.get(str(g)) for g in w["detached_groups"]}
        self.parts = {w["pid"]: Process(reads, w["pid"], w["pgid"], w["birth"])}
        self.parts.update((g, Process(reads, g, g, births.get(str(g)))) for g in w["detached_groups"])
        self.council = "%s:arms" % os.path.basename(doc["scratch"]["root"]) if w.get("harness") == "codex" else None
        self.since = calendar.timegm(time.strptime(doc["created_at"], "%Y-%m-%dT%H:%M:%SZ")) - CODEX_SLACK
        self.alone, self.known, self.runs = False, not self.council, w.get("runs")

    def codex(self):
        """Why harness's record leaves a doubt, or None. Asked anew once the rest ended: nothing can start a Codex then."""
        def read():
            found, more = codex_record(self.council, self.since, self.runs)
            return [(g, owner.read_birth(g)) for g in sorted(found)], more
        got = self.reads(("codex", self.pid, self.alone), read, self.until, None)
        if got is None:
            return "harness's record of its Codex run does not read"
        changed = {g: born for g, born in got[0] if g not in self.saved or (not self.saved[g] and born)}
        if changed:
            if self.persist is None:
                raise Kept("Codex group discovery needs a durable worker record")
            self.persist(changed)   # before even the wrapper is signalled; a second crash must retain these identities
            self.saved.update(changed)
        self.known = True
        for g, born in got[0]:   # harness proved whose these are as it was asked
            part = self.parts.setdefault(g, Process(self.reads, g, g, born))
            if born and not part.birth:
                part.birth, part.ended = born, False
        return "its Codex run may still start or go on" if got[1] else None

    def step(self, until, sig=None):
        self.until = until
        doubt = self.codex() if self.council else None   # before the wrapper goes: it says whose child Codex is
        sig = sig if self.known or sig == signal.SIGKILL else None
        why = [w for ended, w in [p.step(until, sig) for p in self.parts.values()] if not ended]
        fresh, self.alone = self.alone or not self.council, not why
        if not why and not doubt and not fresh:
            doubt = "harness's record is asked once more"
        return not why and not doubt, "; ".join(why + [doubt] * bool(doubt)) or None


class Unknown:
    """A handle nothing here can follow."""

    def __init__(self, why):
        self.why = why

    def step(self, _until, _sig=None):
        return False, self.why


class Never:
    """One recorded before it was started, whose gate opens only once its number is on the record and whose owner is dead,
    or one of an earlier boot."""

    def step(self, _until, _sig=None):
        return True, None


def check_recovery(until, cancelled):
    if cancelled():
        raise Kept("stopped before recovery continued")
    if time.monotonic() >= until:
        raise Kept("recovery shutdown deadline exhausted")


def boot_at(reads, until, cancelled):
    """One boot observation, including an unreadable answer, through an externally bounded cancellable probe."""
    while True:
        check_recovery(until, cancelled)
        got = reads("recovery-boot", lambda: [owner.read_boot()], until, None)
        check_recovery(until, cancelled)
        if got is not None:
            return got[0]
        time.sleep(min(scope_council.POLL_STEP, max(0, until - time.monotonic())))


def handles(doc, reads, pen=None, *, boot=owner.BOOT_UNREAD, until=None, cancelled=lambda: False, claim=None):
    """{(kind, key): handle} of all that DOC's owner left active. PEN: (reads, entry) -> the pen's handle, S9's."""
    until = time.monotonic() + scope_council.SHUTDOWN_BUDGET if until is None else until
    boot = boot_at(reads, until, cancelled) if boot is owner.BOOT_UNREAD else boot
    out = {}
    for kind in ("writers", "workers"):
        for key, w in doc[kind].items():
            check_recovery(until, cancelled)
            if w["state"] not in owner.ACTIVE_STATES:
                continue
            if owner.rebooted(doc, w, boot=boot):
                out[kind, key] = Never()
            elif w["pid"] is None:
                gated = w["state"] == "intent" and (kind == "workers" or scratch_writer(key))
                out[kind, key] = Never() if gated else Unknown("its process was never recorded")
            else:
                def persist(births, key=key):
                    claim.reconcile(claim.token, "workers", key, "uncertain", "Codex groups discovered during recovery",
                                    detached_groups=births, detached_births=births)
                out[kind, key] = (Worker(reads, doc, w, persist if claim else None) if kind == "workers"
                                 else Process(reads, w["pid"], w["pgid"], w["birth"]))
    if doc["pen"] and doc["pen"]["state"] in owner.ACTIVE_STATES:
        check_recovery(until, cancelled)
        out["pen", None] = (Never() if owner.rebooted(doc, boot=boot) else pen(reads, doc["pen"]) if pen
                            else Unknown("nothing here reads the pen's run"))
    check_recovery(until, cancelled)
    return out


def stop(todo, seconds, cancelled=lambda: False, *, until=None):
    """TODO's handles ended side by side in about SECONDS: asked first, made to from half-way through what is left of it.
    {key: why} of those that may go on."""
    now = time.monotonic()
    end = now + seconds if until is None else min(until, now + seconds)
    grace_end = now + (end - now) / 2
    left = {key: handle for key, handle in todo.items() if not isinstance(handle, Never)}   # told to stop or not, these ended
    why = {key: "termination has not been proved" for key in left}
    while True:
        now = time.monotonic()
        if now >= end or cancelled():
            return why   # keep the last observed doubt; no final read gets a fresh budget
        sig = signal.SIGKILL if now >= grace_end else signal.SIGTERM
        why = {}
        for key, handle in left.items():
            try:
                ended, said = handle.step(min(end, time.monotonic() + LOOK), sig)
            except (Kept, owner.OwnerError, OSError) as e:
                # A failed discovery write grants no signal authority. Keep this handle uncertain for the whole
                # attempt, but still stop the others whose identities were already durably recorded.
                said = "shutdown could not be verified: %s" % e
                left[key], ended = Unknown(said), False
            if not ended:
                why[key] = said
        left = {k: left[k] for k in why}
        if not left:
            return why
        time.sleep(min(scope_council.POLL_STEP, max(0, end - time.monotonic())))


def refuse_living(doc, reads, cancelled, *, boot, until):
    """Lives where the old owner's shell, its supervisor or a writer of real records runs, Kept where that cannot be told."""
    them = [("its shell", doc["shell"], None), ("its supervisor", doc["supervisor"], None)]
    for key, w in doc["writers"].items():
        if w["state"] in owner.ACTIVE_STATES and not scratch_writer(key):
            if owner.rebooted(doc, w, boot=boot):
                continue
            if w["pid"] is None:
                raise Kept("writer %s may have started, and its process was never recorded" % key)
            them.append(("writer %s" % key, w, w["pgid"]))
    end = min(until, time.monotonic() + JUDGE)
    for name, who, pgid in them:
        if owner.rebooted(doc, who, boot=boot):
            continue
        while True:
            if cancelled():
                raise Kept("stopped before recovery continued")
            got = reads(("owner", name), lambda who=who, pgid=pgid: look(who["pid"], pgid, who["birth"]), end, "unread")
            if got != "unread" or time.monotonic() >= end:
                break
            time.sleep(scope_council.POLL_STEP)
        if got == "ours":
            raise Lives("%s, process %d, still runs" % (name, who["pid"]))
        if got == "unread":
            raise Kept("%s, process %d, cannot be told from another's" % (name, who["pid"]))


# ---- the scratch -----------------------------------------------------------------------------------------------------

def is_box(name):
    return name == "box" or name.startswith("box.closed-")


def boxes(root):
    """[(path, its lstat)] of every box in ROOT, one closed and not removed too. An unread folder raises; so does a link
    where council's own removal, which follows one there, looks for a box."""
    out, level = [], [root]
    for _ in range(2):   # <root>/<phase>/<slot>
        below = []
        for d in level:
            with os.scandir(d) as entries:
                for e in entries:
                    if e.is_symlink():
                        raise owner.OwnerError("%s is a link" % e.path)
                    if e.is_dir(follow_symlinks=False):
                        below.append(e.path)
        level = below
    for d in level:
        with os.scandir(d) as entries:
            out += [(e.path, e.stat(follow_symlinks=False)) for e in entries if is_box(e.name)]
    return sorted(out, key=lambda b: b[0])


def is_root(doc, state_dir):
    """The scratch root's lstat, proved to be the folder DOC's owner reserved or made, or None where nothing is there."""
    scr = doc["scratch"]
    if owner._path_inode(scr["root"]) is None:
        return None
    owner._verify_scratch_parent(scr, "clean up")
    owner._check_path_disjoint(scr["root"], doc["anchor"]["path"], "scratch root", state_root=state_dir)
    st = os.lstat(scr["root"])
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != scr["uid"] or st.st_uid != os.getuid():
        raise owner.OwnerError("scratch root %s is no folder of this user's own" % scr["root"])
    if scr["dev"] is not None and (st.st_dev, st.st_ino) != (scr["dev"], scr["ino"]):
        raise owner.OwnerError("scratch root %s changed identity" % scr["root"])
    return st


def known_boxes(doc):
    """{(dev, ino): the user it was shared to} of every box on the record: a closed one keeps its inode."""
    out = {(d["dev"], d["ino"]): d["user"] for d in doc["debts"] if d["dev"] is not None}
    out.update({(w["box_dev"], w["box_ino"]): w["user"] for w in doc["workers"].values() if w["box_dev"] is not None})
    return out


def checked_boxes(council, doc, state_dir):
    """Validate the whole disposal before removing anything. Closed names keep their inode and their direct parent.
    An empty box without an identity is safe only at a never-started worker's reserved path."""
    entries = list(doc["debts"]) + [dict(dev=w["box_dev"], ino=w["box_ino"], uid=doc["scratch"]["uid"],
                                      parent=os.path.dirname(w["box"]), user=w["user"])
                                   for w in doc["workers"].values() if w["box_dev"] is not None]
    empty = []
    for path, st in boxes(doc["scratch"]["root"]):
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
            raise owner.OwnerError("box %s is no folder of this user's own" % path)
        matches = [e for e in entries if (e["dev"], e["ino"]) == (st.st_dev, st.st_ino)]
        if matches:
            if any(e["parent"] != os.path.dirname(path) or e["uid"] != st.st_uid for e in matches):
                raise owner.OwnerError("cleanup debt for box %s changed parent or owner" % path)
            if any(e["user"] != council.fence.box_user(path) for e in matches):
                raise owner.OwnerError("box %s was shared to another user than the record says" % path)
        else:
            reserved = any(w["box"] == path and w["pid"] is None and w["box_dev"] is None for w in doc["workers"].values())
            if not reserved or os.listdir(path):
                raise owner.OwnerError("box %s changed identity" % path)
            empty.append(path)
        owner._check_path_disjoint(path, doc["anchor"]["path"], "box", state_root=state_dir)
    for d in doc["debts"]:
        path = d["path"]
        if d["parent"] != os.path.dirname(path) or d["uid"] != os.getuid():
            raise owner.OwnerError("cleanup debt %s changed parent or owner" % d["id"])
        owner._check_path_disjoint(path, doc["anchor"]["path"], "cleanup debt", state_root=state_dir)
        if os.path.realpath(path) != path:
            raise owner.OwnerError("cleanup debt %s traverses a link" % d["id"])
        identity = owner._path_inode(path)
        if identity is not None and identity != (d["dev"], d["ino"]):
            raise owner.OwnerError("cleanup debt %s changed identity" % d["id"])
    return empty


def erase(council, doc, state_dir):
    """The scratch root gone, its boxes first, or why not. All of it is judged before any of it goes, and what stays there
    is still what the record names, so the next recovery takes it up from here."""
    root = doc["scratch"]["root"]
    if is_root(doc, state_dir) is None:
        return
    if doc["scratch"]["dev"] is None:   # its maker was killed before this was confirmed: at most empty but for council's mark
        names = os.listdir(root)
        for name in names:
            if name != council.MARKER or not stat.S_ISREG(os.lstat(os.path.join(root, name)).st_mode):
                raise owner.OwnerError("scratch root %s was never confirmed and holds %s" % (root, name))
        for name in names:
            os.unlink(os.path.join(root, name))
        os.rmdir(root)
        return
    for path in checked_boxes(council, doc, state_dir):
        os.rmdir(path)
    council.drop_boxes(root)
    for path, _ in boxes(root):
        council.fence.drop_box(path, shared=True)
    left = [path for path, _ in boxes(root)]   # drop_box warns and returns
    if left:
        raise owner.OwnerError("not removed: %s" % ", ".join(left))
    is_root(doc, state_dir)
    shutil.rmtree(root)   # through descriptors: it follows no link


def answer(reads, what, fn, until, cancelled=lambda: False):
    """FN's answer about the scratch, from a child: Kept where it raises, or where the disk gives none by UNTIL. WHAT: a name
    for this one question."""
    def read():
        try:
            return fn(), None
        except (owner.OwnerError, OSError) as e:
            return None, str(e)
    while True:
        got = reads(("scratch", what), read, until, None)
        if got:
            if got[1] is not None:
                raise Kept(got[1])
            return got[0]
        if cancelled():
            raise Kept("stopped before the scratch answered")
        if time.monotonic() >= until:
            raise Kept("the scratch does not answer")
        time.sleep(scope_council.POLL_STEP)


def clean(claim, council, reads, seconds, cancelled=lambda: False, *, boot=owner.BOOT_UNREAD):
    """The scratch root and every debt settled on the record, or Kept. The erasing runs in a child of its own, on the
    record as a writer before it begins: a disk that hangs, or a second death, leaves one the next recovery can find. Nothing
    here asks that disk itself before a child's question to it was answered."""
    tok, doc, end = claim.token, claim.record, time.monotonic() + seconds
    active = list(doc["writers"].values()) + list(doc["workers"].values()) + ([doc["pen"]] if doc["pen"] else [])
    if any(entry["state"] in owner.ACTIVE_STATES for entry in active):
        raise Kept("scratch cleanup still has active handles")
    root, state_dir = doc["scratch"]["root"], claim.record_path.parent
    for d in doc["debts"]:
        if not owner._under(d["path"], root):
            raise Kept("debt %s, %s, lies outside the scratch" % (d["id"], d["path"]))
    boot = boot_at(reads, end, cancelled) if boot is owner.BOOT_UNREAD else boot
    if answer(reads, "before", lambda: is_root(doc, state_dir) is not None, end, cancelled):
        peer = council()
        if doc.get("boot") and not boot:   # else a later recovery would take this child for one of the claim's own boot
            raise Kept("this boot of the host does not read")

        def run():
            try:
                erase(peer, doc, state_dir)
            except (owner.OwnerError, OSError, peer.Refused) as e:
                return str(e)
            return ""
        claim.record_writer_intent(tok, CLEANUP, detail=root)
        try:
            call = scope_council._Call(run)
        except OSError as e:
            claim.finish_writer(tok, CLEANUP, state="failed")
            raise Kept("the cleanup could not start: %s" % e.strerror) from e
        try:
            scope_council.register_observed(claim, "register_writer", CLEANUP, call.pid, pgid=call.pid,
                                            birth=reads.born(call.pid, end, cancelled), boot=boot)
            why = ""
            try:
                check_recovery(end, cancelled)
            except Kept as e:
                why = str(e)
            if not why:
                call.release()
                while not call.poll() and time.monotonic() < end and not cancelled():
                    time.sleep(scope_council.POLL_STEP)
            silent = ("the cleanup ended without an answer" if call.poll() else "stopped during the cleanup" if cancelled()
                      else "the cleanup did not end in time")
            call.kill()
            gone, last = False, time.monotonic() + scope_arm.ENDED
            while not gone and time.monotonic() < last:
                gone = call.poll() and not reads(("alive", call.pid), lambda: scope_council.group_alive(call.pid), last, True)
                time.sleep(0 if gone else scope_council.POLL_STEP)
            why = why or call.value(silent)
        finally:
            call.close()
        last = time.monotonic() + JUDGE
        if gone and not why:
            try:
                why = "scratch root %s is still there" % root if answer(
                    reads, "after", lambda: owner._path_inode(root) is not None, last) else ""
            except Kept as e:
                why = str(e)
        claim.finish_writer(tok, CLEANUP, state="uncertain" if not gone else "failed" if why else "done")
        if why or not gone:
            if gone:
                owe(claim, doc, reads, last)
            raise Kept(why or "the cleanup may still run")
    if cancelled():
        raise Kept("stopped before cleanup acknowledgement")
    claim.mark_scratch_removed(tok, boot=boot)   # it refuses where the folder above is another one
    for d in claim.record["debts"]:
        claim.clear_debt(tok, d["id"])


def owe(claim, doc, reads, until):
    """A debt for each box that stands and has none: the next recovery finds it by its device and inode, whatever its name."""
    def standing():
        return [(path, st.st_dev, st.st_ino) for path, st in boxes(doc["scratch"]["root"])]
    owed = {(d["dev"], d["ino"]) for d in doc["debts"]}
    known = known_boxes(doc)
    with contextlib.suppress(OSError, owner.OwnerError, Kept):   # unread: the root itself is still on the record as made
        for n, (path, *me) in enumerate(answer(reads, "left", standing, until)):
            me = tuple(me)
            if me in known and me not in owed:
                claim.record_debt(claim.token, "left-%d-%d" % (me[1], n), "box", path, reason="cleanup incomplete",
                                  dev=me[0], ino=me[1], parent=os.path.dirname(path), user=known[me])


# ---- the whole -------------------------------------------------------------------------------------------------------

def recover(scope, *, state=None, council=load_council, pen=None, cancelled=lambda: False,
            stop_s=scope_council.SHUTDOWN_BUDGET, clean_s=CLEAN):
    """{"state", "why"}: "clear" (no mark stood), "settled" (it is gone, with all it named), "held" (it stays, or its deletion
    did not reach the disk for sure, and WHY) or "busy" (its owner lives). PEN: `handles`' own. COUNCIL: asked for wharf's
    council only where scratch is left."""
    claim, reads = None, scope_council.Reads()
    try:
        claim = owner.adopt(scope, state=state)
        if claim is None:
            return {"state": "clear", "why": []}
        doc, tok = claim.record, claim.token
        until = time.monotonic() + stop_s
        boot = boot_at(reads, until, cancelled)
        anew = owner.rebooted(doc, boot=boot)
        refuse_living(doc, reads, cancelled, boot=boot, until=until)
        if cancelled():
            raise Kept("stopped before anything was done")
        claim.set_phase(tok, "recovering")
        todo = handles(doc, reads, pen, boot=boot, until=until, cancelled=cancelled, claim=claim)
        left = stop(todo, stop_s, cancelled, until=until)
        for kind, key in todo:
            claim.reconcile(tok, kind, key, "uncertain" if (kind, key) in left else "failed" if kind == "writers" else "stopped",
                            left.get((kind, key), "ended with an earlier boot" if anew else "ended, by its owner's death or recovery"))
        if left:
            return {"state": "held", "why": ["%s: %s" % (kind if key is None else "%s %s" % (kind[:-1], key), why)
                                              for (kind, key), why in left.items()]}
        if cancelled():
            raise Kept("stopped before the scratch was erased")
        clean(claim, council, reads, clean_s, cancelled, boot=boot)
        if cancelled():
            raise Kept("stopped before retirement")
        try:
            claim.retire(tok, boot=boot)
        except owner.PersistError:
            claim.retire(tok, boot=boot)   # where the record is gone already, this only syncs its folder again
        return {"state": "settled", "why": []}
    except (Lives, owner.ScopeBusy) as e:
        return {"state": "busy", "why": [str(e)]}
    except (Kept, owner.OwnerError, OSError) as e:
        return {"state": "held", "why": [str(e)]}
    finally:
        reads.close()
        if claim is not None:
            claim.close()


# ---- the owner's own command -----------------------------------------------------------------------------------------

def unattended(env=None, isatty=None):
    """Why this caller is no person at work, or None: no marker is no proof that there is one."""
    env = os.environ if env is None else env
    said = common.unattended_caller(env)
    if said or env.get("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"):
        return said or "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS is set"
    attended = env.get("CLAUDE_CODE_SESSION_ATTENDED")
    if attended != "1" and (attended or not (sys.stdin.isatty() if isatty is None else isatty)):
        return "no one is at this session"
    return None


def record_bytes(record_path):
    """What the record holds, or None where it is no regular file."""
    if not stat.S_ISREG(os.lstat(str(record_path)).st_mode):
        return None
    with open(os.open(str(record_path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as fh:
        return fh.read()


def mark_of(record_path):
    """What names the record as it stands, a torn one or a link too, or None where there is none."""
    try:
        st = os.lstat(str(record_path))
    except FileNotFoundError:
        return None
    raw = record_bytes(record_path)
    if raw is None:
        raw = repr((st.st_dev, st.st_ino, st.st_mode, st.st_size)).encode()
    return hashlib.sha256(raw).hexdigest()[:12]


def people(doc):
    """[(name, pid, pgid, birth, the writer's entry or None)] of every process DOC still counts as running."""
    out = [(n, doc[n]["pid"], None, doc[n]["birth"], None) for n in ("shell", "supervisor")]
    for kind in ("writers", "workers"):
        for key, w in doc[kind].items():
            if w["state"] in owner.ACTIVE_STATES:
                births = w.get("detached_births") or {}
                out += [("%s %s" % (kind[:-1], key), w["pid"], w["pgid"], w["birth"], w)] * bool(w["pid"])
                out += [("%s %s's group" % (kind[:-1], key), g, g, births.get(str(g)), None) for g in w.get("detached_groups", ())]
    pen = doc["pen"] or {}
    if pen.get("state") in owner.ACTIVE_STATES:
        out += [("the pen%s" % n, pen[k + "pid"], pen[k + "pgid"], pen[k + "birth"], None)
                for n, k in (("'s starter", "starter_"), ("", "")) if pen[k + "pid"]]
    return out


def verdicts(doc):
    return [(name, pid, "gone" if owner.rebooted(doc, entry) else look(pid, pgid, birth))
            for name, pid, pgid, birth, entry in people(doc)]


def read_mark(scope, state=None):
    """(the mark's id or None, the record or None, why the record does not read or None)."""
    mark = mark_of(owner.paths(scope, state=state)[2])
    try:
        return mark, owner.read_record(scope, state=state), None
    except owner.CorruptRecord as e:
        return mark, None, str(e)


def show(scope, state=None):
    mark, doc, torn = read_mark(scope, state)
    if mark is None:
        return "%s has no mark" % scope
    if doc is None:
        return "%s: mark %s does not read: %s" % (scope, mark, torn)
    lines = ["%s: mark %s, of %s, in phase %s" % (scope, mark, doc["day"], doc["phase"]),
             "anchor %s, never touched by recovery or release" % doc["anchor"]["path"],
             "scratch %s (%s)" % (doc["scratch"]["root"], doc["scratch"]["state"])]
    lines += ["%s: process %d, %s" % (name, pid, {"ours": "it runs", "gone": "it ended", "unread": "cannot be told"}[got])
              for name, pid, got in verdicts(doc)]
    if doc["pen"]:
        lines.append("pen: attempt %s, session %s, %s" % (doc["pen"]["attempt_name"], doc["pen"]["session_id"], doc["pen"]["state"]))
    return "\n".join(lines + ["owed: %s %s (%s)" % (d["kind"], d["path"], d["reason"]) for d in doc["debts"]])


def release(scope, mark, state=None):
    """The record of SCOPE deleted, where it is still the one MARK names and nothing on it is known to run: (the record, or
    None where it does not validate, and the bytes it held, or None where it was no file)."""
    if mark_of(owner.paths(scope, state=state)[2]) is None:
        raise Kept("%s has no mark" % scope)
    with owner.open_lock(scope, state=state) as lock:
        now, doc, _torn = read_mark(scope, state)
        if now != mark:
            raise Kept("%s's mark is %s now, not %s: show it again" % (scope, now, mark))
        runs = ["%s, process %d" % (name, pid) for name, pid, got in (verdicts(doc) if doc else ()) if got == "ours"]
        if runs:
            raise Lives("still running: %s. Stop it first" % "; ".join(runs))
        raw = record_bytes(lock.record_path)
        try:
            os.unlink(str(lock.record_path))
            owner._sync_dir(lock.state_dir)
        except OSError as e:
            raise Kept("the mark could not be deleted: %s" % (e.strerror or e)) from e
    return doc, raw


def main(argv):
    ap = argparse.ArgumentParser(prog="scope_recovery.py", description="A weekly council's mark: recover, show, release.")
    sub = ap.add_subparsers(dest="verb", required=True)
    for verb in ("recover", "show", "release"):
        p = sub.add_parser(verb)
        p.add_argument("scope")
        if verb == "release":
            p.add_argument("--mark", required=True, help="the id `show` printed")
            p.add_argument("--why", required=True)
    a = ap.parse_args(argv)
    try:
        owner.canonical_scope(a.scope)
    except owner.OwnerError as e:
        print("scope recovery: %s" % e, file=sys.stderr)
        return 2
    if a.verb == "recover":
        with scope_council.signal_latch() as stopped:
            got = recover(a.scope, cancelled=stopped)
        for why in got["why"]:
            print("scope recovery: %s" % why, file=sys.stderr)
        print(got["state"])
        return 143 if stopped() and got["state"] == "held" else EXITS[got["state"]]
    who = unattended()
    if who:
        print("refused: a mark is shown and released on its owner's word, and %s" % who, file=sys.stderr)
        return 2
    try:
        if a.verb == "show":
            print(show(a.scope))
            return 0
        if not a.why.strip():
            raise Kept("--why says nothing")
        doc, raw = release(a.scope, a.mark)
    except (Kept, Lives, owner.OwnerError, OSError) as e:
        print("scope recovery: %s" % e, file=sys.stderr)
        return 1
    print("released %s's mark %s: %s" % (a.scope, a.mark, a.why.strip()))
    if doc and os.path.lexists(doc["scratch"]["root"]):
        print("left for you to remove: %s" % doc["scratch"]["root"])
    if doc is None:
        print("the mark did not validate: look for a leftover council folder yourself%s"
              % (", by what it held:" if raw else ", it held nothing"))
        if raw:
            print(json.dumps(raw.decode("utf-8", "replace"), ensure_ascii=True))   # its bytes may hold terminal controls
    else:
        print(json.dumps(doc, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
