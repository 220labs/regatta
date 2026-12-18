"""fence.login_road under threads: council's arms reach it in parallel, and a thread must wait for the
import another thread still runs, never meet the half-built module (council examine arm, 2026-12-15)."""
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
import fence

SLOW = '''import time
time.sleep(0.3)   # the window in which a second thread would find this module half-built in sys.modules
def picked(*args):
    return "picked-stand-in"
'''


class RaceTests(unittest.TestCase):
    def test_parallel_first_use_waits_for_the_import(self):
        with tempfile.TemporaryDirectory(prefix="login-road-race.") as tmp:
            Path(tmp, "login_road.py").write_text(SLOW)
            saved = sys.modules.pop("login_road", None)
            sys.path.insert(0, tmp)   # ahead of fence's hooks folder, so the stand-in is the one imported
            try:
                results, errors = [], []

                def arm(delay):
                    # the first thread starts the import; the rest arrive while it sleeps, when the half-built
                    # module is already in sys.modules (all at once, each would still find none: no race)
                    time.sleep(delay)
                    try:
                        results.append(fence.login_road.picked("x"))
                    except Exception as e:   # the bug: AttributeError, partially initialized module
                        errors.append(repr(e))

                threads = [threading.Thread(target=arm, args=(0.1 * i,)) for i in range(3)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join(30)
                self.assertEqual(errors, [])
                self.assertEqual(results, ["picked-stand-in"] * 3)
            finally:
                sys.path.remove(tmp)
                sys.modules.pop("login_road", None)
                if saved is not None:
                    sys.modules["login_road"] = saved


if __name__ == "__main__":
    unittest.main()
