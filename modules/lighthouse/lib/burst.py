"""burst — Regatta's autoscaler rule for self-hosted GitHub Actions runners on GCE Spot VMs (the non-GARM option;
lighthouse's `bin/burst`; docs/ci-burst-vms-2026-12-03.md and docs/ci-autoscale-2026-12-16.md). Pure: the config,
GitHub/SSH reading, each VM's power state, live Spot prices and the ledger go in, the moves come out; the tool reads,
writes and logs. Python 3.9, stdlib only.

The rule, judged once a tick (the stand-in `rampctl5.sh`'s, as it last ran on 2026-12-22; it replaces R1, R2 and R16):
  need     busy suite runners (nodes + off-GCP runners serving the pools) + suite jobs queued >= `age_s` (45 s)
  want     the drain floor, never a start target: the mean `need` over the last `window_min` (15 min; `window_mean`
           false: its peak), never below the need right now, plus `head_pct` (0 %), less online off-GCP suite runners;
           no floor of its own (0 is fine)
  size     a node counts its runner slots. A `thin` one (ready, no drain of ours alive, fewer suite units up than its
           size: a drain that gave up) counts its units, though its whole vCPUs stay in the quota.
  queue    a job counts where a VM's runner has every label it asks for; with none known, by its pool label alone
  up       only on suite jobs no idle runner can take. First the call-offs (`calloff`): our own draining nodes and the
           thin ones get their units back, the cheapest $/runner-hour first, the busiest on a tie, for every queued
           job at any age, and wait for nothing. Then the starts, which wait: only jobs past `age_s` count, the oldest
           must have waited `start_wait_s` (480 s) and `start_gap_s` (180 s) must have passed since the last start.
           A queue read in part shows no runner idle for sure, so none counts, and the wait is never 0.
           The shortfall is sized once and the call-offs are paid from it. Sized to the work rate: the need above the
           runners up, plus the backlog (unserved jobs x `job_min`, 8 min) spread over `start_wait_s`; with
           `start_wait_s` 0, `unserved - booting slots - non_draining_busy // turn`. At most `max_start` (2) a tick,
           each inside the project-region and all-regions CPU quotas and the month's ceiling, which is projected over
           the VMs up and those on their way.
           Order (`fit_pct`, 75): a node fits when the shortfall fills that share of it; the fitting ones go cheapest
           $/runner-hour first (live Spot price plus external IPv4, divided by the family's performance ratio), the
           bigger on a tie; none fits: the smallest, cheapest first; read again after each start. `fit_pct` 0: the
           cheapest `first_small` (2) small nodes while fewer than that many are live, then by $/runner-hour.
  tiny     when no suite job is unserved, no off-GCP `linux-tiny` runner is online, no node is live, and a
           `linux-tiny` job has waited `tiny_age_s` (120 s): start one node.
  down     no queued suite job, nothing booting, history warm (a sample from the start of `window_min`): start at most
           `per_tick_drain` (1) drain a tick, up to `max_drain` (3) in flight, none while the GitHub API budget left
           less `gh_budget_per_drain` (700) per active drain is under `gh_budget_min` (1500). Order: sick nodes
           (RUNNING past 2*`boot_s` with 0 suite runners online) first, then the dearest `$/runner-hour` first (never
           by busy count; ties: bigger node, then longest up), never a node up under `min_up_min` (10 min), only when
           the spare covers the node's slots, never a cooling node (`cool_min`, 30 min after a failed drain).
  stop     a draining VM stops only once GitHub reads none of its runners busy and offline and its own runner units
           read none running (never kills a job); a normal drain past `drain_max_min` fails and cools instead of
           killing (without `runner_labels`, one whose units never read stops there on GitHub's word alone). Only
           the month's credit ceiling (R4) drains and stops regardless of queue or busy runners.
  never    a held VM is not started, drained or stopped (the ceiling alone overrides). A VM GCE says is not there
           (status ABSENT) is skipped: no quota, no start. A region in `not_offered` is never priced or ranked.
  hold     a failed global read (reading, VM states, ledger) moves nothing, bar the ceiling's hard stop.
  guard    with judge()'s `guard` (burst_limits.Guard, the accounts' limits; no live caller yet): a VM of an account that
           holds neither starts nor is called back, and no drain_max_min ends its drain. One of an account that drains or
           stops is withdrawn at once, held, cooling or not, and stays so until the account is healthy and no stop sent for
           it is unconfirmed: no job, hold or drain_max_min brings it back, and it stops only once its units read none
           running, past its boot's grace. Until then (class `guarded`) it is in the quota and in no count of live, idle
           or booting runners; the jobs it still runs count in the need, as a held VM's do. The month's ceiling is the
           guard's to judge, and no busy VM is stopped for it. A VM whose state is unread holds its account alone and
           is classed as its last reading would be now: draining, going down, booting (waking, or two boot graces from its
           start), else serving at its size while GitHub reads a runner of it online, unless it was last read down.
           `Verdict.intents` lists the withdrawn VMs that may be up, in order.

Left out of the stand-in, both off there: PAT (an unserved queue on N ticks in a row, 1) and FALL (no start while the
queue shrinks, 0); `start_wait_s` took their place on 2026-12-18.
"""
import datetime as dt
import math
import re

GAP = 150             # s between two ticks past which an expected stop may retry
READING_MAX = 90      # s: a reading older than this is no reading of now
SLEEP = ("TERMINATED",)
ABSENT = "ABSENT"     # no GCE state: GCE answered that the instance is not there (bin/burst's describe), never a failed read
DOWN = SLEEP + (ABSENT,)   # nothing to bill, drain or stop
WAKING = ("PROVISIONING", "STAGING")
UP = ("RUNNING",)
CANON = {"TERMINATED": "TERMINATED", "STOPPED": "TERMINATED", "RUNNING": "RUNNING", "PROVISIONING": "PROVISIONING",
         "STAGING": "STAGING", "STOPPING": "STOPPING", "PENDING_STOP": "STOPPING", "DEPROVISIONING": "STOPPING",
         "SUSPENDED": "SUSPENDED", "SUSPENDING": "STOPPING", "REPAIRING": "PROVISIONING", "PENDING": "PROVISIONING",
         ABSENT: ABSENT}

DISK_USD_PER_GB_MONTH = 0.10
DEFAULT_SHAPES = {"c4a": 1.0, "n4a": 0.84}
DEFAULT_EXCLUDE = ("X64", "macOS")
UNIT_STOPPED = ("inactive", "failed", "failed-other")

BARS = {
    "window_min": 15,
    "window_mean": True,
    "head_pct": 0,
    "min_up_min": 10,
    "boot_s": 300,
    "age_s": 45,
    "start_wait_s": 480,
    "start_gap_s": 180,
    "job_min": 8,
    "fit_pct": 75,
    "turn": 3,
    "max_start": 2,
    "max_drain": 3,
    "first_small": 2,
    "cool_min": 30,
    "small_size": 8,
    "per_tick_drain": 1,
    "tiny_age_s": 120,
    "calloff": True,
    "gh_budget_min": 1500,
    "gh_budget_per_drain": 700,
    "ip_usd_per_hour": 0.0025,
    "drain_max_min": 90,
    "drain_tail_min": 10,
    "keepalive_days": 7,
    "unit_max_age_s": 600,
    "seen_s": 1800,
    "unreach_max_min": 5,
}
BOOL_BARS = {"calloff", "window_mean"}
INT_BARS = {"fit_pct", "turn", "max_start", "max_drain", "first_small", "small_size", "per_tick_drain"}
COMMON_BARS = {
    "window_min", "window_mean", "head_pct", "age_s", "start_wait_s", "start_gap_s", "job_min", "fit_pct", "turn", "max_start", "max_drain", "first_small", "small_size",
    "per_tick_drain", "tiny_age_s", "calloff", "gh_budget_min", "gh_budget_per_drain", "ip_usd_per_hour",
    "unit_max_age_s", "seen_s",
}

TOP = {
    "repo", "github_repo", "month_ceiling_usd", "usual_jobs_per_runner_hour", "disk_usd_per_gb_month",
    "gcloud_configuration", "gcloud_account", "runner_labels", "prices_file", "shapes", "fallback_prices",
    "not_offered", "quotas", "exclude_labels", "bars", "vms",
}
VM_NEEDS = ("name", "alias", "project", "zone", "instance", "runner_prefix")
VM_MAY = (
    "ops_alias", "gcloud_configuration", "gcloud_account", "machine_type", "family", "runners",
    "usd_per_hour", "jobs_per_hour", "disk_gb", "spot", "held", "retired", "bars",
)

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}")
ACCOUNT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+@:-]{0,127}")
GH_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
PROJECT = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
ZONE = re.compile(r"[a-z]+-[a-z]+[0-9]+-[a-z]")
REGION = re.compile(r"[a-z]+-[a-z]+[0-9]+")
INSTANCE = re.compile(r"[a-z](?:[-a-z0-9]{0,61}[a-z0-9])?")
STD_MT = re.compile(r"^([a-z][a-z0-9]*)-(standard|highcpu|highmem)-(\d+)$")
CUSTOM_MT = re.compile(r"^([a-z][a-z0-9]*)-custom-(\d+)-")


def number(x):
    try:
        return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
    except OverflowError:   # a whole number too big for a float
        return False


def whole(x):
    return isinstance(x, int) and not isinstance(x, bool)


def canonical(statuses):
    """statuses with every GCE status folded onto CANON; an unknown status reads None."""
    if not isinstance(statuses, dict):
        return statuses
    out = {}
    for n, s in statuses.items():
        if isinstance(s, dict) and isinstance(s.get("status"), str):
            c = CANON.get(s["status"])
            out[n] = dict(s, status=c) if c else None
        else:
            out[n] = s
    return out


def region_of(zone):
    return re.sub(r"-[a-z]$", "", zone or "")


def parse_machine_type(mt):
    """(family, vcpus_or_None, is_standard) from a GCE machine type basename; highcpu and highmem are no standard
    (their memory per vCPU differs from the price table's 4 GiB)."""
    if not isinstance(mt, str) or not mt:
        return None, None, False
    m = STD_MT.match(mt)
    if m:
        return m.group(1), int(m.group(3)), m.group(2) == "standard"
    m = CUSTOM_MT.match(mt)
    if m:
        return m.group(1), int(m.group(2)), False
    return mt.split("-")[0], None, False


def _live_mt(st):
    return st.get("machine_type") if isinstance(st, dict) else None


def vm_size_family(vm, st=None):
    """(suite_runner_slots, family) for VM: a fixture's size, else the configured `runners`, else the live machine
    type's vCPUs, else the configured machine type's, else 8. The family is the live machine type's first."""
    st_fam, st_sz, _ = parse_machine_type(_live_mt(st))
    vm_fam, vm_sz, _ = parse_machine_type(vm.get("machine_type"))
    if isinstance(st, dict) and whole(st.get("size")) and st["size"] >= 1:
        fam = st.get("family") if isinstance(st.get("family"), str) and st["family"] else None
        return st["size"], fam or st_fam or vm.get("family") or vm_fam or "c4a"
    if whole(vm.get("runners")) and vm["runners"] >= 1:
        sz = vm["runners"]
    else:
        sz = st_sz or vm_sz or 8
    return sz, st_fam or vm.get("family") or vm_fam or "c4a"


def vm_vcpus(vm, st=None):
    """vCPUs for price and quota: the live machine type's, else the configured one's, else the runner slots."""
    _, st_v, _ = parse_machine_type(_live_mt(st))
    _, vm_v, _ = parse_machine_type(vm.get("machine_type"))
    return st_v or vm_v or vm_size_family(vm, st)[0]


def table_priced(vm, st=None):
    """True when the Spot table (cpu + 4 GiB a vCPU) and fallback_prices price VM: a Spot VM of a standard machine
    type, or of none known. On-demand, highcpu, highmem and custom types bill at their usd_per_hour."""
    if vm.get("spot") is False:
        return False
    mt = _live_mt(st) or vm.get("machine_type")
    return not mt or parse_machine_type(mt)[2]


def vm_price_micro(vm, cfg, prices=None, st=None):
    """(effective_micro_usd_per_runner_h, hourly_usd_or_None) using live Spot prices + IP, divided by family perf.
    A `not_offered` region reads neither the table nor fallback_prices, whatever they list.
    An unpriced region keeps the 999999 sort sentinel (sorts dearest for drain, last for start) with hourly=None
    so it never fabricates bogus billing."""
    sz, fam = vm_size_family(vm, st)
    vcpus = vm_vcpus(vm, st)
    reg = region_of(vm["zone"])
    base = None
    if not table_priced(vm, st) or reg in (cfg.get("not_offered") or ()):
        pass
    elif isinstance(prices, dict) and (fam, reg) in prices:
        base = prices[(fam, reg)]
    else:
        fb = cfg.get("fallback_prices") or {}
        if isinstance(fb.get(fam), dict) and reg in fb[fam]:
            base = fb[fam][reg]
        elif reg in fb and number(fb[reg]):
            base = fb[reg]
    ip_h = cfg["bars"]["ip_usd_per_hour"]
    if base is not None:
        hourly = base * vcpus + ip_h
        if vcpus == sz:  # the stand-in's integer sum: a vCPU's micro-$ plus the IP's share of a runner
            raw_micro = int(base * 1_000_000 + 1e-9) + int(ip_h * 1_000_000 + 1e-9) // sz
        else:
            raw_micro = int((hourly / sz) * 1_000_000 + 1e-9)
    elif number(vm.get("usd_per_hour")) and vm["usd_per_hour"] > 0:
        hourly = float(vm["usd_per_hour"])
        raw_micro = int((hourly / sz) * 1_000_000 + 1e-9)
    else:
        raw_micro = 999999 + int(ip_h * 1_000_000 + 1e-9) // sz
        hourly = None
    perf = (cfg.get("shapes") or DEFAULT_SHAPES).get(fam, 1.0)
    pf_pct = max(1, int(round(perf * 100)))
    return raw_micro * 100 // pf_pct, hourly


def bars_error(bars):
    if not isinstance(bars, dict):
        return "an object"
    extra = sorted(set(bars) - set(BARS))
    if extra:
        return "unknown key %s" % ", ".join(extra)
    for k, v in bars.items():
        if k in BOOL_BARS:
            if not isinstance(v, bool):
                return "%s: true or false" % k
        elif k in INT_BARS:
            if not whole(v) or v < 0:
                return "%s: a whole number, 0 or more" % k
        elif not number(v) or v < 0:
            return "%s: a number, 0 or more" % k
    return None


def vm_bars(cfg, vm):
    """A VM's overrides over the common bars; no mutation of the config."""
    return dict(cfg["bars"], **vm.get("bars", {}))


def _validate_shapes(raw):
    if raw is None:
        return dict(DEFAULT_SHAPES), None
    if not isinstance(raw, dict):
        return None, "shapes: an object"
    out = dict(DEFAULT_SHAPES)
    for k, v in raw.items():
        if not isinstance(k, str) or not NAME.fullmatch(k) or not number(v) or v <= 0:
            return None, "shapes.%s: a positive number" % k
        out[k] = float(v)
    return out, None


def _validate_fallback_prices(raw):
    if raw is None:
        return {}, None
    if not isinstance(raw, dict):
        return None, "fallback_prices: an object"
    out = {}
    for k, v in raw.items():
        if isinstance(v, dict):
            if not isinstance(k, str) or not NAME.fullmatch(k):
                return None, "fallback_prices.%s: a family name" % k
            sub = {}
            for r, p in v.items():
                if not isinstance(r, str) or not REGION.fullmatch(r) or not number(p) or p < 0:
                    return None, "fallback_prices.%s.%s: a region price >= 0" % (k, r)
                sub[r] = float(p)
            out[k] = sub
        elif isinstance(k, str) and REGION.fullmatch(k) and number(v) and v >= 0:
            out[k] = float(v)
        else:
            return None, "fallback_prices.%s: invalid region or price" % k
    return out, None


def _validate_not_offered(raw):
    """{region: why} from `not_offered`, an object of the same shape or a plain list of regions."""
    if raw is None:
        return {}, None
    if isinstance(raw, list) and all(isinstance(r, str) for r in raw):
        raw = {r: "" for r in raw}
    if not isinstance(raw, dict):
        return None, "not_offered: a list of regions, or an object {region: why}"
    for r, why in raw.items():
        if not isinstance(r, str) or not REGION.fullmatch(r) or not isinstance(why, str):
            return None, "not_offered.%s: a region name and, in an object, a text why" % r
    return dict(raw), None


def _validate_quotas(raw):
    if raw is None:
        return {"region_vcpu": None, "project_vcpu": {}, "other_vcpu": {}}, None
    if not isinstance(raw, dict):
        return None, "quotas: an object"
    extra = sorted(set(raw) - {"region_vcpu", "project_vcpu", "other_vcpu"})
    if extra:
        return None, "quotas: unknown key %s" % ", ".join(extra)
    reg = raw.get("region_vcpu")
    if reg is not None and (not whole(reg) or reg < 0):
        return None, "quotas.region_vcpu: a whole number, 0 or more"
    out = {"region_vcpu": reg, "project_vcpu": {}, "other_vcpu": {}}
    for key in ("project_vcpu", "other_vcpu"):
        d = raw.get(key)
        if d is None:
            continue
        if not isinstance(d, dict):
            return None, "quotas.%s: an object" % key
        for p, v in d.items():
            if not isinstance(p, str) or not PROJECT.fullmatch(p) or not whole(v) or v < 0:
                return None, "quotas.%s.%s: a project id and whole number >= 0" % (key, p)
            out[key][p] = v
    return out, None


def _validate_vm(i, vm, top_gc, top_acct, seen, prefixes, instances, aliases):
    if not isinstance(vm, dict):
        return None, "vms[%d]: an object" % i
    extra = sorted(set(vm) - set(VM_NEEDS) - set(VM_MAY))
    missing = [k for k in VM_NEEDS if k not in vm]
    if extra or missing:
        return None, "vms[%d]: %s" % (i, ("unknown key " + ", ".join(extra)) if extra else ("missing " + ", ".join(missing)))
    for k, pat in (("name", NAME), ("alias", NAME), ("runner_prefix", NAME),
                   ("project", PROJECT), ("zone", ZONE), ("instance", INSTANCE)):
        if not isinstance(vm[k], str) or not pat.fullmatch(vm[k]):
            return None, "vms[%d].%s: %r is not one" % (i, k, vm[k])
    gc = vm.get("gcloud_configuration", top_gc)
    acct = vm.get("gcloud_account", top_acct)
    if gc is None and acct is None:
        return None, "vms[%d]: needs gcloud_configuration or gcloud_account (on the VM or at top level)" % i
    if gc is not None and (not isinstance(gc, str) or not NAME.fullmatch(gc)):
        return None, "vms[%d].gcloud_configuration: %r is not one" % (i, gc)
    if acct is not None and (not isinstance(acct, str) or not ACCOUNT.fullmatch(acct)):
        return None, "vms[%d].gcloud_account: %r is not one" % (i, acct)
    ops_alias = vm.get("ops_alias", vm["instance"] + "-ops")
    if not isinstance(ops_alias, str) or not NAME.fullmatch(ops_alias):
        return None, "vms[%d].ops_alias: a plain token" % i
    for k in ("usd_per_hour", "jobs_per_hour"):
        if k in vm and (not number(vm[k]) or vm[k] <= 0):
            return None, "vms[%d].%s: a number over 0" % (i, k)
    if "disk_gb" not in vm:
        return None, "vms[%d]: disk_gb needed (0 for none): R4 counts the month's disks from day 1" % i
    disk_gb = vm["disk_gb"]
    if not number(disk_gb) or disk_gb < 0:
        return None, "vms[%d].disk_gb: a number, 0 or more" % i
    if "runners" in vm and (not whole(vm["runners"]) or vm["runners"] < 1):
        return None, "vms[%d].runners: a whole number of 1 or more" % i
    if vm.get("spot") is False and "usd_per_hour" not in vm:
        return None, "vms[%d]: an on-demand VM (spot false) needs usd_per_hour; the Spot table never prices it" % i
    if "usd_per_hour" in vm and "spot" not in vm:
        # either guess is dear: read as Spot, an on-demand VM bills at the table's ninth of its price and the ceiling
        # comes too late; read as on-demand, a Spot one bills at its fallback and its preemptions go unseen
        return None, ("vms[%d]: usd_per_hour needs `spot` beside it: \"spot\": true (a Spot VM, its price where the Spot table "
                      "has none) or \"spot\": false (on-demand, billed at it)" % i)
    for k in ("machine_type", "family"):
        if k in vm and (not isinstance(vm[k], str) or not NAME.fullmatch(vm[k])):
            return None, "vms[%d].%s: a plain token" % (i, k)
    for k in ("spot", "held", "retired"):
        if k in vm and not isinstance(vm[k], bool):
            return None, "vms[%d].%s: true or false" % (i, k)
    err = bars_error(vm.get("bars", {}))
    if err:
        return None, "vms[%d].bars: %s" % (i, err)
    common = sorted(COMMON_BARS & set(vm.get("bars", {})))
    if common:
        return None, "vms[%d].bars: %s a common bar, never a VM's" % (
            i, " and ".join(common) + (" are" if len(common) > 1 else " is"))
    if vm["name"] in seen or vm["runner_prefix"] in prefixes:
        return None, "vms[%d]: name or runner_prefix given twice" % i
    if vm["alias"] in aliases:
        return None, "vms[%d]: alias given twice" % i
    if ops_alias in aliases:
        return None, "vms[%d]: ops_alias given twice: ssh would reach another VM" % i
    for p in prefixes:
        if vm["runner_prefix"].startswith(p + "-") or p.startswith(vm["runner_prefix"] + "-"):
            return None, "vms[%d].runner_prefix %r overlaps %r: a runner would read as two VMs'" % (
                i, vm["runner_prefix"], p)
    where_id = (vm["project"], vm["zone"], vm["instance"])
    if where_id in instances:
        return None, "vms[%d]: instance %s/%s/%s given twice" % ((i,) + where_id)
    seen.add(vm["name"])
    prefixes.add(vm["runner_prefix"])
    aliases.add(vm["alias"])
    aliases.add(ops_alias)
    instances.add(where_id)
    entry = dict(vm, ops_alias=ops_alias, disk_gb=float(disk_gb), spot=vm.get("spot", True),
                 held=vm.get("held", False), retired=vm.get("retired", False), bars=dict(vm.get("bars", {})))
    if gc is not None:
        entry["gcloud_configuration"] = gc
    if acct is not None:
        entry["gcloud_account"] = acct
    return entry, None


def config(obj, *, allow_empty=False):
    """(cfg, None) with defaults filled from BARS, or (None, why). Unknown keys or bad values refuse the file.
    ALLOW_EMPTY is for internal yard-filtered caches alone; user configs must name at least one VM."""
    if not isinstance(obj, dict):
        return None, "not a JSON object"
    extra = sorted(set(obj) - TOP)
    if extra:
        return None, "unknown key %s" % ", ".join(extra)
    if not isinstance(obj.get("repo"), str) or not NAME.fullmatch(obj["repo"]):
        return None, "repo: a registry key"
    gh_repo = obj.get("github_repo")
    if gh_repo is not None and (not isinstance(gh_repo, str) or not GH_REPO.fullmatch(gh_repo)):
        return None, "github_repo: <owner>/<repo>"
    if not number(obj.get("month_ceiling_usd")) or obj["month_ceiling_usd"] <= 0:
        return None, "month_ceiling_usd: a number over 0"
    usual = obj.get("usual_jobs_per_runner_hour", 10.9)
    if not number(usual) or usual <= 0:
        return None, "usual_jobs_per_runner_hour: a number over 0"
    disk = obj.get("disk_usd_per_gb_month", DISK_USD_PER_GB_MONTH)
    if not number(disk) or disk < 0:
        return None, "disk_usd_per_gb_month: a number, 0 or more"
    top_gc = obj.get("gcloud_configuration")
    if top_gc is not None and (not isinstance(top_gc, str) or not NAME.fullmatch(top_gc)):
        return None, "gcloud_configuration: a plain token"
    top_acct = obj.get("gcloud_account")
    if top_acct is not None and (not isinstance(top_acct, str) or not ACCOUNT.fullmatch(top_acct)):
        return None, "gcloud_account: an account token"
    for path_key in ("runner_labels", "prices_file"):
        if path_key in obj and (not isinstance(obj[path_key], str) or not obj[path_key].strip()):
            return None, "%s: a non-empty path" % path_key
    if obj.get("runner_labels") and not gh_repo:
        return None, "runner_labels requires github_repo (<owner>/<repo>)"
    shapes, err = _validate_shapes(obj.get("shapes"))
    if err:
        return None, err
    fb_prices, err = _validate_fallback_prices(obj.get("fallback_prices"))
    if err:
        return None, err
    not_offered, err = _validate_not_offered(obj.get("not_offered"))
    if err:
        return None, err
    quotas, err = _validate_quotas(obj.get("quotas"))
    if err:
        return None, err
    excl = obj.get("exclude_labels")
    if excl is not None and (not isinstance(excl, list) or not all(isinstance(x, str) and x for x in excl)):
        return None, "exclude_labels: a list of label strings"
    bars = obj.get("bars", {})
    err = bars_error(bars)
    if err:
        return None, ("bars.%s" if ": " in err else "bars: %s") % err
    vms = obj.get("vms")
    if not isinstance(vms, list) or not vms and not allow_empty:
        return None, "vms: a list of one VM or more"
    seen, prefixes, instances, aliases, out = set(), set(), set(), set(), []
    for i, vm in enumerate(vms):
        entry, err = _validate_vm(i, vm, top_gc, top_acct, seen, prefixes, instances, aliases)
        if err:
            return None, err
        out.append(entry)
    cfg = {
        "repo": obj["repo"],
        "github_repo": gh_repo,
        "month_ceiling_usd": float(obj["month_ceiling_usd"]),
        "usual_jobs_per_runner_hour": float(usual),
        "disk_usd_per_gb_month": float(disk),
        "gcloud_configuration": top_gc,
        "gcloud_account": top_acct,
        "runner_labels": obj.get("runner_labels"),
        "prices_file": obj.get("prices_file"),
        "shapes": shapes,
        "fallback_prices": fb_prices,
        "not_offered": not_offered,
        "quotas": quotas,
        "exclude_labels": list(excl) if excl is not None else None,
        "bars": dict(BARS, **bars),
        "vms": out,
    }
    return cfg, None


def lowered(labels):
    return {str(x).lower() for x in labels or ()}


def stamp(text):
    """Epoch seconds from an ISO time (GitHub's, gcloud's), None for anything else."""
    if number(text):
        return float(text)
    try:
        t = dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    if not t.tzinfo:
        t = t.replace(tzinfo=dt.timezone.utc)
    return t.timestamp()


def owner(name, vms):
    """The VM whose runner_prefix names the runner (`<prefix>` or `<prefix>-<anything>`), else None."""
    for vm in vms:
        p = vm["runner_prefix"]
        if name == p or name.startswith(p + "-"):
            return vm["name"]
    return None


def _pool_mode(hosted, share, runners, jobs):
    if hosted:
        return False
    pools = {"linux-share", "linux-heavy", "linux-light", "linux-tiny"}
    if share & pools:
        return True
    for r in runners:
        if lowered(r.get("labels")) & pools:
            return True
    for j in jobs:
        if lowered(j.get("labels")) & pools:
            return True
    return False


def _validate_reading(raw, now):
    if not isinstance(raw, dict) or not number(raw.get("at")):
        return "no reading (no `at`)"
    if not isinstance(raw.get("runners"), list) or not isinstance(raw.get("jobs"), list):
        return "the reading holds no runners or jobs"
    if not 0 <= now - raw["at"] <= READING_MAX:
        return "the reading is stale or from the future"
    if "share" not in raw or (raw["share"] is not None and (
            not isinstance(raw["share"], list) or not all(isinstance(x, str) and x for x in raw["share"]))):
        return "the reading's share is unread"
    if raw["share"] is not None and not lowered(raw["share"]):
        return "the reading's share holds no label"
    units = raw.get("burst_units", {})
    if not isinstance(units, dict) or not all(isinstance(u, dict) and all(
            isinstance(k, str) and isinstance(x, str) for k, x in u.items()) for u in units.values()):
        return "the reading's burst units are unread"
    if "unread_vms" in raw and (not isinstance(raw["unread_vms"], list)
                                or not all(isinstance(x, str) for x in raw["unread_vms"])):
        return "the reading's unread_vms is unread"
    suite_units = raw.get("suite_units", {})
    if not isinstance(suite_units, dict) or not all(whole(x) and x >= 0 for x in suite_units.values()):
        return "the reading's suite_units is unread"
    vm_labels = raw.get("vm_labels", [])
    if not isinstance(vm_labels, list) or not all(isinstance(x, list) and all(isinstance(y, str) for y in x)
                                                  for x in vm_labels):
        return "the reading's vm_labels is unread"
    for r in raw["runners"]:
        if (not isinstance(r, dict) or not isinstance(r.get("name"), str)
                or r.get("status") not in ("online", "offline") or not isinstance(r.get("busy"), bool)
                or not isinstance(r.get("labels"), list) or not all(isinstance(x, str) for x in r["labels"])):
            return "a runner in the reading is unread"
    for j in raw["jobs"]:
        if (not isinstance(j, dict) or not isinstance(j.get("labels"), list)
                or not all(isinstance(x, str) for x in j["labels"])):
            return "a queued job in the reading is unread"
    return None


ARCH = {"x64", "arm", "arm64"}  # GitHub's automatic architecture labels, as wharf's overflow.ARCH


IMPLIED = {"self-hosted", "linux"}   # every Linux runner has them, so a labels map may leave them out


def carries(have, labs):
    """True when a runner registered with labels HAVE could take a job asking for LABS (both lowered). An architecture
    counts only where HAVE names one: a labels map lists what was asked for, never GitHub's automatic labels."""
    lacks = labs - IMPLIED - have
    return not (lacks - ARCH if not have & ARCH else lacks)


def _vm_label_sets(raw, vms):
    """The label sets of the VMs' runners: those listed, and `vm_labels`, where a reader knows the sleeping VMs' too."""
    vms = [vm for vm in vms if not vm.get("held") and not vm.get("retired")]   # no start brings those back
    listed = [r["labels"] for r in raw["runners"] if owner(r["name"], vms)]
    return {frozenset(lowered(x)) for x in listed + list(raw.get("vm_labels") or ())}


def _vm_carried(raw, vms, labs):
    """True when a runner of the VMs carries every one of LABS: GitHub could run such a job on a VM."""
    return any(owner(r["name"], vms) and labs <= lowered(r["labels"]) for r in raw["runners"])


def _other_arch_skip(raw, vms, hosted, share):
    """Non-pool mode (main's rule): a usual runner of an arch no VM runner has serves the VMs' backlog only while a
    queued job is anyone's (no arch past the share) or it carries a narrowed job a VM runner carries too."""
    arches = set()
    for r in raw["runners"]:
        if owner(r["name"], vms):
            arches |= lowered(r["labels"]) & ARCH
    jobs = [lowered(j["labels"]) for j in raw["jobs"]] if not hosted else []
    anyones = any(labs and labs <= share for labs in jobs)
    backlog = [labs for labs in jobs if labs and not labs <= share and share <= labs and _vm_carried(raw, vms, labs)]

    def skip(labs):
        mine = labs & ARCH
        return bool(mine and arches and not mine & arches and not anyones
                    and not any(b <= labs for b in backlog))
    return skip


def _count_runners(raw, vms, able, hosted, share, pools, vm_runners):
    mho = mhb = mlo = mlb = tny = 0
    other_arch = None if pools else _other_arch_skip(raw, able, hosted, share)
    for r in raw["runners"]:
        on, busy = r["status"] == "online", bool(r["busy"])
        labs = lowered(r["labels"])
        v = owner(r["name"], vms)
        if v:
            row = vm_runners[v]
            row["listed"] += 1
            row["all_online"] += on
            row["all_busy"] += busy
            is_suite = ("linux-share" in labs) if pools else (not hosted and share <= labs)
            if is_suite:
                row["online"] += on
                row["busy"] += busy
        elif on and not hosted:
            if pools:
                if "linux-heavy" in labs:
                    mho += 1
                    mhb += busy
                elif "linux-share" in labs:
                    mlo += 1
                    mlb += busy
                if "linux-tiny" in labs:
                    tny += 1
            elif share <= labs and not other_arch(labs):
                mho += 1
                mhb += busy
    return mho, mhb, mlo, mlb, tny


def _count_jobs(raw, vms, hosted, share, pools, excl, bars, now):
    """(qh, ql, qt, oldest wait, qh0, ql0): the queued jobs past their age bar, which starts answer, then the suite
    ones at any age (…0), which a call-off answers at once."""
    qh = ql = qt = qh0 = ql0 = 0
    ages = []
    age_bar, tiny_bar = bars["age_s"], bars["tiny_age_s"]
    sets = _vm_label_sets(raw, vms) if pools else ()
    for j in raw["jobs"] if not hosted else ():
        labs = lowered(j["labels"])
        if not labs:
            continue
        if number(j.get("age_s")):
            age = max(0.0, float(j["age_s"]))
        else:
            at = stamp(j.get("created_at"))
            if at is None:
                return None, "a queued job's creation time is unread"
            age = max(0.0, now - at)
        if pools:
            # A job no VM runner could take is no reason to start one, nor to keep one up: it would wait all the same.
            # With no VM runner's labels known, it counts by its pool's label alone, as the stand-in's do.
            if labs & excl or (sets and not any(carries(have, labs) for have in sets)):
                continue
            if "linux-tiny" in labs:
                if age >= tiny_bar:
                    qt += 1
            elif "linux-heavy" in labs:
                qh0 += 1
                if age >= age_bar:
                    qh += 1
                    ages.append(age)
            elif "linux-share" in labs or "linux-light" in labs or labs - ARCH <= share:   # last: any runner's job
                ql0 += 1
                if age >= age_bar:
                    ql += 1
                    ages.append(age)
        # GitHub runs a job on a runner holding all its labels, so a job whose labels the share holds is the VMs'
        # backlog (`runs-on: [self-hosted, linux]` on a [self-hosted, linux, x64] share); one narrowed past the share
        # (an arch, a pool label) is theirs only where a VM runner carries all its labels (main's rule), or a VM
        # would start for a job it cannot take and stay up while the job waits.
        elif (not (labs & (excl - share))
              and (labs <= share or ((labs - ARCH <= share or share <= labs) and _vm_carried(raw, vms, labs)))):
            qh0 += 1
            if age >= age_bar:
                qh += 1
                ages.append(age)
    return (qh, ql, qt, max(ages) if ages else 0, qh0, ql0), None


def reading(raw, vms, now, cfg=None, barred=()):
    """Parse a JSON reading (from ci-provider, non-admin reader, or fixture) into pool/node counts. The runners of the
    BARRED names (Guard.barred) say nothing of what the VMs can take; the caller leaves them out of `vm_labels` too."""
    err = _validate_reading(raw, now)
    if err:
        return None, err
    hosted = raw["share"] is None
    share = lowered(raw.get("share"))
    bars = cfg["bars"] if isinstance(cfg, dict) else BARS
    pools = _pool_mode(hosted, share, raw["runners"], raw["jobs"])
    raw_excl = cfg.get("exclude_labels") if isinstance(cfg, dict) else None
    excl = lowered(raw_excl) if raw_excl is not None else (lowered(DEFAULT_EXCLUDE) if pools else set())
    unread_set = set(raw.get("unread_vms") or ())
    units = raw.get("burst_units") or {}
    # suite_units: suite runner units up by VM name, from the readers that see a VM's own units and can bring them back
    # (runner_labels, a fixture); None elsewhere, where the overflow tick holds units down on purpose
    suite_units = raw.get("suite_units") or {}
    vm_runners = {}
    for vm in vms:
        n = vm["name"]
        row = {"online": 0, "busy": 0, "all_online": 0, "all_busy": 0, "listed": 0,
               "units_read": False, "units_up": 0, "unread": n in unread_set}
        if n in suite_units:
            row["suite_up"] = suite_units[n]
        if isinstance(units.get(vm["alias"]), dict):
            row["units_read"] = True
            row["units_up"] = sum(x not in UNIT_STOPPED for x in units[vm["alias"]].values())
        vm_runners[n] = row
    able = [vm for vm in vms if vm["name"] not in barred]
    mho, mhb, mlo, mlb, tny = _count_runners(raw, vms, able, hosted, share, pools, vm_runners)
    got, jerr = _count_jobs(raw, able, hosted, share, pools, excl, bars, now)
    if jerr:
        return None, jerr
    qh, ql, qt, oldest, qh0, ql0 = got
    return {
        "at": float(raw["at"]), "hosted": hosted,
        "off_heavy_on": mho, "off_heavy_busy": mhb,
        "off_light_on": mlo, "off_light_busy": mlb, "off_tiny_on": tny,
        "qh": qh, "ql": ql, "qt": qt, "queued": qh + ql, "oldest_wait_s": oldest, "qh0": qh0, "ql0": ql0,
        "usual_online": mho + mlo, "usual_idle": (mho - mhb) + (mlo - mlb),
        "vm_runners": vm_runners,
        "gh_remaining": raw.get("gh_remaining") if whole(raw.get("gh_remaining")) else None,
    }, None


def disk_month(cfg):
    """USD a month the configured VMs' disks bill, asleep or not."""
    return sum(vm["disk_gb"] for vm in cfg["vms"]) * cfg["disk_usd_per_gb_month"]


def month_of(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m")


def month_spend(rows, now):
    """USD billed in this UTC month, splitting an interval across a month boundary."""
    date = dt.datetime.fromtimestamp(now, dt.timezone.utc)
    start = date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = (start + dt.timedelta(days=32)).replace(day=1).timestamp()
    start = start.timestamp()
    total = 0.0
    for r in rows:
        if not isinstance(r, dict) or not number(r.get("at")) or not number(r.get("usd")):
            continue
        if number(r.get("from")) and number(r.get("seconds")) and r["seconds"] > 0:
            overlap = max(0, min(end, r["from"] + r["seconds"]) - max(start, r["from"]))
            total += r["usd"] * overlap / r["seconds"]
        elif start <= r["at"] < end:
            total += r["usd"]
    return total


def bill(prev, statuses, cfg, now, prices=None):
    """(ledger rows, next prev) for seconds since the last bill, every gap billed on the over-count side."""
    prev = prev if isinstance(prev, dict) else {}
    at = prev.get("at")
    was = set(prev.get("running") or []) if isinstance(prev.get("running"), list) else set()
    off_was = prev.get("off") if isinstance(prev.get("off"), dict) else {}
    unbilled_was = prev.get("unbilled") if isinstance(prev.get("unbilled"), dict) else {}
    first_was = set(prev.get("first") or []) if isinstance(prev.get("first"), list) else set()
    sizes_was = prev.get("sizes") if isinstance(prev.get("sizes"), dict) else {}
    owed_was = prev.get("owed") if isinstance(prev.get("owed"), dict) else {}
    rows, running, off, unbilled, first, sizes, owed = [], [], {}, {}, [], {}, {}
    statuses = canonical(statuses)
    for vm in cfg["vms"]:
        n = vm["name"]
        st = statuses.get(n) if isinstance(statuses, dict) else None
        # The size and family describe last read: an unread interval bills at them, never at the config's
        # fallback size (8 when it names neither machine_type nor runners), which would under-count.
        if isinstance(st, dict) and (st.get("machine_type") or st.get("size")):
            sizes[n] = list(vm_size_family(vm, st))
            if isinstance(st.get("machine_type"), str) and st["machine_type"]:
                sizes[n].append(st["machine_type"])
        elif (isinstance(sizes_was.get(n), list) and len(sizes_was[n]) in (2, 3) and whole(sizes_was[n][0])
              and sizes_was[n][0] >= 1 and isinstance(sizes_was[n][1], str)
              and (len(sizes_was[n]) == 2 or isinstance(sizes_was[n][2], str))):
            sizes[n] = sizes_was[n]
        price_st = st if isinstance(st, dict) else (
            dict({"size": sizes[n][0], "family": sizes[n][1]},
                 **({"machine_type": sizes[n][2]} if len(sizes[n]) == 3 else {})) if n in sizes else None)
        ow = owed_was.get(n)
        ow = (ow[0], ow[1]) if (isinstance(ow, list) and len(ow) == 2 and number(ow[0]) and number(ow[1])
                                and ow[1] > ow[0]) else None
        up = isinstance(st, dict) and st.get("status") in UP + WAKING
        since, until = None, now
        if up or (st is None and n in was):
            running.append(n)
            since = at
            if n not in was and isinstance(st, dict):
                lower = off_was.get(n) if number(off_was.get(n)) else at
                stopped = st.get("last_stop")
                if n not in first_was and number(stopped) and number(lower) and lower < stopped <= now:
                    since = lower
                else:
                    last = st.get("last_start")
                    last = last if number(last) else unbilled_was.get(n)
                    since = max(lower, last) if number(last) and number(lower) else (last if number(last) else lower)
        elif isinstance(st, dict):
            off[n] = now
            stop = st.get("last_stop")
            if n in was:
                since = at
                if number(stop) and number(at) and at < stop < now:
                    until = stop
                elif st.get("status") == "STOPPING":
                    unbilled[n] = now
            else:
                start = st.get("last_start")
                start = start if number(start) else unbilled_was.get(n)
                lower = off_was.get(n) if number(off_was.get(n)) else at
                if number(start) and number(stop) and start < stop <= now and number(lower):
                    since, until = (max(lower, start) if n in first_was else lower), stop
                elif st.get("status") != "STOPPING" and number(unbilled_was.get(n)) and number(lower):
                    since = max(lower, unbilled_was[n])
                elif st.get("status") == "STOPPING" and number(lower):
                    off[n] = lower
                    if n in first_was:
                        first.append(n)
                    if number(start):
                        unbilled[n] = max(lower, start)
        elif number(off_was.get(n)):
            off[n] = off_was[n]
            if n in first_was:
                first.append(n)
            if number(unbilled_was.get(n)):
                unbilled[n] = unbilled_was[n]
        spans = [x for x in (ow, (since, until) if number(at) and number(since) and until > since else None) if x]
        if not spans:
            continue
        _, hourly = vm_price_micro(vm, cfg, prices=prices, st=price_st)
        if hourly is None:
            # No price yet (no live Spot row, fallback or usd_per_hour; the first armed tick writes the prices file
            # only at its end): the seconds are owed, never dropped, and billed once a price reads; two owed stretches
            # merge, the gap between them billed too (the over-count side).
            owed[n] = [min(x[0] for x in spans), max(x[1] for x in spans)]
            continue
        for s0, s1 in spans:
            rows.append({"at": now, "vm": n, "from": s0, "seconds": round(s1 - s0, 1),
                         "usd": round((s1 - s0) / 3600.0 * hourly, 6), "unread": st is None})
    out = {"at": now, "running": running, "off": off, "unbilled": unbilled,
           "where": {vm["name"]: where(vm) for vm in cfg["vms"]}}
    if sizes:
        out["sizes"] = sizes
    if owed:
        out["owed"] = owed
    return rows, dict(out, first=first) if first else out


def first_bill(cfg, now):
    """bill()'s prev at installation: each VM's lower boundary is this UTC month's start."""
    start = dt.datetime.fromtimestamp(now, dt.timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    names = [vm["name"] for vm in cfg["vms"]]
    return {"at": start.timestamp(), "running": [], "off": {n: start.timestamp() for n in names}, "first": names}


def where(vm):
    return "%s/%s/%s" % (vm.get("project"), vm.get("zone"), vm.get("instance"))


def renames(prev, cfg):
    known = set(prev.get("running") or []) | set(prev.get("off") or {}) | set(prev.get("unbilled") or {})
    names = {vm["name"] for vm in cfg["vms"]}
    where_of = prev.get("where") if isinstance(prev.get("where"), dict) else {}
    gone = {w: n for n, w in where_of.items() if n not in names and n in known}
    return {vm["name"]: gone[where(vm)] for vm in cfg["vms"] if vm["name"] not in known and where(vm) in gone}


def added_bill(prev, cfg, now):
    known = set(prev.get("running") or []) | set(prev.get("off") or {}) | set(prev.get("unbilled") or {})
    added = [vm for vm in cfg["vms"] if vm["name"] not in known]
    if not added or not isinstance(prev.get("off", {}), dict):
        return
    moved = renames(prev, cfg)
    month = first_bill(cfg, now)["at"]
    first = prev.setdefault("first", [])
    for vm in added:
        n, old = vm["name"], moved.get(vm["name"])
        if old is not None:
            if old in (prev.get("running") or []):
                prev["running"] = [n if x == old else x for x in prev["running"]]
            for key in ("off", "unbilled", "owed", "sizes"):   # owed: its unpriced seconds are still to be billed
                if isinstance(prev.get(key), dict) and old in prev[key]:
                    prev[key][n] = prev[key].pop(old)
            if isinstance(first, list) and old in first:
                first[first.index(old)] = n
            continue
        prev.setdefault("off", {})[n] = month
        if isinstance(first, list) and n not in first:
            first.append(n)


def uncommitted(rows, ledger):
    """Keep only interval portions not covered by this VM's live ledger; overlapping coverage counts once."""
    out = []
    for row in rows:
        since, seconds = row["from"], row["seconds"]
        if seconds <= 0:
            continue
        spans = [(since, since + seconds)]
        for paid in ledger:
            if (not isinstance(paid, dict) or paid.get("vm") != row["vm"] or not number(paid.get("from"))
                    or not number(paid.get("seconds")) or paid["seconds"] <= 0):
                continue
            lo, hi = paid["from"], paid["from"] + paid["seconds"]
            remaining = []
            for a, b in spans:
                if hi <= a or lo >= b:
                    remaining.append((a, b))
                else:
                    if a < lo:
                        remaining.append((a, lo))
                    if hi < b:
                        remaining.append((hi, b))
            spans = remaining
        for a, b in spans:
            out.append(dict(row, **{"from": a, "seconds": b - a, "usd": row["usd"] * (b - a) / seconds}))
    return out


def power_memory(state, st, vms):
    previous = state.get("power") or {}
    pending = set(state.get("pending_preemptions") or [])
    power, waiting = {}, []
    for vm in vms:
        n = vm["name"]
        power[n] = st[n] or previous.get(n)
        expected = n in (state.get("draining") or {}) or n in (state.get("expected_stops") or [])
        if (vm.get("spot") and not expected and st[n] not in UP + WAKING + (ABSENT,)
                and (n in pending or (previous.get(n) in UP + WAKING and st[n] in ("STOPPING",) + SLEEP))):
            waiting.append(n)
    return power, waiting


def expected_retry(state, st, expected, draining, now):
    at = state.get("stop_at") if isinstance(state.get("stop_at"), dict) else {}
    kept, times, retried = [], {}, []
    for n in expected:
        t = at.get(n)
        t = t if number(t) else now
        if st[n] in UP + WAKING and now - t > GAP:
            retried.append(n)
            draining[n] = t
        else:
            kept.append(n)
            times[n] = t
    return kept, times, retried


def drained(draining, st, vmr, cfg, now, budget=False, stuck=None, cool_until=None, kept=None):
    """Draining VMs ready to stop. A normal drain never kills a job and never stops while units are up or unread:
    past drain_max_min it fails and cools (cool_until) instead of stopping. A budget drain (R4 ceiling) stops once
    all runners are offline and none busy, or past drain_max_min with none busy.
    Without `runner_labels` nothing else ever settles a VM whose units stay unread (_units_unread clocks that road
    alone): past drain_max_min it stops on GitHub's word, every runner offline and none busy, which the stop's own
    reread asks again. Units that read up keep it up.
    KEPT, under the spend guard, holds the names whose drain no clock ends; no VM stops on GitHub's word alone there."""
    stops, failed = [], []
    for n, since in sorted(draining.items()):
        r = vmr.get(n) or {}
        vm = next(vm for vm in cfg["vms"] if vm["name"] == n)
        bars = vm_bars(cfg, vm)
        all_busy = max(r.get("all_busy", 0), r.get("busy", 0))
        all_on = max(r.get("all_online", 0), r.get("online", 0))
        quiet = not r.get("unread") and all_on == 0 and r.get("units_read") is True and r.get("units_up", 1) == 0
        past = now - since >= bars["drain_max_min"] * 60
        offline = all_on == 0
        if st[n] not in UP + WAKING:
            continue
        blind = (kept is None and not cfg.get("runner_labels") and past and offline and r.get("units_read") is not True
                 and not r.get("unread") and r.get("listed", 0) > 0)   # none listed (a wrong runner_prefix): no word
        stop = all_busy == 0 and (quiet or blind or (budget and (offline or past)))
        if stop:
            stops.append(n)
        elif past and not budget and n not in (kept or ()):
            failed.append(n)
            if cool_until is not None:
                cool_until[n] = now + bars["cool_min"] * 60
        if past and not quiet and not budget and stuck is not None:
            stuck[n] = {"units_read": r.get("units_read") is True, "units_up": r.get("units_up", 0),
                        "online": all_on, "busy": all_busy, "minutes": int((now - since) // 60), "stopped": stop}
    return stops, failed


class Verdict:
    """One tick's verdict: VM names to start, drain, stop and call off, skips, node table, summary, next state."""

    def __init__(self):
        self.starts, self.drains, self.stops, self.undrains, self.why, self.state = [], [], [], [], "", {}
        self.preemptions, self.skips, self.nodes = [], [], []
        self.summary = {}
        self.budget = False
        self.tally = {}
        self.stuck = {}
        self.unpriced = []
        self.unpriced_held = []
        self.absent = []
        self.intents = None        # under the spend guard: what it withdraws, [{name, account, state}], first to stop first
        self.refuse = None         # …and (code, words) of what keeps a VM from a start or a call-off, by name
        self.guard = None          # …the guard itself, for the live tick's helpers
        self.keeps = lambda n: False   # …and whether it keeps N's drain in force, which no clock then ends
        self.young = frozenset()   # …and the VMs in their boot's grace: no unit up there proves none about to start
        self.gh_remaining = None   # GitHub's API budget as the tick read it, and the VMs' suite runners by name
        self.suite_names = {}

    def as_dict(self):
        out = {
            "starts": self.starts, "drains": self.drains, "stops": self.stops, "undrains": self.undrains,
            "preemptions": self.preemptions, "skips": self.skips, "nodes": self.nodes, "absent": self.absent,
            "summary": self.summary, "why": self.why, "state": self.state,
        }
        return out if self.intents is None else dict(out, intents=self.intents)

    def remember_stops(self, now):
        expected = set(self.state["expected_stops"]) | (set(self.stops) - set(self.preemptions))
        self.state["expected_stops"] = sorted(expected)
        at = self.state.get("stop_at") or {}
        self.state["stop_at"] = {n: at.get(n, now) for n in sorted(expected)}
        return self


UNPRICED = "unpriced: no live Spot price, fallback_prices or usd_per_hour"
UNPRICED_MAX_S = 900  # a RUNNING VM unpriced this long drains: its seconds wait in bill's owed, out of the ceiling


def _quota_init(nodes, cfg):
    reg_use, all_use = {}, {}
    for nd in nodes:
        if nd["cls"] != "off":
            r = region_of(nd["zone"])
            reg_use[(nd["project"], r)] = reg_use.get((nd["project"], r), 0) + nd.get("vcpus", nd["size"])
            all_use[nd["project"]] = all_use.get(nd["project"], 0) + nd.get("vcpus", nd["size"])
    for p, cpus in (cfg.get("quotas") or {}).get("other_vcpu", {}).items():
        all_use[p] = all_use.get(p, 0) + cpus
    return reg_use, all_use


def _quota_room(project, zone, sz, reg_use, all_use, cfg):
    q = cfg.get("quotas") or {}
    r = region_of(zone)
    qreg = q.get("region_vcpu")
    ur = reg_use.get((project, r), 0)
    if qreg is not None and ur + sz > qreg:
        return "region CPU quota in %s: %d + %d > %d" % (r, ur, sz, qreg)
    cap = (q.get("project_vcpu") or {}).get(project)
    ua = all_use.get(project, 0)
    if cap is not None and ua + sz > cap:
        return "%s all-regions CPU cap: %d + %d > %d" % (project, ua, sz, cap)
    return None


def _quota_add(project, zone, sz, reg_use, all_use):
    r = region_of(zone)
    reg_use[(project, r)] = reg_use.get((project, r), 0) + sz
    all_use[project] = all_use.get(project, 0) + sz


def start_order(nodes, live, bars, short=None):
    """The off nodes in start order. With `fit_pct` and a shortfall SHORT: the nodes it fills to `fit_pct` first,
    cheapest $/runner-hour (price_micro) then bigger; then those it does not, smallest then cheapest. Else (fit_pct 0,
    or the tiny guard, which has no shortfall): the cheapest `first_small` small nodes while fewer than that many are
    live, then all by $/runner-hour, bigger node first on a tie. The name settles what is left."""
    off = [nd for nd in nodes if nd["cls"] == "off" and not nd.get("barred")]
    fit = int(bars["fit_pct"])
    if fit > 0 and short is not None:
        return sorted(off, key=lambda nd: (0, nd["price_micro"], -nd["size"], nd["name"])
                      if nd["size"] * fit <= short * 100 else (1, nd["size"], nd["price_micro"], nd["name"]))
    ordered = sorted(off, key=lambda nd: (nd["price_micro"], -nd["size"], nd["name"]))
    k = max(0, int(bars["first_small"]) - live)
    front, rest = [], []
    for nd in ordered:
        if nd["size"] == int(bars["small_size"]) and k > 0:
            front.append(nd)
            k -= 1
        else:
            rest.append(nd)
    return front + rest


def _unread_class(state, asked, now, n, stopping, on, sz, boot_s, dead=()):
    """The class under the guard of N, whose describe failed: what a tick that reads it would say, by the last state read,
    its start on record, when it was ASKED for and the runners GitHub reads online. `other` where it is down or going
    down, a boot stuck past its graces (DEAD), or nothing says it serves."""
    last, boot = state["power"].get(n), state["boot_at"].get(n, 0)
    if n in state["draining"]:
        return "drain"
    if (stopping or last not in (None, *UP, *WAKING, *SLEEP) or last in SLEEP and n not in asked
            or last in WAKING and n in dead):
        return "other"
    if last in WAKING and on < sz and now - asked.get(n, now) < (2 if on else 3) * boot_s:   # overdue()'s bounds
        return "boot"
    age = now - (state["started"].get(n) or max(boot, asked.get(n, 0)))
    if min(age, now - boot) < boot_s or age < 2 * boot_s and on < sz:
        return "boot"
    return "ready" if on else "other"


def _classify_nodes(cfg, statuses, st, rd, state, now, prices, requested, external_drains, up_since, guard=None,
                    refuse=None, dead=()):
    draining = state["draining"]
    boot_at = state["boot_at"]
    minup_at = state["minup_at"]
    held_set = set(state.get("held") or ())
    retired_set = set(state.get("retired") or ())
    stopping = set(state.get("expected_stops") or ())
    asked = requested if isinstance(requested, dict) else dict.fromkeys(requested, now)   # by name, when each was asked for
    vmr = (rd or {}).get("vm_runners") or {}
    nodes = []
    for vm in cfg["vms"]:
        n = vm["name"]
        s = statuses.get(n) if isinstance(statuses, dict) else None
        status = st[n]
        if status == ABSENT or ((vm.get("retired") or n in retired_set) and status == "TERMINATED"):
            continue   # an absent VM is no node: it holds no quota, and nothing starts, drains or counts it
        sz, fam = vm_size_family(vm, s)
        bars = vm_bars(cfg, vm)
        boot_s = bars["boot_s"]
        if isinstance(s, dict) and number(s.get("up_s")):
            up_s = max(0, int(s["up_s"]))
        elif status in UP:
            up_s = max(0, int(now - up_since(n)))
        else:
            up_s = 0
        row = vmr.get(n) or {}
        on, busy = row.get("online", 0), row.get("busy", 0)
        blind = bool(guard) and status is None
        fresh_boot = n in boot_at and now - boot_at[n] < boot_s
        if status == "TERMINATED":
            cls = "boot" if n in requested else "off"
        elif status in WAKING:
            # one past its boot graces is no boot to wait for: the guard never stops it (its units cannot read empty), and
            # as `boot` it would keep every other VM from draining
            cls = "other" if guard and n in dead else "boot"
        elif status in UP:
            if n in draining:
                cls = "drain"
            elif up_s < boot_s or fresh_boot:
                cls = "boot"
            elif up_s < 2 * boot_s and on < sz:
                cls = "boot"
            elif on == 0 and up_s >= 2 * boot_s:
                cls = "sick"
            elif on < sz and n in external_drains:
                cls = "drain?"
            else:
                cls = "ready"
        elif blind:
            cls = _unread_class(state, asked, now, n, n in stopping, on, sz, boot_s, dead)
        else:
            cls = "other"
        if cls in ("ready", "sick") and row.get("unread"):
            cls = "other"
        # thin: a drain that gave up (or died) left it fewer suite units than its size. Not one whose stop is on its way
        slots = sz
        if cls == "ready" and whole(row.get("suite_up")) and row["suite_up"] < sz and n not in stopping:
            cls, slots = "thin", row["suite_up"]
        unseen = blind and cls in ("ready", "thin")   # it serves on, though nothing may be sent to it
        if vm.get("held") or n in held_set:
            cls = "held"
        if guard and (status != "TERMINATED" or n in requested):
            cls = "guarded" if n in guard.levels else cls if n in guard.account else "held"   # no account's: left alone
        age_s = up_s
        if n in minup_at:
            age_s = min(age_s, max(0, int(now - minup_at[n])))
        pr_micro, hourly = vm_price_micro(vm, cfg, prices=prices, st=s)
        # the end of a drain given up: its last job is done and its units stay down. Sick, so an empty queue still drains
        # it; but nothing drains while a job waits, so it may be called back too, or it held its quota for as long as a
        # queue stood. By the mark (let_down) alone: a node whose units never came up has none, and is only sick
        let_down = cls == "sick" and row.get("suite_up") == 0 and n in state["let_down"] and n not in stopping
        nodes.append({
            "name": n, "let_down": let_down, "project": vm["project"], "zone": vm["zone"], "cls": cls,
            "busy": busy, "up_s": up_s, "online": on, "age_s": age_s,
            "size": sz, "slots": slots, "vcpus": vm_vcpus(vm, s), "family": fam,
            "price_micro": pr_micro, "hourly_usd": hourly,
        })
        if guard:   # its upper bound: an unread VM may run as more than its config says
            nodes[-1].update(vcpus=max(nodes[-1]["vcpus"], guard.vcpus(n)), barred=refuse(n), unseen=unseen)
    return nodes


def _budget_drain(v, st, cfg, left, now, vmr, prices, statuses, money):
    running = [vm for vm in cfg["vms"] if st[vm["name"]] in UP]
    cost = sum((vm_price_micro(vm, cfg, prices=prices, st=statuses.get(vm["name"]))[1] or 0.0)
               * vm_bars(cfg, vm)["drain_tail_min"] / 60.0 for vm in running)
    if not running or left > cost:
        return False
    v.undrains = []
    v.budget = True
    stops, _ = drained(v.state["draining"], st, vmr, cfg, now, budget=True)
    v.stops += stops
    for n in stops:
        v.state["draining"].pop(n, None)
    for vm in running:
        n = vm["name"]
        if n not in v.stops and n not in v.state["draining"] and n not in v.state["expected_stops"]:
            v.drains.append(n)
            v.state["draining"][n] = now
    v.why = "the ceiling less the drain's cost: every awake VM drains (%s)" % money
    return True


def _update_history(state, now, need, window_min, mean=False):
    """(history, target, reads in the window, warm): the target is the window's peak need, or its mean (MEAN: rounded
    up, never under the need right now, so a burst that ended stops holding nodes up)."""
    raw = state.get("need_hist") if isinstance(state.get("need_hist"), list) else []
    cutoff = now - window_min * 60 - 600
    hist = [[float(t), int(val)] for t, val in raw if number(t) and number(val) and t >= cutoff]
    hist.append([now, int(need)])
    lo = now - window_min * 60
    in_win = [val for t, val in hist if t >= lo]   # never empty: it holds this tick's need
    target = max(int(need), -(-sum(in_win) // len(in_win))) if mean else max(in_win)
    warm = any(lo - 300 <= t < lo + 150 for t, _ in hist)
    return hist, target, len(in_win), warm


def _not_offered(nd, cfg):
    return region_of(nd["zone"]) in (cfg.get("not_offered") or ())


def _called_back(nodes, cfg, state, dead):
    """The nodes a call-off may bring back, in order: draining, thin and let down, cheapest $/runner-hour first (the drain order
    reversed), the busiest on a tie, then by name. A node whose call-off failed is barred for cool_min (the live
    tick's _run_ssh_drains), so its slots are never credited again on the next tick. An unpriced one is never called
    off: a call-off is a start, and an unpriced VM never starts (past UNPRICED_MAX_S _drain_unpriced would also drain
    it again in this verdict, its slots counted against the shortfall)."""
    barred = state.get("calloff_failed") or {}
    return sorted((nd for nd in nodes if (nd["cls"] in ("drain", "thin") or nd.get("let_down")) and nd["name"] not in dead
                   and nd["name"] not in barred and not nd.get("barred") and nd.get("hourly_usd") is not None
                   and not _not_offered(nd, cfg)),
                  key=lambda nd: (nd["price_micro"], -nd["busy"], nd["name"]))


def _call_off(v, nd, now):
    """ND takes jobs again: a restart for the boot and min_up clocks. The live tick puts all of it back when the
    node's units do not return."""
    n = nd["name"]
    v.undrains.append(n)
    v.state["draining"].pop(n, None)
    v.state["cool_until"].pop(n, None)
    v.state["boot_at"][n] = v.state["minup_at"][n] = now


def _start_waits(bars, state, oldest, now, partial=False):
    """Why a start waits though jobs are unserved, in words; empty when it may go. On a queue read in part no runner
    counts as idle, so a job's age is the only word that no idle runner is about to take it: `start_wait_s` 0, which
    waits for none, waits the default there."""
    wait = bars["start_wait_s"] or (BARS["start_wait_s"] if partial else 0)
    out, last = [], state.get("last_start_at")
    if number(last) and now - last < bars["start_gap_s"]:
        out.append("the gap: last start %d s ago, start_gap_s %d" % (now - last, bars["start_gap_s"]))
    if oldest < wait:
        out.append("the wait: oldest job %d s, start_wait_s %d%s" % (
            oldest, wait, "" if bars["start_wait_s"] else ", the queue read in part"))
    return out


def _shortfall(bars, f):
    """(for starts, for call-offs, runners freeing up): the runners missing, sized once from the tick's figures F and
    before any call-off, which is then paid from it (2026-12-19: sized after them, a call-off was never credited and
    the starts went ahead as if it had not happened). The call-offs' own counts every queued job at any age."""
    base = f["need"] - f["busy_aside"] - (f["live_slots"] - f["boot_slots"])
    if bars["start_wait_s"] > 0:
        def work(jobs):
            return int(jobs * bars["job_min"] * 60 // bars["start_wait_s"])
        turn = 0
        short = work(f["u"]) + base - f["off_serving"]
        back = work(f["u0"]) + base - f["off_serving0"] + f["queued0"] - f["queued"]
    else:
        # busy runners that free up while a node boots, bar those on a draining node: their units stop as jobs end
        turn = f["busy_kept"] // int(bars["turn"]) if bars["turn"] > 0 else 0
        short, back = f["u"], f["u0"]
    return short - f["boot_slots"] - turn, back - f["boot_slots"] - turn, turn


def _start_refusal(nd, by, cfg, left_usd, burn_h, reg_use, all_use):
    """(kind, words) of the limit that keeps ND from starting, or None."""
    q_why = _quota_room(nd["project"], nd["zone"], nd.get("vcpus", nd["size"]), reg_use, all_use, cfg)
    if q_why:
        return "quota", q_why
    if nd["hourly_usd"] is None:
        return "price", UNPRICED
    vb = vm_bars(cfg, by[nd["name"]])
    cost = (burn_h + nd["hourly_usd"]) * (vb["min_up_min"] + vb["drain_tail_min"]) / 60.0
    if cost > left_usd:
        return "ceiling", "ceiling: projected %.2f > %.2f left" % (cost, left_usd)
    return None


WALLS = (("quota", "%d over a CPU quota"), ("ceiling", "%d over the month's ceiling"), ("price", "%d unpriced"),
         ("failed", "%d waiting out a failed start or a preemption"), ("region", "%d in a region marked not offered"),
         ("guard", "%d refused by the spend guard"))


def _wall_words(walls):
    """What kept the stopped nodes left from starting, counted by limit."""
    said = [text % walls[k] for k, text in WALLS if walls.get(k)]
    if not said:
        return "no stopped node left to start"
    if set(k for k in walls if walls[k]) == {"price"}:
        return "every stopped node left is unpriced (no live Spot price, fallback_prices or usd_per_hour)"
    return "no stopped node left within the limits: " + ", ".join(said)


def _start_nodes(v, nodes, by, cfg, order_of, budget, short, left_usd, burn_h, reg_use, all_use, now):
    """Start nodes until SHORT runners are covered or BUDGET starts are made, the order (ORDER_OF the runners still
    missing) read again after each start. Returns (runners still missing, starts left, walls by kind)."""
    blocked = set(v.state["failed_until"]) | set(v.preemptions)
    tried, walls = set(), {}
    for nd in nodes:   # out of the order before anything is sized, so a barred node takes no eligible one's place
        if nd["cls"] == "off" and nd.get("barred"):
            walls["guard"] = walls.get("guard", 0) + 1
            v.skips.append((nd["name"], "%s: %s" % nd["barred"]))
    while budget > 0 and short > 0:
        went = False
        for nd in order_of(short):
            if nd["name"] in tried:
                continue
            tried.add(nd["name"])
            if nd["name"] in blocked:
                walls["failed"] = walls.get("failed", 0) + 1
                continue
            if _not_offered(nd, cfg):
                refused = "region", "region %s is marked not offered" % region_of(nd["zone"])
            else:
                refused = _start_refusal(nd, by, cfg, left_usd, burn_h, reg_use, all_use)
                over = v.refuse(nd["name"], v.starts) if v.refuse and not refused else None
                refused = ("guard", "%s: %s" % over) if over else refused
            if refused:
                walls[refused[0]] = walls.get(refused[0], 0) + 1
                v.skips.append((nd["name"], refused[1]))
                continue
            v.starts.append(nd["name"])
            v.state["boot_at"][nd["name"]] = now
            v.state["cool_until"].pop(nd["name"], None)
            budget -= 1
            short -= nd["size"]
            burn_h += nd["hourly_usd"]
            _quota_add(nd["project"], nd["zone"], nd.get("vcpus", nd["size"]), reg_use, all_use)
            went = True
            break
        if not went:
            break
    return short, budget, walls


def _decide_up(v, nodes, by, cfg, f, waits, left_usd, burn_h, reg_use, all_use, dead, now):
    bars, u, u0 = cfg["bars"], f["u"], f["u0"]
    short, back, turn = _shortfall(bars, f)
    got = 0
    if bars["calloff"]:
        for nd in _called_back(nodes, cfg, v.state, dead):
            if back <= got:
                break
            _call_off(v, nd, now)
            # what it adds: its size less the slots it already counts (a thin node's units up; of a draining one, its
            # busy runners under the turnover rule and none under the work rate, whose base leaves it out)
            had = nd["slots"] if nd["cls"] == "thin" else (0 if bars["start_wait_s"] > 0 else nd["busy"])
            got += nd["size"] - had
    called = "call off %s (%d unserved, %d runners back); " % (", ".join(v.undrains), u0, got) if v.undrains else ""
    if waits or not u:
        v.why = called + "no start: %d unserved" % u0 + (
            ", waiting on " + "; ".join(waits) if waits else ", none past age_s %d yet" % bars["age_s"])
        return
    short -= got
    if short <= 0:
        v.why = called + "nothing: %d unserved, covered by call-offs (%d runners), %d booting (%d runners) and " \
            "~%d runners freeing up" % (u, got, f["boot"], f["boot_slots"], turn)
        return
    left, budget, walls = _start_nodes(v, nodes, by, cfg, lambda s: start_order(nodes, f["live"], bars, s),
                                       int(bars["max_start"]), short, left_usd, burn_h, reg_use, all_use, now)
    if v.starts:
        v.why = called + "start %s (%d unserved, short %d)" % (", ".join(v.starts), u, short)
        if left <= 0:
            return
        v.why += "; "
    else:
        v.why = called
    v.why += "%d more runners wanted, " % left
    if budget <= 0:
        # the per-turn cap is not the quota (2026-12-19: 8 nodes off read "none left")
        v.why += "the per-turn cap: max_start %d; the next after start_gap_s %d%s" % (
            bars["max_start"], bars["start_gap_s"],
            ", once a job still unserved has waited start_wait_s %d" % bars["start_wait_s"] if bars["start_wait_s"] else "")
    else:
        v.why += _wall_words(walls)


def _decide_tiny(v, nodes, by, cfg, live, left_usd, burn_h, reg_use, all_use, now):
    _, _, walls = _start_nodes(v, nodes, by, cfg, lambda s: start_order(nodes, live, cfg["bars"]), 1, 1, left_usd,
                               burn_h, reg_use, all_use, now)
    if v.starts:
        v.why = "start %s (tiny job waiting, no tiny runner online)" % v.starts[0]
    else:
        v.why = "tiny job waiting, " + _wall_words(walls)


def _decide_down(v, nodes, by, cfg, lslots, want, dr, gh_remaining, now):
    bars = cfg["bars"]
    sick = sum(1 for nd in nodes if nd["cls"] == "sick")
    sur = lslots - want
    # the stand-in asks for 8 spare, its smallest node; a node of fewer slots, a thin one too, may go on fewer, or a
    # thin node of 3 idle runners would stay up for good on an empty queue
    least = min((nd["slots"] for nd in nodes if nd["cls"] in ("ready", "thin")), default=int(bars["small_size"]))
    k = sick + (1 if sur > 0 and sur >= min(int(bars["small_size"]), least) else 0)
    k = min(k, int(bars["per_tick_drain"]), max(0, int(bars["max_drain"]) - dr))
    if k <= 0:
        v.why = "nothing: live %d runners, want %d, %d draining%s" % (
            lslots, want, dr, " (max_drain %d)" % bars["max_drain"] if dr >= int(bars["max_drain"]) else "")
        return
    if gh_remaining is not None:
        # no part of max_drain, but each drain under way spends the API budget; never reserved past max_drain of them, or
        # one account's withdrawal would keep the other's idle VMs up on a full budget
        dr += sum(1 for nd in nodes if nd["cls"] == "guarded" and nd["name"] in v.state["draining"])
        dr = min(dr, int(bars["max_drain"]))
        reserve = int(bars["gh_budget_per_drain"]) * dr
        if gh_remaining - reserve < int(bars["gh_budget_min"]):
            v.why = "no new drain: GitHub API budget %d, less %d for each of %d drains in flight, is under %d" % (
                gh_remaining, int(bars["gh_budget_per_drain"]), dr, int(bars["gh_budget_min"]))
            return
    cool = v.state["cool_until"]
    cands, kept = [], {}
    for nd in nodes:
        if nd["cls"] not in ("ready", "thin", "sick"):
            continue
        if nd.get("unseen"):
            why = "its state unread"
        elif nd["name"] in cool:
            why = "cooling after a failed drain"
        elif nd["cls"] == "sick":
            why = None
        elif nd["age_s"] < vm_bars(cfg, by[nd["name"]])["min_up_min"] * 60:
            why = "up under min_up_min"
        elif sur < nd["slots"]:
            why = "too big for the %d spare" % sur
        else:
            why = None
        if why:
            kept.setdefault(why, []).append(nd["name"])
        else:
            cands.append(nd)
    cands.sort(key=lambda nd: (0 if nd["cls"] == "sick" else 1, -nd["price_micro"], -nd["size"], -nd["up_s"], nd["name"]))
    picked = [nd["name"] for nd in cands[:k]]   # beside what the spend guard already drains
    for n in picked:
        v.drains.append(n)
        v.state["draining"][n] = now
    if picked:
        first = cands[0]
        if first["cls"] == "sick":
            v.why = "drain %s (up with no suite runner online, queue 0)" % ", ".join(picked)
        else:
            v.why = "drain %s (live %d runners > want %d, %d busy, queue 0)" % (
                ", ".join(picked), lslots, want, first["busy"])
    else:
        v.why = "live %d runners > want %d, none eligible to drain: %s" % (
            lslots, want, "; ".join("%s %s" % (", ".join(names), why) for why, names in sorted(kept.items())))


def _this_boot(state, retried, by, cfg, st, account, now):
    """Under the guard, over the VMs of its ACCOUNTs: take out of STATE each drain and sent stop from before the present boot
    of one that is up, which cleared what held the units. _withdraw() begins such a drain anew. Returns (the stops still
    to retry, the VMs on their way up or younger than their boot's grace: no unit up is no proof there)."""
    up = {n: state["started"][n] for n in account if st[n] in UP}
    old = {n for n, t in up.items() if min(state["draining"].get(n, math.inf), state["stop_at"].get(n, math.inf)) < t}
    for key in ("draining", "stop_at"):
        state[key] = {n: t for n, t in state[key].items() if n not in old}
    state["expected_stops"] = [n for n in state["expected_stops"] if n not in old]
    return [n for n in retried if n not in old], {
        n for n in account if st[n] in WAKING or n in up and now - up[n] < vm_bars(cfg, by[n])["boot_s"]}


def _init_state(state, by, st, running, up_since, now, cfg, guard=None):
    """The saved STATE cut to what still holds, the stops to retry and _this_boot()'s young VMs. Under GUARD an unread VM's
    start stays on record, and a describe that reads a newer one takes its place."""
    guarded = bool(guard)
    draining = {n: t for n, t in (state.get("draining") or {}).items()
                if n in by and number(t) and (st[n] in UP + WAKING or st[n] is None)} if isinstance(
        state.get("draining"), dict) else {}
    expected = [n for n in (state.get("expected_stops") or []) if n in by and st[n] not in DOWN]
    expected, stop_at, retried = expected_retry(state, st, expected, draining, now)
    started = {n: t for n, t in (state.get("started") or {}).items() if (n in running or guarded and n in by and st[n] is None) and number(t)} if isinstance(
        state.get("started"), dict) else {}
    for n in running:
        started[n] = up_since(n) if guarded else started.get(n, up_since(n))
    boot_at = {n: t for n, t in (state.get("boot_at") or {}).items()
               if n in by and number(t) and st[n] not in DOWN} if isinstance(
        state.get("boot_at"), dict) else {}
    minup_at = {n: t for n, t in (state.get("minup_at") or {}).items()
                if n in by and number(t) and st[n] in UP + WAKING} if isinstance(state.get("minup_at"), dict) else {}
    cool_until = {n: t for n, t in (state.get("cool_until") or {}).items()
                  if n in by and number(t) and t > now} if isinstance(state.get("cool_until"), dict) else {}
    failed_until = {n: t for n, t in (state.get("failed_until") or {}).items()
                    if n in by and number(t) and t > now} if isinstance(state.get("failed_until"), dict) else {}
    hist = state.get("need_hist") if isinstance(state.get("need_hist"), list) else []
    calloff_failed = {n: t for n, t in (state.get("calloff_failed") or {}).items()
                      if n in by and number(t) and t > now} if isinstance(state.get("calloff_failed"), dict) else {}
    # set by the live tick before a drain first touches a node's units; it ends with a call-off that took, or the stop
    let_down = {n: t for n, t in (state.get("let_down") or {}).items()
                if n in by and number(t) and (st[n] in UP or st[n] is None)} if isinstance(state.get("let_down"), dict) else {}
    unpriced_since = {n: t for n, t in (state.get("unpriced_since") or {}).items()
                      if (n in running or (n in by and st[n] is None)) and number(t)} if isinstance(
        state.get("unpriced_since"), dict) else {}
    out = {
        "last_tick": now, "draining": dict(draining), "expected_stops": expected, "stop_at": stop_at,
        "started": started, "boot_at": boot_at, "minup_at": minup_at, "cool_until": cool_until,
        "failed_until": failed_until, "need_hist": hist,
        "held": list(state.get("held") or []), "retired": list(state.get("retired") or []),
        "unpriced_since": unpriced_since, "calloff_failed": calloff_failed, "let_down": let_down,
    }
    if number(state.get("last_start_at")) and state["last_start_at"] <= now:
        out["last_start_at"] = state["last_start_at"]   # set by whoever sends a start, once it went (apply_moves)
    return (out, *(_this_boot(out, retried, by, cfg, st, guard.account, now) if guard else (
        retried, frozenset())))


def _tally_nodes(nodes):
    """The live fleet by class: node counts, then the runner slots that count toward the drain floor."""
    def cnt(c):
        return sum(1 for nd in nodes if nd["cls"] == c)

    return {"live": cnt("ready") + cnt("boot") + cnt("thin"), "ready": cnt("ready"), "boot": cnt("boot"),
            "thin": cnt("thin"), "draining": cnt("drain"),
            "live_slots": sum(nd["slots"] for nd in nodes if nd["cls"] in ("ready", "boot", "thin")),
            "boot_slots": sum(nd["size"] for nd in nodes if nd["cls"] == "boot")}


def _unserved(qh, ql, idle_h, idle_l):
    """Queued jobs no idle runner can take: a heavy one needs an idle heavy runner, a light one takes either."""
    uh = max(0, qh - idle_h)
    return uh + max(0, ql - idle_l - max(0, idle_h - qh))


def _summarize_and_choose(v, nodes, by, cfg, rd, left, burn_h, gh_remaining, dead, now):
    reg_use, all_use = _quota_init(nodes, cfg)
    idle_g = sum(nd["online"] - nd["busy"] for nd in nodes
                 if nd["cls"] in ("ready", "thin") and nd["online"] > nd["busy"])
    busy_g = sum(nd["busy"] for nd in nodes)
    mho, mhb = rd.get("off_heavy_on", 0), rd.get("off_heavy_busy", 0)
    mlo, mlb = rd.get("off_light_on", 0), rd.get("off_light_busy", 0)
    tny = rd.get("off_tiny_on", 0)
    qh, ql, qt = rd.get("qh", rd.get("queued", 0)), rd.get("ql", 0), rd.get("qt", 0)
    qh0, ql0 = rd.get("qh0", qh), rd.get("ql0", ql)
    q_total, busy_total = qh + ql, busy_g + mhb + mlb
    need = busy_total + q_total
    idle_h, idle_l = idle_g + (mho - mhb), mlo - mlb
    partial, taken = bool(rd.get("partial")), 0
    if partial:
        # A runner busy on a run not read looks idle here, and the cap drops the running runs first: 90 of them hid 141
        # queued jobs for half an hour. None counts, in the size of a start neither (TAKEN: as if each had a job), and
        # a start rests on the oldest job's wait alone (_start_waits).
        taken, idle_h, idle_l = idle_h, 0, 0
    u = _unserved(qh, ql, idle_h, idle_l)
    u0 = max(u, _unserved(qh0, ql0, idle_h, idle_l))
    bars = cfg["bars"]
    hist, peak, nhist, warm = _update_history(v.state, now, need, bars["window_min"], bars["window_mean"])
    if not partial:   # its need reads low: kept, it would pull the drain floor down for a whole window
        v.state["need_hist"] = hist
    want = max(0, (peak * (100 + int(bars["head_pct"]))) // 100 - mho - mlo)
    t = _tally_nodes(nodes)
    live, lslots, dr_cnt = t["live"], t["live_slots"], t["draining"]
    v.summary = dict(t, **{
        "need": need, "peak": peak, "want": want, "warm": warm, "nhist": nhist,
        "busy_nodes": busy_g, "off_heavy_on": mho, "off_heavy_busy": mhb,
        "off_light_on": mlo, "off_light_busy": mlb, "off_tiny_on": tny,
        "qh": qh, "ql": ql, "qt": qt, "unserved": u, "unserved_any_age": u0,
        "off": sum(1 for nd in nodes if nd["cls"] == "off"),
        "held": sum(1 for nd in nodes if nd["cls"] == "held"),
    })
    if v.intents is not None:
        v.summary["guarded"] = sum(1 for nd in nodes if nd["cls"] == "guarded")
    eff_gh = gh_remaining if gh_remaining is not None else rd.get("gh_remaining")
    waits = _start_waits(bars, v.state, rd.get("oldest_wait_s", 0), now, partial) if u > 0 else []
    back = sum(1 for nd in nodes if (nd["cls"] in ("drain", "thin") or nd.get("let_down")) and not nd.get("barred"))
    if u > 0 or (u0 > 0 and bars["calloff"] and back > 0):
        # Two busy counts the stand-in's sizing gets wrong. A runner busy on a held or unread node is in `need` while its
        # slots are in no live count: read as a runner missing, a held node of 16 started two VMs for 2 jobs; a
        # draining node the guard bars too, since no call-off can pay it back. And an idle light-only runner past the
        # light jobs serves none of the queue: subtracted, 20 of them hid 10 heavy jobs.
        f = dict(t, need=need + taken, u=u, u0=u0, queued=q_total, queued0=qh0 + ql0,
                 busy_aside=sum(nd["busy"] for nd in nodes if nd["cls"] in ("held", "other", "guarded")
                                or nd["cls"] == "drain" and nd.get("barred")),
                 off_serving=mho + mlb + min(idle_l, ql), off_serving0=mho + mlb + min(idle_l, ql0),
                 busy_kept=busy_total - sum(nd["busy"] for nd in nodes if nd["cls"] in ("drain", "guarded")))
        _decide_up(v, nodes, by, cfg, f, waits, left, burn_h, reg_use, all_use, set(dead), now)
    elif qt > 0 and tny == 0 and live == 0:
        _decide_tiny(v, nodes, by, cfg, live, left, burn_h, reg_use, all_use, now)
    elif lslots < want and back > 0 and bars["calloff"]:
        cands = _called_back(nodes, cfg, v.state, set(dead))
        if cands:
            _call_off(v, cands[0], now)
            v.why = "call off drain of %s (live %d runners < want %d)" % (cands[0]["name"], lslots, want)
        else:
            v.why = "nothing: live %d runners < want %d, draining nodes dead, unpriced or barred after a failed " \
                "call-off" % (lslots, want)
    elif q_total > 0:
        v.why = "nothing: %d queued, idle runners will take them — no drain while a suite job is queued" % q_total
    elif partial:
        v.why = "nothing: the queue was read in part (GitHub's API budget is short, or it lists fewer runs than it " \
            "counts) — no drain on it"
    elif t["boot"] > 0:
        v.why = "nothing: %d booting — no drain until it is judged with its runners online" % t["boot"]
    elif not warm:
        v.why = "nothing: history shorter than %d min" % int(bars["window_min"])
    else:
        _decide_down(v, nodes, by, cfg, lslots, want, dr_cnt, eff_gh, now)


def held_names(cfg, state):
    """The VMs nobody may stop but the ceiling: `held` in the config or in the rule's state."""
    return {vm["name"] for vm in cfg["vms"] if vm.get("held")} | set(state.get("held") or ())


def _release_held(v, held, now):
    """A hold placed on a VM already draining ends its drain: called off, so its stopped units come back. One whose
    call-off just failed stays listed until calloff_failed lapses, for the next try, and is never stepped or stopped."""
    barred = v.state.get("calloff_failed") or {}
    # let_down: one whose drain was given up before the hold; nothing else moves a held VM, so its units ran down for good
    for n in sorted((set(v.state["draining"]) | set(v.state["let_down"])) & held):
        # under the guard one whose stop is on record waits too: that stop would outlive the call-off, on units nothing holds
        if n not in barred and not (v.refuse and (n in v.state["expected_stops"] or v.refuse(n))):
            v.undrains.append(n)
            v.state["draining"].pop(n, None)
            v.state["boot_at"][n] = v.state["minup_at"][n] = now


def _drain_unpriced(v, by, cfg, running, statuses, prices, now, held, drain=True):
    """Drain a RUNNING VM no price has read for UNPRICED_MAX_S: its seconds are owed, out of the month's spend and
    the ceiling, so it may not run on unbilled. A drain stops idle runners only and never kills a job. A held VM is
    never drained, so it goes to v.unpriced_held, which the live tick alarms on as it does on a drain. DRAIN False (a
    queue read in part, where a busy runner may look idle) drains none; the clocks and the held ones' alarm need no
    busy count and go on."""
    unpriced = [n for n in running if vm_price_micro(by[n], cfg, prices=prices, st=statuses.get(n))[1] is None]
    was = v.state.get("unpriced_since") or {}
    since = {n: was.get(n, now) for n in unpriced}
    v.state["unpriced_since"] = dict({n: t for n, t in was.items() if n not in running}, **since)   # an unread VM's clock goes on
    for n in unpriced:
        if now - since[n] < UNPRICED_MAX_S:
            continue
        if n in held:
            v.unpriced_held.append(n)
        elif drain and n not in v.state["draining"] and n not in (v.state.get("cool_until") or {}):
            v.unpriced.append(n)
            v.drains.append(n)
            v.state["draining"][n] = now
    if v.unpriced:
        v.why += "; unpriced %d min or more, drained: %s" % (UNPRICED_MAX_S // 60, ", ".join(v.unpriced))
    if v.unpriced_held:
        v.why += "; unpriced %d min or more, %s, not drained: %s" % (
            UNPRICED_MAX_S // 60, "held or of no account" if v.guard else "held", ", ".join(v.unpriced_held))


def _look_again(v, nodes, by, cfg, rd, gh_remaining, now):
    """A stuck drain failed and freed a drain slot: the NODES classified anew with the full rules, and `down` once more."""
    # A VM this tick stops (a drain just done, or one already expected to stop) is no candidate: it left
    # `draining` above, so it would read RUNNING with nothing online, i.e. sick, and take the drain slot. It
    # keeps a `stopping` class, neither sick nor a candidate, so the keep-alive's quota still counts its vCPUs.
    stopping = set(v.stops) | set(v.state.get("expected_stops") or ())
    for nd in nodes:
        if nd["name"] in stopping:
            nd["cls"] = "stopping"
    v.nodes = nodes
    t = _tally_nodes(nodes)
    v.summary.update(t)
    if not v.starts and not v.drains and not v.undrains and v.summary.get("unserved", 0) == 0:
        if v.summary.get("qh", 0) + v.summary.get("ql", 0) == 0 and t["boot"] == 0 and v.summary.get("warm"):
            _decide_down(v, nodes, by, cfg, t["live_slots"], v.summary["want"], t["draining"],
                         gh_remaining if gh_remaining is not None else rd.get("gh_remaining"), now)


def _withdraw(v, guard, st, busy, now, fresh):
    """What the spend guard withdraws, in its order: the VMs that may be up, a drain begun on each one running. With no
    FRESH reading they are named alone: the live tick reaches no unit then, and a drain on record whose units nothing
    holds would let the next verdict stop a VM still booting."""
    v.intents = guard.intents([n for n in st if st[n] not in DOWN], busy)
    for n in (x["name"] for x in v.intents) if fresh else ():
        if st[n] in UP and n not in v.state["draining"] and n not in v.state["expected_stops"]:
            v.drains.append(n)
            v.state["draining"][n] = now
    return "; the spend guard withdraws: " + ", ".join("%(name)s (%(account)s, %(state)s)" % x for x in v.intents) if v.intents else ""


def judge(rd, statuses, cfg, spend, state, now, prices=None, requested=(), dead=(),
          gh_remaining=None, external_drains=(), guard=None, calloffs=True):
    """Pure tick judgement: returns Verdict(starts, drains, stops, undrains, skips, summary, nodes, why, state). GUARD is
    burst_limits.Guard's, made for CFG from STATUSES' describes. Without CALLOFFS no drain, a held VM's too, is called off."""
    v, state = Verdict(), state if isinstance(state, dict) else {}
    cfg = cfg if calloffs else dict(cfg, bars=dict(cfg["bars"], calloff=False))
    names = [vm["name"] for vm in cfg["vms"]]
    by = {vm["name"]: vm for vm in cfg["vms"]}
    statuses = canonical(statuses) if isinstance(statuses, dict) else {}
    st = {n: (statuses.get(n) or {}).get("status") if isinstance(statuses.get(n), dict) else None for n in names}
    unread = [n for n in names if st[n] is None]
    v.absent = [n for n in names if st[n] == ABSENT]
    running = [n for n in names if st[n] in UP]
    booting_raw = [n for n in names if st[n] in WAKING]

    def up_since(n):
        s = (statuses.get(n) or {}).get("last_start")
        return s if number(s) else (state.get("started") or {}).get(n, now)

    v.state, retried, v.young = _init_state(state, by, st, running, up_since, now, cfg, guard)
    power, pending = power_memory(state, st, cfg["vms"])
    v.state.update(power=power, pending_preemptions=pending)
    left = cfg["month_ceiling_usd"] - disk_month(cfg) - spend
    # what a start is projected on top of: the VMs up, and those on their way (booting, or asked for and still asleep)
    burning = running + booting_raw + [n for n in names if n in requested and st[n] in SLEEP]
    burn_h = sum((vm_price_micro(by[n], cfg, prices=prices, st=statuses.get(n))[1] or 0.0) for n in burning)
    money = "%.2f of %.2f USD committed (%.2f compute, %.2f disks); %.2f left" % (
        spend + disk_month(cfg), cfg["month_ceiling_usd"], spend, disk_month(cfg), left)
    fresh = isinstance(rd, dict) and number(rd.get("at")) and 0 <= now - rd["at"] <= READING_MAX
    if fresh:
        vr = rd.get("vm_runners") or {}
        v.tally = {"queued": rd.get("queued"), "busy": {n: (vr.get(n) or {}).get("all_busy", (vr.get(n) or {}).get("busy"))
                                                        for n in names}}
    withdrawn = ""
    if guard:
        v.guard, v.refuse = guard, lambda n, starts=(): guard.refusal(n, starts, unread)
        # a hold keeps a drain in force too: ended by a clock, its VM would serve again on an account that starts nothing
        v.keeps = lambda n: n in guard.levels or (v.refuse(n) or ("",))[0] == "account"
        withdrawn = _withdraw(v, guard, st, (v.tally.get("busy") or {}), now, fresh)
        left = math.inf   # the guard's to judge: its accounts' state and refusal() hold the ceiling
    if (running or booting_raw or unread) and left <= 0:
        v.stops = running + booting_raw + unread
        v.state["draining"] = {}
        v.why = "the ceiling: nothing left this month, every VM up stopped, busy or not (%s)" % money
        return v.remember_stops(now)
    if (unread and not guard) or not fresh:
        what = ("the state of %s unread" % ", ".join(unread)) if unread and not guard else (
            "no reading" if rd is None or not number(rd.get("at")) else "the reading is %d s old" % (now - rd["at"]))
        v.why = "%s: nothing moved (%s)" % (what, money) + withdrawn
        return v

    v.preemptions = [n for n in pending if st[n] in SLEEP]
    v.state["pending_preemptions"] = [n for n in pending if n not in v.preemptions]
    v.stops = list(v.preemptions)
    vmr = rd["vm_runners"]
    if not guard and _budget_drain(v, st, cfg, left, now, vmr, prices, statuses, money):
        if v.stops:
            v.why += "; stopped, drained: " + ", ".join(v.stops)
        return v.remember_stops(now)

    held = guard.aside(held_names(cfg, v.state)) if guard else held_names(cfg, v.state)
    _release_held(v, held if calloffs else set(), now)

    def classify():
        return _classify_nodes(cfg, statuses, st, rd, v.state, now, prices, requested, set(external_drains), up_since,
                               guard, v.refuse, dead)

    nodes = v.nodes = classify()
    # Pre-check calloff before stopping drained VMs so a queue with calloff=True rescues a quiet draining VM
    # (none the guard withdraws only now: a VM still booting reads no unit either, and nothing holds its units down yet)
    pre_draining = {n: t for n, t in v.state["draining"].items() if n not in v.drains}
    _summarize_and_choose(v, nodes, by, cfg, rd, left, burn_h, gh_remaining, dead, now)
    # a runner busy on a run not read looks idle: nothing drains or stops on a read in part
    _drain_unpriced(v, by, cfg, running, statuses, prices, now, held, drain=not rd.get("partial"))
    still_draining = {} if rd.get("partial") else {
        n: t for n, t in pre_draining.items() if n in v.state["draining"] and n not in held | v.young}
    kept = {n for n in still_draining if v.keeps(n)} if guard else None
    done_stops, failed_drains = drained(still_draining, st, vmr, cfg, now,
                                        stuck=v.stuck, cool_until=v.state["cool_until"], kept=kept)
    if guard:   # its own first
        order = [x["name"] for x in v.intents]
        done_stops.sort(key=lambda n: order.index(n) if n in order else len(order))
    for n in done_stops + failed_drains:
        v.state["draining"].pop(n, None)
    v.stops += [n for n in done_stops if n not in v.stops]
    if failed_drains:
        _look_again(v, classify(), by, cfg, rd, gh_remaining, now)
    if v.preemptions:
        v.why += "; preempted: " + ", ".join(v.preemptions)
    freed = sorted(set(v.undrains) & held)
    if freed:
        v.why += "; held, calling its drain off: " + ", ".join(freed)
    if done_stops:
        v.why += "; stopped, drained: " + ", ".join(done_stops)
    if failed_drains:
        v.why += "; drain timed out, cooled: " + ", ".join(failed_drains)
    if retried:
        v.why += "; a stop that did not take, draining again: " + ", ".join(retried)
    v.why += withdrawn
    return v.remember_stops(now)
