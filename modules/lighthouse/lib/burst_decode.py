"""The spend guard's input snapshot (spend-guard-s2-redo S13). Pure; the live tick and `burst arm`
read through it (burst_live.snapshot), and `plan` and `status` do not yet.

decode() takes supplied file contents, not paths: config, arm, state and budgets, each UTF-8 text (or bytes), None
only for a proved absent file. Pass failed opens/decodes in errors under those same keys, dangling links included.
rows is the whole ledger's decoded rows, [] for proved absence, None for an unread ledger; the answer's `rows` are the same,
None where one of them does not read, but in legacy mode as supplied. No input is rewritten.
Supply live.valid_state as valid_state; importing this decoder needs no live adapter or core/config discovery.

mode chooses legacy (stateless if state is unusable), unadopted (legacy ceiling protection with admissions held),
guarded, or fault (no moves or state writes). policy retains account-local faults and the four target lists.
A config that does not read beside a usable guarded state and a readable arm and map stays guarded and writable:
config-unread is in faults, cfg is None, policy names no target, and view stands on the last good config.
track and saved are None only with preview=True on first use, or a proposed attended initialization transaction. First
use is judged from the marks, arm, state, ledger and pending rows; a policy fault stays in policy and is no lost evidence.
recovery says a person must settle lost evidence: a map (map-unread, in policy's why), an arm record beside any mark, a
state, a track, or guarded activity with no guarded state, which an unread ledger cannot rule out. A lost saved entry is
not in it: saved-unread drains that account until an attended reconciliation writes the entry.
initializing judges that transaction's inputs alone; it grants no adoption authority. ADOPTION_ALLOWED stays false.
All errors and bindings are private: only the host's alarm and log may name them.
"""
import json

import burst as rule
import burst_guard
import burst_limits
import burst_notices
import burst_policy as policy
import burst_window

ADOPTION_ALLOWED = False
GUARD_KEYS = {"track", "saved", "observations", "last_cfg", "pending_vms", "evaluation", "notices"}
OBS_KEYS = {"at", "failed", "status", "machine_type", "spot"}


def _duplicates(obj):
    todo = [obj]
    while todo:
        obj = todo.pop()
        if isinstance(obj, policy._Twice):
            return True
        todo.extend(obj.values() if isinstance(obj, dict) else obj if isinstance(obj, list) else ())
    return False


def _file(text, error):
    out = {"text": text, "present": text is not None or error is not None, "obj": None, "error": error}
    if text is not None and error is None:
        try:
            out["obj"] = policy.load(text.decode("utf-8") if isinstance(text, bytes) else text)
        except (ValueError, RecursionError, TypeError) as exc:
            out["error"] = str(exc)
    return out


def _config(obj):
    return rule.config({k: v for k, v in obj.items() if k != "spend_guard"} if isinstance(obj, dict) else obj)


def _guard_config(obj):
    """Guarded config validation shared with the writer's price-source selection; legacy parsing stays separate."""
    if _duplicates(obj) or isinstance(obj, dict) and "spend_guard" in obj and not isinstance(obj["spend_guard"], bool):
        return None, "duplicate keys or invalid spend_guard flag"
    return _config(obj)


def _arm(obj, marked=True):
    """Whether an arm record reads. With no mark anywhere `at` may be missing, as main allows; an unknown key never may,
    since a slip of `guard` would hide an adoption."""
    return (isinstance(obj, dict) and not _duplicates(obj) and set(obj) <= {"armed", "at", "guard"}
            and isinstance(obj.get("armed"), bool)
            and (not marked or not obj["armed"] or "at" in obj)
            and ("at" not in obj or rule.number(obj["at"]) and obj["at"] >= 0)
            and ("guard" not in obj or isinstance(obj["guard"], dict) and set(obj["guard"]) <= {"map", "cutover"}
                 and isinstance(obj["guard"].get("cutover", False), bool)))


def _last_config(lc):
    """(normalized cached config, error); excluding every yard VM may leave an empty internal roster."""
    # config()'s normalized output names these optional fields even when none was configured.
    return rule.config({k: v for k, v in lc.items()
                        if v is not None or k not in ("runner_labels", "prices_file", "exclude_labels")}, allow_empty=True)


def _places_vms(lc):
    """Whether every VM of a config that no longer reads still has a name and a place of its own."""
    vms = lc.get("vms")
    if not isinstance(vms, list) or not vms or not all(isinstance(v, dict) and isinstance(v.get("name"), str) for v in vms):
        return False
    places = ["%s/%s/%s" % tuple(v.get(k) for k in ("project", "zone", "instance")) for v in vms]
    return all(policy._where(w) for w in places) and len(set(places)) == len({v["name"] for v in vms}) == len(vms)


def valid_guard(g, cfg_reads=False):
    """Validate holders before use; preserve bad saved accounts and tracks for saved-unread and track-unread.
    Notices, when present, must be S7's whole record: a damaged trip can never become an empty record."""
    if not isinstance(g, dict) or not set(g) <= GUARD_KEYS:
        return False
    if any(k in g and not isinstance(g[k], dict) for k in ("track", "saved", "observations", "pending_vms")):
        return False
    if not {"observations", "pending_vms", "last_cfg"} <= set(g):   # every guarded save writes them: a missing one was lost
        return False
    if not set(g.get("saved", {})) <= set(policy.ALIASES):
        return False
    # Another release's schema may refuse the last good config. With today's config read, that is no lost state.
    lc = g["last_cfg"]
    if not isinstance(lc, dict) or _last_config(lc)[1] and not (cfg_reads and _places_vms(lc)):
        return False
    for w, o in g["observations"].items():
        if (not policy._where(w) or not isinstance(o, dict) or set(o) != OBS_KEYS
                or not isinstance(o["failed"], bool) or not (o["at"] is None or rule.number(o["at"]) and o["at"] >= 0)
                or any(o[k] is not None and not isinstance(o[k], str) for k in ("status", "machine_type"))
                or o["spot"] is not None and not isinstance(o["spot"], bool)):
            return False
    for w, vm in g["pending_vms"].items():
        if (not policy._where(w) or not isinstance(vm, dict)
                or any(not rule.number(vm.get(k)) or vm[k] < 0 for k in ("started_at", "boot_s"))):
            return False
        raw = {k: v for k, v in vm.items() if k not in ("started_at", "boot_s")}
        checked, why = rule._validate_vm(0, raw, None, None, set(), set(), set(), set())
        if why or rule.where(checked) != w:
            return False
    if "evaluation" in g and g["evaluation"] is not None:
        e = g["evaluation"]
        if (not isinstance(e, dict) or "as_of" in e and not rule.number(e["as_of"])
                or "accounts" in e and (not isinstance(e["accounts"], dict)
                                         or not all(a in policy.ALIASES and isinstance(v, dict) for a, v in e["accounts"].items()))):
            return False
    return "notices" not in g or (burst_notices._reads(g["notices"]) and all(
        a in (*policy.ALIASES, "*") and isinstance(mid, str) and mid and isinstance(accepted, bool)
        for a, mid, accepted in g["notices"]["seen"]) and all(
        a["reading"] is None or a["reading"]["net_usd"] <= 0 or a["trip"] is not None
        for a in g["notices"]["accounts"].values()))


def decode(contents, now, *, valid_state, errors=None, rows=None, preview=False, initializing=False):
    """One snapshot for writer and preview. Supply all four reads from the same locked pass (a preview's own copy).
    files retains original bytes/text, duplicate-aware objects and read errors, even for an unusable state.
    A guarded save requires writable; never save a fault snapshot or initialize from its empty track/saved sentinels."""
    files = {k: _file(contents[k], (errors or {}).get(k)) for k in ("config", "arm", "state", "budgets")}
    marks = []
    try:
        marks = policy.markers(*(files[k]["obj"] for k in ("config", "arm", "state")))
        return _decode(files, marks, now, valid_state=valid_state, rows=rows, preview=preview, initializing=initializing)
    except RecursionError:
        # Parsed JSON may still exceed a helper's expansion/copy limit. Keep the originals without copying them.
        faults = [("inputs-unread", "post-parse processing exceeded the recursion limit; inputs preserved")]
        budgets = files["budgets"]["obj"]
        if files["budgets"]["present"] and budgets is None:
            budgets = files["budgets"]["text"] or ""
        return dict(files=files, marks=marks, mode="fault", cfg=None, cfg_error=None, budgets=budgets,
                    arm=files["arm"]["obj"], state=files["state"]["obj"], stateless=False, faults=faults,
                    policy=dict(mode="fault", why=faults, cfg=None, freeze=True, cutover=False),
                    unadopted_key=False, first_use=False, initializing=False, recovery=True, writable=False,
                    rows=None, track={}, saved={}, view=None, binding=None)


def _decode(files, marks, now, *, valid_state, rows, preview, initializing):
    """Post-parse processing inside decode()'s recursion boundary; FILES always retains the original evidence."""
    raw, arm, state, budgets = (files[k]["obj"] for k in files)
    # None belongs to an absent budgets file alone; null and failed reads retain the lost-yard meaning.
    if files["budgets"]["present"] and (files["budgets"]["error"] is not None or budgets is None):
        budgets = files["budgets"]["text"] or ""
    faults = []
    for k in ("config", "arm"):
        f = files[k]
        if f["error"] is not None or f["present"] and not (isinstance(raw, dict) if k == "config" else _arm(arm, bool(marks))):
            faults.append((k + "-unread", "%s: %s" % (k, f["error"] or "invalid record")))
    # Main takes the last duplicate in marker-free config/state. Arm must always read: its loss can hide adoption.
    if not marks:
        for k in ("config", "state"):
            if files[k]["present"] and files[k]["error"] is None:
                files[k]["legacy"] = json.loads(files[k]["text"])
        cfg, cfg_error = (None, files["config"]["error"]) if files["config"]["error"] is not None or not files["config"]["present"] else (
            _config(files["config"]["legacy"]))
        state = files["state"].get("legacy", {} if not files["state"]["present"] else None)
        return dict(files=files, marks=marks, mode="fault" if faults else "legacy", cfg=cfg, cfg_error=cfg_error, budgets=budgets,
                    arm=arm, state=state, stateless=not faults and cfg is not None and not valid_state(state), faults=faults,
                    policy=dict(mode="fault", why=faults, cfg=None, freeze=True, cutover=False) if faults else {"mode": "legacy"},
                    unadopted_key=False, first_use=False, initializing=False, recovery=False, writable=False,
                    rows=rows, track={}, saved={}, view=None, binding=None)
    if not files["config"]["present"]:
        cfg, cfg_error = None, "config: the file is absent"
    else:
        cfg, cfg_error = (None, files["config"]["error"]) if files["config"]["error"] is not None else _guard_config(raw)
    if cfg_error and "config-unread" not in {c for c, _ in faults}:
        faults.append(("config-unread", cfg_error))
    durable = "arm" in marks or "state" in marks
    # A config that does not read names no target, even where the rest of it would parse.
    # Neither does the map of an arm record that is refused.
    pol = policy.read(None if cfg_error and durable else raw, budgets, now, state=state,
                      arm={"guard": None} if "arm" in marks and not _arm(arm) else arm)
    if cfg_error and durable:   # say why, not what the missing config looked like
        key = raw.get("spend_guard") if isinstance(raw, dict) else None
        unknown = key is True or isinstance(key, policy._Twice) or files["config"]["present"] and not isinstance(raw, dict)
        pol["why"] = [(c, cfg_error if c == "burst-config" else text) for c, text in pol["why"]
                      if c != "key-missing" or not unknown]
    recorded = policy._record(arm.get("guard", {}).get("map")) if _arm(arm) and "guard" in arm else None
    if durable and recorded is None:
        if "map-unread" not in {c for c, _ in pol["why"]}:
            pol["why"].append(("map-unread", "a durable guard mark has no readable recorded map"))
        pol.update(mode="fault", freeze=True, cutover=False)
    if not files["state"]["present"]:
        state = {}
    good = files["state"]["error"] is None and not _duplicates(state) and valid_state(state)
    g = state.get("guard", {}) if isinstance(state, dict) else {}
    initialized = "state" in marks
    view = binding = None
    if initialized and good:
        good = valid_guard(g, cfg is not None) and "guard_stops" in state
        good = good and (bool(state.get("where")) or state.get("where") == {} and g["last_cfg"]["vms"] == [])
        good = good and all(policy._where(w) for w in state["guard_stops"])
        if good:
            cached, cache_error = _last_config(g["last_cfg"])
            try:
                view, binding = burst_guard.load(state, (cfg or cached or {}).get("vms", []))
                if cached is not None:
                    view["guard"]["last_cfg"] = cached   # keep raw state and files unchanged as evidence
            except (ValueError, RecursionError) as exc:
                good = False
                faults.append(("state-unread", str(exc)))
        if good and cache_error:
            faults.append(("last-cfg-unread", "%s; the next save replaces it" % cache_error))
    ledger_known = isinstance(rows, list) and all(isinstance(r, dict) and not _duplicates(r)
                                                and all(rule.number(r.get(k)) and r[k] >= 0 for k in ("at", "usd")) for r in rows)
    pending = state.get("uncommitted") if isinstance(state, dict) else None
    prior = not ledger_known or any("where" in r for r in rows) or (
        isinstance(pending, list) and any(isinstance(r, dict) and "where" in r for r in pending))
    clean = not faults and good and not prior
    first = clean and marks == ["config"]
    init = bool(initializing and clean and recorded is not None and not initialized and not pol["why"]
                and not any(a["faults"] for a in pol["accounts"].values()))
    lost = durable and not initialized and not init
    if (not good or lost) and "state-unread" not in {c for c, _ in faults}:
        faults.append(("state-unread", files["state"]["error"] or "guarded state lost or unusable; attended recovery required"))
    if not ledger_known:
        faults.append(("ledger-unread", "prior guarded activity cannot be ruled out"))
    track, saved = (None, None) if first and preview or init else (
        tuple({} if g.get(k) is None else g[k] for k in ("track", "saved")) if isinstance(g, dict) else ({}, {}))
    if initialized and good:   # elsewhere there is no saved record to judge, and the fault that says so stands alone
        if not burst_window.readable(track):
            faults.append(("track-unread", "the saved track does not read; attended recovery required"))
        for a in policy.ALIASES:
            if not isinstance(saved, dict) or not burst_limits.readable(saved.get(a)):
                faults.append(("saved-unread", "%s: its saved entry does not read" % a))
    # Only structural failures veto every move. Local saved faults still reach evaluate(), which drains that account.
    codes = {c for c, _ in faults}
    whole = initialized and good and recorded is not None
    fatal = bool(codes & {"arm-unread", "state-unread"}) or "config-unread" in codes and not whole
    unadopted = marks == ["config"] and isinstance(raw, dict) and raw.get("spend_guard") is True and not fatal
    return dict(files=files, marks=marks, mode="fault" if fatal else "unadopted" if unadopted else "guarded",
                cfg=cfg, cfg_error=cfg_error, arm=arm, state=state, budgets=budgets, stateless=False, faults=faults, policy=pol,
                unadopted_key=unadopted, first_use=first, initializing=init, recovery=bool(
                    lost or not good or prior and not initialized or durable and recorded is None or bool(codes & {"arm-unread", "track-unread"})),
                writable=not fatal and whole, rows=rows if ledger_known else None, track=track, saved=saved, view=view, binding=binding)
