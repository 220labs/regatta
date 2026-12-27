"""Minute accounting and budget stops. GARM alone deletes VMs; apply alone changes pools.

The atomic receipt holds both the ledger and billing cursor, under one stable lock. Prices
are dated list prices from the pools file. Missing reads close rent; they never erase a cursor.
"""
import copy
import csv
import datetime as dt
import fcntl
import importlib.util
import json
import math
import os
import re
from pathlib import Path
import signal
import subprocess
import time
import urllib.parse

import garm


class Overdue(Exception):
    """The tick's read budget ended: no reader takes it for its own failed read, so it closes rent."""


def peer(c, tool, relative=None):
    path = c.common.tool(tool)
    if not path:
        raise c.Unreadable("%s peer absent: CI accounting/notifications unavailable" % tool)
    path = Path(path)
    if relative:
        path = path.parent.parent / relative
    # Extensionless tools need an explicit source loader.
    import importlib.machinery
    loader = importlib.machinery.SourceFileLoader("ci_" + tool, str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)  # cq: path-load accounting library and extensionless peers resolved through common.tool
    return module


def epoch(value):
    # Cloud Logging stamps carry nanoseconds; fromisoformat takes six digits at most before Python 3.11.
    value = re.sub(r"(\.\d{6})\d+", r"\1", value)
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def read(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        if default is not None:
            return copy.deepcopy(default)
        raise


def save(path, value):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w") as out:
        out.write(json.dumps(value, sort_keys=True) + "\n")
        out.flush()
        os.fsync(out.fileno())
    tmp.replace(path)


def money(doc):
    m = doc["money"]
    dt.date.fromisoformat(m["priced"])
    flavors = [r for k, r in m["usd_hour"].items() if k not in ("disk_gb", "image_gb", "address")]
    if not isinstance(m["usd_hour"]["address"], dict) or any(not isinstance(r, dict) for r in flavors):
        raise ValueError("money.usd_hour's flavors and address need demand/spot rows")
    for v in (m["ceiling_usd_month"], m["usd_hour"]["disk_gb"], m["usd_hour"]["image_gb"],
              *m["usd_hour"]["address"].values(), *(r.get(k) for r in flavors for k in ("demand", "spot"))):
        if type(v) not in (int, float) or not math.isfinite(v) or v < 0:
            raise ValueError("money needs finite nonnegative dated rates and ceiling")
    per_project = {}
    for pl in doc["pools"]:
        pv = doc["providers"][doc["hosts"][pl["host"]]["provider"]]
        if doc["hosts"][pl["host"]]["class"] == "rented" and pv["kind"] == "gcp":
            per_project.setdefault(pv["project_id"], []).append(pl["name"])
    if any(len(names) > 1 for names in per_project.values()):
        # A deleted VM's audit lifetime is priced by its project's one pool.
        raise ValueError("the meter prices one rented pool per GCP project")
    if not m["infrastructure_projects"]:
        raise ValueError("money.infrastructure_projects must include the image builder project")
    rented = {p["project_id"] for p in doc["providers"].values() if p["kind"] == "gcp"}
    if rented & set(m["infrastructure_projects"]):
        raise ValueError("the image builder must be outside rented projects")
    return m


def cloud(project, kind):
    command = ["gcloud", "compute", kind, "list", "--project", project, "--format=json"]
    if kind == "images":
        command += ["--no-standard-images", "--show-deprecated"]
    # gcloud lists what it could reach and exits 0 with a warning when a zone does not answer: a VM there would
    # read as deleted. Its hidden property makes that an error; the warning is refused too.
    p = subprocess.run(command, env=dict(os.environ, CLOUDSDK_COMPUTE_ALLOW_PARTIAL_ERROR="false"),
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    if p.returncode or "did not succeed" in (p.stderr or ""):
        raise ValueError("cloud %s/%s unread" % (project, kind))
    rows = json.loads(p.stdout)
    if not isinstance(rows, list) or any(not isinstance(r, dict) or not r.get("id") for r in rows):
        raise ValueError("cloud inventory is incomplete")
    if kind == "images":
        owned = []
        for row in rows:
            path = urllib.parse.urlsplit(row.get("selfLink", "")).path
            if "/projects/" not in path:
                raise ValueError("image inventory has no verifiable project ownership")
            if "/projects/%s/global/images/" % project in path:
                owned.append(row)
        rows = owned
    return rows


def dearest(m):
    """An hour of the dearest priced slot: compute, a 127 GB disk and an address, for a lifetime no pool prices."""
    rates = [r[k] for f, r in m["usd_hour"].items() if f not in ("disk_gb", "image_gb", "address")
             for k in ("demand", "spot")]
    return max(rates) + 127 * m["usd_hour"]["disk_gb"] + max(m["usd_hour"]["address"].values())


AUDIT_BACK = 7 * 86400   # how far past the month's start an outage takes the audit read


def live_projects(resources):
    """The projects of the VMs the receipt's RESOURCES hold as not stopped (GARM's own are so until deleted, as
    inventory() bills them): read until they are gone, whatever the pools file lists now. A provider's row taken out
    of it ends no bill and hides no orphan."""
    return {key.split("/vm/")[0] for key, r in (resources if isinstance(resources, dict) else {}).items()
            if "/vm/" in key and isinstance(r, dict) and r.get("status") != "TERMINATED"}


def inventory(doc, now, retained=None, billed=None):
    """Bill storage even on stopped guests. A guest GARM rents stays charged until deletion.

    A VM in a rented project that no rented pool's prefix names (a legacy one, stopped while the pool
    rents) is billed by its own status, as the image builder is: only while it runs.

    Audit inserts/deletes retain lifetimes entirely between polls; no cloud write verb exists here.
    Full-project inventories also charge orphan disks, addresses and the separate image builder.
    A closed lifetime the receipt already RETAINED (seen alive, billed; `retained` is the receipt's
    resources) keeps the receipt's rate and takes the audit's start and stop, so account() bills it to
    its delete, not to the first good tick after it; one no pool can price (the image builder's
    project, a project whose pool row went) is billed at the dearest slot, never a raise that would
    hold rent closed until the month's audit rolls over.
    """
    m, resources, vms, retained = money(doc), {}, [], retained or {}
    projects = set(m["infrastructure_projects"])
    projects.update(p["project_id"] for p in doc["providers"].values() if p["kind"] == "gcp")
    projects |= live_projects(retained)
    # GARM names a VM `<runner_prefix>-<id>`; a pool's name is its prefix, `garm` GARM's own default.
    ours = tuple(sorted({pl["name"].lower() + "-" for pl in doc["pools"]
                         if doc["hosts"][pl["host"]]["class"] == "rented"} | {"garm-"}))
    def add(project, kind, row, rate, start=None, stop=None, status=None):
        if not math.isfinite(rate) or rate < 0:
            raise ValueError("invalid resource price")
        key = "%s/%s/%s" % (project, kind, row["id"])
        resources[key] = {"name": key, "usd_per_hour": rate, "last_start": start or epoch(row["creationTimestamp"]),
                          "last_stop": stop, "status": status or ("TERMINATED" if stop else "RUNNING")}
        return resources[key]
    for project in sorted(projects):
        current = cloud(project, "instances")
        addresses = cloud(project, "addresses")
        static_ips = {a.get("address") for a in addresses}
        for vm in current:
            model = "spot" if vm.get("scheduling", {}).get("provisioningModel") == "SPOT" else "demand"
            flavor = vm["machineType"].rsplit("/", 1)[-1]
            # One an earlier tick knew by its pool's prefix stays GARM's when that pool's rows leave the file.
            known = retained.get("%s/vm/%s" % (project, vm["id"])) or {}
            by_status = project in m["infrastructure_projects"] or not (vm["name"].lower().startswith(ours) or known.get("garm"))
            # A running VM keeps its last stop too: bill() then charges a run that ended inside an unread gap.
            start, stop = (epoch(vm[k]) if by_status and vm.get(k) else None
                           for k in ("lastStartTimestamp", "lastStopTimestamp"))
            status = "TERMINATED" if by_status and vm["status"] in ("TERMINATED", "STOPPED") else "RUNNING"
            add(project, "vm", vm, m["usd_hour"][flavor][model], start, stop, status)["garm"] = not by_status
            ips = sum(bool(a.get("natIP")) and a["natIP"] not in static_ips
                      for n in vm.get("networkInterfaces", []) for a in n.get("accessConfigs", []))
            add(project, "vm-address", vm, ips * m["usd_hour"]["address"][model], start, stop, status)
            vms.append({"id": vm["id"], "name": vm["name"], "creationTimestamp": vm["creationTimestamp"], "project": project,
                        "disk_gb": 0 if status == "TERMINATED" else sum(float(d.get("diskSizeGb") or 0)
                                                                        for d in vm.get("disks", []))})
        for kind, size in (("disks", "sizeGb"), ("images", "diskSizeGb"), ("addresses", None)):
            for row in addresses if kind == "addresses" else cloud(project, kind):
                if kind == "addresses" and row.get("addressType") == "INTERNAL":
                    continue
                rate = m["usd_hour"]["address"]["demand"] if size is None else (
                    float(row[size]) * m["usd_hour"]["image_gb" if kind == "images" else "disk_gb"])
                add(project, kind, row, rate)
        # Successful completed operations, all of this month, not a one-page guess, and since the last bill
        # (BILLED) where an outage spans the month's end: a delete before it must not bill the new month.
        start = start_of(now, month=True)
        if type(billed) in (int, float):
            start = min(start, max(billed, now - AUDIT_BACK))
        start = dt.datetime.fromtimestamp(start, dt.timezone.utc).isoformat()
        query = 'resource.type="gce_instance" AND timestamp>="%s" AND (protoPayload.methodName:"instances.insert" OR protoPayload.methodName:"instances.delete")' % start
        p = subprocess.run(["gcloud", "logging", "read", query, "--project", project, "--limit=100000", "--format=json"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        events = json.loads(p.stdout) if p.returncode == 0 else None
        if not isinstance(events, list) or len(events) >= 100000:
            raise ValueError("cloud lifetime audit unread or truncated")
        lives = {}
        for e in events:
            payload = e["protoPayload"]
            if payload.get("status", {}).get("code", 0):
                continue
            key = e["resource"]["labels"]["instance_id"]
            life = lives.setdefault(key, {})
            edge = "stop" if payload["methodName"].endswith("delete") else "start"
            at = epoch(e["timestamp"])
            life[edge] = (max if edge == "stop" else min)(life.get(edge, at), at)
        candidates = [pl for pl in doc["pools"] if doc["providers"][doc["hosts"][pl["host"]]["provider"]].get("project_id") == project]
        for key, life in lives.items():
            if not life.get("stop") or any(str(v["id"]) == key for v in current):
                continue
            seen = retained.get("%s/vm/%s" % (project, key))
            if seen:   # seen alive and billed: the receipt's rate, to the audit's stop (inserted last month too)
                add(project, "vm", {"id": key}, seen["usd_per_hour"], life.get("start") or seen["last_start"], life["stop"])
                continue
            if not life.get("start"):
                continue
            if project in m["infrastructure_projects"] or len(candidates) != 1:
                add(project, "vm", {"id": key}, dearest(m), life["start"], life["stop"])
                continue
            pl = candidates[0]
            model = "spot" if pl.get("extra_specs", {}).get("provisioning_model") == "SPOT" else "demand"
            add(project, "vm", {"id": key}, m["usd_hour"][pl["flavor"]][model], life["start"], life["stop"])
            rate = pl.get("extra_specs", {}).get("disksize", 127) * m["usd_hour"]["disk_gb"] + m["usd_hour"]["address"][model]
            add(project, "unseen-storage", {"id": key}, rate, life["start"], life["stop"])
    return resources, vms


FLAT = 1000.0   # an hour's dollars burst is handed for every resource; dear enough that its cents round nothing away


def interval_bill(burst, prev, resources, now):
    """burst.bill()'s rows and cursor for RESOURCES at this receipt's own rates. burst prices a VM from its Spot
    table, and keeps a zero rate as unpriced seconds owed to a later price, so each resource goes over at one
    flat on-demand rate and its rows are scaled to the real one. PREV None: a first bill, from the month's start."""
    cfg = {"bars": {"ip_usd_per_hour": 0},
           "vms": [{"name": k, "zone": "", "spot": False, "usd_per_hour": FLAT} for k in resources]}
    rows, cursor = burst.bill(burst.first_bill(cfg, now) if prev is None else prev, resources, cfg, now)
    return [dict(r, usd=round(r["usd"] / FLAT * resources[r["vm"]]["usd_per_hour"], 6)) for r in rows], cursor


def account(burst, state, resources, now, priced):
    """Use burst's conservative interval bill and UTC month sum, atomically with its cursor."""
    prev = state.get("prev", {"at": dt.datetime.fromtimestamp(now, dt.timezone.utc).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()})
    if prev["at"] > now:
        raise ValueError("billing clock moved backwards")
    retained = dict(state.get("resources", {}))
    statuses = dict(resources)
    for key, old in retained.items():
        if key not in statuses:
            stopped = old.get("last_stop") if old.get("status") == "TERMINATED" else None
            statuses[key] = dict(old, status="TERMINATED", last_stop=stopped or now)
    # A delete stamped after NOW (the audit is read later) would bill nothing and still move the cursor past the
    # lifetime: it is billed to NOW, and the next tick takes the seconds left, the VM's and its unseen storage's
    # (inventory adds that row once, for a VM the receipt never held).
    fresh = {k: dict(r, last_stop=min(r["last_stop"], now)) if r.get("last_stop") else r
             for k, r in statuses.items() if k not in retained}
    known = {k: r for k, r in statuses.items() if k in retained}
    rows, cursor = interval_bill(burst, prev, known, now)
    # A late audit entry may describe an entire lifetime before the preceding tick. New ids take
    # burst's installation boundary (first_bill: the month's start, each billed from its own start),
    # rather than silently losing that earlier lifetime or charging the month before it.
    extra, first = interval_bill(burst, None, fresh, now)
    rows += extra
    cursor["running"] += first["running"]
    for key in ("off", "unbilled", "where"):
        cursor.setdefault(key, {}).update(first.get(key, {}))
    if first.get("first"):
        cursor["first"] = sorted(set(cursor.get("first", [])) | set(first["first"]))
    retained.update(statuses)
    month = start_of(now, month=True)
    for key in [k for k, r in retained.items() if k not in resources and (r.get("last_stop") or now) < month]:
        del retained[key]   # stopped before this month and gone: nothing left to bill
        for part in ("off", "unbilled", "where"):
            cursor.get(part, {}).pop(key, None)
        for part in ("running", "first"):
            if key in cursor.get(part, []):
                cursor[part] = [n for n in cursor[part] if n != key]
    ledger = compact(state.get("ledger", []) + [dict(r, priced=priced) for r in rows], now)
    return dict(state, prev=cursor, resources=retained, ledger=ledger, at=now)


def start_of(now, month=False):
    day = dt.datetime.fromtimestamp(now, dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return (day.replace(day=1) if month else day).timestamp()


def compact(ledger, now):
    """The receipt stays small: rows ending before today's UTC midnight fold into one row per resource, day
    and price date; rows ending before this month go (month_spend and allowance read this month alone), and so
    do zero-dollar rows. A row crossing a day boundary is kept whole, so no sum moves between days."""
    today, month = start_of(now), start_of(now, month=True)
    keep, days = [], {}
    for r in ledger:
        if not r.get("usd"):
            continue
        if type(r.get("from")) not in (int, float) or type(r.get("seconds")) not in (int, float):
            keep.append(r)
            continue
        end = r["from"] + r["seconds"]
        if end <= month:
            continue
        day = start_of(r["from"])
        if end > today or r["from"] < month or end > day + 86400:
            keep.append(r)
            continue
        key = (r.get("vm"), day, r.get("priced"))
        if key in days:
            row = days[key]
            row.update(seconds=row["seconds"] + r["seconds"], usd=row["usd"] + r["usd"],
                       unread=bool(row.get("unread") or r.get("unread")))
        else:
            days[key] = dict(r, **{"from": day, "at": day + 86400})
    for row in days.values():
        row["seconds"] = min(row["seconds"], 86400)   # the day's interval; its usd is the whole sum
    return sorted(days.values(), key=lambda r: (r["from"], str(r.get("vm")))) + keep


def allowance(burst, ledger, ceiling, now):
    day = dt.datetime.fromtimestamp(now, dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    end = (day.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
    before = []
    for row in ledger:
        seconds = min(row["seconds"], max(0, day.timestamp() - row["from"]))
        if seconds:
            before.append(dict(row, seconds=seconds, usd=row["usd"] * seconds / row["seconds"]))
    spent_before = burst.month_spend(before, now)
    return spent_before + max(0, ceiling - spent_before) / (end - day).days


# Every vendor's session marker (burst_live's and dispatch's lists): the timers' writes refuse them all.
SESSION_MARKERS = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CODEX_SESSION_ID",
                   "GEMINI_CLI", "GEMINI_SESSION_ID", "AGY_CLI", "AGY_SESSION_ID")


def in_session(c):
    return bool(c.common.unattended_caller() or any(c.os.environ.get(k) for k in SESSION_MARKERS))


def armed_here(c, doc, arm="armed"):
    m = doc.get("money", {})
    return m.get(arm) is True and m.get("host") == c.common.host_name()


def service(c, doc, dry, verb="meter"):
    if dry:
        return
    if in_session(c):
        raise c.Refusal("CI timers write only outside sessions; use --dry-run")
    arm = "armed" if verb == "meter" else "desk_armed"
    if not armed_here(c, doc, arm):
        raise c.Refusal("CI timers need money.%s and money.host matching this host (rollout only)" % arm)


def taken_over(rented, on, receipt):
    """The claimed pools ON in GARM whose file row is on and unmarked: an operator reopened them by hand, so the
    meter's claim goes from RECEIPT (its caller saves it), and a later stop in GARM alone stays."""
    names = {n for n in on if rented[n].get("enabled", True) and not rented[n].get("meter_disabled")}
    if names and receipt is not None:
        receipt["meter_closed"] = sorted(set(receipt["meter_closed"]) - names)
    return names


def toggle(c, repo, path, doc, closed, dry, receipt=None, state_path=None, live=None):
    """Close: mark the file's rented rows, then disable rent in GARM (the file's mark failing never stops it).
    A row whose pool GARM's read this tick (LIVE) shows stopped already, and not by the meter, is an operator's
    GARM-alone stop: it gets no mark, so no reopening undoes it. With no LIVE (the tick failed before GARM's
    read) a closure reads GARM's pools itself. Where GARM will not read, no row is marked ahead: a mark is the
    meter's claim to reopen, so only a pool this closure then reports disabled gets one, or keeps one.
    Open: reopen the file's marks and the receipt's own closures, in GARM first and through every reopening
    check, on the file as it stands (one edited since DOC was read waits for the next tick). A reopening that
    fails still gives up the claim on each pool GARM took or shows on. A failed file mark cannot strand a closure; an
    explicit unmarked file stop still wins, and takes the closure over from the receipt."""
    unwritten, rows = [], []
    rented = {pl["name"]: pl for pl in doc["pools"] if doc["hosts"][pl["host"]]["class"] == "rented"}
    owned = {n for n in (receipt or {}).get("meter_closed", []) if n in rented and (rented[n].get("enabled", True) or rented[n].get("meter_disabled"))}
    if closed and live is None:
        try:
            _, live, _ = c.garm_closing_read(c.garm_api(doc), doc)
        except (OSError, ValueError, KeyError, TypeError, garm.ApiError, c.Unreadable, c.Refusal):
            live = None
    up = {gp.get("runner_prefix") or "garm" for gp in rented_live(doc, live or []) if gp.get("enabled")}
    stopped = {gp.get("runner_prefix") or "garm" for gp in rented_live(doc, live or [])} - up
    owned -= taken_over(rented, owned & up, receipt)
    for pl in doc["pools"]:
        if doc["hosts"][pl["host"]]["class"] != "rented":
            continue
        if closed and pl.get("enabled", True):
            if pl["name"] in stopped and pl["name"] not in owned:
                continue
            rows.append(dict(pl, enabled=False, meter_disabled=True))
        elif not closed and (pl.get("meter_disabled") or (pl["name"] in owned and pl.get("enabled", True))):
            rows.append(dict(pl, enabled=True, meter_disabled=False))
    def written(d, row):
        return dict(d, pools=[row if p["name"] == row["name"] else p for p in d["pools"]])
    shut = set()
    def record_closed(name):
        shut.add(name)
        if receipt is not None:
            owned.add(name)
            receipt["meter_closed"] = sorted(owned)
            save(state_path, receipt)
    def marked(d, some):
        for row in some:
            if not dry:
                try:
                    garm.write_pool(path, d, row, backup=False)
                except (garm.PoolsError, OSError, ValueError) as e:
                    # GARM's closure reads its own pools, never the file: it runs whatever fails here. The
                    # doc stays the file's, so the next row's write still compares against what is on disk.
                    unwritten.append("%s: %s" % (row["name"], e))
                    continue
            d = written(d, row)
        return d
    if closed:
        plain = {pl["name"]: pl for pl in doc["pools"]}
        if live is not None:
            doc = marked(doc, rows)
        try:
            # The constrained apply path can close rent even when routing/GitHub cannot be read.
            c.garm_plan(repo, doc, doc["repository"], write=True, dry=dry, budget="close", on_closed=record_closed,
                        path=path)
        finally:
            if live is None:
                doc = marked(doc, [row for row in rows if row["name"] in shut])
            else:   # a pool on at this tick's read that this closure did not take off: GARM refused, or an operator was first
                doc = marked(doc, [plain[row["name"]] for row in rows if row["name"] in up - shut])
        if unwritten:
            raise c.Refusal("pools file not marked closed (GARM was): " + "; ".join(unwritten))
        return doc
    def settle(d, opened):
        left = sorted(owned - {row["name"] for row in opened})
        if receipt is not None and not dry and left != sorted(set(receipt.get("meter_closed", []))):
            # GARM read the OPENED rows back enabled. Persist that before a file write can fail
            # (a symlinked pools path may never accept the file mark); a name an operator's file stop
            # took over, or no rented row carries, leaves the receipt too.
            receipt["meter_closed"] = left
            save(state_path, receipt)
        for row in opened:
            if not dry:
                garm.write_pool(path, d, row, backup=False)
            d = written(d, row)
        return d
    def unchanged():   # after GARM's read: an edit and its apply landed since would be turned off again by the old file
        if not dry and read(path) != doc:
            raise c.Refusal("the pools file changed since it was read: GARM left as it is, the next tick judges it")
    view, took = doc, set()
    for row in rows:
        view = written(view, row)
    try:
        c.garm_plan(repo, view, doc["repository"], write=True, dry=dry, budget="open",
                    reopen={row["name"] for row in rows}, on_opened=took.add, path=path, before_write=unchanged)
    except Exception:   # cq: broad-except raised again below: an odd answer must not strand the claim either
        on = took | rent_on(c, doc) if rows and not dry else ()   # took: GARM's own yes, whatever it reads after
        if on:
            try:
                settle(doc, [row for row in rows if row["name"] in on])
            except (garm.PoolsError, OSError, ValueError) as e:
                print("reopened pools still marked closed: %s" % e)
        raise
    return settle(doc, rows)


def rented_live(doc, pools):
    """GARM's pools that rent: those on a provider GARM calls a cloud's (Api.kinds), never one it calls incus, where
    it says. Else the file's word: a rented file pool's prefix, or any pool on a provider no fixed or slow host
    names. A duplicate prefix, a pool a provider move left behind (its row renamed, its provider gone from
    the file) or a provider the file does not know rents as much as the file's own row: unknown fails closed.
    A prefix the file itself calls fixed or slow is known: only a provider a rented host names makes it rent."""
    names = {p["name"] for p in doc["pools"] if doc["hosts"][p["host"]]["class"] == "rented"}
    kept = {h["provider"] for h in doc["hosts"].values() if h["class"] != "rented"}
    rents = {h["provider"] for h in doc["hosts"].values() if h["class"] == "rented"}
    plain = {p["name"] for p in doc["pools"]} - names
    def bills(prefix, provider, kind):
        if kind:
            return kind == "gcp"
        return prefix in names or (provider not in kept and (prefix not in plain or provider in rents))
    return [gp for gp in pools
            if bills(gp.get("runner_prefix") or "garm", gp.get("provider_name"), gp.get("provider_kind"))]


def rented_now(doc, pools, path):
    """rented_live() by DOC and by the file at PATH as it stands. DOC may be a minute old, or the last good copy: a
    fixed or slow host added and applied since names a provider DOC lacks, and its pool is no rent. Read PATH after
    GARM's POOLS, or the same edit slips between the two reads."""
    return rented_live(with_plain(doc, path), pools)


def with_plain(doc, path):
    """DOC and the fixed and slow hosts and pools of the file at PATH, to tell rent by. Nothing of DOC leaves, and no
    provider either rents on, and none either calls a cloud's, turns fixed (a refused file's class may be the
    mistake). The file is read raw: one refused for a misspelled key, in a provider's row too, still names its
    hosts; one that does not read adds nothing, and what DOC does not know stays rent."""
    try:
        now = read(path)
        rents = [h.get("provider") for h in [*doc["hosts"].values(), *now["hosts"].values()]
                 if isinstance(h, dict) and h.get("class") == "rented"]
        rents += [k for rows in (doc.get("providers"), now.get("providers")) if isinstance(rows, dict)
                  for k, pv in rows.items() if isinstance(pv, dict) and pv.get("kind") == "gcp"]
        hosts = {"now:%s" % k: h for k, h in now["hosts"].items() if isinstance(h, dict)
                 and h.get("class") in ("fixed", "slow") and isinstance(h.get("provider"), str) and h["provider"] not in rents}
        pools = [dict(p, host="now:%s" % p["host"]) for p in now["pools"]
                 if isinstance(p, dict) and isinstance(p.get("name"), str) and "now:%s" % p.get("host") in hosts]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return doc
    return dict(doc, hosts=dict(doc["hosts"], **hosts), pools=doc["pools"] + pools)


def rent_on(c, doc):
    """The prefixes whose every rented pool GARM shows enabled, read now; none where it will not read."""
    try:
        _, live, _ = c.garm_read(c.garm_api(doc), doc)
        rent = [(gp.get("runner_prefix") or "garm", bool(gp.get("enabled"))) for gp in rented_live(doc, live)]
    except Exception:   # cq: broad-except it runs inside a failed reopening's handler: no odd answer may hide the cause
        return set()
    return {name for name, on in rent if on} - {name for name, on in rent if not on}


def rent_off(c, doc, path):
    """Whether GARM shows every rented pool off, read now; False where it will not read (never claim a closure)."""
    try:
        _, live, _ = c.garm_closing_read(c.garm_api(doc), doc)
        return not any(gp.get("enabled") for gp in rented_now(doc, live, path))
    except Exception:   # cq: broad-except it runs inside the closure's own handler: no odd answer may hide the cause
        return False


def slot_rate(prices, flavor, specs):
    """One slot's compute, disk and address an hour; a flavor or disk the file cannot price closes rent."""
    if isinstance(specs, str):
        specs = json.loads(specs)
    disk = (specs or {}).get("disksize", 127)
    model = "spot" if (specs or {}).get("provisioning_model") == "SPOT" else "demand"
    if not isinstance(prices.get(flavor), dict) or type(disk) not in (int, float):
        raise ValueError("rented capacity %s is unpriced: close rent" % flavor)
    return prices[flavor][model] + disk * prices["disk_gb"] + prices["address"][model]


def tails(prices, resources, vms):
    """An hour of every VM still up: compute, address and disks, what slot_rate() reserves for a free slot."""
    rows = sum(r["usd_per_hour"] for k, r in resources.items()
               if ("/vm/" in k or "/vm-address/" in k) and r["status"] != "TERMINATED")
    return rows + sum(vm.get("disk_gb", 0) for vm in vms) * prices["disk_gb"]


def admission(doc, pools, instances=None, billed=()):
    """An hour of every rented slot that can admit before the next tick: per pool, the larger of the file's
    capacity and what GARM has enabled now (a pending lowered max is not yet the live one). A pool the operator
    disabled admits nothing; a slot whose runner already has a billed VM (BILLED: names the inventory reserves
    on its own) is not counted twice. A resident with no VM yet keeps its slot's reservation."""
    prices, want, live, held = doc["money"]["usd_hour"], {}, {}, {}
    for gp in rented_live(doc, pools):
        key = gp.get("runner_prefix") or "garm"
        resident = sum(i.get("name") in billed for i in (instances or {}).get(gp.get("id"), []))
        held[key] = held.get(key, 0) + resident
        if gp.get("enabled"):
            slots = max(0, (gp.get("max_runners") or 0) - resident)
            live[key] = live.get(key, 0) + slot_rate(prices, gp.get("flavor"), gp.get("extra_specs")) * slots
    for pl in doc["pools"]:
        if doc["hosts"][pl["host"]]["class"] == "rented" and (pl.get("enabled", True) or pl.get("meter_disabled")):
            slots = max(0, pl["max"] - held.get(pl["name"], 0))
            want[pl["name"]] = slot_rate(prices, pl["flavor"], pl.get("extra_specs", {})) * slots
    return sum(max(want.get(k, 0), live.get(k, 0)) for k in set(want) | set(live))


def meter(c, repo, doc, path, state_path, dry=False):
    service(c, doc, dry)
    now, failure, receipt_read = time.time(), None, False
    state, pools, instances, runners = {}, None, None, None
    try:
        state = read(state_path, {})
        if not isinstance(state, dict):
            raise ValueError("meter receipt is not an object")
        receipt_read = True
        burst = peer(c, "burst", "lib/burst.py")
        resources, vms = inventory(doc, now, state.get("resources", {}), state.get("at"))
        updated = account(burst, state, resources, now, doc["money"]["priced"])
        api = c.garm_api(doc)
        _, pools, _ = c.garm_read(api, doc)
        instances = {p["id"]: api.instances(p["id"]) for p in pools}
        read_runners, why = c.runners_of(doc["repository"], complete=True)
        if why:
            raise ValueError("runners unread: %s" % why)
        runners = read_runners
        spent = burst.month_spend(updated["ledger"], now)
        limit = allowance(burst, updated["ledger"], doc["money"]["ceiling_usd_month"], now)
        # Residents keep their tail reservation. Every slot that can admit before the next
        # tick also needs a full 90-minute compute/storage/address reservation: a later
        # closure preserves busy jobs, so one minute's cost cannot bound their spend. The reservation is
        # held against the month's ceiling alone: a day's slice may be smaller than it, and a day's
        # overrun is only its busy tails, which the next slice takes in.
        ceiling = doc["money"]["ceiling_usd_month"]
        reserve = tails(doc["money"]["usd_hour"], resources, vms) * 1.5
        reserve += admission(with_plain(doc, path), pools, instances, {vm["name"] for vm in vms}) * 1.5
        # NaN-safe: anything but a clear margin closes. A budget closure holds for the rest of the
        # UTC day ("the next day enables them"); a closure from a failed read is not latched.
        today = dt.datetime.fromtimestamp(now, dt.timezone.utc).date().isoformat()
        closed = not (spent < limit and spent + reserve < ceiling) or updated.get("closed_day") == today
        if closed:
            updated["closed_day"] = today
        updated.update(spent=spent, limit=limit, closed=closed, vms=vms, error=None)
        if not dry:
            save(state_path, updated)  # a failed apply cannot lose already billed seconds
    except Exception as e:   # cq: broad-except any read or judgement the meter cannot make closes rent
        failure, closed = "%s: %s" % (e.__class__.__name__, e), True
        updated = dict(state if isinstance(state, dict) else {}, error=failure, closed=True)
    if not dry:
        signal.alarm(0)   # the read budget is spent: never cut a closure or a reopening's writes short
    try:
        # A receipt that would not read is never written over: the file mark alone records the closure.
        doc = toggle(c, repo, path, doc, closed, dry, updated if receipt_read else None, state_path, pools)
    except Exception as e:   # cq: broad-except a closure that fails in any way is reported below
        if not closed:
            if not dry:   # it may have failed before, between or after GARM's writes: GARM says which
                updated.update(closed=rent_off(c, doc, path), error="rent reopening incomplete: %s" % e)
                save(state_path, updated)
            raise
        # A closure that could not disable every rented pool is no completed bill: the idle
        # deletions below still run, and complete_at stays as it was (the desk's meter alarm).
        closure = "rent closure incomplete: %s" % e
        failure = "%s; %s" % (failure, closure) if failure else closure
        updated.update(error=failure, closed=rent_off(c, doc, path))
    if failure and receipt_read and not dry:
        try:
            save(state_path, updated)   # the desk's alarm names this tick's cause; no complete_at
        except (OSError, ValueError) as e:
            failure = "%s; receipt unsaved: %s" % (failure, e)   # a full disk: the deletions below still run
            print(failure)
    if closed and instances is not None and runners is not None:
        for p in rented_now(doc, pools, path):
            if p["id"] in instances:
                for inst in instances[p["id"]]:
                    name = inst.get("name")
                    runner = next((r for r in runners if r["name"] == name), None)
                    if runner and runner.get("busy") is False and runner.get("status") == "online" and not dry:
                        # GARM's default delete refuses a runner that picked up a job since our
                        # read (doc/pools-and-scaling.md); no force/bypass flags are sent. A refusal
                        # is expected, never a failed tick: the next tick asks again.
                        try:
                            api.call("DELETE", "/instances/" + urllib.parse.quote(name, safe=""))
                        except garm.ApiError as e:
                            print("idle %s kept: %s" % (name, e))
    if not failure and not dry:
        updated["complete_at"] = now
        save(state_path, updated)
        keep_last_good(path, doc)
    print(json.dumps({k: updated.get(k) for k in ("at", "spent", "limit", "closed", "error")}, sort_keys=True))
    return 3 if failure else 0


def last_good(path):
    return Path("%s.meter-last" % path)


def keep_last_good(path, doc):
    """The pools file a whole tick ran on, for close_unread_file(); failing to keep it fails no tick."""
    try:
        same = read(last_good(path)) == doc
    except (OSError, ValueError, RecursionError):
        same = False   # absent or damaged: written again
    try:
        if not same:
            save(last_good(path), doc)
    except (OSError, ValueError) as e:
        print("last good pools file not kept: %s" % e)


def forget_disarmed(c, doc, path):
    """A pools file that reads and does not arm the meter on this host drops the armed copy an earlier tick kept:
    close_unread_file() takes its arm and host from that copy, and would write GARM for a meter since disarmed."""
    if in_session(c) or armed_here(c, doc):
        return
    try:
        last_good(path).unlink(missing_ok=True)
    except OSError as e:
        print("last good pools file not dropped: %s" % e)


def close_from(c, repo, doc, path, why):
    """Close rent in GARM by DOC, the pools file at PATH or its last good copy; the receipt, where one can be kept,
    names what it closed."""
    service(c, doc, False)
    lock = receipt = None
    try:
        try:
            state = Path(doc["money"]["state_dir"])
            state.mkdir(parents=True, exist_ok=True)   # the first tick of all may be this one
            lock = (state / "meter.lock").open("a")
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            receipt = dict(read(state / "meter.json", {}), closed=False, error=str(why))   # not closed yet
            save(state / "meter.json", receipt)
        except BlockingIOError:
            raise
        except (OSError, KeyError, ValueError, TypeError, RecursionError):
            receipt = None   # no receipt to keep: the closure still runs
        def record(name):
            if receipt is not None:
                receipt["meter_closed"] = sorted(set(receipt.get("meter_closed", [])) | {name})
                save(state / "meter.json", receipt)
        c.garm_plan(repo, doc, doc["repository"], write=True, budget="close", on_closed=record, path=path)
        if receipt is not None:
            try:
                save(state / "meter.json", dict(receipt, closed=True))
            except (OSError, ValueError) as e:
                print("receipt unsaved: %s" % e)
    finally:
        if lock:
            lock.close()


def close_unread_file(c, repo, path, why, doc=None):
    """The pools file is refused (WHY): close rent in GARM from the last one a tick ran on, and always raise. DOC is
    the file itself where it read and only the checkout beside it did not: it goes first (the first tick has no copy
    yet), and the copy after it where it arms this host and still cannot close (a misspelled repository).
    The file on disk is never written: the receipt's meter_closed reopens the pools."""
    said, sources = [str(why)], [("the pools file", doc)] if doc else []
    if not doc or (armed_here(c, doc) and os.path.lexists(last_good(path))):
        sources.append(("the last good pools file", None))
    for source, known in sources:
        try:
            close_from(c, repo, known or c.garm_doc(str(last_good(path))), path, why)
        except Exception as e:   # cq: broad-except a closure that fails in any way is reported beside its cause
            said.append("rent not closed from %s: %s" % (source, e))
            if isinstance(e, BlockingIOError):
                break   # another tick holds the lock and does this one's work
        else:
            raise c.Unreadable("%s; rent closed from %s" % ("; ".join(said), source))
    raise c.Unreadable("; ".join(said))


def close_unrecorded(c, repo, doc, path, why):
    """No receipt can be kept (WHY), so nothing can be billed: close rent, the file's marks alone recording it.
    Where the file will not write either, the raise says so, and an attended `--garm apply` reopens the pools."""
    try:
        toggle(c, repo, path, doc, True, False)
    except Exception as e:   # cq: broad-except a closure that fails in any way is reported beside its cause
        raise c.Unreadable("CI meter state unusable: %s; rent closure incomplete: %s" % (why, e)) from None


def run(c, repo, doc, path, verb, dry, seed=None):
    """One receipt/lock for the meter, another for the desk. Dry runs write neither."""
    service(c, doc, dry, verb)
    lock = state = None
    def overdue(signum, frame):
        raise Overdue("meter read budget expired: close rent")
    old_alarm = None
    try:
        try:
            state = Path(doc["money"]["state_dir"])
            if not dry:
                state.mkdir(parents=True, exist_ok=True)
                lock = (state / (verb + ".lock")).open("a")
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise   # another tick holds the lock and does this one's work
        except (OSError, KeyError, TypeError) as e:
            if verb == "meter" and not dry:
                close_unrecorded(c, repo, doc, path, e)
            raise
        if verb == "meter":
            if not dry:
                old_alarm = signal.signal(signal.SIGALRM, overdue)
                signal.alarm(45)
            return meter(c, repo, doc, path, state / "meter.json", dry)
        import garm_desk
        return garm_desk.tick(c, repo, doc, state, verb, dry, seed)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, csv.Error, garm.ApiError, garm.PoolsError,
            subprocess.SubprocessError, Overdue) as e:
        raise c.Unreadable("CI %s unread: %s" % (verb, e)) from None
    finally:
        if old_alarm is not None:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old_alarm)
        if lock:
            lock.close()
