#!/usr/bin/env python3
"""attempts — the receipts of each try to start a run and what became of it (queue-root-cause S18, S33, R16, G2, G6).

  attempts.py open  --log LOG --repo DIR --branch B --kind K [--qid STORE:KEY] [--actor WORD] [--tip SHA]
                      stdin: the claimed entry as JSON, or nothing. Writes `attempt`, prints the attempt as JSON
  attempts.py close --log LOG --attempt JSON [--record FILE] [--kind K] [--tip SHA] [--cls C] [--code C] [--wt DIR]
                    [--spawned 0|1] [--base-merge SHA]
                      writes the try's one last line, `ended` or `failed`, or none where what became of it is not known

One JSON line per event in `attempts.jsonl`, beside the dispatch logs of the login that made the try, whatever its scope
(`store` says which). The text a log says
(`== started`) is a diagnostic: a report counts these lines. FIELDS lists what a line may hold; one not known is left out,
and absent is unknown, never "unchanged" or "none".

  attempt     a job of dispatch set out to start a run: a claim it holds, or a one-shot no queue takes (one refused before
              its queue took it is a put refused, no try; nor is a job whose own arguments or repo do not read). No proof of a run
  confirmed   the child ran: its session took its prompt or answered, or a vendor's CLI (its own turn, a review, a merge run) was
              handed the prompt (Codex's is written as its process starts, so its pid says so; Antigravity's waits for its
              signed-in thread). Another process or a run record alone is none. `t` is when
  failed      nothing ran. `outcome`: refused (a host or a gate said no), detach (the job or its screen did not start),
              unstart (its session came up and never took its prompt), not-launched (any other end before a run).
              `gate` is dispatch's code for it, `end_tip` read as below
  ended       a confirmed run is over, or a vendor launcher's own work was the whole of it (a merge with no conflict): that
              one has no `confirmed`, and is no start. `outcome`, `gate` and `end_tip` are the queue's own `ended` words for the session
              where it wrote them, so a receipt and the moves log agree (a relayed hold's event names no code: its
              `gate` is the run record's hold code); else the run record's, and the branch's commit

A try gets one `attempt`, at most one `confirmed` and at most one of `failed` and `ended`, joined by `attempt`, its id: two
in one second stay two. One with neither end (a power loss, a watcher that died) is unknown, never a failure. `store` is
the queue store the claim is in, `direct` with no claim. `tip` is the commit the branch stood at before the run (on no
line written before the launcher has its worktree),
`gate` the code word of what stopped it. No line holds free text. An observation: nothing reads these to allow anything.

A landing's lines (S33) are autofinish-run's, `kind` finish or yard (a landing with no session), and `by` names who started
it, one of ACTORS as `actor` is. A claimed one opens at its claim, whatever then stops it; a direct one as its run record
is written, so what its caller's checks refuse is a put refused, no try. A session's `confirmed` is its watcher's, as a
build's; a yard's is its first `pr` call. A yard that goes back to /finish ends its try, and /finish's is one of its own.
"""
import argparse
import contextlib
import json
import os
import re
import subprocess
import sys
import time
import uuid

HERE = os.path.dirname(os.path.realpath(__file__))
NAME = "attempts.jsonl"
VERSION = 1
EVENTS = ("attempt", "confirmed", "failed", "ended")
FIELDS = ("attempt", "session", "store", "repo", "branch", "job_id", "lease_n", "actor", "by", "tip", "kind")
END_FIELDS = ("outcome", "gate", "end_tip")
ACTORS = ("person", "session", "tick", "sweep")   # dispatch-queue's
LAUNCHED = ("launched", "landed")   # the core's LAUNCHED_OUTCOMES
LANDINGS = ("finish", "yard")   # a landing's kinds: its try says which, never its run record's mode
SHA = re.compile(r"[0-9a-f]{40}")
WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
TAIL = 1 << 20   # bytes of queue.jsonl read back for a session's end: its word was written moments before


def write(folder, event, t=None, **fields):
    """Append EVENT to FOLDER's attempts.jsonl, in one write so that two jobs' lines never mix. True when written; never
    raises, since a receipt that cannot be written costs no run."""
    try:
        at = int(time.time() if t is None else t)
    except (OverflowError, TypeError, ValueError):
        at = int(time.time())
    row = {"v": VERSION, "event": event, "t": at}
    for k in FIELDS + (END_FIELDS if event in ("failed", "ended") else ()):
        v = fields.get(k)
        if k in ("outcome", "gate") and v:
            v = str(v).replace(" ", "-")   # the ledger's own words hold spaces: `no result`, `cap fix-round`
        if v in (None, "") or (k in ("tip", "end_tip") and not SHA.fullmatch(str(v))) \
                or (k in ("outcome", "gate") and not WORD.fullmatch(str(v))) or (k in ("actor", "by") and v not in ACTORS):
            continue
        row[k] = v
    try:
        if event not in EVENTS or not row.get("attempt"):
            raise ValueError("no such event, or no attempt id")
        os.makedirs(folder, exist_ok=True)
        fd = os.open(os.path.join(folder, NAME), os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o666)
        try:
            size = os.fstat(fd).st_size
            torn = b"\n" if size and os.pread(fd, 1, size - 1) != b"\n" else b""   # a line a full disk cut short
            line = torn + json.dumps(row, sort_keys=True).encode() + b"\n"
            if os.write(fd, line) < len(line) - 1:   # all but its newline is a line that reads: the next writer ends it
                raise OSError("cut short")   # a full disk takes what fits and raises nothing
        finally:
            os.close(fd)
        return True
    except (OSError, ValueError, TypeError) as x:
        with contextlib.suppress(OSError, ValueError):
            print("== attempt receipt not written (%s): %s" % (event, x), file=sys.stderr)
        return False


def as_dict(x):
    return x if isinstance(x, dict) else {}


def last_dict(text):
    """The last line of TEXT that reads as a JSON object (a warning may stand before it), or {}."""
    for line in reversed((text or "").splitlines()):
        with contextlib.suppress(ValueError, RecursionError):
            got = json.loads(line)
            if isinstance(got, dict):
                return got
    return {}


def start(folder, repo, branch, kind, qid="", entry=None, actor="", tip="", env=None, by=""):
    """Write a new try's `attempt` and return its fields, which its run record carries as `attempt`. A claim's initiator,
    job and lease are ENTRY's, else the job's environment's (`DISPATCH_QUEUE_JOB`, `DISPATCH_QUEUE_LEASE`). BY: who started a
    landing."""
    env, entry = os.environ if env is None else env, as_dict(entry)
    job = str(env.get("DISPATCH_QUEUE_JOB") or "").split() + [""] * 3
    lease = str(env.get("DISPATCH_QUEUE_LEASE") or "").split() + [""] * 2
    n = lease[1] if lease[0] == qid else job[2] if job[0] == qid else ""
    row = {"attempt": uuid.uuid4().hex[:16], "repo": repo, "branch": branch, "kind": kind, "tip": tip, "by": by}
    if qid:
        row.update(store=qid.partition(":")[0], actor=entry.get("actor"),
                   job_id=entry.get("job_id") or (job[1] if job[0] == qid else ""),
                   lease_n=entry.get("lease_n") or (int(n) if n.isdecimal() else None))
    else:
        row.update(store="direct", actor=actor)
    row = {k: v for k, v in row.items() if v not in (None, "")}
    write(folder, "attempt", **row)
    return row


def confirm(st, t=None):
    """Run record ST's child ran: write `confirmed` once and mark ST, which the caller saves. False where ST carries no
    attempt or was confirmed before."""
    a = st.get("attempt")
    if not isinstance(a, dict) or not a.get("attempt") or a.get("confirmed") or not st.get("log"):
        return False
    a["confirmed"] = int(t or time.time())
    if not write(os.path.dirname(str(st["log"])), "confirmed", t=a["confirmed"], **run_fields(st)):
        a["unwritten"] = True   # close writes it then: a start is never lost to a full disk
    return True


def run_fields(st):
    """The fields of ST's lines: its attempt's, with the session and the kind the run came to have."""
    a = as_dict(st.get("attempt"))
    kind = a["kind"] if a.get("kind") in LANDINGS else "build" if st.get("mode") != "vendor" else \
        "remedy" if st.get("remedy") else "vendor"
    return dict(a, session=st.get("session"), kind=kind)


def queue_word(folder, session, event="ended"):
    """The queue's last EVENT of SESSION on this host (`finished` is a landing's), or {}."""
    try:
        with open(os.path.join(folder, "queue.jsonl"), "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - TAIL))
            lines = f.read().splitlines()
    except OSError:
        return {}
    want = str(session or "?").encode()
    for line in reversed(lines):
        if want in line and b'"%s"' % event.encode() in line:
            with contextlib.suppress(ValueError, RecursionError):
                got = json.loads(line)
                if isinstance(got, dict) and got.get("event") == event and got.get("session") == session \
                        and got.get("result") not in ("moved", "stale", "gone", "another job"):   # a word the queue did not take
                    return got
    return {}


def seen_running(folder: str, attempt: str, events: tuple = ("confirmed",)) -> bool:
    """Whether the try ATTEMPT has a line of EVENTS: `confirmed`, for a run record whose save of the mark failed."""
    try:
        with open(os.path.join(folder, NAME), "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - TAIL))
            lines = f.read().splitlines()
    except OSError:
        return False
    for line in lines:
        if attempt.encode() in line:
            got = last_dict(line.decode("utf-8", "replace"))
            if got.get("event") in events and got.get("attempt") == attempt:
                return True
    return False


def record_word(st):
    """What run record ST itself says of its end, where the queue said nothing (no queue home, a requeue, a lost claim)."""
    reason = str(st.get("ending") or st.get("end_reason") or "")
    for word, hit in (("requeued", reason.startswith("requeued")), ("lease-lost", st.get("lease_lost")),
                      ("claim-lost", st.get("lost_queue")), (st.get("outcome"), st.get("mode") == "vendor"),
                      ("relayed", st.get("closing") == "relayed"), ("cut", st.get("cut"))):
        if hit and word:
            return word
    return "ended"


def end_tip(st, said, wt, branch):
    """The commit the run ended on: the queue's word, a vendor record's, else the branch's here. None for a vendor run
    that may have planted git config, in whose repo no git runs."""
    if said.get("tip"):
        return said["tip"]
    if st.get("mode") == "vendor":
        if HERE not in sys.path:
            sys.path.insert(0, HERE)   # cq: path-load the sibling, as dispatch-queue's note_taint does
        import vendorcheckpoint
        if vendorcheckpoint.tainted_record(st) or st.get("tip"):
            return None if vendorcheckpoint.tainted_record(st) else st["tip"]
    if not wt:
        return None
    try:
        r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", wt, "rev-parse", "-q", "--verify",
                            "refs/heads/%s^{commit}" % branch], capture_output=True, text=True, timeout=20,
                           stdin=subprocess.DEVNULL)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def close(folder, attempt, record="", kind="", tip="", cls="", code="", wt="", spawned=False, base_merge=""):
    """Write the last line of the try ATTEMPT (start's fields) and return its event, or None where what became of it is
    not known. CLS and CODE are dispatch's class and code of the refusal that ended it, if one did; SPAWNED says its
    launcher had begun to start the child; BASE_MERGE is the launcher's own merge of main, taken back: the end of no try."""
    try:
        with open(record) as f:
            st = as_dict(json.load(f))
    except FileNotFoundError:
        st = {}
    except (OSError, ValueError, RecursionError):
        return None   # a record stands and does not read: the child may have run
    if as_dict(st.get("attempt")).get("attempt") != attempt["attempt"]:
        st = {}   # none written, or an earlier try's of this job
    if not st:
        if spawned and code not in ("screen", "load"):
            return None   # stopped between the child's start and its record: it may be running
        outcome = "detach" if code in ("screen", "load") else "refused" if cls and code != "signal" else "not-launched"
        end = end_tip({}, {}, wt, attempt.get("branch"))
        row = dict(attempt, tip=tip or attempt.get("tip"), kind=kind or attempt.get("kind"), outcome=outcome, gate=code,
                   end_tip=tip if end == base_merge else end)
        return "failed" if write(folder, "failed", **row) else None
    if as_dict(st["attempt"]).get("unwritten"):
        write(folder, "confirmed", t=st["attempt"]["confirmed"], **run_fields(st))
    if not st.get("ended"):
        return None   # its watcher or its launcher died first: the session may be running
    row, vendor, said = run_fields(st), st.get("mode") == "vendor", queue_word(folder, st.get("session"))
    end = end_tip(st, said, wt, attempt.get("branch"))
    if end and end == base_merge:
        end = row.get("tip")
    held = st.get("hold_code") if vendor else ""
    if not row.get("confirmed") and not (vendor and st.get("outcome") in ("clean", "remedied")) \
            and not seen_running(folder, attempt["attempt"]):
        outcome = "refused" if (cls and code not in ("never-started", "signal")) or held else \
            "not-launched" if vendor else "unstart"
        gate = code or held or said.get("code") or ("never-started" if outcome == "unstart" else "")
        row.update(outcome=outcome, gate=gate, end_tip=end)
        return "failed" if write(folder, "failed", **row) else None
    row.update(outcome=said.get("outcome") or said.get("closing") or record_word(st), gate=said.get("code") or held, end_tip=end)
    return "ended" if write(folder, "ended", t=st["ended"], **row) else None


def close_landing(folder, a, runs=(), failed="", outcome="", gate="", tip="", ran=None, t=None):
    """Write the last line of the landing's try A, once, and return its event, or None where what became of it is not known.
    RUNS: dispatch's records of its session, which carry the watcher's mark. RAN: when it ran, by its caller's own evidence.
    OUTCOME, GATE and TIP say its end where the queue's `finished` word does not; FAILED how it failed if nothing ran, ""
    where that is not known."""
    if not as_dict(a).get("attempt") or a.get("closed"):
        return None
    a["closed"] = True
    if seen_running(folder, a["attempt"], ("ended", "failed")):
        return None   # closed by another process, whose mark this record never had
    seen = seen_running(folder, a["attempt"])
    marks = [m.get("confirmed") for m in [a] + [as_dict(as_dict(r).get("attempt")) for r in runs] if m.get("attempt") == a["attempt"]]
    at = next((m for m in marks if m), ran)
    if at and not seen:
        seen = True
        write(folder, "confirmed", t=at, **a)
    if not seen and not failed:
        return None
    said = queue_word(folder, a["session"], "finished") if a.get("session") else {}
    event = "ended" if seen else "failed"
    # the queue took no word: a run stopped as its claim went to another host is no stop of its own, but a launch is one
    if seen and not said and outcome not in LAUNCHED:
        for lost in (w for w in map(record_word, runs) if w in ("lease-lost", "claim-lost")):
            outcome, gate = lost, ""
    row = dict(a, outcome=(said.get("outcome") or outcome) if seen else failed, gate=said.get("gate") or gate,
               end_tip=said.get("tip") or tip)
    return event if write(folder, event, t=t, **row) else None


def main(argv=None):
    p = argparse.ArgumentParser(prog="attempts.py")
    p.add_argument("verb", choices=("open", "close"))
    for f in ("log", "repo", "branch", "kind", "qid", "actor", "tip", "attempt", "record", "cls", "code", "wt", "spawned", "base-merge"):
        p.add_argument("--" + f, default="")
    a = p.parse_args(argv)
    folder = os.path.dirname(a.log)
    if a.verb == "open":
        entry = last_dict(sys.stdin.read()) if a.qid else {}
        print(json.dumps(start(folder, a.repo, a.branch, a.kind, a.qid, entry, a.actor, a.tip), sort_keys=True))
        return 0
    attempt = last_dict(a.attempt)
    if attempt.get("attempt"):
        close(folder, attempt, a.record, a.kind, a.tip, a.cls, a.code, a.wt, a.spawned == "1", a.base_merge)
    return 0


if __name__ == "__main__":
    sys.exit(main())
