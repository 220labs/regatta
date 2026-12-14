"""The next-run marker can arrive during the watcher's idle-limit read; no process or network."""
import contextlib
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch


class IdleWait(unittest.TestCase):
    def test_marker_arrives_during_idle_check(self):
        with tempfile.TemporaryDirectory(prefix="idle-wait-") as root, contextlib.ExitStack() as ctx:
            ctx.enter_context(patch.dict(os.environ, {"HOME": root, "REGATTA_CONFIG": root}))
            source = Path(__file__).resolve().parents[1] / "bin/dispatch-rc"
            loader = importlib.machinery.SourceFileLoader("idle_wait_rc", str(source))
            spec = importlib.util.spec_from_loader(loader.name, loader)
            d = importlib.util.module_from_spec(spec)
            loader.exec_module(d)
            path = str(Path(root) / "run.json")
            record = {"status": "idle"}

            def idle_limit(path, st):
                # after() writes this once the previous marker sample has already happened.
                Path(path + ".next").touch()
                return d._idle_limit(path, st, record, None)

            for name, value in {"run_max_s": 3600, "cap_key": "cap", "same": True,
                    "session_record": record, "lands_after": True, "hold_awake": None,
                    "limit_stop": None, "limit_turn": None, "login_turn": None,
                    "nudge_api_error": False, "api_error_turn": None, "last_kind": None,
                    "close_window": None, "end_session": True}.items():
                ctx.enter_context(patch.object(d, name, return_value=value))
            ctx.enter_context(patch.object(d.RC, "idle_hours", return_value=700 / 3600))
            ctx.enter_context(patch.object(d, "idle_limit", side_effect=idle_limit))
            finish = ctx.enter_context(patch.object(d, "finish", return_value=0))
            st = {"mode": "rc", "session": "fixture", "idle": 100000}
            self.assertEqual(d.watch_loop(path, st, time.time(), True, time.time()), 0)
            self.assertEqual(finish.call_args[0][2], "idle 11 min, the next run waiting")


if __name__ == "__main__":
    unittest.main()
