#!/usr/bin/env bash
# lighthouse's bin/reef: the bounds it reads (and `regatta limit`'s trial read of them), the rule that moves a host's
# run cap by its load, `apply` through a stand-in `regatta limit` that checks its arguments as the real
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
line "host-a:mode=on,run=1-4"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=on,run=1-4" "a host's line, read back in its words"
line "host-a:run=2-3"
check "$(python3 "$RF" bounds 2>/dev/null)" "run=2-3" "no mode said: none printed (advise)"
line "*:mode=advise,run=1-3"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=advise,run=1-3" "the *: line serves a host without one"
line "host-a:mode=off" "*:mode=on,run=1-3"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=off" "the host's own line before *:"
# a check= range is a spent word (the check slots are gone): passed over, whatever it says
line "host-a:mode=on,run=1-4,check=1-2"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=on,run=1-4" "a line that still says check=: read without it, silently"
line "host-a:check=9-1, run=2-3"
check "$(python3 "$RF" bounds 2>/dev/null)" "run=2-3" "…its range never judged"
for bad in "host-a:mode=on" "host-a:mode=on,check=1-3" "host-a:check=1-2" "host-a:run=3-1" "host-a:run=0-2" "host-a:run=1-40" "host-a:mode=onn" \
           "host-a:mode=on,run=1-4,load=all" "host-a:mode=on,load=whole" "host-a:run=1-2,load=own,load=pool" \
           "host-a:runs=1-2" "host-a:run=1-2,run=1-3" "host-a:" "host-a:run=1" "host-a:mode"; do
  line "$bad"; python3 "$RF" bounds >/dev/null 2>&1; check "$?" "2" "refused: $bad"
done
for w in own pool whole; do
  line "host-a:load=$w,mode=on,run=1-4"
  check "$(python3 "$RF" bounds 2>/dev/null)" "mode=on,run=1-4,load=$w" "load=$w: read back"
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
check "$(python3 "$T/trial.py" "$R" host-a "host-a:mode=on,run=1-3" 2>&1)" "host True takes it" "limit takes a good line"
check "$(python3 "$T/trial.py" "$R" host-a "host-a:run=1-3,mode=on" 2>&1)" "host True takes it" "limit takes it in another order"
check "$(python3 "$T/trial.py" "$R" '*' "*:mode=advise" 2>&1)" "host True takes it" "limit's reader takes a *: line (the base file's; set takes <host>: or --all)"
check "$(python3 "$T/trial.py" "$R" host-a "host-a:mode=on,run=1-3,load=whole" 2>&1)" "host True takes it" "limit takes a line with a load word"
has "$(python3 "$T/trial.py" "$R" host-a "host-a:mode=on" 2>&1)" "its reader refuses it" "limit refuses mode=on without ranges"
has "$(python3 "$T/trial.py" "$R" host-a "host-a:run=5-2" 2>&1)" "its reader refuses it" "limit refuses a floor over its ceiling"
has "$(python3 "$T/trial.py" "$R" host-a "host-a:mode=on,run=1-3,check=1-2" 2>&1)" "its reader reads mode=on,run=1-3, not mode=on,run=1-3,check=1-2" \
  "limit takes no new line that says check= (its reader leaves it out)"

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
def prow(loads, runs, pool, **kw):
    """arow with the slot share's part beside the runs' (hosts' sixth number)."""
    r = arow(loads, [runs] * len(loads), **kw)
    r["history"] = [p + [pool] for p in r["history"]]
    return r
def word(w):
    return dict(ON, load=w)
# the node of 2026-12-26: an ended run's shells under the owner's login, its runs nearly idle
SHELLS = {"runs": 0.1, "ci": 0.0, "logins": 1.2, "mine": 6.5, "system": 0.0}
CI_LB = {"runs": 0.9, "ci": 7.0, "logins": 0.6, "mine": 0.2, "system": 0.5}
RUN_LB = {"runs": 7.5, "ci": 0.0, "logins": 0.4, "mine": 0.3, "system": 0.5}
ON = {"mode": "on", "run": (1, 4)}
def show(p):
    return "%s %s %s | %s" % (p["state"], ";".join("%s:%d>%d" % c[:3] for c in p["changes"]) or "-", p["note"] or "", p["why"])
cases = {
  "node-owner": (prow([5.7, 5.8, 5.9], 0.02, 0.17, load_by=SHELLS), word("whole"), {"run": 3}, None),
  "node-gpt": (prow([5.7, 5.8, 5.9], 0.0, 0.9), ON, {"run": 3}, None),
  "node-agy": (prow([5.7, 5.8, 5.9], 0.05, 0.9), word("own"), {"run": 3}, None),
  "at-max-own": (prow([1.4, 1.5, 1.5], 0.2, 0.6, busy=3), ON, {"run": 3}, None),
  "at-max-whole": (prow([1.4, 1.5, 1.5], 0.2, 0.6, busy=3), word("whole"), {"run": 3}, None),
  "whole-cold": (prow([0.4, 0.5, 0.5], 0.2, 0.6, busy=3), word("whole"), {"run": 3}, None),
  "pool-hot": (prow([2.4, 2.5, 2.6], 0.1, 0.8), word("pool"), {"run": 3}, None),
  "pool-ci": (prow([2.4, 2.5, 2.6], 0.1, 0.3, load_by=CI_LB), word("pool"), {"run": 3}, None),
  "pool-cold": (prow([1.2, 1.3, 1.3], 0.1, 0.3, busy=3), word("pool"), {"run": 3}, None),
  "pool-old-points": (arow([2.4, 2.5, 2.6], [0.1] * 3), word("pool"), {"run": 3}, None),
  "pool-unread": (prow([2.4, 2.5, 2.6], 0.1, None), word("pool"), {"run": 3}, None),
  "mac": (prow([2.4, 2.5, 2.6], 0.1, 0.9), ON, {"run": 3}, None),
  "hot-run": (row([2.5, 2.8, 3.0]), ON, {"run": 3}, None),
  "hot-floor": (row([2.5, 2.8, 3.0]), ON, {"run": 1}, None),
  "hot-mem": (row([0.2, 0.3, 0.2], avail=12.0), ON, {"run": 3}, None),
  "hot-swap": (row([0.2, 0.3, 0.2], rate=20.0), ON, {"run": 3}, None),
  "two-spike": (row([0.4, 3.9]), ON, {"run": 3}, None),
  "since-change": (row([2.5, 2.8, 3.0]), ON, {"run": 3}, NOW - 1150),
  "one-spike": (row([0.4, 3.9, 0.5]), ON, {"run": 3}, None),
  "cold-run": (row([0.1, 0.2, 0.1], busy=3), ON, {"run": 3}, None),
  "cold-run-refused": (dict(row([0.1, 0.2, 0.1], busy=3), headroom={"room": False, "reason": "no room"}), ON, {"run": 3}, None),
  "cold-idle": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3}, None),
  "cold-ceiling": (row([0.1, 0.2, 0.1], busy=4, cap=4), ON, {"run": 4}, None),
  "cold-swapping-before": (dict(row([0.1, 0.2, 0.1], busy=3), history=[[NOW - 1200, 0.1, 60, 5.0], [NOW - 600, 0.2, 60, 0], [NOW, 0.1, 60, 0]]), ON, {"run": 3}, None),
  "middle": (row([1.0, 1.1, 1.2]), ON, {"run": 3}, None),
  "baseline": (row([0.8, 0.85, 0.8], busy=3), ON, {"run": 3}, None),
  "baseline-spike": (row([0.5, 1.6, 0.5], busy=3), ON, {"run": 3}, None),
  "rising-newest": (row([0.3, 0.4, 1.5], busy=3), ON, {"run": 3}, None),
  "rising-four": (row([0.3, 0.3, 0.4, 1.5], busy=3), ON, {"run": 3}, None),
  "half-high": (row([0.3, 1.45, 1.5, 0.3], busy=3), ON, {"run": 3}, None),
  "edge-under": (row([0.89, 0.89, 0.89], busy=3), ON, {"run": 3}, None),
  "edge-at": (row([0.9, 0.9, 0.9], busy=3), ON, {"run": 3}, None),
  "one-high-old": (row([1.1, 0.5, 0.5], busy=3), ON, {"run": 3}, None),
  "burst-near-max": (row([0.2, 1.45, 0.2], busy=3), ON, {"run": 3}, None),
  "mem-band": (row([0.2, 0.2, 0.2], avail=25.0, busy=3), ON, {"run": 3}, None),
  "cold-held-run": (row([0.1, 0.2, 0.1], busy=3), {"mode": "on", "run": (2, 4)}, {"run": 1}, None, {"run"}),
  "few": (row([3.0]), ON, {"run": 3}, None),
  "old-points": (dict(row([3.0, 3.0, 3.0]), history=[[NOW - 9000, 3.0, 60, 0], [NOW - 8000, 3.0, 60, 0], [NOW, 3.0, 60, 0]]), ON, {"run": 3}, None),
  "cooldown": (row([2.5, 2.8, 3.0]), ON, {"run": 3}, NOW - 300),
  "cooled": (row([2.5, 2.8, 3.0]), ON, {"run": 3}, NOW - 1500),
  "over-ceiling": (row([0.1, 0.1]), ON, {"run": 6}, NOW - 60),
  "under-floor": (row([2.5, 2.8]), {"mode": "on", "run": (2, 4)}, {"run": 1}, None),
  "off": (row([2.5, 2.8, 3.0]), {"mode": "off"}, {"run": 3}, None),
  "advise-no-bounds-hot": (row([2.5, 2.8, 3.0]), {"mode": "advise"}, {"run": 3}, None),
  "advise-no-bounds-cold": (row([0.1, 0.1, 0.1], busy=3), {"mode": "advise"}, {"run": 3}, None),
  "unread-run": (row([2.5, 2.8, 3.0]), ON, {"run": None}, None),
  "cold-unread-run": (row([0.1, 0.2, 0.1], busy=3), ON, {"run": None}, None, (), 5),
  "hot-held-run": (row([2.5, 2.8, 3.0]), ON, {"run": 6}, None, {"run"}),
  # a run cap of 0, the owner's pause: no rule moves it (zero-limits-split S3)
  "zero-hot": (row([2.5, 2.8, 3.0], busy=1, cap=0), ON, {"run": 0}, None),
  "zero-cold": (row([0.1, 0.2, 0.1], busy=1, cap=0), ON, {"run": 0}, None, (), 5),
  "zero-bounds": (row([1.0, 1.1, 1.2], cap=0), {"mode": "on", "run": (2, 4)}, {"run": 0}, None),
  "zero-advise": (row([0.1, 0.2, 0.1], cap=0), {"mode": "advise"}, {"run": 0}, None),
  # run demand: the busy slots plus what this host could claim now (dispatch-queue claimable)
  "cold-queued": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3}, None, (), 2),
  "cold-queued-short": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3}, None, (), 1),
  "cold-queued-none": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3}, None, (), 0),
  "cold-idle-empty": (row([0.1, 0.2, 0.1], busy=0), ON, {"run": 3}, None, (), 0),
  "cold-queue-unread": (row([0.1, 0.2, 0.1], busy=1), ON, {"run": 3}, None, (), None),
  "cold-busy-unread": (dict(row([0.1, 0.2, 0.1]), slots={"cap": 3}), ON, {"run": 3}, None, (), 3),
  "hot-queued": (row([2.5, 2.8, 3.0], busy=1), ON, {"run": 3}, None, (), 5),
  # the load attributed (reef-blame-fix): the runs' part of the CPU on each point, load_by on the newest row
  "hot-ci": (arow([2.5, 2.8, 3.0], [0.1, 0.1, 0.1], CI_LB), ON, {"run": 3}, None),
  "hot-runs": (arow([2.5, 2.8, 3.0], [0.8, 0.85, 0.8], RUN_LB), ON, {"run": 3}, None),
  "hot-ci-mem": (arow([2.5, 2.8, 3.0], [0.1, 0.1, 0.1], CI_LB, avail=12.0), ON, {"run": 3}, None),
  "hot-ci-unsplit": (arow([2.5, 2.8, 3.0], [0.1, None, 0.1], CI_LB), ON, {"run": 3}, None),
  "hot-ci-old-points": (row([2.5, 2.8, 3.0]), ON, {"run": 3}, None),
  "shared-mac": (arow([1.36, 1.2, 1.64, 1.36], [0.05, 0.04, 0.06, 0.05], CI_LB, busy=1, cap=1), ON, {"run": 1}, None, (), 2),
  "shared-peak": (arow([3.56, 2.64, 2.89], [0.04, 0.05, 0.05], CI_LB, busy=1, cap=1), ON, {"run": 1}, None, (), 2),
  "cold-share-rising": (arow([1.2, 1.3, 1.4], [0.1, 0.1, 0.7], CI_LB, busy=3), ON, {"run": 3}, None),
  "split-newest-unsplit": (arow([0.5, 0.5, 0.5, 3.0], [0.1, 0.1, 0.1, None], CI_LB, busy=3), ON, {"run": 3}, None),
  "split-newest-over": (arow([1.0, 1.45, 3.5], [0.05, 0.05, 0.05], CI_LB, busy=3), ON, {"run": 3}, None),
  "middle-runs": (arow([1.2, 1.3, 1.4], [0.9, 0.9, 0.9], RUN_LB, busy=3), ON, {"run": 3}, None),
}
for name in sys.argv[2:]:
    c = cases[name]
    r, b, cur, last = c[:4]
    held = c[4] if len(c) > 4 else ()
    if len(c) > 5:
        print(show(m.decide(r, b, cur, NOW, last, held, c[5])))
    else:
        print(show(m.decide(r, b, cur, NOW, last, held)))
PY
rule() { python3 "$T/rule.py" "$RF" "$1"; }
has "$(rule hot-run)" "hot run:3>2" "hot: a run slot given back"
has "$(rule hot-floor)" "hot - hot at the floor: nothing left to give back here" "hot at the floor: said, nothing changed"
has "$(rule hot-mem)" "hot run:3>2" "hot by free memory under 1.2× headroom's avail"
has "$(rule hot-swap)" "hot run:3>2" "hot by swapping over half headroom's rate"
has "$(rule one-spike)" "hold -" "one spike in three samples: the median holds"
has "$(rule two-spike)" "2 sample(s)" "two samples, one a spike: no median of two, holds"
has "$(rule since-change)" "2 sample(s) in the last 35 min since the last change" "past the cooldown, only the samples since the change count"
has "$(rule cold-run)" "cold run:3>4 room, and 3 of 3 run slots busy: run cap 3 → 4" "cold, every run slot busy: a run slot"
has "$(rule cold-idle)" "cold - room, and 1 of 3 run slots busy: no need to grow" "cold with slots free: the cap holds"
has "$(rule cold-ceiling)" "cold - room, at the ceiling" "cold at the ceiling: holds"
check "$(rule cold-run-refused | cut -d'|' -f1)" "cold - headroom refuses work here: the run cap holds " "cold only because headroom refuses its work: the run cap holds"
has "$(rule cold-swapping-before)" "hold -" "swapping inside the window: no growth"
has "$(rule middle)" "hold -" "between the bands: holds"
has "$(rule baseline)" "cold run:3>4" "a steady baseline under 0.6× load-max (an editor's load): cold, a slot back"
has "$(rule baseline-spike)" "hold -" "one sample past load-max in the window: holds"
has "$(rule rising-newest)" "newest sample 1.50" "a rising load (newest at load-max): holds, saying so"
has "$(rule rising-four)" "hold -" "a rising load over four samples: holds"
has "$(rule half-high)" "2 samples at or over" "half the window at load-max: holds"
has "$(rule edge-under)" "cold run:3>4" "a steady 0.89 per core (under 0.6× 1.5): cold"
has "$(rule edge-at)" "not under 0.90" "a steady 0.90 per core: holds"
has "$(rule one-high-old)" "cold run:3>4" "one old sample over 0.6× load-max, under 0.8×, the rest low: cold"
has "$(rule burst-near-max)" "over 1.20 (0.8× load-max)" "a burst at 97% of load-max in the window: holds"
has "$(rule mem-band)" "25 % free, cold needs over 30 %" "low load, memory between hot's and cold's lines: holds, naming memory"
has "$(rule cold-held-run)" "cold - wharf-runs/run-cap held by hand: holds" "cold, the run cap held by hand: says so"
has "$(rule few)" "1 sample(s)" "one sample: holds, says why"
has "$(rule old-points)" "1 sample(s)" "samples older than the window do not count"
has "$(rule cooldown)" "held: the last change was 5 min ago" "a change 5 min ago: held"
has "$(rule cooled)" "hot run:3>2" "a change 25 min ago: free again"
has "$(rule over-ceiling)" "run:6>4" "a cap over the ceiling comes back inside, cooldown or not"
has "$(rule under-floor)" "run:1>2" "a cap under the floor comes back inside"
has "$(rule off)" "off (lighthouse/reef)" "mode=off: nothing"
has "$(rule advise-no-bounds-hot)" "hot run:3>2" "advise with no bounds still says what a hot host gives back"
has "$(rule advise-no-bounds-cold)" "no bounds to grow into" "advise with no bounds never grows"
has "$(rule unread-run)" "hot - hot; wharf-runs/run-cap unread: holds" "hot, the run cap unread: nothing changed"
has "$(rule cold-unread-run)" "cold - wharf-runs/run-cap unread: holds" "cold, the run cap unread: never grown blind"
has "$(rule hot-held-run)" "hot - hot; wharf-runs/run-cap held by hand: holds" "hot, the run cap held outside its bounds: never moved"
for z in "hot hot" "cold cold" "bounds hold" "advise cold"; do
  has "$(rule "zero-${z% *}")" "${z#* } - wharf-runs/run-cap is 0; reef holds it" "a run cap of 0 (${z% *}): held, the key named"
done
has "$(rule cold-queued)" "cold run:3>4" "cold, one run slot busy, two claimable entries queued: the run cap grows"
has "$(rule cold-queued)" "1 of 3 run slots busy, 2 more queued for here: run cap 3 → 4" "  its note names what waits"
has "$(rule cold-queued-short)" "cold - room, and 1 of 3 run slots busy, 1 more queued for here: no need to grow" "cold, demand under the cap: holds, naming what waits"
has "$(rule cold-queued-none)" "cold - room, and 1 of 3 run slots busy: no need to grow" "cold, one slot busy and nothing claimable (a need the host lacks, the floor: claimable's 0): holds"
has "$(rule cold-idle-empty)" "cold - room, and 0 of 3 run slots busy: no need to grow" "an idle cold host with nothing claimable: holds"
has "$(rule cold-queue-unread)" "cold - room, and 1 of 3 run slots busy, the queue unread: no need to grow" "a queue reader that fails counts no demand"
has "$(rule cold-busy-unread)" "cold run:3>4" "busy unread (counted as none), three claimable: the queue alone fills the cap"
has "$(rule hot-queued)" "hot run:3>2" "hot with work queued: unchanged, a run slot given back"
echo "-- the load attributed: a hot step only for the runs' own share"
has "$(rule hot-ci)" "hold - " "hot, the load CI's (its runs' share 0.28): the run cap holds"
has "$(rule hot-ci)" "its runs' share only 0.28: not its runs' load" "  its line names the runs' share"
has "$(rule hot-ci)" "made by CI's runners 7.0 cores, this login's runs and checks 0.9 cores, other logins (a builder's runs) 0.6 cores, the system (Spotlight, the OS) 0.5 cores" "  and what made the load, biggest first"
has "$(rule hot-runs)" "hot run:3>2" "hot, the load its runs' (share 2.38): the run cap steps down as before"
has "$(rule hot-runs)" "its runs' share 2.38 over it on its own; made by this login's runs and checks 7.5 cores" "  its change line names the share and the source"
has "$(rule hot-ci-mem)" "hot run:3>2" "hot by memory, the load CI's: memory is judged whole, a run slot given back"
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

echo "-- the load a line names (node-autoscale S2): three rows of one node over load-max"
has "$(rule node-owner)" "hot run:3>2" "the owner row on load=whole: the machine's total steps down for shells an ended run left"
has "$(rule node-owner)" "load 5.80 per core (median of 3) over load-max 1.50; made by this login's other work 6.5 cores" "  its line names the load and what made it"
has "$(rule node-gpt)" "hold - " "a builder row with no word: its own runs' share, so it holds"
has "$(rule node-agy)" "its runs' share only 0.29: not its runs' load" "a builder row on load=own: the same"
has "$(rule mac)" "its runs' share only 0.25: not its runs' load" "a Mac's line with no word: judged as before, whatever its slot share runs"
has "$(rule at-max-own)" "cold run:3>4" "a machine at load-max, its runs' share small: the runs' rule grows the cap…"
has "$(rule at-max-whole)" "hold - " "…and load=whole does not"
has "$(rule whole-cold)" "cold run:3>4" "load=whole on a cold machine: grows"
has "$(rule pool-hot)" "hot run:3>2" "load=pool: the slot share's part over load-max steps the cap down"
has "$(rule pool-hot)" "the slot share's share 2.00 over it on its own" "  its line says whose"
has "$(rule pool-ci)" "the slot share's share only 0.75: not the slot share's load; made by CI's runners" "load=pool, the load CI's: holds"
has "$(rule pool-cold)" "cold run:3>4" "load=pool, its part cold beside CI's: grows"
has "$(rule pool-old-points)" "hot run:3>2" "load=pool on an older sampler's points: the whole load"
has "$(rule pool-unread)" "hot run:3>2" "…and where the share did not read"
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
keys = ("wharf-runs/run-cap",)   # the one limit reef moves: any other key is refused
if a[:2] == ["limit", "get"] and len(a) == 5 and a[2] in keys and a[3] == "--on":
    if os.path.exists("$T/late") and "get" in open("$T/late").read():   # the owner pauses after reef's first read
        os.remove("$T/late"); d.setdefault(a[2], {})[a[4]] = 0; json.dump(d, open(st, "w"))
    elif os.path.exists("$T/late"):
        open("$T/late", "w").write("get")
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
printf '{"wharf-runs/run-cap": {"host-a": 3}}' > "$T/limits.json"
line "host-a:mode=on,run=1-4"
mkrow 2.6 2.9 3.1
out=$(CLAUDE_CODE_SESSION_ID=typed-sw CODEX_SESSION_ID=cx-1 python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "0" "apply: exit 0"
has "$out" "change wharf-runs/run-cap 3 → 2" "apply says the change"
check "$(cat "$T/sids")" "None None" "a sweep typed in a session: reef's write carries no session id (limit would judge it another writer)"
has "$(cat "$T/calls")" "limit set wharf-runs/run-cap host-a:2 LIMIT_HOST=host-a" "apply writes through regatta limit set, naming its host"
check "$(python3 -c "import json;print(json.load(open('$T/limits.json'))['wharf-runs/run-cap']['host-a'])")" "2" "the stand-in holds 2"
has "$(cat "$T/whys")" "reef: load" "apply's set carries --why, reef's reason (limit set refuses one without)"
has "$(python3 "$RF" log)" "run-cap 3 → 2  done" "the ledger records it done"
: > "$T/calls"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "held: the last change was 0 min ago" "a second turn inside the cooldown holds"
hasnt "$(cat "$T/calls")" "limit set" "and writes nothing"
rm -f "$LC/reef.jsonl"; : > "$T/calls"
STUB_FAIL=1 python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1; check "$?" "3" "a refused write: exit 3"
has "$(python3 "$RF" log)" "FAILED" "and the ledger says FAILED"
has "$(python3 "$RF" plan --row "$T/row.json")" "held:" "a failed write starts the cooldown too (never a write every sweep)"
rm -f "$LC/reef.jsonl"; : > "$T/calls"
line "host-a:mode=advise,run=1-4"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "would change wharf-runs/run-cap 2 → 1" "advise: says what it would do"
hasnt "$(cat "$T/calls")" "limit set" "advise: writes nothing"
has "$(python3 "$RF" log)" "advised" "advise: the ledger says advised"
line "host-a:mode=on,run=1-4"; : > "$T/calls"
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
printf '{"wharf-runs/run-cap": {"host-a": 3}}' > "$T/limits.json"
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
line "host-a:mode=on,run=1-4"; mkrow 2.6 2.9 3.1
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1
python3 - "$LC/reef.jsonl" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
for r in rows: r["at"] -= 3600
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
python3 -c "import json;d=json.load(open('$T/limits.json'));d['wharf-runs/run-cap']['host-a']=3;json.dump(d,open('$T/limits.json','w'))"
: > "$T/calls"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "held: wharf-runs/run-cap 3 set by hand (reef left 2)" "a value reef never left there: held as the owner's word"
hasnt "$(cat "$T/calls")" "limit set" "and nothing written over it"
has "$(python3 "$RF" log)" "seen" "the ledger records what it saw"
has "$(python3 "$RF" plan --row "$T/row.json")" "held: the last change was 0 min ago" "the next turn holds a cooldown from the sighting"
line "host-a:mode=off"; : > "$T/calls"
check "$(python3 "$RF" apply --row "$T/row.json" 2>&1)" "" "mode=off: apply says nothing"
check "$(cat "$T/calls")" "" "and reads no limit"
line "host-a:mode=on,run=1-4"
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

echo "-- a run cap of 0, the owner's pause: never written over (zero-limits-split S3)"
cap() { printf '{"wharf-runs/run-cap": {"host-a": %s}}' "$1" > "$T/limits.json"; }
capnow() { python3 -c "import json;print(json.load(open('$T/limits.json'))['wharf-runs/run-cap']['host-a'])"; }
aged() { python3 - "$LC/reef.jsonl" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
for r in rows: r["at"] -= 7200
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
}
mkdir -p "$(cfg_own wharf-runs)"; echo "host-a:0" > "$(cfg_own wharf-runs/run-cap)"
line "host-a:mode=on,run=2-4"
for loads in "2.6 2.9 3.1" "0.1 0.2 0.1" "1.0 1.1 1.2"; do
  read -r l1 l2 l3 <<< "$loads"
  rm -f "$LC/reef.jsonl"; cap 0; : > "$T/calls"; mkrow "$l1" "$l2" "$l3"
  out=$(STUB_QUEUED=5 python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "0" "paused, load $loads, under its floor: exit 0"
  has "$out" "wharf-runs/run-cap is 0 for host-a: starts are paused here; reef holds it" "  the key that paused it named"
  hasnt "$(cat "$T/calls")" "limit set" "  and nothing written"
done
has "$(python3 "$RF" plan --row "$T/row.json" 2>&1)" "wharf-runs/run-cap is 0 for host-a: starts are paused here; reef holds it" "reef plan says the same"
# a raise past the ceiling set by hand, paused, then resumed at that same value: still the owner's
printf '%s\n' "{\"at\": $(( $(date +%s) - 7200 )), \"host\": \"host-a\", \"key\": \"wharf-runs/run-cap\", \"to\": 6, \"seen\": 6, \"tried\": true, \"range\": \"2-4\", \"mode\": \"on\"}" > "$LC/reef.jsonl"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "set by hand (reef left 6); the cooldown starts now; wharf-runs/run-cap is 0 for host-a" "a pause over a hand set: seen, and named a pause"
hasnt "$out" "outside its bounds" "  never as a value outside the bounds"
aged; line "host-a:mode=on,run=2-5"; python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1
check "$(capnow)" "0" "the range changed while paused: the pause stands"
aged; cap 6; rm -f "$(cfg_own wharf-runs/run-cap)"; python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1
check "$(capnow)" "6" "resumed past the ceiling by hand: held, as any hand set"
# the pause another key set: the limit does not read, the sampler's row says 0
rm -f "$LC/reef.jsonl"; : > "$T/calls"
python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));d["slots"]={"busy":0,"cap":0};json.dump(d,open(sys.argv[1],"w"))' "$T/row.json"
printf '#!/bin/sh\necho "$*" >> "%s"\nexit 1\n' "$T/calls" > "$T/bin/regatta-unread"; chmod +x "$T/bin/regatta-unread"
out=$(DISPATCH_MAX_RUNS=0 REEF_TOOL_REGATTA="$T/bin/regatta-unread" python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "DISPATCH_MAX_RUNS is 0: starts are paused here; reef holds it" "a pause by the variable, read off the row: held, that key named"
hasnt "$(cat "$T/calls")" "limit set" "  and nothing written"
# a builder whose owner's cap does not read answers 0 too: unread, no pause, and no floor written over it
echo '{torn' > "$(cfg_own wharf-runs/builder-source)"; echo "$T/share" > "$(cfg_own wharf-runs/slot-share)"
rm -f "$LC/reef.jsonl"; cap 0; : > "$T/calls"; mkrow 2.6 2.9 3.1
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "wharf-runs/run-cap unread: holds" "a 0 no key explains: unread, holds"
hasnt "$(cat "$T/calls")" "limit set" "  and nothing written"
rm -f "$(cfg_own wharf-runs/builder-source)" "$(cfg_own wharf-runs/slot-share)"
# the owner pauses between reef's read and its write
rm -f "$LC/reef.jsonl"; cap 3; : > "$T/calls"; : > "$T/late"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "0" "a pause set during the turn: exit 0"
has "$out" "wharf-runs/run-cap reads 0 now, not 3: nothing is written over it" "  said"
check "$(capnow)" "0" "  and it stands"
rm -f "$T/late" "$LC/reef.jsonl" "$T/limits.json"

echo "-- run demand through reef plan"
rm -f "$LC/reef.jsonl"; line "host-a:mode=on,run=1-5"; mkrow 0.1 0.2 0.1
python3 - "$T/row.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["slots"] = {"busy": 1, "cap": 1}; json.dump(d, open(sys.argv[1], "w"))
PY
printf '{"wharf-runs/run-cap": {"host-a": 1}}' > "$T/limits.json"
out=$(python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "change wharf-runs/run-cap 1 → 2" "reef plan on a cold host with every run slot busy prints a run-cap step"
has "$out" "room, and 1 of 1 run slots busy: run cap 1 → 2" "and the plan's note names the demand it grew for"
# run demand through `reef plan`: one slot of three busy, the stand-in queue saying two entries wait for here
python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));d["slots"]={"busy":1,"cap":3};json.dump(d,open(sys.argv[1],"w"))' "$T/row.json"
printf '{"wharf-runs/run-cap": {"host-a": 3}}' > "$T/limits.json"
out=$(STUB_QUEUED=2 python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "change wharf-runs/run-cap 3 → 4" "reef plan on a cold host with claimable entries waiting prints a run-cap step"
has "$out" "1 of 3 run slots busy, 2 more queued for here: run cap 3 → 4" "and its note names the entries that wait"
check "$(cat "$T/dq")" "claimable DISPATCH_HOST=host-a" "the queue is asked for this host's count, as reef names it"
out=$(STUB_QUEUED=0 python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "1 of 3 run slots busy: no need to grow" "nothing claimable here: holds"
out=$(STUB_QUEUED=2 STUB_QUEUED_RC=1 python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "the queue unread: no need to grow" "the queue's reader fails: no demand, holds"
check "$(STUB_QUEUED=2 python3 "$RF" plan --json --row "$T/row.json" 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["queued"])')" "2" "plan --json carries the count"
# read only where the run cap's growth is judged: a hot host, or one with its run cap at the ceiling, never asks
rm -f "$T/dq"; mkrow 2.6 2.9 3.1
check "$(STUB_QUEUED=2 python3 "$RF" plan --json --row "$T/row.json" 2>/dev/null | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["state"],d["queued"])')" "hot None" "hot: the queue is not read"
check "$([ -f "$T/dq" ] && echo asked || echo not)" "not" "and no dispatch-queue call was made"
mkrow 0.1 0.2 0.1
python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));d["slots"]={"busy":1,"cap":3};json.dump(d,open(sys.argv[1],"w"))' "$T/row.json"
# the real road: this checkout's wharf-runs dispatch-queue, on the scratch config (an empty queue reads 0, not unread)
out=$(env -u REEF_TOOL_DISPATCH_QUEUE python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "1 of 3 run slots busy: no need to grow" "reef finds wharf-runs' dispatch-queue and reads its count"
hasnt "$out" "unread" "and the count read"

echo "-- the bounds through the core's entries reader"
printf '%s\n' "# reef's bounds" "host-a:" "mode=on,run=1-3,check=1-2 (set 2026-11-04)" > "$(cfg_own lighthouse/reef)"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=on,run=1-3" "a comment, one word a line and a note: read as one entry"

echo "-- reef seed: a new host's line from its own run cap"
rm -f "$(cfg_own lighthouse/reef)" "$T/limits.json"; : > "$T/calls"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':4}},open('$T/limits.json','w'))"
check "$(python3 "$RF" seed --dry-run 2>&1)" "reef host-a: would set lighthouse/reef host-a:mode=on,run=1-4" "seed --dry-run says the line"
hasnt "$(cat "$T/calls")" "limit set" "and writes nothing"
out=$(python3 "$RF" seed 2>&1); check "$?" "0" "seed: exit 0"
has "$(cat "$T/calls")" "limit set lighthouse/reef host-a:mode=on,run=1-4 LIMIT_HOST=host-a" "seed writes through regatta limit set, naming its host"
hasnt "$(cat "$T/calls")" "check" "  no check range written, no check slots read"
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
cap 0; : > "$T/calls"
out=$(python3 "$RF" seed 2>&1); check "$?" "0" "seed on a paused host: exit 0"
check "$out" "reef host-a: run cap 0, a pause: no line written" "  said"
hasnt "$(cat "$T/calls")" "limit set" "  and neither a line nor a cap written"

echo "-- reef seed --rows: every row of a node, from its cores"
# the node: its user's row host-a, and two builders, each its own home, config, ledger and clone (a link to this one).
# `sudo` is a stand-in that runs the command as the builder's home would have it and logs the user; the limit is the
# real `regatta limit`, each user writing its own config
N="$(python3 -c 'import os; print(min(os.cpu_count() or 1, 32))')"
rm -f "$LC/reef.jsonl" "$(cfg_own lighthouse/reef)" "$(cfg_own live/lighthouse/reef)"
for u in codex antigravity; do
  mkdir -p "$T/$u/projects" "$T/$u/.config/regatta/wharf-runs"; ln -s "$R" "$T/$u/projects/regatta"
  echo "$R" > "$T/$u/.config/regatta/home"
done
echo host-a-gpt > "$T/codex/.config/regatta/wharf-runs/host"; echo host-a-agy > "$T/antigravity/.config/regatta/wharf-runs/host"
mkdir -p "$T/nb"
cat > "$T/nb/sudo" <<SH
#!/bin/sh
[ "\$1 \$2 \$4" = "-n -u -H" ] || { echo "sudo: the stand-in takes -n -u USER -H" >&2; exit 2; }
u=\$3; shift 4; echo "\$u \$PWD" >> "$T/sudoed"
[ "\$u" = "\${STUB_NOSUDO:-}" ] && { echo "sudo: a password is required" >&2; exit 1; }
exec env -u REEF_HOST -u REEF_BUILDERS -u REEF_TOOL_REGATTA HOME="$T/\$u" REGATTA_CONFIG="$T/\$u/.config/regatta" "\$@"
SH
cat > "$T/nb/timeout" <<'SH'
#!/bin/sh
[ "$1 $2" = "-k 15" ] || { echo "timeout: the stand-in takes -k 15 SECONDS" >&2; exit 2; }
shift 3
[ -n "${STUB_HUNG:-}" ] && [ "${HOME##*/}" = "$STUB_HUNG" ] && exit 124
exec "$@"
SH
chmod +x "$T/nb/sudo" "$T/nb/timeout"
mkps() { python3 -c 'import json, os, sys; json.dump([[1, 0, 0, 0.1, "init"], [900, 1, max(os.getuid(), 1000) + 101, 0.0, sys.argv[2]]], open(sys.argv[1], "w"))' "$T/ps.json" "$1"; }
rows() { env -u REEF_TOOL_REGATTA PATH="$T/nb:$PATH" HOSTS_PS_FILE="$T/ps.json" REEF_BUILDERS="codex=$T/codex antigravity=$T/antigravity" python3 "$RF" seed --rows "$@" 2>&1; }
lines() { cat "$(cfg_own live/lighthouse/reef)" "$T/codex/.config/regatta/live/lighthouse/reef" "$T/antigravity/.config/regatta/live/lighthouse/reef" 2>/dev/null; }
mkps sleep
out=$(rows --dry-run); check "$?" "0" "a dry run: exit 0"
has "$out" "reef host-a-gpt: would set lighthouse/reef host-a-gpt:mode=on,run=1-$N" "…says each row's line"
check "$(lines)" "" "…and writes none"
out=$(rows); check "$?" "0" "a new node: exit 0"
check "$(lines)" "host-a:mode=on,run=1-$N,load=whole
host-a-gpt:mode=on,run=1-$N
host-a-agy:mode=on,run=1-$N" "each row's line from the cores, in its own config: the owner's on the whole load, the builders' on their own"
check "$(sort -u "$T/sudoed")" "antigravity /
codex /" "each builder's seeded as that user, from a folder it can enter"
has "$(HOME="$T/codex" python3 "$RF" log)" "lighthouse/reef None → mode=on,run=1-$N  seeded  seeded from $N cores" "the builder's own ledger says so"
out=$(rows); has "$out" "reef host-a: lighthouse/reef host-a: mode=on,run=1-$N,load=whole — as seeded" "again on the same cores: nothing written"
hasnt "$out" ": set " "…for any row"
# a runner came, and the line stands as reef seeded it: replaced. One a hand changed since: kept
mkps Runner.Listener
printf 'host-a-gpt:mode=on,run=2-2\n' > "$T/codex/.config/regatta/live/lighthouse/reef"   # no core count seeds 2-2
# what `regatta limit` logs on a row's own host: LOG <home> <row> <verb> <new> <why>
LOG() { mkdir -p "$1/.local/state/regatta"; python3 -c 'import json, sys; print(json.dumps(dict(zip(("key", "host", "verb", "new", "why"), ["lighthouse/reef"] + sys.argv[1:]))))' "${@:2}" >> "$1/.local/state/regatta/limits.jsonl"; }
O="$HOME"; LG="$O/.local/state/regatta/limits.jsonl"
out=$(rows); check "$?" "0" "a second pass: exit 0"
has "$out" "set lighthouse/reef host-a:mode=on,run=1-$N,load=pool (it was mode=on,run=1-$N,load=whole)" "a line reef seeded is replaced: load=pool beside a CI runner"
has "$out" "reef host-a-gpt: lighthouse/reef host-a-gpt: — its line stands (mode=on,run=2-2, set by hand)" "a line set by hand is kept"
has "$(lines)" "host-a-gpt:mode=on,run=2-2" "…as it was"
mkps sleep; mkdir -p "$(cfg_own wharf)"; echo ci-login > "$(cfg_own wharf/ci-runner-local)"
has "$(rows)" "reef host-a: lighthouse/reef host-a: mode=on,run=1-$N,load=pool — as seeded" "a runner login the config names, its runner stopped: still load=pool"
echo "# none here" > "$(cfg_own wharf/ci-runner-local)"; has "$(rows --dry-run)" "would set lighthouse/reef host-a:mode=on,run=1-$N,load=whole" "that key holding a comment alone names no runner: load=whole"
rm -f "$(cfg_own wharf/ci-runner-local)"
# a line seeded from the run cap by the first sweep is reef's own, so the cores' takes its place
printf 'host-a:mode=on,run=1-1\n' > "$(cfg_own live/lighthouse/reef)"; LOG "$HOME" host-a set mode=on,run=1-1 "reef seed: from run cap 1"
has "$(rows --dry-run)" "would set lighthouse/reef host-a:mode=on,run=1-$N,load=whole (it is mode=on,run=1-1)" "the first sweep's line, seeded from the run cap: a dry run names it beside the new one"
has "$(rows)" "set lighthouse/reef host-a:mode=on,run=1-$N,load=whole (it was mode=on,run=1-1)" "…and it is replaced"
# the seeded text set again by a hand is the hand's, whatever stood between
LOG "$HOME" host-a set "mode=on,run=1-$N,load=whole" "back to it"; mkps Runner.Listener
has "$(rows)" "reef host-a: lighthouse/reef host-a: — its line stands (mode=on,run=1-$N,load=whole, set by hand)" "the seeded line set again by hand: kept, a CI runner come since"
mkps sleep
# a log that does not read says whose the line is to nobody
cp "$LG" "$T/log.keep"; echo '{torn' >> "$LG"; out=$(rows); check "$?" "2" "limits.jsonl torn: exit 2"
has "$out" "$LG does not read (JSONDecodeError), so whose word its line is cannot be told: nothing written" "…said, with the file"; cp "$T/log.keep" "$LG"
echo '{"key": "lighthouse/reef", "host": "host-a", "verb": "set", "new": 5, "why": "reef seed: x"}' >> "$LG"; has "$(rows)" "$LG does not read (ValueError)" "a row of it whose value is no text: the same refusal, never a traceback"; cp "$T/log.keep" "$LG"
# the owner takes a seeded line off: it stays off
rm -f "$(cfg_own live/lighthouse/reef)"; out=$(rows)
has "$out" "reef host-a: no line, and limit's log holds one set or unset here, so its want is a person's word: none is written" "a line its owner removed: not written again"
check "$([ -e "$(cfg_own live/lighthouse/reef)" ] && echo there)" "" "…and none stands"
line "*:mode=advise"; has "$(rows)" "reef host-a: lighthouse/reef *: — its line stands" "a *: line is the owner's word for this row"
rm -f "$(cfg_own lighthouse/reef)"
# a row renamed: its line is keyed to the old name. Named, and the new name's written
printf 'host-a-antigravity:mode=on,run=1-3\n' > "$T/antigravity/.config/regatta/live/lighthouse/reef"; rm -rf "$T/antigravity/.local"
out=$(rows); has "$out" "reef host-a-agy: the lighthouse/reef line keyed to host-a-antigravity is no row's: nothing reads it; take it out of $T/antigravity/.config/regatta/live/lighthouse/reef by hand" \
  "a renamed row: the line keyed to its old name is named, with the file that holds it"
has "$(lines)" "host-a-agy:mode=on,run=1-$N" "…and its new name gets a line"
has "$(lines)" "host-a-antigravity:mode=on,run=1-3" "…the old one left for a person"
mkdir -p "$(cfg_own regatta)"; echo "peer-b:peer-b-ssh" > "$(cfg_own regatta/fleet-ssh)"
mkdir -p "$(cfg_own wharf-runs)"; cp "$(cfg_own wharf-runs/run-cap)" "$T/caps.keep" 2>/dev/null; printf 'host-a:3 peer-d:2\nhost-a-codex:2\n' > "$(cfg_own wharf-runs/run-cap)"
printf 'peer-e:macos peer-f:linux\n' > "$(cfg_own wharf-runs/features)"
line "peer-f:run=1-2" "peer-b-agy:run=1-2" "peer-b-codex:run=1-2" "peer-d:run=1-2" "peer-d-gpt:run=1-2" "gone-c:run=1-2" "host-a-codex:run=1-2"
out=$(rows); hasnt "$out" "keyed to peer-" "a shared table's line for a peer's builder, under its older suffix too, or for a host the run-cap table names (two on a line) and its builder: a row carries it"
has "$out" "keyed to host-a-codex" "…this machine's own older name, though the run-cap table still has it: named"
for f in regatta/fleet-ssh wharf-runs/ssh wharf-runs/features; do
  cp "$(cfg_own "$f")" "$T/f.keep" 2>/dev/null; echo "host-a-codex:x" >> "$(cfg_own "$f")"
  has "$(rows --dry-run)" "keyed to host-a-codex" "…and though $f still has it"
  rm -f "$(cfg_own "$f")"; [ ! -e "$T/f.keep" ] || mv "$T/f.keep" "$(cfg_own "$f")"
done
rm -f "$(cfg_own wharf-runs/run-cap)"; [ ! -e "$T/caps.keep" ] || mv "$T/caps.keep" "$(cfg_own wharf-runs/run-cap)"
has "$out" "keyed to gone-c is no row's: nothing reads it; take it out of $REGATTA_CONFIG/lighthouse/reef" "…one for a host no table names: named, in the base file"
rm -f "$(cfg_own lighthouse/reef)" "$(cfg_own regatta/fleet-ssh)" "$(cfg_own wharf-runs/features)"
# one builder sudo refuses: said, the others seeded, the exit not 0
fresh() { rm -rf "$T/$1/.config/regatta/live" "$T/$1/.local" "$T/$1/Library" "$T/$1/.cache"; }
fresh codex; fresh antigravity
out=$(STUB_NOSUDO=codex rows); check "$?" "3" "a builder this user may not act as: the exit says so"
has "$out" "codex's row was not seeded (exit 1): sudo: a password is required" "…its words too"
has "$(lines)" "host-a-agy:mode=on" "…and the other builder's row is seeded"
fresh codex; fresh antigravity
out=$(STUB_HUNG=codex rows); check "$?" "3" "a builder's seed that never ends, cut by the limit inside its sudo: the exit says so"
has "$out" "codex's row was not seeded (exit 124): no answer in 420 s" "…in words"
has "$(lines)" "host-a-agy:mode=on" "…and the other builder's row is seeded"
# a builder whose wharf-runs/host is missing or its node's: the line would be another row's
fresh codex; echo host-a > "$T/codex/.config/regatta/wharf-runs/host"
out=$(rows); check "$?" "2" "a builder that reads as its node's own row: exit 2"
has "$out" "this row reads as host-a, not host-a-gpt,host-a-codex (its wharf-runs/host): no line written" "…said"
hasnt "$(lines)" "host-a-gpt:" "…nothing written there"
echo host-a-codex > "$T/codex/.config/regatta/wharf-runs/host"
has "$(rows)" "set lighthouse/reef host-a-codex:mode=on,run=1-$N" "a builder still under its older name: seeded under it"
fresh codex; echo vendorbox > "$T/codex/.config/regatta/wharf-runs/host"; echo "vendorbox:codex@localhost" > "$(cfg_own regatta/fleet-ssh)"
has "$(rows)" "set lighthouse/reef vendorbox:mode=on,run=1-$N" "a builder under a name of its own, which the node's road to it carries: seeded"
rm -f "$(cfg_own regatta/fleet-ssh)"; has "$(rows)" "this row reads as vendorbox, not host-a-gpt,host-a-codex" "…with no such road: refused"
echo host-a-gpt > "$T/codex/.config/regatta/wharf-runs/host"
# a run cap of 0 is a pause: nothing to seed
fresh codex; mkdir -p "$T/codex/.config/regatta/live/wharf-runs"; echo host-a-gpt:0 > "$T/codex/.config/regatta/live/wharf-runs/run-cap"
out=$(rows); check "$?" "0" "a builder paused by a run cap of 0: exit 0"
has "$out" "reef host-a-gpt: run cap 0, a pause: no line written" "…said"
hasnt "$(lines)" "host-a-gpt:" "…and none written"
# a builder whose owner's published cap is missing reads 0 as well: unread, never a pause
fresh codex; echo '{torn' > "$T/codex/.config/regatta/wharf-runs/builder-source"; echo "$T/share" > "$T/codex/.config/regatta/wharf-runs/slot-share"
out=$(rows); check "$?" "3" "a builder whose owner's cap does not read: exit 3, so node-up owes the row"
has "$out" "the run cap reads 0 with no pause set" "…said, not called a pause"
rm -f "$T/codex/.config/regatta/wharf-runs/builder-source" "$T/codex/.config/regatta/wharf-runs/slot-share"
# the run cap over the cores: what the next turn does with it is what the seed says
fresh codex; mkdir -p "$T/codex/.config/regatta/live/wharf-runs"; echo host-a-gpt:40 > "$T/codex/.config/regatta/live/wharf-runs/run-cap"
has "$(rows)" "reef host-a-gpt: the run cap 40 is over the line's ceiling: the next turn brings it to $N" "a run cap over the cores, new to reef: the clamp said"
echo host-a-gpt:39 > "$T/codex/.config/regatta/live/wharf-runs/run-cap"; rm -rf "$T/codex/.config/regatta/live/lighthouse" "$T/codex/.local/state/regatta/limits.jsonl"
has "$(rows)" "over the line's ceiling: set by hand, so reef leaves it" "…one set by hand since reef saw 40: held, and said so"
# …and still after a later seed changes the range: that change is reef's own, no newer word of the owner's
CJ=$(find "$T/codex" -name reef.jsonl | head -1)
echo '{"at": 1, "host": "host-a-gpt", "key": "wharf-runs/run-cap", "seen": 39, "range": "2-2", "mode": "on"}' >> "$CJ"
echo host-a-gpt:mode=on,run=2-2 > "$T/codex/.config/regatta/live/lighthouse/reef"; LOG "$T/codex" host-a-gpt set mode=on,run=2-2 "reef seed: from run cap 2"
has "$(rows)" "over the line's ceiling: set by hand, so reef leaves it" "a seed that changes the range under a hand-set run cap reef saw: said to stay"
cat > "$T/hand.py" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_loader("reef", importlib.machinery.SourceFileLoader("reef", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.ledger = lambda: Path(sys.argv[2])
print(m.known("host-a-gpt", by_hand=True).get("run"))
PY
check "$(python3 "$T/hand.py" "$RF" "$CJ")" "(39, '1-$N')" "…and the ledger holds it under the new range, so the next turn leaves it"
# REHAND <cap now> <the ledger's hand set> <its range> <the seeded line's range> [--dry-run]: seeded again over that
REHAND() {
  echo "host-a-gpt:$1" > "$T/codex/.config/regatta/live/wharf-runs/run-cap"
  echo "{\"at\": 1, \"host\": \"host-a-gpt\", \"key\": \"wharf-runs/run-cap\", \"seen\": $2, \"range\": \"$3\", \"mode\": \"on\"}" > "$CJ"
  echo "host-a-gpt:mode=on,run=$4" > "$T/codex/.config/regatta/live/lighthouse/reef"; LOG "$T/codex" host-a-gpt set "mode=on,run=$4" "reef seed: x"
  rows ${5:-}
}
out=$(REHAND 40 12 2-2 2-2); has "$out" "over the line's ceiling: set by hand" "a hand set reef has not seen yet, beside an older one it saw: said to stay"
check "$(python3 "$T/hand.py" "$RF" "$CJ")" "(12, '2-2')" "…and not recorded as seen, so the next turn finds it and holds its cooldown"
out=$(REHAND 32 32 2-32 2-32); hasnt "$out" "set by hand" "a hand set inside the range it was seen under, now over the cores: reef's to move, so never said to stay"
check "$(python3 "$T/hand.py" "$RF" "$CJ")" "(32, '2-32')" "…with nothing carried to the new range, so the next turn clamps it"
FREED="reef host-a-gpt: the run cap 1, set by hand outside the old range, is inside the new one: reef moves it from now on"
has "$(REHAND 1 1 2-2 2-2 --dry-run)" "$FREED" "a hand set held outside the old range, inside the new one: a dry run says reef takes it"
has "$(REHAND 1 1 2-2 2-2)" "$FREED" "…so does the seed"
check "$(python3 "$T/hand.py" "$RF" "$CJ")" "(1, '2-2')" "…with nothing carried to the new range, so the next turn moves it"
hasnt "$(REHAND 1 1 1-2 1-2 --dry-run)" "$FREED" "…one inside the old range was reef's already: not said"
# a set that wrote the line and then ran out of time
fresh codex; mkdir -p "$(dirname "$CJ")"
check "$(HOME="$T/codex" REGATTA_CONFIG="$T/codex/.config/regatta" python3 - "$RF" <<'PY'
import importlib.machinery, importlib.util, json, sys
from pathlib import Path
spec = importlib.util.spec_from_loader("reef", importlib.machinery.SourceFileLoader("reef", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
f, log = Path(m.common.CONFIG) / "live" / m.KEY, Path.home() / m.LIMIT_LOG
for p in (f, log):
    p.parent.mkdir(parents=True, exist_ok=True)
for lands in (True, False):
    f.write_text("host-a-gpt:mode=on,run=2-2\n")
    log.write_text(json.dumps({"key": m.KEY, "host": "host-a-gpt", "verb": "set", "new": "mode=on,run=2-2", "why": "reef seed: x"}) + "\n")
    m.ledger().write_text(json.dumps({"at": 1, "host": "host-a-gpt", "key": m.LIMITS["run"], "seen": 39, "range": "2-2"}) + "\n")
    m.current = lambda *a: 39
    m.run = lambda cmd, **k: (lands and f.write_text(cmd[-3] + "\n"), (1, "", "regatta did not answer"))[1]
    print(m.seed("host-a-gpt", cores="mode=on,run=1-8"), m.known("host-a-gpt", by_hand=True)["run"])
PY
)" "reef host-a-gpt: set lighthouse/reef host-a-gpt:mode=on,run=1-8 (it was mode=on,run=2-2) — it stands, though \`regatta limit set\` exited 1: regatta did not answer
reef host-a-gpt: the run cap 39 is over the line's ceiling: set by hand, so reef leaves it
0 (39, '1-8')
3 (39, '2-2')" "a set that wrote the line and then timed out: the line stands, the hand-set run cap held under it; one that wrote nothing changes nothing"
# a row renamed with its log: limit logs the fleet's name beside the name the line is keyed to
fresh codex; mkdir -p "$T/codex/.local/state/regatta"
echo '{"key": "lighthouse/reef", "host": "host-a-gpt", "word": "host-a-codex", "verb": "set", "new": "mode=on,run=1-2", "why": "x"}' > "$T/codex/.local/state/regatta/limits.jsonl"
has "$(rows)" "set lighthouse/reef host-a-gpt:mode=on,run=1-$N" "a line logged under the row's older name: the new name never had one, so it is seeded"
rm -f "$T/codex/.config/regatta/live/lighthouse/reef"
echo '{"key": "lighthouse/reef", "host": "host-a-codex", "word": "host-a-gpt", "verb": "unset", "new": null, "why": "x"}' > "$T/codex/.local/state/regatta/limits.jsonl"
has "$(rows)" "reef host-a-gpt: no line, and limit's log holds one set or unset here" "…one taken off under this name, logged under another: left off"
# the older name's own words. RENAMED <log row>…: a builder with no line and that log, seeded
RENAMED() { fresh codex; mkdir -p "$T/codex/.local/state/regatta"; printf '{"key": "lighthouse/reef", "host": "host-a-gpt", %s, "why": "x"}\n' "$@" > "$T/codex/.local/state/regatta/limits.jsonl"; rows; }
OLDSET='"word": "host-a-codex", "verb": "set", "line": "x", "new": "mode=on,run=1-2"'; OLDUNSET='"word": "host-a-codex", "verb": "unset", "line": null, "new": null'
has "$(RENAMED "$OLDSET" "$OLDUNSET")" "reef host-a-gpt: no line, and limit's log holds one set or unset here" "a line taken off under the row's older name: left off once the rename completes"
OWN='"word": "host-a-gpt", "verb": "set", "line": "x", "new": "mode=on,run=2-2"'; RENAMED "$OWN" "$OLDUNSET" > /dev/null
check "$(HOME="$T/codex" python3 - "$RF" <<'PY'
import importlib.machinery, importlib.util, sys
spec = importlib.util.spec_from_loader("reef", importlib.machinery.SourceFileLoader("reef", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
print(m.last_write("host-a-gpt").get("word"))
PY
)" "host-a-gpt" "…one taken off there after a set under the present name: the present name's word stands"
has "$(RENAMED "$OLDUNSET" "$OLDSET")" "set lighthouse/reef host-a-gpt:mode=on,run=1-$N" "…one set there again since: seeded"
OLDOFF='"word": "host-a-codex", "verb": "set", "line": "x", "new": "mode=off"'; TOOK='"word": "host-a-gpt", "verb": "set", "line": null, "new": null'
has "$(RENAMED "$OLDOFF" "$TOOK")" "reef host-a-gpt: no line, and its owner's last word on one, as host-a-codex, was mode=off: none is written" "a line turned off under the older name: no mode=on line in its place"
has "$(RENAMED "$OWN" "$OLDOFF" "$TOOK")" "as host-a-codex, was mode=off: none is written" "…an earlier line under the present name, taken away by that same set: still none"
has "$(RENAMED "$OWN" "$OLDOFF" "$OLDSET" "$TOOK")" "set lighthouse/reef host-a-gpt:mode=on,run=1-$N" "…set there again since: seeded"
has "$(RENAMED '"word": "host-a-gpt", "verb": "set", "line": "x", "new": "mode=on,run=1-2"' "$OLDSET" "$TOOK")" "set lighthouse/reef host-a-gpt:mode=on,run=1-$N" "a line limit itself took away mid-rename is no owner's word: seeded"
fresh codex
python3 "$RF" seed --cores > "$T/out" 2>&1; check "$?" "2" "seed --cores on a node's own row: refused (it would drop the row's load word)"
has "$(cat "$T/out")" "a node's own row is \`seed --rows\`" "…naming its verb"
python3 "$RF" seed --named host-a-gpt > "$T/out" 2>&1; check "$?" "2" "seed --named without --cores: refused, not a plain seed"
# a sweep's turn under way: the seed waits for it, where a sweep's own turn skips
python3 - "$LC/reef.lock" "$T/locked" <<'PY' &
import fcntl, sys, time
f = open(sys.argv[1], "a"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2], "w").close(); time.sleep(2)
PY
i=0; while [ ! -e "$T/locked" ] && [ "$i" -lt 100 ]; do sleep 0.1; i=$((i + 1)); done
check "$([ -e "$T/locked" ] && echo held)" "held" "the stand-in turn holds the lock"
rm -f "$LG" "$(cfg_own live/lighthouse/reef)"; has "$(REEF_BUILDERS= HOSTS_PS_FILE="$T/ps.json" env -u REEF_TOOL_REGATTA python3 "$RF" seed --rows 2>&1)" "reef host-a: set lighthouse/reef host-a:mode=on,run=1-$N" "a reef turn under way: waited for, then seeded"
wait
# the owner's set lands while the seed reads the run cap: it stands
printf 'host-a:mode=on,run=1-1\n' > "$(cfg_own live/lighthouse/reef)"; rm -f "$LG"; LOG "$HOME" host-a set mode=on,run=1-1 "reef seed: from run cap 1"
cat > "$T/bin/regatta-meanwhile" <<SH
#!/bin/sh
real="$R/modules/regatta/bin/regatta"
case "\$*" in "limit get wharf-runs/run-cap"*) "\$real" limit set lighthouse/reef host-a:mode=off --why "typed meanwhile" >> "$T/meanwhile" 2>&1;; esac
exec "\$real" "\$@"
SH
chmod +x "$T/bin/regatta-meanwhile"
out=$(REEF_BUILDERS= HOSTS_PS_FILE="$T/ps.json" REEF_TOOL_REGATTA="$T/bin/regatta-meanwhile" python3 "$RF" seed --rows 2>&1); check "$?" "0" "a line set by hand while the seed reads: exit 0"
has "$out" "its line was changed while this seed read the limits: nothing written" "…said"
check "$(cat "$(cfg_own live/lighthouse/reef)")" "host-a:mode=off" "…and the hand's line stands"
rm -f "$LG" "$(cfg_own live/lighthouse/reef)"
REGATTA_UNATTENDED=1 rows > /dev/null; check "$?" "2" "seed --rows under an unattended caller: refused"
has "$(REGATTA_UNATTENDED=1 rows)" "node-up runs it, or its owner in a terminal" "…naming who does run it, never the sweep"
REEF_BUILDERS="codex=$HOME" python3 "$RF" seed --rows > "$T/out" 2>&1; check "$?" "2" "run by a builder: refused"
has "$(cat "$T/out")" "a builder seeds its row with --cores" "…naming its own verb"
check "$(python3 - "$RF" <<'PY'
import importlib.machinery, importlib.util, sys
spec = importlib.util.spec_from_loader("reef", importlib.machinery.SourceFileLoader("reef", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
import pwd
me = pwd.getpwuid(__import__("os").getuid())
m.common.BUILDER_ROWS = {me.pw_name: {"suffix": "-x", "legacy": ()}}
print(m.builders())
m.Path.home = classmethod(lambda c: c(me.pw_dir))
print([u == me.pw_name for u, _ in m.builders()])
pwd.getpwnam = lambda n: me
m.common.BUILDER_ROWS = {"claude": {"suffix": "-cc", "legacy": ()}}
print(m.builders())
PY
)" "[]
[True]
[]" "a scratch HOME: the machine's real builder users are never seeded; a login named claude is no builder"
rm -f "$LC/reef.jsonl" "$LG" "$(cfg_own live/lighthouse/reef)"

echo "-- a hand set outside the bounds: held, never clamped"
rm -f "$LC/reef.jsonl"; : > "$T/calls"; line "host-a:mode=on,run=1-4"; mkrow 2.6 2.9 3.1
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':6}},open('$T/limits.json','w'))"
printf '%s\n' "{\"at\": $(( $(date +%s) - 7200 )), \"host\": \"host-a\", \"key\": \"wharf-runs/run-cap\", \"from\": 3, \"to\": 4, \"done\": true, \"tried\": true, \"mode\": \"on\"}" > "$LC/reef.jsonl"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "held: wharf-runs/run-cap 6 was set by hand outside its bounds 1-4" "a raise past the ceiling by hand: held"
hasnt "$(cat "$T/calls")" "limit set" "and not moved back inside"
has "$(python3 "$RF" plan --row "$T/row.json")" "set by hand outside its bounds" "the next turn still holds it (the hand set reef saw)"
line "host-a:mode=on,run=1-5"; : > "$T/calls"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$(cat "$T/calls")" "limit set wharf-runs/run-cap host-a:5" "a line changed since the hand set: the newer word, back inside"
line "host-a:mode=on,run=1-4"
rm -f "$LC/reef.jsonl"; : > "$T/calls"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':6}},open('$T/limits.json','w'))"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$(cat "$T/calls")" "limit set wharf-runs/run-cap host-a:4" "no hand set seen (no history here): the bounds win, back inside"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':6}},open('$T/limits.json','w'))"
printf '%s\n' "{\"at\": $(( $(date +%s) - 7200 )), \"host\": \"host-a\", \"key\": \"wharf-runs/run-cap\", \"to\": 6, \"seen\": 6, \"tried\": true, \"range\": \"1-4\", \"mode\": \"on\"}" > "$LC/reef.jsonl"
: > "$T/calls"; out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
hasnt "$(cat "$T/calls")" "limit set" "a run cap held outside its bounds: a hot host writes nothing"
has "$out" "held: wharf-runs/run-cap 6 was set by hand" "…saying which limit it holds"
# no wharf/ci-runner-local yet in the scratch config: the ci count reads unread, and ci-provider is not asked
line "host-a:mode=on,run=1-4,ci=4-9"; : > "$T/calls"; out=$(python3 "$RF" plan --row "$T/row.json" 2>&1)
has "$out" "held: wharf-runs/run-cap 6" "another sail's range changed: the hand set still held"
line "host-a:mode=on,run=1-8"; : > "$T/calls"; python3 "$RF" apply --row "$T/row.json" > /dev/null 2>&1
has "$(python3 "$RF" log)" "its range changed since the hand set" "its own range changed: the hand set spent, recorded"
line "host-a:mode=on,run=1-4"; : > "$T/calls"
python3 - "$LC/reef.jsonl" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
for r in rows: r["at"] -= 3600
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$(cat "$T/calls")" "limit set wharf-runs/run-cap host-a:4" "the range back as it was (A, B, A): the spent hand set never returns, back inside"
printf '%s\n' "{\"at\": $(( $(date +%s) - 7200 )), \"host\": \"host-a\", \"key\": \"wharf-runs/run-cap\", \"to\": 6, \"seen\": 6, \"tried\": true, \"range\": \"1-4\", \"mode\": \"on\"}" > "$LC/reef.jsonl"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':6}},open('$T/limits.json','w'))"
line "host-a:mode=advise,run=1-8"; python3 "$RF" apply --row "$T/row.json" > /dev/null 2>&1
has "$(python3 "$RF" log)" "its range changed since the hand set" "an advise line with another range between: the hand set spent too"

echo "-- an old ledger's check-slots rows: passed over"
rm -f "$LC/reef.jsonl"; : > "$T/calls"; line "host-a:mode=on,run=1-4"; mkrow 2.6 2.9 3.1
printf '{"wharf-runs/run-cap": {"host-a": 3}}' > "$T/limits.json"
python3 - "$LC/reef.jsonl" <<'PY'
import json, sys, time
at = int(time.time()) - 7200
base = {"at": at, "host": "host-a", "key": "wharf-runs/check-slots", "mode": "on"}
rows = [dict(base, **{"from": 3, "to": 2, "done": True, "tried": True}), dict(base, to=3, seen=3, tried=True, range="1-3"),
        dict(base, to=2, baseline=True)]
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "0" "apply over old check-slots rows: exit 0"
has "$out" "change wharf-runs/run-cap 3 → 2" "  the run cap steps"
hasnt "$out" "set by hand" "  no hand set read from them"
hasnt "$out" "check-slots" "  and no word of them"
hasnt "$(cat "$T/calls")" "check-slots" "  the limit is neither read nor written"
has "$(python3 "$RF" log)" "wharf-runs/check-slots 3 → 2  done" "  reef log still prints them"

echo "-- the ledger's trim keeps each limit's last word"
cat > "$T/trim.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
spec = importlib.util.spec_from_loader("reef", importlib.machinery.SourceFileLoader("reef", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
f = m.ledger(); f.parent.mkdir(parents=True, exist_ok=True)
rows = [{"at": 1, "host": "host-a", "key": "wharf-runs/run-cap", "to": 6, "seen": 6, "range": "1-4"}]
rows += [{"at": 1, "host": "host-a", "key": "wharf-runs/check-slots", "to": 2, "done": True}]   # a spent key: not carried past the cut
rows += [{"at": 2 + i, "host": "host-a", "key": "wharf/ci-runners", "from": 2, "to": 2, "done": False, "mode": "advise"} for i in range(2000)]
f.write_text("".join(json.dumps(r) + "\n" for r in rows))
m.record({"at": 9999, "host": "host-a", "key": "wharf/ci-runners", "to": 2, "done": False, "mode": "advise"})
left = m.ledger_rows()
print(len(left), m.known("host-a", by_hand=True).get("run"))
PY
check "$(python3 "$T/trim.py" "$RF")" "1001 (6, '1-4')" "past 2000 rows: the last 1000 kept, and the run cap's hand set before the cut"
rm -f "$LC/reef.jsonl"

echo "-- a node's one seed (apply --seed)"
rm -f "$LC/reef.jsonl" "$(cfg_own lighthouse/reef)" "$LG"; : > "$T/calls"; mkdir -p "$LC"; : > "$LC/reef-seed"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':4}},open('$T/limits.json','w'))"
python3 "$RF" apply --seed --row "$T/row.json" > /dev/null 2>&1
hasnt "$(cat "$T/calls")" "lighthouse/reef" "a marker with no node's record beside it (a stray): no seed"
mkdir -p "$(cfg_own wharf-runs/node)"; : > "$(cfg_own wharf-runs/node/reef-seed-asked)"; : > "$T/calls"
python3 "$RF" apply --row "$T/row.json" > /dev/null 2>&1
hasnt "$(cat "$T/calls")" "lighthouse/reef" "apply without --seed: no seed"
python3 "$RF" apply --seed --row "$T/row.json" > "$T/out" 2>&1
has "$(cat "$T/calls")" "limit set lighthouse/reef host-a:mode=on,run=1-4" "apply --seed with the marker: the line seeded first"
check "$([ -e "$LC/reef-seed" ] && echo kept || echo gone)" "gone" "the marker spent"
has "$(python3 "$RF" log)" "seeded" "the ledger says it seeded"
has "$(python3 "$RF" log)" "run-cap None → 4  baseline" "…and what it found each limit at"
line "host-a:mode=on,run=1-4"; mkrow 2.6 2.9 3.1
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':6}},open('$T/limits.json','w'))"
: > "$T/calls"; out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "held: wharf-runs/run-cap 6 was set by hand" "a raise past a seeded ceiling: held, the seed's reading its baseline"
hasnt "$(cat "$T/calls")" "run-cap host-a:4" "…never moved back down"
rm -f "$(cfg_own lighthouse/reef)"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':4}},open('$T/limits.json','w'))"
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
cap 0; : > "$T/calls"; python3 "$RF" apply --seed --row "$T/row.json" > /dev/null 2>&1; check "$?" "0" "a marker on a paused host: exit 0"
hasnt "$(cat "$T/calls")" "limit set" "…nothing written"
check "$([ -e "$LC/reef-seed" ] && echo kept || echo gone)" "kept" "…and the marker waits for a positive cap"
rm -f "$T/limits.json"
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
has "$(cat "$T/calls")" "limit set lighthouse/reef host-a:mode=on,run=1-3" "an unread run cap: the sampler row's cap stands in"
rm -f "$LC/reef-seed" "$LC/reef.jsonl"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':4}},open('$T/limits.json','w'))"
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
# node-up's `seed --rows` wrote a line before the first sweep, and the owner took it off: the marker's seed writes none
LOG "$HOME" host-a set mode=on,run=1-4 "reef seed: from 4 cores"; LOG "$HOME" host-a unset "" "no reef here"
: > "$LC/reef-seed"; cp "$LG" "$T/log.keep"; echo '{torn' >> "$LG"; : > "$T/calls"
has "$(python3 "$RF" apply --seed --row "$T/row.json" 2>&1)" "limit's log does not read (JSONDecodeError)" "a marker, and limit's log torn: said"
check "$([ -e "$LC/reef-seed" ] && echo kept || echo gone)" "kept" "…no seed, the marker kept for a log that reads"
line "host-a:mode=on,run=1-4"
hasnt "$(python3 "$RF" apply --seed --row "$T/row.json" 2>&1)" "does not read" "…beside a line that stands, the torn log says nothing"
check "$([ -e "$LC/reef-seed" ] && echo kept || echo gone)" "gone" "…and the marker is spent"
rm -f "$(cfg_own lighthouse/reef)"; : > "$LC/reef-seed"; : > "$T/calls"
cp "$T/log.keep" "$LG"; python3 "$RF" apply --seed --row "$T/row.json" > /dev/null 2>&1
hasnt "$(cat "$T/calls")" "limit set lighthouse/reef" "a line taken off before the first sweep: not written again"
check "$([ -e "$LC/reef-seed" ] && echo kept || echo gone)" "gone" "…and the marker spent"
rm -f "$LG" "$LC/reef.jsonl"
line "host-a:mode=on,run=1-4,load=whole"; has "$(python3 "$RF" plan --row "$T/row.json" 2>&1)" ", load=whole)" "reef plan names the load the line judges"
rm -f "$(cfg_own lighthouse/reef)"

echo "-- reef leaves the owner's own-cap alone; the machine total still binds"
rm -f "$LC/reef.jsonl"; : > "$T/calls"
line "host-a:mode=on,run=1-7"; mkrow 2.6 2.9 3.1
mkdir -p "$(cfg_own wharf-runs)"
printf 'host-a:4\n' > "$(cfg_own wharf-runs/own-cap)"
python3 -c "import json;json.dump({'wharf-runs/run-cap':{'host-a':4}},open('$T/limits.json','w'))"
python3 "$RF" apply --row "$T/row.json" > "$T/out" 2>&1
has "$(cat "$T/calls")" "limit set wharf-runs/run-cap host-a:3" "a hot host lowers the machine cap below the configured own-cap"
check "$(cat "$REGATTA_CONFIG/wharf-runs/own-cap")" "host-a:4" "the own-cap stays at the owner's setting"
hasnt "$(cat "$T/calls")" "limit set wharf-runs/own-cap" "reef never raises own-cap"
rm -f "$(cfg_own wharf-runs/own-cap)"

echo "-- the ci sail: a host's CI runners by its whole load (reef-ci-runners)"
line "host-a:mode=on,run=1-4,ci=4-9"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=on,run=1-4,ci=4-9" "a line with a ci range, read back"
line "host-a:ci=4-9,mode=on,check=1-2,run=1-4"
check "$(python3 "$RF" bounds 2>/dev/null)" "mode=on,run=1-4,ci=4-9" "in any order, printed in reef's"
for bad in "host-a:mode=on,run=1-4,ci=0-4" "host-a:mode=on,run=1-4,ci=9-4" "host-a:mode=on,ci=4-9" \
           "host-a:mode=on,run=1-4,ci=4-9,ci=1-2" "host-a:mode=on,run=1-4,cis=4-9"; do
  line "$bad"; python3 "$RF" bounds >/dev/null 2>&1; check "$?" "2" "refused: $bad"
done
check "$(python3 "$T/trial.py" "$R" host-a "host-a:mode=on,run=1-3,ci=4-9" 2>&1)" "host True takes it" "limit's trial takes a ci range"
has "$(python3 "$T/trial.py" "$R" host-a "host-a:mode=on,run=1-3,ci=0-9" 2>&1)" "its reader refuses it" "limit refuses a ci floor of 0"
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
B = {"mode": "on", "run": (1, 4), "ci": (4, 9)}
HOT_CI, HOT_RUNS = arow([2.5, 2.8, 3.0], [0.05] * 3, CI_LB), arow([2.5, 2.8, 3.0], [0.8] * 3, RUN_LB)
COLD = arow([0.2, 0.3, 0.2], [0.05] * 3, CI_LB)
cases = {
  "hot-ci": (HOT_CI, B, {"run": 3, "ci": 9}),
  "hot-ci-floor": (HOT_CI, B, {"run": 3, "ci": 4}),
  "hot-unsplit": (arow([2.5, 2.8, 3.0], [None] * 3), B, {"run": 3, "ci": 9}),
  "hot-runs": (HOT_RUNS, B, {"run": 3, "ci": 9}),
  "hot-runs-ci-more": (arow([2.5, 2.8, 3.0], [0.8] * 3, {"runs": 25.0, "ci": 30.0}), B, {"run": 3, "ci": 9}),
  "hot-mem": (arow([0.2, 0.3, 0.2], [0.05] * 3, CI_LB, avail=12.0), B, {"run": 3, "ci": 9}),
  "cold": (COLD, B, {"run": 3, "ci": 6}),
  "cold-ceiling": (COLD, B, {"run": 3, "ci": 9}),
  "middle": (arow([1.0, 1.1, 1.2], [0.05] * 3, CI_LB), B, {"run": 3, "ci": 6}),
  "few": (arow([3.0, 3.0], [0.05] * 2, CI_LB), B, {"run": 3, "ci": 9}),
  "over-ceiling": (COLD, B, {"run": 3, "ci": 11}),
  "under-floor": (HOT_CI, B, {"run": 3, "ci": 2}),
  "unread": (HOT_CI, B, {"run": 3, "ci": None}),
  "no-range": (HOT_CI, {"mode": "on", "run": (1, 4)}, {"run": 3}),
  "off": (HOT_CI, {"mode": "off", "ci": (4, 9)}, {"ci": 9}),
  "cooldown": (HOT_CI, B, {"run": 3, "ci": 9}, NOW - 300),
  "held": (HOT_CI, B, {"run": 3, "ci": 9}, None, {"ci"}),
  "under-floor-none": (HOT_CI, B, {"run": 3, "ci": 2}, None, (), {"startable": 0, "failed": 2}),
  "keepalive-busy": (arow([1.0, 1.1, 1.2], [0.05] * 3, CI_LB), B, {"run": 3, "ci": 6}, None, (),
                     {"stale": ["r-9"], "busy": 6, "startable": 3}),
  "keepalive-idle": (arow([1.0, 1.1, 1.2], [0.05] * 3, CI_LB), B, {"run": 3, "ci": 6}, None, (),
                     {"stale": ["r-9"], "busy": 5, "startable": 3}),
}
c = cases[sys.argv[2]]
r, b, cur = c[:3]
last, held = (c[3] if len(c) > 3 else None), (c[4] if len(c) > 4 else ())
p = m.decide(r, b, cur, NOW, last, held, 0)
p = m.decide_ci(p, r, b, cur, NOW, last, held, c[5] if len(c) > 5 else None)
print("%s %s | %s" % ((p.get("ci") or {}).get("state", "-"), ";".join("%s:%d>%d" % c[:3] for c in p["changes"]) or "-", p["note"]))
PY
ci() { python3 "$T/ci.py" "$RF" "$1"; }
has "$(ci hot-ci)" "hot ci:9>8" "hot by CI's load: one runner stops (the run cap is not the runs' to cut)"
has "$(ci hot-ci-floor)" "hot - | " "  at its floor: nothing changes"
has "$(ci hot-ci-floor)" "CI runners at their floor 4" "  …and it says so"
has "$(ci hot-unsplit)" "hot run:3>2" "hot with no split and no load_by: the run cap steps, as before (CI is not known to have made it)"
has "$(ci hot-runs)" "hot run:3>2" "hot by the runs' own load: the run cap steps, not a runner"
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
printf '{"wharf-runs/run-cap": {"host-a": 3}}' > "$T/limits.json"
line "host-a:mode=on,run=1-4"
mkrow_split 0.05 2.6 2.9 3.1
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1
check "$(cat "$T/cicalls")" "" "no ci range: ci-provider is never asked"
line "host-a:mode=on,run=1-4,ci=4-9"
out=$(CLAUDE_CODE_SESSION_ID=typed-sw CLAUDECODE=1 python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "0" "a hot host, CI's load, apply typed in a session (the stand-in refuses a session's --up, as fit does): exit 0"
has "$out" "now: run cap 3, CI runners up 9" "  its now line counts the runners"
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
hasnt "$out" "held: the last change" "  no cooldown starts: a step that moved nothing never holds the run cap"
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
printf '{"wharf-runs/run-cap": {"host-a": 4}}' > "$T/limits.json"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "change wharf/ci-runners 5 → 6" "a cold host: one runner more"
line "host-a:mode=advise,run=1-4,ci=4-9"; rm -f "$LC/reef.jsonl"; : > "$T/cicalls"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "would change wharf/ci-runners 6 → 7" "advise: says it"
check "$(grep -c -- '--up' "$T/cicalls")" "0" "  and moves no runner"
line "host-a:mode=on,run=1-4,ci=4-9"
echo "-- the ci sail: a partial move, a restart over the ceiling, no unit to start, the keep-alive"
rm -f "$LC/reef.jsonl"; printf '{"up": 8}' > "$T/ci.json"; mkrow_split 0.05 2.6 2.9 3.1
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1   # 8 → 7, done: reef left 7
line "host-a:mode=on,run=1-4,ci=4-5"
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
rm -f "$LC/reef.jsonl"; printf '{"up": 8}' > "$T/ci.json"; line "host-a:mode=on,run=1-4,ci=4-9"
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1   # 8 → 7, done: reef left 7
line "host-a:mode=on,run=1-4,ci=4-5"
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
rm -f "$LC/reef.jsonl"; printf '{"up": 6}' > "$T/ci.json"; line "host-a:mode=on,run=1-4,ci=4-6"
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
printf '{"wharf-runs/run-cap": {"host-a": 4}}' > "$T/limits.json"
python3 "$RF" apply --row "$T/row.json" >/dev/null 2>&1   # 6 → 5: reef left 5
[ -f "$LC/reef.jsonl" ] || { echo "  FAIL setup: the 6 → 5 apply wrote no ledger"; fails=$((fails + 1)); }
python3 - "$LC/reef.jsonl" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
for r in rows: r["at"] -= 3600
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
printf '{"up": 9}' > "$T/ci.json"; mkrow_split 0.9 2.6 2.9 3.1   # over the ceiling, hot from the runs: the run cap steps
out=$(python3 "$RF" plan --row "$T/row.json" 2>&1)
hasnt "$out" "set by hand" "over the ceiling in a turn the run cap steps: never held as a hand set"
has "$out" "change wharf-runs/run-cap 4 → 3" "  and the run step stands"
rm -f "$LC/reef.jsonl"; printf '{"up": 6}' > "$T/ci.json"; mkrow_split 0.05 0.2 0.3 0.2; line "host-a:mode=on,run=1-4,ci=4-9"
printf '{"wharf-runs/run-cap": {"host-a": 4}}' > "$T/limits.json"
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
printf '{"wharf-runs/run-cap": {"host-a": 3}}' > "$T/limits.json"
line "host-a:mode=on,run=1-4,ci=4-9"
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "change wharf/ci-runners 9 → 8" "hot by both, CI the larger part: a runner stops first"
hasnt "$(cat "$T/calls")" "limit set" "  and the run cap stays"
rm -f "$LC/reef.jsonl"; : > "$T/calls"; printf '{"up": 9}' > "$T/ci.json"
out=$(STUB_CI_BUSY=1 python3 "$RF" apply --row "$T/row.json" 2>&1); check "$?" "0" "every runner busy through fit's wait: exit 0"
has "$out" "no CI runner came free" "  the step CI took is made instead, said"
has "$(cat "$T/calls")" "limit set wharf-runs/run-cap host-a:2" "  run cap 3 → 2 written"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]; c=[x for x in r if x.get("key")=="wharf/ci-runners" and "fit" in x]; print(c[-1]["fit"], c[-1]["tried"])' "$LC/reef.jsonl")" "5 False" "  fit's exit 5 is no tried change (the host's cooldown is the run step's alone)"
has "$(python3 "$RF" log 2>&1)" "kept, every runner busy" "  reef log names it, never FAILED"
rm -f "$LC/reef.jsonl"; : > "$T/calls"; printf '{"up": 9}' > "$T/ci.json"
printf '{"wharf-runs/run-cap": {"host-a": 3}}' > "$T/limits.json"
out=$(STUB_CI_FAIL=1 python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$(cat "$T/calls")" "limit set wharf-runs/run-cap host-a:2" "a ci stop that failed over ssh: the step CI took is made instead"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]; c=[x for x in r if x.get("key")=="wharf/ci-runners" and "fit" in x]; print(c[-1]["fit"], c[-1]["tried"])' "$LC/reef.jsonl")" "1 False" "  and the failed ci move is no tried change (a clamp failing each sweep never holds the run cap)"
rm -f "$LC/reef.jsonl"; : > "$T/calls"; printf '{"up": 9}' > "$T/ci.json"; cap 0
out=$(python3 "$RF" apply --row "$T/row.json" 2>&1)
has "$out" "change wharf/ci-runners 9 → 8" "the run cap paused: the ci sail goes on"
has "$out" "the run cap is 0: starts are paused here; reef holds it" "  beside the run cap's hold"
hasnt "$(cat "$T/calls")" "limit set" "  which is not written"
python3 - "$LC/reef.jsonl" "$T/row.json" <<'PY'
import json, sys, time
now = int(time.time())
d = json.load(open(sys.argv[2])); d["history"] = [[now - 300 * i, 2.9, 60.0, 0.0] for i in range(3)]; json.dump(d, open(sys.argv[2], "w"))
open(sys.argv[1], "w").write(json.dumps({"at": now - 1080, "host": "host-a", "key": "wharf-runs/run-cap", "to": 0, "seen": 0,
                                         "tried": True, "range": "1-4", "mode": "on"}) + "\n")
PY
has "$(python3 "$RF" plan --row "$T/row.json" 2>&1)" "reef holds it; held: the last change was 18 min ago" "  the ci sail's cooldown named beside the pause"
# a pause first seen in the turn that clamps the ci count: recorded all the same, or the resume would read as reef's own value
printf '%s\n' "{\"at\": $(( $(date +%s) - 7200 )), \"host\": \"host-a\", \"key\": \"wharf-runs/run-cap\", \"from\": 4, \"to\": 3, \"done\": true, \"mode\": \"on\"}" > "$LC/reef.jsonl"
line "host-a:mode=on,run=1-4,ci=1-4"; printf '{"up": 9}' > "$T/ci.json"
has "$(python3 "$RF" apply --row "$T/row.json" 2>&1)" "change wharf/ci-runners 9 → 4" "a pause beside a ci count out of range: the count clamped"
has "$(cat "$LC/reef.jsonl")" '"seen": 0' "  and the pause recorded as the owner's"
cap 3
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
line "host-b:mode=on,run=1-4"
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
