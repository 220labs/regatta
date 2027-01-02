"""Peer landing transfer for kind-7 built parks (park-wakes-redo S17, R1, R3-R5, R11).

After the D4-C bound, an eligible peer whose landings switch is on may transfer a proved Claude build park
(`land` or `no-handover`) once, using the source host's fresh reply approval (`land_put["reply_approval"]`, S16)
and the same guarded `ledger_to_finish` transition (handed rule C, no merge grant or rebuild). Forced login
authority is derived before `args` are dropped, preserving only `force_vouched` authority as active `login` +
`account` (when available and readable here) or suspended `forced_off` (when unavailable or unread), with
`force_attended` preserved through conversion and rechecked at CAS and claim.
"""
from __future__ import annotations

import copy
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional, Tuple

LAND = "land"
LAND_ROWS = ("land", "no-handover")
LAND_TRIES = 1
NOT_DUE = "refused: not due before "
SHA = re.compile(r"[0-9a-f]{40}")
FINISH_KEYS = frozenset({"by", "rule", "merge", "hold", "from", "origin_has_tip", "evidence", "launched_by", "login", "forced_off"})
META_KEYS = frozenset({"prefer", "unattended", "waiter", "account", "priority"})
PATHS_S = 5         # s for the registry's paths to say where they lead
ROW_SKEW_S = 30     # a source row this far ahead of this host's clock is a clock's difference, not a fault


def approval_max_age(q: Any, src: str, read: Optional[list] = None) -> int:
    """Maximum age (s) for source host SRC's `reply_approval.at`: scales with how many landings-off parks SRC
    refreshes at LAND_PUTS_PER_SWEEP per pass, capped at `wharf-runs/land-park-bound` (hard reducer bound)."""
    put_bound = q.queue_limit("wharf-runs/land-put-bound")
    land_bound = q.queue_limit("wharf-runs/land-park-bound")
    hard = max(land_bound, put_bound + q.SWEEP)
    if read is None:
        return hard
    n = max(1, sum(
        1 for _, entries in read for e in entries.values()
        if isinstance(e, dict) and q.shown_built(e)
        and q.land_park_host(e) == src
        and q.land_put_of(e).get("wait_why") == q.LANDINGS_OFF_WAIT
    ))
    passes = (n + q.LAND_PUTS_PER_SWEEP - 1) // q.LAND_PUTS_PER_SWEEP
    want = q.pass_slack(put_bound) + (passes + 1) * q.SWEEP
    return min(hard, max(2 * q.SWEEP, want))


def _source_fresh(q: Any, src: str, t: float, until: float, switch_out: Optional[dict] = None) -> str:
    """\"\" when source host SRC is active and recently sampled on refs/regatta/hosts, else why refused."""
    if src in q.retired_hosts():
        return "source host %s is retired" % src
    url = q.home()
    if not url:
        return "no queue home: source host freshness cannot be judged"
    hs = q.Hosts(url)
    dkey = hs.down_key()
    saved = q._DOWN.get(dkey)
    try:
        sha = hs.fetch(timeout=max(1, q._left(until, 15)))
        rows = hs.rows(sha) if sha else {}
        h_ret, _ = hs.register_state(sha, timeout=max(1, q._left(until, 15))) if sha else ({}, False)
        if switch_out is not None:
            try:
                sw_rows, sw_bad = q.switch_rows(hs.switches_raw(sha)) if sha else ({}, set())
                switch_out.update(rows=sw_rows, bad=sw_bad, unreadable=None, offline=None, at=t)
            except (q.Torn, q.Unreachable) as x:
                switch_out.update(rows={}, bad=set(), unreadable=str(x), offline=None, at=t)
        try:
            q_ret = q.retirement_view(cached=True)
        except q.Unreachable:
            q_ret = q.retirement_view()
    except (q.Unreachable, q.Torn, OSError):
        return "the hosts or retirement ref did not read: source host freshness unknown"
    finally:
        if saved is None:
            q._DOWN.pop(dkey, None)
        else:
            q._DOWN[dkey] = saved
    if src in {q._low(x) for x in q.active_retirements(h_ret)} or src in {q._low(x) for x in q_ret}:
        return "source host %s is retired" % src
    rkey = q.row_name(src)
    if rkey not in rows:
        return "source host %s has no row on the hosts ref (silent)" % src
    row = rows[rkey]
    if not isinstance(row, dict):
        return "source host %s's row on the hosts ref does not read" % src
    at = row.get("at")
    if isinstance(at, bool) or not isinstance(at, (int, float)) or at <= 0:
        return "source host %s's row has no valid timestamp" % src
    seen = max(t, q.now())   # the row may have been put after T, while the ref was fetched
    if at - seen > ROW_SKEW_S:
        return "source host %s's row timestamp is in the future" % src
    if seen - at > q.BERTH_FRESH:
        return "source host %s is silent (last seen %d min ago)" % (src, int(seen - at) // 60)
    return ""


def _hard_pin_refusal(q: Any, e: dict, h: str, src: str) -> str:
    """"" when E carries no hard pin blocking peer transfer to H, else why refused."""
    pin = e.get("host")
    if not pin:
        return ""
    if not isinstance(pin, str) or not pin.strip() or pin.strip() != pin:
        return "its host pin does not read"
    pin_l = pin.lower()
    why = str(e.get("pinned_why") or "")
    # An untyped non-diverged held pin on SRC was the build's pre-built worktree hold, cleared by ledger_to_finish
    # once origin holds the tip and source's reply_approval proves held_work is False.
    if why and not e.get("pin_kind") and not why.startswith("diverged work:") and pin_l == src:
        return ""
    return "" if pin_l == h.lower() else "pinned to %s" % pin_l


def _approval_why(q: Any, e: dict, t: float, max_age: int) -> str:
    """Diagnostic reason why `land_approval_valid(e, t=t, max_age=max_age)` refused."""
    lp = q.land_put_of(e)
    ra = q._as_dict(lp.get("reply_approval"))
    if lp.get("wait_why") != q.LANDINGS_OFF_WAIT:
        return "its source is not waiting on landings-off"
    if not ra:
        return "its source has not written a reply approval yet"
    st = ra.get("status")
    if st != "approved":
        return "its source reply approval is %s" % (st or "missing")
    at = q._whole(ra.get("at"))
    if not at or t < at or t - at > max_age:
        return "its source reply approval is stale"
    return "its source reply approval does not match this build park"


def _derive_force(q: Any, e: dict, dry: bool = False) -> Tuple[dict, dict]:
    """Derive forced login authority from E BEFORE args are dropped: active `login`+`account` if available and
    readable here, suspended `forced_off` if unavailable or unread, or empty when unforced/unvouched."""
    forced = q.entry_forced_login(e)
    if not forced or not q.force_vouched(e, forced):
        return {}, {}
    if dry:
        with q._dry_claim():
            fault = q.login_here(forced)
    else:
        fault = q.login_here(forced)
    if fault is None:
        return {"login": forced}, {"account": forced}
    return {"forced_off": forced}, {}


def _build_spec(q: Any, e: dict, h: str, ra: dict, force_fin: dict, force_meta: dict) -> Tuple[dict, dict]:
    """Build handed rule-C finish rights and meta (no merge grant, no rebuild, unattended)."""
    fin: dict = {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": h, "origin_has_tip": True}
    if "evidence" in ra:
        fin["evidence"] = ra["evidence"]
    launched = q.session_lineage.launched_by(q.common, "claude-code", q.built_session(e))
    if launched:
        fin["launched_by"] = launched
    fin.update(force_fin)
    meta: dict = {"prefer": "", "unattended": True, "waiter": ""}
    meta.update(force_meta)
    return fin, meta


def _check_intent(q: Any, repo: Path, branch: str, tip: str, ra: dict, until: float, brief_at_fn: Callable[..., str]) -> str:
    """Verify origin's `refs/build-intent/<branch>`: when approval names `evidence`, origin must still hold that exact
    commit; otherwise an open intent ref on origin with no brief at tip refuses (open prepared loop)."""
    ref = "refs/build-intent/" + branch
    rc, out = q.git_in(repo, "ls-remote", "origin", ref, timeout=max(1, q._left(until, 15)))
    if rc != 0:
        return "origin did not answer for its build-intent ref"
    intent_sha = next((s for ln in out.splitlines() for s, _, n in (ln.partition("\t"),) if n == ref and SHA.fullmatch(s)), "")
    if "evidence" in ra:
        return "" if intent_sha == ra["evidence"] else "origin does not hold the approved build-intent evidence"
    if not intent_sha:
        return ""
    try:
        has_brief = bool(brief_at_fn(q, repo, tip, branch, until))
    except (ValueError, OSError):
        return "its branch tree did not read for build-intent check"
    return "" if has_brief else "its prepared build has an open intent on origin with no ended evidence"


def _entry_mode_refusal(q: Any, e: dict) -> str:
    """Refuse when the build entry carries a non-default mode (`mode`, `env`, `--mode`, `--yolo`) or malformed args/env."""
    raw_args = e.get("args")
    if raw_args is not None and not (isinstance(raw_args, list) and all(isinstance(x, str) for x in raw_args)):
        return "its entry args do not read"
    raw_env = e.get("env")
    if raw_env is not None and not (isinstance(raw_env, dict) and all(isinstance(k, str) for k in raw_env)):
        return "its entry env does not read"
    env = raw_env or {}
    for label, val in (("mode", e.get("mode")), ("DISPATCH_MODE", env.get("DISPATCH_MODE"))):
        if val not in ("", None, "default"):
            return "its entry %s is %s, not default" % (label, val if isinstance(val, str) else "unreadable")
    args = list(raw_args or [])
    bad = q.bad_args(dict(e, args=args, env=dict(env)))
    if bad:
        return "its entry args do not read (%s)" % bad
    for f, v in q.arg_items(args):
        if f == "--yolo" or f.startswith("--yolo="):
            return "its entry args carry %s, not default" % f
        if f == "--mode" and v != "default":
            return "its entry --mode is %s, not default" % (v if isinstance(v, str) and v else "unreadable")
        if f.startswith("--mode="):
            return "its entry args carry %s, not default" % f
        if f == "--account" and isinstance(v, str) and v.startswith("-"):
            return "its entry --account does not read"
    return ""


def _real_paths(paths: "list[str]") -> "Optional[list[str]]":
    """Where each absolute path of PATHS leads, None where that could not be read in PATHS_S. They are followed in a child
    left behind past it, since one may lead to a mount that does not answer (dispatch-queue's `_ship_repo_names`)."""
    if not paths:
        return []
    try:
        r = subprocess.Popen([sys.executable, "-I", "-B", "-c", "import os, sys\nsys.stdout.buffer.write(b'\\0'.join("
                              "os.fsencode(os.path.realpath(p)) for p in sys.argv[1:]))", *paths],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    try:
        got = r.communicate(timeout=PATHS_S)[0].split(b"\0")
    except subprocess.TimeoutExpired:
        r.kill()   # and never waited for: a kill does not end a call stuck in the kernel
        return None
    return [os.fsdecode(p) for p in got] if not r.returncode and len(got) == len(paths) else None


def _dest_scope_mode_refusal(q: Any, e: dict, repo: Path) -> str:
    """When destination has no explicit local branch mode, verify no scope owning REPO sets a non-default mode."""
    reg, torn = q.common.read_registry()
    if torn:
        return q.UNREAD_WHY
    reg = reg or {}
    scopes = reg.get("scopes")
    if scopes is not None and not isinstance(scopes, dict):
        return q.UNREAD_WHY
    raw_repos = reg.get("repos")
    if raw_repos is not None and not isinstance(raw_repos, dict):
        return q.UNREAD_WHY
    repos = raw_repos or {}
    raw, repo_s = str(e.get("repo") or ""), str(repo)
    if "\x00" in repo_s:
        return q.UNREAD_WHY
    try:
        os.fsencode(repo_s)
        real = os.path.realpath(repo_s)
    except (OSError, ValueError):
        return q.UNREAD_WHY
    keys = []
    for cand in (q.common.repo_key(repo_s), q.common.repo_key(raw), raw, q.common.repo_key(real), real):
        if cand and cand not in keys:
            keys.append(cand)
    targets = []
    for rk, meta in repos.items():
        if not isinstance(rk, str) or not rk or "\x00" in rk or not isinstance(meta, dict):
            return q.UNREAD_WHY
        mp = meta.get("path")
        target = str(q.common.PROJECTS / rk) if mp is None else mp
        if not isinstance(target, str) or not target or "\x00" in target:
            return q.UNREAD_WHY
        try:
            target = os.path.expanduser(target)
            os.fsencode(target)
        except (OSError, ValueError):
            return q.UNREAD_WHY
        if not os.path.isabs(target):   # a relative path names no place: it would follow this process's folder
            return q.UNREAD_WHY
        targets.append((rk, target))
    reals = _real_paths([p for _, p in targets])
    if reals is None:
        return q.UNREAD_WHY
    keys += [rk for (rk, _), mreal in zip(targets, reals) if mreal == real and rk not in keys]
    for name, sc in (scopes or {}).items():
        if not isinstance(sc, dict):
            return q.UNREAD_WHY
        sc_repos = sc.get("repos")
        if sc_repos is not None and not (isinstance(sc_repos, list) and all(isinstance(x, str) for x in sc_repos)):
            return q.UNREAD_WHY
        try:
            matched = any(q.common.scope_of_repo(rk, reg={"scopes": {name: sc}, "repos": repos})[0] == name for rk in keys)
        except (TypeError, ValueError, re.error):
            return q.UNREAD_WHY
        if matched:
            sm = sc.get("mode")
            if sm not in ("", None, "default"):
                return "its scope mode in this repo is %s, not default" % sm
    return ""


def _check_destination_local(q: Any, e: dict, repo: Path, branch: str, has_evidence: bool) -> str:
    """Destination local checks: strict branch/scope default mode, no live run, no rebase or held_here."""
    repo_s = str(repo)
    real_s = os.path.realpath(repo_s)
    need_scope = False
    try:
        mode0 = q._land_branch_mode(branch, repo_s)
        hl = q.helm_lib()
        pairs = [hl.branch_mode(branch, repo_s)]
        if real_s != repo_s:
            pairs.append(hl.branch_mode(branch, real_s))
    except (Exception, SystemExit) as x:   # noqa: BLE001  # cq: broad-except unreadable mode fails closed
        return "its mode does not read (%s)" % type(x).__name__
    if mode0 not in (None, "default"):
        return "its mode in this repo is %s, not default" % mode0
    for mode, where in pairs:
        if mode not in (None, "default"):
            return "its mode in this repo is %s, not default" % mode
        if mode is None or where == "the default":
            need_scope = True
    if need_scope:
        sm_why = _dest_scope_mode_refusal(q, e, repo)
        if sm_why:
            return sm_why
    try:
        if q._branch_record_live(e):
            return "a local run of this branch is live here"
    except (Exception, SystemExit) as x:   # noqa: BLE001  # cq: broad-except unreadable local run records fail closed
        return "live runs here could not be judged (%s)" % type(x).__name__
    try:
        if q.rebasing_dir(str(repo), branch):
            return "a rebase of %s is in progress here" % branch
        held = q.held_here(str(repo), branch, quiet=True, evidence=has_evidence)
    except (Exception, SystemExit) as x:   # noqa: BLE001  # cq: broad-except unreadable local worktree fails closed
        return "local worktree here could not be judged (%s)" % type(x).__name__
    return "destination holds local work on this branch: %s" % held if held else ""


def _make_cand(q: Any, e: dict, h: str, t: float, tip: str, fin: dict, meta: dict) -> dict:
    """Construct the candidate finish entry through `ledger_to_finish` for pre-probe and claimable checks."""
    cand = copy.deepcopy(e)
    q.ledger_to_finish(cand, copy.deepcopy(fin), tip, ran_on=q.land_park_host(e), t=int(t), meta=copy.deepcopy(meta))
    cand.update(by="", put_at=int(t), **{"from": h.lower()})
    cand.pop("by_seen", None)
    return cand


def _strict_config_refusal(q: Any, s: Any) -> Tuple[str, Any]:
    """Fail-closed config reads for destination eligibility; returns ('', features) or (why, None)."""
    if q.common.read_registry()[1]:
        return q.UNREAD_WHY, None
    keys = ("wharf-runs/only", "wharf-runs/features") + (("wharf-runs/queue-repos",) if s is not None and q.open_fleet(s) else ())
    for key in keys:
        lines, err = q.common.config_read(key)
        if err or (lines is None and os.path.lexists(q.common.CONFIG / key)):
            return "%s does not read (%s)" % (key, err or "dangling link"), None
    feats = q.features()
    if getattr(feats, "unreadable", None):
        return "wharf-runs/features does not read", None
    return "", feats


def _check_destination_eligible(
    q: Any, s: Any, e: dict, h: str, t: float, tip: str, ra: dict, entries: Optional[dict], dry: bool,
) -> Tuple[str, Optional[dict]]:
    """Pure config, fence, and host-eligibility checks before any repo stat, git, account, worktree, or host probe."""
    cfg_why, feats = _strict_config_refusal(q, s)
    if cfg_why:
        return cfg_why, None
    forced = q.entry_forced_login(e)
    pre_fin, pre_meta = _build_spec(q, e, h, ra, {"forced_off": forced} if forced and q.force_vouched(e, forced) else {}, {})
    cand = _make_cand(q, e, h, t, tip, pre_fin, pre_meta)
    fbad = q.finish_bad(cand)
    if fbad:
        return "finish_bad: %s" % fbad, None
    if q.common.node_tenancy_pending():
        return "destination %s cannot claim its finish: %s" % (h, q.HELD_NODE), None
    why = (q.rc_mod().builder_refusal() or q.only_refusal(cand)
           or q.floor_refusal(cand) or q.claim_floor_refusal(cand, h))
    if not why and s is not None and q.open_fleet(s):
        why = q.fleet_fence(cand, h)
    scope = q.scope_of_store(s) if s is not None else None
    if not why and scope:
        why = q.scope_fence(cand, h, scope)
    if not why:
        why = q.eligibility_placement(cand, h) or q.finish_feature_refusal(h, feats)
    if not why:
        grants = feats.get(h, set())
        miss = [n for n in (cand.get("needs") or [])
                if (n not in grants or n in q.CODE_NEEDS) and not q.builtin_met(n, h)]
        if miss:
            why = "%s %s %s" % (h, "lacks" if h in feats else "has no feature line, so lacks", ", ".join(miss))
    if not why and cand.get("redraw_owed"):
        why = "its arm %s's re-draw is owed" % cand["redraw_owed"]
    if not why and cand.get("migrate_parked"):
        why = "its job is parked in %s" % cand["migrate_parked"]
    if not why and cand.get("running_on") and cand["running_on"].lower() != h:
        why = "its branch runs on %s" % cand["running_on"]
    if not why and q.refusal_active(cand, h, t):
        why = "refused here within the hour"
    if not why and q._num(cand.get("not_before")) > t:
        why = "not before its retry time"
    if why:
        return "destination %s cannot claim its finish: %s" % (h, why), None
    paused = q.rc_mod().run_pause(h)
    if paused:
        return "this host is paused (%s)" % paused, None
    s_health = q.store_blame(s, entries=entries) if s is not None else None
    if s_health is not None and s_health.get("unread"):
        return "its store's health did not read", None
    if s_health is not None:
        bhold = q.queue_blame().claim_hold(s_health, h, "finish", "claude", t)
        if bhold:
            return "destination %s cannot claim its finish: %s" % (h, bhold), None
    if dry:
        cv = q.switch_view(cached=True)
        if not cv.get("unreadable"):
            sw_why = q.switch_hold(cand, h, view=cv)
            if sw_why:
                return "destination %s cannot claim its finish: %s" % (h, sw_why), None
    return "", cand


def _check_destination_claimable(
    q: Any, s: Any, e: dict, h: str, t: float, tip: str, fin: dict, meta: dict,
    entries: Optional[dict], dry: bool, switch_view: Optional[dict] = None,
) -> str:
    """Validate candidate finish through `ledger_to_finish`, `finish_bad`, strict config reads, and `claimable`."""
    cand = _make_cand(q, e, h, t, tip, fin, meta)
    fbad = q.finish_bad(cand)
    if fbad:
        return "finish_bad: %s" % fbad
    cfg_why, _ = _strict_config_refusal(q, s)
    if cfg_why:
        return cfg_why
    s_health = q.store_blame(s, entries=entries) if s is not None else None
    if s_health is not None and s_health.get("unread"):
        return "its store's health did not read"
    view = switch_view if switch_view is not None else (q.switch_view(cached=True) if dry else None)
    if dry:
        with q._dry_claim():
            why = q.claimable(cand, h, t=t, fleet=q.open_fleet(s) if s is not None else False,
                              floor=q.start_floors(), scope=q.scope_of_store(s) if s is not None else None,
                              health=s_health, view=view)
    else:
        why = q.claimable(cand, h, t=t, fleet=q.open_fleet(s) if s is not None else False,
                          floor=q.start_floors(), scope=q.scope_of_store(s) if s is not None else None,
                          health=s_health, view=view)
    if why is not None:
        return "destination %s cannot claim its finish: %s" % (h, why)
    paused = q.rc_mod().run_pause(h)
    return "this host is paused (%s)" % paused if paused else ""


def _tug_refusal(q: Any, s: Any, e: dict, t: float) -> str:
    """"" when no tug holds E by the store's last read, else why not: the commit's own fence stays the authority."""
    if not isinstance(s, q.Fleet):
        return ""
    try:
        doc = q.tug_doc(s)
    except q.Torn:
        return "the tug's record does not read"
    word = q.scope_hex(s.scope) if isinstance(s, q.Scope) else None
    return "held by the tug" if q.tugland().held(e, int(t), doc, word, q=q) else ""


def _better_priority(q: Any, e: dict, p: Any) -> bool:
    """Whether P is a rank above the one build E carries: a landing takes its doc's word only then (`land_meta`)."""
    ranks = q.RANKS
    return isinstance(p, str) and p in ranks and ranks[p] < ranks.get(str(e.get("priority") or "normal"), ranks["normal"])


def _pre_probe_refusal(q: Any, s: Any, k: str, e: dict, h: str, src: str, t: float, read: Optional[list]) -> Tuple[str, dict]:
    """Cheap entry, bound, approval, spend, landing switch, and clone checks before any worktree or network probe."""
    if not q.ledger(e) or e.get("state") != q.PARKED or e.get("kind") == q.FINISH:
        return "it is not a parked build", {}
    if not q.built_park(e):
        return "it is not a proved built park", {}
    reach = q.lander_reach(e)
    if reach:
        return reach, {}
    if src == h.lower():
        return "this host is the build's source host", {}
    pin_why = _hard_pin_refusal(q, e, h, src)
    if pin_why:
        return pin_why, {}
    pk = q.park_of(e)
    pat, put_bound = q._whole(pk.get("at")), q.queue_limit("wharf-runs/land-put-bound")
    if not pat or t - pat < put_bound:
        return ("%s%d" % (NOT_DUE, pat + put_bound) if pat else "its park carries no time"), {}
    if q.land_put_started(e):
        return "its source already started a landing put", {}
    if q._land_entry_held(e):
        return "the entry marks held or unsaved work", {}
    if q._land_entry_live(e):
        return "a run of it may still be live", {}
    if e.get("replace") or e.get("next"):
        return "another put of it stands", {}
    if isinstance(s, q.Fleet) and q.land_owed(k, s.ob_ops()):
        return "a landing of it waits in this host's outbox", {}
    max_age = approval_max_age(q, src, read)
    if not q.land_approval_valid(e, t=t, max_age=max_age):
        return _approval_why(q, e, t, max_age), {}
    ra = q._as_dict(q.land_put_of(e).get("reply_approval"))
    if "evidence" in ra and not (isinstance(ra["evidence"], str) and SHA.fullmatch(ra["evidence"])):
        return "its approval carries an unreadable evidence commit", {}
    tug_why = _tug_refusal(q, s, e, t)
    if tug_why:
        return tug_why, {}
    if not q.common.autofinish_landings():
        return q.LANDINGS_OFF_SAID, {}
    emode_why = _entry_mode_refusal(q, e)
    if emode_why:
        return emode_why, {}
    return "", ra


def prove(
    q: Any, s: Any, k: str, e: dict, until: float, read: Optional[list], dry: bool,
    spent_fn: Callable[..., dict], origin_branch_fn: Callable[..., Tuple[Path, str]],
    brief_at_fn: Callable[..., str], clear_caches_fn: Callable[[Any], None],
) -> Any:
    """Prove whether built park E can be transferred to this host as a handed rule-C finish once."""
    h, src, t = q.host_name(), q.land_park_host(e), q.now()
    pre_why, ra = _pre_probe_refusal(q, s, k, e, h, src, t, read)
    if pre_why:
        return pre_why
    pk, tip = q.park_of(e), str(e.get("tip") or "")
    try:
        if spent_fn(e, "tries", str(pk.get("code") or ""), tip)["n"] >= LAND_TRIES:
            return "its 1 transfer try is spent"
    except (LookupError, TypeError, ValueError, AttributeError):
        return "its spend does not read"
    branch = str(e.get("branch") or "")
    if not q.BRANCH_OK.fullmatch(branch):
        return "its branch name does not read"
    entries = next((es for st, es in (read or ()) if st is s), None)
    elig_why, pre_cand = _check_destination_eligible(q, s, e, h, t, tip, ra, entries, dry)
    if elig_why:
        return elig_why
    repo = q.repo_path(str(e.get("repo") or "/nonexistent"))
    try:
        os.stat(repo / ".git")
    except (FileNotFoundError, NotADirectoryError):
        return "this host has no clone of %s" % e.get("repo")
    except OSError as x:
        return "this host's clone did not read (%s)" % type(x).__name__
    if time.monotonic() >= until:
        return "this pass's time for proofs was spent"
    sw_view: dict = {}
    src_why = _source_fresh(q, src, t, until, switch_out=sw_view)
    if src_why:
        return src_why
    view = sw_view or None
    if view is not None:
        sw_why = q.switch_hold(pre_cand, h, view=view)
        if sw_why:
            return "destination %s cannot claim its finish: %s" % (h, sw_why)
    local_why = _check_destination_local(q, e, repo, branch, "evidence" in ra)
    if local_why:
        return local_why
    try:
        repo_p, up = origin_branch_fn(q, e, until)
    except (ValueError, OSError) as x:
        return str(x) if type(x) is ValueError else "its branch did not read (%s)" % type(x).__name__
    if up != tip or up != ra.get("tip"):
        return "origin moved off the approved built tip"
    intent_why = _check_intent(q, repo_p, branch, tip, ra, until, brief_at_fn)
    if intent_why:
        return intent_why
    if not dry:
        clear_caches_fn(q)
    force_fin, force_meta = _derive_force(q, e, dry=dry)
    fin, meta = _build_spec(q, e, h, ra, force_fin, force_meta)
    dp = q.doc_priority(str(repo_p), branch)   # the owner's `Priority:`, as the source's own put reads it
    if _better_priority(q, e, dp):
        meta["priority"] = dp
    claim_why = _check_destination_claimable(q, s, e, h, t, tip, fin, meta, entries, dry, switch_view=view)
    if claim_why:
        return claim_why
    return {"tip": tip, "finish": fin, "finish_meta": meta, "why": "transferred landing from %s to %s" % (src, h)}


def _check_transfer_op(q: Any, cur: dict, op: dict, ra: dict, tip: str) -> str:
    """Verify OP's finish rights, metadata, evidence, and forced-login authority against CUR before conversion."""
    fin, meta = op.get("finish"), op.get("finish_meta")
    if not isinstance(fin, dict) or not isinstance(meta, dict):
        return "refused: malformed transfer finish"
    if (set(fin) - FINISH_KEYS or set(meta) - META_KEYS
            or fin.get("by") != "handed" or fin.get("rule") != "C" or fin.get("merge") is not False
            or fin.get("hold") is not False or fin.get("origin_has_tip") is not True
            or fin.get("from") != q._low(op["host"]) or meta.get("unattended") is not True
            or meta.get("prefer", "") != "" or meta.get("waiter", "") != ""
            or ("priority" in meta and not _better_priority(q, cur, meta["priority"]))):
        return "refused: transfer finish rights are not handed rule C"
    if ("evidence" in ra and fin.get("evidence") != ra["evidence"]) or ("evidence" not in ra and "evidence" in fin):
        return "refused: transfer finish evidence does not match approval"
    forced = q.entry_forced_login(cur)
    if forced and q.force_vouched(cur, forced):
        active = (fin.get("login") == forced and "forced_off" not in fin and meta.get("account") == forced)
        suspended = fin.get("forced_off") == forced and "login" not in fin and not meta.get("account")
        if not (active or suspended):
            return "refused: vouched forced login mismatch"
    elif "login" in fin or "forced_off" in fin or meta.get("account"):
        return "refused: unvouched forced login"
    bad = q.landing_bad(cur, op, tip)
    return "refused: %s" % bad if bad else ""


def apply_transfer(
    q: Any, cur: dict, op: dict, now: dict, d: dict, at: int, spent_fn: Callable[..., dict],
) -> str:
    """Reducer for `redrive` act=`land`: re-verify approval, bounds, pins, force vouching and finish_bad, then convert."""
    if d["row"] not in LAND_ROWS or cur.get("kind") == q.FINISH or not q.built_park(cur) or q.lander_reach(cur):
        return "refused: not a transferable built park"
    src = q.land_park_host(cur)
    if src in ("", "-") or src == str(op["host"]).lower():
        return "refused: source host cannot peer-transfer its own park"
    pin_why = _hard_pin_refusal(q, cur, str(op["host"]), src)
    if pin_why:
        return "refused: " + pin_why
    emode_why = _entry_mode_refusal(q, cur)
    if emode_why:
        return "refused: " + emode_why
    if q.land_put_started(cur) or q._land_entry_held(cur) or q._land_entry_live(cur) or cur.get("replace") or cur.get("next"):
        return "refused: park is not safe to transfer"
    due = now["at"] + q.queue_limit("wharf-runs/land-put-bound")
    if at < due:
        return "%s%d" % (NOT_DUE, due)
    if not q.land_approval_valid(cur, t=at, max_age=approval_max_age(q, src)):
        return "refused: no current source approval"
    ra = q._as_dict(q.land_put_of(cur).get("reply_approval"))
    tip = str(op.get("tip") or "")
    if not SHA.fullmatch(tip) or tip != cur.get("tip") or tip != ra.get("tip"):
        return "refused: tip does not match approved build"
    op_why = _check_transfer_op(q, cur, op, ra, tip)
    if op_why:
        return op_why
    rb = getattr(q, "_ROUND_BLAME", (None,))[0]
    if rb is not None:
        if rb.get("unread"):
            return "refused: its store's health did not read"
        hold = q.queue_blame().claim_hold(rb["state"], op["host"], "finish", "claude", at)
        if hold:
            return "refused: " + hold
    r = spent_fn(cur, "tries", now["code"], tip)
    if r["n"] >= LAND_TRIES:
        return "refused: its 1 try is spent"
    cur.setdefault("redrive", {}).setdefault("tries", {})["%s %s" % (tip, now["code"])] = dict(r, n=r["n"] + 1, at=at)
    cur.pop("land_end_session", None)
    cur.pop("prefer_asked", None)
    q.ledger_to_finish(cur, copy.deepcopy(op["finish"]), tip, ran_on=src, t=at, meta=copy.deepcopy(op["finish_meta"]))
    cur.update(by="", put_at=at, **{"from": q._low(op["host"])})
    cur.pop("by_seen", None)
    return "queued"


def recheck(
    q: Any, s: Any, k: str, op: dict, read: Optional[list], until: float,
    spent_fn: Callable[..., dict], origin_branch_fn: Callable[..., Tuple[Path, str]],
    brief_at_fn: Callable[..., str], clear_caches_fn: Callable[[Any], None],
) -> str:
    """Freshly re-read S, clear claim/login caches, and re-verify the entire transfer proof before CAS commit."""
    try:
        fresh = s.entries()
    except (q.Unreachable, q.Torn, OSError):
        return "its store did not read before transfer"
    cur = fresh.get(k)
    if not isinstance(cur, dict) or q.moved_fields(op["was"], cur):
        return "its park changed"
    updated = [(st, fresh if st is s else es) for st, es in (read or [(s, fresh)])]
    if not any(st is s for st, _ in updated):
        updated.append((s, fresh))
    again = prove(q, s, k, cur, until, updated, False, spent_fn, origin_branch_fn, brief_at_fn, clear_caches_fn)
    if not isinstance(again, dict):
        return again if isinstance(again, str) and again else "its transfer proof did not read"
    if any(again.get(f) != op.get(f) for f in ("tip", "finish", "finish_meta")):
        return "its transfer proof changed"
    return ""
