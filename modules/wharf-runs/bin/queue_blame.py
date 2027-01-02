#!/usr/bin/env python3
"""queue_blame.py — S7 of docs/queue-no-eat-2026-11-16.md: blame, breakers, poison, bounds and health.

Pure stdlib, Python 3.9. Loaded by dispatch-queue to:
  1. Parse and validate the queue's live `limits` rows (R16).
  2. Reconstruct `(host, kind)`, `(host, arm:<arm>)` and `(*, arm:<arm>)` breakers from the moves log
     (`log/<day>/<host>.jsonl`), coalescing provisional `settle` + `finish-result` lines per lease (S8).
  3. Gate claims on open/canary breakers and enforce at most one live trial claim on half-open breakers,
     clearing the trial marker whenever that lease ends so no trial outlives its attempt (R14, I5).
  4. Judge poison jobs (sole-host failures, repeated code across proved-well hosts, failed everywhere
     while breakers stay closed) with the fleet-code guard, and strike attempts / unpark `by_evidence`
     jobs when a host's breaker later opens (R12, R13).
  5. Format `dispatch-queue health` snapshots and expose the reference transition interface for the
     twenty simulation scenarios (sim.py's nineteen plus the host-and-arm login fault scenario).
"""
from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any, Callable

QUEUED, RESERVED, RUNNING, LANDING, PARKED, DONE = "queued", "reserved", "running", "landing", "parked", "done"
LIVE = (RESERVED, RUNNING)
STORE_LIVE = ("claimed", "waiting", "running")
CLASSES = ("wait", "host", "arm", "job", "unfinished", "unknown")
HOSTISH = ("host", "unknown", "lost")
COUNTED = ("host", "unknown", "lost", "unfinished")
# park-prevention S4 (its D3-B, R12): an end the host is to blame for spends the step's budget once per host, so a job
# parks on its own faults, not on one host's (14 trace-push failures on one host across 9 jobs parked one of them).
# `unknown` stays counted per end: it may be the job's. The hard cap (`failed`) still counts every one, and a job only
# one host may take parks by check_poison's only-host rule; the host's own card is its breaker's, not this count's.
HOST_ONCE = ("host", "lost")
PROOFS = ("landed", "cancelled", "superseded")
REMEDIABLE = ("base conflicts",)
GOOD_OUTCOMES = ("built", "launched", "landed")
_WORDED_RE = re.compile(r"^(?:\*|[A-Za-z0-9][A-Za-z0-9._-]*):")

# key -> (lim_field, default, min_val, max_val_or_enum_tuple)
LIMIT_SPECS: dict[str, tuple[str, int | str, int, int | tuple[str, ...]]] = {
    "wharf-runs/queue-ledger": ("queue_ledger", "on", 0, ("on", "off")),
    "wharf-runs/step-attempts": ("attempts", 5, 1, 50),
    "wharf-runs/step-unfinished": ("unfinished", 2, 0, 20),
    "wharf-runs/step-hard": ("attempts_hard", 10, 1, 100),
    "wharf-runs/step-expiries": ("expiries", 3, 1, 20),
    "wharf-runs/step-backoff": ("backoff", 600, 0, 86400),
    "wharf-runs/step-backoff-max": ("backoff_max", 7200, 0, 604800),
    "wharf-runs/host-skip": ("skip", 3600, 0, 86400),
    "wharf-runs/host-skip-max": ("skip_max", 28800, 0, 604800),
    "wharf-runs/poison-hosts": ("poison_hosts", 2, 2, 20),
    "wharf-runs/poison-fails": ("poison_fails", 3, 1, 20),
    "wharf-runs/only-host-fails": ("only_host_fails", 3, 1, 20),
    "wharf-runs/fleet-code": ("fleet_code", 3, 2, 50),
    "wharf-runs/fleet-window": ("fleet_window", 3600, 60, 86400),
    "wharf-runs/breaker-trip": ("trip", 3, 1, 12),   # a ring keeps 12 ends: a higher trip could never be met
    "wharf-runs/breaker-cool": ("cool", 3600, 60, 86400),
    "wharf-runs/breaker-cool-max": ("cool_max", 28800, 60, 604800),
    "wharf-runs/arm-trip": ("arm_trip", 4, 2, 50),
    "wharf-runs/arm-window": ("arm_window", 1800, 60, 86400),
    "wharf-runs/arm-cool": ("arm_cool", 1800, 60, 86400),
    # park-prevention S4 (R13): a landing handed back unstarted, its host's skip and the count that parks it
    "wharf-runs/handback-wait": ("handback_wait", 600, 60, 86400),
    "wharf-runs/handback-wait-max": ("handback_wait_max", 7200, 60, 86400),
    "wharf-runs/handback-park": ("handback_park", 5, 1, 50),
    # queue-root-cause S35 (D3-B): how long a drawn vendor arm may wait before it is drawn again: its breakers open, or
    # free to start with no start
    "wharf-runs/redraw-shut": ("redraw_shut", 1800, 60, 604800),
    "wharf-runs/redraw-busy": ("redraw_busy", 7200, 60, 604800),
    "wharf-runs/queue-unclaimed": ("unclaimed", 21600, 60, 604800),
    "wharf-runs/landing-max": ("landing_max", 172800, 600, 1209600),
    "wharf-runs/land-park-bound": ("land_park_bound", 3600, 60, 604800),
    # queue-root-cause S5 (R5): how long built work waits before the lander puts its landing: one pass
    "wharf-runs/land-put-bound": ("land_put_bound", 600, 60, 604800),
    "wharf-runs/retire-floor": ("retire_floor", 21600, 3600, 604800),   # 1 h: Hosts.put's RETIRE_GUARD_S is half of it
    "wharf-runs/done-ttl": ("done_ttl", 604800, 3600, 5184000),
    # park-wakes-redo S5 (R2): the park pass's switch, and the actions a host's pass takes, whatever their kind or store
    "wharf-runs/redrive": ("redrive", "dry", 0, ("off", "dry", "on")),
    "wharf-runs/redrive-per-pass": ("redrive_per_pass", 3, 1, 20),
}

LIMITS: dict[str, Any] = {
    field: default for field, default, _, _ in LIMIT_SPECS.values()
}
# reserve_ttl is S5's own row (`wharf-runs/reserve-ttl`, read by dispatch-queue's reserve_ttl_s in minutes), so it is
# the simulation's field here alone; step-expiries, S5's other bound, is a row above (S7's landing review)
LIMITS.update(
    reserve_ttl=1800,
    takeover="evidence", ttl=45 * 60, self_stop=35 * 60, silent=30 * 60,
    poison_clean=False, remedy=1, guard=False, elsewhere=False,
)


def canon_limit_key(key: str) -> str:
    k = (key or "").strip()
    return k if "/" in k else "wharf-runs/" + k


def parse_limit(
    key: str, rows: list[str] | None, why: str | None,
) -> tuple[int | str | None, str | None]:
    """Parse a plain queue limit from config_read(key) -> (value, error_or_None)."""
    full = canon_limit_key(key)
    spec = LIMIT_SPECS.get(full)
    if spec is None:
        return None, "unknown queue limit %r" % key
    _, default, lo, hi = spec
    if why:
        return None, "does not read (%s)" % why
    if not rows:
        return default, None
    toks, worded, in_word, noted = [], [], False, False
    for line in rows:
        parts = line.split()
        cut = next((i for i, t in enumerate(parts) if t.startswith(("#", "("))), len(parts))
        for tok in parts[:cut]:
            if _WORDED_RE.match(tok):
                in_word, noted = True, False
                worded.append(tok)
            elif in_word:
                worded.append(tok)
            elif not noted:
                toks.append(tok)
        opened = parts[cut].startswith("(") and not parts[-1].endswith(")") if cut < len(parts) else False
        if cut < len(parts) and not in_word and (toks or opened or line.strip() == "#"):
            noted = True
    if not toks and not worded:
        return None, "holds no value outside its notes (%r)" % " ".join(rows)[:40]
    if worded or len(toks) != 1:
        return None, "is %r, not one plain value" % " ".join(toks or worded)[:40]
    raw = toks[0]
    if isinstance(hi, tuple):
        low = raw.lower()
        if low in hi:
            return low, None
        return None, "must be %s (got %r)" % ("|".join(hi), raw[:40])
    if not re.fullmatch(r"0|[1-9]\d*", raw):
        return None, "must be a whole number %d-%d with no leading zero (got %r)" % (lo, hi, raw[:40])
    val = int(raw)
    if not (lo <= val <= hi):
        return None, "must be between %d and %d (got %d)" % (lo, hi, val)
    return val, None


# queue-root-cause S19 (docs/queue-root-cause-2026-12-15.md): the tug's three switches, each a project-shaped limit with
# one writer, so no writer reads another's word back to keep it. tug-s1 is the fortnight's verdict (plumb's step-report
# alone), tug-s2 the dry week's (`helm tug --report` alone), tug-live the mode, which only a person sets. This is their
# one parser and effective view: helm, plumb and the lander read a scope through tug_view, never the three files.
# It knows no receipt (S29): a caller about to act asks tugpublish.dry_why, or `dispatch-queue tug receipt`, as well.
TUG_LIVE_KEY = "wharf-runs/tug-live"
# key -> (default, the words a scope's own line takes); `limits` declares the same
TUG_SPECS: dict[str, tuple[str, tuple[str, ...]]] = {
    "wharf-runs/tug-s1": ("off", ("off", "pass", "fail")),
    "wharf-runs/tug-s2": ("off", ("off", "pass", "fail")),
    TUG_LIVE_KEY: ("auto", ("auto", "off", "canary", "on")),
}
TUG_ANY = ("off", "auto")   # a verdict and a start are one scope's: a `*:` line may only hold back
TUG_HOLDS = ("off", "fail")   # the words that stop a scope (`regatta limit`'s HOLDS is the same)
TUG_CANARY = 10   # the canary landings a scope completes before `on` counts


def tug_value(key: str, entries: list[tuple[str, str]], why: str | None, word: str) -> tuple[str | None, str | None]:
    """(value, error) of switch KEY for scope word WORD, from common.config_read_project's (ENTRIES, WHY). Its own line,
    then `*:`, then the default; but `*:off` on tug-live is the brake for every scope and stands over an own line. A
    line that does not read is an error, never the next line's word."""
    default, words = TUG_SPECS[key]
    if why:
        return None, "does not read (%s)" % why
    got: dict[str, str] = {}
    for w in ("*", word):
        vals = {v.lower() for x, v in entries if x == w}
        if not vals:
            continue
        takes = [x for x in words if w != "*" or x in TUG_ANY]
        if len(vals) > 1 or not vals <= set(takes):
            return None, "%s line must be one of %s (got %s)" % (
                "the `*:`" if w == "*" else "the scope's", "|".join(takes), ", ".join(repr(v[:40]) for v in sorted(vals)))
        got[w] = vals.pop()
    if key == TUG_LIVE_KEY and got.get("*") == "off":
        return "off", None
    return got.get(word, got.get("*", default)), None


def tug_entries(common: Any, key: str) -> tuple[list[tuple[str, str]], str | None]:
    """common.config_read_project's (entries, why) for switch KEY, with a live layer that is there and does not read
    said, and so is one with no line in it: the core reads either as no layer, which would lift a brake or bring back the pass under a fail."""
    live = common.CONFIG / common.LIVE / key
    for path in (common.CONFIG / key, live):
        try:
            path.lstat()   # a dangling link is there
        except FileNotFoundError:
            if any(d.is_symlink() and not d.exists() for d in list(path.parents)[:3]):   # so is a folder's, up to CONFIG
                return [], "%sa folder on its way is a dangling link" % ("its live layer: " if path == live else "")
            continue
        except OSError as x:
            return [], x.strerror or type(x).__name__
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as x:
            return [], "%s%s" % ("its live layer: " if path == live else "", type(x).__name__)
        # `regatta limit` removes a layer left with no line, so one that holds none is a cut write
        if path == live and not common.config_project_entries(text.splitlines()):
            return [], "its live layer: holds no line"
        if path == live and key not in common.live_keys():
            return [], "its live layer: this checkout does not declare the key"
        # the core drops a note's words, which the overlay writes one per line; a hand-written `off` among them is a stop
        if any(t.lower() in TUG_HOLDS for t in common.config_dropped(text.splitlines())):
            return [], "a value with no scope stands after a note"
    entries, why = common.config_read_project(key)
    if any(w.lower() == common.SCOPE_MARK[:-1] and re.match(r"[0-9a-f]{8}:", v.lower()) for w, v in entries):
        return [], "a line stands under a whole marker, where the bare 8 hex belongs"
    return entries, why


def tug_word(common: Any, scope: Any, reg: Any = None) -> tuple[str | None, str | None]:
    """(word, why): the word SCOPE's lines stand under. An open scope's is its name; a confidential one's the 8 hex of
    its common.scope_marker, as a queue id names its store, since `--all` writes the line on every host. SCOPE is a
    registry name in any case, a marker or the word itself; one this host's registry (or REG, one already read) does not
    name, a word two scopes share, or a name two differ in by case alone, is none."""
    word, _, why = _tug_words(common, scope, reg)
    return word, why


def _tug_words(common: Any, scope: Any, reg: Any = None) -> tuple[str | None, str | None, str | None]:
    """tug_word's (word, why) with, between them, the word SCOPE's lines stood under before it was flagged confidential,
    or before that flag was lifted."""
    name = str(scope or "").strip()
    if not name:
        return None, None, "no scope named"
    if reg is None:
        reg, torn = common.read_registry()
        if torn:
            return None, None, "the registry does not read here"
    scopes = (reg or {}).get("scopes") or {}
    secret = common.confidential_scopes(reg=reg or {})
    mark = common.SCOPE_MARK
    words = {n: common.scope_marker(n)[len(mark):] if n in secret else n.lower() for n in scopes}
    hit = name if name in scopes else common.scope_of_marker(name, reg=reg or {}) if name.startswith(mark) else next(
        (n for n, w in words.items() if name.lower() in (w, n.lower())), None)
    if hit is None:
        return None, None, "no such scope in the registry here"
    if list(words.values()).count(words[hit]) != 1 or sum(n.lower() == hit.lower() for n in scopes) != 1:
        return None, None, "two scopes share its word"
    grammar = common.load_source("tug_limit_values", str(Path(common.__file__).with_name("limit_values.py")))
    if not grammar.PROJECT.fullmatch(words[hit]):
        return None, None, "its name cannot stand before a limit's value"
    return words[hit], hit.lower() if hit in secret else common.scope_marker(hit)[len(mark):], None


def tug_effective(live: str, s1: str, s2: str, canary: Any = None) -> tuple[str, str]:
    """(mode, why): off, canary or on, from the three switches as read. off wins, then a failed verdict. auto enters
    canary on both passes; `canary` starts one with no verdict (a scope too small for one); `on` counts only with
    CANARY, the canary landings the scope completed, at TUG_CANARY: unknown (None) is none, and never falls to canary."""
    if live == "off":
        return "off", "set off"
    failed = [n for n, v in (("s1", s1), ("s2", s2)) if v == "fail"]
    if failed:
        return "off", "%s failed" % " and ".join(failed)
    if live == "canary":
        return "canary", "set canary"
    if live == "on":
        if _whole(canary) >= TUG_CANARY:
            return "on", "set on"
        return "off", "on needs %d completed canary landings (%s)" % (
            TUG_CANARY, "unread" if canary is None else _whole(canary))
    if live == "auto" and s1 == s2 == "pass":
        return "canary", "both verdicts pass"
    return "off", "no pass from %s" % " and ".join(n for n, v in (("s1", s1), ("s2", s2)) if v != "pass")


def tug_view(common: Any, scope: Any, canary: Any = None) -> dict[str, Any]:
    """The effective view of SCOPE's switches on this host, read now: `mode` (off|canary|on) and its `why`, `s1`, `s2`
    and `set` (tug-live) as read, None for one that did not, and `own`, those of the three the scope's own line gives.
    Anything unread is mode off."""
    word, was, why = _tug_words(common, scope)
    out: dict[str, Any] = {"mode": "off", "why": why, "word": word, "set": None, "s1": None, "s2": None, "own": []}
    if word is None:
        return out
    errs = []
    for field, key in (("set", TUG_LIVE_KEY), ("s1", "wharf-runs/tug-s1"), ("s2", "wharf-runs/tug-s2")):
        entries, unread = tug_entries(common, key)
        out[field], err = tug_value(key, entries, unread, word)
        if out[field] is not None and any(w == word for w, _ in entries):
            out["own"].append(field)
        if err:
            errs.append("%s: %s" % (key, err))
        elif key == TUG_LIVE_KEY and any(w == was and v.lower() != "auto" for w, v in entries):
            errs.append("%s: a line stands under the word this scope had before its confidential flag changed" % key)
    if errs:
        out["why"] = "; ".join(errs)
        return out
    out["mode"], out["why"] = tug_effective(out["set"], out["s1"], out["s2"], canary)
    return out


def tug_text(view: dict[str, Any]) -> str:
    """The view as one diagnostic word: `mode=off,s1=off,s2=off`, a verdict that did not read as `unread`."""
    return "mode=%s,s1=%s,s2=%s" % (view["mode"], view["s1"] or "unread", view["s2"] or "unread")


def _whole(v: Any) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0


def _low(v: Any) -> str:
    return v.lower() if isinstance(v, str) else ""


def bare_key(k: Any) -> str:
    s = str(k or "")
    return s.split(":", 1)[1] if ":" in s else s


def kind_of(ekind: str, arm: str) -> str:
    return "%s:%s" % ("finish" if ekind == "finish" else "build", arm or "claude")


def arm_kind(arm: str) -> str:
    return "arm:%s" % (arm or "claude")


def new_state(fleet: tuple[str, ...] | list[str] = (), retired: tuple[str, ...] | list[str] = ()) -> dict[str, Any]:
    return {
        "health": {},
        "log": [],
        "recent_fails": [],
        "job_parks": {},
        "fleet": [_low(h) for h in fleet if _low(h)],
        "retired": [_low(h) for h in retired if _low(h)],
    }


def _h(state: dict[str, Any], host: str, kind: str) -> dict[str, Any]:
    return state["health"].setdefault(
        "%s|%s" % (host, kind),
        {"state": "closed", "ring": [], "until": 0, "trips": 0, "trial": None, "canary": False},
    )


def breaker(state: dict[str, Any], host: str, kind: str, now: int) -> str:
    """closed, open, canary (cool-down passed; probe owed) or half (one trial claim)."""
    h = state["health"].get("%s|%s" % (host, kind))
    if not h:
        return "closed"
    if h["state"] == "open" and now >= h["until"]:
        return "half" if h["canary"] else "canary"
    return str(h["state"])


def canary(
    state: dict[str, Any], host: str, kind: str, ok: bool, now: int, lim: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Record a canary probe result once cool-down has passed (R14)."""
    lim = LIMITS if lim is None else lim
    if breaker(state, host, kind, now) != "canary":
        return False, "no canary owed"
    h = _h(state, host, kind)
    if ok:
        h["canary"] = True
        if host == "*":
            h.update(state="closed", trips=0, trial=None, canary=False, ring=[])
            state["log"].append({"at": now, "key": None, "move": "breaker-closed", "host": host, "kind": kind, "by": "canary"})
        return True, "passed"
    cool = min(lim["cool"] * (2 ** h["trips"]), lim["cool_max"]) if host != "*" else lim["arm_cool"]
    h.update(until=now + cool, canary=False, trial=None)
    h["trips"] += 1
    state["log"].append({"at": now, "key": None, "move": "breaker-open", "host": host, "kind": kind, "trips": h["trips"], "by": "canary"})
    return True, "failed"


def claim_hold(state: dict[str, Any], host: str, ekind: str, arm: str, now: int, fleet_arm: bool = True,
               host_arm: bool = True) -> str | None:
    """Why HOST may not claim an entry of (EKIND, ARM) under active breakers, or None. HOST_ARM False skips this
    host's own (host, arm) breaker as FLEET_ARM False skips the fleet's: the unclaimed park reads neither, since an
    arm fault never parks a job (R12; "an arm down six hours fleet-wide parks nothing", S7's landing review)."""
    h = _low(host)
    for bk in (kind_of(ekind, arm),) + ((arm_kind(arm),) if host_arm else ()):
        st = breaker(state, h, bk, now)
        row = state["health"].get("%s|%s" % (h, bk)) or {}
        if st in ("open", "canary") or (st == "half" and row.get("trial") is not None):
            return "this host's %s breaker is %s" % (bk, st)
    if fleet_arm:
        ast = breaker(state, "*", arm_kind(arm), now)
        if ast in ("open", "canary"):
            return "the %s arm's breaker is %s" % (arm, ast)
    return None


def mark_trial(state: dict[str, Any], key: str, lease_n: int, host: str, ekind: str, arm: str, now: int) -> list[str]:
    """Assign [KEY, LEASE_N] as the one trial claim for any half-open breaker on HOST."""
    h, k = _low(host), bare_key(key)
    marked = []
    for bk in (kind_of(ekind, arm), arm_kind(arm)):
        if breaker(state, h, bk, now) == "half":
            row = _h(state, h, bk)
            if row["trial"] is None:
                row["trial"] = [k, lease_n]
                marked.append("%s|%s" % (h, bk))
    return marked


def clear_trial(state: dict[str, Any], key: str, lease_n: int, host: str, ekind: str, arm: str) -> tuple[bool, bool]:
    """Clear trial markers matching [KEY, LEASE_N] on (host, kind) and (host, arm); return which matched."""
    h, k = _low(host), bare_key(key)
    target = [k, lease_n]
    hk = _h(state, h, kind_of(ekind, arm))
    ha = _h(state, h, arm_kind(arm))
    was_hk = hk["trial"] == target
    was_ha = ha["trial"] == target
    if was_hk:
        hk["trial"] = None
    if was_ha:
        ha["trial"] = None
    return was_hk, was_ha


def clear_trial_for_key(state: dict[str, Any], key: str, lease_n: int = 0) -> bool:
    """Clear any half-open trial marker naming KEY (and LEASE_N when non-zero) across every breaker (I5)."""
    k = bare_key(key)
    cleared = False
    for hrow in (state.get("health") or {}).values():
        tr = hrow.get("trial")
        if isinstance(tr, list) and len(tr) == 2 and tr[0] == k and (not lease_n or tr[1] == lease_n):
            hrow["trial"] = None
            cleared = True
    return cleared


def _open_breaker(
    state: dict[str, Any], host: str, kind: str, now: int, lim: dict[str, Any], **extra: Any,
) -> dict[str, Any]:
    h = _h(state, host, kind)
    cool = min(lim["cool"] * (2 ** h["trips"]), lim["cool_max"])
    h.update(state="open", until=now + cool, trial=None, canary=False)
    h["trips"] += 1
    ev = dict({"at": now, "key": None, "move": "breaker-open", "host": host, "kind": kind,
               "trips": h["trips"], "until": h["until"]}, **extra)
    state["log"].append(ev)
    return ev


def _well_since(state: dict[str, Any], host: str, kind: str, t: int, key: str = "", clean: bool = False) -> bool:
    ring = (_h(state, host, kind))["ring"]
    if clean and any(r[1] == "bad" and r[3] >= t and r[0] != key for r in ring):
        return False
    return any(r[1] == "good" and r[3] > t for r in ring)


def _entry_attempts(e: dict[str, Any]) -> list[dict[str, Any]]:
    raw = e.get("history") if "history" in e else e.get("attempts")
    return [a for a in raw if isinstance(a, dict)] if isinstance(raw, list) else []


def _step_attempts_store(e: dict[str, Any]) -> list[dict[str, Any]]:
    if "history" in e:
        since = _whole(e.get("step_since"))
        return [a for a in _entry_attempts(e) if _whole(a.get("i")) >= since]
    return _entry_attempts(e)[_whole(e.get("since")):]


def _norm_arm(raw: Any) -> str:
    # an attempt written before S7 holds the raw DISPATCH_ARM word, `<arm>:<coin>:<date>:<n>` (buildercoin's
    # grammar): its arm is the name before the first colon, and buildercoin's ARMS name argon an agy arm (S7's review)
    s = _low(raw).strip().split(":", 1)[0]
    if not s:
        return "claude"
    if s == "codex" or s.startswith("gpt-"):
        return "codex"
    if s in ("agy", "antigravity") or s.startswith(("argon", "carbon", "neon", "hydrogen", "gemini")):
        return "antigravity"
    if s == "vendor":
        return "vendor"
    return "claude"


def _attempt_kind(e: dict[str, Any], a: dict[str, Any]) -> str:
    if isinstance(a.get("kind"), str) and ":" in a["kind"]:
        return a["kind"]
    return kind_of(str(e.get("kind") or "build"), _norm_arm(a.get("arm")))


def _fleet_code(
    state: dict[str, Any], entries: dict[str, dict[str, Any]], key: str, entry: dict[str, Any],
    code: str, now: int, lim: dict[str, Any],
) -> bool:
    """True when CODE failed >= fleet_code OTHER jobs inside fleet_window (R13). An empty code is no shared cause
    (S7's landing review: the fleet-fault line, its card and the fold's dedup all read "" as no code, so it filed
    'kind ' cards and a new line at each settle); ledger.py counted it, this does not."""
    if not code:
        return False
    jid = entry.get("job_id") or entry.get("id") or key
    other: set[str] = set()
    for ok_k, ok_e in entries.items():
        if ok_k == key or not isinstance(ok_e, dict):
            continue
        ojid = str(ok_e.get("job_id") or ok_e.get("id") or ok_k)
        if any(a.get("code") == code and a.get("cls") in HOSTISH and now - _whole(a.get("end")) <= lim["fleet_window"]
               for a in _entry_attempts(ok_e)):
            other.add(ojid)
    for fk, fjid, fcode, fat in state.get("recent_fails") or ():
        if fk != key and fjid != jid and fcode == code and now - fat <= lim["fleet_window"]:
            other.add(str(fjid or fk))
    return len(other) >= lim["fleet_code"]


def is_good(out: str, cls: Any, bkind: str = "") -> bool:
    """A good end for the host rings: built, launched, landed, and a build's plain `ended` with no failure class (a
    Claude run's normal end and a vendor's clean one). A finish's classless `ended` is the supervisor's provisional
    word awaiting `finish-result`, which the fold drops, so it counts as nothing here either."""
    if out in GOOD_OUTCOMES:
        return True
    return out == "ended" and not cls and not str(bkind).startswith("finish:")


def _apply_park(entry: dict[str, Any], now: int, reason: str, cls: str, code: str, by: str) -> None:
    entry["state"] = PARKED
    entry["park"] = {
        "reason": str(reason)[:200], "cls": cls, "code": str(code or "")[:120],
        "at": now, "by": by or "-", "wake": None, "by_evidence": True, "poison": True,
    }
    entry["park_gen"] = _whole(entry.get("park_gen")) + 1   # park-wakes-redo S4: parked again in one write, another park
    last = (entry.get("history") or [{}])[-1]
    if isinstance(last, dict) and last.get("tip") and last.get("n") == entry.get("lease_n"):
        entry["park"]["tip"] = last["tip"]   # queue-root-cause S17: where this job's own last attempt ended, by its settle
    entry.pop("nohost_since", None)
    if "lease" in entry:
        entry["lease"] = None


def check_poison(
    state: dict[str, Any], entries: dict[str, dict[str, Any]], key: str, entry: dict[str, Any],
    now: int, lim: dict[str, Any], eligible: list[str] | None = None,
    effects: dict[str, list[Any]] | None = None,
) -> bool:
    """Park queued ENTRY when host evidence blames the job or its sole host (R13)."""
    if entry.get("state") != QUEUED:
        return False
    fails = [a for a in _step_attempts_store(entry) if a.get("cls") in HOSTISH and not a.get("struck")]
    if not fails:
        return False
    retired = set(state.get("retired") or ())
    src = eligible if eligible is not None else entry.get("eligible")
    may = [h for h in (src if src is not None else (state.get("fleet") or [])) if h not in retired]
    if src is not None and len(may) == 1:
        sole = may[0]
        sole_fails = [a for a in fails if _low(a.get("host")) == sole]
        if len(sole_fails) >= lim["only_host_fails"]:
            last = sole_fails[-1]
            _apply_park(entry, now, "failed on its only host (%s)" % (last.get("code") or "host failure"),
                        "host", str(last.get("code") or ""), sole)
            state["job_parks"][key] = "host"
            if effects is not None:
                effects["poison_parks"].append((key, entry, sole, entry["park"]["reason"], now))
            return True
        return False
    by_code: dict[str, set[str]] = {}
    for a in fails:
        ah, ak = _low(a.get("host")), _attempt_kind(entry, a)
        if a.get("code") and _well_since(state, ah, ak, _whole(a.get("end")), key, bool(lim.get("poison_clean"))):
            # a code-less failure names no common cause: the step's budget parks it, never the poison rule
            by_code.setdefault(str(a.get("code") or ""), set()).add(ah)
    pcode, hosts = max(by_code.items(), key=lambda kv: len(kv[1])) if by_code else ("", set())
    if len([a for a in fails if str(a.get("code") or "") == pcode]) < lim["poison_fails"]:
        hosts = set()
    if len(hosts) >= lim["poison_hosts"] and _fleet_code(state, entries, key, entry, pcode, now, lim):
        if not any(m.get("move") == "fleet-fault" and m.get("code") == pcode
                   and now - _whole(m.get("at")) <= lim["fleet_window"] for m in state["log"]):
            ev = {"at": now, "key": None, "move": "fleet-fault", "code": pcode}
            state["log"].append(ev)
            if effects is not None:
                effects["fleet_faults"].append(ev)
        return False
    everywhere = (
        len(may) >= 2
        and all(any(_low(a.get("host")) == h for a in fails) for h in may)
        and all(_h(state, _low(a.get("host")), _attempt_kind(entry, a))["state"] == "closed" for a in fails)
    )
    if everywhere:
        last_code = str(fails[-1].get("code") or "")
        if _fleet_code(state, entries, key, entry, last_code, now, lim):
            if not any(m.get("move") == "fleet-fault" and m.get("code") == last_code
                       and now - _whole(m.get("at")) <= lim["fleet_window"] for m in state["log"]):
                ev = {"at": now, "key": None, "move": "fleet-fault", "code": last_code}
                state["log"].append(ev)
                if effects is not None:
                    effects["fleet_faults"].append(ev)
            return False
    if len(hosts) >= lim["poison_hosts"] or everywhere:
        why = ("the same failure on %d hosts that went on to finish other jobs" % len(hosts)
               if len(hosts) >= lim["poison_hosts"] else "failed on every host that may take it")
        last = fails[-1]
        _apply_park(entry, now, why, "job", pcode or str(last.get("code") or ""), _low(last.get("host")))
        state["job_parks"][key] = "job"
        for a in fails:
            ring = _h(state, _low(a.get("host")), _attempt_kind(entry, a))["ring"]
            ring[:] = [r for r in ring if not (r[0] == key and r[1] == "bad")]
        if effects is not None:
            effects["poison_parks"].append((key, entry, _low(last.get("host")), why, now))
        return True
    return False


def _clear_host_skip(entry: dict[str, Any], host: str) -> None:
    if isinstance(entry.get("skip"), dict):
        entry["skip"].pop(host, None)
    for field in ("refused_by", "refused_until"):
        m = entry.get(field)
        if isinstance(m, dict):
            m.pop(host, None)
            for k in [hk for hk in m if _low(hk) == host]:
                m.pop(k, None)


def _job_parked_cls(state: dict[str, Any], entries: dict[str, dict[str, Any]], key: str) -> str | None:
    e = entries.get(key)
    if isinstance(e, dict) and e.get("state") == PARKED and isinstance(e.get("park"), dict):
        return str(e["park"].get("cls") or "")
    return state.get("job_parks", {}).get(key)


_SKIPS = ("skip", "refused_by", "refused_until")
_CLEAR_ON_RELEASE = ("park", "redrive_receipt", "redrive_card", "redrive_end", "wake_carded",
                     "pending_card", "end_carded", "arm_busy_since", "arm_shut_since")
_RELEASED = (*_CLEAR_ON_RELEASE, "queued_since", "nohost_since", "park_gen")
_GUARD_FIELDS = ("id", "job_id", "lease_n", "step", "put_at", "state", *_RELEASED)


def release_guard(e: dict[str, Any]) -> list[Any]:
    """Snapshot the entry that owns the breaker's retry decision, after queue stamps."""
    return copy.deepcopy([e.get(f) for f in _GUARD_FIELDS])


def _same_release(e: dict[str, Any], saved: dict[str, Any]) -> bool:
    guard = saved.get("guard")
    if not isinstance(guard, list) or len(guard) != len(_GUARD_FIELDS):
        return False
    # Queue upkeep can start wait clocks without changing who owns retry or park decisions.
    clocks = ("arm_busy_since", "arm_shut_since", "nohost_since")
    return all(f in clocks or e.get(f) == value for f, value in zip(_GUARD_FIELDS, guard))


def _remember_release(e: dict[str, Any], host: str) -> dict[str, Any]:
    """Save only this host's exclusions and the evidence park a breaker can release."""
    saved = {f: {h: v for h, v in e[f].items() if _low(h) == host}
             for f in _SKIPS if isinstance(e.get(f), dict)}
    if e.get("state") == PARKED and isinstance(e.get("park"), dict) and e["park"].get("by_evidence"):
        saved["parked"] = {f: e[f] for f in _RELEASED if f in e}
    return saved


def within_retry_bounds(e, lim):
    attempts = counted(e)
    return (len(attempts) < lim["attempts"] and len(failed(e)) < lim["attempts_hard"]
            and sum(a.get("cls") == "unfinished" for a in attempts) <= lim["unfinished"])


def _undo_release(e, saved, lim):
    """After all strikes have been reconciled, another host may still justify this release."""
    other = next((a for a in _step_attempts_store(e) if a.get("struck") and not a.get("trial")
                  and a.get("cls") in HOSTISH), None)
    if other and within_retry_bounds(e, lim):
        if other.get("sweep_strike"):
            # Keep that host's own exclusions. Its correction now owns the park as well.
            release = other.setdefault("sweep_release", {"guard": release_guard(e)})
            release["parked"] = saved["parked"]
            if "actor" in saved:
                release["actor"] = saved["actor"]
        return _low(other.get("host"))
    actor = saved.get("actor")
    if isinstance(actor, list) and len(actor) == 2 and e.get("actor") == actor[1]:
        if actor[0] is None:
            e.pop("actor", None)
        else:
            e["actor"] = actor[0]
    e["state"] = PARKED
    _entry_attempts(e)[-1].pop("swept_release", None)
    for f in _RELEASED:
        if f in saved["parked"]:
            e[f] = saved["parked"][f]
        else:
            e.pop(f, None)
    return None


def undo_sweep_trip(entries: dict[str, Any], source: list[Any], surviving: dict | None = None, lim=None, effects=None) -> dict:
    """Reverse only this sweep's strikes. A new lease, put or park owns its own retry decisions."""
    kept = {}
    for key, e in entries.items():
        if not isinstance(e, dict):
            continue
        released = None
        restored = False
        for a in _entry_attempts(e):
            if not a.get("sweep_strike") or source not in _sources(a["sweep_strike"]):
                continue
            a.pop("sweep_strike")
            saved = a.pop("sweep_release", None)
            ident = (key, e.get("job_id"), a.get("n"))
            if surviving and ident in surviving:
                # Replay may trip on a later sweep that was never part of the original strike.
                remaining = surviving[ident].get("sweep_strike")
                if remaining:
                    a["sweep_strike"] = remaining
                    if saved:
                        a["sweep_release"] = saved
                if saved and saved.get("parked") and _same_release(e, saved) and e.get("state") == QUEUED:
                    kept[key] = _low(a.get("host"))
                continue
            if a.pop("struck", None) and _whole(a.get("i")) >= _whole(e.get("step_since")):
                restored = True
            if not isinstance(saved, dict) or not _same_release(e, saved):
                continue
            host = _low(a.get("host"))
            if not any(isinstance(e.get(f), dict) and any(_low(h) == host for h in e[f]) for f in _SKIPS):
                for f in _SKIPS:
                    if isinstance(e.get(f), dict) and isinstance(saved.get(f), dict):
                        e[f].update({h: v for h, v in saved[f].items() if _low(h) == host})
            if isinstance(saved.get("parked"), dict) and not e.get("running_on") and not e.get("claimed_by"):
                released = saved
        if released:
            host = _undo_release(e, released, lim or LIMITS)
            if host:
                kept[key] = host
            elif effects is not None:
                effects["reparked"].append((key, e))
        # A newer lease owns its own exclusions, but it can have spent the last retry
        # while this failure was struck. Judge the current step only after all strikes.
        if not restored or within_retry_bounds(e, lim or LIMITS):
            continue
        if e.get("state") in ("claimed", "waiting") and _whole(e.get("lease_n")):
            # The reservation still owns its start. If handed back unused, it cannot grant another try.
            e["restored_budget_lease"] = e["lease_n"]
        elif effects is not None and e.get("state") == QUEUED and not e.get("running_on") and not e.get("claimed_by"):
            kept.pop(key, None)
            effects["budget_due"].append(key)
    return kept


def _release_evidence(state, entries, ek, ee, host, now, lim, eligible_fn, effects):
    """A live or replayed strike can release only an evidence park within every retry bound."""
    if (ee.get("state") == PARKED and isinstance(ee.get("park"), dict) and ee["park"].get("by_evidence")
            and within_retry_bounds(ee, lim)):
        last = _entry_attempts(ee)[-1]
        if last.get("swept_park") == [ee.get("park_gen"), ee["park"]]:
            last["swept_release"] = [ee.get("park_gen"), ee.get("put_at")]
        ee["state"], ee["queued_since"] = QUEUED, now   # dispatch-queue's stamp_queued sees the breaker's own key alone
        for f in _CLEAR_ON_RELEASE:   # parked, it waited on no arm: the sweep stamps anew
            ee.pop(f, None)
        state["job_parks"].pop(ek, None)
        state["log"].append({"at": now, "key": ek, "move": "unparked", "why": "a host that failed it was the cause"})
        if effects is not None:
            effects["unparked"].append((ek, ee, host, now))
        elig = eligible_fn(ek, ee) if eligible_fn is not None else None
        check_poison(state, entries, ek, ee, now, lim, elig, effects)


def _trip_sources(entries, keys, host, kind):
    """Any still-correctable death in the failing run can be the evidence that opened this breaker."""
    sources = []
    for key in sorted(keys):
        e = entries.get(key)
        if not isinstance(e, dict):
            continue
        last = (_entry_attempts(e) or [{}])[-1]
        if (last.get("swept_id") and last["swept_id"] == e.get("id") and last.get("n") == e.get("lease_n")
                and _low(last.get("host")) == host and _attempt_kind(e, last) == kind):
            sources.append([key, last["swept_id"], e.get("job_id"), last["n"]])
    return sources


def _sources(mark):
    """Single-source marks also read back the original sweep format."""
    return mark if isinstance(mark, list) and mark and isinstance(mark[0], list) else [mark]


def _trip_breaker(
    state: dict[str, Any], entries: dict[str, dict[str, Any]], host: str, kind: str,
    now: int, lim: dict[str, Any], strike: bool = True,
    eligible_fn: Callable[[str, dict[str, Any]], list[str] | None] | None = None,
    active_hosts: tuple[str, ...] | list[str] = (),
    effects: dict[str, list[Any]] | None = None,
) -> bool:
    """Open (HOST, KIND) after `trip` distinct non-job-parked failures in a row; strike & unpark if hostish."""
    h = _h(state, host, kind)
    run = []
    for rkey, verdict in reversed([(r[0], r[1]) for r in h["ring"]]):
        if verdict == "good":
            break
        run.append(rkey)
    keys = {rk for rk in run if _job_parked_cls(state, entries, rk) != "job"}
    if lim.get("elsewhere") and strike:
        keys = {
            rk for rk in keys
            if not any(_low(a.get("host")) != host and a.get("cls") in HOSTISH and not a.get("struck")
                       for a in _step_attempts_store(entries.get(rk) or {}))
        }
    if h["state"] != "closed" or len(keys) < lim["trip"]:
        return False
    retired = set(state.get("retired") or ())
    pool = [x for x in (active_hosts or state.get("fleet") or []) if _low(x) and _low(x) not in retired]
    benched = sum(1 for x in pool if _low(x) != host and _h(state, _low(x), kind)["state"] != "closed")
    if lim.get("guard") and pool and (benched + 1) * 2 > len(pool):
        if not h.get("guarded"):
            h["guarded"] = True
            ev = {"at": now, "key": None, "move": "fleet-fault", "host": host, "kind": kind, "benched": benched}
            state["log"].append(ev)
            if effects is not None:
                effects["fleet_faults"].append(ev)
        return False
    trip_ev = _open_breaker(state, host, kind, now, lim, jobs=len(keys))
    if effects is not None:
        effects["breaker_trips"].append(trip_ev)
    if pool and (benched + 1) >= 2 and (benched + 1) * 2 >= len(pool):
        if not any(m.get("move") == "fleet-fault" and m.get("kind") == kind
                   and now - _whole(m.get("at")) <= lim["fleet_window"] for m in state["log"]):
            fev = {"at": now, "key": None, "move": "fleet-fault", "kind": kind, "benched": benched + 1}
            state["log"].append(fev)
            if effects is not None:
                effects["fleet_faults"].append(fev)
    sources = _trip_sources(entries, keys, host, kind) if strike else []
    sweep = sources[0] if len(sources) == 1 else sources
    for ek, ee in entries.items():
        if not isinstance(ee, dict):
            continue
        hit = False
        marked = None
        for a in _entry_attempts(ee):
            ak = _attempt_kind(ee, a)
            same_kind = (ak.split(":", 1)[1] == kind.split(":", 1)[1]) if kind.startswith("arm:") else (ak == kind)
            if _low(a.get("host")) == host and same_kind:
                if strike and not sweep and a.get("sweep_strike"):
                    # Only an independent trip makes this permanent. For another provisional
                    # trip, retain the original release until replay identifies its successor.
                    a.pop("sweep_strike")
                    a.pop("sweep_release", None)
                if strike and a.get("cls") in HOSTISH and not a.get("struck"):
                    a["struck"] = True
                    if sweep:
                        a["sweep_strike"] = sweep
                        marked = a
                    hit = True
                elif not strike and a.get("cls") == "arm":
                    hit = True
        if not hit:
            continue
        saved = _remember_release(ee, host) if marked else None
        _clear_host_skip(ee, host)
        if strike:
            _release_evidence(state, entries, ek, ee, host, now, lim, eligible_fn, effects)
        if marked and saved:
            if ee.get("state") == PARKED and saved.get("parked", {}).get("park") == ee.get("park"):
                saved.pop("parked", None)
            marked["sweep_release"] = dict(saved, guard=release_guard(ee))
    return True


def new_effects() -> dict[str, list[Any]]:
    return {"poison_parks": [], "budget_due": [], "reparked": [], "unparked": [], "breaker_trips": [], "fleet_faults": []}


def _settle_arm(
    state: dict[str, Any], entries: dict[str, dict[str, Any]], k: str, host: str, akind: str, cls: Any,
    good: bool, trial_ha: bool, now: int, lim: dict[str, Any],
    eligible_fn: Callable[[str, dict[str, Any]], list[str] | None] | None,
    active_hosts: tuple[str, ...] | list[str], effects: dict[str, list[Any]],
) -> None:
    """An ended attempt on the arm's breakers: this host's (host, arm) and the fleet's (*, arm) (R14)."""
    bad_arm = cls == "arm"
    ha = _h(state, host, akind)
    if good or bad_arm:
        ha["ring"].append((k, "good" if good else "bad", cls, now))
        del ha["ring"][:-12]
    if good:
        ha["guarded"] = False
    if trial_ha:
        if good:
            ha.update(state="closed", trips=0, canary=False)
            state["log"].append({"at": now, "key": None, "move": "breaker-closed", "host": host, "kind": akind})
        elif bad_arm:
            ev = _open_breaker(state, host, akind, now, lim, trial=True)
            effects["breaker_trips"].append(ev)
    elif bad_arm:
        _trip_breaker(state, entries, host, akind, now, lim, strike=False,
                      eligible_fn=eligible_fn, active_hosts=active_hosts, effects=effects)
    fa = _h(state, "*", akind)
    if good:
        fa["ring"] = []
    elif bad_arm:
        fa["ring"] = [r for r in fa["ring"] if now - r[3] <= lim["arm_window"]] + [(host, "bad", "arm", now)]
        if fa["state"] == "closed" and len(fa["ring"]) >= lim["arm_trip"] and len({r[0] for r in fa["ring"]}) >= 2:
            fa.update(state="open", until=now + lim["arm_cool"], trial=None, canary=False)
            fa["trips"] += 1
            ev = {"at": now, "key": None, "move": "breaker-open", "host": "*", "kind": akind,
                  "trips": fa["trips"], "until": fa["until"]}
            state["log"].append(ev)
            effects["breaker_trips"].append(ev)


def settle_entry(
    state: dict[str, Any], entries: dict[str, dict[str, Any]], key: str, entry: dict[str, Any],
    attempt: dict[str, Any], now: int, lim: dict[str, Any] | None = None,
    eligible_fn: Callable[[str, dict[str, Any]], list[str] | None] | None = None,
    active_hosts: tuple[str, ...] | list[str] = (),
    was_trial: tuple[bool, bool] | None = None,
    replay: bool = False, poisoned: bool = False,
) -> dict[str, list[Any]]:
    """Apply an ended attempt to breaker rings, trials, fleet-code and poison rules."""
    lim = LIMITS if lim is None else lim
    effects = new_effects()
    k = bare_key(key)
    host = _low(attempt.get("host"))
    if isinstance(attempt.get("kind"), str) and ":" in attempt["kind"]:
        bkind = attempt["kind"]
        ekind, arm = bkind.split(":", 1)
        ekind, arm = ekind or "build", _norm_arm(arm)
    else:
        ekind = str(entry.get("kind") or "build")
        arm = _norm_arm(attempt.get("arm"))
        bkind = kind_of(ekind, arm)
    akind = arm_kind(arm)
    lease_n = _whole(attempt.get("n"))
    trial_hk, trial_ha = was_trial if was_trial is not None else clear_trial(state, k, lease_n, host, ekind, arm)
    if trial_hk:
        attempt["trial"] = True
    if trial_ha:
        attempt["arm_trial"] = True
    if not host or host == "-":
        return effects
    if (k, lease_n) in (state.get("legacy") or ()):
        # a lease claimed before S7 (its claim line carries no `arm`) is no breaker's evidence, live as in the fold:
        # its trial is cleared above, nothing else moves (S7's landing review, round 2)
        return effects
    out = str(attempt.get("outcome") or "")
    cls = attempt.get("cls")
    code = str(attempt.get("code") or "")
    good = is_good(out, cls, bkind)
    bad_host = cls in HOSTISH
    hk = _h(state, host, bkind)
    if good or bad_host:
        hk["ring"].append((k, "good" if good else "bad", cls, now))
        del hk["ring"][:-12]
    if bad_host:
        jid = str(entry.get("job_id") or entry.get("id") or k)
        state["recent_fails"] = [
            x for x in state["recent_fails"] if now - x[3] <= max(lim["fleet_window"], 86400)
        ] + [(k, jid, code, now)]
    if good:
        hk["guarded"] = False
        if not replay:
            for ok_k, ok_e in entries.items():
                if ok_k != k and isinstance(ok_e, dict) and ok_e.get("state") == QUEUED:
                    if any(_low(x.get("host")) == host and x.get("cls") in HOSTISH for x in _step_attempts_store(ok_e)):
                        elig = eligible_fn(ok_k, ok_e) if eligible_fn is not None else None
                        check_poison(state, entries, ok_k, ok_e, now, lim, elig, effects)
    if trial_hk:
        if good:
            hk.update(state="closed", trips=0, canary=False)
            state["log"].append({"at": now, "key": None, "move": "breaker-closed", "host": host, "kind": bkind})
        elif bad_host:
            attempt["struck"] = True
            ev = _open_breaker(state, host, bkind, now, lim, trial=True)
            effects["breaker_trips"].append(ev)
    _settle_arm(state, entries, k, host, akind, cls, good, trial_ha, now, lim, eligible_fn, active_hosts, effects)
    if bad_host and not trial_hk:
        if replay:
            # live, a poison park (job or sole host, check_poison True) trips nothing; its line says so
            if not poisoned and _job_parked_cls(state, entries, k) != "job":
                _trip_breaker(state, entries, host, bkind, now, lim, strike=True,
                              eligible_fn=eligible_fn, active_hosts=active_hosts, effects=effects)
        else:
            elig = eligible_fn(k, entry) if eligible_fn is not None else None
            if not check_poison(state, entries, k, entry, now, lim, elig, effects):
                _trip_breaker(state, entries, host, bkind, now, lim, strike=True,
                              eligible_fn=eligible_fn, active_hosts=active_hosts, effects=effects)
    return effects


def move_lease(m: dict[str, Any]) -> tuple[str, str, str, int]:
    """An entry's lease across the sweep and the launcher's correction, even in a single second."""
    return bare_key(m.get("key")), str(m.get("id") or ""), str(m.get("job_id") or ""), _whole(m.get("lease"))


def coalesce_moves(moves: list[dict[str, Any]], correcting: tuple[str, str, str, int] | None = None) -> list[dict[str, Any]]:
    """Drop provisional finish ends and corrected sweep deaths before either can consume a trial.
    CORRECTING is the proved build in the live round, before its move is written."""
    folded: set[tuple[str, str, int]] = set()
    corrected = {correcting} if correcting else set()
    for m in moves:
        if not isinstance(m, dict):
            continue
        if m.get("word") == "finish-result" and _whole(m.get("lease")):
            folded.add((bare_key(m.get("key")), str(m.get("job_id") or ""), _whole(m.get("lease"))))
        if m.get("corrects_sweep") is True and (m.get("word") == "finish-result"
                                               or (m.get("word") == "settle" and m.get("outcome") == "built")):
            original = move_lease(dict(m, id=m.get("swept_id") or m.get("id")))
            if all(original):
                corrected.add(original)
    out = []
    for m in moves:
        if not isinstance(m, dict):
            continue
        effect = m.get("sweep_effect")
        if corrected and effect and any(list(source) in _sources(effect) for source in corrected):
            continue
        if m.get("word") == "settle" and _whole(m.get("lease")):
            ident = (bare_key(m.get("key")), str(m.get("job_id") or ""), _whole(m.get("lease")))
            if ident in folded or (corrected and m.get("outcome") == "died" and move_lease(m) in corrected):
                continue
        out.append(m)
    return out


def _fold_end(
    state: dict[str, Any], shadow: dict[str, dict[str, Any]],
    leases: dict[tuple[str, int], tuple[str, str, str]], m: dict[str, Any], k: str, word: str, at: int,
    lim: dict[str, Any], legacy: set[tuple[str, int]], attempts: dict | None, current: dict | None,
) -> None:
    """Fold one ended lease (a settle, a finish-result or a cancel line) into the rings (fold_moves)."""
    n = _whole(m.get("lease"))
    out = "cancelled" if word == "cancel" else str(m.get("outcome") or "")
    cls = "wait" if word == "cancel" else m.get("cls")
    if word == "finish-result" and cls != "host":
        # a finish-result's attempt is classless bar a death or a failed start (finish_result); lines
        # written before S7 said `unknown` for a landing gate's stop, which is no host's fault
        cls = None
    code = "cancelled" if word == "cancel" else str(m.get("code") or "")
    peek = leases.get((k, n)) if n else None
    ekind_peek = peek[1] if peek else str(m.get("entry_kind") or (shadow.get(k) or {}).get("kind") or "build")
    if word == "settle" and ekind_peek == "finish" and out == "ended" and cls is None:
        # Provisional supervisor end awaiting `finish-result`: keep lease & trial until outcome or park resolves
        return
    if word == "settle" and ekind_peek == "finish" and m.get("state") == "ended" and cls == "unknown":
        # A finish tombstone classed `unknown` (END_CLASS's word for `failed`, the class end_claim gives claim_final's
        # pre-start refusals: the tip ended or origin moved past it) is the job's state, not its host's: no
        # finish-result follows it, and the live round (dispatch-queue's _settle_finish_tombstone) blames nothing
        # for it, so the fold blames nothing either (S7's build review: the two disagreed for the log's 14 days)
        return
    linfo = leases.pop((k, n), None) if n else None
    if word == "cancel" and linfo is None:
        clear_trial_for_key(state, k, n)
        return
    if (n and (k, n) in legacy) or "entry_kind" not in m:
        # A lease claimed, or an end written, before S7 (or by a host not yet on it) carries no `arm` or `entry_kind`:
        # a vendor builder's run would fold as Claude's and pre-S4/S8 ends still say `unknown`. It ends its lease and
        # trial but is no breaker's evidence (S7's landing review: 17 breakers held all 70 queued jobs on the live log)
        legacy.discard((k, n))
        clear_trial_for_key(state, k, n)
        return
    host = linfo[0] if linfo else _low(m.get("holder") or m.get("host"))
    ekind = linfo[1] if linfo else ekind_peek
    arm = linfo[2] if linfo else _norm_arm(m.get("arm"))
    se = shadow.setdefault(k, {"key": k, "job_id": str(m.get("job_id") or ""), "kind": ekind,
                               "state": QUEUED, "history": [], "step_since": 0})
    se["kind"] = ekind
    att = {"i": len(se["history"]), "n": n, "host": host, "arm": arm, "kind": kind_of(ekind, arm),
           "end": at, "outcome": out, "cls": cls, "code": code}
    se["history"].append(att)
    if attempts is not None and cls in HOSTISH and all(ident := move_lease(m)):
        # A re-put carries the same job's attempts onto a new entry. Only the original
        # entry can still own the park and exclusions written by this failure.
        _, eid, jid, _ = ident
        att["entry_id"] = eid
        att["evidence_park"] = m.get("evidence_park")
        attempts[k, jid, n] = att   # later trips strike these same shadow rows
        # Give _trip_sources the same provisional leases as the live queue. A death
        # alone could be a retirement, or an older attempt of a job already claimed again.
        e = current.get(k) if current and out == "died" else None
        if isinstance(e, dict) and (e.get("id"), e.get("job_id"), e.get("lease_n")) == ident[1:]:
            last = (_entry_attempts(e) or [{}])[-1]
            if last.get("swept_id") == e["id"] and last.get("n") == n:
                se.update(id=e["id"], job_id=e["job_id"], lease_n=n)
                att["swept_id"] = e["id"]
    pcls = str(m.get("park_cls") or ("job" if cls == "job" else "")) if m.get("state") == PARKED else ""
    if pcls:
        state["job_parks"][k] = pcls
    settle_entry(state, shadow, k, se, att, at, lim, replay=True, poisoned=bool(m.get("park_poison")))
    if is_good(out, cls, kind_of(ekind, arm)):
        se["step_since"] = len(se["history"])
    if pcls:
        se["state"] = PARKED
        se["park"] = {"cls": pcls, "reason": str(m.get("park") or "")}
        if pcls == "job" and cls in HOSTISH:
            for hrow in state["health"].values():
                hrow["ring"][:] = [r for r in hrow["ring"] if not (r[0] == k and r[1] == "bad")]


def _reconcile_strikes(state, entries, source, before, after, lim, now, eligible_fn, effects):
    """A genuine failure while the sweep had the breaker open can itself become the trip."""
    surviving = {key: a for key, a in after.items() if a.get("struck") and not a.get("trial")}
    for ident, shadow in surviving.items():
        if before.get(ident, {}).get("struck"):
            continue
        key, jid, n = ident
        e = entries.get(key)
        if not isinstance(e, dict) or e.get("job_id") != jid:
            continue
        host = shadow["host"]
        for a in _entry_attempts(e):
            if (a.get("n") != n or _low(a.get("host")) != host or _attempt_kind(e, a) != shadow["kind"]
                    or a.get("cls") != shadow["cls"] or a.get("outcome") != shadow["outcome"] or a.get("struck")):
                continue
            a["struck"] = True
            if shadow.get("sweep_strike"):
                a["sweep_strike"] = shadow["sweep_strike"]
            # Strike the historical failure even after a claim. Only its own retry exclusion goes.
            end = _whole(a.get("end"))
            refused, deadlines = e.get("refused_by"), e.get("refused_until")
            if (e.get("id") != shadow["entry_id"] or e.get("lease_n") != n or _whole(e.get("put_at")) > end
                    or e.get("running_on") or e.get("claimed_by")):
                continue
            saved = _remember_release(e, host) if a.get("sweep_strike") else None
            if e.get("state") == PARKED and shadow.get("evidence_park") == [e.get("park_gen"), e.get("park")]:
                _release_evidence(state, entries, key, e, host, now, lim, eligible_fn, effects)
            if saved and e.get("state") == QUEUED:
                a["sweep_release"] = dict(saved, guard=release_guard(e))
            if (e.get("state") != QUEUED or not isinstance(refused, dict)
                    or refused.get(host) != end or not isinstance(deadlines, dict)):
                continue
            hits = sum(1 for x in failed(e) if x.get("cls") in HOSTISH and _low(x.get("host")) == host)
            until = end + min(lim["skip"] * 2 ** max(0, hits - 1), lim["skip_max"])
            if deadlines.get(host) == until:
                refused.pop(host)
                deadlines.pop(host)
    # Decide whether to restore a park only once every surviving strike is in place.
    # The original unpark move disappears with its sweep, so record any surviving release.
    for key, host in undo_sweep_trip(entries, list(source), surviving, lim, effects).items():
        state["job_parks"].pop(key, None)
        if effects is not None:
            effects["unparked"].append((key, entries[key], host, now))


_DEFER_DEPART_WORDS = ("settle", "finish-result", "expire-reservation")


def _depart_followed_by_end(moves: list[dict[str, Any]]) -> dict[tuple[str, str], int]:
    """Last index in MOVES of a settle, finish-result or expire-reservation word per (op_id, bare_key)."""
    last_end: dict[tuple[str, str], int] = {}
    for i, m in enumerate(moves):
        if not isinstance(m, dict) or m.get("word") not in _DEFER_DEPART_WORDS:
            continue
        oid, k = m.get("op_id"), bare_key(m.get("key"))
        if isinstance(oid, str) and oid and k:
            last_end[(oid, k)] = i
    return last_end


def _fold_history(
    moves: list[dict[str, Any]], retired: tuple[str, ...] | list[str], lim: dict[str, Any],
    correcting: tuple[str, str, str, int] | None = None, attempts: dict | None = None, current: dict | None = None,
) -> dict[str, Any]:
    """Replay into shadow entries, optionally retaining the attempts for a live sweep correction."""
    state = new_state(retired=retired)
    shadow: dict[str, dict[str, Any]] = {}
    leases: dict[tuple[str, int], tuple[str, str, str]] = {}
    claimed_at: dict[str, int] = {}   # key -> the second of its last folded claim
    legacy: set[tuple[str, int]] = set()   # leases whose claim line predates S7's blame fields (no `arm`)
    folded = coalesce_moves(moves, correcting)
    last_end = _depart_followed_by_end(folded)
    for idx, m in enumerate(folded):
        at = _whole(m.get("at"))
        mv = m.get("move")
        k = bare_key(m.get("key"))
        if mv == "canary":
            bh = str(m.get("breaker_host") or "")
            bk = str(m.get("breaker_kind") or "")
            if bh and bk:
                canary(state, bh if bh == "*" else _low(bh), bk, bool(m.get("ok")), _whole(m.get("probed_at")) or at, lim)
            continue
        if mv == "fleet-fault":
            fev: dict[str, Any] = {"at": at, "key": None, "move": "fleet-fault"}
            if m.get("code"):
                fev["code"] = str(m["code"])
            if m.get("breaker_kind") or m.get("kind"):
                fev["kind"] = str(m.get("breaker_kind") or m.get("kind"))
            if _whole(m.get("benched")):
                fev["benched"] = _whole(m.get("benched"))
            if not any(x.get("move") == "fleet-fault" and x.get("code") == fev.get("code")
                       and x.get("kind") == fev.get("kind") and at - _whole(x.get("at")) <= lim["fleet_window"]
                       for x in state["log"]):
                state["log"].append(fev)
            continue
        if mv == "put" and k:
            # lines of one second sort by host, so another host's claim made after this put can fold first; a put
            # over a live entry is written `held`, so a claim of the same second is the newer and keeps its trial
            # (S7's review)
            if claimed_at.get(k) != at:
                clear_trial_for_key(state, k)
            jid = str(m.get("job_id") or m.get("id") or "")
            cur = shadow.get(k)
            if cur is None or cur.get("job_id") != jid:
                shadow[k] = {"key": k, "job_id": jid, "kind": m.get("kind") or "build", "state": QUEUED, "history": [], "step_since": 0}
                state["job_parks"].pop(k, None)
            else:
                if m.get("person") or cur.get("state") == PARKED:
                    cur["step_since"] = len(cur["history"])
                cur["state"] = QUEUED
                cur["kind"] = m.get("kind") or cur.get("kind") or "build"
                cur.pop("park", None)
                state["job_parks"].pop(k, None)
            continue
        if mv == "claim" and k:
            host = _low(m.get("claimed_by") or m.get("host"))
            n = _whole(m.get("n"))
            ekind = str(m.get("kind") or (shadow.get(k) or {}).get("kind") or "build")
            arm = _norm_arm(m.get("arm"))
            if n and host:
                leases[(k, n)] = (host, ekind, arm)
                if "arm" not in m:
                    legacy.add((k, n))
                else:
                    legacy.discard((k, n))
                mark_trial(state, k, n, host, ekind, arm, at)
                claimed_at[k] = at
                # A claim proves the job left its park, even where a correction dropped the line that released it.
                state["job_parks"].pop(k, None)
                if k in shadow and shadow[k].pop("park", None):
                    shadow[k]["state"] = QUEUED
            continue
        word = m.get("word")
        if word in ("unpark", "evidence-unpark", "land") and k:
            # `land` (queue-root-cause S5): the lander's put made a built park its landing, a step of its own
            clear_trial_for_key(state, k)
            if k in shadow:
                if word == "land" or (word == "unpark" and m.get("person")):
                    shadow[k]["step_since"] = len(shadow[k]["history"])
                if word == "land":
                    shadow[k]["kind"] = "finish"
                shadow[k]["state"] = QUEUED
                shadow[k].pop("park", None)
            state["job_parks"].pop(k, None)
            continue
        if word == "redrive" and k:
            # park-wakes-redo S4 & S17: only a wake, a peer landing transfer, or a proof leaves the park; an ask, a wait or a reserved start keeps it
            if m.get("state") in (QUEUED, DONE):
                if m.get("act") in ("wake", "land") and claimed_at.get(k) != at:   # a claim of that second is newer, as at a put
                    clear_trial_for_key(state, k)
                if k in shadow:
                    if m.get("act") == "land":
                        shadow[k]["step_since"] = len(shadow[k]["history"])
                        shadow[k]["kind"] = "finish"
                    shadow[k]["state"] = m["state"]
                    shadow[k].pop("park", None)
                state["job_parks"].pop(k, None)
            continue
        if word in ("poison-park", "budget-park") and k:
            clear_trial_for_key(state, k)
            pcls = str(m.get("park_cls") or "job")
            state["job_parks"][k] = pcls
            if k in shadow:
                shadow[k]["state"] = PARKED
                shadow[k]["park"] = {"cls": pcls, "reason": str(m.get("park") or ""),
                                     "by_evidence": word == "poison-park" or bool(m.get("evidence_park"))}
            if pcls == "job":
                for hrow in state["health"].values():
                    hrow["ring"][:] = [r for r in hrow["ring"] if not (r[0] == k and r[1] == "bad")]
            continue
        if word in ("settle", "finish-result", "cancel", "expire-reservation") and k:
            # S5's expired reservation is a `lost` end of its holder, as a settle classed lost (S7's landing review)
            _fold_end(state, shadow, leases, m, k, word, at, lim, legacy, attempts, current)
            continue
        if mv == "set" and m.get("state") == QUEUED and not word and not m.get("lease"):
            # A field edit between a coalesced death and its proof never ended the trial.
            # A set that actually freed a live lease is logged as a state change ("word").
            continue
        if k and (mv == "depart" or (m.get("state") and m.get("state") not in STORE_LIVE)):
            # `refuse`, `requeue`, retirement `set`, `prove`, `unland`, `branch-gone` or departure ends any live trial (I5)
            oid = m.get("op_id")
            paired_end = mv == "depart" and isinstance(oid, str) and bool(oid) and last_end.get((oid, k), -1) > idx
            if not m.get("settle_follows") and not paired_end and not (
                m.get("action") == "tombstoned" and (m.get("kind") or (shadow.get(k) or {}).get("kind")) == "finish"
            ):
                clear_trial_for_key(state, k, _whole(m.get("lease")))
    state["legacy"] = legacy   # the leases still open from a pre-S7 claim, for the live round's settle_entry
    return state


def fold_moves(
    moves: list[dict[str, Any]], entries: dict[str, dict[str, Any]] | None = None,
    retired: tuple[str, ...] | list[str] = (), lim: dict[str, Any] | None = None, now: int = 0,
    correcting: tuple[str, str, str, int] | None = None,
    eligible_fn: Callable[[str, dict[str, Any]], list[str] | None] | None = None,
    effects: dict[str, list[Any]] | None = None,
) -> dict[str, Any]:
    """Reconstruct breaker state. Only the live correction reconciles replayed strikes on real jobs."""
    lim = LIMITS if lim is None else lim
    if correcting and entries is not None:
        before, after = {}, {}
        _fold_history(moves, retired, lim, attempts=before)
        state = _fold_history(moves, retired, lim, correcting, after, entries)
        _reconcile_strikes(state, entries, correcting, before, after, lim, now, eligible_fn, effects)
    else:
        state = _fold_history(moves, retired, lim, correcting)
    if entries is not None:
        for k, e in entries.items():
            if isinstance(e, dict) and e.get("state") == PARKED and isinstance(e.get("park"), dict):
                state["job_parks"][k] = str(e["park"].get("cls") or "")
        for h in state["health"].values():
            tr = h.get("trial")
            if isinstance(tr, list) and len(tr) == 2:
                ce = entries.get(tr[0])
                live_or_pending = isinstance(ce, dict) and _whole(ce.get("lease_n")) == tr[1] and (
                    ce.get("state") in STORE_LIVE
                    or (ce.get("kind") == "finish" and ce.get("state") == "ended" and not ce.get("outcome"))
                )
                if not live_or_pending:
                    h["trial"] = None
    return state


def due_canaries(state: dict[str, Any], host: str, arms: tuple[str, ...] | list[str], now: int) -> list[tuple[str, str, str]]:
    """[(breaker_host, breaker_kind, arm)] owed a canary probe on HOST at NOW."""
    h = _low(host)
    due: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for name in sorted(state.get("health") or {}):
        bh, _, bk = name.partition("|")
        if (bh, bk) in seen or breaker(state, bh, bk, now) != "canary":
            continue
        arm = bk.split(":", 1)[1] if ":" in bk else "claude"
        if arm not in arms:
            continue   # a probe this host cannot run (a builder owed a Claude canary by pre-S7 lines)
        if bh == "*" and breaker(state, h, arm_kind(arm), now) in ("open", "canary"):
            # this host's own arm is benched: its probe would judge the fleet by its own fault. A `half` host
            # (its own canary passed) may probe the fleet: after a fleet-wide outage every host's own arm breaker
            # trips too, and were `half` skipped, nothing would ever probe `*`, whose canary holds every claim of
            # the arm, so no trial could close the hosts' own (S7's landing review)
            continue
        if bh == h or bh == "*":
            seen.add((bh, bk))
            due.append((bh, bk, arm))
    return due


def health_snapshot(
    state: dict[str, Any], entries: dict[str, dict[str, Any]], now: int,
    lim: dict[str, Any] | None = None, cached: bool = False,
) -> dict[str, Any]:
    """Structured health report for one store (`dispatch-queue health`)."""
    lim = LIMITS if lim is None else lim
    breakers = []
    for name in sorted(state.get("health") or {}):
        bh, _, bk = name.partition("|")
        raw = state["health"][name]
        eff = breaker(state, bh, bk, now)
        breakers.append({
            "name": name, "host": bh, "kind": bk, "state": eff,
            "trips": raw["trips"], "until": raw["until"] if eff == "open" else 0,
            "owed_since": raw["until"] if eff == "canary" else 0,   # its cool-down's end: a probe is owed from then
            "trial": raw["trial"], "canary": bool(raw["canary"]),
            "ring": [{"key": r[0], "verdict": r[1], "cls": r[2], "at": r[3]} for r in raw["ring"]],
        })
    faults = [
        m for m in state.get("log") or ()
        if m.get("move") == "fleet-fault" and now - _whole(m.get("at")) <= lim["fleet_window"]
    ]
    counts = {"queued": 0, "reserved": 0, "running": 0, "landing": 0, "parked": 0, "done": 0, "unclaimed_waiting": 0}
    for e in (entries or {}).values():
        if not isinstance(e, dict):
            continue
        st = e.get("state")
        if st == "relayed":
            counts["parked"] += 1
        elif st == "ended":
            out = e.get("outcome")
            counts["landing" if out == "launched" else "done" if out == "cancelled" else "parked"] += 1
        elif st == "claimed":
            counts["reserved"] += 1
        elif st == "waiting":
            counts["running"] += 1
        elif isinstance(st, str) and st in counts:
            counts[st] += 1
        if st == "queued" and _whole(e.get("nohost_since")):
            counts["unclaimed_waiting"] += 1
    return {"breakers": breakers, "fleet_faults": faults, "jobs": counts, "cached": cached}


def counted(e: dict[str, Any]) -> list[dict[str, Any]]:
    """Counted attempts of this step (R12): host, unknown, lost, unfinished; never wait, arm or struck, nor a host-class
    end on a host this step has one counted on already (HOST_ONCE): the first stands for that host, whichever class of
    the two it was. An end that names no host counts each time: there is no host to blame it on once."""
    out, blamed = [], set()
    for a in _step_attempts_store(e):
        if a.get("cls") not in COUNTED or a.get("struck"):
            continue
        h = _low(a.get("host"))
        if a.get("cls") in HOST_ONCE and h not in ("", "-"):
            if h in blamed:
                continue
            blamed.add(h)
        out.append(a)
    return out


def failed(e: dict[str, Any]) -> list[dict[str, Any]]:
    """All counted failures of this step, struck or not: the hard cap's count. Never arm faults (R12)."""
    return [a for a in _step_attempts_store(e) if a.get("cls") in COUNTED]


def copy_limits(over: dict[str, Any] | None = None) -> dict[str, Any]:
    out = copy.deepcopy(LIMITS)
    if over:
        out.update(over)
    return out
