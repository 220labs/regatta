"""burst_policy — which billing account each CI VM belongs to, and the reviewed figures its credit floors stand on
(docs/spend-guard-s2-redo-2026-12-22.md, S1 and S11). Pure: the two config files, the arm record and the state go in, one
result comes out. Nothing here reads a file, calls a tool or decides a floor; burst_decode calls it for the live tick.

`burst.json` opts in with `spend_guard: true`, never before the design's S10 (until then the live tick bills, drains and
stops at the ceiling and starts nothing, and `burst plan` and `status` refuse the file); `ci-budgets.json` then holds, beside the hosted `accounts`:
  gcp.accounts.A, .B      billing_account_id, budget_id, projects [id], retired_projects [id] (optional: still charged,
                          no VM eligible), credit_usd, observed_at, expires_at (the earliest included expiry; null only
                          beside a zero credit), unresolved_usd, postings [{id, at, usd}], yard_usd_per_hour,
                          other_usd_per_hour, idle_usd_per_hour (the CI costs that go on with every VM down: a part
                          of `other`), vcpu_cap (a whole number, 0 or more: the vCPUs its whole reviewed roster may
                          hold, sleeping VMs counted)
  gcp.yard                ["project/zone/instance"]: never a CI VM, whatever name the burst config gives it
  gcp.roster              {"project/zone/instance": {machine_type, usd_per_hour}}: the reviewed CI VMs, each at its
                          upper hourly rate, address included
  gcp.rates               {observed_at, review_by}: when those rates were reviewed, and until when they stand
  gcp.warn_month_usd      and the same key in an account: the month's spending past which the desk shows a warning, never
                          a limit. Optional; over 0 where given, and one that does not read is a fault, as any key's
  gcp.freeze_starts, gcp.cutover    true or false (false)
All are required bar the two flags, `retired_projects` and `warn_month_usd`: a missing amount or cap is a fault, never a zero or a default.

read() answers {"mode": "legacy"} where no file carries a guard marker, else `guarded`, or `fault` where the policy or
the map is not whole. The two kinds of fault stay apart:
  why                     (code, private detail): the map, the policy or its approval. No account may start a VM.
  accounts[X]["faults"]   a figure or a VM of X whose identity stands. X alone drains. Under `account-moved` the figures
                          may be the other account's, so what is wrong with them is in `why`.
A VM is named to a caller only on the map `burst arm` recorded (`arm["guard"]["map"]`):
  vms      {name: account}   the policy and the record give it the same account, `account-moved` or not
  drain    {name: account}   the policy no longer maps it, or maps it elsewhere; the record names it
  unnamed  [name]            no record names it, or the yard list is lost, in part or whole (an entry, its key or `gcp`
                             mistyped, the list in another object, a `gcp` or a file that is there and does not read),
                             and any VM may be the yard's: counted, never a target. A drain already under way on it is
                             kept, not dropped
  yard     [name]            a yard VM in the burst config: never a target. Beside a `gcp.yard` that reads, a list under
                             a `yard` key elsewhere is a fault and is read with it
All four are empty where the burst config does not read (`cfg` is None): unknown, not none.
`map` is what the policy says now, for `burst arm` to record once a person has verified it. It holds the accounts,
their projects, the yard and each configured VM's machine type. Rates, amounts, caps and a reviewed VM no burst config
lists are outside it: a change there needs no new record."""
import collections
import json
import re

import burst as rule

ALIASES = ("A", "B")        # the design's two accounts
REGION_CAP = 24             # vCPUs in one project's region, whichever account pays (the design's R1)
REVIEW_S = 7 * 86400        # a credit reading older than this is overdue
FAR_S = 5 * 366 * 86400     # no credit or rate stands longer: an end past this is a slip (milliseconds)
BILLING = re.compile(r"[A-F0-9]{6}-[A-F0-9]{6}-[A-F0-9]{6}")
BUDGET = re.compile(r"[A-Za-z0-9._-]+")
GCP = {"accounts", "yard", "roster", "rates", "freeze_starts", "cutover"}
AMOUNTS = ("credit_usd", "unresolved_usd", "yard_usd_per_hour", "other_usd_per_hour", "idle_usd_per_hour")
ACCOUNT = set(AMOUNTS) | {"billing_account_id", "budget_id", "projects", "retired_projects", "observed_at",
                          "expires_at", "postings", "vcpu_cap"}
UNREAD = {"account-identity", "project-twice", "yard-unread", "roster-unread", "burst-config"}   # no map to compare
OUTSIDE = {"vm-unmapped", "yard-overlap"}   # a configured VM the map does not hold, or a roster with the yard's
WARN = "warn_month_usd"
GCP, ACCOUNT = GCP | {WARN}, ACCOUNT | {WARN}


class _Twice:
    """What a key given twice stands for: no validator takes it, and a list it hid can still be found in `held`."""
    def __init__(self, *held):
        self.held = held

    def __repr__(self):
        return "a key given twice"


YARD = {"yard", "yards"}    # the list's key, or its likeliest slip
HOSTED = {"month_minutes", "month_credits"}   # a hosted account's own object, whatever its name


def load(text):
    """The JSON of TEXT with a key given twice read as a _Twice. json.loads keeps the last one and says nothing, so an
    account or a VM entered twice would read as reviewed once. Raises as json.loads does."""
    def pairs(items):
        out = {}
        for k, v in items:
            out[k] = _Twice(out[k], v) if k in out else v
        return out
    return json.loads(text, object_pairs_hook=pairs)


def markers(burst_obj, arm=None, state=None):
    """Where the guard left a mark: any one keeps burst off its legacy admission. `spend_guard: false` is none."""
    out = []
    if isinstance(burst_obj, dict) and burst_obj.get("spend_guard", False) is not False:
        out.append("config")
    return out + (["arm"] if isinstance(arm, dict) and "guard" in arm else []) + (
        ["state"] if isinstance(state, dict) and {"guard", "guard_stops", "where"} & set(state) else [])


def _fits(pattern, x):
    return isinstance(x, str) and pattern.fullmatch(x) is not None


def _usd(x):
    return float(x) if rule.number(x) and x >= 0 else None


def _where(x):
    """(project, zone, instance) of a "project/zone/instance", else None."""
    parts = x.split("/") if isinstance(x, str) else ()
    ok = len(parts) == 3 and all(p.fullmatch(s) for p, s in zip((rule.PROJECT, rule.ZONE, rule.INSTANCE), parts))
    return tuple(parts) if ok else None


def _copies(x):
    """[X], or each value a key given twice stands for."""
    return [v for h in x.held for v in _copies(h)] if isinstance(x, _Twice) else [x]


def _entries(x):
    """The yard entries of a list that is an object: one a key."""
    return [{k: v} for k, v in x.items()] if x and isinstance(x, dict) else [x]


def _pairs(x, notes=True):
    """Every (key, value) of X and of what it holds, at any depth, each copy of a key given twice too; without NOTES,
    nothing under a `_` key."""
    out, work = [], [x]
    while work:
        x = work.pop()
        x = {k: v for k, v in x.items() if k != "_"} if isinstance(x, dict) and not notes else x
        out += x.items() if isinstance(x, dict) else ()
        work += (x.values() if isinstance(x, dict) else x if isinstance(x, list) else x.held if isinstance(x, _Twice)
                 else ())
    return out


def _torn(entries, vms):
    """(the project/zone/instance of each VM that ENTRIES, yard entries that do not read, name: by the whole path where it
    reads, else by instance name within any known project or zone in the path; whether what one meant is lost).
    An entry loses nothing only where it names something and all else in it can name no VM: a number, true, null,
    a field's plain word, a machine type of a known size. A list inside an entry is entries of its own."""
    instances = {v["instance"] for v in vms}
    words = instances | {"projects", "zones", "instances"} | {v[k] for v in vms for k in ("project", "zone")}
    called = {str(v[k]).lower() for v in vms for k in ("name", "alias", "ops_alias") if v.get(k)}
    named, lost, work = set(), False, list(entries)
    while work:
        todo, whole = [(work.pop(), False)], False
        while todo:
            x, key = todo.pop()
            if isinstance(x, list) and x:
                work, whole = work + x, True
            elif isinstance(x, dict):
                todo += [(k, True) for k in x] + [(v, False) for v in x.values()]
            elif isinstance(x, _Twice):   # it hid what the first one said
                lost = True
                todo += [(v, key) for v in x.held]   # retain every intact identity despite the malformed holder
            elif isinstance(x, str):
                t = x.strip().lower()
                parts = t.split("/")
                if _where(t):
                    named, whole = named | {t}, True
                elif parts[-1] in instances and words >= set(parts):
                    scopes = {k: set(parts[:-1]) & {v[k] for v in vms} for k in ("project", "zone")}
                    matches = {rule.where(v) for v in vms if v["instance"] in parts
                               and all(not choices or v[k] in choices for k, choices in scopes.items())}
                    named, whole = named | matches, whole or bool(matches)
                    lost = lost or not matches
                elif key:
                    lost = lost or t in called or not re.fullmatch("[a-z_]+|[0-9]+", t)
                else:
                    lost = lost or t in called or not (_fits(rule.NAME, t) and rule.parse_machine_type(t)[1])
        lost = lost or not whole
    return named, lost


def _record(m):
    """The map `burst arm` recorded, or None where any part of it does not read."""
    if not isinstance(m, dict) or set(m) != {"accounts", "projects", "retired", "vms", "yard"}:
        return None
    if not all(isinstance(m[k], dict) for k in ("accounts", "projects", "vms")) or not all(
            isinstance(m[k], list) and all(isinstance(x, str) for x in m[k]) for k in ("retired", "yard")):
        return None
    ok = (set(m["accounts"]) == set(ALIASES)
          and all(isinstance(x, list) and len(x) == 2 and _fits(BILLING, x[0]) and _fits(BUDGET, x[1])
                  for x in m["accounts"].values())
          and all(_fits(rule.PROJECT, p) and a in ALIASES for p, a in m["projects"].items())
          and all(_where(w) for w in m["yard"])
          and all(_where(w) and _where(w)[0] in m["projects"] and w not in m["yard"] and isinstance(t, str)
                  for w, t in m["vms"].items()))
    return m if ok else None


def _projects(accounts, why):
    """({project: account}, retired, {account: [billing, budget]}) of the accounts whose billing account, budget and
    `projects` list read, and {project: [account]} as listed. A project two accounts claim is neither's, though one entry
    reads no further; a project's name that does not read leaves that project alone unmapped."""
    claims, ids, gone = collections.defaultdict(list), {}, set()
    for alias, raw in accounts.items():
        raw = raw if isinstance(raw, dict) else {}
        lists = [raw.get("projects"), raw.get("retired_projects", [])]
        named = [p for x in lists if isinstance(x, list) for p in x if isinstance(p, str)]
        for p in named:
            claims[p].append(alias)
        pair = [raw.get("billing_account_id"), raw.get("budget_id")]
        gone |= {p for p in lists[1] if isinstance(p, str)} if isinstance(lists[1], list) else set()
        stands = alias in ALIASES and _fits(BILLING, pair[0]) and _fits(BUDGET, pair[1]) and isinstance(lists[0], list)
        if stands:
            ids[alias] = pair
        if not stands or not all(isinstance(x, list) and all(_fits(rule.PROJECT, p) for p in x) for x in lists):
            why.append(("account-identity", "gcp.accounts.%s: its billing account, budget or projects do not read" % alias))
    for alias in sorted(set(ALIASES) - set(accounts)):
        why.append(("account-identity", "gcp.accounts.%s: missing" % alias))
    if len(ids) == 2 and any(x == y for x, y in zip(*ids.values())):
        why.append(("account-identity", "gcp.accounts: A and B name one billing account or one budget"))
        ids = {}
    for p, by in sorted(claims.items()):
        if len(by) > 1:
            why.append(("project-twice", "project %s is listed %d times (%s)" % (p, len(by), ", ".join(sorted(by)))))
    owner = {p: by[0] for p, by in claims.items() if len(set(by)) == 1 and by[0] in ids}
    return owner, gone & set(owner), ids, claims


def _account(raw, now):
    """One account's reviewed figures, None for each that does not read, and `faults`, which drain it alone."""
    raw = raw if isinstance(raw, dict) else {}
    out, faults = {k: _usd(raw.get(k)) for k in AMOUNTS}, []
    faults += [("amount", "%s: a number, 0 or more" % k) for k in AMOUNTS if out[k] is None]
    faults += [("account-key", "unknown key %s" % k) for k in sorted(set(raw) - ACCOUNT)]
    if None not in (out["idle_usd_per_hour"], out["other_usd_per_hour"]) and (
            out["idle_usd_per_hour"] > out["other_usd_per_hour"]):
        faults.append(("amount", "idle_usd_per_hour is a part of other_usd_per_hour, never more"))
    cap = raw.get("vcpu_cap")
    out["vcpu_cap"] = cap = cap if isinstance(cap, int) and rule.number(cap) and cap >= 0 else None
    if cap is None:
        faults.append(("vcpu-cap", "vcpu_cap: a whole number, 0 or more"))
    out["observed_at"] = at = rule.stamp(raw.get("observed_at"))
    ends = rule.stamp(raw.get("expires_at"))
    out["expires_at"] = ends = None if ends is not None and ends > now + FAR_S else ends
    if at is None or at > now:
        faults.append(("credit-unread", "observed_at: missing, unread or in the future"))
    elif now - at > REVIEW_S:
        faults.append(("credit-overdue", "the credit was last read over seven days ago"))
    if ends is None and not (out["credit_usd"] == 0 and "expires_at" in raw and raw["expires_at"] is None):
        faults.append(("expiry-unread", "expires_at: missing, unread or over five years ahead"))
    elif ends is not None and ends <= now:
        faults.append(("credit-expired", "the earliest included credit has expired"))
    out[WARN] = _usd(raw.get(WARN)) or None
    if WARN in raw and out[WARN] is None:
        faults.append(("warn-amount", "%s: a number over 0" % WARN))
    rows, posted = raw.get("postings"), {}
    for r in rows if isinstance(rows, list) else ():
        t = rule.stamp(r.get("at")) if isinstance(r, dict) and set(r) == {"id", "at", "usd"} else None
        if t is None or t > now or not _fits(BUDGET, r["id"]) or r["id"] in posted or _usd(r["usd"]) is None:
            rows = None
            break
        posted[r["id"]] = {"id": r["id"], "at": t, "usd": _usd(r["usd"])}
    if not isinstance(rows, list):
        posted = None
        faults.append(("postings", "postings: a list of {id, at, usd}, each id a plain word given once, none in the future"))
    return dict(out, postings=None if posted is None else list(posted.values()), roster={}, vcpus=0, faults=faults)


def _roster(raw, owner, retired, yard, rec, accounts, why):
    """Put each reviewed VM under its account; returns {where: machine_type}, None for a type that does not read. A bad
    shape or rate is its account's, but a project the record gives the other account charges neither."""
    placed, regions = {}, collections.Counter()
    if not isinstance(raw, dict) or not raw:
        why.append(("roster-unread", "gcp.roster: an object of the reviewed CI VMs"))
        raw = {}
    for w, e in sorted(raw.items()):
        at = _where(w)
        alias = owner.get(at[0]) if at and at[0] not in retired else None
        if w in yard:
            why.append(("yard-overlap", "gcp.roster lists the yard's %s" % w))
        elif alias is None:
            why.append(("roster-unmapped", "gcp.roster: %s has no account" % w))
        else:
            e = e if isinstance(e, dict) and set(e) == {"machine_type", "usd_per_hour"} else {}
            shape = e.get("machine_type") if _fits(rule.NAME, e.get("machine_type")) else None
            placed[w] = shape if rule.parse_machine_type(shape)[1] else None
            if rec and rec["projects"].get(at[0], alias) != alias:
                continue
            cpus, usd = rule.parse_machine_type(shape)[1], _usd(e.get("usd_per_hour"))
            if not cpus or not usd:
                accounts[alias]["faults"].append(("roster-entry", "%s: a machine_type of a known size and a rate over 0" % w))
            accounts[alias]["roster"][w] = {"machine_type": shape, "vcpus": cpus or None, "usd_per_hour": usd or None}
            accounts[alias]["vcpus"] += cpus or 0
            regions[(alias, at[0], rule.region_of(at[1]))] += cpus or 0
    for alias, a in accounts.items():
        if a["vcpu_cap"] is not None and a["vcpus"] > a["vcpu_cap"]:   # a moved account's cap may be the other one's
            (why if a["billing_account_id"] is None else a["faults"]).append(
                ("capacity", "gcp.accounts.%s: %d vCPUs reviewed, %d allowed" % (alias, a["vcpus"], a["vcpu_cap"])))
    for (alias, project, region), n in sorted(regions.items()):
        if n > REGION_CAP:
            accounts[alias]["faults"].append(("capacity", "%d vCPUs in %s %s, %d allowed" % (n, project, region, REGION_CAP)))
    return placed


def _place(vms, owner, placed, yard, rec, accounts, out, why):
    """Name each configured VM's account where the policy and the record agree, and judge its shape there."""
    for vm in vms:
        n, w = vm["name"], rule.where(vm)
        if w in yard:
            why.append(("yard-overlap", "the burst config lists the yard's %s as %s" % (w, n)))
            out["yard"].append(n)
            continue
        cur = owner[vm["project"]] if w in placed else None
        old = rec["projects"][vm["project"]] if rec and w in rec["vms"] else None
        if cur is None:
            why.append(("vm-unmapped", "%s (%s): no account's reviewed VM" % (n, w)))
        if old is None:
            out["unnamed"].append(n)
        else:
            out["vms" if cur == old else "drain"][n] = old
        if cur is None or w not in accounts[cur]["roster"]:
            continue
        if not vm["spot"]:
            accounts[cur]["faults"].append(("not-spot", "%s: not a Spot VM" % n))
        if placed[w] and vm.get("machine_type") != placed[w]:
            accounts[cur]["faults"].append(("shape", "%s: the burst config's machine_type is not the reviewed one" % n))


def _compare(now_map, claims, rec, recorded, why):
    """True where the policy's map is the recorded one, which has no expiry, and holds every configured VM. What an
    account spent stays its own: a new record alone moves neither a project nor the billing account."""
    if rec is None:
        why.append(("map-unread", "the recorded map does not read") if recorded else
                   ("map-unverified", "no map is recorded yet"))
        return False
    ids = now_map["accounts"]
    for a in sorted(ids):
        if ids[a][0] != rec["accounts"][a][0]:
            why.append(("account-moved", "gcp.accounts.%s names another billing account than the recorded one" % a))
    for p, a in sorted(rec["projects"].items()):
        known = set(ALIASES) & set(claims.get(p, ()))   # a mistyped account's name is no move
        if a not in known and (a in ids or known):
            why.append(("project-moved", "project %s was %s's: list it there, retired if it is gone" % (p, a)))
    # A type that does not read is its account's fault already, never a changed map.
    seen = dict(now_map, vms={w: t or rec["vms"].get(w) for w, t in now_map["vms"].items()})
    if seen != rec and not UNREAD & {code for code, _ in why}:
        why.append(("map-changed", "the roster or the map is not the one recorded"))
    return seen == rec and not (UNREAD | OUTSIDE) & {code for code, _ in why}


def read(burst_obj, budgets_obj, now, arm=None, state=None):
    """The guard's policy as the module's text describes. An absent file is None; a ci-budgets.json that does not parse
    is its text. Read ci-budgets.json with load(), and look for the mark in burst.json with it too; with none, judge
    that file from json.loads as main."""
    marks = markers(burst_obj, arm, state)
    if not marks:
        return {"mode": "legacy"}
    why, cfg = [], None
    raw = burst_obj if isinstance(burst_obj, dict) else {}
    if raw.get("spend_guard") is not True:
        why.append(("key-missing", "spend_guard is not true, and the guard's mark is in the %s" % " and ".join(marks)))
    cfg, err = rule.config({k: v for k, v in raw.items() if k != "spend_guard"})
    if err or not cfg["runner_labels"]:
        why.append(("burst-config", err or "runner_labels: needed for the SSH drains"))
    gcp = budgets_obj.get("gcp") if isinstance(budgets_obj, dict) else None
    unread = False
    if not isinstance(gcp, dict):
        unread = "gcp" in budgets_obj if isinstance(budgets_obj, dict) else budgets_obj is not None
        why.append(("policy-absent", "ci-budgets.json%s" % (
            " or its gcp is there and does not read" if unread else " holds no gcp object")))
        gcp = {}
    for k in sorted(set(gcp) - GCP):
        why.append(("policy-key", "gcp: unknown key %s" % k))
    for k in ("freeze_starts", "cutover"):
        if not isinstance(gcp.get(k, False), bool):
            why.append(("policy-flag", "gcp.%s: true or false" % k))
    warn = _usd(gcp.get(WARN)) or None
    if WARN in gcp and warn is None:
        why.append(("policy-flag", "gcp.%s: a number over 0" % WARN))
    guard = arm.get("guard") if isinstance(arm, dict) else None
    guard = guard if isinstance(guard, dict) else {}
    rec = _record(guard.get("map"))
    listed = gcp.get("yard") if isinstance(gcp.get("yard"), list) else []
    named = sorted({w for w in listed if _where(w)})
    if not listed or len(named) != len(listed):
        why.append(("yard-unread", "gcp.yard: a list of project/zone/instance, each once"))
    vms = cfg["vms"] if cfg else []
    yard = set(named) | set(rec["yard"] if rec else ())   # a yard VM the policy forgot is still the yard's
    torn = [w for w in listed if not _where(w)]
    if not listed and "yard" in gcp:
        torn = _entries(gcp["yard"])
    raws = gcp.get("accounts") if isinstance(gcp.get("accounts"), dict) else {}
    # The list may stand under a mistyped key (its own, or gcp's), in another object, or in a policy that does not read.
    # `_` is the file's own comment, no sign of one, but for a `yard`, `yards` or `gcp` key inside it where gcp.yard is
    # missing: that one may be the list.
    top = budgets_obj if isinstance(budgets_obj, dict) else {}
    copies = [r for r in _copies(gcp.get("accounts")) if isinstance(r, dict)]
    odd = (set(top) - {"_", "accounts", "reserve", "gcp"}) | (set(gcp) - GCP) | {
        k for r in copies for k in set(r) - set(ALIASES)} | {
        k for r in copies for x in r.values() for a in _copies(x) if isinstance(a, dict) for k in set(a) - ACCOUNT} | (
        (YARD | {"gcp"}) & {k for k, _ in _pairs(list(top.values()))})
    if "yard" in gcp:   # a second list elsewhere: whatever it names is the yard's too
        spare = [x for k, v in _pairs([{k: v for k, v in top.items() if k != "gcp"},
                                       {k: v for k, v in gcp.items() if k != "yard"}], notes=False) if k in YARD
                 for x in _copies(v) if isinstance(x, (str, list)) or isinstance(x, dict) and not HOSTED & set(x)]
        if spare:
            why.append(("yard-unread", "ci-budgets.json holds another yard list outside gcp.yard"))
        torn += [e for v in spare if v for e in _entries(v)]
    meant, lost = _torn(torn, vms)
    lost = lost or unread or ("yard" not in gcp and bool(odd))
    yard |= meant & {rule.where(v) for v in vms}   # and so is one an entry that does not read may mean
    owner, retired, ids, claims = _projects(raws, why)
    pairs = {a: x for a, x in ids.items() if not rec or x[0] == rec["accounts"][a][0]}   # a moved one is no one's yet
    accounts = {a: dict(_account(raws.get(a), now), billing_account_id=pairs.get(a, [None])[0],
                        budget_id=pairs.get(a, [None])[-1]) for a in ALIASES}
    for a in sorted(set(ids) - set(pairs)):   # its figures may be the other account's: neither drains on them
        why += [(code, "gcp.accounts.%s, moved: %s" % (a, text)) for code, text in accounts[a]["faults"]]
        accounts[a]["faults"] = []
    rates = gcp.get("rates") if isinstance(gcp.get("rates"), dict) else {}
    at, by = rule.stamp(rates.get("observed_at")), rule.stamp(rates.get("review_by"))
    for k in sorted(set(rates) - {"observed_at", "review_by"}):
        why.append(("policy-key", "gcp.rates: unknown key %s" % k))
    if at is None or by is None or not at <= now or not at < by <= now + FAR_S:
        at = by = None
        for a in accounts.values():
            a["faults"].append(("rates-undated", "gcp.rates: observed_at, not in the future, and a later review_by within five years"))
    placed = _roster(gcp.get("roster"), owner, retired, yard, rec, accounts, why)
    out = {"vms": {}, "drain": {}, "unnamed": [], "yard": []}
    _place(vms, owner, placed, yard, None if lost else rec, accounts, out, why)   # lost: any VM may be the yard's
    now_map = {"accounts": ids, "projects": owner, "retired": sorted(retired), "yard": named,
               "vms": {rule.where(v): placed[rule.where(v)] for v in vms if rule.where(v) in placed}}
    same = _compare(now_map, claims, rec, marks != ["config"], why)
    asked, given = gcp.get("cutover") is True, guard.get("cutover") is True
    if asked != given:
        why.append(("cutover-unauthorized", "gcp.cutover and the arm record's cutover differ: the ceiling is enforced"))
    # The arm's word holds for the map it was given with, and only while the key opts in.
    cutover = asked and given and same and raw.get("spend_guard") is True
    # Attribution alone, never a target: the record wins, since a moved project's spending stays where it was made.
    return dict(out, mode="fault" if why else "guarded", why=why, cfg=cfg, accounts=accounts, map=now_map,
                projects=dict(owner, **(rec["projects"] if rec else {})), rates={"observed_at": at, "review_by": by},
                recorded_yard=rec["yard"] if rec else [], warn_month_usd=warn,
                freeze=bool(why) or gcp.get("freeze_starts") is True, cutover=cutover)
