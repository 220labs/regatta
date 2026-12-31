#!/usr/bin/env bash
# lighthouse's bin/drain (account-drain S1, docs/account-drain-2026-11-25.md): the recorder's desk guard, a row per
# account per desk sample (two registry rows on one login share it), the reset rows (scheduled, a vendor's refresh,
# fixed or rolling from two passes), the budgets file's hash, and `drain report`'s four goals from drain.jsonl, the
# limit history, the registry's git log and the run logs. drain is driven in-process (the core's tool() answers a
# stub `hosts`; the clock is FAKE_NOW). Scratch HOME and config dir; every name made up (logins acct-*, hosts alpha, beta).
#   bash modules/lighthouse/tests/drain.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_UNATTENDED LIGHTHOUSE_DESK REGATTA_HOME ACCOUNTS_FILE ACCOUNT_BUDGETS
C="$(cd "$(dirname "$0")/.." && pwd)"; DR="$C/bin/drain"
T=$(mktemp -d); trap '[ -n "${DRAIN_KEEP:-}" ] || rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export HOME="$T/hm" REGATTA_CONFIG="$T/config"
mkdir -p "$HOME" "$(cfg_own regatta)" "$(cfg_own lighthouse)" "$T/logs" "$T/tools" "$T/overlay/settings"
printf '%s\n' "$T/logs" > "$(cfg_own regatta/log-dir)"
fails=0
# local has(): matches output text and clips its failure diagnostic (shared has reads a file).
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:400}]"; fails=$((fails+1));; esac; }
HOSTNAME_=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import common; print(common.host_name())' "$C/lib")

cat > "$T/drive.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
from pathlib import Path
loader = importlib.machinery.SourceFileLoader("drain", sys.argv[1])
spec = importlib.util.spec_from_loader("drain", loader)
drain = importlib.util.module_from_spec(spec)
loader.exec_module(drain)
tools = Path(sys.argv[2])
drain.common.tool = lambda name: (tools / name) if (tools / name).is_file() else None
if os.environ.get("FAKE_NOW"):
    drain.time.time = lambda: float(os.environ["FAKE_NOW"])
sys.exit(drain.main(sys.argv[3:]))
PY
drn() { python3 "$T/drive.py" "$DR" "$T/tools" "$@"; }
# hosts read: alpha runs one build on acct-lend and two on acct-twin (one login), with two confined runs counted bare;
# beta's runs did not read
cat > "$T/tools/hosts" <<'SH'
#!/bin/sh
printf '%s\n' '{"hosts": {"alpha": {"runs": [{"login": "acct-lend"}, {"login": "acct-twin"}, {"login": "acct-twin"}, {"login": "acct-open"}], "fence": {"confined": 2}}, "beta": {"runs": null, "fence": {"unreadable": true}}}}'
SH
chmod +x "$T/tools/hosts"
# the registry, in a git checkout as the overlay keeps it, linked from the config dir
cat > "$T/overlay/settings/accounts.json" <<'EOF'
{"accounts": [{"label": "acct-prim", "primary": true}, {"label": "acct-open"}, {"label": "acct-lend", "rules": {"week_lend_hard_max": 20}},
 {"label": "acct-twin"}, {"label": "acct-codex", "provider": "codex"}]}
EOF
ln -s "$T/overlay/settings/accounts.json" "$(cfg_own lighthouse/accounts.json)"
printf '%s\n' '{"_note": "the owner, 2026-11-01", "acct-open": {"week_hard_max": 75}}' > "$(cfg_own lighthouse/budgets.json)"

R=1800000000     # a week reset of acct-open (and acct-prim), a fixed point of the suite's clock
# ops ROW AS_OF '<weeks JSON>': one desk row appended to ops.jsonl
row() { python3 -c 'import json,sys; print(json.dumps({"as_of": float(sys.argv[1]), "weeks": json.loads(sys.argv[2])}))' "$1" "$2" >> "$T/logs/ops.jsonl"; }
# a login's week entry: LABEL WEEK RESETS SAMPLED [extra JSON fields]
wk() { python3 -c 'import json,sys
d = {"weekly": None if sys.argv[2] == "-" else float(sys.argv[2]), "weekly_resets": None if sys.argv[3] == "-" else float(sys.argv[3]),
     "sampled": float(sys.argv[4]), "provider": "claude", "eligible": True}
d.update(json.loads(sys.argv[5]) if len(sys.argv) > 5 else {})
print(json.dumps({sys.argv[1]: d})[1:-1])' "$@"; }
rec() { FAKE_NOW="$1" drn record > "$T/out" 2>&1; }
rows() { python3 -c 'import json,sys
for l in open(sys.argv[1]):
    r = json.loads(l)
    if all(str(r.get(k)) == v for k, v in (a.split("=", 1) for a in sys.argv[2].split(",") if a)):
        print(" ".join(str(r.get(f)) for f in sys.argv[3].split(",")))' "$T/logs/drain.jsonl" "$1" "$2"; }

echo "drain record: the desk's job only, on the ops host"
t=$((R - 7200))
row "$t" "{$(wk acct-open 88 $R $t), $(wk acct-prim 90 $R $((R - 12 * 3600)) '{"primary": true}'), $(wk acct-lend 70 $((R + 86400)) $t), $(wk acct-twin 70 - $t '{"same_as": "acct-lend", "eligible": false}'), $(wk acct-codex 20 $((R + 3 * 86400)) $t '{"provider": "codex"}')}"
rec "$t"; check "$?" "2" "outside the desk's job: refused"
has "$(cat "$T/out")" "not the desk's job" "…saying ops sample runs it"
check "$(test -e "$T/logs/drain.jsonl" && echo there || echo absent)" "absent" "…nothing written"
export LIGHTHOUSE_DESK=1
CLAUDE_CODE_SESSION_ID=s-1 FAKE_NOW="$t" drn record > "$T/out" 2>&1; check "$?" "2" "a session never records, the marker set or not"
has "$(cat "$T/out")" "a session never records" "…saying so"
rec "$t"; check "$?" "2" "no lighthouse/ops-host: refused"
echo other-host > "$(cfg_own lighthouse/ops-host)"
rec "$t"; check "$?" "2" "another host than the ops host: refused"
has "$(cat "$T/out")" "not lighthouse/ops-host's other-host" "…naming the ops host"
printf '{"repos": {}, "roles": {"desk": ["other-host"]}}\n' > "$T/roles.json"; echo "$HOSTNAME_" > "$(cfg_own lighthouse/ops-host)"
CLAUDE_REPOS_JSON="$T/roles.json" rec "$t"; check "$?" "2" "the registry's role desk names another host, lighthouse/ops-host this one: refused"
has "$(cat "$T/out")" "not roles.desk's other-host" "…naming the line, not the key"
printf '{"repos": {}, "roles": {"desk": ["%s"]}}\n' "$HOSTNAME_" > "$T/roles.json"; echo other-host > "$(cfg_own lighthouse/ops-host)"
CLAUDE_REPOS_JSON="$T/roles.json" rec $((t + 1800)); check "$?" "3" "…and the other way round: the line's home records (here: a desk row too old, exit 3)"
echo "$HOSTNAME_" > "$(cfg_own lighthouse/ops-host)"
rec $((t + 1800)); check "$?" "3" "a desk row 30 min old is no sample of now: exit 3"
check "$(test -e "$T/logs/drain.jsonl" && echo there || echo absent)" "absent" "…nothing written"
FAKE_NOW="$t" drn record --print > "$T/out" 2>&1; check "$?" "0" "--print: the rows, anywhere"
check "$(test -e "$T/logs/drain.jsonl" && echo there || echo absent) $(grep -c '"kind": "account"' "$T/out")" "absent 4" "…printed, nothing written"

echo "drain record: a row per account per sample"
rec "$t"; check "$?" "0" "the desk's job on the ops host: recorded"
has "$(cat "$T/out")" "4 accounts, 0 resets; runs unread on beta" "…its line: the accounts, the resets, a host whose runs did not read"
check "$(rows kind=sample budgets,confined,accounts | awk '{print length($1), $2, $3}')" "16 2 4" "the sample row: the budgets file's 16-hex hash, the fleet's confined runs counted bare"
check "$(rows kind=account account | tr '\n' ' ')" "acct-codex acct-lend acct-open acct-prim " "one row per account: acct-twin's login is acct-lend's"
check "$(rows kind=account,account=acct-lend labels,runs,lend,eligible)" "['acct-lend', 'acct-twin'] 3 True True" \
  "…two registry rows on one login share its record: both labels, their runs summed, the lend bar from the registry's rules"
check "$(rows kind=account,account=acct-prim primary,lend,runs) $(rows kind=account,account=acct-open runs,week,week_resets)" "True False 0 1 88.0 $R.0" \
  "…the primary marked, the runs per login from the hosts rows, the week and its reset"
rec "$t"; check "$?$(grep -c . "$T/logs/drain.jsonl")" "05" "the same desk row twice: recorded once"

echo "drain record: a reset row when a reset passes"
t2=$((R - 3600 * 10))   # acct-prim stood spent from 10 h before its reset
t3=$((R - 1800))
row "$t3" "{$(wk acct-open 96 $R $t3 '{"eligible": false}'), $(wk acct-prim 100 $R $t2 '{"primary": true}'), $(wk acct-lend 80 $((R + 86400)) $t3), $(wk acct-codex 60 $((R + 3 * 86400)) $t3 '{"provider": "codex"}')}"
rec "$t3"
t4=$((R + 900))   # past the reset: the cached readings rolled to 0, their reset unknown, read before it
row "$t4" "{$(wk acct-open 0 - $t3), $(wk acct-prim 0 - $t2 '{"primary": true}'), $(wk acct-lend 81 $((R + 86400)) $t4), $(wk acct-codex 10 $((R + 3 * 86400)) $t4 '{"provider": "codex"}')}"
rec "$t4"; has "$(cat "$T/out")" "4 accounts, 3 resets" "the sample past the reset: three resets"
check "$(rows kind=reset,account=acct-open window,cause,last,read_before_h,waste,spent_h,pattern)" "week scheduled 96.0 0.5 4.0 0.0 None" \
  "acct-open: the last reading, its age at the reset, the waste; one pass, no pattern yet"
check "$(rows kind=reset,account=acct-prim last,read_before_h,waste,spent_h)" "100.0 10.0 0.0 10.0" "acct-prim: spent, and the 10 h it stood spent"
check "$(rows kind=reset,account=acct-codex window,cause,last,waste)" "week vendor 60.0 40.0" \
  "acct-codex fell 50 points three days before its reset: the vendor's refresh, told apart"
check "$(rows kind=reset,account=acct-lend window)" "" "acct-lend's reset is a day ahead: none"
t5=$((R + 3600))
row "$t5" "{$(wk acct-open 2 $((R + 7 * 86400)) $t5), $(wk acct-prim 1 $((R + 7 * 86400)) $t5 '{"primary": true}'), $(wk acct-lend 82 $((R + 86400)) $t5), $(wk acct-codex 11 $((R + 3 * 86400)) $t5 '{"provider": "codex"}')}"
rec "$t5"; check "$(rows kind=reset window | wc -l | tr -d ' ')" "3" "a fresh reading after the reset opens the new week: no second reset"

echo "drain record: fixed or rolling, from two passes of a reset"
t6=$((R + 7 * 86400 - 600))
row "$t6" "{$(wk acct-open 99 $((R + 7 * 86400)) $t6), $(wk acct-prim 97 $((R + 7 * 86400)) $t6 '{"primary": true}'), $(wk acct-lend 99 $((R + 8 * 86400)) $t6), $(wk acct-codex 40 $((R + 3 * 86400)) $t6 '{"provider": "codex"}')}"
rec "$t6"
t7=$((R + 7 * 86400 + 600))
row "$t7" "{$(wk acct-open 1 $((R + 14 * 86400)) $t7), $(wk acct-prim 0 $((R + 14 * 86400)) $t7 '{"primary": true}'), $(wk acct-lend 99 $((R + 8 * 86400)) $t6), $(wk acct-codex 0 $((R + 11 * 86400 + 30000)) $t7 '{"provider": "codex"}')}"
rec "$t7"
check "$(rows kind=reset,account=acct-open,at=$t7.0 cause,pattern,waste,read_before_h)" "scheduled fixed 1.0 0.2" "acct-open's second pass a week after the first: fixed"
t8=$((R + 11 * 86400 + 30000 + 600))
row "$t8" "{$(wk acct-codex 0 - $t7 '{"provider": "codex"}'), $(wk acct-lend 99 $((R + 15 * 86400)) $t8)}"
rec "$t8"
row $((t8 + 900)) "{$(wk acct-codex 3 $((R + 20 * 86400)) $((t8 + 900)) '{"provider": "codex"}')}"
rec $((t8 + 900))
t9=$((R + 20 * 86400 + 600))
row "$t9" "{$(wk acct-codex 50 - $((t8 + 900)) '{"provider": "codex"}')}"
rec "$t9"
check "$(rows kind=reset,account=acct-codex,cause=scheduled pattern | tr '\n' ' ')" "None rolling rolling " \
  "acct-codex's passes 8 and 8.7 days apart: rolling (its first pass had no pattern yet)"

check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("drain", sys.argv[1]); d=u.module_from_spec(u.spec_from_loader("drain", l)); l.exec_module(d); print(d.pattern([0, 36300], 18000), d.pattern([0, 37800], 18000), d.pattern([0, 7 * 86400 + 3000], 7 * 86400))' "$DR")" \
  "fixed rolling fixed" "a 5-hour window's two passes 10.1 h apart: fixed; 10.5 h: rolling (10 minutes' tolerance under a day, an hour for a week)"
echo "drain record: Antigravity's buckets, each a window of its own"
b1=$((R + 21 * 86400))
# Orca's card: each bucket its win, family and length; agy's own probe: {w, percent, resets}, a spent daily one marked
ORCA='{"provider": "antigravity", "buckets": [{"win": "week", "family": "Gemini", "window_s": 604800, "percent": %s, "resets": %s}, {"win": "week", "family": "Claude", "window_s": 604800, "percent": %s, "resets": %s}, {"w": "seven_day", "percent": 80, "resets": %s}]}'
row "$b1" "{$(wk acct-agy 80 $((b1 + 7200)) $b1 "$(printf "$ORCA" 80 $((b1 + 7200)) 30 $((b1 + 4 * 86400)) $((b1 + 7200)))")}"
rec "$b1"
row $((b1 + 7800)) "{$(wk acct-agy 30 $((b1 + 4 * 86400)) $((b1 + 7700)) "$(printf "$ORCA" 0 null 31 $((b1 + 4 * 86400)) null)")}"
rec $((b1 + 7800))
check "$(rows kind=reset,account=acct-agy window,cause,last | sort | tr '\n' ' ')" "bucket:week:Gemini scheduled 80 week scheduled 80.0 " \
  "a named bucket's reset passes on its own; the week (its highest bucket) passes with it, the Claude bucket stays; agy's unnamed copy of the week makes no window"

echo "drain record: the budgets file's hash, so a hand change is a row"
n0=$(rows kind=budgets labels | wc -l | tr -d ' ')
printf '%s\n' '{"_note": "the owner, 2026-11-02: a new word", "acct-open": {"week_hard_max": 75}}' > "$(cfg_own lighthouse/budgets.json)"
row $((b1 + 8700)) "{$(wk acct-open 5 $((R + 28 * 86400)) $((b1 + 8700)))}"; rec $((b1 + 8700))
check "$n0 $(rows kind=budgets labels | wc -l | tr -d ' ')" "0 0" "a note's change alone is no change of a row"
printf '%s\n' '{"_note": "x", "acct-open": {"week_hard_max": 80}, "acct-lend": {"week_lend_hard_max": 25}}' > "$(cfg_own lighthouse/budgets.json)"
row $((b1 + 9600)) "{$(wk acct-open 5 $((R + 28 * 86400)) $((b1 + 9600)))}"; rec $((b1 + 9600))
check "$(rows kind=budgets labels)" "['acct-lend', 'acct-open']" "a row raised and one added: a budgets row naming both"
has "$(cat "$T/out")" "the budgets file changed" "…said on the job's line"
cp "$(cfg_own lighthouse/budgets.json)" "$(cfg_own lighthouse/.budgets.json.last)"
mkdir -p "$T/drive"; mv "$(cfg_own lighthouse/budgets.json)" "$T/drive/budgets.json"; ln -s "$T/drive/budgets.json" "$(cfg_own lighthouse/budgets.json)"
printf '%s\n' '{"acct-open": {"week_hard_max": 1}}' > "$T/drive/budgets.json"   # what the drive holds is never read
row $((b1 + 10500)) "{$(wk acct-open 5 $((R + 28 * 86400)) $((b1 + 10500)))}"; REGATTA_DRIVE_ROOTS="$T/drive" rec $((b1 + 10500))
check "$(rows kind=sample,at=$((b1 + 10500)).0 budgets_why) $(rows kind=budgets labels | wc -l | tr -d ' ')" "None 1" \
  "a link into a drive is read through its local copy, never opened: the same rows, no change"
row $((b1 + 10600)) "{$(wk acct-open 5 $((R + 28 * 86400)) $((b1 + 10600)))}"; rec $((b1 + 10600))
check "$(rows kind=budgets labels | tail -n 1)" "['acct-lend', 'acct-open']" "…a link elsewhere reads as itself: its change is a row"

echo "drain report: the four goals"
NOW=$((b1 + 10800))
# G2's sources: the limit history (three edits of one word, a reef move, a key no budget names, one more move later)
mkdir -p "$T/hm/.local/state/regatta"
python3 - "$T/hm/.local/state/regatta/limits.jsonl" "$NOW" <<'PY'
import datetime, json, sys
now = float(sys.argv[2])
def at(dt): return datetime.datetime.fromtimestamp(now - dt, datetime.timezone.utc).isoformat()
rows = [("lighthouse/week-hard-max", "acct-open:90", "the owner's word", "s-1", 3 * 86400),
        ("wharf-runs/builder-odds", "codex:4", "the owner's word", "s-1", 3 * 86400 - 600),
        ("wharf-runs/builder-odds-size", "x", "the owner's word", "s-1", 3 * 86400 - 1200),
        ("lighthouse/week-soft-max", "acct-open:60", "the owner's word", "s-1", 3 * 86400 - 1500),
        ("wharf-runs/run-cap", "2", "reef: load", None, 86400),
        ("wharf-runs/run-cap", "3", "a cap", "s-2", 86400),
        ("lighthouse/window-hard-max", "acct-lend:80", "another", "s-3", 3600),
        ("lighthouse/week-hard-max", "acct-open:99", "too old", "s-4", 40 * 86400)]
with open(sys.argv[1], "w") as f:
    for key, new, why, ses, dt in rows:
        f.write(json.dumps({"at": at(dt), "key": key, "new": new, "why": why, "session": ses, "host": "alpha"}) + "\n")
PY
# the registry's log: one commit reorders the walk, one changes a bar, one is older than the window
GE=$(printf '%s@%s' t example.invalid)   # built, so the publish gate's address scan reads no literal one
G() { git -C "$T/overlay" -c user.name=t -c user.email="$GE" "$@"; }
G init -q; G add -A; GIT_COMMITTER_DATE="@$((NOW - 40 * 86400)) +0000" G commit -q -m start
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["accounts"][1], d["accounts"][2] = d["accounts"][2], d["accounts"][1]; json.dump(d, open(p, "w"))' "$T/overlay/settings/accounts.json"
GIT_COMMITTER_DATE="@$((NOW - 2 * 86400)) +0000" G commit -q -am "walk"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["accounts"][0]["rules"] = {"week_hard_max": 90}; json.dump(d, open(p, "w"))' "$T/overlay/settings/accounts.json"
GIT_COMMITTER_DATE="@$((NOW - 86400)) +0000" G commit -q -am "a bar"
# G3's source: this host's run logs
L="$T/hm/Library/Logs/claude-weekly"; mkdir -p "$L"
d=$(python3 -c 'import time,sys; print(time.strftime("%Y-%m-%d", time.localtime(float(sys.argv[1]) - 86400)))' "$NOW")
old=$(python3 -c 'import time,sys; print(time.strftime("%Y-%m-%d", time.localtime(float(sys.argv[1]) - 40 * 86400)))' "$NOW")
printf '10:00:00 session ab hit a usage limit (You%sve hit your weekly limit · resets 3pm): --requeue x\n' "'" > "$L/$d-dispatch-alpha-step.log"
printf '10:00:15 session ab hit a usage limit (You%sve hit your weekly limit · resets 3pm): --requeue x\n' "'" >> "$L/$d-dispatch-alpha-step.log"
printf '10:00:00 session cd hit a usage limit (You%sve hit your session limit): --requeue x\n' "'" >> "$L/$d-dispatch-alpha-step.log"
printf '10:00:00 session ab hit a usage limit (You%sve hit your weekly limit): --requeue x\n' "'" > "$L/$d-dispatch-finish-alpha.log"
printf '10:00:00 session ab hit a usage limit (You%sve hit your weekly limit): --requeue x\n' "'" > "$L/$old-dispatch-beta.log"
printf '%sT10:00 run r1 claude/x/y launched\n%sT11:00 run r2 claude/x/z stopped gate=no-landing account=acct-open — You%sve hit your session limit\n' "$d" "$d" "'" > "$L/autofinish-$d.log"
size=$(wc -c < "$T/logs/drain.jsonl")
CLAUDE_CODE_SESSION_ID=s-9 drn report --json --days 30 --now "$NOW" > "$T/rep.json" 2>&1; check "$?" "0" "drain report --json, in a session: read-only, anywhere"
check "$(wc -c < "$T/logs/drain.jsonl")" "$size" "…drain.jsonl untouched"
j() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))
for k in sys.argv[2].split("."): d = d[int(k)] if isinstance(d, list) else d[k]
print(d)' "$T/rep.json" "$1"; }
python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))
for x in d["g1"]["resets"]: print(x["account"], x["class"], x["waste"], x["target"], x["met"], x["upper_bound"], x["pattern"])' "$T/rep.json" > "$T/g1"
check "$(grep -c . "$T/g1") $(j g1.judged) $(j g1.missed) $(j g1.over_5)" "13 6 3 7" \
  "G1: thirteen scheduled week resets (two of logins the desk row stopped listing), the open and lend rows' six judged, three missed"
has "$(cat "$T/g1")" "acct-open open 4.0 2 False False None" "…acct-open's first week: 4 points over its target of 2, missed"
has "$(cat "$T/g1")" "acct-prim primary 0.0 None None True None" "…the primary untargeted; a last reading 10 h old bounds its waste from above"
has "$(cat "$T/g1")" "acct-codex provisional 100.0 None None True rolling" "…Codex provisional, its rolling week said"
has "$(cat "$T/g1")" "acct-open open 99.0 2 False True fixed" "…a week the desk never sampled reads its last reading, a bound, and misses"
has "$(cat "$T/g1")" "acct-lend lend 18.0 5 False True None" "…a lend row judged against 5: 18 missed"
has "$(cat "$T/g1")" "acct-lend lend 1.0 5 True True fixed" "…1 met"
check "$(j g1.vendor_refreshes.0.account) $(j g1.vendor_refreshes.0.cause)" "acct-codex vendor" "…the vendor's refresh left out of the waste, listed apart"
check "$(j g2.limit_moves) $(j g2.budgets_changes) $(j g2.walk_moves) $(j g2.registry_other) $(j g2.total)" "2 1 1 1 4" \
  "G2: two limit moves (three edits in 25 min are one; reef's, a run cap's and an old one left out), the two budgets changes 17 min apart one move, one walk move"
check "$(j g2.per_week) $(j g2.met)" "0.9 True" "…per week, against 3"
check "$(j g3.builds) $(j g3.landings) $(j g3.total)" "2 1 3" "G3: two builds re-queued (session ab's retry counted once), one landing stopped (a finish's dispatch log and an old day left out)"
check "$(j g3.own_refused_while_lent)" "0" "…own work refused on a lend row while loans stood: S4's starved rows, none here"
check "$(j g4.samples) $(j g4.dry_samples) $(j g4.hours_per_week)" "11 2 30.5" "G4: two of eleven samples with no open Claude login eligible (samples with no Claude login not counted)"
check "$(j g4.met)" "None" "G4 gives no verdict while its today was counted by another rule (dry_hours.py, no lend bars)"
drn report --days 30 --now "$NOW" > "$T/out" 2>&1
has "$(cat "$T/out")" "G1 week points unspent at a reset" "the readable report: G1"
has "$(cat "$T/out")" "G2 hand moves a week (≤ 3): 0.9" "…G2"
has "$(cat "$T/out")" "G3 runs stopped on a usage limit a week (≤ 5)" "…G3"
has "$(cat "$T/out")" "G4 hours a week no open login could take a build (today 28): 30.5 h" "…G4"
has "$(cat "$T/out")" "waste ≤ 0.0" "…a reading older than 6 h at its reset marked as a bound"
rm -f "$T/logs/drain.jsonl"
drn report --json --now "$NOW" > "$T/rep.json" 2>&1; check "$?$(j g4.hours_per_week) $(j g1.judged)" "0None 0" "no record yet: the report says unmeasured, never a zero"

echo "drain record: a period's end read around its reset (step, in-process)"
cat > "$T/step.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("drain", sys.argv[1])
d = importlib.util.module_from_spec(importlib.util.spec_from_loader("drain", loader))
loader.exec_module(d)
R, H, DAY = 1800000000, 3600, 86400
def acc(week, resets, sampled, **kw):
    return dict({"week": week, "week_resets": resets, "sampled": sampled}, **kw)
def wk(rows):
    return [(r["window"], r["cause"], r["last"], r["reset_at"], r["read_before_h"], r["waste"], r["spent_h"]) for r in rows]
case = sys.argv[2]
st = {}
if case == "early":        # a fall read 20 min before its reset, carrying the next week's reset
    d.step(st, acc(80, R, R - 3 * H), R - 2 * H)
    a = wk(d.step(st, acc(2, R + 7 * DAY, R - 20 * 60), R - 15 * 60))
    b = wk(d.step(st, acc(2, R + 7 * DAY, R - 20 * 60), R + 15 * 60))
    print(a, b, st["week"]["resets"] == R + 7 * DAY)
elif case == "early-noreset":   # the same fall with no reset on the reading
    d.step(st, acc(80, R, R - 3 * H), R - 2 * H)
    print(wk(d.step(st, acc(2, None, R - 20 * 60), R - 15 * 60)), wk(d.step(st, acc(2, None, R - 20 * 60), R + 15 * 60)))
elif case == "rolled":     # account's rolled() zeroes the cached figure at its own clock, the same sampled
    d.step(st, acc(60, R, R - 3 * H), R - 2 * H)
    a = wk(d.step(st, acc(0, None, R - 3 * H), R - 3))
    print(a, st["week"]["last"], wk(d.step(st, acc(0, None, R - 3 * H), R + 900)))
elif case == "vendor":     # spent from Monday, refreshed and read on Wednesday, the reset on Saturday
    d.step(st, acc(100, R + 5 * DAY, R), R)
    print(wk(d.step(st, acc(5, R + 5 * DAY, R + 2 * DAY), R + 2 * DAY + 60)))
elif case == "stale":      # a named bucket's stale cache after its pass is the old period's
    b = lambda pct, rs: {"buckets": [{"win": "week", "family": "Gemini", "window_s": 7 * DAY, "percent": pct, "resets": rs}]}
    d.step(st, acc(None, None, R - 2 * H, **b(80, R)), R - H)
    a = wk(d.step(st, acc(None, None, R - 2 * H, **b(80, R)), R + 60))
    c = wk(d.step(st, acc(None, None, R - 2 * H, **b(80, R)), R + 960))
    e = wk(d.step(st, acc(None, None, R + 1800, **b(5, R + 7 * DAY)), R + 1860))
    print([x[:3] for x in a], c, e, st["bucket:week:Gemini"]["last"])
elif case == "unlisted":   # agy's spent daily bucket, then not listed once it is not spent
    d.step(st, acc(10, R + 3 * DAY, R - H, buckets=[{"w": "five_hour", "percent": 100, "resets": R, "daily": True}]), R - H)
    a = wk(d.step(st, acc(11, R + 3 * DAY, R - 600), R - 300))
    b = wk(d.step(st, acc(11, R + 3 * DAY, R + 600), R + 900))
    print(a, [x[:4] for x in b], st["bucket:daily"].get("span"))
elif case == "absent":     # an account the row stops listing still ends its periods
    state = {"accounts": {}}
    row = lambda t, weeks: {"as_of": t, "weeks": weeks}
    d.build(row(R - H, {"acct-gone": {"weekly": 97, "weekly_resets": R, "sampled": R - H, "provider": "claude"}}), state, {}, 0, None, {}, None, set())
    out = d.build(row(R + 900, {}), state, {}, 0, None, {}, None, set())
    print([(r["account"], r["window"], r["cause"], r["last"]) for r in out if r["kind"] == "reset"])
elif case == "over100":
    d.step(st, acc(104, R, R - H), R - H)
    print(wk(d.step(st, acc(104, None, R - H), R + 60))[0][5])
elif case == "star":       # a budgets `*` row that is no object: no crash, no lend
    print(sorted(d.lend_labels({"*": 5})[0]), sorted(d.lend_labels({"*": "lend_max"})[0]), sorted(d.lend_labels({"*": {"lend_max": 1}})[0]))
elif case == "g4":         # an open row signed in to a lend row's login takes builds: no dry sample
    w = {"acct-a": {"weekly": 100, "eligible": False, "provider": "claude"},
         "acct-nb": {"weekly": 50, "eligible": True, "provider": "claude"},
         "acct-b": {"weekly": 50, "eligible": True, "provider": "claude", "same_as": "acct-nb"}}
    accs = d.accounts_of(w, {}, {"acct-nb"})
    rows = [dict(a, kind="account", at=1, account=k) for k, a in accs.items()]
    w2 = dict(w, **{"acct-b": dict(w["acct-b"], eligible=False)})
    rows += [dict(a, kind="account", at=2, account=k) for k, a in d.accounts_of(w2, {}, {"acct-nb"}).items()]
    print(sorted(accs), accs["acct-b"]["lend"], accs["acct-b"]["open_eligible"], d.g4(rows)["dry_samples"], d.g4(rows)["samples"])
elif case == "flip":       # the walk reordered: the other row of a shared login keeps it now
    state = {"accounts": {}}
    def build(t, keeper, other, week, sampled):
        w = {keeper: {"weekly": week, "weekly_resets": R, "sampled": sampled, "provider": "claude"},
             other: {"weekly": week, "weekly_resets": R, "sampled": sampled, "provider": "claude", "same_as": keeper}}
        return d.build({"as_of": t, "weeks": w}, state, {}, 0, None, {}, None, set())
    build(R - 2 * DAY, "acct-nb", "acct-b1", 40, R - 2 * DAY)
    build(R - H, "acct-b1", "acct-nb", 97, R - H)
    out = build(R + 900, "acct-b1", "acct-nb", 1, R + 600)
    print([(r["account"], r["window"], r["last"]) for r in out if r["kind"] == "reset"])
elif case in ("park", "add"):   # the first-named row of a shared login parked and back; a row added before it
    state = {"accounts": {}}
    def build(t, weeks):
        return d.build({"as_of": t, "weeks": weeks}, state, {}, 0, None, {}, None, set())
    def row(week, sampled, same_as=None):
        return dict({"weekly": week, "weekly_resets": R, "sampled": sampled, "provider": "claude"}, **({"same_as": same_as} if same_as else {}))
    keys = []
    if case == "park":
        keys.append(sorted(a["account"] for a in build(R - 3 * DAY, {"acct-b1": row(40, R - 3 * DAY), "acct-nb": row(40, R - 3 * DAY, "acct-b1")}) if a["kind"] == "account"))
        keys.append(sorted(a["account"] for a in build(R - 2 * DAY, {"acct-nb": row(60, R - 2 * DAY)}) if a["kind"] == "account"))
        keys.append(sorted(a["account"] for a in build(R - DAY, {"acct-b1": row(90, R - DAY, "acct-nb"), "acct-nb": row(90, R - DAY)}) if a["kind"] == "account"))
        out = build(R + 900, {"acct-nb": row(1, R + 600)})
    else:
        keys.append(sorted(a["account"] for a in build(R - 3 * DAY, {"acct-nb1": row(70, R - 3 * DAY)}) if a["kind"] == "account"))
        keys.append(sorted(a["account"] for a in build(R - 2 * H, {"acct-b1": row(98, R - 2 * H, "acct-nb1"), "acct-nb1": row(98, R - 2 * H)}) if a["kind"] == "account"))
        out = build(R + 900, {"acct-b1": row(1, R + 600, "acct-nb1"), "acct-nb1": row(1, R + 600)})
    print(keys, [(r["account"], r["last"]) for r in out if r["kind"] == "reset"])
elif case == "straddle":   # a row stamped just before the reset reads, after a desk gap, a cache rolled to 0
    d.step(st, acc(70, R, R - 5 * H), R - 5 * H)
    a = wk(d.step(st, acc(0, None, R - 2 * H), R - 10))
    print([x[:3] for x in a], wk(d.step(st, acc(0, None, R - 2 * H), R + 900)))
elif case == "daily-stand-in":   # agy's spent daily bucket written as the 5-hour figure is no 5-hour reset
    a = dict(acc(10, R + 3 * DAY, R - 2 * H), five_hour=40, five_hour_resets=R)
    d.step(st, a, R - 2 * H)
    spent = dict(acc(10, R + 3 * DAY, R - H), five_hour=100, five_hour_resets=R + 20 * H,
                 buckets=[{"w": "five_hour", "percent": 100, "resets": R + 20 * H, "daily": True}])
    b = wk(d.step(st, spent, R - H + 60))
    c = wk(d.step(st, dict(spent, sampled=R + 600), R + 900))
    print(b, [x[:4] for x in c])
elif case == "refresh-noreset":   # a refresh whose reading carries no reset time keeps the reset still ahead
    d.step(st, acc(90, R, R - 5 * DAY), R - 5 * DAY)
    a = wk(d.step(st, acc(0, None, R - 3 * DAY), R - 3 * DAY + 60))
    d.step(st, acc(30, None, R - DAY), R - DAY + 60)
    b = wk(d.step(st, acc(30, None, R - DAY), R + 900))
    print([x[:2] for x in a], [x[:4] for x in b])
elif case == "after-reset":   # a reading taken after the reset in a sample stamped before it is the next week's
    d.step(st, acc(10, R, R - 3 * H), R - 2 * H)
    a = wk(d.step(st, acc(3, None, R + 60), R - 30))
    print([x[:3] for x in a], st["week"]["last"], wk(d.step(st, acc(3, None, R + 60), R + 900)))
elif case == "top-swap":   # agy's week: a lower bucket with a later reset becomes the highest, two days out
    d.step(st, acc(12.2, R, R - 3 * DAY), R - 3 * DAY)
    a = wk(d.step(st, acc(12.1, R + 4 * DAY, R - 2 * DAY), R - 2 * DAY + 60))
    print(a, st["week"]["resets"] == R + 4 * DAY)
elif case == "refresh-early-week":   # a Claude refresh two days out whose new reset is the refresh plus a week
    d.step(st, acc(70, R, R - 3 * DAY), R - 3 * DAY)
    print([x[:2] for x in wk(d.step(st, acc(0, R + 5 * DAY, R - 2 * DAY), R - 2 * DAY + 60))])
elif case == "spent-spans":   # spent an hour, then below 100 until the reset: the hour it stood spent
    d.step(st, acc(100, R, R - 5 * DAY), R - 5 * DAY)
    d.step(st, acc(99, R, R - 5 * DAY + H), R - 5 * DAY + H)
    d.step(st, acc(100, R, R - 2 * H), R - 2 * H)
    print(wk(d.step(st, acc(100, None, R - 2 * H), R + 60))[0][6])
elif case == "class":      # each reset row judged by its account's class at record time; none known is untargeted
    state = {"accounts": {}}
    d.build({"as_of": R - H, "weeks": {"acct-cx": {"weekly": 40, "weekly_resets": R, "sampled": R - H, "provider": "codex"}}},
            state, {}, 0, None, {}, None, set())
    out = d.build({"as_of": R + 900, "weeks": {}}, state, {}, 0, None, {}, None, set())
    rows = [r for r in out if r["kind"] == "reset"]
    g = d.g1(rows)
    bare = d.g1([{"kind": "reset", "account": "acct-x", "window": "week", "cause": "scheduled", "waste": 50}])
    print(rows[0]["class"], g["judged"], bare["resets"][0]["class"], bare["judged"])
elif case == "rolled-from":   # the last refresh before the reset first reaches a desk row after it, rolled to 0
    d.step(st, acc(90, R, R - 40 * 60), R - 35 * 60)
    d.step(st, acc(90, R, R - 40 * 60), R - 15 * 60)
    a = wk(d.step(st, acc(0, None, R - 9 * 60, rolled={"week": {"percent": 99, "resets": R}}), R + 5 * 60))
    print([x[:4] + x[5:6] for x in a], st["week"]["last"])
elif case == "keys":       # three re-signs in a name-dependent order: a free key, never a crash
    key_of, seen = {}, []
    for sa in ({"b": "a", "d": "c"}, {"b": "a", "c": "a"}, {"b": "d"}):
        w = {x: dict({"weekly": 10, "provider": "claude"}, **({"same_as": sa[x]} if x in sa else {})) for x in "abcd"}
        seen.append(sorted(d.accounts_of(w, {}, set(), key_of)))
    print(seen)
elif case == "refresh-70":   # a refresh read 70 min before the reset, with no reset time, in a row 55 min before it
    d.step(st, acc(90, R, R - 120 * 60), R - 115 * 60)
    a = wk(d.step(st, acc(30, None, R - 70 * 60), R - 55 * 60))
    print([x[:3] for x in a], st["week"].get("resets") == R)
elif case == "refresh-70-zero":   # the same refresh read at 0: still the vendor's, the week then ends at its reset
    d.step(st, acc(90, R, R - 120 * 60), R - 115 * 60)
    a = wk(d.step(st, acc(0, None, R - 70 * 60), R - 55 * 60))
    b = wk(d.step(st, acc(0, None, R - 70 * 60), R + 900))
    print([x[:3] for x in a], [x[:3] for x in b])
elif case == "reset-not-newer":   # agy's cache moved to the next bucket by rolled() in a row stamped seconds before R
    d.step(st, acc(80, R, R - 2 * H), R - 2 * H)
    a = wk(d.step(st, acc(30, R + 4 * DAY, R - 2 * H), R - 5))
    b = wk(d.step(st, acc(30, R + 4 * DAY, R - 2 * H), R + 900))
    c = wk(d.step(st, acc(31, R + 4 * DAY, R + 1200), R + 1260))
    print(a, [x[:4] for x in b], c)
elif case == "lend-bars":  # G4: a lend row under its bar takes open builds; at or past it, or with a bad bar, it does not
    bars, _ = d.lend_labels({"*": {"lend_max": 30}, "acct-open": {"week_lend_hard_max": 10}, "acct-twin": {"lend_max": "x"}})
    w = {"acct-l1": {"weekly": 12, "eligible": True, "provider": "claude"},
         "acct-l2": {"weekly": 12, "eligible": True, "provider": "claude"},
         "acct-l3": {"weekly": 0, "eligible": True, "provider": "claude"}}
    accs = d.accounts_of(w, {}, {"acct-l1": 30, "acct-l2": 10, "acct-l3": 0})
    print(sorted(bars.items()), [(k, accs[k]["lend"], accs[k]["open_eligible"]) for k in sorted(accs)])
elif case == "registry-torn":   # a registry that does not read narrows nothing away: no map, and why
    from pathlib import Path
    torn = Path(sys.argv[3]) / "torn-accounts.json"
    torn.write_text('{"accounts": [{"label": "acct-lend", "ru')
    d.registry_path = lambda: torn
    print(d.lend_labels({}))
elif case == "same-as-missed":   # acct-b's same_as missed for one sample, then read again: one reset, not two
    state = {"accounts": {}}
    def b(t, w):
        return d.build({"as_of": t, "weeks": w}, state, {}, 0, None, {}, None, set())
    a = {"weekly": 90, "weekly_resets": R, "sampled": R - 3 * H, "provider": "claude"}
    b(R - 3 * H, {"acct-a": a, "acct-b": dict(a, same_as="acct-a")})
    b(R - 2 * H, {"acct-a": dict(a, sampled=R - 2 * H), "acct-b": dict(a, weekly=35, sampled=R - 2 * H)})
    b(R - H, {"acct-a": dict(a, sampled=R - H), "acct-b": dict(a, sampled=R - H, same_as="acct-a")})
    out = b(R + 900, {"acct-a": dict(a, sampled=R - H), "acct-b": dict(a, sampled=R - H, same_as="acct-a")})
    print([(r["account"], r["window"], r["last"]) for r in out if r["kind"] == "reset"], sorted(state["accounts"]))
elif case == "agy-roll-early":   # rolled() moved agy's week to its next bucket in a row stamped a minute before R
    d.step(st, acc(90, R, R - 2 * H), R - 2 * H)
    a = wk(d.step(st, acc(30, R + 3 * DAY, R - 10 * 60), R - 60))
    b = wk(d.step(st, acc(30, R + 3 * DAY, R - 10 * 60), R + 900))
    print([x[:4] for x in a], b, st["week"]["resets"] == R + 3 * DAY)
elif case == "pass-unlisted":   # a pass from a not-newer reading keeps the next reset, so an unlisted week still ends
    d.step(st, acc(80, R, R - 2 * H), R - 2 * H)
    a = wk(d.step(st, acc(30, R + 4 * DAY, R - 2 * H), R + 900))
    b = d.step_unlisted(st, "week", R + 4 * DAY + 60)
    print([x[:4] for x in a], [(r["cause"], r["reset_at"] - R) for r in b])
elif case == "kindless":   # a line with no kind, or an account row with no account, is skipped, never a crash
    from pathlib import Path
    f = Path(sys.argv[3]) / "kindless.jsonl"
    f.write_text('{"at": 5}\n{"at": 6, "kind": "reset"}\n{"at": 7, "kind": "budgets", "from": "a", "to": "b"}\n')
    d.drain_file = lambda: f
    rows = d.read_drain(0, 10)
    d.report(7, 10)
    print(len(rows))
elif case == "hosts":      # host_runs through the stub hosts on the suite's tools
    from pathlib import Path
    d.common.tool = lambda name: Path(sys.argv[3]) / name
    print(d.host_runs())
PY
st() { python3 "$T/step.py" "$DR" "$@"; }
check "$(st early)" "[('week', 'scheduled', 80, $R, 3.0, 20.0, 0.0)] [] True" \
  "a fall read within the hour before the reset is that reset: its row from the period's own last reading, written once, the next week's reset kept"
check "$(st early-noreset)" "[('week', 'scheduled', 80, $R, 3.0, 20.0, 0.0)] []" "…the same fall with no reset on the reading"
check "$(st rolled)" "[] 60 [('week', 'scheduled', 60, $R, 3.0, 40.0, 0.0)]" \
  "a figure rolled to 0 under the same reading time changes nothing: the reset's row holds the last real reading"
check "$(st vendor)" "[('week', 'vendor', 100, $((R + 5 * 86400)), 48.0, 0.0, 48.0)]" \
  "a vendor's refresh is measured to the reading that showed it, not to the reset still ahead"
check "$(st stale)" "[('bucket:week:Gemini', 'scheduled', 80)] [] [] 5" \
  "a stale cache past a bucket's reset is the old period's: no second row, the fresh reading opens the new one"
check "$(st unlisted)" "[] [('bucket:daily', 'scheduled', 100, $R)] 86400" \
  "agy's spent daily bucket, no longer listed, still ends at its reset"
check "$(st absent)" "[('acct-gone', 'week', 'scheduled', 97)]" "an account the desk row stops listing still ends its week"
check "$(st over100)" "0.0" "a figure over 100 wastes nothing, never below 0"
check "$(st star)" "['acct-lend'] ['acct-lend'] ['acct-codex', 'acct-lend', 'acct-open', 'acct-prim', 'acct-twin']" \
  "a budgets * row that is no object lends nothing (the registry's rules still do) and never stops the record; an object lends every row"
check "$(st g4)" "['acct-a', 'acct-b'] True True 1 2" "G4: an open row on a lend row's login keeps its sample open; with it spent the sample is dry"

check "$(st flip)" "[('acct-b1', 'week', 97)]" \
  "a shared login whose keeping row changes stays one account (its first label): its reset is one row, from the newest reading"
check "$(st park)" "[['acct-b1'], ['acct-b1'], ['acct-b1']] [('acct-b1', 90)]" \
  "a shared login's first-named row parked and back keeps its key: the week ends once, from the newest reading"
check "$(st add)" "[['acct-nb1'], ['acct-nb1']] [('acct-nb1', 98)]" "…a row added before it by name joins its key"
check "$(st straddle)" "[('week', 'scheduled', 70)] []" \
  "a cache rolled to 0 read by a row stamped seconds before the reset ends the week from its last reading, once"
check "$(st daily-stand-in)" "[] [('five_hour', 'scheduled', 40, $R)]" \
  "agy's spent daily bucket standing in for the 5-hour figure ends no 5-hour period early; the real one ends at its reset"
check "$(st refresh-noreset)" "[('week', 'vendor')] [('week', 'scheduled', 30, $R)]" \
  "a refresh read with no reset time keeps the reset ahead: the week still ends at it"
check "$(st after-reset)" "[('week', 'scheduled', 10)] 3 []" \
  "a reading taken after the reset, in a sample stamped before it, ends the old week from its own last reading"
check "$(st top-swap)" "[] True" "agy's highest bucket changing to a later reset ends no week early"
check "$(st refresh-early-week)" "[('week', 'vendor')]" "a refresh two days out that restarts the week is the vendor's, not the reset"
check "$(st spent-spans)" "3.0" "spent_h sums the spans a window stood spent: an hour, then the last two"
check "$(st rolled-from)" "[('week', 'scheduled', 99, $R, 1.0)] 0" \
  "a last refresh first read after its reset, rolled to 0: the figure rolled() kept is the week's last, and the 0 the next week's"
check "$(st keys)" "[['a', 'c'], ['a', 'c'], ['a', 'c', 'c#2']]" "three re-signs that leave a group no free label get a key of its own, never a crash"
check "$(st refresh-70)" "[('week', 'vendor', 90)] True" "a refresh read over an hour before the reset is the vendor's, whatever the row's stamp"
check "$(st refresh-70-zero)" "[('week', 'vendor', 90)] [('week', 'scheduled', 0)]" \
  "…read at 0, the same: the vendor's refresh, and the week still ends at its reset"
check "$(st reset-not-newer)" "[] [('week', 'scheduled', 80, $R)] []" \
  "a cache rolled() moved to the next bucket seconds before the reset keeps the stored reset: the week ends at it, no false refresh"
check "$(st registry-torn "$T")" "(None, 'the registry does not read (JSONDecodeError)')" \
  "a registry that does not read gives no lend map and says why: record keeps the last good one"
check "$(st same-as-missed)" "[('acct-a', 'week', 90)] ['acct-a']" \
  "a same_as missed for one sample, then read again: the login's reset is written once, the stray key dropped"
check "$(st agy-roll-early)" "[('week', 'scheduled', 90, $R)] [] True" \
  "a fall to a later reset a minute before the stored one is the scheduled pass, never a vendor refresh"
check "$(st pass-unlisted)" "[('week', 'scheduled', 80, $R)] [('scheduled', 345600)]" \
  "a pass from a not-newer reading stores the next reset, so the week ends while unlisted"
check "$(st kindless "$T")" "1" "a drain.jsonl line with no kind is skipped by report, never a KeyError"
check "$(st lend-bars)" "[('acct-codex', 30), ('acct-lend', 30), ('acct-open', 10), ('acct-prim', 30), ('acct-twin', 0)] [('acct-l1', True, True), ('acct-l2', True, False), ('acct-l3', True, False)]" \
  "G4: a lend row under its bar is an open login, one at its bar or with a bar that does not read is not (a budgets row over * over the registry)"
check "$(st class)" "provisional 0 unknown 0" \
  "a reset row carries its account's class: a login no longer listed is judged as it was, a class never known is untargeted"

echo "drain record: the budgets file's absence is a state, so its removal and return are rows"
rm -f "$(cfg_own lighthouse/budgets.json)" "$(cfg_own lighthouse/.budgets.json.last)"
: > "$T/logs/drain.jsonl"
row $((R + 50 * 86400)) "{$(wk acct-open 5 $((R + 56 * 86400)) $((R + 50 * 86400)))}"; rec $((R + 50 * 86400))
printf '%s\n' '{"acct-open": {"week_hard_max": 70}}' > "$(cfg_own lighthouse/budgets.json)"
row $((R + 50 * 86400 + 900)) "{$(wk acct-open 5 $((R + 56 * 86400)) $((R + 50 * 86400 + 900)))}"; rec $((R + 50 * 86400 + 900))
check "$(rows kind=budgets to | head -n 1) $(rows kind=budgets from | tail -n 1) $(rows kind=budgets at | wc -l | tr -d ' ')" "absent absent 2" \
  "a budgets file removed, then made again: each a row"

echo "drain record: a fleet that did not read is unknown, an old host row left out"
printf '#!/bin/sh\nprintf "%%s\\\\n" %s\n' "'{\"hosts\": {}, \"ref\": {\"unreadable\": \"no queue home\"}}'" > "$T/tools/hosts"
check "$(st hosts "$T/tools")" "(None, None, 'the hosts ref does not read (no queue home)')" "an unread hosts ref: runs unknown, never zero"
printf '#!/bin/sh\nprintf "%%s\\\\n" %s\n' "'{\"hosts\": {\"here\": {\"runs\": [{\"login\": \"acct-open\"}]}}, \"ref\": {\"unreadable\": \"no queue home here\"}}'" > "$T/tools/hosts"
check "$(st hosts "$T/tools")" "(None, None, 'the hosts ref does not read (no queue home here)')" \
  "a host with no queue home: its own row alone is no fleet, so the runs are unknown, never its count (drain-edges)"
now_iso=$(python3 -c 'import datetime; print(datetime.datetime.now(datetime.timezone.utc).isoformat())')
printf '#!/bin/sh\nprintf "%%s\\\\n" %s\n' "'{\"hosts\": {\"alpha\": {\"at\": \"$now_iso\", \"runs\": [{\"login\": \"acct-open\"}]}, \"gamma\": {\"at\": \"2020-01-01T00:00:00+00:00\", \"runs\": [{\"login\": \"acct-open\"}]}}}'" > "$T/tools/hosts"
check "$(st hosts "$T/tools")" "({'acct-open': 1}, 0, 'rows over 120 min old left out: gamma')" "a host row hours old counts no runs, and says so"
printf '#!/bin/sh\nprintf "%%s\\\\n" %s\n' "'{\"hosts\": {\"alpha\": {\"at\": \"$now_iso\", \"runs\": [{\"login\": \"acct-open\"}]}, \"beta\": {\"at\": \"$now_iso\", \"runs\": [{\"confidential\": true, \"login\": null, \"repo\": \"sec\", \"topic\": \"t\"}], \"fence\": {\"unreadable\": true}}, \"gamma\": {\"at\": \"$now_iso\", \"runs\": [], \"fence\": {\"confined\": 2, \"unreadable\": true}}, \"delta\": {\"at\": \"$now_iso\", \"runs\": [], \"fence\": {\"runs_unread\": true}}}}'" > "$T/tools/hosts"
check "$(st hosts "$T/tools")" "({'acct-open': 1}, 0, 'runs unread on beta, delta, gamma')" \
  "list-shaped runs with fence.unreadable or fence.runs_unread mark the host unread and do not inflate confined (names-open S19)"

echo "drain report --now: a past window reads nothing after it"
printf '%s\n' "{\"kind\": \"sample\", \"at\": $((R - 3600))}" \
  "{\"kind\": \"account\", \"at\": $((R - 3600)), \"account\": \"acct-open\", \"provider\": \"claude\", \"eligible\": true}" \
  "{\"kind\": \"account\", \"at\": $((R + 3 * 86400)), \"account\": \"acct-open\", \"provider\": \"claude\", \"eligible\": false}" \
  "{\"kind\": \"reset\", \"at\": $((R + 2 * 86400)), \"account\": \"acct-open\", \"window\": \"week\", \"cause\": \"scheduled\", \"last\": 50, \"waste\": 50, \"read_before_h\": 1}" \
  > "$T/logs/drain.jsonl"
drn report --json --days 7 --now "$R" > "$T/rep.json" 2>&1
check "$(j rows) $(j g4.samples) $(j g1.judged)" "2 1 0" "rows after --now left out of G1 and G4"

if [ "$fails" -eq 0 ]; then echo; echo "drain: all ok"; exit 0; fi
echo; echo "drain: $fails failed"; exit 1
