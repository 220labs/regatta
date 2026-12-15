"""overflow — the rule that keeps an overflow host's CI runners out of the pool until the primaries cannot take
the Linux share (ci-provider's `--overflow`; wharf's README, "Overflow runners"). Pure: GitHub's answer and the
hosts' units go in, the moves come out; ci-provider reads, writes and logs. Python 3.9, stdlib only.

Why a rule at all (the owner, 2026-11-16, in paraphrase: prefer one host's runners, and use another's only while
the first's are all busy or offline): GitHub Actions has no runner preference. Any idle runner whose labels hold
every label a queued job asks for may take it, and a job must match every label, so no label set expresses a
fallback. An overflow host's runners are kept stopped (offline to GitHub, so no job reaches them) and started only
while the primaries cannot serve.

The rule, judged once a tick (every minute, the ops desk's job):
  start  one or two runners a tick, up to the host's slots, while a Linux-share job has waited START_WAIT or more
         with no primary runner online and idle that carries it (an idle primary of the job's arch holds every start
         for a job of the share's labels, a burst bigger than the idle primaries included: the owner's word, the overflow only while the
         primaries are all busy or unavailable; docs/runner-overflow-2026-11-17.md D1-A) and no overflow runner up and idle to
         take it, one start a waiting job; with no primary online (all offline, or none registered) the overflow
         takes the whole share once two ticks at least 30 s apart, each within GAP of the last, read it so (a one-job primary reads offline between its
         containers): started up to the slots with or without a queued job. A job only an overflow runner can carry,
         whose carriers are down for lack of room, has the slot freed: idle runners up there that can take no queued
         job are stopped, and the next tick starts the carrier.
  stop   one or two runners a tick, each one GitHub says is online and not busy, only once the primaries have had
         an online idle runner and no Linux-share job has been queued for QUIET together, on every tick of it; bar
         the stops that make room (start, above), one a waiting job, of runners no queued job could use.
         A busy runner, or one GitHub lists offline or not at all, is never stopped.
  hold   anything else; and a read that failed (GitHub's runners, its queued jobs, a host's units) changes nothing,
         bar the quiet and offline clocks, which start again: a minute nobody saw is no quiet minute.

Which jobs are the Linux share: the labels the share's runs-on asks for (the repository variable
CI_LINUX_RUNS_ON, which check-linux.yml's `suite` jobs run on), read by the caller and passed in; a queued job
whose labels are all among them, GitHub's architecture labels aside (linux-fast.json adds one to every share job),
is a share job, and an idle primary holds its start only when it carries the job's arch too. A primary is a runner of the repo on no overflow host that carries
every one of them, and an overflow runner is counted only when it carries them too, so a label either side has
beyond the share (an arch, a capability another runs-on asks for) never makes a runner either, and a Mac's runner is
neither. A job's arch label does decide who serves it: an idle primary holds only a job it carries, and a share job
of an arch no overflow runner that has not failed carries is none of the overflow's (it holds no quiet stop).

A unit that failed with the entry's own exit 3 (a runner that can take no job, a version GitHub retired:
RestartPreventExitStatus) is neither up nor down, as a start would only undo that; the caller reads it as FAILED
and the why line names it. A unit failed any other way (a stop past podman's timeout, 137) is down, and starts.

A queued job no primary can carry but an overflow runner can (a label only the overflow runners have) counts
as a share job too: else the tick would stop the only runners that could take it. A primary's idleness never holds
its start (no primary can take it), and only a runner that is not FAILED counts as its carrier: a job only a failed
runner could take is no share job, so it never holds the quiet clock off for good. Each waiting job is served by
one start at most, the job with the fewest carriers first, so a job one runner alone can take is not left behind
a plain share job that any could.
The quiet clock needs consecutive ticks: a tick more than GAP after the last one, or none before, starts it again.

Ownership (the finish review, 2026-11-19): a unit is this repo's only where the caller says so (`owned`, read from
the runner dir's `.runner`): a runner is named by its capabilities, never its host, so another repo's unit on an
overflow host may share a name with one of this repo's primaries, and a match by name alone would stop it.
A unit whose start failed (the caller's move, or a unit this tick started that failed within SKIP_FOR) is skipped
for SKIP_FOR, so the next carrier is tried. A unit up that GitHub lists offline (booting, or between its one-job
containers) counts as a carrier still on its way for one reading, so a waiting job gets no second start.
Keep-alive: GitHub drops a runner not connected for 14 days, so while quiet, with no overflow runner up, the one
longest unconnected past KEEPALIVE is started, and the quiet rule stops it again. A runner the tick once saw as
this repo's (`known`) whose unit stays but GitHub no longer lists is `dropped`, which the caller alarms on.
"""
import datetime as dt

ARCH = {"x64", "arm", "arm64"}   # GitHub's automatic architecture labels, as .github/ci/linux-routing.py's AUTOMATIC
START_WAIT = 60      # s a Linux-share job waits before an overflow runner starts for it (the brief's 60 s)
QUIET = 5 * 60       # s the primaries are idle with nothing queued before an overflow runner stops
PER_TICK = 2         # runners started or stopped in one tick at most
GAP = 150            # s between two ticks past which the quiet clock starts again (the job runs every 60 s)
UP = ("active", "activating", "reloading")   # a unit state that holds, or is about to hold, a listener
FAILED = "failed"
SKIP_FOR = 15 * 60          # s a unit whose start failed is skipped, so the next carrier is tried
KEEPALIVE = 7 * 24 * 3600   # s an overflow runner may go unconnected before a quiet tick starts it (GitHub: 14 days)


def lowered(labels):
    return {str(l).lower() for l in labels or ()}


def runner_labels(r):
    return lowered(l.get("name") for l in r.get("labels") or [] if isinstance(l, dict))


def stamp(text):
    """Epoch seconds from GitHub's ISO time, None for anything else."""
    try:
        t = dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    if not t.tzinfo:
        t = t.replace(tzinfo=dt.timezone.utc)
    return t.timestamp()


def instance_key(name):
    """`box-ci-runner-3` after `box-ci-runner-2` and `box-ci-runner-12` after both: a name's trailing number
    read as a number, so starts and stops walk the instances in order."""
    head, sep, tail = name.rpartition("-")
    return (head, int(tail)) if sep and tail.isdigit() else (name, 0)


class Tick:
    """One tick's verdict: starts and stops as (host, name), why it moved or held, and the next state."""

    def __init__(self):
        self.starts, self.stops, self.why, self.state, self.dropped = [], [], "", {}, []

    def as_dict(self):
        return {"starts": [list(x) for x in self.starts], "stops": [list(x) for x in self.stops],
                "why": self.why, "state": self.state, "dropped": self.dropped}


def names_at(state, key):
    """{name: epoch} from STATE[KEY], anything else dropped."""
    v = state.get(key) if isinstance(state, dict) else None
    return {k: x for k, x in v.items() if isinstance(k, str) and isinstance(x, (int, float))} if isinstance(v, dict) else {}


KEPT = ("known", "last_up", "last_start", "start_fail", "pending")


def kept(state):
    """What a reset keeps (a failed read, the switch off): the clocks start again, the per-runner memory stays."""
    return {k: state[k] for k in KEPT if isinstance(state, dict) and k in state}


def judge(runners, jobs, units, slots, state, now, share, owned=None, excluded=(), draining=(), away=()):
    """The tick's verdict.

    runners  GitHub's runner list for the repo (`actions/runners`'s `runners`), each with name, status, busy,
             labels
    jobs     the repo's queued jobs (`actions/runs/<id>/jobs`, status `queued`), each with labels, created_at
    units    {host: {runner name: systemd ActiveState}} for every overflow host, every `ci-runner-<name>.service`
             unit it holds (another repo's too: the slots are the host's)
    slots    {host: how many runners it may hold up at once}
    state    the last tick's state for this repo ({} the first time): quiet_since, offline_since, last_tick
    now      epoch seconds
    share    the labels the Linux share's runs-on asks for (CI_LINUX_RUNS_ON), non-empty
    owned    {host: names of its units this repo's runners run} (their `.runner`); None: every unit
    excluded runner names that are never primaries, though no host in `units` runs them (a burst VM's)
    draining hosts on their way to sleep: no start is spent on their units, no job counted as theirs to take
    away     runner prefixes of hosts not read this tick (asleep, or their ssh unread): what is known of their
             runners is kept, so a registration GitHub drops meanwhile still reads as dropped once the host is back
    """
    t = Tick()
    share = lowered(share)
    by_name = {r.get("name"): r for r in runners if isinstance(r, dict) and r.get("name")}
    host_of = {n: h for h, us in units.items() for n in us if owned is None or n in owned.get(h, ())}
    # an overflow runner is one a host's unit runs, GitHub lists for this repo, and that carries the share's labels:
    # a unit GitHub does not list is another repo's, or a registration GitHub dropped, never ours to move
    ours = {n: h for n, h in host_of.items() if n in by_name and share <= runner_labels(by_name[n])}
    t.state = {"last_tick": now}
    # per-runner memory: known (seen as ours), last_up (GitHub online: the 14-day clock), last_start, start_fail
    known = set(state.get("known") or []) if isinstance(state.get("known"), list) else set()
    known |= set(ours)
    t.dropped = sorted(n for n in known if n in host_of and n not in by_name)

    def elsewhere(n):
        return any(n == p or n.startswith(p + "-") for p in away)
    t.state["known"] = sorted(n for n in known if n in host_of or elsewhere(n))
    last_up = names_at(state, "last_up")
    for n in ours:
        if by_name[n].get("status") == "online" or n not in last_up:
            last_up[n] = now   # first seen counts as connected: no keep-alive storm at the first tick
    t.state["last_up"] = {n: x for n, x in last_up.items() if n in ours or elsewhere(n)}
    last_start = {n: x for n, x in names_at(state, "last_start").items() if n in ours and now - x < SKIP_FOR}
    start_fail = {n: x for n, x in names_at(state, "start_fail").items() if n in ours and now - x < SKIP_FOR}
    for n in ours:
        # started by a tick within SKIP_FOR and failed since (`--no-block` returned before the failure)
        if n in last_start and units[ours[n]].get(n) == "failed-other" and n not in start_fail:
            start_fail[n] = now
    t.state["last_start"], t.state["start_fail"] = last_start, start_fail
    if not ours:
        t.why = "no overflow runner: no overflow host's unit is a runner GitHub lists for this repo with the share's labels"
        return t
    primaries = [r for n, r in by_name.items() if n not in host_of and n not in excluded and share <= runner_labels(r)]
    online = [r for r in primaries if r.get("status") == "online"]
    idle = [r for r in online if not r.get("busy")]
    up = {n: h for n, h in ours.items() if units[h].get(n) in UP}
    failed = sorted(n for n in ours if units[ours[n]].get(n) == FAILED)
    down = sorted((n for n in ours if n not in up and n not in failed and n not in start_fail
                   and ours[n] not in draining), key=instance_key)
    skipped = sorted(n for n in ours if n in start_fail and n not in up and n not in failed)

    def ours_only(labels):
        # no runner off the overflow hosts carries it, and an overflow runner that has not failed does
        return (not any(labels <= runner_labels(r) for n, r in by_name.items() if n not in host_of and n not in excluded)
                and any(labels <= runner_labels(by_name[n]) for n in ours if n not in failed))
    def in_share(labels):
        # GitHub's architecture labels aside: linux-fast.json narrows every share job to one (x64-light, 2026-12-03),
        # and a job of the share's labels plus an arch is still the share's, served by whichever runner carries both;
        # one of an arch no overflow runner that has not failed carries is none of the overflow's (the heavy suites'
        # ARM64 jobs beside X64 overflow runners), so it neither holds the quiet stop nor reads as slots full
        # Since 2026-12-14 every share job also asks a logical pool (linux-heavy, linux-light: linux-fast.json) on top
        # of the share's labels: such a job is the share's too, and the overflow's only where one of its runners
        # carries the pool, as with an arch
        if labels <= share:
            return True
        if not (labels - ARCH <= share or share <= labels):
            return False
        return any(labels <= runner_labels(by_name[n]) for n in ours if n not in failed)

    linux = [j for j in jobs if isinstance(j, dict) and lowered(j.get("labels"))
             and (in_share(lowered(j.get("labels"))) or ours_only(lowered(j.get("labels"))))]
    # a job waits for the overflow once it has waited START_WAIT and nothing free can take it: a job of the share's
    # labels while no primary is idle (D1-A: an idle primary that carries it holds the start), and no overflow runner up and idle
    # carries it (GitHub will hand it the job); one only an overflow runner can carry, whatever the primaries do
    free = [by_name[n] for n in up if by_name[n].get("status") == "online" and not by_name[n].get("busy")
            and up[n] not in draining]
    # up but offline on GitHub (booting, or between one-job containers): a carrier on its way for one reading; on
    # the second reading in a row it counts no more (a runner that never connects holds no job off for good)
    pending_was = set(state.get("pending") or []) if isinstance(state.get("pending"), list) else set()
    up_off = sorted(n for n in up if by_name[n].get("status") != "online" and not by_name[n].get("busy"))
    t.state["pending"] = up_off
    free += [by_name[n] for n in up_off if n not in pending_was and up[n] not in draining]
    # one job a free runner: two jobs and one free overflow runner leave one waiting. The job fewest free runners can
    # carry is matched first, then the one fewest overflow runners that have not failed can (a tie: the older), so a
    # free runner that alone carries a job's label is never given to a plain share job ahead of it
    waited, need, taken = [], [], set()
    aged = [(at, lab) for at, lab in ((stamp(j.get("created_at")), lowered(j.get("labels"))) for j in linux)
            if at is not None and now - at >= START_WAIT
            and not (in_share(lab) and any(lab <= runner_labels(r) for r in idle))]
    for at, lab in sorted(aged, key=lambda x: (sum(1 for r in free if x[1] <= runner_labels(r)),
                                                sum(1 for n in ours if n not in failed and x[1] <= runner_labels(by_name[n])),
                                                x[0])):
        r = next((r for r in free if id(r) not in taken and lab <= runner_labels(r)), None)
        if r is not None:
            taken.add(id(r))
            continue
        waited.append(now - at)
        need.append(lab)
    # the slots are the host's: every unit up on it counts, another repo's included
    room = {h: max(0, slots.get(h, 1) - sum(1 for st in us.values() if st in UP)) for h, us in units.items()}

    def start(k, need=(), fill=False):
        """Up to k of the down runners. Each waiting job in need is served once, by the first instance with room
        that carries its labels, the job with the fewest such carriers first (a tie: the older first), so a job
        one runner alone can take is never left behind one that any could; with fill, then any down runner."""
        def carriers(lab):
            return [n for n in down if (ours[n], n) not in t.starts and room[ours[n]] > 0
                    and lab <= runner_labels(by_name[n])]
        left = []
        for lab in sorted(need, key=lambda l: len(carriers(l))):
            c = carriers(lab)
            if len(t.starts) >= k:
                break
            if c:
                t.starts.append((ours[c[0]], c[0]))
                room[ours[c[0]]] -= 1
            else:
                left.append(lab)
        for n in down if fill else ():
            if len(t.starts) >= k:
                break
            if (ours[n], n) not in t.starts and room[ours[n]] > 0:
                t.starts.append((ours[n], n))
                room[ours[n]] -= 1
        t.starts.sort(key=lambda x: instance_key(x[1]))
        for _h, n in t.starts:
            t.state["last_start"][n] = now
        return left

    def make_room(left):
        """Stops that free a slot for a waiting job whose only carriers are down for lack of room: on each host where
        such a carrier waits, up to PER_TICK runners up, online and idle that can carry no queued job at all (so a
        stop never takes a runner a job could get); the next tick starts the carrier."""
        labs = [lowered(j.get("labels")) for j in linux]
        # per host, one slot for each left job a down runner there could carry (each job counted once, on its first
        # such host): never more stops than the starts the next tick can make
        want = {}
        for lab in left:
            h = next((ours[n] for n in down if lab <= runner_labels(by_name[n]) and room[ours[n]] <= 0), None)
            if h is not None:
                want[h] = want.get(h, 0) + 1
        for n in sorted(up, key=instance_key, reverse=True):
            r = by_name[n]
            if len(t.stops) >= PER_TICK:
                break
            if (want.get(up[n], 0) > 0 and r.get("status") == "online" and not r.get("busy")
                    and not any(lab <= runner_labels(r) for lab in labs)):
                t.stops.append((up[n], n))
                want[up[n]] -= 1

    quiet = bool(idle) and not linux
    last = state.get("last_tick")
    seen = isinstance(last, (int, float)) and 0 <= now - last <= GAP
    since = state.get("quiet_since") if quiet and seen else None
    if quiet and not isinstance(since, (int, float)):
        since = now
    if since is not None:
        t.state["quiet_since"] = since
    # no primary online must hold on two ticks in a row before the overflow fills the slots: a one-job primary reads
    # offline between its containers (RestartSec), so one reading of none online is no outage
    off_since = state.get("offline_since") if not online and seen else None
    off_held = isinstance(off_since, (int, float)) and now - off_since >= START_WAIT / 2
    if not online:
        # the first reading of none online is kept while the ticks are consecutive, however close together
        t.state["offline_since"] = off_since if isinstance(off_since, (int, float)) else now
    counts = "%d primaries (%d online, %d idle), %d Linux-share jobs queued, %d of %d overflow runners up%s" % (
        len(primaries), len(online), len(idle), len(linux), len(up), len(ours),
        ("; failed, left alone: " + ", ".join(failed)) if failed else "") + (
        ("; a start failed, skipped %d min: %s" % (SKIP_FOR // 60, ", ".join(skipped))) if skipped else "")
    if not online and off_held:
        left = start(PER_TICK, need, fill=True)
        if not t.starts and left:
            make_room(left)
        t.why = ("no primary online for %d s: the overflow takes the whole share (%s)" % (now - off_since, counts)) if t.starts else (
            ("no primary online, and a job waits for a runner the slots hold no room for: idle runners that can take "
             "no queued job stopped to make room (%s)" % counts) if t.stops else
            "no primary online, every overflow runner up or the slots full (%s)" % counts)
        return t
    if waited:
        left = start(PER_TICK, need)
        if not t.starts and left:
            make_room(left)
        t.why = ("a Linux-share job waited %d s with no runner free to take it (%s)" % (max(waited), counts)) if t.starts else (
            ("a job waits for a runner the slots hold no room for: idle runners that can take no queued job stopped "
             "to make room (%s)" % counts) if t.stops else
            "a job waits, but every overflow runner is up or the slots are full (%s)" % counts)
        return t
    if not online:
        t.why = "no primary online on this read alone: the overflow fills on the next tick that reads the same (%s)" % counts
        return t
    if quiet and now - since >= QUIET:
        for n in sorted(up, key=instance_key, reverse=True):
            r = by_name[n]
            if len(t.stops) >= PER_TICK:
                break
            if r.get("status") == "online" and not r.get("busy"):
                t.stops.append((up[n], n))
        if not t.stops and not up:
            # keep-alive: the runner longest unconnected past KEEPALIVE, started once while quiet; the quiet rule
            # stops it again once GitHub lists it online (its registration then counts 14 days from that)
            stale = sorted((n for n in down if now - last_up.get(n, now) >= KEEPALIVE and room[ours[n]] > 0),
                           key=lambda n: (last_up.get(n, now), instance_key(n)))
            if stale:
                t.starts.append((ours[stale[0]], stale[0]))
                t.state["last_start"][stale[0]] = now
                t.why = ("keep-alive: %s unconnected for %d days, started while quiet so GitHub keeps its "
                         "registration; the quiet rule stops it again (%s)" % (
                             stale[0], (now - last_up[stale[0]]) // 86400, counts))
                return t
        t.why = ("the primaries idle with nothing queued for %d s (%s)" % (now - since, counts)) if t.stops else (
            "quiet, and no overflow runner up is idle (%s)" % counts)
        return t
    if quiet:
        t.why = "quiet for %d of %d s (%s)" % (now - since, QUIET, counts)
    elif linux and any(any(lowered(j.get("labels")) <= runner_labels(r) for r in idle) for j in linux):
        # an idle primary of the other arch takes none of them, so the why says the job is young, not served
        t.why = "a Linux-share job queued, a primary idle to take it (%s)" % counts
    elif linux:
        t.why = "a Linux-share job queued under %d s (%s)" % (START_WAIT, counts)
    else:
        t.why = "held (%s)" % counts
    return t
