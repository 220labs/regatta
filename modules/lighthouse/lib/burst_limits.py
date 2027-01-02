"""burst_limits — what each billing account may still spend on CI, and whether it may start a VM, must hold, drain or
stop (docs/spend-guard-s2-redo-2026-12-22.md, S3). Pure: burst_policy.read()'s result, burst_window's track, the ledger's
rows, the VMs' describes and dated Spot prices go in; nothing is read, sent or written. Guard hands one result to
burst.judge() (S4); no live caller does yet.

evaluate() per account, USD:
  H  peak_burn_usd_per_hour   every reviewed VM at its upper rate, the yard, the rest. For one the burst config lists a
                              live price above it wins, until a newer one reads
  P  continuing_usd           168 h of `idle` and 672 h of the yard, past the 48 h that H holds already
  F  remaining_usd            the effective credit less unresolved costs, what the window since the reading holds or
                              cannot prove, and the yard's and other hourly costs since. `other` holds the disks, `idle`
                              is a part of it: neither is taken again
  D, T  drain_usd, stop_usd   P + 48 H and P + 24 H. At or under D the account drains, at or under T it stops, within a
                              minute of peak burn over D it holds. usable_usd is F - D, 0 while it holds
`state` is run, drain or stop, `hold` true wherever no VM may start or be called back, `why` [(code, private detail)] and
`reasons` its codes, the only part to publish. A drain or stop is kept until an evaluation finds nothing wrong.

`saved` is the caller's to keep, {account: {basis, late, floors, last, peak, since, state}}, None at adoption alone. `basis` is
the credit reading F counts from. A newer one takes the lesser of the reviewed credit and the old estimate rolled to its
time plus the postings since, each id once, and only once every VM is settled past it; until then it waits in `late`, a
list, oldest first, and the lowest of them all counts. A higher figure under the same `observed_at` releases nothing, nor
does a smaller `unresolved_usd`, and a raised hourly rate is charged from the kept reading on, as it carries no date of its
own. A lowered one counts from the evaluation that first has it with a newer reading, the old rate up to then. first() of the
reviewed account, saved as the basis by the attended reconciliation, is the one way back from each.
A posting forgotten at a reading counts where it is listed under that reading's date before the next is entered, but at the
first reading after adoption or a reconciliation only another reconciliation counts it. `since` holds when each clock began,
a VM's under "code where"; "price-drift where type" holds the last dear price of an hour of that machine type, and "yard
where" when the VM joined the recorded yard, "reviewed where" when the burst config first listed it with a reviewed rate. "read" is when nothing of the balance's
evidence was last missing but what no account owns, and `peak` the highest burn since F was last whole.
An entry that does not read, or is not there, drains and comes back as it was.
An account whose own figures cannot be trusted (its billing account moved, or no recorded map reads) is judged on its
last good basis and floors, and none of them is replaced. Where the window gives no amount, F is the last one less
peak burn since, or where that is lower a reading less the runtime last known since it, or since an older one kept, and
every VM at peak from then on. Where only a VM or a row that no account owns keeps the amount back, both accounts hold and
that alone never drains them: F goes on falling, and the floors still act.

AWAY, {where: vm}, holds the machines the config let go of and nothing has settled (burst_bill's `away`), and JUDGED the
config judged: burst.json's without the yard's machines, or the last good one, whose VMs count where it does not read. Each is counted once, by its `where`: in what is up, its
vCPUs, its region and the burn, and in its account's floors while it is up and no roster holds it. None is a target, joins
an account or adds a disk. One with no shape or no rate that reads bounds nothing, and holds both accounts.

Observations are {where: {at, failed, status, machine_type, spot}}: `at` when the last describe that answered was asked,
None for none yet, `failed` true once a later one did not answer. `net` is None with no notice intake, which neither
holds nor drains; else {account: {at, usd, tripped, rejected, pull_failed}}, `at` the notice's publication."""
import datetime as dt
import math

import burst as rule
import burst_policy
import burst_window

RUN, HOLD, DRAIN, STOP = range(4)
STATES = {"run": RUN, "drain": DRAIN, "stop": STOP}
DAY = 86400
SEEN_S = 90          # s: an older describe holds
LOST_S = 900         # s of evidence missing, past which the account drains
UNOWNED = {"vm-unmapped", "row-unmapped", "row-nameless"}   # the window's word for what no account owns: a hold, no drain
PRICE_S = 3 * 3600   # s: a live price older than the catalogue's refresh is no reading of now
COVER_S = DAY        # s a budget notice covers from its publication
SKEW_S = 300         # s a notice's publication may lie ahead of this host's clock
SPARE_S = 2 * DAY    # a grant must outlast the next review by this
CREDIT = {"amount", "account-key", "credit-unread", "credit-overdue", "credit-expired", "expiry-unread", "postings"}


def _hours(a, b):
    return max(0.0, b - a) / 3600.0


def _allow(a):
    return a["yard_usd_per_hour"] + a["other_usd_per_hour"]


def first(a):
    """The basis of the reviewed account A as it stands: at adoption, and what an attended reconciliation saves.
    `posted_usd` is what a waiting reading's postings explained of its stretch when the figures last read, `run_usd` the
    runtime from the reading to `run_at`, when the window last gave it, `risen_usd` what of its unpaid costs nothing had
    explained as it was rolled: a posting a waiting reading lists may yet. `was_usd_per_hour` is the dearer hourly rate in
    force until `was_until`, entered lower since."""
    return {"observed_at": a["observed_at"], "credit_usd": a["credit_usd"], "unresolved_usd": a["unresolved_usd"],
            "expires_at": a["expires_at"], "usd_per_hour": _allow(a), "was_usd_per_hour": 0, "was_until": a["observed_at"], "posted_usd": 0, "risen_usd": 0, "run_usd": 0,
            "run_at": a["observed_at"], "since": a["observed_at"],
            "postings": sorted(p["id"] for p in a["postings"] if p["at"] <= a["observed_at"])}


def _posted(old, a, since, until):
    return math.fsum(p["usd"] for p in a["postings"] if since < p["at"] <= until and p["id"] not in old["postings"])


def _merged(old, new, credit, since):
    return dict(new, credit_usd=min(new["credit_usd"], credit), since=since,
                postings=sorted({*old["postings"], *new["postings"]}),
                unresolved_usd=max(new["unresolved_usd"], old["unresolved_usd"]))


def _again(old, a):
    """OLD with the account's figures under the same `observed_at`: only a posting listed late, dated in the stretch OLD
    was rolled over, adds to it."""
    got = _merged(old, first(a), old["credit_usd"] + _posted(old, a, old["since"], old["observed_at"]), old["since"])
    return dict(got, usd_per_hour=max(old["usd_per_hour"], got["usd_per_hour"]), run_usd=old["run_usd"], run_at=old["run_at"],
                risen_usd=old["risen_usd"], was_usd_per_hour=old["was_usd_per_hour"], was_until=old["was_until"])


def _lowered(old, new, now):
    """NEW with what the hourly rate was before it: OLD's until NOW where NEW's is lower, as nothing dates the change."""
    was = max(old["usd_per_hour"], old["was_usd_per_hour"] if old["was_until"] > new["observed_at"] else 0)
    return dict(new, was_usd_per_hour=was, was_until=now if old["usd_per_hour"] > new["usd_per_hour"] else old["was_until"])


def _hourly(b, rate, until):
    """The yard's and the other hourly costs from the reading B to UNTIL, at RATE or at what they were before."""
    return (rate * _hours(b["observed_at"], until)
            + max(0.0, b["was_usd_per_hour"] - rate) * _hours(b["observed_at"], min(until, b["was_until"])))


def _spent(old, new, run):
    """What the guard charges from OLD to NEW, RUN the runtime between."""
    return run + _hourly(old, max(old["usd_per_hour"], new["usd_per_hour"]), new["observed_at"])


def _rolled(old, new, a, got):
    """OLD at the later reading NEW, GOT the window between the two."""
    since, until = old["observed_at"], new["observed_at"]
    spent = _spent(old, new, got["usd"] + got["uncovered_usd"])
    # The part of `spent` not posted yet, which F takes off as unresolved. More than `spent` is a cost from before.
    rise = max(0.0, new["unresolved_usd"] - old["unresolved_usd"])
    grown, posted = min(spent, rise), _posted(old, a, since, until)
    new = dict(new, risen_usd=max(0.0, old["risen_usd"] + rise - grown - posted))   # a posting after NEW may yet cover it
    if old["run_at"] > new["run_at"]:   # NEW came while the window gave no amount: what is known since OLD, less this stretch
        new = dict(new, run_usd=max(0.0, old["run_usd"] - got["usd"] - got["uncovered_usd"]), run_at=old["run_at"])
    told = {p["id"] for p in a["postings"] if p["at"] <= until}   # one listed while NEW waited is added here, so never again
    return _merged(old, dict(new, postings=[*told.union(new["postings"])]),
                   old["credit_usd"] - spent + grown + posted, since)


def _numbers(d, keys):
    return isinstance(d, dict) and set(d) == set(keys) and all(rule.number(d[k]) for k in keys)


def _reading(b):
    if not isinstance(b, dict) or not isinstance(b.get("postings"), list) or "expires_at" not in b:
        return False
    return (all(isinstance(p, str) for p in b["postings"]) and (b["expires_at"] is None or rule.number(b["expires_at"]))
            and _numbers({k: v for k, v in b.items() if k not in ("postings", "expires_at")},
                         ("observed_at", "since", "credit_usd", "unresolved_usd", "usd_per_hour", "was_usd_per_hour",
                          "was_until", "posted_usd", "risen_usd", "run_usd", "run_at")))


def readable(e):
    """Whether E is one account's entry of the `saved` evaluate() gave."""
    return (isinstance(e, dict) and set(e) == {"basis", "late", "floors", "last", "peak", "since", "state"}
            and (e["basis"] is None or _reading(e["basis"])) and isinstance(e["late"], list) and all(map(_reading, e["late"]))
            and e["state"] in list(STATES)
            and (e["floors"] is None or _numbers(e["floors"], ("hourly", "continuing", "vms")))
            and (e["peak"] is None or _numbers(e["peak"], ("hourly", "vms")))
            and (e["last"] is None or _numbers(e["last"], ("at", "usd")))
            and isinstance(e["since"], dict) and all(map(rule.number, e["since"].values())))


def _bound(rate, entry, shape):
    """The reviewed RATE for a machine that runs as SHAPE: by its vCPUs where only its size differs, None for another kind."""
    if not rate or not shape or shape == entry["machine_type"]:
        return rate
    (fam, size, std), (was, reviewed, was_std) = map(rule.parse_machine_type, (shape, entry["machine_type"]))
    return rate * max(1, size / reviewed) if fam == was and std and was_std and reviewed and size else None


def _machines(policy, seen, requested, prices, now, away=None, judged=None):
    """{where: ...} of every configured VM but the yard's, recorded or listed now (nothing describes those as CI), and of those
    `listed` nowhere now (AWAY, and JUDGED's where burst.json does not read): its account, upper hourly rate and vCPUs (None where
    nothing bounds them), whether it holds capacity, and `found`, [(level, code, detail, missing since)] with the level
    None for evidence that is missing: a hold, then a drain."""
    cfg, by = policy["cfg"] or judged, policy["rates"]["review_by"]
    seen, prices = seen if isinstance(seen, dict) else {}, prices if isinstance(prices, dict) else {}
    prices = {k: v for k, v in prices.items() if v[1] <= now}
    out, known = {}, policy["cfg"] is not None
    for vm, listed in [(vm, known) for vm in ((judged or cfg)["vms"] if cfg else ())] + [(vm, False) for vm in (away or {}).values() if cfg]:
        w, found = rule.where(vm), []
        if w in out or w in policy["recorded_yard"] or listed and vm["name"] in policy["yard"]:
            continue
        x = policy["projects"].get(vm["project"])
        entry = policy["accounts"][x]["roster"].get(w) if x else None
        o = seen.get(w) if isinstance(seen.get(w), dict) else {}
        if entry and not (listed or o.get("machine_type") or vm.get("machine_type")):   # known by its place: as reviewed, not a guess
            vm = dict(vm, machine_type=entry["machine_type"])
        status = rule.CANON.get(o["status"]) if isinstance(o.get("status"), str) else None
        at = o["at"] if rule.number(o.get("at")) and o["at"] <= now else None
        shape, spot = (o.get("machine_type"), o.get("spot")) if status != rule.ABSENT else (None, None)   # gone: neither is left
        read = (at is not None and now - at <= SEEN_S and not o.get("failed") and status is not None
                and (status == rule.ABSENT or rule.parse_machine_type(shape)[1]))
        if not read:
            found.append((None, "vm-unread", "%s: no describe of it answers for now" % w, at))
        if entry and shape and shape != entry["machine_type"]:
            found.append((DRAIN, "shape-drift", "%s runs as %s, reviewed as %s" % (w, shape, entry["machine_type"]), None))
        if spot is False:
            found.append((DRAIN, "not-spot", "%s: not a Spot VM" % w, None))
        # A table-priced VM's price is a dated row alone, of any age: a dear one stands until a newer one reads.
        # fallback_prices and the VM's own usd_per_hour carry no date, and the latter is for its configured type alone.
        reg, table = rule.region_of(vm["zone"]), rule.table_priced(vm, {"machine_type": shape})
        row = prices.get((rule.vm_size_family(vm, {"machine_type": shape})[1], reg))
        row = row if table and reg not in cfg["not_offered"] else None
        own = None if table or shape and shape != vm.get("machine_type") else vm.get("usd_per_hour")
        live = rule.vm_price_micro(dict(vm, usd_per_hour=own), dict(cfg, fallback_prices={}),
                                   {k: usd for k, (usd, _) in prices.items()}, {"machine_type": shape})[1]
        rate = entry["usd_per_hour"] if entry else None
        if live and rate and live > rate + 1e-9:
            found.append((DRAIN, "price-drift", "%s costs %.4f an hour, reviewed at %.4f" % (w, live, rate), None))
        bound = max(live or 0, _bound(rate, entry, shape) or 0) or None
        size, reviewed = (rule.parse_machine_type(t)[1] for t in (shape, entry and entry["machine_type"]))
        least = max(bound or 0, (rate or 0) * (max(1, size / reviewed) if size and reviewed else 1)) or None
        bound = None if spot is False and vm.get("spot", True) else bound   # a reviewed Spot rate bounds no on-demand VM
        if not (listed or shape or vm.get("machine_type") or entry):   # made up from its place alone: a price is of no known size
            bound = least = None
        until = max(by or 0, row[1] + PRICE_S if row else 0)
        if by is not None and now > until:
            found.append((None, "rate-stale", "%s: the reviewed rates have passed their date, and no live price is fresh" % w,
                          until))
        bars = rule.vm_bars(cfg, vm if rule.bars_error(vm.get("bars", {})) is None else {})   # a kept entry's may be damaged
        out[w] = {"account": x, "listed": listed, "found": found, "live": live, "type": shape or vm.get("machine_type"), "at": at, "read": bool(read),
                  "priced": row is not None or not table or reg in cfg["not_offered"],
                  "usd_per_hour": bound, "least_usd_per_hour": least,   # what it costs at least, where nothing bounds it
                  "vcpus": max(rule.parse_machine_type(t)[1] or 0 for t in (shape, vm.get("machine_type"), (entry or {}).get(
                      "machine_type"))) or None, "region": [vm["project"], reg],
                  "up": not (read and status in rule.DOWN) or w in requested,   # an asked start holds its room while down
                  "run_h": (bars["min_up_min"] + bars["drain_tail_min"]) / 60.0, "tail_h": bars["drain_tail_min"] / 60.0}
    return out


def _total(vms, key="usd_per_hour", hours=None):
    """The sum over VMS, None where one has no bound."""
    if any(v[key] is None for v in vms):
        return None
    total = sum if key == "vcpus" else math.fsum
    return total(v[key] * (v[hours] if hours else 1) for v in vms)


def _month(spent, limit, enforced):
    return {"month_spent_usd": spent, "ceiling_usd": limit, "enforced": enforced,
            "exceeded": None if spent is None or limit is None else spent >= limit}


def _floors(x, policy, vms, known):
    """X's {hourly, continuing, vms}, `vms` the machines' part of `hourly`, or None where a figure or a configured VM's reviewed rate is missing: the sum would be
    too small."""
    a, roster = policy["accounts"][x], policy["accounts"][x]["roster"]
    left = [v for w, v in vms.items() if v["account"] == x and not v["listed"] and v["up"] and w not in roster]
    if (not known or policy["cfg"] is None or "amount" in {c for c, _ in a["faults"]}
            or any(e["usd_per_hour"] is None for e in roster.values())
            or any(v["account"] == x and v["listed"] and w not in roster for w, v in vms.items())
            or any(v["usd_per_hour"] is None for v in left)):
        return None
    rates = math.fsum([max(e["usd_per_hour"], (vms.get(w) or {}).get("least_usd_per_hour") or 0) for w, e in roster.items()]
                      + [v["usd_per_hour"] for v in left])
    return {"hourly": rates + _allow(a), "vms": rates, "continuing": 168 * a["idle_usd_per_hour"] + 672 * a["yard_usd_per_hour"]}


def _net(n, now):
    """[(level, code)] of one account's budget notices, N what the intake keeps of them."""
    n = n if isinstance(n, dict) else {}
    paid = rule.number(n.get("usd"))
    out = [(STOP, "net-trip")] if n.get("tripped") or paid and n["usd"] > 0 else []
    out += [(DRAIN, "net-rejected")] if n.get("rejected") else []
    out += [(HOLD, "net-pull")] if n.get("pull_failed") else []
    covered = paid and rule.number(n.get("at")) and -SKEW_S <= now - n["at"] < COVER_S
    return out + ([] if covered else [(DRAIN, "net-uncovered")])


def _balance(x, a, old, usable, ask, why, joined, now):
    """(basis, late) to keep of account X. ASK(x, since, until) is the window's answer."""
    basis, late = old["basis"] and dict(old["basis"]), [dict(b) for b in old["late"]]   # the caller's stay as they are
    for b in [basis] * bool(basis) + late:   # a VM that joined since: nothing kept holds its time before
        b["run_usd"] += joined * _hours(b["observed_at"], b["run_at"])
    new = first(a) if usable else None
    if new is None or basis is None:
        return basis or new, late
    newest = late[-1] if late else basis
    if new["observed_at"] < newest["observed_at"]:
        why.append((DRAIN, "credit-regressed", "%s: a credit reading older than the one kept" % x))
        return basis, late
    if new["observed_at"] > newest["observed_at"]:
        late.append(_merged(newest, _lowered(newest, new, now), new["credit_usd"], newest["observed_at"]))
    elif late:
        late[-1] = _again(newest, a)
    else:
        basis = _again(basis, a)
    while late:   # each in turn, across settled time alone: what is only reserved there may yet prove unspent
        got = ask(x, basis["observed_at"], late[0]["observed_at"])
        if got["why"] or got["settled"] is None or got["settled"] < late[0]["observed_at"]:
            break
        basis = _rolled(basis, late.pop(0), a, got)
    for old, b in zip([basis, *late], late):
        b["posted_usd"] = _posted(old, a, old["observed_at"], b["observed_at"])
    return basis, late


def _rate(readings):
    return max(b["usd_per_hour"] for b in readings)


def _left(x, readings, ask, now, peak):
    """(F or None, its parts, F with the time the window gives no amount for at PEAK, the VMs' hourly rate) from the
    READINGS kept, oldest first, the lowest one's. Each keeps the runtime the window last gave it, counts on at the
    highest hourly rate read since, and owes what rolling it over the later ones would add: a rise in the unpaid costs
    over what the guard charged and the postings explain. With no amount from the window, the runtime charged is the most
    there can have been, and what a stretch holds against that rise the least."""
    parts, most, why, gaps = [], [], [], []
    since = [ask(x, b["observed_at"], None) for b in readings]
    for b, got in zip(readings, since):   # first, so a stretch that does not read is split by what reads now
        if not got["why"]:
            b.update(run_usd=got["usd"] + got["uncovered_usd"], run_at=now)
    for old, new in zip(readings, readings[1:]):
        until = new["observed_at"]
        got = ask(x, old["observed_at"], until)
        if got["why"]:   # the least it held: what is known since OLD, less the most of it that came after NEW
            after = new["run_usd"] if new["run_at"] >= old["run_at"] > until else peak * _hours(until, old["run_at"])
            run = max(0.0, old["run_usd"] - after)
        else:
            run = got["usd"] + got["uncovered_usd"]
        spent = _spent(old, new, run)
        gaps.append(max(0.0, new["unresolved_usd"] - old["unresolved_usd"] - spent) - new["posted_usd"])
    run = math.inf
    for i, b in enumerate(readings):
        got, rest = since[i], _hourly(b, _rate(readings[i:]), now)
        owed = b["unresolved_usd"] + max(-b["risen_usd"], math.fsum(gaps[i:]))   # a posting over in one stretch covers the next
        why += [w for w in got["why"] if w not in why]
        # What ran since an older reading bounds what ran since a newer one.
        run = min(run, b["run_usd"] + peak * _hours(b["run_at"], now)) if got["why"] else b["run_usd"]
        most.append(b["credit_usd"] - owed - rest - run)
        if not got["why"]:
            parts.append((most[-1], {"effective_credit_usd": b["credit_usd"], "unresolved_usd": owed,
                                           "runtime_since_usd": run, "allowances_since_usd": rest}))
    left, told = min(parts, key=lambda p: p[0]) if parts and not why else (None, {"why": why})
    return left, told, min(most, default=None)


def _yard(policy, old, now):
    """{where: since when} the recorded yard's machines cost their hourly rate alone: from the first evaluation that sees
    one there, as what it cost as a CI VM before stays spent; always for one the burst config lists too at adoption."""
    kept = {k[5:]: t for k, t in old["since"].items() if k.startswith("yard ")} if readable(old) else {}
    listed = {rule.where(vm) for vm in policy["cfg"]["vms"]} if old is None and policy["cfg"] else ()
    out = {w: kept.get(w, 0 if w in listed else now) for w in policy["recorded_yard"]}
    return {**kept, **out} if "map-unread" in {c for c, _ in policy["why"]} else out


def _dear(w, v, kept):
    """(key, price) to go on with for the VM W, V what is known of it now or None: the price that reads now, else the
    last dear one KEPT. None where no drift is kept."""
    key = next((k for k in kept if k.startswith("price-drift %s " % w)), None)
    if key and v and v["priced"]:
        return ("price-drift %s %s" % (w, v["type"]), v["live"]) if v["live"] else None
    return key and (key, kept[key])


def _carried(policy, vms, kept):
    """What KEPT holds of the VMs no account can be judged on now, their config or their project not read: a clock goes
    on unless its evidence reads."""
    out = {}
    configured = {rule.where(vm) for vm in (policy["cfg"] or {}).get("vms", ())}
    yards = set(policy["recorded_yard"]) | set((policy.get("map") or {}).get("yard") or ())
    for k, t in kept.items():
        code, _, w = k.partition(" ")
        w = w.split(" ")[0]
        v = vms.get(w)
        if v is None and w and code != "yard" and (policy["cfg"] is None or w in configured - yards):
            out[k] = t
        elif v and v["account"] is None and code == "price-drift":
            dear = _dear(w, v, kept)
            out.update([dear] if dear else [])
        elif v and v["account"] is None and code in {c for _, c, _, _ in v["found"]}:
            out[k] = t
    return out


def _remaining(x, readings, kept, good, ask, now):
    """(F or None, its parts, the peak burn it is judged at) of account X, GOOD its floors. A VM or a rate that left while the
    window gives no amount cost its share until then, so the highest peak since the last whole F stands for all of it."""
    peak = good and {k: max(good[k], (kept["peak"] or good)[k]) for k in ("hourly", "vms")}
    left, told, most = _left(x, readings, ask, now, peak["vms"] if peak else 0)
    if left is not None:
        return left, told, good and {k: good[k] for k in peak}
    if peak and most is not None and kept["last"]:
        most = min(most, kept["last"]["usd"] - peak["hourly"] * _hours(kept["last"]["at"], now))
    # With no floors ever good nothing says what the VMs cost, so MOST can only be too high: at 0 it proves a stop.
    return most if peak or most is not None and most <= 0 else None, told, peak


def _dated(x, r, left, d, burn, now):
    """[(level, code, detail)] of the dates of X's credit reading R, F and the drain line D as they stand, BURN an hour."""
    why, near = [], None not in (left, d) and left - d <= 168 * burn
    term = DAY if near else burst_policy.REVIEW_S
    if now - r["observed_at"] > term:
        why.append((DRAIN, "credit-overdue", "%s: read over %d d ago%s" % (x, term // DAY, ", near the drain line" * near)))
    if r["expires_at"] is not None and r["expires_at"] <= now:
        why.append((DRAIN, "credit-expired", "%s: the earliest included credit has expired" % x))
    elif r["expires_at"] is not None and r["expires_at"] < r["observed_at"] + term + SPARE_S:
        why.append((DRAIN, "credit-expiring", "%s: a grant in it ends within 48 h of the next review" % x))
    return why


def _account(x, policy, vms, month, ask, old, now, net, pace, yard):
    a, codes = policy["accounts"][x], {c for c, _ in policy["why"]}
    why = [(DRAIN, c, text) for c, text in a["faults"]]   # (level, code, private detail)
    torn = old is not None and not readable(old)
    kept = old if old is not None and not torn else {"basis": None, "late": [], "floors": None, "last": None, "peak": None, "since": {}, "state": "run"}
    read_at = kept["since"].get("read")
    since = dict(_carried(policy, vms, kept["since"]), **{"yard " + w: t for w, t in yard.items()})

    def missing(key, code, text, start=None):
        since[key] = min(t for t in (kept["since"].get(key), start, now) if t is not None)
        why.append((DRAIN if now - since[key] >= LOST_S else HOLD, code, text))

    if torn:
        why.append((DRAIN, "saved-unread", "%s: its saved entry does not read" % x))
    if policy["freeze"]:
        why.append((HOLD, "freeze", "starts are frozen: %s" % (", ".join(sorted(codes)) or "freeze_starts")))
    known = a["billing_account_id"] is not None and "map-unread" not in codes
    usable = known and not CREDIT & {c for c, _ in a["faults"]}
    # A VM joins when the config lists it, a later time again; a config that does not read forgets none.
    here = {w for w, v in vms.items() if v["listed"]}
    met = {k: t for k, t in kept["since"].items() if k.startswith("reviewed ") and (policy["cfg"] is None or k[9:] in here)}
    new = {"reviewed " + w: e["usd_per_hour"] for w, e in a["roster"].items() if e["usd_per_hour"] and w in here}
    joined = math.fsum(usd for k, usd in new.items() if k not in met)
    since.update(dict.fromkeys(new, now), **met)
    basis, late = _balance(x, a, kept, usable, ask, why, joined, now)
    readings = [basis, *late] if basis else []
    floors = _floors(x, policy, vms, known)
    if floors is None:
        why.append((HOLD, "floors-kept", "%s: a figure or a VM's reviewed rate is missing, the last good floors stand" % x))
    good = floors or kept["floors"]
    left, told, peak = _remaining(x, readings, kept, good, ask, now)
    whole = "why" not in told
    unowned = not whole and bool(told["why"]) and {c for c, _ in told["why"]} <= UNOWNED
    text = "; ".join("%s: %s" % w for w in told.get("why", ())) or "no credit reading to count from"
    if unowned:
        why.append((HOLD, "balance-unread", "%s: %s" % (x, text)))
    elif not whole:
        missing("balance", "balance-unread", "%s: %s" % (x, text), read_at)
    if whole or unowned or read_at is not None:
        since["read"] = now if whole or unowned else read_at
    d = t = None
    if good is None:
        missing("floors", "floors-unread", "%s: no floors were ever good" % x)
        if left is not None and left <= 0:   # at or under any stop floor
            why.append((STOP, "stop-floor", "%s: %.2f left" % (x, left)))
    else:
        d, t = (good["continuing"] + h * good["hourly"] for h in (48, 24))
        if left is not None and left <= t:
            why.append((STOP, "stop-floor", "%s: %.2f left, %.2f stops" % (x, left, t)))
        elif left is not None and left <= d:
            why.append((DRAIN, "drain-floor", "%s: %.2f left, %.2f drains" % (x, left, d)))
        elif left is not None and left <= d + good["hourly"] / 60:
            why.append((HOLD, "floor-margin", "%s: a minute of peak burn over the drain line" % x))
    r = first(a) if usable else readings[-1] if readings else None
    if r:
        why += _dated(x, r, left, d, pace if rule.number(pace) else good and good["hourly"], now)
    payers = {policy["projects"].get(w.split("/")[0]) for w in policy["map"]["yard"]}
    if known and a["yard_usd_per_hour"] == 0 and (
            x in payers or None in payers and all(b["yard_usd_per_hour"] == 0 for b in policy["accounts"].values())):
        why.append((HOLD, "yard-unpaid", "%s: the yard may bill here, and its hourly rate is 0" % x))
    mine = {w: v for w, v in vms.items() if v["account"] == x}
    for w, v in mine.items():
        for level, code, text, start in v["found"]:
            if level:
                why.append((level, code, text))
            else:   # the rate's gap begins no earlier than the last evaluation that had it
                missing(code + " " + w, code, text, max(start, read_at or start) if code == "rate-stale" else start)
            if code == "price-drift":
                since["price-drift %s %s" % (w, v["type"])] = v["live"]
        # With no price or no reviewed rate to read now nothing says that the dear one is over: only a rate reviewed for
        # the same machine type that covers it does.
        entry, dear = a["roster"].get(w) or {}, _dear(w, v, kept["since"])
        rate = entry.get("usd_per_hour")
        if dear and not (v["priced"] and rate) and not (
                rate and dear[0].endswith(" " + str(entry["machine_type"])) and rate >= dear[1] - 1e-9):
            since[dear[0]] = dear[1]
            why.append((DRAIN, "price-drift", "%s: over its reviewed rate when a price last read" % w))
    why += [(level, code, "%s: its budget notices" % x) for level, code in ([] if net is None else _net(net.get(x), now))]
    why += month["why"]
    level = max([lv for lv, _, _ in why], default=RUN)
    if why and STATES[kept["state"]] > level:
        level = STATES[kept["state"]]
        why.append((level, "state-kept", "%s: %s until an evaluation finds nothing wrong" % (x, kept["state"])))
    state = "stop" if level == STOP else "drain" if level == DRAIN else "run"
    keep = {"basis": basis, "late": late, "floors": good, "peak": peak, "since": since, "state": state,
            "last": {"at": now, "usd": left} if whole else kept["last"]}
    notice, proved = (net or {}).get(x), (policy["cfg"] is not None or vms) and all(v["read"] for v in mine.values())
    out = {"state": state, "hold": level > RUN, "reasons": sorted({c for _, c, _ in why}), "why": [(c, s) for _, c, s in why],
           "credit_observed_at": r and r["observed_at"], "credit_deferred": bool(late), "earliest_expiry": r and r["expires_at"],
           "net_observed_at": notice.get("at") if isinstance(notice, dict) else None,
           "tripped": "net-trip" in {c for _, c, _ in why},
           "running_vcpus": _total([v for v in mine.values() if v["up"]], "vcpus") if proved else None, "allowed_vcpus": a["vcpu_cap"],
           "reviewed_credit_usd": a["credit_usd"] if known else None,
           "remaining_usd": left, "usable_usd": 0.0 if level > RUN or None in (left, d) else max(0.0, left - d),
           "peak_burn_usd_per_hour": good and good["hourly"], "continuing_usd": good and good["continuing"],
           "drain_usd": d, "stop_usd": t, "allowance_usd_per_hour": _rate(readings) if readings else None}
    for k in ("effective_credit_usd", "unresolved_usd", "runtime_since_usd", "allowances_since_usd"):
        out[k] = told.get(k)
    return out, old if torn else keep


def evaluate(policy, track, rows, pending, seen, requested, prices, saved, now, net=None, pace=None, away=None, judged=None):
    """The accounts' limits at NOW. POLICY is burst_policy.read()'s, TRACK, ROWS and PENDING as burst_window.window()
    takes them, REQUESTED the wheres of starts on their way, PRICES burst_nodes.load_dated_prices()'s, PACE {account: usd an hour}
    of actual burn where known, AWAY and JUDGED as above. `month_ceiling_usd` drains both accounts at the ceiling less the drains' cost until
    the cutover, and after it only says `exceeded`."""
    def ask(x, since, until):
        got = burst_window.window(track, rows, pending, policy["projects"], {x: (since, until)}, now, yard)
        return dict(got["accounts"][x], why=got["why"] + got["accounts"][x]["why"])

    net = net if net is None or isinstance(net, dict) else {}   # one that does not read covers nothing
    cfg, vms = policy["cfg"], _machines(policy, seen, requested, prices, now, away, judged)
    for old in saved.values() if isinstance(saved, dict) else ():   # a dear price stands until a newer one reads
        for key, usd in old["since"].items() if readable(old) else ():
            v = vms.get(key.split(" ")[1]) if key.startswith("price-drift ") else None
            if v and not v["priced"]:
                size, then = (rule.parse_machine_type(t)[1] for t in (v["type"], key.split(" ")[-1]))
                ip = (cfg or judged)["bars"]["ip_usd_per_hour"]
                usd = (usd - ip) * size / then + ip if size and then else usd   # the price is an hour of the type it read for
                v["least_usd_per_hour"] = max(v["least_usd_per_hour"] or 0, usd)
                v["usd_per_hour"] = v["usd_per_hour"] and max(v["usd_per_hour"], usd)
    shared = burst_window.window(track, rows, pending, policy["projects"], {}, now)["why"]
    up, why, spent = [v for v in vms.values() if v["up"]], [], None
    if not shared and cfg:
        spent = rule.month_spend(rows + burst_window._waiting(rows, pending), now) + rule.disk_month(cfg)
    month = _month(spent, cfg and cfg["month_ceiling_usd"], not policy["cutover"])
    burn, tail = _total(up), _total([v for v in up if v["least_usd_per_hour"] is not None], "least_usd_per_hour", "tail_h")
    if spent is None and month["enforced"]:
        why.append((HOLD, "month-unread", "this month's spending does not read"))
    if burn is None:
        why.append((HOLD, "burn-unbounded", "a VM that may be up has no reviewed or live rate"))
    if month["enforced"] and spent is not None and month["ceiling_usd"] - spent <= tail:
        why.append((DRAIN, "month-ceiling", "%.2f of %.2f USD spent this month" % (spent, month["ceiling_usd"])))
    accounts, keep = {}, {}
    begin = dt.datetime.fromtimestamp(now, dt.timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    for x in sorted(policy["accounts"]):
        old = saved.get(x) if isinstance(saved, dict) else saved
        old = {} if old is None and saved is not None else old   # None is adoption's word for the whole alone
        yard = _yard(policy, old, now)
        accounts[x], keep[x] = _account(x, policy, vms, dict(month, why=why), ask, old, now, net, (pace or {}).get(x), yard)
        warn = policy["accounts"][x]["warn_month_usd"]
        if warn is not None:
            got = ask(x, begin.timestamp(), None)["usd"]
            disks = [vm["disk_gb"] for vm in cfg["vms"] if policy["projects"].get(vm["project"]) == x] if cfg else []
            accounts[x]["legacy_warning"] = _month(None if got is None or not cfg else got + sum(disks) * cfg["disk_usd_per_gb_month"],
                                                   warn, False)
    read = [v["at"] for v in vms.values()]
    return {"as_of": now, "vm_observed_at": None if None in read or not read else min(read), "cutover": policy["cutover"],
            "freeze_starts": policy["freeze"], "reasons": sorted({c for c, _ in policy["why"]}), "net_configured": net is not None,
            "state": max((a["state"] for a in accounts.values()), key=STATES.get), "month": month,
            "legacy_bridge": None if policy["warn_month_usd"] is None else _month(spent, policy["warn_month_usd"], False),
            "accounts": accounts, "vms": vms, "saved": saved if saved is not None and not isinstance(saved, dict) else keep}


def refusal(limits, where, accepted=()):
    """(code, private detail) of what keeps the VM at WHERE from a start or a call-off, or None. ACCEPTED holds the
    wheres of this tick's starts that were taken or timed out: each counts as up."""
    vms, vm = limits["vms"], limits["vms"].get(where)
    if vm is None or vm["account"] is None:
        return "unmapped", "%s: no account's VM" % where
    a = limits["accounts"][vm["account"]]
    if a["hold"]:
        return "account", "%s: %s" % (vm["account"], ", ".join(a["reasons"]))
    up = [v for w, v in vms.items() if v["up"] or w == where or w in accepted]
    mine = [v for v in up if v["account"] == vm["account"]]
    vcpus, cap = _total(mine, "vcpus"), a["allowed_vcpus"]
    here = _total([v for v in up if v["region"] == vm["region"]], "vcpus")
    if None in (vcpus, cap, here) or vcpus > cap or here > burst_policy.REGION_CAP:
        return "capacity", "%s vCPUs of %s in the account, %s of %d in the region" % (vcpus, cap, here, burst_policy.REGION_CAP)
    own, burn, month = _total(mine), _total(up), limits["month"]
    if own is None or burn is None:
        return "burn-unbounded", "a VM that may be up has no reviewed or live rate"
    if (own + a["allowance_usd_per_hour"]) * vm["run_h"] > a["usable_usd"]:
        return "usable", "%s: %.2f usable" % (vm["account"], a["usable_usd"])
    if month["enforced"] and burn * vm["run_h"] > month["ceiling_usd"] - month["month_spent_usd"]:
        return "month-ceiling", "%.2f of %.2f USD spent this month" % (month["month_spent_usd"], month["ceiling_usd"])
    return None


class Guard:
    """What burst.judge() asks of one evaluate(), by the names of CFG's VMs: the policy's own config, or the last good one
    where that does not read (then no VM is a target and none moves). The targets are the policy's `vms` and `drain`
    alone; a VM no record names, or the yard's, is counted and left as it is. STOPS holds the wheres of the guard's own
    stops not yet confirmed (the live state's `guard_stops`): each stays withdrawn, its account healthy again or not,
    until it reads down."""

    def __init__(self, policy, limits, cfg, stops=()):
        self.limits, self.where = limits, {vm["name"]: rule.where(vm) for vm in cfg["vms"]}
        named = dict(policy["vms"], **policy["drain"])
        self.account = {n: named[n] for n in self.where if n in named}
        self.moved = set(policy["drain"])
        self.stopping = {n for n in self.account if self.where[n] in stops}
        self.levels = {}   # {name: drain or stop} of what is withdrawn whatever the queue asks
        for n, x in self.account.items():
            state = limits["accounts"][x]["state"]
            if state != "run" or n in self.moved or n in self.stopping:
                self.levels[n] = "stop" if state == "stop" else "drain"

    def refusal(self, n, starts=(), unread=()):
        """(code, private detail) of what keeps N from a start or a call-off, or None. STARTS are the names this verdict
        starts already, UNREAD those whose state did not read this tick: each counts as up and holds its account, one of
        no account both."""
        x = self.account.get(n)
        if x is None or n in self.moved:
            return "unmapped", "%s: no account's reviewed VM" % n
        if n in self.stopping:
            return "stopping", "%s: its stop is not confirmed" % n
        blind = [u for u in unread if self.account.get(u, x) == x]
        if blind:
            return "account", "%s: the state of %s is unread" % (x, ", ".join(blind))
        return refusal(self.limits, self.where[n], {self.where[s] for s in (*starts, *unread)})

    def aside(self, held):
        """The names no ordinary rule moves: HELD, but what the guard withdraws, and every VM that is no target."""
        return set(held) - set(self.levels) | set(self.where) - set(self.account)

    def vcpus(self, n):
        """The most vCPUs N may hold, 0 where nothing bounds it: refusal() then refuses whatever shares its limits."""
        return (self.limits["vms"].get(self.where[n]) or {}).get("vcpus") or 0

    def barred(self, up):
        """The names, for burst.reading(), whose runners no queued job may count on: withdrawn, no target, or not in UP and
        refused a start or a call-off. UP holds the names running, less those the saved rule state has `draining`."""
        return {n for n in self.where if n in self.levels or n not in self.account or n not in up and self.refusal(n)}

    def intents(self, names, busy):
        """[{name, account, state}] of what to withdraw among NAMES, first to stop first: a stopping account's, then the
        fewest runners BUSY, then the dearest. Each is a drain that never ends a job, `stop` too."""
        def order(n):
            vm = self.limits["vms"].get(self.where[n]) or {}
            return self.levels[n] != "stop", busy.get(n) or 0, -(vm.get("usd_per_hour") or math.inf), n
        return [{"name": n, "account": self.account[n], "state": self.levels[n]}
                for n in sorted((n for n in names if n in self.levels), key=order)]
