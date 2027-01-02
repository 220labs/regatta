"""careen — the rule that rolls the cloud agent nodes one a night in the quiet hours (lighthouse's `bin/careen`;
docs/node-autoscale-2026-12-26.md). Pure: the config, the readings, the ledger's rows and the time go in; each node's
phase, the moves and every refusal come out. It reads nothing, writes nothing and calls no cloud. Python 3.9, stdlib only,
bar the core's word for which host a builder row belongs to.

The readings, one object:
  switches  `dispatch host --json` as it prints it. It counts only with `home` true and `offline` and `unreadable` null:
            a busy clone answers from its last copy, so any other answer moves nothing. An off is careen's where its
            record holds the marker as `why` and `marked` true, which dispatch writes on a program's off alone
  hosts     `dispatch-queue hosts get` as it prints it; a row is judged by its own `at`
  groups    {node: {stable, status, target, started}}: the instance group of one (`target` RUNNING or STOPPED, what the
            group was asked for; `started` the instance's last start, epoch); null where it did not read
  probes    {node: {at, boot, clis, logins, stray, bloat, floor}}: one ssh read of the node (`boot` and `at` epochs;
            `clis` the agent CLIs alive; `logins` those signed in; `stray` the cores ended runs' units burn, `df`
            {total_gb, used_gb, free_gb} the root disk, which a roll's proof needs both, `bloat` GB and `floor` the lowest cap reef may set, each absent where unread); null where ssh did not answer. One with
            no `at`, dated ahead or older than `row_max_min` did not answer either
  queue     `dispatch-queue list --all --json` as it prints it, which `demand` alone reads: no move goes by it yet

The ledger's rows ({at, node, event, …}, oldest first), which `fold` reads:
  lease       a drain begins. This row, `cleaning` and `recreate` are written BEFORE their act. After a crash between the
              two a lease is called off, a cleaning is done again while the node reads empty, and a recreation waits out
              `boot_max_min`, is held with its alarm, then lifts with its age kept: the old boot still proves healthy
  sample      one reading of a draining node: `rows` {row: [at, what holds it or ""]}, `cli` [at, the same]
  cleaning    the node read empty and its cleaning starts; the first of a roll times it
  recreate    {stray, df} the group is told to recreate the node; the last readings of the boot that ends here (G2)
  passed      {boot, stray, df, bloat} its proof passed (`boot` null takes it back: a later one failed). Written BEFORE the lift: where the lanes then read open, the roll
              ends as `rolled` from this row, never by a second proof that work taken since the lift would fail
  rolled      {boot} its proof passed and its lanes are on: the clean's age runs from here (`cleaned_at`), never from a boot
  failed      {boot, why, disarmed} its proof failed, or a disarm held it unproved (`disarmed` true). A `why` that holds
              "ended runs'", or none at all, is a failure on that CPU, which `new_work` goes by. Written AFTER the lanes' off with no end, as `rolled`, `called-off` and `lifted` are
              written after their switch: after a crash between the two the same move is planned
              again where the readings still say the same
  called-off  the drain ended with nothing done; `miss` true where the node was not empty in time
  lifted      a failed roll ended without a clean and a proof: the node keeps its age
  Any row may carry `sessions` [{row, session, started, state}], the runs seen from the lease on (G3).
  proved, unproved   the first four reads passed, or failed and alarmed, for the boot in `boot`, outside a roll
"""
import datetime as dt
import re
import zoneinfo

import find_core
from burst import ACCOUNT, INSTANCE, NAME, PROJECT, ZONE, number, whole

find_core.require()
from login_road import split_builder_row  # noqa: E402

DAY = 86400
LANES = ("builds", "finishes")
URGENT = ("force", "high", "normal", "low")   # dispatch-queue's priorities, the words of a row's `waits`
REFUSED_S = 3600   # s: how long a host's refusal at a start keeps the entry off it where the queue names no end
SKEW = 60          # s: how far a node's clock may stand from the desk's
SAME_BOOT = 120    # s: two boot times this near are one boot (the cloud's start, then the kernel's own)
MISSES = 3         # the drain not empty in time that alarms (R7)
ENDED = "ended runs'"   # how each reason of a proof that failed on their CPU begins: `fold` knows it by that
BARS = {
    "recycle_days": 6,       # the age a node is due at, so its night falls inside G1's 8 days
    "drain_max_h": 6,        # a node not empty by then is called off
    "clean_max_h": 2,        # and one whose cleaning has led to no recreation by then
    "row_max_min": 30,       # a row older than this is silent: three of its ten-minute samples
    "boot_max_min": 20,      # a recreated node that has not booted by then failed
    "proof_grace_min": 25,   # after a boot, how long a proof may wait for the rows' first samples
    "disk_min_gb": 20,       # headroom's free-disk floor for a roll's proof (GiB)
}
TOP = {"marker", "tz", "window", "bars", "nodes", "gcloud_account", "gcloud_configuration"}
NODE = {"name", "builders", "ssh", "project", "zone", "group", "instance", "logins"}
ROW = re.compile(r"[a-z0-9][a-z0-9._-]{0,62}")   # a host's name as the lane switches key it: a capital matches no reading
TOKENS = {"name": ROW, "ssh": NAME, "project": PROJECT, "zone": ZONE, "group": INSTANCE, "instance": INSTANCE}
CLOCK = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")
ROLLING = ("draining", "cleaning", "booting", "proving", "lost")


# ---- The config ----

def _base(row):
    """The host a builder row belongs to, or None for a row that is no builder's."""
    base, vendor = split_builder_row(row)
    return base if vendor else None


def _node(i, n, seen):
    """(node, None) or (None, why): one entry of `nodes`. SEEN: every name an earlier entry took."""
    if not isinstance(n, dict) or set(n) - NODE or NODE - set(n):
        return None, "nodes[%d]: an object of exactly %s" % (i, ", ".join(sorted(NODE)))
    for k, form in sorted(TOKENS.items()):
        if not isinstance(n[k], str) or not form.fullmatch(n[k]):
            return None, "nodes[%d].%s: not a plain name" % (i, k)
    if _base(n["name"]) is not None:
        return None, "nodes[%d].name: a builder's row, not a node" % i
    b = n["builders"]
    if not isinstance(b, list) or not all(isinstance(x, str) and ROW.fullmatch(x) and _base(x) == n["name"] for x in b):
        return None, "nodes[%d].builders: a list of this node's builder rows, <name>-<vendor>" % i
    if not whole(n["logins"]) or n["logins"] < 1:
        return None, "nodes[%d].logins: how many logins are signed in there, 1 or more" % i
    for what in [n["name"], "%(project)s/%(zone)s/%(instance)s" % n, "group %(project)s/%(zone)s/%(group)s" % n, "ssh " + n["ssh"]] + b:
        if what in seen:
            return None, "nodes[%d]: %s is named twice" % (i, what)
        seen.add(what)
    return dict(n, rows=[n["name"]] + b), None


def config(obj):
    """(cfg, None) with the bars' defaults filled in, or (None, why). An unknown key or a bad value refuses the file."""
    if not isinstance(obj, dict):
        return None, "not a JSON object"
    extra = sorted(set(obj) - TOP)
    if extra:
        return None, "unknown key %s" % ", ".join(extra)
    mark = obj.get("marker", "careen: draining for its roll")
    if not isinstance(mark, str) or mark != mark.strip() or not 0 < len(mark) <= 200:
        return None, "marker: 1 to 200 characters, no space at either end"
    try:
        zone = zoneinfo.ZoneInfo(obj.get("tz", "America/Los_Angeles"))
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, TypeError, OSError):
        return None, "tz: no time zone this machine knows"
    win = obj.get("window", {"from": "03:00", "to": "05:00"})
    if not isinstance(win, dict) or set(win) != {"from", "to"} or win["from"] == win["to"] \
            or not all(isinstance(v, str) and CLOCK.fullmatch(v) for v in win.values()):
        return None, "window: {from, to}, two different times as HH:MM"
    for k, form in (("gcloud_account", ACCOUNT), ("gcloud_configuration", NAME)):
        if obj.get(k) is not None and (not isinstance(obj[k], str) or not form.fullmatch(obj[k])):
            return None, "%s: a plain token" % k
    bars = obj.get("bars", {})
    if not isinstance(bars, dict) or set(bars) - set(BARS):
        return None, "bars: an object of %s" % ", ".join(sorted(BARS))
    bad = sorted(k for k, v in bars.items() if not number(v) or v <= 0)
    if bad:
        return None, "bars.%s: a number over 0" % bad[0]
    if not isinstance(obj.get("nodes"), list) or len(obj["nodes"]) < 2:
        return None, "nodes: two or more, since the rest work while one is away"
    nodes, seen = [], set()
    for i, n in enumerate(obj["nodes"]):
        got, why = _node(i, n, seen)
        if why:
            return None, why
        nodes.append(got)
    return {"marker": mark, "tz": zone, "window": win, "bars": dict(BARS, **bars), "nodes": nodes,
            "gcloud_account": obj.get("gcloud_account"), "gcloud_configuration": obj.get("gcloud_configuration")}, None


def _instant(day, clock, tz):
    """When the wall in TZ reads CLOCK on DAY; for a time the clocks skip that day, the first real minute after the gap."""
    want = dt.datetime.combine(day, clock, tz)
    t = want.timestamp()
    if dt.datetime.fromtimestamp(t, tz).time() == clock:
        return t
    t = want.replace(fold=1).timestamp()   # before the gap
    while dt.datetime.fromtimestamp(t, tz).replace(tzinfo=None) < want.replace(tzinfo=None):
        t += 60
    return t


def window(cfg, now):
    """When the quiet window NOW stands in opened, or None outside it. One that ends at or before its start ends the
    next day, so past midnight it is still the evening's: that opening names the night."""
    here = dt.datetime.fromtimestamp(now, cfg["tz"]).date()
    a, b = (dt.time(*map(int, cfg["window"][k].split(":"))) for k in ("from", "to"))
    for day in (here, here - dt.timedelta(days=1)):
        end = day + dt.timedelta(days=1 if b <= a else 0)
        t0, t1 = (_instant(d, t, cfg["tz"]) for d, t in ((day, a), (end, b)))
        if t0 <= now < t1:
            return t0
    return None


# ---- The ledger ----

def _sample_reads(r):
    """Whether R holds what `not_empty` takes: each reading [its time or null, what holds it], a time where nothing does."""
    if not isinstance(r.get("rows"), dict):
        return False
    return all(isinstance(x, list) and len(x) == 2 and isinstance(x[1], str) and (number(x[0]) or (x[0] is None and x[1]))
               for x in [r.get("cli")] + list(r["rows"].values()))


def _sessions_ok(val):
    """Whether VAL is absent/None or a list of session records with scalar key fields."""
    if val is None:
        return True
    if not isinstance(val, list):
        return False
    for s in val:
        if not isinstance(s, dict) or not isinstance(s.get("row"), str):
            return False
        if s.get("session") is not None and not isinstance(s.get("session"), str):
            return False
        if s.get("started") is not None and not number(s.get("started")):
            return False
        if s.get("state") is not None and not isinstance(s.get("state"), str):
            return False
    return True


def _merge_sessions(dst, seen):
    """Add distinct (row, session, started) records from SEEN into DST in place."""
    if not isinstance(seen, list):
        return
    have = {(s.get("row"), s.get("session"), s.get("started")) for s in dst if isinstance(s, dict)}
    for s in seen:
        if not isinstance(s, dict):
            continue
        r, sid, st = s.get("row"), s.get("session"), s.get("started")
        if not isinstance(r, str) or (sid is not None and not isinstance(sid, str)) or (st is not None and not number(st)):
            continue
        key = (r, sid, st)
        if key not in have:
            have.add(key)
            dst.append(s)


def fold(cfg, rows):
    """({node: memory}, the newest lease's time or None, None) from the ledger's ROWS, or (None, None, why) where a row
    does not read: a lost row could hide a roll under way. An event or a node this copy does not know is passed over."""
    mem = {n["name"]: {"cleaned_at": None, "misses": 0, "drain": None, "proved": None, "alarmed": None} for n in cfg["nodes"]}
    last = None
    for i, r in enumerate(rows):
        if not isinstance(r, dict) or not number(r.get("at")) or not all(isinstance(r.get(k), str) for k in ("node", "event")):
            return None, None, "ledger row %d does not read" % (i + 1)
        if not _sessions_ok(r.get("sessions")):
            return None, None, "ledger row %d: sessions do not read" % (i + 1)
        m, ev, at = mem.get(r["node"]), r["event"], r["at"]
        if ev == "lease":
            last = at   # a node taken out of the config since counts too: one drain a night
        if m is None:
            continue
        if ev == "lease":
            m["drain"] = {"at": at, "cleaning": None, "recreate": None, "failed": None, "on_cpu": False, "passed": None, "disarmed": False, "samples": [], "sessions": []}
            _merge_sessions(m["drain"]["sessions"], r.get("sessions"))
        elif ev in ("cleaning", "recreate", "failed", "sample"):
            if m["drain"] is None:
                return None, None, "ledger row %d: %s with no lease before it" % (i + 1, ev)
            if ev == "sample":
                if not _sample_reads(r):
                    return None, None, "ledger row %d: a sample that does not read" % (i + 1)
                m["drain"]["samples"].append(r)
            elif ev != "cleaning" or m["drain"][ev] is None:
                m["drain"][ev] = at
            if ev in ("recreate", "failed"):
                m["drain"]["passed"] = None
            _merge_sessions(m["drain"]["sessions"], r.get("sessions"))
            if ev == "cleaning":
                m["misses"] = 0   # it read empty: the count starts again
            if ev == "failed":
                m["drain"]["disarmed"] = r.get("disarmed") is True
                m["drain"]["on_cpu"] = not isinstance(r.get("why"), str) or ENDED in r["why"]   # a row that says no why counts
                m["alarmed"] = r.get("boot")
        elif ev == "passed":
            if m["drain"] is None:
                return None, None, "ledger row %d: %s with no lease before it" % (i + 1, ev)
            m["drain"]["passed"] = r
        elif ev in ("rolled", "called-off", "lifted"):
            m["drain"] = None
            if ev == "rolled":
                m.update(cleaned_at=at, misses=0, proved=r.get("boot"))
            elif ev == "called-off" and r.get("miss") is True:
                m["misses"] += 1
        elif ev == "proved":
            m["proved"] = r.get("boot")
        elif ev == "unproved":
            m["alarmed"] = r.get("boot")
    return mem, last, None


# ---- One node's readings ----

def _obj(x):
    """X where it is an object, else an empty one: a nested value of another type did not read."""
    return x if isinstance(x, dict) else {}


def switches_unread(cfg, sw):
    """Why the lane switches may not be acted on, or None."""
    if not isinstance(sw, dict) or not isinstance(sw.get("hosts"), dict) or not isinstance(sw.get("switches"), dict):
        return "the lane switches did not read"
    if sw.get("home") is not True or sw.get("offline") or sw.get("unreadable"):
        return "the lane switches did not answer now: %s" % (sw.get("unreadable") or sw.get("offline") or "no queue home")
    bad = sw.get("bad") or []
    if not isinstance(bad, list):
        return "the lane switches did not read"
    bad = sorted({b for b in bad if isinstance(b, str)} & {r for n in cfg["nodes"] for r in n["rows"]})
    return "%s: its lane switch does not read" % ", ".join(bad) if bad else None


def lane_words(name, sw, marker, now):
    """{lane: word} for host NAME: `on`; `lease`, careen's off with an end to come; `hold`, careen's off with none;
    `other`, off under anyone else's words; `unread`."""
    out = {}
    for lane in LANES:
        verdict = _obj(sw["hosts"].get(name)).get(lane)
        rec = _obj(_obj(_obj(sw["switches"].get(name)).get("lanes")).get(lane))
        until = rec.get("until")
        if verdict == "on":
            out[lane] = "on"
        elif verdict == "off" and (rec.get("why") != marker or rec.get("marked") is not True):
            out[lane] = "other"   # a person's off in the same words too: `on --only-why` would not open it
        elif verdict == "off":
            out[lane] = "hold" if until is None else "other" if not whole(until) else "lease" if until > now else "on"
        else:
            out[lane] = "other" if isinstance(verdict, str) and verdict.startswith("off:") else "unread"
    return out


def ending(name, sw, marker, now):
    """The lanes of host NAME under someone else's off that ends by itself, each with its end: such a lane opens later,
    so it is no hold for a node that is not proved."""
    out = []
    for lane, word in lane_words(name, sw, marker, now).items():
        until = _obj(_obj(_obj(sw["switches"].get(name)).get("lanes")).get(lane)).get("until")
        if word == "other" and whole(until):   # an end that does not read holds as none does, as dispatch-queue has it
            out.append("%s until epoch %s" % (lane, until))
    return out


def held_by(row, now):
    """What says this sample's row is not empty, or "" where every reading says it is. An unread one is never empty."""
    if not isinstance(row, dict) or not number(row.get("at")):
        return "no row"
    if row["at"] > now + SKEW:
        return "its row is dated ahead of this clock"
    runs, fence, slots = row.get("runs"), row.get("fence"), row.get("slots")
    if not isinstance(runs, list) or not isinstance(fence, dict) or fence.get("unreadable") is not False \
            or fence.get("runs_unread") or not whole(fence.get("confined")):
        return "its runs did not read"
    if runs:
        state = [r.get("state") if isinstance(r, dict) else None for r in runs]
        return "%d run(s): %s" % (len(runs), ", ".join(sorted({str(s) for s in state})))   # a warm or waiting one counts
    if fence["confined"]:
        return "%d confined run(s)" % fence["confined"]
    if not isinstance(slots, dict) or not whole(slots.get("reserved")):
        return "its reservations did not read"
    return "%d reservation(s)" % slots["reserved"] if slots["reserved"] else ""


def held_by_cli(probe, now):
    """held_by for the ssh read: a typed or an editor's session is in no row."""
    if not isinstance(probe, dict) or not number(probe.get("at")) or probe["at"] > now + SKEW or not whole(probe.get("clis")):
        return "ssh did not say which agent CLIs are alive"
    return "%d agent CLI(s) alive" % probe["clis"] if probe["clis"] else ""


def sessions_of(node, rows):
    """Distinct runs seen in NODE's rows now, for G3's ledger audit against ended rows."""
    seen, out = set(), []
    for r in node["rows"]:
        runs = _obj(rows.get(r)).get("runs")
        if not isinstance(runs, list):
            continue
        for item in runs:
            if not isinstance(item, dict):
                continue
            sid = item.get("session") if isinstance(item.get("session"), str) and item.get("session") else None
            started = item.get("started") if number(item.get("started")) else None
            state = item.get("state") if isinstance(item.get("state"), str) else None
            key = (r, sid, started)
            if key not in seen:
                seen.add(key)
                out.append({"row": r, "session": sid, "started": started, "state": state})
    return out


def sample(node, rows, probe, now):
    """This tick's `sample` row for a draining NODE: what `not_empty` later reads."""
    def at(x):
        return x["at"] if isinstance(x, dict) and number(x.get("at")) else None
    return {"rows": {r: [at(rows.get(r)), held_by(rows.get(r), now)] for r in node["rows"]},
            "cli": [at(probe), held_by_cli(probe, now)]}


def not_empty(node, samples, since, now, row_max):
    """Why NODE is not proved empty by SAMPLES (oldest first), or "": every row, and ssh, read empty in its last two
    readings with different times, both after the lease at SINCE, the newest fresh. One reading seen twice is one."""
    out = []
    for what in node["rows"] + [None]:
        read = [s["cli"] if what is None else s["rows"].get(what, [None, "no row"]) for s in samples]
        seen, why = set(), read[-1][1]
        for at, held in reversed(read):
            if held or at <= since + SKEW:
                break
            seen.add(at)
        if not why and len(seen) < 2:
            why = "%d of 2 empty readings since the lease" % len(seen)
        elif not why and now - max(seen) > row_max:
            why = "its last reading is %d min old" % ((now - max(seen)) / 60)
        if why:
            out.append("%s: %s" % (what or "ssh", why))
    return "; ".join(out)


def boot_of(group, probe):
    """When the node last booted: its kernel's word, else the cloud's; None where neither reads."""
    for x in ((probe or {}).get("boot"), (group or {}).get("started")):
        if number(x):
            return x
    return None


def booted(d, boot):
    """Whether BOOT is one the recreation of drain D made. The row is the desk's clock and BOOT the node's, so within
    SKEW counts; the boot before it is days older."""
    return bool(d and d["recreate"] is not None and boot is not None and boot > d["recreate"] - SKEW)


def passed(d, boot):
    """The `passed` row of drain D where it is for BOOT, else None."""
    row = d and d["passed"]
    return row if row and number(row.get("boot")) and number(boot) and abs(row["boot"] - boot) <= SAME_BOOT else None


def lifted(d, boot, words):
    """Whether drain D passed its proof and its lanes stand open while its BOOT does not read: silence takes no such node back."""
    return bool(d and d["passed"] and number(d["passed"].get("boot")) and boot is None and "on" in words and not words & {"hold", "lease", "unread"})


def proof(node, group, probe, rows, now, row_max):
    """What NODE's first four reads found wrong, [] where it is proved: the group stable, ssh, every row sampled since
    the boot, the logins counted. CPU in ended runs' units and bloat are what a roll is for: read, never judged here."""
    out = []
    if not isinstance(group, dict) or group.get("stable") is not True or group.get("status") != "RUNNING":
        out.append("its group is not stable and running")
    if not isinstance(probe, dict) or not number(probe.get("boot")):
        return out + ["ssh did not answer"]
    for r in node["rows"]:
        at = (rows.get(r) or {}).get("at")
        if not number(at) or at < probe["boot"]:
            out.append("%s: no sample since the boot" % r)
        elif at > now + SKEW:
            out.append("%s: its row is dated ahead of this clock" % r)
        elif now - at > row_max:
            out.append("%s: silent for %d min" % (r, (now - at) / 60))
    if not whole(probe.get("logins")) or probe["logins"] < node["logins"]:
        out.append("%s of %d logins signed in" % (probe["logins"] if whole(probe.get("logins")) else "unread", node["logins"]))
    return out


def new_work(d):
    """Whether the CPU burning on a node of drain D whose lanes opened may be work it took since: not where
    the newest proof to fail while the node was shut failed on that CPU."""
    return d["failed"] is None or d["disarmed"] or not d["on_cpu"]


def roll_proof(cfg, node, group, probe, rows, now, row_max, opened=False):
    """The roll's own proof (R8, G2): the first four reads, plus CPU in ended runs' units (0 at proof) and df. OPENED: a
    lane of it is open, by a person or a lease that ran out, so what the units burn may be new work, and is not judged."""
    out = proof(node, group, probe, rows, now, row_max)
    if not isinstance(probe, dict) or not number(probe.get("boot")):
        return out
    stray = probe.get("stray")
    if opened:
        pass
    elif not number(stray) or stray < 0:
        out.append(ENDED + " CPU did not read")
    elif stray > 0:
        out.append(ENDED + " units burn %.4g cores" % stray)
    df = probe.get("df")
    if not isinstance(df, dict) or not all(number(df.get(k)) for k in ("total_gb", "used_gb", "free_gb")) \
            or df["total_gb"] <= 0 or df["used_gb"] < 0 or df["free_gb"] < 0 or df["free_gb"] > df["total_gb"]:
        out.append("df did not read")
    elif df["free_gb"] < cfg["bars"]["disk_min_gb"]:
        out.append("%.1f GB free on disk, under %g GB" % (df["free_gb"], cfg["bars"]["disk_min_gb"]))
    return out


# ---- Each node's phase, from ground truth ----

def look(cfg, node, m, read, now):
    """{phase, why, …}: where NODE stands. Outside a roll: up, held (up, its lanes off, its cap 0 or a builder row of its
    own that the config does not list), unproved, down, laid-up, unread, leased (careen's lease with no roll in the ledger;
    it ends by itself). In one: draining, cleaning, lost (its lease is gone), booting, proving, failed."""
    name, bars = node["name"], cfg["bars"]
    group, probe = read["groups"].get(name), read["probes"].get(name)
    rows, row_max = read["rows"], bars["row_max_min"] * 60
    lanes = lane_words(name, read["switches"], cfg["marker"], now)
    words, boot, d = set(lanes.values()), boot_of(group, probe), m["drain"]
    wrong = proof(node, group, probe, rows, now, row_max)
    opened = "on" in words and not words & {"hold", "lease", "unread"}
    taken = "on" in words and not words & {"hold", "unread"}   # one `on` beside careen's lease is a person's: work may have come
    rwrong = roll_proof(cfg, node, group, probe, rows, now, row_max, opened=taken and booted(d, boot) and new_work(d))
    won = passed(d, boot) if opened and booted(d, boot) else None
    if won:
        rwrong = []   # it passed and was lifted: what it burns now may be work it took since
    v = {"node": name, "words": words, "boot": boot, "wrong": wrong, "roll_wrong": rwrong, "won": won, "why": "; ".join(wrong), "closed": False,
         "stopped": (group or {}).get("status") != "RUNNING",
         "lease": words == {"lease"}, "since": d and d["at"]}
    v["age"] = None if m["cleaned_at"] is None else (now - m["cleaned_at"]) / DAY
    v["due"] = v["age"] is None or v["age"] >= bars["recycle_days"]
    mended = opened and booted(d, boot) and not rwrong   # its lift, by careen or a person: the `rolled` row is owed
    if d and d["failed"] is not None and not words & {"hold", "unread"} and not mended:
        d, v["closed"] = None, True   # a person's word replaced the failed roll's off: theirs, and the roll is over
    if "unread" in words:
        phase, v["why"] = "unread", "its lanes did not read"
    elif "hold" in words:
        phase = "failed"
        if booted(d, boot):
            v["why"] = "; ".join(rwrong)
    elif d and d["recreate"] is not None:
        phase = "proving" if booted(d, boot) else "booting"
        if phase == "proving":
            v["why"] = "; ".join(rwrong)
    elif d:
        phase = "lost" if not v["lease"] else "cleaning" if d["cleaning"] is not None else "draining"
        v["why"] = "its lease no longer stands" if phase == "lost" else ""
    elif group is None:
        phase, v["why"] = "unread", "its group did not read"
    elif group.get("target") == "STOPPED":
        phase, v["why"] = "laid-up", "stopped by its group"
    elif group.get("status") != "RUNNING" or group.get("stable") is not True:
        phase = "down"
    elif wrong:
        phase = "unproved"
    elif "lease" in words:
        phase, v["why"] = "leased", "a lease of careen's with no roll in the ledger"
    else:
        slots = rows[name].get("slots")
        cap = slots.get("cap") if isinstance(slots, dict) else None
        v["why"] = "a lane is off" if words != {"on"} else "its run cap reads %s" % cap if not whole(cap) or cap <= 0 else node["unlisted"]
        phase = "held" if v["why"] else "up"
    v["phase"] = phase
    load, limits = (_obj(_obj(rows.get(name)).get(k)) for k in ("load", "limits"))
    v["load"] = load["per_core_5m"] if number(load.get("per_core_5m")) else 0
    floor = (probe or {}).get("floor")
    v["hot"] = whole(floor) and whole(limits.get("cap")) and limits["cap"] <= floor \
        and number(limits.get("load_max")) and v["load"] > limits["load_max"]
    return v


def parked(node, sw):
    """What keeps a first lease off NODE, or "": the first of its builder rows switched off by its own entry, or unread."""
    for b in node["builders"]:
        words = list(_obj(sw["hosts"].get(b)).values())
        if not words or "off" in words:
            return "its row %s is %s" % (b, "switched off" if words else "not in the lane switches")
    return ""


def unlisted(node, read):
    """What says NODE has a builder row the config does not list, or "". Such a row's runs are in no list this rule walks,
    so its node neither goes nor counts as empty until the config names the row. A retired one runs nothing: the switches
    still list it while its own lane is off."""
    more = sorted(r for r in (set(read["rows"]) | set(read["switches"]["hosts"])) - read["retired"]
                  if _base(r) == node["name"] and r not in node["builders"])
    return "its row %s is not in careen's config" % ", ".join(more) if more else ""


# ---- The moves ----

def _in_roll(cfg, node, m, v, read, now):
    """The moves of a node whose roll is under way, or failed."""
    bars, d, name, phase = cfg["bars"], m["drain"], node["name"], v["phase"]

    def move(what, why="", **more):
        return dict({"move": what, "node": name, "why": why}, **more)

    def fail(why):
        return [move("hold", why, boot=v["boot"]), alarm(why)]

    def alarm(why):
        return move("alarm", "its roll failed: " + why, key="failed")

    def over(row, hours):
        return d is not None and d[row] is not None and now - d[row] >= bars[hours] * 3600

    def call_off(why):
        """The drain's end, whether this tick ends it or finds its lease gone: a crash before its row, or a dead desk."""
        n, miss = m["misses"] + 1, d["cleaning"] is None and over("at", "drain_max_h")
        out = [move("call-off", why, miss=miss)]
        if miss and n >= MISSES:
            out.append(move("alarm", "not empty in time, %d times since it last read empty: %s" % (n, why), key="missed"))
        if over("cleaning", "clean_max_h"):
            out.append(move("alarm", "its cleaning did not end in %g h: %s" % (bars["clean_max_h"], why or "the node reads empty"), key="cleaning"))
        return out
    # never over a person's `on`: a renewal would take the node again. A failed proof's hold does go over one (R5): a
    # recreated node nobody proved is off until a proof or a person's word after the hold
    renew = [move("renew")] if v["lease"] else []
    if phase == "lost":
        return call_off(v["why"])
    if phase == "failed" and d and d["recreate"] is None and d["failed"] is None and "on" in v["words"] and number(v["boot"]) and v["boot"] <= d["at"]:
        return [move("call-off", "a person opened a lane before its recreation", miss=False)]
    if phase in ("draining", "cleaning"):
        s = sample(node, read["rows"], read["probes"].get(name), now)
        why = not_empty(node, d["samples"] + [s], d["at"], now, bars["row_max_min"] * 60)
        v["why"] = why = "; ".join(x for x in (why, node["unlisted"]) if x)
        if over("cleaning", "clean_max_h") or why and phase == "draining" and over("at", "drain_max_h"):
            return call_off(why)
        return renew + [move("sample", why, sample=s) if why else move("clean", sample=s)]
    proof_max = bars["boot_max_min"] + bars["proof_grace_min"]   # from the recreation: a reboot starts no new grace
    grace_hold = phase == "failed" and bool(d and d["recreate"] is not None and (d.get("disarmed") or d["failed"] is None))
    grace_wait = [move("hold", "complete partial hold", switch_only=True)] if grace_hold and d["failed"] is None and (v["words"] & {"lease", "on"}) else []
    if phase == "booting" or (grace_hold and not booted(d, v["boot"])):
        if lifted(d, v["boot"], v["words"]):
            v["why"] = "it passed its proof, and its boot does not read now"
            return []
        gone = (now - d["recreate"]) / 60
        v["why"] = "%s %d min after its recreation" % ("no new boot" if v["boot"] else "its boot does not read", gone)
        if gone < (bars["boot_max_min"] if v["boot"] else proof_max):
            return grace_wait if grace_hold else renew
        if not d.get("disarmed"):
            return fail(v["why"])
    is_rolled = booted(d, v["boot"])
    w = v["roll_wrong"] if is_rolled else v["wrong"]
    if not w:
        probe = v["won"] or _obj(read["probes"].get(name))
        return [move("lift", rolled=is_rolled, won=bool(v["won"]), boot=v["boot"], stray=probe.get("stray"), df=probe.get("df"), bloat=probe.get("bloat"))]
    why = "; ".join(w)
    if phase == "failed":   # the alarm is said again each tick (its key files it once), the hold until its row is there
        if grace_hold and is_rolled and now - v["boot"] < bars["proof_grace_min"] * 60 and now - d["recreate"] < proof_max * 60:
            return grace_wait
        # `failed` is written only once both lanes are shut: a lane open beside it is a person's word, and stands. A proof
        # that comes to fail on CPU while shut, or to fail without it, is written once more, as `new_work` goes by that
        judged = is_rolled and number(_obj(read["probes"].get(name)).get("boot"))   # its CPU was looked at, not ssh alone
        again = d and (d["disarmed"] or judged and (ENDED in why) != d["on_cpu"]) and "on" not in v["words"]
        return fail(why) if d and (d["failed"] is None or again) else [alarm(why)]
    waiting = now - v["boot"] < bars["proof_grace_min"] * 60 and now - d["recreate"] < proof_max * 60
    return renew if waiting else fail(why)


def _outside(cfg, node, m, v, read, now):
    """The moves of a node in no roll: words for the ledger, and one alarm where a boot's first four reads fail. No lane
    is written: a node careen did not take is not its to switch."""
    name, boot = node["name"], v["boot"]
    out = [{"move": "close", "node": name, "why": "a person's word replaced the failed roll's off"}] if v["closed"] else []

    kernel = number((read["probes"].get(name) or {}).get("boot"))

    def told(b):   # without the kernel's word BOOT is the cloud's start, and any later boot in the ledger is since then
        return number(b) and (abs(b - boot) <= SAME_BOOT or (not kernel and b > boot))
    if boot is None or v["phase"] in ("laid-up", "unread") or v["stopped"] or told(m["proved"]):
        return out
    if not v["wrong"]:
        probe = read["probes"][name]
        out.append({"move": "proved", "node": name, "why": "", "boot": boot, "stray": probe.get("stray"),
                    "bloat": probe.get("bloat"), "df": probe.get("df")})
    elif not told(m["alarmed"]) and now - boot >= cfg["bars"]["proof_grace_min"] * 60:
        out.append({"move": "alarm", "node": name, "why": "not proved since its boot: " + v["why"], "key": "unproved", "boot": boot})
    return out


def _begin(cfg, views, night, last, sw):
    """([the lease] or [], every refusal): the one drain that may begin now. A node goes only while every other one is up,
    proved and claiming, so at most one is ever away (R2); one a night. The hot ones at their floor go first, then the
    longest since their clean, one never cleaned before any, the heavier load of two such first."""
    rolling = ["%s's roll is under way: %s" % (v["node"], v["phase"]) for v in views if v["phase"] in ROLLING]
    if rolling:
        return [], rolling
    if night is None:
        return [], ["outside the quiet window"]
    if last is not None and last >= night:
        return [], ["a drain began this night already"]
    due = sorted((v for v in views if v["due"]), key=lambda v: (not v["hot"], v["age"] is not None, -(v["age"] or 0), -v["load"], v["node"]))
    said = [] if due else ["no node is due"]
    by_name = {n["name"]: n for n in cfg["nodes"]}
    for v in due:
        off = parked(by_name[v["node"]], sw)
        held = ["%s is %s: %s" % (p["node"], p["phase"], p["why"]) for p in views if p is not v and p["phase"] != "up"]
        if v["phase"] != "up":
            said.append("%s is due, and %s: %s" % (v["node"], v["phase"], v["why"]))
        elif off:
            said.append("%s is due, and %s" % (v["node"], off))
        elif held:
            said.append("%s is due, and %s" % (v["node"], "; ".join(held)))
        else:
            why = "never cleaned" if v["age"] is None else "%.1f days since its clean" % v["age"]
            return [{"move": "lease", "node": v["node"], "why": why}], said
    return [], said


def _unpassed(d, v, moves):
    """The move that takes drain D's `passed` word back where a later proof of that boot fails and MOVES hold neither the
    renewal nor the whole hold that do so themselves: left standing, it would end the roll once the lanes read open."""
    if not d or not v["roll_wrong"] or not passed(d, v["boot"]) \
            or any(m["move"] == "renew" or m["move"] == "hold" and not m.get("switch_only") for m in moves):
        return []
    return [{"move": "unpass", "node": v["node"], "why": "; ".join(v["roll_wrong"])}]


def plan(cfg, obj, ledger, now):
    """{at, night, nodes, moves, refused} from the readings OBJ and the ledger's rows. Where the switches, the rows or the
    ledger do not read there is no node and no move: a lease then ends by itself, unless the live tick renews it."""
    out = {"at": now, "night": window(cfg, now), "nodes": [], "moves": [], "refused": []}
    hosts = obj.get("hosts")
    mem, last, why = fold(cfg, ledger)
    why = why or switches_unread(cfg, obj.get("switches"))
    if not why and (not isinstance(hosts, dict) or not isinstance(hosts.get("rows"), dict) or hosts.get("unreadable")):
        why = "the hosts' rows did not read"
    if why:
        out["refused"].append(why)
        return out
    read = {"switches": obj["switches"], "rows": {h: r for h, r in hosts["rows"].items() if isinstance(r, dict)},
            # an offline answer's retired names are the last copy's: a row brought back since would pass for gone
            "retired": set() if hosts.get("offline") else set(_obj(hosts.get("retired"))) - set(hosts["rows"])}
    for k in ("groups", "probes"):   # what is no object did not read, a node's or the whole
        read[k] = {n: x for n, x in (obj[k] if isinstance(obj.get(k), dict) else {}).items() if isinstance(x, dict)}
    old = cfg["bars"]["row_max_min"] * 60   # a kept or a slow ssh read proves nothing of now
    read["probes"] = {n: x for n, x in read["probes"].items() if number(x.get("at")) and now - old <= x["at"] <= now + SKEW}
    nodes = [dict(n, unlisted=unlisted(n, read)) for n in cfg["nodes"]]
    views = [look(cfg, n, mem[n["name"]], read, now) for n in nodes]
    for n, v in zip(nodes, views):
        m = mem[n["name"]]
        moves = (_in_roll if v["phase"] in ROLLING + ("failed",) else _outside)(cfg, n, m, v, read, now)
        out["moves"] += _unpassed(m["drain"], v, moves) + moves
    begun, out["refused"] = _begin(cfg, views, out["night"], last, read["switches"])
    out["moves"] += begun
    out["nodes"] = [{k: v[k] for k in ("node", "phase", "why", "age", "due", "hot", "load", "boot", "since")} for v in views]
    return out


# ---- The demand, two signals side by side (R11) ----

def _cli(row):
    """The CLI a node's ROW starts: its builder's, else claude."""
    return split_builder_row(row)[1] or "claude"


def _row_word(r, now, row_max):
    """What sample R says waits: a priority, `nothing`, `unsaid` (a sampler that could not tell gives no `takes`), or
    `silent` where the row is missing, dated ahead or older than ROW_MAX. The last two are never "no work"."""
    if not isinstance(r, dict) or not number(r.get("at")) or r["at"] > now + SKEW or now - r["at"] > row_max:
        return "silent"
    if not isinstance(r.get("takes"), dict):
        return "unsaid"
    return r["waits"] if r.get("waits") in URGENT else "unsaid" if r.get("waits") else "nothing"


def _entry_cli(e):
    """The CLI queued entry E starts, as dispatch-queue's entry_provider reads it: a typed `--harness`, then the arm's need.
    A drawn arm beside a typed need leaves no `arm_need`, so the need speaks for it; a plain `needs` is no vendor run."""
    args = e["args"] if isinstance(e.get("args"), list) else []
    typed = [b for a, b in zip(args, args[1:]) if a == "--harness"] + [a[10:] for a in args if str(a).startswith("--harness=")]
    word = e.get("harness") or (typed[-1] if typed else e.get("arm_need"))
    if not word and _obj(e.get("env")).get("DISPATCH_ARM") and isinstance(e.get("needs"), list):
        word = next((n for n in ("codex", "agy") if n in e["needs"]), None)
    return {"codex": "codex", "agy": "antigravity", "antigravity": "antigravity"}.get(word, "claude")


def _startable(e, now):
    """Whether queued entry E could start now on some host: none of the holds dispatch-queue's `claimable` keeps for every
    host stands on it. `after_clear_at` is the stamp the first sweep that finds an --after hold clear writes; an entry whose
    branch runs somewhere waits for that run."""
    held = e.get("running_on") or e.get("redraw_owed") or e.get("wip_hold") or e.get("finish_hold") or e.get("migrate_parked") \
        or str(e.get("pinned_why")).startswith("diverged work:")
    return not held and not (e.get("after") and not e.get("after_clear_at")) \
        and not (number(e.get("not_before")) and e["not_before"] > now)


def _refuses(e, row, now):
    """Whether ROW may not take entry E by the queue's own words: a pin elsewhere, the word ROW's sweep left on it, a
    refusal at its start that still stands, or another CLI's work. A store of one host's or one scope's own is swept by its
    hosts alone, so no word of ROW's stands on its entries: ROW takes one only where it is pinned there."""
    until, at = _obj(e.get("refused_until")).get(row), _obj(e.get("refused_by")).get(row)
    end = until if number(until) else at + REFUSED_S if number(at) else 0
    elsewhere = str(e["host"]).lower() != row if e.get("host") else not str(e.get("qid")).startswith("fleet:")
    return bool(elsewhere or e.get("inelig_" + row) or number(at) and now < end or _entry_cli(e) != _cli(row))


def _starts(e, r, word, cli, lanes):
    """Whether row R, whose sample reads as WORD, would start entry E of CLI once it has a slot. LANES: the row's switches,
    `off:<host>` where its node's holds it. `takes` is the least urgent priority it starts an unpinned build at, so it says
    nothing of a landing or a pinned entry. Room narrows that word on a row's last slot and at its cap, and drops it only
    past the cap; a start floor on so full a row cannot be told from room."""
    if lanes.get("finishes" if e.get("kind") == "finish" else "builds") not in (None, "on"):
        return False
    if word == "silent":
        return True   # a row that says nothing now (a laid-up node's) shuts nothing
    busy, cap = _obj(r.get("slots")).get("busy"), _obj(r.get("slots")).get("cap")
    if cap == 0 or e.get("qid") in _obj(r.get("login_holds")):
        return False
    if word == "unsaid" or e.get("kind") == "finish" or e.get("host"):
        return True
    sampled, least = number(busy) and number(cap), r["takes"].get(cli)
    if least not in URGENT:
        return sampled and busy > cap
    priority = e["priority"] if e.get("priority") in URGENT else "normal"
    return URGENT.index(priority) <= URGENT.index(least) or sampled and busy >= cap - (cap >= 2)


def _queue_word(node, entries, rows, words, lanes, now):
    """The queue's counts for NODE. `eligible`: could start now on one of its rows, room apart. `shut`: could, but each
    such row says it starts none of it (no login has room, its lane is off, it is paused, its floor is higher), so a node
    more would not help. `pinned`: queued and pinned to it, startable or not. `held`: claimed by it, or its branch runs there."""
    out = {"eligible": 0, "shut": 0, "pinned": 0, "held": 0}
    for e in entries:
        if not isinstance(e, dict) or e.get("state") in ("done", "ended"):
            continue
        if {str(e.get(k)).lower() for k in ("claimed_by", "running_on")} & set(node["rows"]):
            out["held"] += 1
        if e.get("state") != "queued":
            continue
        out["pinned"] += str(e.get("host")).lower() in node["rows"]
        may = [r for r in node["rows"] if not _refuses(e, r, now)] if _startable(e, now) else []
        openly = any(_starts(e, rows.get(r), words[r], _cli(r), _obj(lanes.get(r))) for r in may)
        out["eligible" if openly else "shut"] += bool(may)
    return out


def demand(cfg, hosts, queue, switches, now):
    """{node: {rows, queue, rows_say, queue_says, agree}}: what waits for each node now by its rows' own `waits`, and by
    the queue's entries. Each `say` is true, false, or None where that signal cannot tell; `agree` is None unless both can.
    `waits` is a sample some ten minutes old, the queue is read now: apart for a tick is no fault, apart for days is."""
    rows, lanes = _obj(_obj(hosts).get("rows")), _obj(_obj(switches).get("hosts"))
    q = _obj(queue)
    entries = q.get("entries") if not q.get("unreadable") and not q.get("bad_stores") else None
    out = {}
    for n in cfg["nodes"]:
        words = {r: _row_word(rows.get(r), now, cfg["bars"]["row_max_min"] * 60) for r in n["rows"]}
        said = set(words.values())
        slots = {r: _obj(_obj(rows.get(r)).get("slots")) for r in n["rows"]}
        d = {"rows": {r: {"waits": w, "at": _obj(rows.get(r)).get("at"), "busy": slots[r].get("busy"), "cap": slots[r].get("cap")}
                      for r, w in words.items()},
             "queue": _queue_word(n, entries, rows, words, lanes, now) if isinstance(entries, list) else None,
             "rows_say": True if said & set(URGENT) else None if said & {"silent", "unsaid"} else False}
        d["queue_says"] = None if d["queue"] is None else d["queue"]["eligible"] > 0
        d["agree"] = None if None in (d["rows_say"], d["queue_says"]) else d["rows_say"] == d["queue_says"]
        out[n["name"]] = d
    return out


# ---- What the ticks' log says ----

def standing(ticks, node, phase, now):
    """(since, boots) of NODE from TICKS, the log's rows oldest first: the first tick of the unbroken run of PHASE that
    reaches the newest one naming the node, None where that one says another phase; and how many times it booted in the last
    day, by the boot times that day's ticks saw. A tick that could not judge names no node and breaks nothing."""
    since, over, boots = None, False, []
    for t in reversed(ticks):
        v = next((v for v in _obj(t).get("nodes") or [] if _obj(v).get("node") == node), None)
        if v is None or not number(t.get("at")):
            continue
        over = over or v.get("phase") != phase
        since = since if over else t["at"]
        b = v.get("boot")
        if now - t["at"] <= DAY and number(b) and now - b <= DAY and all(abs(b - x) > SAME_BOOT for x in boots):
            boots.append(b)
        elif over and now - t["at"] > DAY:
            break
    return since, len(boots)


def agreement(ticks):
    """{node: {work, agreed, apart, unsaid}} over TICKS: how many heard either signal say work waits, and of those, in how
    many the two agreed, stood apart, or one could not tell. Lay-up goes live on it (R11)."""
    out = {}
    for t in ticks:
        for n, d in _obj(_obj(t).get("demand")).items():
            c = out.setdefault(n, {"work": 0, "agreed": 0, "apart": 0, "unsaid": 0})
            if d.get("rows_say") or d.get("queue_says"):
                c["work"] += 1
                c["unsaid" if d.get("agree") is None else "agreed" if d["agree"] else "apart"] += 1
    return out
