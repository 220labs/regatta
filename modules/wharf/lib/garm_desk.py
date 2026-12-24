"""Complete GitHub snapshots, CI alarms, and the weekly pool fit (read before judging).

Fit is advice: no tag is removed or added here. Its green p90 uses load.py's interpolated
percentile; failures use since_cap60.py's denominator (every job that ran, cancellations included).
"""
import csv
import datetime as dt
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time
import urllib.request

import garm
import garm_meter as meter

GARM_ALARMS = ("pool-drift:", "runner-drift:", "carrier:", "fixed-half:", "vm:", "cloud-silent")


def pages(c, path, key):
    rows, expected = [], None
    for page in range(1, 501):
        ok, obj = c.gh_read(path + ("&" if "?" in path else "?") + "per_page=100&page=%d" % page)
        if not ok or not isinstance(obj, dict) or not isinstance(obj.get(key), list):
            raise c.Unreadable("GitHub %s unread" % key)
        total = obj.get("total_count")
        if type(total) is not int or total < 0 or (expected is not None and expected != total):
            raise c.Unreadable("GitHub %s changed while paging" % key)
        expected = total
        rows += obj[key]
        if any(not isinstance(r, dict) or not r.get("id") for r in rows) or len({r["id"] for r in rows}) != len(rows):
            raise c.Unreadable("GitHub %s has incomplete or duplicate rows" % key)
        if len(rows) == total:
            return rows
        if len(rows) > total or not obj[key]:
            break
    raise c.Unreadable("GitHub %s ended before total_count" % key)


SEARCH_MAX = 1000   # GitHub serves at most this many runs for one filtered list, whatever total_count says


def open_runs(c, path):
    """A status= list of runs, read to its last page. GitHub's count for one runs a row or two ahead of the rows it
    serves (a quarter of single-page reads, 2026-12-23), so it ends by page, never by rows matching the count."""
    rows = {}
    for page in range(1, SEARCH_MAX // 100 + 1):
        ok, obj = c.gh_read(path + "&per_page=100&page=%d" % page)
        got = obj.get("workflow_runs") if ok and isinstance(obj, dict) else None
        total = obj.get("total_count") if isinstance(got, list) else None
        if type(total) is not int or total < 0:
            raise c.Unreadable("GitHub workflow_runs unread")
        if total > SEARCH_MAX:
            raise c.Unreadable("GitHub holds over %d open runs in one list: it serves no more" % SEARCH_MAX)
        if any(not isinstance(r, dict) or not r.get("id") for r in got):
            raise c.Unreadable("GitHub workflow_runs has incomplete rows")
        rows.update((r["id"], r) for r in got)
        # A full page may have a next one the count does not say yet.
        if not got or (len(got) < 100 and page * 100 >= total):
            break
    return list(rows.values())


def created(a, b):
    return "created=%s..%s" % tuple(dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                                    for t in (a, b))


def windows(c, slug, a, b):
    """created= windows covering [a, b], each holding at most SEARCH_MAX runs (halved until it does)."""
    ok, obj = c.gh_read("repos/%s/actions/runs?%s&per_page=1&page=1" % (slug, created(a, b)))
    total = obj.get("total_count") if ok and isinstance(obj, dict) else None
    if type(total) is not int or total < 0:
        raise c.Unreadable("GitHub workflow_runs unread")
    if total <= SEARCH_MAX:
        return [created(a, b)]
    if b - a <= 60:
        raise c.Unreadable("GitHub holds over %d runs in one minute: the fit cannot read them all" % SEARCH_MAX)
    mid = a + (b - a) // 2
    return windows(c, slug, a, mid) + windows(c, slug, mid, b)


# A run that moves between queued and in_progress while the five are listed may be in none: those two are listed again.
OPEN_RUNS = tuple("status=" + s for s in ("queued", "in_progress", "waiting", "requested", "pending", "queued", "in_progress"))


def jobs(c, slug, queries=OPEN_RUNS):
    found, seen = {}, set()
    for query in queries:
        path = "repos/%s/actions/runs?%s" % (slug, query)
        for run in open_runs(c, path) if query.startswith("status=") else pages(c, path, "workflow_runs"):
            if run["id"] in seen:
                continue
            seen.add(run["id"])
            for j in pages(c, "repos/%s/actions/runs/%s/jobs?filter=all" % (slug, run["id"]), "jobs"):
                found[j["id"]] = j
    return list(found.values())


# The fit's samples are gathered a little each desk tick, never in one weekly bulk read: a week of this
# repo's runs is 7,000+ jobs calls, past the hourly rate limit the meter and desk share and the unit's hour.
FIT_LAG = 26 * 3600     # a run is read once, this long after its creation: p90 queue waits have reached 6.5 h,
                        # and GitHub ends a job still queued after a day. One unfinished even then is lost.
FIT_STEP = 600          # at most this many seconds of runs a tick: a catch-up stays a bounded share of the limit
FIT_KEEP = 9 * 86400    # rows older than this leave the store (the fit judges FIT_LAG plus seven days back)
FIT_STALE = 3600        # the fit refuses a store the desk has not advanced for this long past FIT_LAG


def samples(doc, found):
    rows = {}
    for j in found:
        pool = owner(doc, j.get("runner_name") or "")
        suite = re.search(r"suite \(([^,)]+)", j.get("name", ""))
        if pool is not None and suite and j.get("started_at") and j.get("completed_at"):
            rows[str(j["id"])] = {"pool": pool, "suite": suite[1], "created": meter.epoch(j["created_at"]),
                                  "seconds": meter.epoch(j["completed_at"]) - meter.epoch(j["started_at"]),
                                  "conclusion": j["conclusion"]}
    return rows


def collect(c, slug, doc, directory, now, dry):
    """Add one bounded window of settled runs past the store's cursor to fit's rolling store.
    Returns why a read failed (the cursor stays, so the next tick reads that window again), else None."""
    path = directory / "fit-rows.json"
    store = meter.read(path, {"through": None, "rows": {}})
    a = store["through"]
    if a is not None:
        a = max(a, now - FIT_KEEP)   # after a long stop: nothing older could be kept
    b = now - FIT_LAG if a is None else min(now - FIT_LAG, a + FIT_STEP)
    if a is not None and b > a:
        try:
            store["rows"].update(samples(doc, jobs(c, slug, windows(c, slug, a, b))))
        except c.Unreadable as e:
            return str(e)
    store["through"] = max(b, a or b)
    store["rows"] = {k: r for k, r in store["rows"].items() if r["created"] >= now - FIT_KEEP}
    if not dry:
        meter.save(path, store)
    return None


def gather(c, slug, doc, directory, now, dry, state):
    """collect(), its failure noted in STATE: a read or a store that fails is no alarm and stops no tick."""
    try:
        why = collect(c, slug, doc, directory, now, dry)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, subprocess.SubprocessError,
            c.Unreadable) as e:
        why = "fit's samples: %s: %s" % (e.__class__.__name__, e)
    if why:
        state["fit_why"] = why[:200]
    else:
        state.pop("fit_why", None)


def stored(c, directory, now):
    store = meter.read(directory / "fit-rows.json", {"through": None, "rows": {}})
    if store["through"] is None or now - store["through"] > FIT_LAG + FIT_STALE:
        raise c.Unreadable("fit's samples are stale: the desk has not read GitHub's settled runs (fit-rows.json)")
    return list(store["rows"].values())


def metrics_token(c, doc):
    """GARM's /metrics takes only a token carrying ReadMetrics (`garm-cli metrics-token create`), never the
    admin login's: GARM_METRICS_JWT, else controller.metrics_token's reference under wharf/garm-secrets/."""
    token = os.environ.get("GARM_METRICS_JWT")
    ref = doc["controller"].get("metrics_token")
    if not token and ref:
        token = (Path(c.common.CONFIG) / "wharf" / "garm-secrets" / ref["secret"]).read_text(encoding="utf-8").strip()
    if not token:
        raise ValueError("no metrics token: set controller.metrics_token (garm-cli metrics-token create)")
    return token


def health(api, token):
    req = urllib.request.Request(api.url + "/metrics", headers={"Authorization": "Bearer " + token})
    try:
        with urllib.request.urlopen(req, timeout=20) as response:  # noqa: S310 — configured controller
            raw = response.read().decode()
    except (http.client.HTTPException, UnicodeDecodeError) as e:
        raise ValueError("GARM's metrics unread: %s" % e) from None
    values = re.findall(r"^garm_health(?:\{[^\n]*\})?\s+([0-9.]+)(?:\s|$)", raw, re.M)
    if not values or any(float(v) != 1 for v in values):
        raise ValueError("GARM's metrics report no healthy controller")


def drift_group(line):
    """The pool a runner-drift line names (its file prefix or GARM's id), else `outside` for a runner GARM
    and outside_garm both lack."""
    rest = re.sub(r"^runner \S+ ?", "", line)
    found = re.match(r"\((?:pool |kept outside GARM, as pool )([^)]+)\)", rest) or re.search(r"pool (\S+?),", rest)
    return found[1] if found else "outside"


def online(c, doc, pl, runners, by_pool, labels=()):
    """How many online runners carrying LABELS pool row PL has: GARM's, by their pool id label, and those outside it."""
    n = 0
    for r in runners:
        pid = next((s.split("=", 1)[1] for s in c.labels_of(r) if s.startswith("runner-pool-id=")), None)
        outside = any(r["name"].startswith(o["prefix"]) and o["pool"] == pl["name"] for o in doc.get("outside_garm", []))
        n += (r.get("status") == "online" and (by_pool.get(pid) == pl["name"] or outside)
              and garm.lowered(labels) <= garm.lowered(c.labels_of(r)))
    return n


def notices(c, doc, pools, controller, runners, queued, routed, caps, state, receipt, now, repo_info=None):
    out = []
    def add(key, body, loud=True, label="stall"):
        out.append({"key": key, "body": body, "loud": loud, "label": label if loud else "bug"})
    if not doc["money"].get("armed"):
        state.pop("armed_since", None)
    elif receipt.get("unread"):
        add("meter-silent", "GARM's meter receipt does not read: %s" % receipt["unread"])
    elif now - max(receipt.get("complete_at", 0), state.setdefault("armed_since", now)) >= 300:
        add("meter-silent", "GARM's meter has not completed a bill in five minutes" +
            (": %s" % receipt["error"] if receipt.get("error") else ""))
    # Only this month's bill counts: a disarmed or stopped meter leaves the old month's total standing.
    if (receipt.get("spent", 0) >= doc["money"]["ceiling_usd_month"] * .8
            and receipt.get("at", 0) >= meter.start_of(now, month=True)):
        add("budget-80", "CI rent has reached 80 percent of the monthly ceiling", label="budget")
    if state.get("garm_low") is not None and now - state["garm_low"] >= 300:
        add("garm-silent", "GARM's API or metrics have been silent for five minutes (%s)" % state.get("garm_why", "unread"))
    if pools is not None:
        # This tick read the pools file long before GARM: a meter toggle between the two reads as drift once.
        # Only drift the last judged tick saw too is filed.
        drift, before = garm.plan(doc, pools, repo_info, controller), state.get("drift", [])
        lines = {}
        for line in garm.plan_lines(drift) if drift else []:   # one pool's change may be staged in several lines
            lines.setdefault("pool-drift:" + line.split(":", 1)[0], []).append(line)
        for key, some in lines.items():
            if key in before:
                add(key, "\n".join(some), False)
        state["drift"] = sorted(lines)
        # One quiet bug per pool, never one per runner: GARM's runners are ephemeral.
        drifting = {}
        for line in garm.runner_drift(doc, pools, runners, routed):
            drifting.setdefault(drift_group(line), []).append(line)
        for group, lines in sorted(drifting.items()):
            add("runner-drift:" + group, "\n".join(lines), False)
    # A pool the meter closed still carries its labels, since it reopens by itself.
    for line in garm.checks(garm.reopened(doc), routed, caps):
        add("carrier:" + line, line)
    by_pool = {p["id"]: p.get("runner_prefix") for p in pools or []}
    fixed = [p for p in doc["pools"] if pools is not None and doc["hosts"][p["host"]]["class"] == "fixed"
             and garm.enabled(p) and not garm.canary(p)]
    # Down with no job queued files nothing, but recovers nothing either (deliver()). Judged by the pool's own tags: a
    # runner online without one of them serves no job that asks it, which is what the alarm below counts.
    state["half"] = sorted(p["name"] for p in fixed
                           if online(c, doc, p, runners, by_pool, garm.tags_of(p)) * 2 <= p["max"])
    # One loud issue per label set, never one per job: a backlog (a budget closure at peak) pages once.
    unserved, waiting, idling = {}, {}, {}
    # The file's share labels too: a lane moved to a hosted image leaves the jobs already queued on the old one waiting.
    asked = [*routed, doc["share_labels"]]
    for job in queued:
        if not any(garm.lowered(row) <= garm.lowered(job.get("labels")) for row in asked):
            continue
        fits = [p for p in doc["pools"] if garm.pool_job(job, p)]
        labels = ",".join(sorted(garm.lowered(job.get("labels"))))
        # With no pool carrying the share (before S9's first), runners outside GARM serve it, as R2 has it.
        if garm.carrying(doc) and not any(p.get("enabled", True) or p.get("meter_disabled") for p in fits):
            unserved.setdefault(labels, []).append(str(job["id"]))
        age = now - meter.epoch(job["created_at"])
        if age >= 900:
            waiting.setdefault(labels, []).append(str(job["id"]))
        idle = [r for r in runners if r.get("status") == "online" and r.get("busy") is False and
                garm.lowered(job["labels"]) <= garm.lowered(c.labels_of(r))]
        if age >= 300 and idle:
            idling.setdefault(labels, []).append(str(job["id"]))
        for pl in fits:
            if pl in fixed and online(c, doc, pl, runners, by_pool, job["labels"]) * 2 <= pl["max"]:
                add("fixed-half:" + pl["name"], "Fixed pool %s is half down beside a queue" % pl["name"])
    for labels, ids in sorted(unserved.items()):
        add("unserved:" + labels, "No pool carries [%s]; jobs waiting: %s" % (labels, ", ".join(ids)))
    for labels, ids in sorted(waiting.items()):
        add("queue:" + labels, "Jobs asking [%s] have queued at least 15 minutes (rent on or capped): %s"
            % (labels, ", ".join(ids)))
    # A one-job runner is idle for a moment before its job: only a label set the last tick saw too is filed.
    before, state["idle"] = state.get("idle", []), sorted(idling)
    for labels, ids in sorted(idling.items()):
        if labels not in before:
            continue
        add("idle:" + labels, "Jobs asking [%s] queued five minutes beside an idle carrier: %s"
            % (labels, ", ".join(ids)), False)
    return list({n["key"]: n for n in out}.values())


def percentile(values, p):
    values = sorted(values)
    k = (len(values) - 1) * p
    i = int(k)
    return values[i] + (values[min(i + 1, len(values) - 1)] - values[i]) * (k - i)


def fit(doc, rows, heavy, now):
    groups, report = {}, []
    for r in rows:
        if now - FIT_LAG - 7 * 86400 <= float(r["created"]) <= now:
            groups.setdefault((r["pool"], r["suite"]), []).append(r)
    # A baseline with no samples switches the failure rule off, so each suite takes its own: the first fixed pool, by
    # enabled then priority, that ran it. A canary asks a label no check does and is none.
    fixed = sorted((p for p in doc["pools"] if doc["hosts"][p["host"]]["class"] == "fixed" and not garm.canary(p)),
                   key=lambda p: (garm.enabled(p), p["priority"]), reverse=True)
    for pool in doc["pools"]:
        eligible = True
        for suite in sorted(set(heavy) | {s for p, s in groups}):
            values = groups.get((pool["name"], suite), [])
            green = [float(v["seconds"]) for v in values if v["conclusion"] == "success"]
            base = next((groups[p["name"], suite] for p in fixed if (p["name"], suite) in groups), [])
            rate = sum(v["conclusion"] == "failure" for v in values) / len(values) if values else None
            fast_rate = sum(v["conclusion"] == "failure" for v in base) / len(base) if base else None
            cap = 6600 if suite.startswith("wharf-runs-queue") else 3600
            slow = suite in heavy and bool(green) and percentile(green, .9) > cap / 2
            bad = rate is not None and fast_rate is not None and rate > 0 and rate >= 2 * fast_rate
            eligible &= (suite not in heavy or len(green) >= 10) and not slow and not bad and (not values or fast_rate is not None)
            report.append({"pool": pool["name"], "suite": suite, "green": len(green),
                           "median": percentile(green, .5) if green else None,
                           "p90": percentile(green, .9) if green else None, "failure_rate": rate,
                           "bug": slow or bad, "recommend": "review tags" if slow or bad else "hold"})
        if eligible:
            report.append({"pool": pool["name"], "recommend": "eligible: ten green samples per heavy id; session may edit tags"})
    return report


def owner(doc, name):
    kept = {o["pool"] for o in doc.get("outside_garm", []) if name.startswith(o["prefix"])}
    pools = kept or {p["name"] for p in doc["pools"] if name.startswith(p["name"] + "-")}
    # A pool's name may extend another's (rent-a, rent-a-spot): the longest is the runner's.
    return max(pools, key=len) if pools and (len(pools) == 1 or not kept) else None


QUEUE_CLEAR = 15   # ticks in a row: waits, idle carriers or a half-down pool that come and go are one issue


def close_issue(ask, number):
    """ask.issue_state()'s close alone, for an issue whose closing comment is already there."""
    book, why = ask.logbook()
    if not book:
        return False, why
    _, _, why = ask.gh_api("PATCH", "/repos/%s/issues/%d" % (book, number), {"state": "closed"})
    return (False, "the closed: %s" % why) if why else (True, None)


def deliver(c, pending, state, dry, state_path=None, held=()):
    if dry:
        print(json.dumps(pending, sort_keys=True))
        return
    # ask imports its same-module helpers from bin, just as ops does. Restore the path afterwards.
    path = c.common.tool("ask")
    if not path:
        raise c.Unreadable("ask absent: CI alarms undelivered")
    old = list(sys.path)
    try:
        sys.path.insert(0, str(Path(path).parent))  # cq: path-load ask's own helpers
        ask = meter.peer(c, "ask")
        sent = state.setdefault("sent", {})
        outbox = state.setdefault("outbox", {})
        # A lost POST still owes reconciliation after the condition clears. Recover its
        # issue first; the ordinary recovery loop below can then close it safely.
        keys = {n["key"] for n in pending}
        clear, commented = state.setdefault("clear", {}), state.setdefault("commented", {})
        # Not alarms of this tick, but no clear tick either: a carrier idle for one tick, a pool down beside no queue.
        seen = keys | {k + n for k, of in (("idle:", "idle"), ("fixed-half:", "half")) for n in state.get(of, [])}
        back = [key for key in seen if key in clear or key in commented]
        for key in back:   # the condition is back: its quiet ticks and its closing comment count from here
            clear.pop(key, None)
            commented.pop(key, None)
        if back:
            meter.save(state_path, state)   # a delivery refused below must not restore the old count
        for key, entry in list(outbox.items()):
            op, since = (entry, None) if isinstance(entry, str) else (entry["op"], entry.get("since"))
            book, why = ask.logbook()
            if not book:
                raise c.Unreadable("CI logbook unread: %s" % why)
            number, why = ask.issue_by_op(book, op, since)
            if why:
                raise c.Unreadable("CI outbox lookup unread: %s" % why)
            if number:
                sent[key] = number
                del outbox[key]
                meter.save(state_path, state)
            elif key not in keys:
                del outbox[key]   # never filed, and its condition has cleared: nothing owed
                meter.save(state_path, state)
        for n in pending:
            if n["key"] in sent:
                continue
            entry = outbox.get(n["key"])
            book, why = ask.logbook()
            if not book:
                raise c.Unreadable("CI logbook unread: %s" % why)
            if not entry:
                # SINCE (taken before the op exists) bounds every later lookup of it to recent issues.
                since = dt.datetime.fromtimestamp(time.time() - 60, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                entry = {"op": hashlib.sha256((n["key"] + str(time.time_ns())).encode()).hexdigest(), "since": since}
                outbox[n["key"]] = entry
                meter.save(state_path, state)
            op, since = (entry, None) if isinstance(entry, str) else (entry["op"], entry.get("since"))
            number, why = ask.issue_open("CI " + n["key"], n["body"], labels=(n["label"],), mention=n["loud"], op=op,
                                         since=since)
            if not number:
                raise c.Unreadable("CI alarm undelivered: %s" % why)
            sent[n["key"]] = number
            outbox.pop(n["key"], None)
            meter.save(state_path, state)
        for key in list(sent):
            # A condition this tick could not read stays open: never a recovery from a missing read.
            unverified = (state.get("garm_low") is not None and key.startswith(GARM_ALARMS)) or key.startswith(tuple(held))
            if key not in seen and not key.startswith("fit:") and not unverified:
                if key.startswith(("queue:", "idle:", "fixed-half:", "unserved:")):   # seen only beside a queued job
                    clear[key] = clear.get(key, 0) + 1
                    if clear[key] < QUEUE_CLEAR:
                        continue
                if commented.get(key) == sent[key]:   # only the close was refused last time
                    ok, why = close_issue(ask, sent[key])
                else:
                    ok, why = ask.issue_state(sent[key], "closed", "CI desk: this condition has cleared on a complete snapshot.")
                if not ok and (why or "").startswith("the closed:"):
                    commented[key] = sent[key]
                    meter.save(state_path, state)
                if not ok and re.search(r"\bHTTP (301|404|410)\b", why or ""):
                    if re.search(r"\bHTTP 404\b", why):
                        # A private logbook also returns 404 when access is lost. Keep the
                        # recovery owed unless the same credentials can still read its repo.
                        book, book_why = ask.logbook()
                        if not book:
                            raise c.Unreadable("CI recovery undelivered: %s; logbook unread: %s" % (why, book_why))
                        status, _, book_why = ask.gh_api("GET", "/repos/" + book)
                        if status != 200 or book_why:
                            raise c.Unreadable("CI recovery undelivered: %s; logbook unread: %s"
                                               % (why, book_why or "HTTP %s" % status))
                    # The issue is gone from a readable repo, explicitly deleted (410), or moved to another repo (301).
                    print("CI recovery dropped: %s (issue %s): %s" % (key, sent[key], why))
                elif not ok:
                    raise c.Unreadable("CI recovery undelivered: %s" % why)
                del sent[key]
                clear.pop(key, None)
                commented.pop(key, None)
                meter.save(state_path, state)
    finally:
        sys.path[:] = old


def meter_receipt(directory, held):
    """The meter's receipt; one that does not read is an alarm of its own, and holds the budget's recovery."""
    try:
        receipt = meter.read(directory / "meter.json", {})
        if isinstance(receipt, dict):
            return receipt
        why = "not an object"
    except (OSError, ValueError, RecursionError) as e:
        why = "%s: %s" % (e.__class__.__name__, e)
    held.append("budget-80")
    return {"unread": why}


def floor_stale(doc, state, held, now):
    """Whether the floor's receipt is five minutes old, or has not read for five minutes. It is root-owned: copied
    locally, or read over its configured SSH alias. Staleness is a controller failure, never evidence that runners
    disappeared."""
    floor = doc["money"]["floor_state"]
    try:
        if doc["money"].get("floor_ssh"):
            p = subprocess.run(["ssh", "-oBatchMode=yes", "-oConnectTimeout=10", "--", doc["money"]["floor_ssh"],
                                "stat -c %Y -- " + shlex.quote(floor)], stdin=subprocess.DEVNULL, capture_output=True,
                               text=True, check=True, timeout=20)
            observed = float(p.stdout)
        else:
            meter.read(floor)
            observed = Path(floor).stat().st_mtime
    except (OSError, ValueError, subprocess.SubprocessError):
        # One lost SSH call is no failure of the floor's: five minutes of them are, and none is a recovery.
        held.append("floor-stale")
        return now - state.setdefault("floor_low", now) >= 300
    state.pop("floor_low", None)
    return now - observed >= 300


def tick(c, repo, doc, directory, verb, dry, seed):
    now, slug = time.time(), doc["repository"]
    if verb != "fit":   # the fit judges its own store, and a week's report hangs on no read it does not use
        # No alarm, not even a controller alarm, may derive from a partial GitHub snapshot.
        runners, why = c.runners_of(slug, complete=True)
        if why:
            raise c.Unreadable(str(why))
        all_jobs = jobs(c, slug)
        routed, caps = c.garm_routed(repo, slug, landed=True)
    state_path = directory / (verb + ".json")
    state = meter.read(state_path, {})
    held = []   # alarm prefixes this tick could not read: none of them recovers
    if verb == "fit":
        rows = stored(c, directory, now)
        if seed:
            with open(seed) as src:
                rows += list(csv.DictReader(src))
        raw, present = c._read_ci_blob(repo, "linux-fast.json", ref=c.garm_main_ref(repo), strict=True)
        if not present or not raw:
            raise c.Unreadable("fit requires the heavy suite ids")
        heavy = json.loads(raw)["suites"]
        result = fit(doc, rows, heavy, now)
        pending = [{"key": "fit:%s:%s" % (r["pool"], r["suite"]), "body": json.dumps(r), "label": "bug", "loud": False}
                   for r in result if r.get("bug")]
        # A fit bug absent this week is forgotten here (its issue stays for the owner): a later week's
        # recurrence files again.
        now_keys = {n["key"] for n in pending}
        state["sent"] = {k: v for k, v in state.get("sent", {}).items() if not k.startswith("fit:") or k in now_keys}
        print(json.dumps(result, sort_keys=True))
    else:
        pools, controller, repo_info, known = None, None, None, None
        try:
            api = c.garm_api(doc)
            repo_info, pools, controller = c.garm_read(api, doc)
            # Instance reads are GARM's too: an outage here keeps the GitHub alarms below.
            known = {i.get("name") for p in pools for i in api.instances(p["id"])}
            health(api, metrics_token(c, doc))
            state.pop("garm_low", None)
            state.pop("garm_why", None)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, garm.ApiError, c.Unreadable) as e:
            if isinstance(e, (KeyError, TypeError, AttributeError)):
                pools = known = None   # a row of no known shape: judge nothing by the list that holds it
            state.setdefault("garm_low", now)
            state["garm_why"] = "%s: %s" % (e.__class__.__name__, str(e)[:200])
        receipt = meter_receipt(directory, held)
        pending = notices(c, doc, pools, controller, runners, [j for j in all_jobs if j["status"] == "queued"], routed, caps, state, receipt, now, repo_info)
        stale = floor_stale(doc, state, held, now)
        if stale:
            pending.append({"key": "floor-stale", "body": "Fixed floor receipt is unread or five minutes stale: controller failure", "loud": True, "label": "stall"})
        vms = []
        if known is not None:
            m, armed = doc["money"], doc["money"].get("armed") is True
            projects = {pv["project_id"] for pv in doc["providers"].values() if pv["kind"] == "gcp"}
            if armed:   # a disarmed meter's receipt is no word on what runs now
                projects |= meter.live_projects(receipt.get("resources")) - set(m.get("infrastructure_projects") or ())
            # The project of each VM an open alarm names is read until it closes, though neither the file nor a readable
            # receipt names it any more: a project left unread would pass for a recovery.
            open_keys = {*state.get("sent", {}), *state.get("outbox", {})}
            named = {k: p for k, p in state.get("vm_projects", {}).items() if k in open_keys}
            projects |= set(named.values()) - set(m.get("infrastructure_projects") or ())
            try:
                vms = [dict(vm, project=project) for project in sorted(projects) for vm in meter.cloud(project, "instances")]
                state.pop("cloud_low", None)
            except (OSError, ValueError, subprocess.SubprocessError) as e:
                held += ["vm:", "cloud-silent"]
                # An armed meter closes rent on the same unread inventory, and its silence alarms; a disarmed one says
                # nothing, and no orphan would ever be named.
                if now - state.setdefault("cloud_low", now) >= 300 and not armed:
                    pending.append({"key": "cloud-silent", "body": "The rented projects' VMs have not read for five "
                                    "minutes, so no orphan can be named: %s" % str(e)[:200], "loud": True, "label": "stall"})
            if vms:
                # GARM records a runner before its VM exists: a name absent from the first read may be one
                # made since. Only a VM absent from both reads is an orphan.
                try:
                    known |= {i.get("name") for p in pools for i in api.instances(p["id"])}
                except (OSError, ValueError, garm.ApiError):
                    vms = []
                    held.append("vm:")
            for vm in vms:
                if vm["name"] not in known or now - meter.epoch(vm["creationTimestamp"]) > 5400:
                    named["vm:" + vm["name"]] = vm["project"]
                    pending.append({"key": "vm:" + vm["name"], "body": "Rented VM absent from GARM or older than 90 minutes: " + vm["name"], "loud": True, "label": "stall"})
            state["vm_projects"] = named
    if not dry:
        meter.save(state_path, state)   # the outage clocks outlive an alarm that is refused below
    deliver(c, pending, state, dry, state_path, held)
    if not dry:
        meter.save(state_path, dict(state, at=now))
        if verb == "desk":
            deadman = c.common.tool("deadman")
            if not deadman:
                raise c.Unreadable("deadman absent: CI desk tick not pinged")
            subprocess.run([sys.executable, str(deadman), "ping", doc["money"]["yard"]],
                           env=dict(os.environ, DEADMAN_HOST=doc["money"]["yard"]), stdin=subprocess.DEVNULL, check=True, timeout=30)
    if verb == "desk":
        # After the alarms and the ping, so it withholds neither; the weekly fit refuses a store left stale.
        gather(c, slug, doc, directory, now, dry, state)
        if not dry:
            meter.save(state_path, dict(state, at=now))
    return 0
