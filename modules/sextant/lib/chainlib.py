"""Bounded, signal-forwarding supervisor for `sparks --chain`."""
from __future__ import annotations

import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from typing import Callable, Dict, Optional, Sequence, Tuple


CHAIN_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)
PASS_TIMEOUT = 3 * 3600
CANCEL_GRACE = 5.0
REAP_WAIT = 1.0


def _flush_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            try:
                stream.flush()
            except (OSError, ValueError):
                continue


def _stop_group(pid: int) -> None:
    """Kill PID's process group (or PID alone before setsid) and reap it, waiting REAP_WAIT at most."""
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        try:
            os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    end = time.monotonic() + REAP_WAIT
    try:
        while not os.waitpid(pid, os.WNOHANG)[0] and time.monotonic() < end:
            time.sleep(.01)
    except ChildProcessError:
        pass


def _signal_pass(pid: int, sig: int) -> None:
    """Signal the pass and its children alike, or PID alone before setsid. SIGINT to the pass alone
    makes its subprocess.run kill the command it waits on, a git holding index.lock among them."""
    try:
        os.killpg(pid, sig)
    except (ProcessLookupError, PermissionError):
        try:
            os.kill(pid, sig)
        except (ProcessLookupError, PermissionError):
            pass


def _end_stragglers(pgid: int, grace_deadline: float) -> None:
    """End what an exited pass left in its group: ask first and wait until the grace ends, since a
    git killed outright leaves index.lock behind."""
    try:
        os.killpg(pgid, signal.SIGTERM)
        while time.monotonic() < grace_deadline:
            os.killpg(pgid, 0)
            time.sleep(.02)
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):  # none left (macOS: EPERM on a zombie-only group)
        pass


def _read_error(fd: int) -> Optional[Exception]:
    """Rebuild an exec/chdir error sent from the fork worker, or None."""
    with open(fd, "rb", 0, closefd=False) as fh:
        raw = fh.read(100)  # None when the other end closes late on a nonblocking pipe
    if not raw:
        return None
    name, _, number = raw.decode(errors="replace").partition(":")
    if number.isdigit():
        return OSError(int(number), os.strerror(int(number)))
    return ValueError() if name == "ValueError" else OSError()


def _exec_pass(
    command: Sequence[str],
    env: Dict[str, str],
    cwd: str,
    held_fd: Optional[int],
    errors: int,
    mask: object,
    signals: Tuple[signal.Signals, ...],
) -> None:
    """Fork worker: release the inherited chain lock, take its own session, then exec."""
    try:
        if held_fd is not None:
            os.close(held_fd)
        os.setsid()  # its own group, and no terminal: a prompt fails at once, never stops the pass
        for sig in signals:
            signal.signal(sig, signal.SIG_DFL)
        for sig in (signal.SIGPIPE, signal.SIGXFSZ, signal.SIGCHLD):
            signal.signal(sig, signal.SIG_DFL)
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        os.chdir(cwd)
        os.execvpe(command[0], list(command), env)
    except (OSError, ValueError) as exc:
        try:
            os.write(errors, f"{type(exc).__name__}:{getattr(exc, 'errno', None) or ''}".encode())
        except OSError:
            os._exit(127)
    finally:
        os._exit(127)


def run_pass(
    command: Sequence[str],
    env: Dict[str, str],
    cwd: str,
    held_fd: Optional[int],
    signals: Tuple[signal.Signals, ...],
    state: Dict[str, Optional[int]],
    timeout: float = PASS_TIMEOUT,
    cancel_grace: float = CANCEL_GRACE,
) -> Optional[int]:
    """Run one pass under one startup+execution deadline, forwarding cancellation signals."""
    errors, writer = os.pipe()
    os.set_blocking(errors, False)
    child: Optional[int] = None
    mask = None
    deadline = time.monotonic() + timeout
    forwarded, timed_out = False, False
    grace_deadline: Optional[float] = None
    _flush_stdio()
    try:
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, signals)
        if state["cancelled"] is not None:
            return None
        child = os.fork()
        if child == 0:
            os.close(errors)
            _exec_pass(command, env, cwd, held_fd, writer, mask, signals)
        os.close(writer)
        writer = None
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        mask = None
        while True:
            pid, status = os.waitpid(child, os.WNOHANG)
            if pid:
                _end_stragglers(child, grace_deadline or time.monotonic() + cancel_grace)
                child = None
                err = _read_error(errors)
                if err is not None and state["cancelled"] is None and not timed_out:
                    raise err
                if timed_out and state["cancelled"] is None:
                    raise subprocess.TimeoutExpired(command, timeout)
                return os.waitstatus_to_exitcode(status)
            now = time.monotonic()
            sig = state["cancelled"]
            if sig is not None and not forwarded:
                forwarded = True
                _signal_pass(child, sig)
                if grace_deadline is None:
                    grace_deadline = now + cancel_grace
            elif not timed_out and sig is None and now >= deadline:
                timed_out = True
                _signal_pass(child, signal.SIGTERM)
                grace_deadline = now + cancel_grace
            elif grace_deadline is not None and now >= grace_deadline:
                _stop_group(child)
                child = None
                if state["cancelled"] is not None:
                    return None
                raise subprocess.TimeoutExpired(command, timeout)
            target = grace_deadline if grace_deadline is not None else deadline
            time.sleep(min(.02, max(0.0, target - now)))
    finally:
        if mask is not None:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        if child is not None:
            _stop_group(child)
        os.close(errors)
        if writer is not None:
            os.close(writer)


def run_chain(
    configs: Sequence[Optional[Path]],
    sparks_path: Path,
    default_config: Path,
    lock_path: Path,
    home: Path,
    stamp: Callable[[str], None],
    *,
    dry: bool = False,
    pass_timeout: float = PASS_TIMEOUT,
    cancel_grace: float = CANCEL_GRACE,
) -> int:
    """Run each config's pass in order under chain.lock, forwarding cancellation signals."""
    if not configs:
        return 0
    held = None
    if not dry:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        held = open(lock_path, "w")
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            held.close()
            return 0
    signals = tuple(s for s in CHAIN_SIGNALS if signal.getsignal(s) is not signal.SIG_IGN)
    state: Dict[str, Optional[int]] = {"cancelled": None}

    def on_signal(signum: int, _frame: object) -> None:
        if state["cancelled"] is None:
            state["cancelled"] = signum

    previous = {sig: signal.signal(sig, on_signal) for sig in signals}
    chld = signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    try:
        held_fd = held.fileno() if held is not None else None
        cmd = [sys.executable, str(sparks_path), "--background", *(["--dry-run"] if dry else [])]
        for cfg in configs:
            if state["cancelled"] is not None:
                break
            env = dict(os.environ, SPARKS_CONFIG=str(cfg)) if cfg is not None else dict(os.environ)
            try:
                run_pass(
                    cmd,
                    env,
                    str(home),
                    held_fd,
                    signals,
                    state,
                    timeout=pass_timeout,
                    cancel_grace=cancel_grace,
                )
            except subprocess.TimeoutExpired:
                stamp(f"{cfg or default_config}: a pass ran over 3 h — stopped, the next run retries")
            except (OSError, ValueError) as exc:
                stamp(f"{cfg or default_config}: could not start ({type(exc).__name__})")
            if state["cancelled"] is not None:
                break
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        signal.signal(signal.SIGCHLD, chld)
        if held is not None:
            held.close()
    return 128 + state["cancelled"] if state["cancelled"] is not None else 0
