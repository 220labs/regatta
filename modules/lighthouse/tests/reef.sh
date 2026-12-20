#!/usr/bin/env bash
# lighthouse's bin/reef: the bounds it reads (and `regatta limit`'s trial read of them), the rule that moves a host's
# check slots and run cap by its load, `apply` through a stand-in `regatta limit` that checks its arguments as the real
# one does, the cooldown, the unattended refusal, and the sweep's hand-off from `hosts`. Scratch HOME and config dir;
# every name made up (host `host-a`).
#   bash modules/lighthouse/tests/reef.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p; s/^\(REEF_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_HOME REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED
C="$(cd "$(dirname "$0")/.." && pwd)"; R="$(cd "$C/../.." && pwd -P)"
RF="$C/bin/reef"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export HOME="$T/home" REGATTA_CONFIG="$T/config"; LC="$HOME"; LC="${LC%/}/Library/Caches/lighthouse"
mkdir -p "$HOME" "$(cfg_own lighthouse)" "$T/bin"
echo "$R" > "$(cfg_own home)"
export REEF_HOST=host-a
fails=0
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:400}]"; fails=$((fails+1));; esac; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  FAIL $3: [$2] in [${1:0:400}]"; fails=$((fails+1));; *) echo "  ok   $3";; esac; }
line() { printf '%s\n' "$@" > "$(cfg_own lighthouse/reef)"; }

echo "-- the bounds"
rm -f "$(cfg_own lighthouse/reef)"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=advise" "no line: advise"
line "host-a:mode=on,run=1-4,check=1-2"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=on,run=1-4,check=1-2" "a host's line, read back in its words"
line "host-a:check=1-2, run=2-3"
check "$(python3 "$RF" bounds 2>/dev/null)" "run=2-3,check=1-2" "no mode said: none printed (advise)"
line "*:mode=advise,run=1-3,check=1-3"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=advise,run=1-3,check=1-3" "the *: line serves a host without one"
line "host-a:mode=off" "*:mode=on,run=1-3,check=1-3"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=off" "the host's own line before *:"
for bad in "host-a:mode=on" "host-a:mode=on,run=1-3" "host-a:run=3-1" "host-a:run=0-2" "host-a:run=1-40" "host-a:mode=onn" \
           "host-a:runs=1-2" "host-a:run=1-2,run=1-3" "host-a:" "host-a:run=1" "host-a:mode"; do
  line "$bad"; python3 "$RF" bounds >/dev/null 2>&1; check "$?" "2" "refused: $bad"
done
line "no colon here"; python3 "$RF" bounds >/dev/null 2>&1; check "$?" "2" "refused: a line without <host>:"

echo "-- regatta limit's trial read of the key"
cat > "$T/trial.py" <<'PY'
import importlib.machinery, importlib.util, sys
p = sys.argv[1] + "/modules/regatta/libexec/limit"
spec = importlib.util.spec_from_loader("limit", importlib.machinery.SourceFileLoader("limit", p))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
tab = m.table()
s = tab.get("lighthouse/reef")
if not s:
    print("no key"); sys.exit()
print(s["shape"], s["star"], m.trial("lighthouse/reef", s, sys.argv[2], sys.argv[3]) or "takes it")
PY
check "$(python3 "$T/trial.py" "$R" host-a "host-a:mode=on,run=1-3,check=1-2" 2>&1)" "host True takes it" "limit takes a good line"
check "$(python3 "$T/trial.py" "$R" host-a "host-a:check=1-2,mode=on,run=1-3" 2>&1)" "host True takes it" "limit takes it in another order"
check "$(python3 "$T/trial.py" "$R" '*' "*:mode=advise" 2>&1)" "host True takes it" "limit's reader takes a *: line (the base file's; set takes <host>: or --all)"
has "$(python3 "$T/trial.py" "$R" host-a "host-a:mode=on" 2>&1)" "its reader refuses it" "limit refuses mode=on without ranges"
has "$(python3 "$T/trial.py" "$R" host-a "host-a:run=5-2" 2>&1)" "its reader refuses it" "limit refuses a floor over its ceiling"

echo "-- the rule"
cat > "$T/rule.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
spec = importlib.util.spec_from_loader("reef", importlib.machinery.SourceFileLoader("reef", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
NOW = 1_000_000
def row(loads, avail=60.0, rate=0.0, busy=2, cap=3, a_lim=15.0, r_lim=30.0):
    hist = [[NOW - 600 * (len(loads) - 1 - i), l, avail, rate] for i, l in enumerate(loads)]
    return {"host": "host-a", "at": NOW, "history": hist, "mem": {"avail": avail, "rate": rate},
            "limits": {"load_max": 1.5, "avail": a_lim, "rate": r_lim, "cap": cap}, "slots": {"busy": busy, "cap": cap}}
def arow(loads, fracs, load_by=None, **kw):
    """A row whose points carry the runs' part of the CPU (hosts' fifth number), None where a point lacks it."""
    r = row(loads, **kw)
    r["history"] = [p + [f] for p, f in zip(r["history"], fracs)]
    if load_by is not None:
        r["load_by"] = load_by
    return r
CI_LB = {"runs": 0.9, "ci": 7.0, "logins": 0.6, "mine": 0.2, "system": 0.5}
RUN_LB = {"runs": 7.5, "ci": 0.0, "logins": 0.4, "mine": 0.3, "system": 0.5}
ON = {"mode": "on", "run": (1, 4), "check": (1, 3)}
def show(p):
    return "%s %s %s | %s" % (p["state"], ";".join("%s:%d>%d" % c[:3] for c in p["changes"]) or "-", p["note"] or "", p["why"])
cases = {
  "hot-check": (row([2.5, 2.8, 3.0]), ON, {"run": 3, "check": 2}, None),
  "hot-run": (row([2.5, 2.8, 3.0]), ON, {"run": 3, "check": 1}, None),
  "hot-floor": (row([2.5, 2.8, 3.0]), ON, {"run": 1, "check": 1}, None),
  "hot-mem": (row([0.2, 0.3, 0.2], avail=12.0), ON, {"run": 3, "check": 2}, None),
  "hot-swap": (row([0.2, 0.3, 0.2], rate=20.0), ON, {"run": 3, "check": 2}, None),
  "two-spike": (row([0.4, 3.9]), ON, {"run": 3, "check": 2}, None),
  "since-change": (row([2.5, 2.8, 3.0]), ON, {"run": 3, "check": 2}, NOW - 1150),
  "one-spike": (row([0.4, 3.9, 0.5]), ON, {"run": 3, "check": 2}, None),
  "cold-check": (row([0.1, 0.2, 0.1], busy=3), ON, {"run": 3, "check": 2}, None, 2),
  "cold-check-idle": (row([0.1, 0.2, 0.1], busy=3), ON, {"run": 3, "check": 2}, None, 1),
  "cold-both-idle": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3, "check": 2}, None, 1),
  "cold-check-idle-ceiling": (row([0.1, 0.2, 0.1], busy=4, cap=4), ON, {"run": 4, "check": 2}, None, 1),
  "cold-check-unread": (row([0.1, 0.2, 0.1], busy=3), ON, {"run": 3, "check": 2}, None, None),
  "cold-run": (row([0.1, 0.2, 0.1], busy=3), ON, {"run": 3, "check": 3}, None),
  "cold-idle": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3, "check": 3}, None),
  "cold-ceiling": (row([0.1, 0.2, 0.1], busy=4, cap=4), ON, {"run": 4, "check": 3}, None),
  "cold-swapping-before": (dict(row([0.1, 0.2, 0.1], busy=3), history=[[NOW - 1200, 0.1, 60, 5.0], [NOW - 600, 0.2, 60, 0], [NOW, 0.1, 60, 0]]), ON, {"run": 3, "check": 2}, None),
  "middle": (row([1.0, 1.1, 1.2]), ON, {"run": 3, "check": 2}, None),
  "baseline": (row([0.8, 0.85, 0.8], busy=3), ON, {"run": 3, "check": 2}, None, 2),
  "baseline-spike": (row([0.5, 1.6, 0.5], busy=3), ON, {"run": 3, "check": 2}, None, 2),
  "rising-newest": (row([0.3, 0.4, 1.5], busy=3), ON, {"run": 3, "check": 2}, None, 2),
  "rising-four": (row([0.3, 0.3, 0.4, 1.5], busy=3), ON, {"run": 3, "check": 2}, None, 2),
  "half-high": (row([0.3, 1.45, 1.5, 0.3], busy=3), ON, {"run": 3, "check": 2}, None, 2),
  "edge-under": (row([0.89, 0.89, 0.89], busy=3), ON, {"run": 3, "check": 2}, None, 2),
  "edge-at": (row([0.9, 0.9, 0.9], busy=3), ON, {"run": 3, "check": 2}, None, 2),
  "one-high-old": (row([1.1, 0.5, 0.5], busy=3), ON, {"run": 3, "check": 2}, None, 2),
  "burst-near-max": (row([0.2, 1.45, 0.2], busy=3), ON, {"run": 3, "check": 2}, None, 2),
  "mem-band": (row([0.2, 0.2, 0.2], avail=25.0, busy=3), ON, {"run": 3, "check": 2}, None, 2),
  "cold-held-run": (row([0.1, 0.2, 0.1], busy=3), {"mode": "on", "run": (2, 4), "check": (1, 3)}, {"run": 1, "check": 3}, None, 3, {"run"}),
  "few": (row([3.0]), ON, {"run": 3, "check": 2}, None),
  "old-points": (dict(row([3.0, 3.0, 3.0]), history=[[NOW - 9000, 3.0, 60, 0], [NOW - 8000, 3.0, 60, 0], [NOW, 3.0, 60, 0]]), ON, {"run": 3, "check": 2}, None),
  "cooldown": (row([2.5, 2.8, 3.0]), ON, {"run": 3, "check": 2}, NOW - 300),
  "cooled": (row([2.5, 2.8, 3.0]), ON, {"run": 3, "check": 2}, NOW - 1500),
  "over-ceiling": (row([0.1, 0.1]), ON, {"run": 6, "check": 2}, NOW - 60),
  "under-floor": (row([2.5, 2.8]), {"mode": "on", "run": (2, 4), "check": (1, 3)}, {"run": 1, "check": 2}, None),
  "off": (row([2.5, 2.8, 3.0]), {"mode": "off"}, {"run": 3, "check": 2}, None),
  "advise-no-bounds-hot": (row([2.5, 2.8, 3.0]), {"mode": "advise"}, {"run": 3, "check": 2}, None),
  "advise-no-bounds-cold": (row([0.1, 0.1, 0.1], busy=3), {"mode": "advise"}, {"run": 3, "check": 2}, None),
  "unread-check": (row([2.5, 2.8, 3.0]), ON, {"run": 3, "check": None}, None),
  "cold-unread-check": (row([0.1, 0.2, 0.1], busy=3), ON, {"run": 3, "check": None}, None, 5),
  "cold-held-check": (row([0.1, 0.2, 0.1], busy=3), {"mode": "on", "run": (1, 4), "check": (2, 3)}, {"run": 3, "check": 1}, None, 3, {"check"}),
  "hot-held-run": (row([2.5, 2.8, 3.0]), ON, {"run": 6, "check": 2}, None, None, {"run"}),
  # run demand: the busy slots plus what this host could claim now (dispatch-queue claimable)
  "cold-queued": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3, "check": 3}, None, 0, (), 2),
  "cold-queued-short": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3, "check": 3}, None, 0, (), 1),
  "cold-queued-none": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3, "check": 3}, None, 0, (), 0),
  "cold-idle-empty": (row([0.1, 0.2, 0.1], busy=0), ON, {"run": 3, "check": 3}, None, 0, (), 0),
  "cold-queue-unread": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3, "check": 3}, None, 0, (), None),
  "cold-busy-unread": (dict(row([0.1, 0.2, 0.1]), slots={"cap": 3}), ON, {"run": 3, "check": 3}, None, 0, (), 3),
  "cold-check-queued": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3, "check": 2}, None, 1, (), 2),
  "hot-queued": (row([2.5, 2.8, 3.0], busy=1), ON, {"run": 3, "check": 2}, None, 0, (), 5),
  # the load attributed (reef-blame-fix): the runs' part of the CPU on each point, load_by on the newest row
  "hot-ci": (arow([2.5, 2.8, 3.0], [0.1, 0.1, 0.1], CI_LB), ON, {"run": 3, "check": 1}, None),
  "hot-ci-check": (arow([2.5, 2.8, 3.0], [0.1, 0.1, 0.1], CI_LB), ON, {"run": 3, "check": 2}, None),
  "hot-runs": (arow([2.5, 2.8, 3.0], [0.8, 0.85, 0.8], RUN_LB), ON, {"run": 3, "check": 1}, None),
  "hot-runs-check": (arow([2.5, 2.8, 3.0], [0.8, 0.85, 0.8], RUN_LB), ON, {"run": 3, "check": 2}, None),
  "hot-ci-mem": (arow([2.5, 2.8, 3.0], [0.1, 0.1, 0.1], CI_LB, avail=12.0), ON, {"run": 3, "check": 2}, None),
  "hot-ci-unsplit": (arow([2.5, 2.8, 3.0], [0.1, None, 0.1], CI_LB), ON, {"run": 3, "check": 1}, None),
  "hot-ci-old-points": (row([2.5, 2.8, 3.0]), ON, {"run": 3, "check": 1}, None),
  "shared-mac": (arow([1.36, 1.2, 1.64, 1.36], [0.05, 0.04, 0.06, 0.05], CI_LB, busy=1, cap=1), ON, {"run": 1, "check": 3}, None, 0, (), 2),
  "shared-peak": (arow([3.56, 2.64, 2.89], [0.04, 0.05, 0.05], CI_LB, busy=1, cap=1), ON, {"run": 1, "check": 1}, None, 0, (), 2),
  "cold-share-rising": (arow([1.2, 1.3, 1.4], [0.1, 0.1, 0.7], CI_LB, busy=3), ON, {"run": 3, "check": 3}, None),
  "split-newest-unsplit": (arow([0.5, 0.5, 0.5, 3.0], [0.1, 0.1, 0.1, None], CI_LB, busy=3), ON, {"run": 3, "check": 3}, None),
  "split-newest-over": (arow([1.0, 1.45, 3.5], [0.05, 0.05, 0.05], CI_LB, busy=3), ON, {"run": 3, "check": 3}, None),
  "middle-runs": (arow([1.2, 1.3, 1.4], [0.9, 0.9, 0.9], RUN_LB, busy=3), ON, {"run": 3, "check": 3}, None),
}
for name in sys.argv[2:]:
    c = cases[name]
    r, b, cur, last = c[:4]
    demand, held = (c[4] if len(c) > 4 else None), (c[5] if len(c) > 5 else ())
    if len(c) > 6:
        print(show(m.decide(r, b, cur, NOW, last, demand, held, c[6])))
    else:
        print(show(m.decide(r, b, cur, NOW, last, demand, held)))
PY
rule() { python3 "$T/rule.py" "$RF" "$1"; }
has "$(rule hot-check)" "hot check:2>1" "hot: a check slot given back first"
has "$(rule hot-run)" "hot run:3>2" "hot, checks at their floor: a run slot"
has "$(rule hot-floor)" "every floor" "hot at both floors: said, nothing changed"
has "$(rule hot-mem)" "hot check:2>1" "hot by free memory under 1.2× headroom's avail"
has "$(rule hot-swap)" "hot check:2>1" "hot by swapping over half headroom's rate"
has "$(rule one-spike)" "hold -" "one spike in three samples: the median holds"
has "$(rule two-spike)" "2 sample(s)" "two samples, one a spike: no median of two, holds"
has "$(rule since-change)" "2 sample(s) in the last 35 min since the last change" "past the cooldown, only the samples since the change count"
has "$(rule cold-check)" "cold check:2>3" "cold, checks filling both slots: a check slot back first"
has "$(rule cold-check-idle)" "cold run:3>4 room, and 1 of 2 check slots busy; 3 of 3 run slots busy: run cap 3 → 4" "cold with a check slot free and every run slot busy: the run cap grows"
has "$(rule cold-both-idle)" "cold - room, and 1 of 3 run slots busy: no need to grow" "cold with idle check slots and idle runs: holds with the old note, naming the limit judged last"
has "$(rule cold-check-idle-ceiling)" "cold - room, and 1 of 2 check slots (running or waiting) busy: no need to grow" "cold with a check slot free and run at its ceiling: holds, naming check slots"
has "$(rule cold-check-unread)" "? of 2 check slots" "cold, check demand unread: check slots hold"
has "$(rule cold-run)" "cold run:3>4" "cold, checks at their ceiling, every slot busy: a run slot"
has "$(rule cold-idle)" "no need to grow" "cold with slots free: the cap holds"
has "$(rule cold-ceiling)" "every ceiling" "cold at both ceilings: holds"
has "$(rule cold-swapping-before)" "hold -" "swapping inside the window: no growth"
has "$(rule middle)" "hold -" "between the bands: holds"
has "$(rule baseline)" "cold check:2>3" "a steady baseline under 0.6× load-max (an editor's load): cold, a slot back"
has "$(rule baseline-spike)" "hold -" "one sample past load-max in the window: holds"
has "$(rule rising-newest)" "newest sample 1.50" "a rising load (newest at load-max): holds, saying so"
has "$(rule rising-four)" "hold -" "a rising load over four samples: holds"
has "$(rule half-high)" "2 samples at or over" "half the window at load-max: holds"
has "$(rule edge-under)" "cold check:2>3" "a steady 0.89 per core (under 0.6× 1.5): cold"
has "$(rule edge-at)" "not under 0.90" "a steady 0.90 per core: holds"
has "$(rule one-high-old)" "cold check:2>3" "one old sample over 0.6× load-max, under 0.8×, the rest low: cold"
has "$(rule burst-near-max)" "over 1.20 (0.8× load-max)" "a burst at 97% of load-max in the window: holds"
has "$(rule mem-band)" "25 % free, cold needs over 30 %" "low load, memory between hot's and cold's lines: holds, naming memory"
has "$(rule cold-held-run)" "run-cap held by hand: holds" "cold, the run cap held by hand: says so"
has "$(rule few)" "1 sample(s)" "one sample: holds, says why"
has "$(rule old-points)" "1 sample(s)" "samples older than the window do not count"
has "$(rule cooldown)" "held: the last change was 5 min ago" "a change 5 min ago: held"
has "$(rule cooled)" "hot check:2>1" "a change 25 min ago: free again"
has "$(rule over-ceiling)" "run:6>4" "a cap over the ceiling comes back inside, cooldown or not"
has "$(rule under-floor)" "run:1>2" "a cap under the floor comes back inside"
has "$(rule off)" "off (lighthouse/reef)" "mode=off: nothing"
has "$(rule advise-no-bounds-hot)" "hot check:2>1" "advise with no bounds still says what a hot host gives back"
has "$(rule advise-no-bounds-cold)" "no bounds to grow into" "advise with no bounds never grows"
has "$(rule unread-check)" "hot run:3>2" "check slots unread: the run cap gives"
has "$(rule cold-unread-check)" "check-slots unread: holds" "cold, check slots unread: the run cap does not grow past them"
has "$(rule cold-held-check)" "check-slots held by hand: holds" "cold, check slots held under their ceiling: the run cap does not grow past them"
has "$(rule hot-held-run)" "hot check:2>1" "hot, the run cap held outside its bounds: check slots still given back"
has "$(rule cold-queued)" "cold run:3>4" "cold, one run slot busy, two claimable entries queued: the run cap grows"
has "$(rule cold-queued-short)" "cold - room, and 1 of 3 run slots busy, 1 more queued for here: no need to grow" "cold, demand under the cap: holds, naming what waits"
has "$(rule cold-queued-none)" "cold - room, and 1 of 3 run slots busy: no need to grow" "cold, one slot busy and nothing claimable (a need the host lacks, the floor: claimable's 0): holds"
has "$(rule cold-idle-empty)" "cold - room, and 0 of 3 run slots busy: no need to grow" "an idle cold host with nothing claimable: holds"
has "$(rule cold-queue-unread)" "cold - room, and 1 of 3 run slots busy, the queue unread: no need to grow" "a queue reader that fails counts no demand"
has "$(rule cold-busy-unread)" "cold run:3>4" "busy unread (counted as none), three claimable: the queue alone fills the cap"
has "$(rule cold-check-queued)" "cold run:3>4 room, and 1 of 2 check slots busy; 1 of 3 run slots busy, 2 more queued for here: run cap 3 → 4" "a check slot free, run demand at the cap: the run cap grows, the note naming both"
has "$(rule hot-queued)" "hot check:2>1" "hot with work queued: unchanged, a check slot given back"
echo "-- the load attributed: a hot step only for the runs' own share"
has "$(rule hot-ci)" "hold - " "hot, the load CI's (its runs' share 0.28): the run cap holds"
has "$(rule hot-ci)" "its runs' share only 0.28: not its runs' load" "  its line names the runs' share"
has "$(rule hot-ci)" "made by CI's runners 7.0 cores, this login's runs and checks 0.9 cores, other logins (a builder's runs) 0.6 cores, the system (Spotlight, the OS) 0.5 cores" "  and what made the load, biggest first"
has "$(rule hot-ci-check)" "hold - " "hot, the load CI's: check slots hold too"
has "$(rule hot-runs)" "hot run:3>2" "hot, the load its runs' (share 2.38): the run cap steps down as before"
has "$(rule hot-runs)" "its runs' share 2.38 over it on its own; made by this login's runs and checks 7.5 cores" "  its change line names the share and the source"
has "$(rule hot-runs-check)" "hot check:2>1" "hot, the load its runs': a check slot first, as before"
has "$(rule hot-ci-mem)" "hot check:2>1" "hot by memory, the load CI's: memory is judged whole, a check slot given back"
has "$(rule hot-ci-mem)" "not its runs' load" "  the line still says the load was not its runs'"
has "$(rule hot-ci-unsplit)" "hot run:3>2" "a window with two split points of three: the whole load, as before"
has "$(rule hot-ci-old-points)" "hot run:3>2" "an older sampler's points (four numbers): the whole load, as before"
has "$(rule shared-mac)" "cold run:1>2" "a shared Mac's profile (load 1.2-1.6 per core, its one run 5 %): cold for its runs, the cap grows back"
has "$(rule shared-mac)" "of a load of 1.36; made by CI's runners" "  its line names the whole load and its source"
has "$(rule shared-peak)" "hold - " "a shared Mac's peak (2.6-3.6 per core, its run 5 %) at cap 1: holds, never a cut"
has "$(rule cold-share-rising)" "newest sample 0.98, not under 0.90 (rising)" "the runs' share rising: holds, judged on the share"
has "$(rule split-newest-unsplit)" "newest sample 3.00, not under 0.90 (rising)" "the newest point unsplit: the whole load judged, its rise holds growth"
has "$(rule split-newest-over)" "newest sample's whole load 3.50, over load-max 1.50" "the runs' share cold, the newest whole load over load-max: no growth into it"
has "$(rule middle-runs)" "median its runs' share of the load 1.17 per core" "the runs' share between the bands: holds, naming the share"

echo "-- apply"
# the stand-in `regatta`: `limit get <key> --on <host>` and `limit set <key> <host>:<n> --why <text>` only, as the real one takes them
cat > "$T/bin/regatta" <<PY
#!/usr/bin/env python3
import json, os, sys
st = "$T/limits.json"
d = json.load(open(st)) if os.path.exists(st) else {}
a = sys.argv[1:]
if a[:2] == ["limit", "set"]:   # the real set refuses a change without --why TEXT (since 2026-11-04)
    if "--why" not in a or a.index("--why") + 1 >= len(a) or not a[a.index("--why") + 1].strip():
        print("regatta limit: set takes --why TEXT, one line saying why", file=sys.stderr); sys.exit(2)
    i = a.index("--why"); open("$T/whys", "a").write(a[i + 1] + "\n"); a = a[:i] + a[i + 2:]
open("$T/calls", "a").write(" ".join(a) + " LIMIT_HOST=%s\n" % os.environ.get("LIMIT_HOST"))
if a[:2] == ["limit", "set"]:   # the writer limit records: a session's id names one (its guard judges by it)
    open("$T/sids", "a").write("%s %s\n" % (os.environ.get("CLAUDE_CODE_SESSION_ID"), os.environ.get("CODEX_SESSION_ID")))
keys = ("wharf-runs/run-cap", "wharf-runs/check-slots")
if a[:2] == ["limit", "get"] and len(a) == 5 and a[2] in keys and a[3] == "--on":
    print("%s  %s  %s  live" % (a[2], a[4], d.get(a[2], {}).get(a[4], 3))); sys.exit()
if a[:2] == ["limit", "set"] and len(a) == 4 and a[2] == "lighthouse/reef" and ":" in a[3]:
    if os.environ.get("STUB_FAIL"):
        print("regatta limit: refused", file=sys.stderr); sys.exit(2)
    if os.environ.get("STUB_READBACK"):
        print("regatta limit: written, read back otherwise", file=sys.stderr); sys.exit(3)
    sys.exit()
if a[:2] == ["limit", "set"] and len(a) == 4 and a[2] in keys and ":" in a[3]:
    h, n = a[3].split(":")
    if not n.isdigit() or os.environ.get("STUB_FAIL"):
        print("regatta limit: refused", file=sys.stderr); sys.exit(2)
    d.setdefault(a[2], {})[h] = int(n); json.dump(d, open(st, "w")); sys.exit()
print("regatta: the stand-in takes limit get KEY --on HOST and limit set KEY HOST:N, not %s" % a, file=sys.stderr); sys.exit(2)
PY
chmod +x "$T/bin/regatta"; export REEF_TOOL_REGATTA="$T/bin/regatta"
# a stand-in `dispatch-queue claimable`: STUB_QUEUED entries wait for here (STUB_QUEUED_RC: its exit); no other verb
cat > "$T/bin/dispatch-queue" <<SH
#!/bin/sh
[ "\$#" = 1 ] && [ "\$1" = claimable ] || { echo "dispatch-queue: the stand-in takes claimable alone, not \$*" >&2; exit 2; }
printf '%s DISPATCH_HOST=%s\n' "\$1" "\$DISPATCH_HOST" > "$T/dq"
echo "\${STUB_QUEUED:-0}"; exit "\${STUB_QUEUED_RC:-0}"
SH
chmod +x "$T/bin/dispatch-queue"; export REEF_TOOL_DISPATCH_QUEUE="$T/bin/dispatch-queue"
mkrow() {   # loads… → $T/row.json, sampled now
  python3 - "$T/row.json" "$@" <<'PY'
import json, sys, time
now = int(time.time()); loads = [float(x) for x in sys.argv[2:]]
hist = [[now - 600 * (len(loads) - 1 - i), l, 60.0, 0.0] for i, l in enumerate(loads)]
json.dump({"host": "host-a", "at": now, "history": hist, "mem": {"avail": 60.0, "rate": 0.0},
           "limits": {"load_max": 1.5, "avail": 15.0, "rate": 30.0, "cap": 3}, "slots": {"busy": 3, "cap": 3}}, open(sys.argv[1], "w"))
PY
}
printf '{"wharf-runs/run-cap": {"host-a": 3}, "wharf-runs/check-slots": {"host-a": 3}}' > "$T/limits.json"
line "host-a:mode=on,run=1-4,check=1-3"
mkrow 2.6 2.9 3.1
out=$(CLAUDE_CODE_SESSION_ID=typed-sw CODEX_SESSION_ID=cx-1 python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "0" "apply: exit 0"
has "$out" "change wharf-runs/check-slots 3 → 2" "apply says the change"
check "$(cat "$T/sids")" "None None" "a sweep typed in a session: reef's write carries no session id (limit would judge it another writer)"
has "$(cat "$T/calls")" "limit set wharf-runs/check-slots host-a:2 LIMIT_HOST=host-a" "apply writes through regatta limit set, naming its host"
check "$(python3 -c "import json;print(json.load(open('$T/limits.json'))['wharf-runs/check-slots']['host-a'])")" "2" "the stand-in holds 2"
has "$(cat "$T/whys")" "reef: load" "apply's set carries --why, reef's reason (limit set refuses one without)"
has "$(python3 "$RF" log)" "check-slots 3 → 2  done" "the ledger records it done"
: > "$T/calls"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "held: the last change was 0 min ago" "a second turn inside the cooldown holds"
hasnt "$(cat "$T/calls")" "limit set" "and writes nothing"
rm -f "$LC/reef.jsonl"; : > "$T/calls"
STUB_FAIL=1 python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1; check "$?" "3" "a refused write: exit 3"
has "$(python3 "$RF" log)" "FAILED" "and the ledger says FAILED"
has "$(python3 "$RF" plan --row "$T/row.json")" "held:" "a failed write starts the cooldown too (never a write every sweep)"
rm -f "$LC/reef.jsonl"; : > "$T/calls"
line "host-a:mode=advise,run=1-4,check=1-3"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "would change wharf-runs/check-slots 2 → 1" "advise: says what it would do"
hasnt "$(cat "$T/calls")" "limit set" "advise: writes nothing"
has "$(python3 "$RF" log)" "advised" "advise: the ledger says advised"
line "host-a:mode=on,run=1-4,check=1-3"; : > "$T/calls"
REGATTA_UNATTENDED=1 python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1; check "$?" "2" "apply under an unattended caller: refused"
AUTOFINISH_CALLER_UNATTENDED=1 python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1; check "$?" "2" "and under a peer's unattended caller"
hasnt "$(cat "$T/calls")" "limit" "an unattended caller reads and writes nothing"
REGATTA_UNATTENDED=1 python3 "$RF" plan --row "$T/row.json" >/dev/null 2>&1; check "$?" "0" "plan stays open to an unattended caller"
echo "-- apply with the load attributed (reef-blame-fix)"
mkrow_split() {   # FRAC loads… → $T/row.json, each point carrying the runs' part FRAC, load_by naming CI as the source
  python3 - "$T/row.json" "$@" <<'PY'
import json, sys, time
now = int(time.time()); frac = float(sys.argv[2]); loads = [float(x) for x in sys.argv[3:]]
hist = [[now - 600 * (len(loads) - 1 - i), l, 60.0, 0.0, frac] for i, l in enumerate(loads)]
lb = {"runs": round(10 * frac, 1), "ci": round(10 * (1 - frac), 1), "logins": 0.0, "mine": 0.0, "system": 0.0}
json.dump({"host": "host-a", "at": now, "history": hist, "mem": {"avail": 60.0, "rate": 0.0}, "load_by": lb,
           "limits": {"load_max": 1.5, "avail": 15.0, "rate": 30.0, "cap": 3}, "slots": {"busy": 3, "cap": 3}}, open(sys.argv[1], "w"))
PY
}
rm -f "$LC/reef.jsonl"; : > "$T/calls"; : > "$T/whys"
printf '{"wharf-runs/run-cap": {"host-a": 3}, "wharf-runs/check-slots": {"host-a": 1}}' > "$T/limits.json"
mkrow_split 0.1 2.6 2.9 3.1
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "0" "a hot host whose load is CI's: exit 0"
has "$out" "hold — load 2.90 per core (median of 3) over load-max 1.50, its runs' share only 0.29: not its runs' load; made by CI's runners 9.0 cores, this login's runs and checks 1.0 cores (newest sample) — holds" "  its line names the share and the source"
hasnt "$(cat "$T/calls")" "limit set" "  and the run cap is not cut"
mkrow_split 0.8 2.6 2.9 3.1
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "change wharf-runs/run-cap 3 → 2" "a hot host whose load is its runs': the run cap steps down, as before"
has "$(cat "$T/whys")" "its runs' share 2.32 over it on its own; made by this login's runs and checks 8.0 cores" "  its --why names the share and the source"
python3 - "$T/row.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["at"] -= 3600; json.dump(d, open(sys.argv[1], "w"))
PY
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "4" "a row an hour old: exit 4"
has "$out" "no reading of now" "and says why"
python3 "$RF" apply --row "$T/nowhere.json" >/dev/null 2>&1; check "$?" "4" "no row: exit 4"
mkrow 2.6 2.9 3.1
python3 - "$T/row.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["host"] = "host-b"; json.dump(d, open(sys.argv[1], "w"))
PY
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1; check "$?" "4" "another host's row: exit 4"

echo "-- the owner's hand set, mode=off, one turn at a time"
rm -f "$LC/reef.jsonl"; rm -f "$T/limits.json"; : > "$T/calls"
line "host-a:mode=on,run=1-4,check=1-3"; mkrow 2.6 2.9 3.1
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1
python3 - "$LC/reef.jsonl" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
for r in rows: r["at"] -= 3600
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
python3 -c "import json;d=json.load(open('$T/limits.json'));d['wharf-runs/check-slots']['host-a']=3;json.dump(d,open('$T/limits.json','w'))"
: > "$T/calls"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "held: wharf-runs/check-slots 3 set by hand (reef left 2)" "a value reef never left there: held as the owner's word"
hasnt "$(cat "$T/calls")" "limit set" "and nothing written over it"
has "$(python3 "$RF" log)" "seen" "the ledger records what it saw"
has "$(python3 "$RF" plan --row "$T/row.json")" "held: the last change was 0 min ago" "the next turn holds a cooldown from the sighting"
line "host-a:mode=off"; : > "$T/calls"
check "$(python3 "$RF" apply --row "$T/row.json" 2>&1)" "" "mode=off: apply says nothing"
check "$(cat "$T/calls")" "" "and reads no limit"
line "host-a:mode=on,run=1-4,check=1-3"
python3 - "$LC/reef.lock" <<'PY' &
import fcntl, sys, time
f = open(sys.argv[1], "a"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[1] + ".held", "w").close(); time.sleep(20)
PY
holder=$!
for _ in $(seq 1 50); do [ -f "$LC/reef.lock.held" ] && break; sleep 0.2; done
: > "$T/calls"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "0" "a turn while another holds the lock: exit 0"
has "$out" "another reef turn is running here" "and says so"
check "$(cat "$T/calls")" "" "and reads and writes nothing"
kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null; rm -f "$LC/reef.lock.held"

echo "-- check demand (check's slot folder)"
cat > "$T/demand.py" <<'PY'
import importlib.machinery, importlib.util, sys
spec = importlib.util.spec_from_loader("reef", importlib.machinery.SourceFileLoader("reef", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
print(m.check_demand())
PY
SD="$T/slots"; mkdir -p "$SD/slot-1" "$SD/queue"; sleep 30 & live=$!
echo "$live" > "$SD/slot-1/pid"; printf '%s\nx\n/w\n' "$live" > "$SD/queue/1.$live"; printf '999999\nx\n/w\n' > "$SD/queue/2.999999"
check "$(CHECK_SLOT_DIR="$SD" python3 "$T/demand.py" "$RF")" "1" "a live holder, its own ticket and a dead ticket: one check"
check "$(CHECK_SLOT_DIR="$T/none" python3 "$T/demand.py" "$RF")" "None" "no slot folder: unknown"
kill "$live" 2>/dev/null; wait "$live" 2>/dev/null
rm -f "$LC/reef.jsonl"; line "host-a:mode=on,run=1-5,check=1-2"; mkrow 0.1 0.2 0.1
python3 - "$T/row.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["slots"] = {"busy": 1, "cap": 1}; json.dump(d, open(sys.argv[1], "w"))
PY
printf '{"wharf-runs/run-cap": {"host-a": 1}, "wharf-runs/check-slots": {"host-a": 1}}' > "$T/limits.json"
out=$(CHECK_SLOT_DIR="$SD" python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "change wharf-runs/run-cap 1 → 2" "reef plan on a cold host with idle check slots and every run slot busy prints a run-cap step"
has "$out" "room, and 0 of 1 check slots busy; 1 of 1 run slots busy: run cap 1 → 2" "and the plan's note names the limit it judged last"
# run demand through `reef plan`: one slot of three busy, the stand-in queue saying two entries wait for here
python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));d["slots"]={"busy":1,"cap":3};json.dump(d,open(sys.argv[1],"w"))' "$T/row.json"
printf '{"wharf-runs/run-cap": {"host-a": 3}, "wharf-runs/check-slots": {"host-a": 2}}' > "$T/limits.json"
out=$(STUB_QUEUED=2 CHECK_SLOT_DIR="$SD" python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "change wharf-runs/run-cap 3 → 4" "reef plan on a cold host with claimable entries waiting prints a run-cap step"
has "$out" "1 of 3 run slots busy, 2 more queued for here: run cap 3 → 4" "and its note names the entries that wait"
check "$(cat "$T/dq")" "claimable DISPATCH_HOST=host-a" "the queue is asked for this host's count, as reef names it"
out=$(STUB_QUEUED=0 CHECK_SLOT_DIR="$SD" python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "1 of 3 run slots busy: no need to grow" "nothing claimable here: holds"
out=$(STUB_QUEUED=2 STUB_QUEUED_RC=1 CHECK_SLOT_DIR="$SD" python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "the queue unread: no need to grow" "the queue's reader fails: no demand, holds"
check "$(STUB_QUEUED=2 CHECK_SLOT_DIR="$SD" python3 "$RF" plan --json --row "$T/row.json" 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["queued"])')" "2" "plan --json carries the count"
# read only where the run cap's growth is judged: a hot host, or one with its run cap at the ceiling, never asks
rm -f "$T/dq"; mkrow 2.6 2.9 3.1
check "$(STUB_QUEUED=2 python3 "$RF" plan --json --row "$T/row.json" 2>/dev/null | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["state"],d["queued"])')" "hot None" "hot: the queue is not read"
check "$([ -f "$T/dq" ] && echo asked || echo not)" "not" "and no dispatch-queue call was made"
mkrow 0.1 0.2 0.1
python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));d["slots"]={"busy":1,"cap":3};json.dump(d,open(sys.argv[1],"w"))' "$T/row.json"
# the real road: this checkout's wharf-runs dispatch-queue, on the scratch config (an empty queue reads 0, not unread)
out=$(env -u REEF_TOOL_DISPATCH_QUEUE CHECK_SLOT_DIR="$SD" python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "1 of 3 run slots busy: no need to grow" "reef finds wharf-runs' dispatch-queue and reads its count"
hasnt "$out" "unread" "and the count read"

echo "-- the bounds through the core's entries reader"
printf '%s\n' "# reef's bounds" "host-a:" "mode=on,run=1-3,check=1-2 (set 2026-11-04)" > "$(cfg_own lighthouse/reef)"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=on,run=1-3,check=1-2" "a comment, one word a line and a note: read as one entry"

echo "-- reef seed: a new host's line from its own cap and slots"
rm -f "$(cfg_own lighthouse/reef)" "$T/limits.json"; : > "$T/calls"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':4},'wharf-runs/check-slots':{'host-a':2}},open('$T/limits.json','w'))"
check "$(python3 "$RF" seed --dry-run 2>&1)" "reef host-a: would set lighthouse/reef host-a:mode=on,run=1-4,check=1-2" "seed --dry-run says the line"
hasnt "$(cat "$T/calls")" "limit set" "and writes nothing"
out=$(python3 "$RF" seed 2>&1); check "$?" "0" "seed: exit 0"
has "$(cat "$T/calls")" "limit set lighthouse/reef host-a:mode=on,run=1-4,check=1-2 LIMIT_HOST=host-a" "seed writes through regatta limit set, naming its host"
has "$(cat "$T/whys")" "reef seed: from run cap" "seed's set carries --why"
line "host-a:mode=advise"; : > "$T/calls"
has "$(python3 "$RF" seed 2>&1)" "its line stands" "a host with a line, advise included: left alone"
hasnt "$(cat "$T/calls")" "limit" "and nothing read or written"
line "*:mode=off"; : > "$T/calls"
has "$(python3 "$RF" seed 2>&1)" "lighthouse/reef *:" "a *: line counts as the host's"
hasnt "$(cat "$T/calls")" "limit set" "and nothing written"
line "host-a:mode=onn"; python3 "$RF" seed >/dev/null 2>&1; check "$?" "2" "a line that does not read: refused, never overwritten"
rm -f "$(cfg_own lighthouse/reef)"; : > "$T/calls"
REGATTA_UNATTENDED=1 python3 "$RF" seed >/dev/null 2>&1; check "$?" "2" "seed under an unattended caller: refused"
hasnt "$(cat "$T/calls")" "limit" "and reads nothing"
STUB_FAIL=1 python3 "$RF" seed >/dev/null 2>&1; check "$?" "3" "a refused write: exit 3"

echo "-- a hand set outside the bounds: held, never clamped"
rm -f "$LC/reef.jsonl"; : > "$T/calls"; line "host-a:mode=on,run=1-4,check=1-3"; mkrow 2.6 2.9 3.1
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':6},'wharf-runs/check-slots':{'host-a':2}},open('$T/limits.json','w'))"
printf '%s\n' "{\"at\": $(( $(date +%s) - 7200 )), \"host\": \"host-a\", \"key\": \"wharf-runs/run-cap\", \"from\": 3, \"to\": 4, \"done\": true, \"tried\": true, \"mode\": \"on\"}" > "$LC/reef.jsonl"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "held: wharf-runs/run-cap 6 was set by hand outside its bounds 1-4" "a raise past the ceiling by hand: held"
hasnt "$(cat "$T/calls")" "limit set" "and not moved back inside"
has "$(python3 "$RF" plan --row "$T/row.json")" "set by hand outside its bounds" "the next turn still holds it (the hand set reef saw)"
line "host-a:mode=on,run=1-5,check=1-3"; : > "$T/calls"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$(cat "$T/calls")" "limit set wharf-runs/run-cap host-a:5" "a line changed since the hand set: the newer word, back inside"
line "host-a:mode=on,run=1-4,check=1-3"
rm -f "$LC/reef.jsonl"; : > "$T/calls"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':6},'wharf-runs/check-slots':{'host-a':2}},open('$T/limits.json','w'))"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$(cat "$T/calls")" "limit set wharf-runs/run-cap host-a:4" "no hand set seen (no history here): the bounds win, back inside"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':6},'wharf-runs/check-slots':{'host-a':2}},open('$T/limits.json','w'))"
printf '%s\n' "{\"at\": $(( $(date +%s) - 7200 )), \"host\": \"host-a\", \"key\": \"wharf-runs/run-cap\", \"to\": 6, \"seen\": 6, \"tried\": true, \"range\": \"1-4\", \"mode\": \"on\"}" > "$LC/reef.jsonl"
: > "$T/calls"; out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$(cat "$T/calls")" "limit set wharf-runs/check-slots host-a:1" "a run cap held outside its bounds: a hot host still gives a check slot back"
has "$out" "held: wharf-runs/run-cap 6 was set by hand" "…saying which limit it holds"
line "host-a:mode=on,run=1-4,check=1-4"; : > "$T/calls"; out=$(python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "held: wharf-runs/run-cap 6" "the other limit's range changed: the hand set still held"
line "host-a:mode=on,run=1-8,check=1-3"; : > "$T/calls"; python3 "$RF" apply --row "$T/row.json" > /dev/null 2>&1
has "$(python3 "$RF" log)" "its range changed since the hand set" "its own range changed: the hand set spent, recorded"
line "host-a:mode=on,run=1-4,check=1-3"; : > "$T/calls"
python3 - "$LC/reef.jsonl" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
for r in rows: r["at"] -= 3600
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$(cat "$T/calls")" "limit set wharf-runs/run-cap host-a:4" "the range back as it was (A, B, A): the spent hand set never returns, back inside"
printf '%s\n' "{\"at\": $(( $(date +%s) - 7200 )), \"host\": \"host-a\", \"key\": \"wharf-runs/run-cap\", \"to\": 6, \"seen\": 6, \"tried\": true, \"range\": \"1-4\", \"mode\": \"on\"}" > "$LC/reef.jsonl"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':6},'wharf-runs/check-slots':{'host-a':2}},open('$T/limits.json','w'))"
line "host-a:mode=advise,run=1-8,check=1-3"; python3 "$RF" apply --row "$T/row.json" > /dev/null 2>&1
has "$(python3 "$RF" log)" "its range changed since the hand set" "an advise line with another range between: the hand set spent too"

echo "-- the ledger's trim keeps each limit's last word"
cat > "$T/trim.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
spec = importlib.util.spec_from_loader("reef", importlib.machinery.SourceFileLoader("reef", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
f = m.ledger(); f.parent.mkdir(parents=True, exist_ok=True)
rows = [{"at": 1, "host": "host-a", "key": "wharf-runs/run-cap", "to": 6, "seen": 6, "range": "1-4"}]
rows += [{"at": 2 + i, "host": "host-a", "key": "wharf-runs/check-slots", "from": 2, "to": 2, "done": False, "mode": "advise"} for i in range(2000)]
f.write_text("".join(json.dumps(r) + "\n" for r in rows))
m.record({"at": 9999, "host": "host-a", "key": "wharf-runs/check-slots", "to": 2, "done": False, "mode": "advise"})
left = m.ledger_rows()
print(len(left), m.known("host-a", by_hand=True).get("run"))
PY
check "$(python3 "$T/trim.py" "$RF")" "1001 (6, '1-4')" "past 2000 rows: the last 1000 kept, and the run cap's hand set before the cut"
rm -f "$LC/reef.jsonl"

echo "-- a node's one seed (apply --seed)"
rm -f "$LC/reef.jsonl" "$(cfg_own lighthouse/reef)"; : > "$T/calls"; mkdir -p "$LC"; : > "$LC/reef-seed"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':4},'wharf-runs/check-slots':{'host-a':2}},open('$T/limits.json','w'))"
python3 "$RF" apply --seed --row "$T/row.json" > /dev/null 2>&1
hasnt "$(cat "$T/calls")" "lighthouse/reef" "a marker with no node's record beside it (a stray): no seed"
mkdir -p "$(cfg_own wharf-runs/node)"; : > "$(cfg_own wharf-runs/node/reef-seed-asked)"; : > "$T/calls"
python3 "$RF" apply --row "$T/row.json" > /dev/null 2>&1
hasnt "$(cat "$T/calls")" "lighthouse/reef" "apply without --seed: no seed"
python3 "$RF" apply --seed --row "$T/row.json" > "$T/out" 2>&1
has "$(cat "$T/calls")" "limit set lighthouse/reef host-a:mode=on,run=1-4,check=1-2" "apply --seed with the marker: the line seeded first"
check "$([ -e "$LC/reef-seed" ] && echo kept || echo gone)" "gone" "the marker spent"
has "$(python3 "$RF" log)" "seeded" "the ledger says it seeded"
has "$(python3 "$RF" log)" "run-cap None → 4  baseline" "…and what it found each limit at"
line "host-a:mode=on,run=1-4,check=1-2"; mkrow 2.6 2.9 3.1
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':6},'wharf-runs/check-slots':{'host-a':2}},open('$T/limits.json','w'))"
: > "$T/calls"; out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "held: wharf-runs/run-cap 6 was set by hand" "a raise past a seeded ceiling: held, the seed's reading its baseline"
hasnt "$(cat "$T/calls")" "run-cap host-a:4" "…never moved back down"
rm -f "$(cfg_own lighthouse/reef)"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':4},'wharf-runs/check-slots':{'host-a':2}},open('$T/limits.json','w'))"
: > "$T/calls"; python3 "$RF" apply --seed --row "$T/row.json" > /dev/null 2>&1
hasnt "$(cat "$T/calls")" "lighthouse/reef" "no marker: never seeded again (a line removed stays removed)"
: > "$LC/reef-seed"; line "host-a:mode=advise"; : > "$T/calls"
python3 "$RF" apply --seed --row "$T/row.json" > /dev/null 2>&1
hasnt "$(cat "$T/calls")" "limit set lighthouse/reef" "a line already there: not overwritten"
check "$([ -e "$LC/reef-seed" ] && echo kept || echo gone)" "gone" "…and the marker spent"
rm -f "$(cfg_own lighthouse/reef)"; : > "$LC/reef-seed"
STUB_FAIL=1 python3 "$RF" apply --seed --row "$T/row.json" > /dev/null 2>&1
check "$([ -e "$LC/reef-seed" ] && echo kept || echo gone)" "kept" "a refused seed keeps the marker: the next sweep tries again"
STUB_FAIL=1 python3 "$RF" apply --seed --row "$T/row.json" > /dev/null 2>&1
check "$(grep -c '"seeded": false' "$LC/reef.jsonl")" "1" "…a second refusal for the same reason logs nothing new"
rm -f "$T/limits.json"; python3 -c "import json;json.dump({'wharf-runs/check-slots':{'host-a':2}},open('$T/limits.json','w'))"
cat > "$T/bin/regatta-norun" <<PY
#!/usr/bin/env python3
import os, subprocess, sys
a = sys.argv[1:]
if a[:3] == ["limit", "get", "wharf-runs/run-cap"]:
    sys.exit(1)
os.execv("$T/bin/regatta", ["$T/bin/regatta"] + a)
PY
chmod +x "$T/bin/regatta-norun"; : > "$T/calls"
REEF_TOOL_REGATTA="$T/bin/regatta-norun" python3 "$RF" apply --seed --row "$T/row.json" > /dev/null 2>&1
has "$(cat "$T/calls")" "limit set lighthouse/reef host-a:mode=on,run=1-3,check=1-2" "an unread run cap: the sampler row's cap stands in"
rm -f "$LC/reef-seed" "$LC/reef.jsonl"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':4},'wharf-runs/check-slots':{'host-a':2}},open('$T/limits.json','w'))"
: > "$LC/reef-seed"; mkrow 2.6 2.9 3.1
python3 - "$T/row.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["at"] -= 3600; json.dump(d, open(sys.argv[1], "w"))
PY
: > "$T/calls"; python3 "$RF" apply --seed --row "$T/row.json" > /dev/null 2>&1
hasnt "$(cat "$T/calls")" "lighthouse/reef" "a stale row: no seed from it"
check "$([ -e "$LC/reef-seed" ] && echo kept || echo gone)" "kept" "…and the marker kept for a fresh one"
mkrow 2.6 2.9 3.1; : > "$T/calls"
STUB_READBACK=1 python3 "$RF" apply --seed --row "$T/row.json" > /dev/null 2>&1
has "$(python3 "$RF" log)" "run-cap None → 4  baseline" "a seed written but read back otherwise (exit 3): its baseline recorded"
rm -f "$LC/reef-seed" "$LC/reef.jsonl"

echo "-- reef leaves the owner's own-cap alone; the machine total still binds"
rm -f "$LC/reef.jsonl"; : > "$T/calls"
line "host-a:mode=on,run=1-7,check=1-3"; mkrow 2.6 2.9 3.1
mkdir -p "$(cfg_own wharf-runs)"
printf 'host-a:4\n' > "$(cfg_own wharf-runs/own-cap)"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':4},'wharf-runs/check-slots':{'host-a':1}},open('$T/limits.json','w'))"
python3 "$RF" apply --row "$T/row.json" > "$T/out" 2>&1
has "$(cat "$T/calls")" "limit set wharf-runs/run-cap host-a:3" "a hot host lowers the machine cap below the configured own-cap"
check "$(cat "$REGATTA_CONFIG/wharf-runs/own-cap")" "host-a:4" "the own-cap stays at the owner's setting"
hasnt "$(cat "$T/calls")" "limit set wharf-runs/own-cap" "reef never raises own-cap"
rm -f "$(cfg_own wharf-runs/own-cap)"

echo "-- the ci sail: a host's CI runners by its whole load (reef-ci-runners)"
line "host-a:mode=on,run=1-4,check=1-2,ci=4-9"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=on,run=1-4,check=1-2,ci=4-9" "a line with a ci range, read back"
line "host-a:ci=4-9,mode=on,check=1-2,run=1-4"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=on,run=1-4,check=1-2,ci=4-9" "in any order, printed in reef's"
for bad in "host-a:mode=on,run=1-4,check=1-2,ci=0-4" "host-a:mode=on,run=1-4,check=1-2,ci=9-4" "host-a:mode=on,ci=4-9" \
           "host-a:mode=on,run=1-4,check=1-2,ci=4-9,ci=1-2" "host-a:mode=on,run=1-4,check=1-2,cis=4-9"; do
  line "$bad"; python3 "$RF" bounds >/dev/null 2>&1; check "$?" "2" "refused: $bad"
done
check "$(python3 "$T/trial.py" "$R" host-a "host-a:mode=on,run=1-3,check=1-2,ci=4-9" 2>&1)" "host True takes it" "limit's trial takes a ci range"
has "$(python3 "$T/trial.py" "$R" host-a "host-a:mode=on,run=1-3,check=1-2,ci=0-9" 2>&1)" "its reader refuses it" "limit refuses a ci floor of 0"
cat > "$T/ci.py" <<'PY'
import importlib.machinery, importlib.util, sys
spec = importlib.util.spec_from_loader("reef", importlib.machinery.SourceFileLoader("reef", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
NOW = 1_000_000
def arow(loads, fracs, lb=None, avail=60.0, rate=0.0):
    hist = [[NOW - 600 * (len(loads) - 1 - i), l, avail, rate] + ([f] if f is not None else []) for i, (l, f) in enumerate(zip(loads, fracs))]
    r = {"host": "host-a", "at": NOW, "history": hist, "mem": {"avail": avail, "rate": rate},
         "limits": {"load_max": 1.5, "avail": 15.0, "rate": 30.0}, "slots": {"busy": 1, "cap": 3}}
    if lb is not None:
        r["load_by"] = lb
    return r
CI_LB = {"runs": 1.0, "ci": 20.0, "system": 2.0}
RUN_LB = {"runs": 25.0, "ci": 5.0}
B = {"mode": "on", "run": (1, 4), "check": (1, 3), "ci": (4, 9)}
HOT_CI, HOT_RUNS = arow([2.5, 2.8, 3.0], [0.05] * 3, CI_LB), arow([2.5, 2.8, 3.0], [0.8] * 3, RUN_LB)
COLD = arow([0.2, 0.3, 0.2], [0.05] * 3, CI_LB)
cases = {
  "hot-ci": (HOT_CI, B, {"run": 3, "check": 2, "ci": 9}),
  "hot-ci-floor": (HOT_CI, B, {"run": 3, "check": 2, "ci": 4}),
  "hot-unsplit": (arow([2.5, 2.8, 3.0], [None] * 3), B, {"run": 3, "check": 1, "ci": 9}),
  "hot-runs": (HOT_RUNS, B, {"run": 3, "check": 2, "ci": 9}),
  "hot-runs-ci-more": (arow([2.5, 2.8, 3.0], [0.8] * 3, {"runs": 25.0, "ci": 30.0}), B, {"run": 3, "check": 2, "ci": 9}),
  "hot-mem": (arow([0.2, 0.3, 0.2], [0.05] * 3, CI_LB, avail=12.0), B, {"run": 3, "check": 1, "ci": 9}),
  "cold": (COLD, B, {"run": 3, "check": 3, "ci": 6}),
  "cold-ceiling": (COLD, B, {"run": 3, "check": 3, "ci": 9}),
  "middle": (arow([1.0, 1.1, 1.2], [0.05] * 3, CI_LB), B, {"run": 3, "check": 3, "ci": 6}),
  "few": (arow([3.0, 3.0], [0.05] * 2, CI_LB), B, {"run": 3, "check": 3, "ci": 9}),
  "over-ceiling": (COLD, B, {"run": 3, "check": 3, "ci": 11}),
  "under-floor": (HOT_CI, B, {"run": 3, "check": 2, "ci": 2}),
  "unread": (HOT_CI, B, {"run": 3, "check": 2, "ci": None}),
  "no-range": (HOT_CI, {"mode": "on", "run": (1, 4), "check": (1, 3)}, {"run": 3, "check": 2}),
  "off": (HOT_CI, {"mode": "off", "ci": (4, 9)}, {"ci": 9}),
  "cooldown": (HOT_CI, B, {"run": 3, "check": 2, "ci": 9}, NOW - 300),
  "held": (HOT_CI, B, {"run": 3, "check": 2, "ci": 9}, None, {"ci"}),
  "under-floor-none": (HOT_CI, B, {"run": 3, "check": 2, "ci": 2}, None, (), {"startable": 0, "failed": 2}),
  "keepalive-busy": (arow([1.0, 1.1, 1.2], [0.05] * 3, CI_LB), B, {"run": 3, "check": 3, "ci": 6}, None, (),
                     {"stale": ["r-9"], "busy": 6, "startable": 3}),
  "keepalive-idle": (arow([1.0, 1.1, 1.2], [0.05] * 3, CI_LB), B, {"run": 3, "check": 3, "ci": 6}, None, (),
                     {"stale": ["r-9"], "busy": 5, "startable": 3}),
}
c = cases[sys.argv[2]]
r, b, cur = c[:3]
last, held = (c[3] if len(c) > 3 else None), (c[4] if len(c) > 4 else ())
p = m.decide(r, b, cur, NOW, last, 0, held, 0)
p = m.decide_ci(p, r, b, cur, NOW, last, held, c[5] if len(c) > 5 else None)
print("%s %s | %s" % ((p.get("ci") or {}).get("state", "-"), ";".join("%s:%d>%d" % c[:3] for c in p["changes"]) or "-", p["note"]))
PY
ci() { python3 "$T/ci.py" "$RF" "$1"; }
has "$(ci hot-ci)" "hot ci:9>8" "hot by CI's load: one runner stops (the run cap is not the runs' to cut)"
has "$(ci hot-ci-floor)" "hot - | " "  at its floor: nothing changes"
has "$(ci hot-ci-floor)" "CI runners at their floor 4" "  …and it says so"
has "$(ci hot-unsplit)" "hot run:3>2" "hot with no split and no load_by: the run cap steps, as before (CI is not known to have made it)"
has "$(ci hot-runs)" "hot check:2>1" "hot by the runs' own load: check slots step first, as before"
has "$(ci hot-runs-ci-more)" "hot ci:9>8" "hot by both, CI's runners the larger part: a runner stops first"
has "$(ci hot-runs-ci-more)" "CI's runners made more of the load" "  …and the note says why"
has "$(ci hot-mem)" "hot ci:9>8" "hot by memory, CI's the larger part: a runner stops before the run cap"
has "$(ci cold)" "cold ci:6>7" "cold, the run cap with no demand: one more runner starts"
has "$(ci cold-ceiling)" "CI runners at their ceiling 9" "cold at the ceiling: holds"
has "$(ci middle)" "hold - | " "between the lines: holds"
has "$(ci few)" "hold -" "two samples: holds"
has "$(ci over-ceiling)" "ci:11>9" "above the ceiling: back inside at once"
has "$(ci under-floor)" "ci:2>4" "under the floor: back inside at once"
has "$(ci under-floor-none)" "under their floor 4: no unit left to start" "under the floor with no unit to start: a note, never a clamp tried each sweep"
hasnt "$(ci under-floor-none)" "ci:" "  …no ci change"
hasnt "$(ci keepalive-busy)" "ci:6>6" "a stale unit with every runner busy or unread: no keep-alive step"
has "$(ci keepalive-idle)" "ci:6>6" "a stale unit and an idle runner read: the keep-alive step"
has "$(ci unread)" "CI runners unread: the ci sail holds" "unread: holds, said"
has "$(ci no-range)" "- -" "no ci range: no ci judgement, nothing changes for it"
has "$(ci off)" "- -" "mode=off: nothing"
has "$(ci cooldown)" "- | held: the last change" "inside the cooldown: no step"
hasnt "$(ci cooldown)" "ci:" "  …no ci change either"
has "$(ci held)" "held by hand: the ci sail holds" "held by a hand set: holds"

echo "-- the ci sail's apply, through a stand-in ci-provider"
# the stand-in: `<repo> --runner fit --host <alias> [--up N]` alone, as the real one takes it; state in $T/ci.json
cat > "$T/bin/ci-provider" <<PY
#!/usr/bin/env python3
import json, os, sys
st = "$T/ci.json"
d = json.load(open(st)) if os.path.exists(st) else {"up": 9}
a = sys.argv[1:]
open("$T/cicalls", "a").write(" ".join(a) + " SID=%s\n" % os.environ.get("CLAUDE_CODE_SESSION_ID"))
if len(a) not in (5, 7) or a[1:4] != ["--runner", "fit", "--host"] or (len(a) == 7 and (a[5] != "--up" or not a[6].isdigit())):
    print("ci-provider: the stand-in takes REPO --runner fit --host ALIAS [--up N], not %s" % a, file=sys.stderr); sys.exit(2)
if len(a) == 7 and (os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("CLAUDECODE") or os.environ.get("CODEX_SESSION_ID")):
    print("ci-provider: --runner fit --up moves live runners: a session runs --dry-run", file=sys.stderr); sys.exit(2)
if os.environ.get("STUB_CI_UNREAD"):
    print(json.dumps({"up": None, "why": "ssh %s: exit 255" % a[4]})); sys.exit(3)
read = {"busy": 0, "startable": int(os.environ.get("STUB_CI_STARTABLE", "3")), "failed": 0,
        "stale": [x for x in os.environ.get("STUB_CI_STALE", "").split(",") if x]}
if len(a) == 7:
    want = int(a[6])
    open("$T/ciups", "a").write("%d\n" % want)
    if os.environ.get("STUB_CI_FAIL"):
        print(json.dumps({"why": "ssh %s: exit 255" % a[4]})); sys.exit(1)
    if os.environ.get("STUB_CI_NOANSWER"):   # some stopped, then no answer (fit's 200 s bound): no JSON, exit 1
        d["up"] = int(os.environ["STUB_CI_NOANSWER"]); json.dump(d, open(st, "w")); sys.exit(1)
    if os.environ.get("STUB_CI_PARTIAL"):
        d["up"] = int(os.environ["STUB_CI_PARTIAL"]); json.dump(d, open(st, "w"))
        print(json.dumps(dict(read, up=d["up"], want=want, why="partial"))); sys.exit(5)
    if os.environ.get("STUB_CI_BUSY") and want < d["up"]:
        print(json.dumps(dict(read, up=d["up"], want=want, why="now %d up, %d asked: busy" % (d["up"], want)))); sys.exit(5)
    d["up"] = want; json.dump(d, open(st, "w"))
print(json.dumps(dict(read, host=a[4], up=d["up"], why="ok")))
PY
chmod +x "$T/bin/ci-provider"; export REEF_TOOL_CI_PROVIDER="$T/bin/ci-provider" REEF_CI_REPO="$T/repo"
mkdir -p "$(cfg_own wharf)"; printf 'ci-here\n' > "$(cfg_own wharf/ci-runner-local)"
rm -f "$LC/reef.jsonl" "$T/ci.json"; : > "$T/calls"; : > "$T/cicalls"
printf '{"wharf-runs/run-cap": {"host-a": 3}, "wharf-runs/check-slots": {"host-a": 1}}' > "$T/limits.json"
line "host-a:mode=on,run=1-4,check=1-3"
mkrow_split 0.05 2.6 2.9 3.1
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1
check "$(cat "$T/cicalls")" "" "no ci range: ci-provider is never asked"
line "host-a:mode=on,run=1-4,check=1-3,ci=4-9"
out=$(CLAUDE_CODE_SESSION_ID=typed-sw CLAUDECODE=1 python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "0" "a hot host, CI's load, apply typed in a session (the stand-in refuses a session's --up, as fit does): exit 0"
has "$out" "now: run cap 3, check slots 1, CI runners up 9" "  its now line counts the runners"
has "$out" "change wharf/ci-runners 9 → 8 (whole load" "  one runner fewer, the whole load its reason"
has "$(cat "$T/cicalls")" "$T/repo --runner fit --host ci-here --up 8 SID=None" "  through ci-provider --runner fit --up, no session id"
hasnt "$(cat "$T/calls")" "limit set" "  and no limit is written"
has "$(python3 "$RF" log)" "wharf/ci-runners 9 → 8  done" "  the ledger records it done"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "held: the last change was 0 min ago" "a second turn inside the cooldown holds"
check "$(grep -c -- '--up' "$T/cicalls")" "1" "  and asks for no second move"
printf '{"up": 9}' > "$T/ci.json"
out=$(python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "held: wharf/ci-runners 9 set by hand (reef left 8)" "a runner started by hand: the owner's word, held"
rm -f "$LC/reef.jsonl"; printf '{"up": 9}' > "$T/ci.json"; : > "$T/cicalls"
STUB_CI_BUSY=1 python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1; check "$?" "0" "every runner busy (fit's 5): no failure"
has "$(python3 "$RF" log)" "wharf/ci-runners 9 → 8  kept, every runner busy" "  the ledger says it did not take, and why (never FAILED)"
out=$(python3 "$RF" plan --row "$T/row.json")
hasnt "$out" "held: the last change" "  no cooldown starts: a step that moved nothing never holds run and check"
has "$out" "wharf/ci-runners 9 → 8" "  the next turn asks again"
rm -f "$LC/reef.jsonl"
out=$(STUB_CI_UNREAD=1 python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "CI runners unread: the ci sail holds" "ci-provider unread: the sail holds"
has "$out" "ci: unread — ssh ci-here: exit 255" "  and says why"
rm -f "$(cfg_own wharf/ci-runner-local)"; : > "$T/cicalls"
out=$(python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "no wharf/ci-runner-local" "no runner login named: unread, said"
check "$(cat "$T/cicalls")" "" "  and ci-provider is not asked"
printf 'ci-here\n' > "$(cfg_own wharf/ci-runner-local)"
mkrow_split 0.05 0.2 0.3 0.2
printf '{"up": 5}' > "$T/ci.json"
printf '{"wharf-runs/run-cap": {"host-a": 4}, "wharf-runs/check-slots": {"host-a": 1}}' > "$T/limits.json"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "change wharf/ci-runners 5 → 6" "a cold host: one runner more"
line "host-a:mode=advise,run=1-4,check=1-3,ci=4-9"; rm -f "$LC/reef.jsonl"; : > "$T/cicalls"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "would change wharf/ci-runners 6 → 7" "advise: says it"
check "$(grep -c -- '--up' "$T/cicalls")" "0" "  and moves no runner"
line "host-a:mode=on,run=1-4,check=1-3,ci=4-9"
echo "-- the ci sail: a partial move, a restart over the ceiling, no unit to start, the keep-alive"
rm -f "$LC/reef.jsonl"; printf '{"up": 8}' > "$T/ci.json"; mkrow_split 0.05 2.6 2.9 3.1
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1   # 8 → 7, done: reef left 7
line "host-a:mode=on,run=1-4,check=1-3,ci=4-5"
python3 - "$LC/reef.jsonl" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
for r in rows: r["at"] -= 3600
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
STUB_CI_PARTIAL=6 python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1; check "$?" "0" "a clamp 7 → 5 that reaches 6 (a busy runner kept): exit 0"
has "$(python3 "$RF" log)" "wharf/ci-runners 7 → 6  baseline  reached by --runner fit (exit 5)" "  what it reached is recorded as reef's"
out=$(python3 "$RF" plan --row "$T/row.json" 2>&1)
hasnt "$out" "set by hand" "  the next turn never reads reef's own partial stop as a hand set"
has "$out" "change wharf/ci-runners 6 → 5 (outside its bounds 4-5)" "  and clamps on"
rm -f "$LC/reef.jsonl"; printf '{"up": 8}' > "$T/ci.json"; line "host-a:mode=on,run=1-4,check=1-3,ci=4-9"
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1   # 8 → 7, done: reef left 7
line "host-a:mode=on,run=1-4,check=1-3,ci=4-5"
python3 - "$LC/reef.jsonl" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
for r in rows: r["at"] -= 3600
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
STUB_CI_NOANSWER=6 python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1; check "$?" "3" "a clamp 7 → 5 whose fit answered no JSON after one stop: exit 3"
has "$(python3 "$RF" log)" "wharf/ci-runners 7 → 6  baseline  reached by --runner fit (exit 1)" "  the count read again is recorded as reef's"
out=$(python3 "$RF" plan --row "$T/row.json" 2>&1)
hasnt "$out" "set by hand" "  the next turn never reads that stop as a hand set"
has "$out" "change wharf/ci-runners 6 → 5 (outside its bounds 4-5)" "  and clamps on"
rm -f "$LC/reef.jsonl"; printf '{"up": 6}' > "$T/ci.json"; line "host-a:mode=on,run=1-4,check=1-3,ci=4-6"
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1   # 6 → 5: reef left 5
python3 - "$LC/reef.jsonl" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
for r in rows: r["at"] -= 3600
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
printf '{"up": 9}' > "$T/ci.json"   # the host restarted: every enabled unit up
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "change wharf/ci-runners 9 → 6 (outside its bounds 4-6)" "a restart over the ceiling: clamped, never held as a hand set"
hasnt "$out" "was set by hand outside its bounds" "  never held for good"
rm -f "$LC/reef.jsonl"; printf '{"up": 6}' > "$T/ci.json"; mkrow_split 0.05 2.6 2.9 3.1   # hot from CI: ci steps
printf '{"wharf-runs/run-cap": {"host-a": 4}, "wharf-runs/check-slots": {"host-a": 2}}' > "$T/limits.json"
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1   # 6 → 5: reef left 5
[ -f "$LC/reef.jsonl" ] || { echo "  FAIL setup: the 6 → 5 apply wrote no ledger"; fails=$((fails + 1)); }
python3 - "$LC/reef.jsonl" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
for r in rows: r["at"] -= 3600
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
printf '{"up": 9}' > "$T/ci.json"; mkrow_split 0.9 2.6 2.9 3.1   # over the ceiling, hot from the runs: check steps
out=$(python3 "$RF" plan --row "$T/row.json" 2>&1)
hasnt "$out" "set by hand" "over the ceiling in a turn run or check steps: never held as a hand set"
has "$out" "change wharf-runs/check-slots 2 → 1" "  and the check step stands"
rm -f "$LC/reef.jsonl"; printf '{"up": 6}' > "$T/ci.json"; mkrow_split 0.05 0.2 0.3 0.2; line "host-a:mode=on,run=1-4,check=1-3,ci=4-9"
printf '{"wharf-runs/run-cap": {"host-a": 4}, "wharf-runs/check-slots": {"host-a": 1}}' > "$T/limits.json"
out=$(STUB_CI_STARTABLE=0 python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "no unit left to start" "cold with no unit left to start: holds, said (never a retry each cooldown)"
hasnt "$out" "change wharf/ci-runners" "  no step"
: > "$T/ciups"
out=$(STUB_CI_STALE=r-9 python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "change wharf/ci-runners 6 → 7" "cold with a stale unit: the growth step stands"
mkrow_split 0.05 1.0 1.1 1.2; rm -f "$LC/reef.jsonl"
out=$(STUB_CI_STALE=r-9 python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "change wharf/ci-runners 7 → 7 (keep-alive: r-9 down past 7 days)" "a hold with a stale unit: a same-count keep-alive step"
check "$(tail -1 "$T/ciups")" "7" "  fit is asked --up 7 (it swaps the stale unit in)"
echo "-- the ci sail gives first; with no runner free, the step it took is made"
cat > "$T/both.py" <<'PY'
import json, sys, time
now = int(time.time())
hist = [[now - 600 * (2 - i), l, 60.0, 0.0, 0.6] for i, l in enumerate([2.6, 2.9, 3.1])]
json.dump({"host": "host-a", "at": now, "history": hist, "mem": {"avail": 60.0, "rate": 0.0},
           "load_by": {"runs": 10.0, "ci": 14.0}, "limits": {"load_max": 1.5, "avail": 15.0, "rate": 30.0, "cap": 3},
           "slots": {"busy": 3, "cap": 3}}, open(sys.argv[1], "w"))
PY
python3 "$T/both.py" "$T/row.json"; rm -f "$LC/reef.jsonl"; : > "$T/calls"; printf '{"up": 9}' > "$T/ci.json"
printf '{"wharf-runs/run-cap": {"host-a": 3}, "wharf-runs/check-slots": {"host-a": 2}}' > "$T/limits.json"
line "host-a:mode=on,run=1-4,check=1-3,ci=4-9"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "change wharf/ci-runners 9 → 8" "hot by both, CI the larger part: a runner stops first"
hasnt "$(cat "$T/calls")" "limit set" "  and the check slots stay"
rm -f "$LC/reef.jsonl"; : > "$T/calls"; printf '{"up": 9}' > "$T/ci.json"
out=$(STUB_CI_BUSY=1 python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "0" "every runner busy through fit's wait: exit 0"
has "$out" "no CI runner came free" "  the step CI took is made instead, said"
has "$(cat "$T/calls")" "limit set wharf-runs/check-slots host-a:1" "  check slots 2 → 1 written"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]; c=[x for x in r if x.get("key")=="wharf/ci-runners" and "fit" in x]; print(c[-1]["fit"], c[-1]["tried"])' "$LC/reef.jsonl")" "5 False" "  fit's exit 5 is no tried change (the host's cooldown is the check-slot step's alone)"
has "$(python3 "$RF" log 2>&1)" "kept, every runner busy" "  reef log names it, never FAILED"
rm -f "$LC/reef.jsonl"; : > "$T/calls"; printf '{"up": 9}' > "$T/ci.json"
printf '{"wharf-runs/run-cap": {"host-a": 3}, "wharf-runs/check-slots": {"host-a": 2}}' > "$T/limits.json"
out=$(STUB_CI_FAIL=1 python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$(cat "$T/calls")" "limit set wharf-runs/check-slots host-a:1" "a ci stop that failed over ssh: the step CI took is made instead"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]; c=[x for x in r if x.get("key")=="wharf/ci-runners" and "fit" in x]; print(c[-1]["fit"], c[-1]["tried"])' "$LC/reef.jsonl")" "1 False" "  and the failed ci move is no tried change (a clamp failing each sweep never holds run and check)"
rm -f "$LC/reef.jsonl"; : > "$T/calls"; printf '{"up": 9}' > "$T/ci.json"
rm -f "$LC/reef.jsonl" "$T/ci.json" "$(cfg_own wharf/ci-runner-local)"
unset REEF_TOOL_CI_PROVIDER REEF_CI_REPO

echo "-- the sweep's hand-off (hosts reef_soon)"
cat > "$T/soon.py" <<'PY'
import importlib.machinery, importlib.util, json, sys, time
spec = importlib.util.spec_from_loader("hosts", importlib.machinery.SourceFileLoader("hosts", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
row = json.load(open(sys.argv[2]))
p = m.reef_soon(row)
if p is None:
    print("not started"); sys.exit()
p.wait(60)
print("started", p.returncode)
PY
mkrow 2.6 2.9 3.1
rm -f "$(cfg_own lighthouse/reef)" "$LC/reef.out" "$LC/reef.jsonl"
check "$(python3 "$T/soon.py" "$C/bin/hosts" "$T/row.json")" "not started" "no lighthouse/reef line: reef is not started"
line "host-b:mode=on,run=1-4,check=1-3"
check "$(python3 "$T/soon.py" "$C/bin/hosts" "$T/row.json")" "not started" "only another host's line: not started"
line "host-a:mode=advise"
check "$(python3 "$T/soon.py" "$C/bin/hosts" "$T/row.json")" "started 0" "this host's line: reef apply runs on the row"
has "$(cat "$LC/reef.out")" "reef host-a: hot" "its words land in reef.out"
check "$(python3 -c "import json;print(json.load(open('$LC/hosts-row.json'))['host'])")" "host-a" "the row it was handed is the sampler's"
rm -f "$(cfg_own lighthouse/reef)" "$(cfg_own wharf-runs/node/reef-seed-asked)"; : > "$LC/reef-seed"; : > "$LC/reef.out"
check "$(python3 "$T/soon.py" "$C/bin/hosts" "$T/row.json")" "not started" "a stray marker, no node's record: not started"
mkdir -p "$(cfg_own wharf-runs/node)"; : > "$(cfg_own wharf-runs/node/reef-seed-asked)"
check "$(python3 "$T/soon.py" "$C/bin/hosts" "$T/row.json")" "started 0" "no line but a node's seed asked for: started"
has "$(cat "$LC/reef.out")" "reef host-a: set lighthouse/reef" "…and it seeds (apply --seed)"

echo
[ "$fails" -eq 0 ] && echo "reef: all passed" || { echo "reef: $fails failed"; exit 1; }
