#!/usr/bin/env bash
# The headless wait publisher and requested-end cleanup share one record lock. No live processes or services.
set -u
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d) && [ -n "$T" ] || exit 2
trap 'rm -rf "$T"' EXIT
. "$D/config_fixture.sh"; fixture_config "$T/config"
export HOME="$T/fixhome"
mkdir -p "$HOME"
python3 - "$D/../bin/dispatch-rc" "$T" <<'PY'
import contextlib
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import threading
from unittest.mock import patch

loader = importlib.machinery.SourceFileLoader("rc_exit_test", sys.argv[1])
d = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(d)
record = os.path.join(sys.argv[2], "headless-record.json")
reason = "ended by dispatch --end (was busy)"
first = dict(topic="merge-same", repo=sys.argv[2], session="first")
other = dict(first, session="other")
with patch.object(d, "live", side_effect=[[(record, first)], [(record, other)]]) as live, \
        patch.object(d, "session_record", return_value={}), patch.object(d, "end_run", return_value=1) as stop:
    assert d.end("merge-same", sys.argv[2], "first") == 1
    assert d.end("merge-same", sys.argv[2], "first") == 1
    assert stop.call_count == 1 and stop.call_args.args[1] == first, stop.call_args_list
    assert all(call.kwargs == {"reap": False} for call in live.call_args_list)
print("  ok   a shutdown retry leaves a replacement session with the same topic alone")

for status, cut, initial, expected in (
        (0, False, {}, "exit 0"), (23, False, {}, "exit 23"),
        (143, True, {}, "max lifetime cap"), (143, False, {"ending": reason}, reason),
        (143, False, {"ending": reason, "ended": 123, "end_reason": reason}, reason)):
    d.save(record, dict(session="headless-status", **initial))
    subprocess.run([sys.executable, sys.argv[1], "headless-exit", record, str(status), str(int(cut))],
                   check=True, capture_output=True, text=True, timeout=20)
    got = d.load(record)
    assert got["process_exit"] == {"status": status, "source": "wait"}, got
    assert got["end_reason"] == expected, got
    assert got.get("cut") == ({"headless": True} if cut else None), got
    if initial.get("ended"):
        assert got["ended"] == initial["ended"], got
print("  ok   headless CLI: observed statuses, lifetime cuts and requested reasons retained")

for cut in (False, True):
    st = {"session": "headless-race", "mode": "headless", "last_status": "busy"}
    d.save(record, st)
    attempted, acquired = threading.Event(), threading.Event()
    original_lock = d.record_lock
    publisher = threading.Thread(target=lambda: d.headless_exit(record, 143, cut), daemon=True)

    @contextlib.contextmanager
    def observed_lock(path):
        publishing = threading.current_thread() is publisher
        if publishing:
            attempted.set()
        with original_lock(path):
            if publishing:
                acquired.set()
            yield

    def during_cleanup(retained):
        # finish() has read its retained state and still holds the real record lock here.
        assert "process_exit" not in retained
        publisher.start()
        assert attempted.wait(5), "the publisher never requested the shared record lock"
        assert not acquired.wait(0.1), "the publisher entered during requested-end cleanup"

    with patch.object(d, "record_lock", observed_lock), patch.object(d, "free_lock", during_cleanup), \
            patch.object(d, "end_session", return_value=True), patch.object(d, "close_window"), \
            patch.object(d, "ask_guard", return_value=None), patch.object(d, "say"), \
            patch.object(d, "stop_session_checks"), patch.object(d, "watcher_gone", return_value=False):
        try:
            assert d.end_run(record, dict(st), reason) == 0
        finally:
            if publisher.ident is not None:
                publisher.join(timeout=5)
        assert not publisher.is_alive(), "the headless publisher did not finish after cleanup"
        assert acquired.is_set(), "the publisher never acquired the shared record lock"
    got = d.load(record)
    assert got["process_exit"] == {"status": 143, "source": "wait"}, got
    assert got["end_reason"] == got["ending"] == reason, got
    assert got.get("cut") == ({"headless": True} if cut else None), got
print("  ok   publication during end_run cleanup waits for finish, retaining status and requested reason")
PY
