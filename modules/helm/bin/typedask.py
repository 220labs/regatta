"""typed-send's deaf rule and ships-default S3's scoped road: the readers stalls.typed_deaf and stalls_tick judge by (a
run's open asks in its ask.json, the scope's yard and its alias, whether a moved ask's skipper is gone). Split out of
stalls.py, which names every one of them as before. Stdlib only, Python 3.9."""
import json
import os
import subprocess
import time
from pathlib import Path

import helmlib

# typed-send's deaf rule (Do 3): a run whose skipper is a typed session kept on dispatch's own road (the record's
# manager_typed: no yard, a run the send road cannot carry) is held to the scope skipper's deaf rule
# (skipperlib.DEAF): its RELAYED ask unanswered DEAF while that session sits still (the registry's idle or waiting,
# skipperlib.STILL) moves to the scope's live skipper — the tick re-relays it there (action relay: bin/ask relay with
# that skipper's road), once. Before it an idle typed session matched neither the lease's lapse nor the stray-ask
# seam, and its run's asks waited for ever (the evolve chain, 2026-10-31). Judged where both can be read: the run on
# this host (its worktree's ask.json), the typed session in this host's registry. The ask moves to the scope's
# skipper live here (asklib.standing_skipper); with none, to the scope's yard (D1-B, the owner's pick in
# docs/typed-send-2026-11-02.md): the tick notes the ask there (`helm skipper --moved`, over the yard's ssh alias, or
# at home when this host is the yard), the yard's tick starts the skipper for it (skipperlib: an open moved ask is a
# need), and a later pass relays to that skipper once it is live. No scope, no yard, or a yard this host has no
# alias for: raised to the owner, the card saying why. A typed session that cannot be read here is never called deaf.
try:   # the scope skipper's own numbers, never a copy that drifts (review round 2)
    from skipperlib import DEAF as TYPED_DEAF, STILL as TYPED_STILL
except Exception:   # noqa: BLE001  # cq: broad-except a skipperlib that will not load: its values as of typed-send
    TYPED_DEAF, TYPED_STILL = 15 * 60, ("idle", "waiting")
# ships-default S3 (R12, R13, R16; the owner's D2 A): a run with no skipper names its scope at the put (the record's
# ship_scope, dispatch's DISPATCH_SCOPE), and that scope's skipper on the yard hears its asks. Its ask the run's own relay
# found no live skipper for (verdict none: off the yard, or no skipper up there) takes typed_deaf's yard road at once, no
# deaf wait: noted in the yard's moved store, which starts the skipper, then relayed to it once live. One no skipper took
# within SCOPED_RAISE of its first note is raised to the owner (R16: stalls_tick reads the yard road's `wait`).
SCOPED_RAISE = 30 * 60


def yard_wait(y, default):
    """The seconds a yard road's stall waits before it is raised (stalls_tick.decide): the road's own `wait` where it names
    one (a scope-marked run's ask, moved with no deaf wait first: R16's SCOPED_RAISE), else DEFAULT (a typed skipper's,
    its deaf minutes spent: YARD_START_WAIT), and DEFAULT for a wait that does not read."""
    try:
        return float(y.get("wait") or default) if y else default
    except (TypeError, ValueError, AttributeError):
        return default


def scoped_run(st):
    """True when the record is a run with no skipper that named its scope at the put (ships-default S3)."""
    return bool(st.get("ship_scope")) and not st.get("manager")


def typed_yard(scope, yard, host, key):
    """(yard, alias, why none) of SCOPE, whose yard typed_scope read: the ssh alias this host reaches it by (None when
    this host is the yard: its own helm is called). Enforces the core's one yard rule (common.scope_yard_allowed)
    both locally and remotely (through sendlib.yard_alias); any refusal is the why, and the ask is raised."""
    yard = (yard or "").strip()   # a hand-edited value, read as the one yard rule reads it
    if not yard:
        return None, None, "scope %s has no yard, so no skipper of it can be started for this run" % scope
    if yard.lower() == str(host).lower():
        try:
            c = helmlib._common()
            reg, torn = c.read_registry()
            if torn:
                return yard, None, "the registry %s does not read: no scope's yard can be told" % c.repos_json()
            ok, why = c.scope_yard_allowed(scope, yard, reg=reg or {}, key=key, me=host)
            if not ok:
                return yard, None, "scope %s's yard %s: %s" % (scope, yard, why)
        except Exception as e:   # noqa: BLE001  # cq: broad-except no core or unreadable: no road
            return yard, None, str(e)[:200] or "scope %s's yard %s cannot be judged here (%s)" % (scope, yard, e.__class__.__name__)
        return yard, None, None
    try:
        import sendlib
        alias = sendlib.yard_alias(scope, yard, key)
    except Exception as e:   # noqa: BLE001  # cq: broad-except sendlib.Refused, or a sendlib that will not load: no road
        return yard, None, str(e)[:200] or "scope %s's yard %s cannot be reached from here (%s)" % (scope, yard, e.__class__.__name__)
    if not alias:
        return yard, None, "scope %s's yard %s has no ssh alias here (wharf-runs/ssh), so its skipper cannot be reached" % (scope, yard)
    return yard, alias, None


def typed_moved_gone(row, live_sk, scope, host):
    """True when the skipper a moved ask went to is gone. One on another host (the yard's, D1-B) is read there, over
    the peer road (asklib.skipper_state): gone only when that host says so, never for a registry it cannot read."""
    mh = row.get("manager_host")
    if mh and str(mh).lower() != str(host).lower():
        try:
            import asklib
            return asklib.skipper_state({"manager": row.get("manager"), "manager_host": mh})[0] == "gone"
        except Exception:   # noqa: BLE001  # cq: broad-except unreadable is no proof of an end
            return False
    return row.get("manager") != live_sk and scope is not None


def typed_open_asks(wt, skipper, session=None, scoped=False):
    """The rows of the run's ask.json (bin/ask relay's record, in the worktree's git dir) still open: every one
    relayed to SKIPPER and delivered, and every one whose `manager` is another (the tick moved it: a relay rewrites
    the row, its verdict none or unreachable when the move found no road — still open, never dropped). SCOPED (a run
    with no skipper, ships-default S3): every open row, one its own relay found no skipper for included."""
    if not wt:
        return []
    try:
        r = subprocess.run(["git", "-C", str(wt), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, timeout=10)
        rows = (json.loads((Path(r.stdout.strip()) / "claude" / "ask.json").read_text()).get("asks") or []) if r.returncode == 0 else []
    except (OSError, ValueError, subprocess.TimeoutExpired, AttributeError):
        return []
    # this run's rows only (bin/ask relay records the asking session): a worktree's ask.json outlives its runs
    rows = [x for x in rows if isinstance(x, dict) and not x.get("answered") and (x.get("manager") or scoped)
            and x.get("doc") and x.get("item")
            and (not session or not x.get("session") or x.get("session") == session)
            and (scoped or x.get("manager") != skipper or x.get("verdict") not in ("none", "unreachable"))]
    # an answer bin/ask answer sent by the resume road (the run had ended) writes no `answered` here until the fresh
    # run applies it: an answer logged at or after the relay is that ask's answer (round 3's review: never deaf twice).
    # Main's ask-resume-road S3 removed the cache's resumed.jsonl this once read; every answer road still logs its
    # Relay row (bin/ask's log_answer), naming rel#item and the asking run's session (--to), on this host
    # …and, where that log keeps no words (a confidential scope's row, cr-s2-redo S6), in the repo's own git dir
    done = typed_answered(wt)
    return [x for x in rows if not any(r["ref"] == "%s#%s" % (x.get("rel") or "", x.get("item") or "")
                                       and r["t"] >= float(x.get("t") or 0)
                                       and (not x.get("session") or r["session"] == str(x.get("session"))[:8])
                                       for r in done)]


def typed_answered(wt=None):
    """The answers this host's bin/ask logged in the last three days, as {ref, t, session}: the interruption log's
    Relay rows of type answered or escalated (asklib.log_relay, plumb's attention.py: `<log dir>/attention/<yyyy-mm>.jsonl`,
    detail `<rel>#<item> — <body>`, session the first 8 of the run the answer is for); [] when none or unreadable. WT: the
    answers kept in that worktree's repo are read too (asklib.keep_answer: the same rows, an open repo's the ref alone)."""
    import datetime as _dt
    try:
        d = Path(os.environ["ATTENTION_LOG_DIR"]) if os.environ.get("ATTENTION_LOG_DIR") else helmlib._common().LOG_DIR / "attention"
    except (AttributeError, ImportError, OSError, TypeError):   # no core, no log: no answer read, the ask stays judged
        return []
    now = time.time()
    months = {_dt.datetime.fromtimestamp(now - k * 86400).strftime("%Y-%m") for k in (0, 3)}
    out, files = [], [d / ("%s.jsonl" % m) for m in sorted(months)]
    try:
        import asklib
        kept = asklib.kept_answers(wt)
        files += [kept] if kept else []
    except Exception:   # noqa: BLE001  # cq: broad-except an asklib that will not load: the shared log alone, as before
        pass
    for f in files:
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError):
            continue
        for line in lines:
            try:
                r = json.loads(line)
                if not (isinstance(r, dict) and r.get("event") == "Relay" and r.get("type") in ("answered", "escalated")):
                    continue
                t = _dt.datetime.fromisoformat(str(r.get("ts"))).timestamp()
            except (ValueError, TypeError):
                continue
            ref = str(r.get("detail") or "").split(" — ", 1)[0]
            if now - t < 3 * 86400 and "#" in ref:
                out.append({"ref": ref, "t": t, "session": str(r.get("session") or "")})
    return out


def typed_all_moved(st, host):
    """True when the run is a typed skipper's (manager_typed), judged here, and each of its open asks has moved away
    from that skipper (the tick's relay rewrote the row): its questions are the scope skipper's now."""
    if str(st.get("manager_typed") or "") not in ("1", "True", "true") or host != helmlib.host():
        return False
    rows = typed_open_asks(st.get("wt"), st.get("manager"), st.get("session"))
    return bool(rows) and all(r.get("manager") != st.get("manager") for r in rows)
