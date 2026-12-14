"""wharf-runs' check slots on this login, as the operations desk reads them (`ops`'s reads table, "check"):
moved out of bin/ops to keep it under quality's giant line."""

import os
from pathlib import Path


def read_check():
    """wharf-runs' check slots on this login: a slot-<i> dir whose `pid` runs, a ticket in queue/ whose
    name ends in a running pid (check's header). No slot dir is no check run yet: zero, not unread."""
    d = Path(os.environ.get("CHECK_SLOT_DIR") or Path.home() / "Library" / "Caches" / "check-slots")

    def alive(pid):
        try:
            if int(pid) <= 0:   # kill(0) is the process group, never a holder (hosts' checks(), the same rule)
                return False
            os.kill(int(pid), 0)
        except (ValueError, ProcessLookupError, OverflowError):
            return False
        except PermissionError:
            return True
        except OSError:
            return False
        return True
    try:
        if not d.is_dir():
            return {"slots_busy": 0, "waiting": 0}, None
        busy = 0
        for s in d.glob("slot-*"):
            try:
                busy += alive((s / "pid").read_text().strip())
            except OSError:
                pass
        q = d / "queue"
        # `.t.<pid>` is check's ticket being written, a moment before its rename
        waiting = sum(1 for t in (q.iterdir() if q.is_dir() else []) if not t.name.startswith(".") and alive(t.name.rsplit(".", 1)[-1]))
    except OSError as e:
        return None, "the check slots at %s are unreadable (%s)" % (d, e.strerror or type(e).__name__)
    return {"slots_busy": busy, "waiting": waiting}, None
