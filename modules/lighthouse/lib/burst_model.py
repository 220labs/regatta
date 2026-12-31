"""burst_model — how busy the cloud CI runners are, and what an autoscaling rule would make them.

`bin/burst-model` is the face. Three reads and one replay:

- `measure`: from an autoscaler log, the runner-minutes worked over the runner-minutes paid (utilization), the share
  of paid minutes at each tenth of busy, and the same by hour of day.
- `jobs`: from GitHub, how long a workflow's suite jobs run and how long they wait in the queue (`gh api`).
- `replay` / `frontier`: the logged demand played against a roster and a rule, giving cost a day, utilization, the
  jobs' wait (mean, p95, worst), the starts and the flip-flops (a start within 15 minutes of a drain).

The model (written 2026-12-18, when the owner asked for "at least 60% utilitzation, ideally 80%+"):

- Demand is the cloud's share each tick: busy plus queued suite jobs, less the off-cloud runners online. It is
  replayed open loop: it is what happened under the rule then live, so compare rows, not totals.
- Work is fluid and first in, first out: each tick adds demand × minutes of runner-minutes to a queue; the ready
  runners serve it oldest first; a runner-minute's wait is its age when served. Utilization is the runner-minutes
  served over the runner-minutes paid (booting and draining VMs are paid).
- A VM is ready `boot` seconds after its start and costs nothing `drain` seconds after its drain began.
- Calibration on 72 h of the stand-in's log (2026-12-18): the replay of the rule then live gave 50% and a 2.5 min
  mean wait; measured were 45% (`measure`) and 2.8 min (`jobs`, 139 jobs). A perfect-foresight fleet in 8-runner
  steps with no boot tops out at 91% on the same demand (`ceiling`). These figures are the calibration probes',
  run before this tool's one-minute grid and last-VM rule; a rerun of `frontier` on that log would restate them.
- `measure` and `replay` count on different scales, so the 45% and the 50% are not like for like. `measure`'s paid
  is the stand-in's ready and booting runners, one tiny runner a live VM (paid, never busy: a fully busy 8-runner VM
  reads 89%) and a guessed 8 a draining VM (a draining 16 reads high); its busy is suite runners on every node,
  draining and held ones too. `replay` and `ceiling` count suite runners only. Taking paid from the stand-in's
  per-node lines instead is a follow-up (issue [burst-model-paid-scale]).
- A gap in the series (a restart) counts at most `MAX_DT`, or twice the series' median spacing where that is longer
  (`gap_cap`), so a series sampled every 10 minutes keeps its time; `replay` plays a series not by the
  minute on a one-minute grid (`resample`), each step the time-weighted mean demand it covers, so boot, drain and
  the waits read as they would by the minute, whatever the spacing (30 s, 61 s, 90 s and 10 minutes alike). A clock
  step back of 30 to 60 minutes in a log is the repeated autumn hour (the stand-in logs in local time) and counts as
  time going on; a smaller step back counts as no time.
- Work still queued when the replay ends counts in the waits at its age then (a censored wait) and as
  `unserved_runner_min`, so a rule or roster that leaves work undone never reads free.

The rules:

- `peak` — the rule until 2026-12-18 11:40 PST (its settings `PEAK_THEN`, which `replay --rule peak` and
  `frontier` take unless a flag says otherwise): start when jobs sit unserved on `pat` ticks in a row, not while the
  unserved count falls, `gap` s apart; size a start to the unserved jobs less the booting runners and a third of the
  busy ones (the fluid model cannot see the live count, so it reads the unserved jobs as the queued work over
  `job_min`: a sustained backlog starts more than the live rule did, steady 24 on 8-runner VMs 4 VMs against 3);
  drain while the runners left cover the peak demand over `window` minutes.
- `age` — the rule since then: start when the oldest job has waited `dmax` minutes, sized to the work rate (demand
  above the ready runners plus the backlog spread over `dmax`); drain while the runners left cover the mean demand
  over `window` minutes, never below the demand now; the last VM stays while any netted demand is left in the
  window, as live keeps one while its mean need rounds up. The model nets the off-cloud runners off each tick
  before the mean, where live nets them after it, so with off-cloud runners online the model drains later than
  live did.

Both: at most `max_start` VMs a round, a VM drains only after `min_up` s up, the dearest a runner first, one a tick,
none while a VM boots, nor while a job is queued (`age`) or has waited 45 s (`peak`, the count the live rule read). A start takes the cheapest a runner, an 8-runner VM first when 8 cover
the round's opening shortfall; the order is set once a round, as the live rule did before it re-read it after each start (not modelled).
Neither live start order is modelled either: the peak era started the cheapest two 8-runner VMs first while fewer than
two VMs were up (FIRST8=2), and the age rule fits the shortfall (FIT=75: a VM whose three quarters fit it, cheapest
first, re-read after each start). So at a shortfall of 9 to 11 runners the model starts a 16 where both live orders
started an 8.
"""
from __future__ import annotations

import collections
import dataclasses
import datetime
import math
import re
import statistics
from typing import Iterable

READ_RE = re.compile(r'^(\d\d):(\d\d):(\d\d) read\s+busy: nodes (\d+), off-GCP (\d+)\+(\d+) of (\d+)\+(\d+) \| '
                     r'queued >=\d+s: heavy (\d+) light (\d+)')
WANT_RE = re.compile(r'^(\d\d):(\d\d):(\d\d) want .* live (\d+) nodes, (\d+) runners \(ready \d+, booting \d+\), '
                     r'draining (\d+)')
MAX_DT = 300      # a gap in the log (a restart) counts at most 5 minutes (gap_cap widens it for a sparse series)
DST_BACK = 1800   # a log clock stepping back at least this (and at most an hour) is the repeated autumn hour
FLIP_S = 900      # a start this soon after a drain is a flip-flop
MAX_COUNT = 10**6  # a count past this in any input is a malformed line, not a fleet (it would overflow a float)
MAX_EPOCH = 10**11  # epoch seconds past this (the year 5138) are epoch ms or ns; it keeps the clock below 2**53 too


@dataclasses.dataclass
class Tick:
    t: float          # seconds since the log's first midnight, or epoch seconds (whole but in resample's steps)
    demand: float     # the cloud's share: busy + queued suite jobs - off-cloud runners online (a log's is whole)
    busy: int = 0     # busy runners on the cloud VMs
    paid: int | None = None   # runners on live VMs (suite and tiny) plus a guess of 8 for each draining VM; None
                              # until a want line joins the tick (0 is an idle fleet, which a log may honestly hold)
    hour: int | None = None   # a log's local hour as read (`t` runs an hour on past an autumn fall-back); None for a series


@dataclasses.dataclass
class Vm:
    name: str
    usd_per_hour: float
    runners: int

    @property
    def per_runner(self) -> float:
        return self.usd_per_hour / self.runners


@dataclasses.dataclass
class Rule:
    kind: str = 'age'          # 'age' or 'peak'
    dmax: float = 8.0          # age: minutes the oldest job waits before a start
    window: float = 15.0       # minutes of history the drain target reads (age: mean, peak: peak)
    min_up: int = 600          # s a VM stays up before it may drain
    max_start: int = 2
    gap: int = 180             # s between start rounds
    pat: int = 1               # peak: ticks in a row with jobs unserved before a start
    fall: bool = False         # peak: no start while the unserved count falls
    job_min: float = 8.0       # peak: minutes a job runs, to count queued jobs from queued work
    boot: int = 180            # the calibration's; boots measured about 60 s on 2026-12-18: --boot 60 for today's fleet
    drain: int = 180
    strict_drain: bool = False  # wait for the dearest VM to pass min_up rather than drain a cheaper one first


# The peak rule as it ran until 2026-12-18 11:40: Rule's defaults are the age rule's.
PEAK_THEN = {'window': 20.0, 'min_up': 1200, 'pat': 3, 'fall': True}


def _seconds(h: str, m: str, s: str) -> int:
    return int(h) * 3600 + int(m) * 60 + int(s)


def parse_log(lines: Iterable[str]) -> list[Tick]:
    """The stand-in autoscaler's `read` and `want` lines. A clock going back over an hour is the next day; back
    DST_BACK to an hour, the repeated autumn hour (time goes on: an hour is added from there on)."""
    ticks: list[Tick] = []
    day = 0
    shift = 0
    prev = None
    for n, line in enumerate(lines, 1):
        m = READ_RE.match(line) or WANT_RE.match(line)
        if m and any(len(x) > 7 or int(x) > MAX_COUNT for x in m.groups()[3:]):   # a long group never reaches int()
            raise ValueError(f"line {n} counts past {MAX_COUNT}: {line[:80]!r}")
        m = READ_RE.match(line)
        if m:
            s = _seconds(*m.groups()[:3])
            if prev is not None and s < prev - 3600:
                day += 1
            elif prev is not None and s <= prev - DST_BACK:
                shift += 3600
            prev = s
            busy, ob, ob2, oo, oo2, qh, ql = map(int, m.groups()[3:])
            ticks.append(Tick(day * 86400 + shift + s, max(0, busy + ob + ob2 + qh + ql - oo - oo2), busy, hour=s // 3600))
            continue
        m = WANT_RE.match(line)
        if m and ticks and ticks[-1].paid is None:
            nodes, runners, draining = map(int, m.groups()[3:])
            ticks[-1].paid = runners + nodes + 8 * draining
    return ticks


def parse_demand(lines: Iterable[str]) -> list[Tick]:
    """A demand series from any source: `epoch_seconds<TAB>cloud demand in runners` (a fraction kept: a mean demand
    reads as it is), one a tick; `#` lines skipped. Sorted by time; a time given twice keeps its last line. A malformed line raises ValueError naming it."""
    by_t: dict[int, Tick] = {}
    for n, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        try:
            t, d = line.split('\t')[:2]
            dv = float(d)
            if not math.isfinite(dv) or dv > MAX_COUNT:     # before the clamp: max(0.0, nan) is 0.0
                raise ValueError
            tk = Tick(int(float(t)), max(0.0, dv))     # a mean demand keeps its fraction
        except (ValueError, OverflowError):     # OverflowError: `inf`, or a number past float range
            raise ValueError(f"line {n} is not epoch_seconds<TAB>demand: {line[:80]!r}") from None
        if abs(tk.t) > MAX_EPOCH:     # a short ms series would pass resample's bound and replay each minute as 1000
            raise ValueError(f"line {n}: times read as epoch seconds; {float(tk.t):.4g} reads as epoch ms or ns")
        by_t[tk.t] = tk
    return [by_t[t] for t in sorted(by_t)]


def _vm_problem(vm: Vm, seen: set) -> str:
    """Why a roster VM does not read, or ''. The replay keys a VM's state by its name, so a name is given once."""
    if not isinstance(vm.name, str) or not vm.name:
        return f"a VM's name is not text: {vm.name!r}"
    if vm.name in seen:
        return f"{vm.name} is listed twice (give each VM its own name)"
    if not 1 <= vm.runners <= MAX_COUNT:
        return f"{vm.name} has no runner" if vm.runners < 1 else f"{vm.name} has past {MAX_COUNT} runners"
    if not (math.isfinite(vm.usd_per_hour) and vm.usd_per_hour >= 0):
        return f"{vm.name}'s price is not a number of dollars: {vm.usd_per_hour}"
    return ''


def parse_roster(lines: Iterable[str]) -> list[Vm]:
    """`name<TAB>usd_per_hour<TAB>runners`, one VM a line; the price is the one the replay charges (put disks in
    it to count them). A malformed line, one with no runner or a name given twice raises ValueError naming it."""
    out: list[Vm] = []
    for n, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        try:
            name, usd, runners = line.split('\t')[:3]
            vm = Vm(name, float(usd), int(runners))
        except ValueError:
            raise ValueError(f"line {n} is not name<TAB>usd_per_hour<TAB>runners: {line[:80]!r}") from None
        why = _vm_problem(vm, {v.name for v in out})
        if why:
            raise ValueError(f"line {n}: {why}")
        out.append(vm)
    return out


def roster_from_burst(conf: dict) -> list[Vm]:
    """lighthouse/burst.json's `vms` (`name`, `usd_per_hour`, `runners`): compute only, as burst bills disks apart.
    A VM without `runners` is refused: burst reads that count from GitHub live, so no default here would be its own.
    A file that is not that shape raises ValueError."""
    if not isinstance(conf, dict) or not isinstance(conf.get('vms', []), list):
        raise ValueError("burst.json is not an object with a `vms` list")
    out: list[Vm] = []
    for v in conf.get('vms', []):
        if isinstance(v, dict) and 'runners' not in v:
            raise ValueError(f"{v.get('name', 'a VM')} gives no `runners` (burst reads GitHub's count live): "
                             "give it in burst.json, or replay a --roster TSV")
        if isinstance(v, dict) and (isinstance(v['runners'], bool) or not isinstance(v['runners'], int)):
            raise ValueError(f"{v.get('name', 'a VM')}'s `runners` is not a whole number: {v['runners']!r} "
                             "(burst refuses it too)")
        if isinstance(v, dict) and (isinstance(v.get('usd_per_hour'), bool)
                                    or not isinstance(v.get('usd_per_hour'), (int, float))):
            raise ValueError(f"{v.get('name', 'a VM')}'s `usd_per_hour` is not a number: {v.get('usd_per_hour')!r} "
                             "(burst refuses it too)")
        try:
            vm = Vm(v['name'], float(v['usd_per_hour']), int(v['runners']))
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as e:   # Overflow: 1e400, a huge int
            raise ValueError(f"a `vms` row does not read: {e}") from None
        why = _vm_problem(vm, {v.name for v in out})
        if why:
            raise ValueError(why)
        out.append(vm)
    return out


def iso_seconds(s: str) -> float:
    """GitHub's `2026-12-18T19:37:51Z` as epoch seconds."""
    return datetime.datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp()


def job_stats(rows: list[tuple[float, float]]) -> dict:
    """(run s, wait s) a job → minutes: run mean, median, p90; wait mean, median, p90, max."""
    run = sorted(a / 60 for a, _ in rows)
    wait = sorted(b / 60 for _, b in rows)
    def pct(xs: list[float], q: float) -> float:
        return xs[min(len(xs) - 1, int(q * len(xs)))]
    return {'jobs': len(rows), 'run_mean_min': statistics.mean(run), 'run_median_min': pct(run, 0.5),
            'run_p90_min': pct(run, 0.9), 'wait_mean_min': statistics.mean(wait), 'wait_median_min': pct(wait, 0.5),
            'wait_p90_min': pct(wait, 0.9), 'wait_max_min': wait[-1]}


def gap_cap(ticks: list[Tick]) -> float:
    """Seconds a step may count: MAX_DT, or twice the series' median spacing where that is longer."""
    steps = [b.t - a.t for a, b in zip(ticks, ticks[1:]) if b.t > a.t]
    return max(MAX_DT, 2 * statistics.median(steps)) if steps else MAX_DT


def _dt(ticks: list[Tick], i: int, cap: float = MAX_DT) -> float:
    """Minutes this tick stands for: to the next one, capped at `cap` (a restart's gap), never below 0 (a clock
    step back), 1 for the last."""
    if i + 1 >= len(ticks):
        return 1.0
    return max(0, min(ticks[i + 1].t - ticks[i].t, cap)) / 60


def measure(ticks: list[Tick]) -> dict:
    """Utilization as the log saw it: busy over paid runners, weighted by each tick's minutes."""
    worked = paid = 0.0
    deciles = [0.0] * 10
    hours = collections.defaultdict(lambda: [0.0, 0.0, 0.0])   # worked, paid, minutes
    cap = gap_cap(ticks)
    for i, tk in enumerate(ticks):
        if not tk.paid:
            continue
        dt = _dt(ticks, i, cap)
        b = min(tk.busy, tk.paid)
        worked += b * dt
        paid += tk.paid * dt
        deciles[min(9, int(10 * b / tk.paid))] += dt
        h = hours[tk.hour if tk.hour is not None else (tk.t % 86400) // 3600]
        h[0] += b * dt
        h[1] += tk.paid * dt
        h[2] += dt
    total = sum(deciles) or 1
    return {
        'span_h': sum(_dt(ticks, i, cap) for i in range(len(ticks) - 1)) / 60,
        'utilization': worked / paid if paid else 0,
        'worked_runner_h': worked / 60, 'paid_runner_h': paid / 60,
        'deciles': [d / total for d in deciles],
        'by_hour': {h: {'utilization': v[0] / v[1], 'paid_runners': v[1] / v[2]} for h, v in sorted(hours.items()) if v[1]},
    }


def demand_shares(ticks: list[Tick], step: int = 4, top: int = 40) -> dict:
    """The share of ticks at each band of cloud demand (runners): how bursty the work is."""
    c = collections.Counter(int(min(tk.demand, top) // step * step) for tk in ticks)
    n = len(ticks) or 1
    return {k: c[k] / n for k in sorted(c)}


def ceiling(ticks: list[Tick], step: int = 8) -> float:
    """Utilization with perfect foresight: capacity is demand rounded up to `step` runners every tick, no boot."""
    worked = paid = 0.0
    cap = gap_cap(ticks)
    for i, tk in enumerate(ticks):
        dt = _dt(ticks, i, cap)
        worked += tk.demand * dt
        paid += step * math.ceil(tk.demand / step) * dt
    return worked / paid if paid else 0


STEP_S = 60       # the replay's step: the stand-in logs once a minute, and boot, drain, gap and min_up act at steps


MAX_TICKS = 10**6  # resample's bound: about two years by the minute; past it the times are not epoch seconds (ms, ns)


def resample(ticks: list[Tick], step: int = STEP_S) -> list[Tick]:
    """A series not by `step` (sparser or denser) as a uniform grid of `step`-second ticks over one continuous clock (each source
    tick spans its capped `_dt`), each grid tick holding the time-weighted mean demand it covers; only the last may
    stand for less than `step`. The replay moves a VM's state only at a tick, so a 10-minute series would count a
    3-minute boot as 10 and replay other waits than the same demand by the minute. A uniform grid, never a cut per
    source tick: a short remainder tick (a 61 s or 90 s spacing) made the rules act again on it, and the peak rule,
    whose `pat` counts ticks and whose unserved count reads backlog over the tick, replayed about 61 starts against
    48 (D1-A of this tool's landing, 2026-12-19: a uniform grid over a cut per source tick); a denser series (30 s)
    is averaged onto the same grid, as `pat` and the waits count ticks too. The new spacing is under `gap_cap`'s
    floor, so no gap is capped twice. A series by `step` (every step exactly `step`, as the stand-in's log between
    restarts) is returned as it is; one closer read among them would make the rules act on a short tick again. ValueError past MAX_TICKS grid ticks: the
    times read as epoch seconds, so epoch ms or ns would hang or fill memory here."""
    steps = [b.t - a.t for a, b in zip(ticks, ticks[1:]) if b.t > a.t]
    if not steps or all(x == step for x in steps):
        return ticks
    cap = gap_cap(ticks)
    spans = [_dt(ticks, i, cap) * 60 for i in range(len(ticks))]
    total = sum(spans)
    if not math.isfinite(total / step) or total / step > MAX_TICKS:     # before ceil: inf would raise OverflowError
        raise ValueError(f"the times would replay as {total / step:.3g} one-minute steps, past {MAX_TICKS}: "
                         f"times read as epoch seconds (median spacing {statistics.median(steps):g} s)")
    n = math.ceil(total / step - 1e-9)
    t0 = float(ticks[0].t)
    out: list[Tick] = []
    i, seg_end, seg_start = 0, spans[0], 0.0
    for k in range(n):
        lo, hi = k * step, min((k + 1) * step, total)
        acc = 0.0
        while True:
            while seg_end <= lo and i + 1 < len(ticks):   # skip source ticks wholly before this grid tick
                i += 1
                seg_start, seg_end = seg_end, seg_end + spans[i]
            acc += ticks[i].demand * max(0.0, min(hi, seg_end) - max(lo, seg_start))
            if seg_end >= hi or i + 1 >= len(ticks):
                break
            i += 1
            seg_start, seg_end = seg_end, seg_end + spans[i]
        out.append(Tick(t0 + k * step, acc / (hi - lo) if hi > lo else ticks[i].demand))
    return out


def _start_order(off: list[Vm], short: float) -> list[Vm]:
    return sorted(off, key=lambda v: (v.runners > 8 and short <= 8, v.per_runner))


def _advance(state: dict, roster: list[Vm], t: float, rule: Rule) -> None:
    """A booted VM turns ready, a drained one off."""
    for v in roster:
        s = state[v.name]
        if s and s[0] == 'boot' and t - s[1] >= rule.boot:
            state[v.name] = ('ready', s[1])
        elif s and s[0] == 'drain' and t - s[1] >= rule.drain:
            state[v.name] = None


def _wait_figures(waits: list[tuple[float, float]]) -> dict:
    """(minutes waited, runner-minutes) → the mean, p95 and worst wait, weighted by runner-minutes."""
    waits = sorted(waits)
    total = sum(w for _, w in waits) or 1
    acc = 0.0
    p95 = 0.0
    for d, w in waits:
        acc += w
        if acc >= 0.95 * total:
            p95 = d
            break
    return {'wait_mean_min': sum(d * w for d, w in waits) / total, 'wait_p95_min': p95,
            'wait_max_min': max((d for d, _ in waits), default=0.0)}


def replay(ticks: list[Tick], roster: list[Vm], rule: Rule) -> dict:
    """The demand played against the roster under one rule (the module docstring has the model)."""
    ticks = resample(ticks)
    state: dict[str, tuple | None] = {v.name: None for v in roster}   # None off, (phase, since): boot, ready, drain
    queue: collections.deque = collections.deque()                     # [arrived, runner-minutes]
    hist: collections.deque = collections.deque()                      # (t, demand)
    waits: list[tuple[float, float]] = []                              # (minutes waited, runner-minutes)
    worked = paid = cost = 0.0
    starts = flips = 0
    last_start = last_drain = -1e9
    runs = 0
    prev_unserved = 0.0
    backlog = 0.0                                                      # the queue's runner-minutes, kept as it moves
    t = float(ticks[0].t) if ticks else 0.0
    t0 = t
    gcap = gap_cap(ticks)
    for i, tk in enumerate(ticks):
        dt = _dt(ticks, i, gcap)
        if dt <= 0:     # a repeated time or a small clock step back: no time passed, so no rule step either
            continue
        _advance(state, roster, t, rule)
        ready = [v for v in roster if state[v.name] and state[v.name][0] == 'ready']
        booting = [v for v in roster if state[v.name] and state[v.name][0] == 'boot']
        cap = sum(v.runners for v in ready)
        cap_boot = sum(v.runners for v in booting)
        g = tk.demand
        if g:
            queue.append([t, g * dt])
            backlog += g * dt
        room = room0 = cap * dt
        while queue and room > 0:
            a = min(room, queue[0][1])
            room -= a
            queue[0][1] -= a
            backlog -= a
            worked += a
            waits.append((max(0.0, (t - queue[0][0]) / 60), a))
            if queue[0][1] <= 1e-9:
                queue.popleft()
        backlog = max(0.0, backlog) if queue else 0.0     # no float drift past an empty queue
        age = (t - queue[0][0]) / 60 if queue else 0.0
        hist.append((t, g))
        while hist[0][0] < t - rule.window * 60:
            hist.popleft()
        if rule.kind == 'peak':
            unserved = backlog / dt if age >= 0.75 else 0.0
            runs = runs + 1 if unserved > 0.5 else 0
            falling = rule.fall and unserved < prev_unserved
            prev_unserved = unserved
            up = unserved > 0.5 and runs >= rule.pat and not falling and t - last_start >= rule.gap
            short = backlog / rule.job_min - cap_boot - ((room0 - room) / dt) // 3   # busy: the runners serving this tick
            target = max(x for _, x in hist)
            may_drain = unserved <= 0.5 and not booting
        else:
            up = age >= rule.dmax and t - last_start >= rule.gap
            short = backlog / max(rule.dmax, 1) + g - cap - cap_boot
            target = max(sum(x for _, x in hist) / len(hist), g)
            may_drain = not queue and not booting
        if up and short > 0:
            k = rule.max_start
            for v in _start_order([v for v in roster if state[v.name] is None], short):
                if short <= 0 or k <= 0:
                    break
                state[v.name] = ('boot', t)
                short -= v.runners
                k -= 1
                starts += 1
                flips += t - last_drain < FLIP_S
                last_start = t
        elif may_drain:
            cand = [v for v in ready if (cap - v.runners >= target if rule.kind == 'peak' else
                    (cap - v.runners > 0 and target <= cap - v.runners) or (cap == v.runners and target <= 0))]   # live keeps one while ceil(mean need) is left
            cand.sort(key=lambda v: (-v.per_runner, -v.runners))
            if rule.strict_drain:
                cand = cand[:1]     # the dearest the target lets go, or none: never a cheaper one while it is young
            cand = [v for v in cand if t - state[v.name][1] >= rule.min_up]
            if cand:
                v = cand[0]
                state[v.name] = ('drain', t)
                last_drain = t
        for v in roster:
            if state[v.name]:
                cost += v.usd_per_hour * dt / 60
                paid += v.runners * dt
        t += dt * 60
    span_h = (t - t0) / 3600 or 1
    unserved_min = 0.0
    for arrived, left in queue:     # work never served: censored at its age when the replay ends
        if left > 1e-9:
            waits.append((max(0.0, (t - arrived) / 60), left))
            unserved_min += left
    return {
        'usd_per_day': cost / span_h * 24, 'utilization': worked / paid if paid else 0, **_wait_figures(waits),
        'starts': starts, 'flip_flops': flips, 'span_h': span_h, 'unserved_runner_min': unserved_min,
    }
