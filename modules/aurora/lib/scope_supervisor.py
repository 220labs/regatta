"""S11 private shell pipes: [token, sequence, method, args, previous_receipt] JSON lines (<=4096 bytes).
Replies are `token sequence method receipt`; only a checked reply permits another request.
EOF or uncertainty retains the mark for S7, except a retirement whose reply or directory sync failed: its record is
already deleted, so 143 then leaves no mark. A refused or failed claim leaves none of its own either. No vendor or lifecycle launch.
"""
import json
import os
import secrets
import select
import signal
import sys
import time

import scope_owner as owner

METHODS = frozenset("set_phase register_scratch mark_scratch_removed record_writer_intent register_writer "
                    "finish_writer record_worker_intent register_worker finish_worker record_pen_intent "
                    "register_pen finish_pen record_debt clear_debt sync retire".split())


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


def serve(scope, anchor, day, shell_pid, cap, request=0, reply=1, **claim_options):
    """Own the read/write endpoints in a dedicated process, never the request writer.
    Return 143 retaining the mark on channel loss (but see retire, above); never acknowledge failed persistence.
    Children lose endpoints and flock on fork AND exec.
    """
    deadline, cancelled, active, claim, why = time.monotonic() + cap, [], [request, reply], None, []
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
                    or method not in METHODS or not isinstance(args, list) or pending or cancelled):
                raise ValueError("unacknowledged or invalid request")
            getattr(claim, method)(tok, *args)
            receipt = acknowledge(seq, method)
            if method == "retire":
                return 0
            sequence += 1
    except (EOFError, OSError, owner.OwnerError, ValueError, TypeError, RecursionError) as error:
        why.append(str(error))
        if claim is not None:
            try:
                claim.set_phase(claim.token, "recovering")
            except owner.OwnerError as mark:
                why.append("%s: %s" % ("retained mark" if os.path.lexists(claim.record_path)
                                       else "no mark remains", mark))
    finally:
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
