"""Charterer S7's local probes; no sender and no ladder firing is recorded here.

VS Code publishes focused/active window samples every 15 seconds. A sample older than
45 seconds, in the future, or of an unknown shape cannot establish presence. Remote
extension hosts publish nothing: a remote window is no evidence of presence at the yard.
The Claude app gate uses the account registry's one explicit primary Claude row.
Actual AskUserQuestion/PushNotification calls belong to the attended charterer, not a tick.
"""
import json
import math
import os
import time
from pathlib import Path

import charterlib
import surfaces

PRESENCE_MAX_AGE = 45


def presence(at=None):
    """(present, why) on this machine, from the extension's short-lived window samples."""
    at = time.time() if at is None else at
    try:
        files = (surfaces.CONFIG / "state" / "helm" / "presence").glob("*.json")
        for p in files:
            try:
                d = json.loads(p.read_text())
                t = d.get("t") if isinstance(d, dict) else None
                if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t):
                    continue
                if d.get("focused") is True and d.get("active") is True and 0 <= at - t <= PRESENCE_MAX_AGE:
                    return True, "a local VS Code window is focused and active"
            except (OSError, ValueError, OverflowError, RecursionError):
                continue
    except OSError:
        pass
    return False, "no fresh focused and active local VS Code window"


def _real(p):
    """p resolved, or None for no home or one that cannot resolve (a link loop on Python 3.12 and older)."""
    try:
        return None if p is None else p.resolve()
    except (OSError, RuntimeError):
        return None


def primary():
    """(primary, why): exact one primary Claude row, matched by its resolved config dir.

    No fallback to a login label or to whichever row comes first. An unreadable registry,
    ambiguous home, or primary flag of the wrong type cannot authorize a phone push.
    """
    path = Path(os.environ.get("ACCOUNTS_FILE") or surfaces.CONFIG / "lighthouse" / "accounts.json")
    try:
        reg = json.loads(path.read_text())
        rows = reg.get("accounts") if isinstance(reg, dict) else None
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise ValueError("accounts must be a list of rows")
        rows = [r for r in rows if r.get("provider", "claude") == "claude"]
        if any("primary" in r and not isinstance(r["primary"], bool) for r in rows):
            raise ValueError("primary must be a boolean")
        primaries = [r for r in rows if r.get("primary") is True]
        if len(primaries) != 1:
            raise ValueError("exactly one primary Claude row is required")
        c = charterlib.helmlib._common()
        here = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser().resolve()
        # each row resolves on its own: another row's looped or broken home matches nothing and decides nothing
        homes = [_real(c.account_home(r)) for r in rows]
        target = _real(c.account_home(primaries[0]))
        if target is None or sum(p == here for p in homes) != 1:
            return False, "this config dir has no unique Claude account row"
        if target == here:
            return True, "this config dir is the primary Claude account"
        return False, "this config dir is not the primary Claude account"
    except (ImportError, OSError, RuntimeError, TypeError, ValueError) as e:
        return False, "the primary Claude account cannot be established (%s)" % type(e).__name__


def probe():
    """Local eligibility only. Neither tool availability nor phone delivery is inferred."""
    mark = charterlib.unattended()
    # a missing marker does not prove attendance (traps-guards), nor does the CLI's 1 alone: a dispatched run
    # carries 1 too, so the unattended markers come first; `claude -p` sets 0
    att = os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") or ""
    caller = ("unattended caller (%s)" % mark if mark else
              "a non-interactive caller, as `claude -p` is (CLAUDE_CODE_SESSION_ATTENDED=0)" if att == "0" else
              "attendance not established (CLAUDE_CODE_SESSION_ATTENDED is not 1)" if att != "1" else
              "no Claude Code session id" if not os.environ.get("CLAUDE_CODE_SESSION_ID") else None)
    present, pwhy = presence()
    own, owhy = primary()
    # the integrated terminal says TERM_PROGRAM; the side panel names its entrypoint and passes on the TERM_PROGRAM
    # VS Code was started with (none, unless `code` ran in another terminal). Another terminal can inherit the
    # entrypoint too, and nothing here tells the two apart, so that pair holds and says so; S8's probe settles it
    term = os.environ.get("TERM_PROGRAM") or ""
    panel = os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "claude-vscode"
    vscode = term == "vscode" or (not term and panel)
    nwhy = ("VS Code not established (its side panel's entrypoint, but TERM_PROGRAM names another terminal)" if panel else
            "this session is not in VS Code")
    return {
        "vscode-question": {"eligible": not caller and vscode and present,
                            "why": caller or (pwhy if vscode else nwhy),
                            "tool": "AskUserQuestion", "road": "none"},
        "claude-app": {"eligible": not caller and own, "why": caller or owhy,
                       "tool": "PushNotification", "road": "none",
                       "requires": "an observed phone push from the primary session, Remote Control and mobile push on (D1-A)"},
    }
