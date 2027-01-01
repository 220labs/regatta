"""S11 private shell pipes and S6 bounded lifecycle supervision: [token, sequence, method, args, previous_receipt]
JSON lines (<=4096 bytes). Replies are `token sequence method receipt`; only a checked reply permits another request.
EOF or cancellation runs concurrent bounded lifecycle shutdown before marking `recovering` and releasing
flock; an uncertain end is a reply like any other, its result file and the record saying `uncertain`. Retaining the mark for S7 (except a retirement whose reply or directory sync failed: its record is already
deleted, so 143 then leaves no mark). A refused or failed claim leaves none of its own either.
"""
import json
import math
import os
import secrets
import select
import signal
import sys
import time

import scope_council as council_lib
import scope_owner as owner

METHODS = frozenset("set_phase register_scratch mark_scratch_removed record_writer_intent register_writer "
                    "finish_writer record_worker_intent register_worker finish_worker record_pen_intent "
                    "register_pen finish_pen record_debt clear_debt sync retire".split())
LIFECYCLE = frozenset(("prepare", "run_arms"))


def _warn(text):
    """One stderr line; a stderr no one reads must cost neither the mark nor the exit code."""
    if sys.stderr is None:  # closed at launch: print would fall back to stdout, the reply pipe
        return
    try:
        print("scope supervisor: %s" % text, file=sys.stderr, flush=True)
    except OSError:
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, 2)
        os.close(null)


def _run_shutdowns(shutdowns, budget, why):
    """Run all registered lifecycle shutdown callbacks within one shared bounded window before claim.close()."""
    if not shutdowns:
        return
    end = time.monotonic() + max(0.0, budget)
    pending = list(reversed(shutdowns))
    shutdowns.clear()
    for stop_fn in pending:
        try:
            stop_fn(max(0.0, end - time.monotonic()))
        except (OSError, owner.OwnerError, ValueError, RuntimeError, KeyError, TypeError) as err:
            why.append("shutdown: %s" % err)


def _load_council_peer():
    import find_core
    find_core.require()
    import common
    path = common.tool("council")
    if not path:
        raise council_lib.Refused("council is not installed here")
    return common.load_source("council", str(path))


def _nonneg_float(job, key, default, method):
    val = job.get(key, default)
    if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(val) or val < 0:
        raise ValueError("malformed %s job (%s)" % (method, key))
    return float(val)


def _validate_run_arms_packet(pkt):
    if not isinstance(pkt, dict):
        raise ValueError("malformed run_arms job")
    if not (isinstance(pkt.get("dir"), str) and pkt["dir"]
            and isinstance(pkt.get("files"), dict)
            and isinstance(pkt.get("commit"), str) and pkt["commit"]):
        raise ValueError("malformed run_arms job (packet)")
    roster = pkt.get("roster")
    if not (isinstance(roster, dict)
            and isinstance(roster.get("anchor"), str) and roster["anchor"]
            and isinstance(roster.get("sources"), list) and roster["sources"]
            and all(isinstance(s, str) and s for s in roster["sources"])
            and isinstance(roster.get("entries"), list)):
        raise ValueError("malformed run_arms job (roster)")
    for entry in roster["entries"]:
        if not isinstance(entry, dict):
            raise ValueError("malformed run_arms job (entry)")
        slot = entry.get("slot")
        row = entry.get("row")
        if not (((type(slot) is int and slot > 0) or (isinstance(slot, str) and bool(slot)))
                and isinstance(entry.get("harness"), str) and entry["harness"]
                and isinstance(row, dict) and isinstance(row.get("model"), str) and row["model"]
                and "user" in entry and (entry["user"] is None or (isinstance(entry["user"], str) and bool(entry["user"])))
                and "wall" in entry and (entry["wall"] is None or (isinstance(entry["wall"], str) and bool(entry["wall"])))):
            raise ValueError("malformed run_arms job (entry)")


def _dispatch_lifecycle(method, args, ctx, custom):
    if custom and method in custom:
        return custom[method](ctx, *args)
    import scope_arm
    if len(args) != 2 or not all(isinstance(a, str) and a for a in args):
        raise ValueError("%s expects [job_path, out_path]" % method)
    job_path, out_path = args
    job = json.loads(scope_arm.held(job_path))
    if not isinstance(job, dict) or "seconds" not in job:
        raise ValueError("malformed %s job" % method)
    secs = _nonneg_float(job, "seconds", None, method)
    arm_deadline = min(ctx["deadline"], time.monotonic() + secs)
    if method == "prepare":
        if not all(k in job for k in ("scope", "req", "opening")) or not isinstance(job["scope"], str) or not isinstance(job.get("nested", ""), str):
            raise ValueError("malformed prepare job")
        grace = _nonneg_float(job, "grace", council_lib.PREP_STOP_GRACE, method)
        budget = _nonneg_float(job, "shutdown_budget", ctx["shutdown_budget"], method)
        if ctx["claim"].record["scratch"]["state"] == "reserved":   # it comes first, so it makes the root, as run_arms does
            council_lib.open_root_bounded(
                _load_council_peer(), ctx["claim"], min(arm_deadline, ctx["deadline"] - budget), ctx["deadline"],
                lambda: bool(ctx["cancelled"]()) or council_lib._watch_ready(ctx["watch_fd"]), budget)
        got = council_lib.prepare_bounded(
            ctx["claim"], job["scope"], job["req"], job["opening"], ctx["claim"].scratch_root, arm_deadline,
            cancelled=ctx["cancelled"], nested=job.get("nested", ""), watch_fd=ctx["watch_fd"],
            grace=grace, cap_end=ctx["deadline"], shutdown_budget=budget)
        if ctx["cancelled"]() or got.get("cancelled") or got["state"] == "stopped" or council_lib._watch_ready(ctx["watch_fd"]):
            raise EOFError("cancelled during packet preparation")
        scope_arm.publish(out_path, json.dumps(got))
        return
    pkt = job.get("packet")
    _validate_run_arms_packet(pkt)
    sup = council_lib.ArmSupervisor(
        _load_council_peer(), ctx["claim"], pkt, arm_deadline, cap_end=ctx["deadline"],
        cancelled=ctx["cancelled"], watch_fd=ctx["watch_fd"],
        grace=_nonneg_float(job, "grace", council_lib.STOP_GRACE, method),
        shutdown_budget=_nonneg_float(job, "shutdown_budget", ctx["shutdown_budget"], method))
    ctx["shutdowns"].append(sup.shutdown)
    got = sup.run()
    if sup.shutdown in ctx["shutdowns"]:
        ctx["shutdowns"].remove(sup.shutdown)
    if got["cancelled"] or ctx["cancelled"]() or council_lib._watch_ready(ctx["watch_fd"]):
        raise EOFError("cancelled during arms")
    scope_arm.publish(out_path, json.dumps(got))


def serve(scope, anchor, day, shell_pid, cap, request=0, reply=1, *, lifecycle=None, shutdown_budget=None, **claim_options):
    """Own the read/write endpoints in a dedicated process, never the request writer.
    Return 143 retaining the mark on channel loss (but see retire, above); never acknowledge failed persistence.
    Children lose endpoints and flock on fork AND exec.
    """
    deadline, cancelled, active, claim, why = time.monotonic() + cap, [], [request, reply], None, []
    shutdowns = []
    s_budget = council_lib.SHUTDOWN_BUDGET if shutdown_budget is None else float(shutdown_budget)
    allowed = METHODS | LIFECYCLE | (frozenset(lifecycle) if lifecycle else frozenset())
    # a HUP ignored at entry (nohup) spares the shell, so it spares this too; bash ignores INT for every `&` job
    previous = {s: signal.signal(s, lambda *_: cancelled.append(True))
                for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
                if s != signal.SIGHUP or signal.getsignal(s) != signal.SIG_IGN}

    def close_children():
        while active:  # emptied as it goes: a fork below this child may have reused the numbers
            try:
                os.close(active.pop())
            except OSError:
                pass

    os.register_at_fork(after_in_child=close_children)

    def wait(fd, writing=False):
        while not cancelled and time.monotonic() < deadline:
            readable, writable, _ = select.select([] if writing else [fd], [fd] if writing else [], [],
                                                  min(.1, max(0, deadline - time.monotonic())))
            if readable or writable:
                if not cancelled:
                    return
        raise EOFError("cancelled or cap reached")

    def acknowledge(sequence, method):
        receipt = secrets.token_hex(16)
        data = ("%s %d %s %s\n" % (claim.token, sequence, method, receipt)).encode()
        wait(reply, True)
        if os.write(reply, data) != len(data):
            raise EOFError("partial reply")
        return receipt

    try:
        for fd in active:
            os.set_inheritable(fd, False)
            os.set_blocking(fd, False)
        if cancelled or select.select([request], [], [], 0)[0]:  # nothing valid comes before the first reply
            raise EOFError("cancelled or closed before the claim")
        claim = owner.claim(scope, anchor, day, shell_pid=shell_pid, **claim_options)
        active.append(claim.lock_fd)
        ctx = {"claim": claim, "deadline": deadline, "cancelled": lambda: bool(cancelled),
               "watch_fd": request, "shutdowns": shutdowns, "shutdown_budget": s_budget}
        receipt, sequence, pending = acknowledge(0, "claim"), 1, b""
        while True:
            while b"\n" not in pending:
                wait(request)
                data = os.read(request, 4097 - len(pending))
                if not data or len(pending) + len(data) > 4096:
                    raise EOFError("EOF or oversized request")
                pending += data
            line, pending = pending.split(b"\n", 1)
            tok, seq, method, args, ack = json.loads(line)
            if (tok != claim.token or type(seq) is not int or seq != sequence or ack != receipt
                    or method not in allowed or not isinstance(args, list) or pending or cancelled):
                raise ValueError("unacknowledged or invalid request")
            if method in METHODS:
                getattr(claim, method)(tok, *args)
            else:
                _dispatch_lifecycle(method, args, ctx, lifecycle)
            receipt = acknowledge(seq, method)
            if method == "retire":
                return 0
            sequence += 1
    except (EOFError, OSError, owner.OwnerError, council_lib.Refused, ValueError, TypeError, KeyError, RecursionError) as error:
        why.append(str(error))
        _run_shutdowns(shutdowns, s_budget, why)
        if claim is not None:
            try:
                claim.set_phase(claim.token, "recovering")
            except owner.OwnerError as mark:
                why.append("%s: %s" % ("retained mark" if os.path.lexists(claim.record_path)
                                       else "no mark remains", mark))
    finally:
        _run_shutdowns(shutdowns, s_budget, why)
        active.clear()  # retired descriptor numbers must never close a later child's unrelated files
        if claim is not None:
            claim.close()
        for fd in (request, reply):
            os.close(fd)
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    for text in why:  # last: a stalled stderr reader may hold these words, never the lock or a signal
        _warn(text)
    return 143


if __name__ == "__main__":
    sys.exit(serve(*sys.argv[1:4], int(sys.argv[4]), float(sys.argv[5])))
