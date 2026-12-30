"""burst_evidence — separate evidence gathering from authorized targets for the spend guard
(docs/spend-guard-s2-redo-2026-12-22.md, S16). No live command calls it yet (S20–S22 connect it through S17's pure
decide()).

S1's policy separates what is observed and billed from what burst may touch:
  yard_wheres      current and recorded yard identities (torn and extra lists included): never billed as CI, never
                   described as CI, never targeted.
  bill_cfg_of      configured VMs less yard: billed, observed, counted in capacity (unnamed VMs stay here).
  target_cfg_of    only S1's `vms` and `drain`: the sole VMs permitted SSH unit reads, pins, address refresh, roster,
                   cleanup or power. `startable_names` narrows starts and call-offs to `vms` alone.
  skip_units_of    VMs in bill_cfg outside target_cfg: skipped by SSH unit reads, never alarmed as UNITS_UNREAD.

gather() runs one evidence pass: relist clock cleanup, pre-describe dated Spot refresh (live writers only; readers keep
saved prices), detached/pending discovery with project-first login borrowing, timestamp sampling immediately before
describes, one canonical describe pass for configured and detached VMs, observation updates preserving failed ages and
shapes, settlement of removed async starts once past 3 * boot_s and confirmed down, and target-only non-admin queue/SSH
reads that preserve still-fresh cached units for unread VMs."""
import copy
import inspect
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import burst as rule
import burst_bill
import burst_guard
import burst_limits
import burst_live as live
import burst_nodes as nodes
import burst_policy

PRICE_HEADROOM_S = 120   # refresh before slow reads cross review_by or PRICE_S
RELIST_STATE_CLOCKS = ("units_unread_since", "stop_refused", "drain_refused", "drain_failing",
                       "drain_unreach_since", "address_since", "calloff_waits")
RELIST_RULE_FIELDS = ("unpriced_since", "power")


def yard_wheres(policy, vms=(), budgets=None):
    """{where} of every current and recorded yard identity, including torn and extra lists in BUDGETS."""
    pol = policy or {}
    out = set(pol.get("recorded_yard") or ()) | set((pol.get("map") or {}).get("yard") or ())
    ynames = set(pol.get("yard") or ())
    out |= {rule.where(vm) for vm in (pol.get("cfg") or {}).get("vms") or () if vm["name"] in ynames}
    if isinstance(budgets, dict):
        entries, rest = [], [{k: v for k, v in budgets.items() if k != "gcp"}]
        for gcp in burst_policy._copies(budgets.get("gcp")):
            if not isinstance(gcp, dict):
                rest.append(gcp)   # malformed containers may still hold intact yard identities
                continue
            for y in burst_policy._copies(gcp["yard"]) if "yard" in gcp else ():
                entries += y if isinstance(y, list) else (burst_policy._entries(y) if y else [])
            rest.append({k: v for k, v in gcp.items() if k != "yard"})
        for k, v in burst_policy._pairs(rest, notes=False):
            if k in burst_policy.YARD:
                for x in burst_policy._copies(v):
                    if isinstance(x, (str, list)) or isinstance(x, dict) and not burst_policy.HOSTED & set(x):
                        entries += burst_policy._entries(x) if x else []
        if entries:
            out |= burst_policy._torn(entries, list(vms))[0]
    return out


def bill_cfg_of(policy, cfg, budgets=None, extra_yard=()):
    """CFG excluding current and recorded yard identities (even on last_cfg) and EXTRA_YARD's; keeps unnamed VMs for
    capacity."""
    if cfg is None:
        return None
    yw = yard_wheres(policy, cfg["vms"], budgets=budgets) | set(extra_yard)
    ynames = set((policy or {}).get("yard") or ()) if not (policy or {}).get("cfg") else set()
    if not yw and not ynames:
        return cfg
    return dict(cfg, vms=[vm for vm in cfg["vms"] if rule.where(vm) not in yw and vm["name"] not in ynames])


def target_names(policy):
    """Names permitted SSH reads, pins, address refresh, roster, cleanup or power: S1's `vms` and `drain` alone."""
    return set((policy or {}).get("vms") or ()) | set((policy or {}).get("drain") or ())


def startable_names(policy):
    """Names permitted to start or return to service: S1's `vms` alone."""
    return set((policy or {}).get("vms") or ())


def target_cfg_of(policy, cfg, budgets=None):
    """CFG keeping only S1's authorized targets (`vms` and `drain`), matching physical identity where cfg reads."""
    if cfg is None:
        return None
    allowed, yw = target_names(policy), yard_wheres(policy, cfg["vms"], budgets=budgets)
    cur = {v["name"]: rule.where(v) for v in ((policy or {}).get("cfg") or {}).get("vms") or ()}
    return dict(cfg, vms=[vm for vm in cfg["vms"] if vm["name"] in allowed and rule.where(vm) not in yw
                          and (not cur or cur.get(vm["name"]) == rule.where(vm))])


def skip_units_of(policy, cfg, budgets=None):
    """Names in CFG intentionally skipped by SSH unit reads (unnamed or yard): never alarmed as UNITS_UNREAD."""
    if cfg is None:
        return set()
    allowed = {vm["name"] for vm in target_cfg_of(policy, cfg, budgets=budgets)["vms"]}
    return {vm["name"] for vm in cfg["vms"] if vm["name"] not in allowed}


def reset_relisted(view, saved_where, places):
    """Start clocks and last power anew for machines that left and are listed again (S16-from-S12), keeping requests,
    drains, holds and dead marks. Mutates VIEW in place; returns the relisted names."""
    if not isinstance(saved_where, dict) or not isinstance(view, dict):
        return set()
    prev = set(saved_where.values())
    relisted = {n for n, w in (places or {}).items() if w not in prev}
    for n in relisted:
        for k in RELIST_STATE_CLOCKS:
            if isinstance(view.get(k), dict):
                view[k].pop(n, None)
        if isinstance(view.get("rule"), dict):
            for k in RELIST_RULE_FIELDS:
                if isinstance(view["rule"].get(k), dict):
                    view["rule"][k].pop(n, None)
    return relisted


def _call_refresh_prices(b, cfg):
    try:
        sig = inspect.signature(b.refresh_prices)
        accepts = ("max_age" in sig.parameters
                   or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()))
    except (TypeError, ValueError):
        accepts = False
    return b.refresh_prices(cfg, max_age=0) if accepts else b.refresh_prices(cfg)


def prices_need_refresh(policy, cfg, dated_prices, now, headroom=PRICE_HEADROOM_S, budgets=None, extra_vms=(), obs=None):
    """True when any required table-priced (family, region) row is missing, future, stale or within headroom of PRICE_S."""
    non_yard = bill_cfg_of(policy, cfg, budgets=budgets)
    if non_yard is None:
        return False
    not_off, required = set(non_yard.get("not_offered") or ()), set()
    for vm in [*non_yard["vms"], *(extra_vms or ())]:
        o = (obs or {}).get(rule.where(vm)) if isinstance(obs, dict) else None
        st = {"machine_type": o.get("machine_type")} if isinstance(o, dict) and o.get("machine_type") else None
        reg = rule.region_of(vm["zone"])
        family = rule.vm_size_family(vm, st)[1]
        # a family the Spot table never lists stays missing after every refresh, so it asks for none
        if rule.table_priced(vm, st) and family in nodes.SPOT_FAMILIES and reg not in not_off:
            required.add((family, reg))
    dated = dated_prices if isinstance(dated_prices, dict) else {}
    limit = burst_limits.PRICE_S - headroom
    return any(k not in dated or not rule.number(dated[k][1]) or dated[k][1] > now or now - dated[k][1] > limit
               for k in required)


def maybe_refresh_prices(b, policy, cfg, dated_prices, now, a=None, readonly=False, headroom=PRICE_HEADROOM_S,
                         budgets=None, extra_vms=(), obs=None):
    """Force a live dated Spot refresh (max_age=0) before describes when review coverage lapses (or is within headroom)
    and a required region is missing, stale or near expiry. Readers (readonly=True) use saved prices only, and a table the
    caller named (--prices) is used as it is: the refresh writes the default one."""
    by = ((policy or {}).get("rates") or {}).get("review_by")
    if readonly or getattr(a, "prices", None) or by is None or now + headroom <= by or not hasattr(b, "refresh_prices"):
        return dated_prices
    if prices_need_refresh(policy, cfg, dated_prices, now, headroom=headroom, budgets=budgets, extra_vms=extra_vms, obs=obs):
        answer = _call_refresh_prices(b, bill_cfg_of(policy, cfg, budgets=budgets) or cfg)
        if isinstance(answer, tuple) and len(answer) == 2 and not answer[0]:
            print("burst: WARN Spot prices not refreshed (%s)" % answer[1], file=sys.stderr)
        return nodes.load_dated_prices(b.prices_path(cfg, a))
    return dated_prices


def update_one_observation(obs, where, st, asked_at):
    """Update one VM's canonical observation in OBS. Failed describes preserve prior at/shape/spot and set failed=True."""
    canon = rule.CANON.get(st["status"]) if isinstance(st, dict) and isinstance(st.get("status"), str) else None
    if canon is not None:
        mt = st.get("machine_type") if isinstance(st.get("machine_type"), str) and st.get("machine_type") else None
        spot = st.get("spot") if isinstance(st.get("spot"), bool) else None
        obs[where] = {"at": asked_at, "failed": False, "status": canon, "machine_type": mt, "spot": spot}
    elif isinstance(obs.get(where), dict):
        prev = obs[where]
        obs[where] = {"at": prev.get("at"), "failed": True, "status": prev.get("status"),
                      "machine_type": prev.get("machine_type"), "spot": prev.get("spot")}
    else:
        obs[where] = {"at": None, "failed": True, "status": None, "machine_type": None, "spot": None}


def update_observations(prev_obs, statuses_by_where, asked_at, exclude=()):
    """Return updated guard.observations dict from canonical STATUSES_BY_WHERE, preserving peers' ages."""
    skip = set(exclude or ())
    out = {w: copy.deepcopy(o) for w, o in (prev_obs or {}).items() if w not in skip}
    for w, st in (statuses_by_where or {}).items():
        if w not in skip:
            update_one_observation(out, w, st, asked_at)
    return out


def _borrow_login(vm, listed, cfg=None):
    """Fill missing gcloud credentials on a detached VM from a listed VM of its project first, then any listed VM."""
    if vm.get("gcloud_configuration") or vm.get("gcloud_account"):
        return vm
    with_login = [v for v in listed if v.get("gcloud_configuration") or v.get("gcloud_account")]
    like = next((v for v in with_login if v.get("project") == vm.get("project")), None) or (
        with_login[0] if with_login else None)
    src = like if like is not None else (cfg or {})
    out = dict(vm)
    for k in ("gcloud_configuration", "gcloud_account"):
        if src.get(k):
            out[k] = src[k]
    return out


def _place_vm(w):
    project, zone, instance = w.split("/")
    return {"name": instance, "project": project, "zone": zone, "instance": instance}


def detached_vms(policy, bill, track, bill_cfg, last_cfg=None, pending=None, away_requests=None, budgets=None,
                 extra_yard=()):
    """{where: vm} of detached non-yard machines to describe beside BILL_CFG (S16-from-S15): open bill, reserving track,
    pending starts and open away requests, excluding all current and recorded yard identities, with project-first login
    borrowing where neither last_cfg, bill.away nor pending recorded one."""
    if bill_cfg is None:
        return {}
    all_vms = [*bill_cfg["vms"], *((last_cfg or {}).get("vms") or ()),
               *(pending or {}).values(), *((bill or {}).get("away") or {}).values()]
    yw = yard_wheres(policy, all_vms, budgets=budgets) | set(extra_yard or ())
    here = {rule.where(vm) for vm in bill_cfg["vms"]}
    old, kept = {rule.where(vm): vm for vm in (last_cfg or {}).get("vms") or ()}, (bill or {}).get("away") or {}
    pend = {w: vm for w, vm in (pending or {}).items() if w not in yw}
    for w in away_requests or ():
        if burst_policy._where(w) and w not in yw and w not in here and w not in pend:
            pend[w] = copy.deepcopy(old.get(w) or kept.get(w) or _place_vm(w))
    raw = burst_bill.detached(bill, track, bill_cfg, last_cfg, pend)
    yw |= yard_wheres(policy, [*all_vms, *raw.values()], budgets=budgets)
    listed = [vm for vm in bill_cfg["vms"] if rule.where(vm) not in yw] or [
        vm for vm in (last_cfg or {}).get("vms") or () if rule.where(vm) not in yw]
    return {w: _borrow_login(vm, listed, bill_cfg) for w, vm in raw.items() if w not in yw}


def settle_joining_yard(bill, yw, cfg, last_cfg, pending, now, prices=None):
    """Bill any machine that just joined the yard ONCE more from its open CI bill entries (without describing the yard),
    returning (stamped_rows, still_owed) where still_owed names unpriced debt a person must settle (S16-from-S15).
    Once charge() runs without yard machines, those entries are gone from bill and never billed again."""
    if not isinstance(bill, dict) or not rule.number(bill.get("at")) or not yw:
        return [], {}
    joining = sorted({w for k in burst_bill.OPEN for w in bill.get(k, ())} & set(yw))
    if not joining:
        return [], {}
    sources = {rule.where(vm): vm for vm in [*(last_cfg or {}).get("vms", ()), *(cfg or {}).get("vms", ())]}
    kept, pend = bill.get("away") or {}, pending or {}
    base_cfg = cfg or last_cfg or {"bars": dict(rule.BARS)}
    vms, names = [], {}
    for w in joining:
        spec = copy.deepcopy(sources.get(w) or kept.get(w) or pend.get(w) or dict(_place_vm(w), disk_gb=0))
        names[w] = spec["name"]
        vms.append(dict(spec, name=w))
    prev = copy.deepcopy(bill)
    prev.pop("where", None)
    one_cfg = dict(base_cfg, vms=vms)
    silent = [w for w in joining if w not in (prev.get("running") or ()) and w in (prev.get("unbilled") or {})]
    direct = [vm for vm in vms if vm["name"] not in silent]
    rows, next_bill = rule.bill(prev, {}, dict(one_cfg, vms=direct), now, prices=prices) if direct else ([], {"owed": {}})
    still_owed = {w: next_bill["owed"][w] for w in joining if w in (next_bill.get("owed") or {})}
    for w in silent:
        more, one = burst_bill._unanswered(prev, w, one_cfg, now, prices)
        rows += more
        if w in (one.get("owed") or {}):
            still_owed[w] = one["owed"][w]
    return [dict(r, vm=names[r["vm"]], where=r["vm"]) for r in rows], still_owed


def _valid_pending_vm(w, vm, started_at, boot_s):
    """Return a valid_guard-compliant pending_vms entry if VM validates with its own credentials, else None."""
    if not isinstance(vm, dict) or not rule.number(started_at) or started_at < 0 or not rule.number(boot_s) or boot_s < 0:
        return None
    raw = {k: v for k, v in vm.items() if k not in ("started_at", "boot_s")}
    checked, why = rule._validate_vm(0, raw, None, None, set(), set(), set(), set())
    return dict(checked, started_at=started_at, boot_s=boot_s) if not why and rule.where(checked) == w else None


def _boot_s(vm, cfg, fallback):
    """Safely read boot_s from a VM's top-level boot_s, its per-VM bars, its cfg's bars, or FALLBACK."""
    if isinstance(vm, dict) and rule.number(vm.get("boot_s")):
        return vm["boot_s"]
    vm_bars = vm.get("bars") if isinstance(vm, dict) and isinstance(vm.get("bars"), dict) else None
    if vm_bars and rule.number(vm_bars.get("boot_s")):
        return vm_bars["boot_s"]
    cfg_bars = cfg.get("bars") if isinstance(cfg, dict) and isinstance(cfg.get("bars"), dict) else None
    if cfg_bars and rule.number(cfg_bars.get("boot_s")):
        return cfg_bars["boot_s"]
    return fallback


def settle_pending(bill_cfg, pending_in, view_requests, away_requests, statuses_by_where, asked_at, last_cfg=None,
                   exclude=()):
    """Update pending_vms and away_requests after describes at ASKED_AT (pure).
    Listed VMs stay while not down or while their open request is within 3 * boot_s.
    Unlisted async starts stay until their request settles (>= 3 * boot_s) AND a describe confirms down."""
    by_w = {rule.where(vm): vm for vm in (bill_cfg or {}).get("vms") or ()}
    old_w = {rule.where(vm): vm for vm in (last_cfg or {}).get("vms") or ()}
    default_boot = _boot_s(None, bill_cfg, _boot_s(None, last_cfg, rule.BARS["boot_s"]))
    skip, vreqs = set(exclude or ()), view_requests or {}
    areqs = {w: t for w, t in (away_requests or {}).items() if w not in skip}
    next_pending, next_away = {}, {}
    for w in sorted((set(pending_in or ()) | set(areqs)) - skip):
        vm, st = (pending_in or {}).get(w), (statuses_by_where or {}).get(w)
        is_down = (st or {}).get("status") in rule.DOWN
        if w in by_w:
            cur = by_w[w]
            boot_s = _boot_s(vm, None, _boot_s(cur, bill_cfg, default_boot))
            req_at = vreqs.get(cur["name"])
            started_at = (vm["started_at"] if vm and rule.number(vm.get("started_at"))
                          else (req_at if rule.number(req_at) else asked_at))
            if not is_down or (rule.number(req_at) and asked_at - req_at < 3 * boot_s):
                entry = _valid_pending_vm(w, cur, started_at, boot_s)
                if entry is not None:
                    next_pending[w] = entry
            continue
        req_at = areqs.get(w)   # strictly by physical where, never by vm["name"]
        boot_s = _boot_s(vm, None, _boot_s(old_w.get(w), last_cfg, default_boot))
        started_at = vm.get("started_at") if vm else None
        settling = ((rule.number(req_at) and asked_at - req_at < 3 * boot_s)
                    or (rule.number(started_at) and asked_at - started_at < 3 * boot_s))
        if is_down and not settling:
            continue   # request settled and confirmed down: drops from both pending_vms and away_requests
        if w in areqs:
            next_away[w] = req_at
        if vm is not None:
            next_pending[w] = copy.deepcopy(vm)
        elif w in old_w and rule.number(req_at):
            entry = _valid_pending_vm(w, old_w[w], req_at, boot_s)
            if entry is not None:
                next_pending[w] = entry
    return next_pending, next_away


def requested_wheres(cfg, view_requests, away_requests=None):
    """{where} of VMs with an open start request: listed ones via view['requests'], unlisted via binding.away."""
    by_n = {vm["name"]: rule.where(vm) for vm in (cfg or {}).get("vms") or ()}
    return ({by_n[n] for n in (view_requests or ()) if n in by_n}
            | {w for w in (away_requests or ()) if burst_policy._where(w)})


def _describe_detached(b, away, a=None):
    """Describe detached VMs keyed strictly by `where`, returning canonical ({where: st_or_None}, [why...])."""
    if not away:
        return {}, []
    if getattr(a, "status", None):
        raw, whys = b.statuses_of({"vms": [dict(vm, name=w) for w, vm in away.items()]}, a)
        return rule.canonical(raw) or {}, whys
    out, whys, items = {}, [], list(away.items())
    if len(items) == 1:
        (w, vm), = items
        st, why = b.describe(vm)
        out[w] = st
        whys += ["%s: %s" % (w, why)] if why else []
    else:
        with ThreadPoolExecutor(max_workers=min(16, len(items))) as pool:
            for (w, _), (st, why) in zip(items, pool.map(lambda p: b.describe(p[1]), items)):
                out[w] = st
                if why:
                    whys.append("%s: %s" % (w, why))
    return rule.canonical(out) or {}, whys


def describe_fleet(b, bill_cfg, away, a=None, clock=time.time):
    """Sample asked_at immediately before describes and read configured + detached VMs into one canonical map.
    Returns (asked_at, statuses_by_where, statuses_by_name, desc_whys)."""
    asked_at = clock()
    cfg_raw, whys = b.statuses_of(bill_cfg, a) if bill_cfg["vms"] else ({}, [])
    cfg_sts = rule.canonical(cfg_raw) or {}
    by_where = {rule.where(vm): cfg_sts.get(vm["name"]) for vm in bill_cfg["vms"]}
    det_sts, det_whys = _describe_detached(b, {w: vm for w, vm in (away or {}).items() if w not in by_where}, a=a)
    by_where.update(det_sts)
    by_name = {vm["name"]: by_where.get(rule.where(vm)) for vm in bill_cfg["vms"]}
    return asked_at, by_where, by_name, list(whys) + det_whys


def _binding_with_requests(binding, next_away_reqs):
    """Copy BINDING with its away['state']['requests'] replaced by NEXT_AWAY_REQS."""
    if binding is None:
        return None
    away = copy.deepcopy(binding.away)
    state_away = away.setdefault("state", {})
    if next_away_reqs:
        state_away["requests"] = dict(next_away_reqs)
    else:
        state_away.pop("requests", None)
    return burst_guard.Binding(binding.places, away)


def gather(b, snap, a, *, readonly=False, read_queue=True, clock=time.time, actions=None):
    """One evidence pass for a guarded snapshot (live tick, plan, dry tick or status).
    Never mutates SNAP; separates evidence (bill_cfg + detached) from authorized targets (target_cfg)."""
    policy, budgets = snap.get("policy") or {}, snap.get("budgets")
    has_view = snap.get("view") is not None
    # When snap["view"] is None (first-use legacy preview or corrupt-state fault), never treat raw snap["state"] as a
    # guarded view: its bill may be by name or its fields may be unvalidated.
    view = copy.deepcopy(snap["view"]) if has_view else {}
    g_prev = view.get("guard") if has_view and isinstance(view.get("guard"), dict) else {}
    listed = snap.get("cfg") is not None
    raw_cfg = snap["cfg"] if listed else g_prev.get("last_cfg")
    if raw_cfg is None:
        yw = yard_wheres(policy, budgets=budgets)
        return {"bill_cfg": None, "target_cfg": None, "startable": set(), "skip_units": set(), "yard": yw,
                "listed": listed, "relisted": set(), "view": view, "binding": snap.get("binding"), "away": {},
                "pending_vms": {}, "away_requests": {}, "requested": set(), "asked_at": clock(),
                "statuses_by_where": {}, "statuses": {}, "observations": update_observations(g_prev.get("observations"), {}, 0, exclude=yw),
                "dated_prices": {}, "prices": {}, "raw_parts": None, "busy_set": set(), "gh_remaining": None,
                "actions": None, "desc_whys": [], "queue_why": None}
    relisted = set()
    if listed and has_view and snap.get("binding") is not None:
        saved_where = snap["state"].get("where") if isinstance(snap.get("state"), dict) else None
        relisted = reset_relisted(view, saved_where, snap["binding"].places)
    pending_in = copy.deepcopy(g_prev.get("pending_vms") or {}) if has_view else {}
    binding = snap.get("binding") if has_view else None
    away_reqs = copy.deepcopy(((binding.away.get("state") or {}).get("requests") or {}) if binding else {})
    bill_keys = {w for k in (*burst_bill.OPEN, "up") for w in ((view.get("bill") or {}).get(k) or ())}
    obs_keys = set(g_prev.get("observations") or ())
    all_vms = [*(raw_cfg.get("vms") or ()), *((g_prev.get("last_cfg") or {}).get("vms") or ()),
               *pending_in.values(), *((view.get("bill") or {}).get("away") or {}).values(),
               *(_place_vm(w) for w in (bill_keys | obs_keys | set(away_reqs) | (burst_bill._reserving(snap.get("track")) or set())) if burst_policy._where(w))]
    yw = yard_wheres(policy, all_vms, budgets=budgets)   # one yard for all below: a machine is billed or the yard's, never both
    bill_cfg = bill_cfg_of(policy, raw_cfg, budgets=budgets, extra_yard=yw)
    target_cfg = target_cfg_of(policy, bill_cfg, budgets=budgets)
    away = (detached_vms(policy, view.get("bill"), snap.get("track"), bill_cfg, g_prev.get("last_cfg"),
                         pending_in, away_reqs, budgets=budgets, extra_yard=yw) if has_view else {})
    dated_prices = maybe_refresh_prices(
        b, policy, bill_cfg, nodes.load_dated_prices(b.prices_path(bill_cfg, a)), clock(), a=a, readonly=readonly,
        budgets=budgets, extra_vms=away.values(), obs=g_prev.get("observations"))
    prices = {k: u for k, (u, _) in dated_prices.items()}
    asked_at, by_where, by_name, desc_whys = describe_fleet(b, bill_cfg, away, a=a, clock=clock)
    next_pending, next_away_reqs = settle_pending(
        bill_cfg, pending_in, view.get("requests"), away_reqs, by_where, asked_at,
        last_cfg=g_prev.get("last_cfg"), exclude=yw)
    # a machine settled and gone keeps no observation: guarded_machines() would describe it at every disarm
    followed = {*by_where, *next_pending, *next_away_reqs}
    obs = update_observations({w: o for w, o in (g_prev.get("observations") or {}).items() if w in followed},
                              by_where, asked_at, exclude=yw)
    raw_parts, busy_set, gh_rem, queue_why, used_actions = None, set(), None, None, None
    if read_queue:
        if bill_cfg.get("runner_labels"):
            raw_parts, busy_set, gh_rem, queue_why = live._read_nonadmin_raw(
                b, target_cfg, by_name, view, readonly=readonly, actions=actions,
                keep_unread_units=True, allow_pin=not readonly, prune_vms=bill_cfg["vms"])
            if raw_parts is not None:
                raw_parts["at"] = clock()   # when the slow reads ended, on this pass's own clock
                used_actions = raw_parts["actions"]
        else:
            queue_why = "burst.json names no runner_labels, without which the spend guard moves nothing"
    return {
        "bill_cfg": bill_cfg, "target_cfg": target_cfg, "startable": startable_names(policy),
        "skip_units": skip_units_of(policy, bill_cfg, budgets=budgets), "yard": yw, "listed": listed,
        "relisted": relisted, "view": view, "binding": _binding_with_requests(binding, next_away_reqs),
        "away": away, "pending_vms": next_pending, "away_requests": next_away_reqs,
        "requested": requested_wheres(bill_cfg, view.get("requests"), next_away_reqs),
        "asked_at": asked_at, "statuses_by_where": by_where, "statuses": by_name, "observations": obs,
        "dated_prices": dated_prices, "prices": prices, "raw_parts": raw_parts, "busy_set": busy_set,
        "gh_remaining": gh_rem, "actions": used_actions, "desc_whys": desc_whys, "queue_why": queue_why,
    }
