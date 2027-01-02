#!/usr/bin/env bash
# weekly-run's start under a claim (evolve-any-node S3): a scope whose registry entry says `pass_road: queue` starts a pass
# only on the week's entry in the cycle store, whoever starts it, and the entry ends by the week's proof or is given back.
# The store is the real `dispatch-queue cycles` on a scratch home, its clock (DISPATCH_QUEUE_NOW) inside the week the tests run in.
# No network, no `claude`, no real repo.
#   bash modules/aurora/tests/pass-claim.sh            every section at once, each in a scratch home of its own
#   bash modules/aurora/tests/pass-claim.sh <section>  one of them, here
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
D="$(cd "$(dirname "$0")/.." && pwd -P)"
DQ="$D/../wharf-runs/bin/dispatch-queue"
[ -f "$DQ" ] || { echo "pass-claim: skip: wharf-runs, whose cycle store this is about, is not here"; exit 0; }
if [ $# = 0 ]; then
  out=$(mktemp -d) && [ -n "$out" ] || exit 2
  trap 'rm -rf "$out"' EXIT
  pids=""; rc=0; all="road hand again kept half claimer silent stopped right quiet vault scopes sealed reheld reheld-legacy"
  for s in $all; do bash "$0" "$s" > "$out/$s" 2>&1 & pids="$pids $!"; done
  for p in $pids; do wait "$p" || rc=1; done
  for s in $all; do cat "$out/$s"; done
  exit $rc
fi
# the slot's zone and this suite's are one, a named one in which it is midday now: no midnight falls between two reads of the day
TZ="Etc/GMT$(printf '%+d' $((10#$(date -u +%H) - 12)))"; export TZ
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
. "$D/tests/weekly_fixture.sh"

mkdir -p "$(cfg_own wharf-runs)"
git init -q --bare "$T/cycles.git"
printf '%s\n' "$T/cycles.git" > "$(cfg_own wharf-runs/queue-repo)"; echo off > "$(cfg_own wharf-runs/hosts-sample)"
printf 'sat\n07:00\n%s\n' "$TZ" > "$(cfg_own aurora/pass-slot)"
export DISPATCH_HOST="$host" WEEKLY_CLAIM_PAUSE_S=0
day=$(date +%F); week=$(date +%G-W%V)
at() {   # at <weekday, 1 Monday> <hour> [utc]: that instant of the week, in seconds, or as the store takes it
  python3 -c 'import datetime as d, sys, zoneinfo
y, w = sys.argv[2].split("-W")
t = d.datetime.fromisocalendar(int(y), int(w), int(sys.argv[3])).replace(hour=int(sys.argv[4]), tzinfo=zoneinfo.ZoneInfo(sys.argv[1]))
print(t.astimezone(d.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if sys.argv[5:] else int(t.timestamp()))' "$TZ" "$week" "$@"
}
WED=$(at 3 12); SAT=$(at 6 8); export DISPATCH_QUEUE_NOW=$WED
road() {   # road <scope> queue|yard|<another word> [key=value]: the registry's line, `yard` taking it out
  python3 - "$CLAUDE_REPOS_JSON" "$@" <<'PY'
import json, sys
p, scope, word = sys.argv[1:4]
d = json.load(open(p))
s = d["scopes"][scope]
s.pop("pass_road", None)
if word != "yard":
    s["pass_road"] = word
s.update((k, json.loads(v)) for k, v in (a.split("=", 1) for a in sys.argv[4:]))
json.dump(d, open(p, "w"))
PY
}
cy() { local v=$1; shift; python3 "$DQ" cycles "$v" --job "pass.${CY:-fleet}" --cycle "$week" "$@"; }
# the entry in words: its state, its end's receipt, how many tries and reopened ends, and whether the end names a receipt's hash
state() { cy show 2>/dev/null | python3 -c 'import json, sys
e = json.load(sys.stdin); x = e.get("end") or {}
print(e.get("state") or e.get("result"), x.get("receipt", "-"), len(e.get("tries", ())), len(e.get("ends", ())), "sha" if x.get("sha256") else "-")'; }
tried() { cy show | python3 -c 'import json, sys; print(json.load(sys.stdin)["tries"][-1]["why"])'; }
anew() { git -C "$T/cycles.git" for-each-ref --format='delete %(refname)' | git -C "$T/cycles.git" update-ref --stdin; fresh; rm -f "$T/pr-says"; }
slg="$T/logs/$day-aurora-seal.log"
run() { rm -f "$lg"; env "$@" "$W" aurora --scope fleet > "$T/run.out" 2>&1; echo "$? $(sessions)"; }
hand() { run WEEKLY_ANY_HOST=1 "$@"; }
held() {   # held <claim id> [VAR=x …]: a claimer's start
  local id=$1; shift; rm -f "$lg"
  env "$@" "$W" aurora --scope fleet --cycle "$week" --claim "$id" > "$T/run.out" 2>&1; echo "$? $(sessions)"
}
slot_entry() { cy put --due "$(at 6 7 utc)" --close "$(at 7 21 utc)" --deadline "$(at 7 23 utc)" > /dev/null; }
taken() { slot_entry; cy claim --claim "$1" > /dev/null || { echo "  FAIL the claim $1 was not given"; fails=$((fails + 1)); }; }   # as the tick claims, on Saturday
lg="$T/logs/$day-aurora-fleet.log"; ID=00112233445566aa
says() { if grep -q -- "$1" "$lg"; then echo said; else echo silent; fi; }
# Signal cases start their interruption at the marker, not at a slow host's launch of weekly-run.
# Keep startup bounded, and stop waiting early if the child ended before it reached that point.
wait_mark() {
  local limit=$((SECONDS + 1800))
  while [ ! -e "$1" ] && [ "$SECONDS" -lt "$limit" ]; do
    kill -0 "$2" 2>/dev/null || break
    sleep 0.2
  done
  [ -e "$1" ]
}

case "$1" in
road)
echo "which road"
fresh; road fleet queue; n=$(sessions)
check "$(run) $(says 'skipped: scope fleet is on the queue road') $(state)" "0 $n said none - 0 0 -" "the yard's own start of a queue-road scope: skipped, no session, no entry"
check "$(run WEEKLY_ANY_HOST=1 WEEKLY_CYCLE="$week" DISPATCH_HOST="$host" FAKE_PASS= ; road fleet sideways; run WEEKLY_ANY_HOST=1 | cut -d' ' -f1) $(says 'neither queue nor yard')" \
  "1 $((n + 1))
1 said" "a hand start with a pass that does nothing fails; a road the registry misspells: refused"
anew; road fleet queue; n=$(sessions)
mv "$(cfg_own aurora/pass-slot)" "$T/slot"
check "$(hand) $(says 'aurora/pass-slot is not set')" "1 $n said" "no slot key: nothing on the queue road runs"
mv "$T/slot" "$(cfg_own aurora/pass-slot)"
road fleet yard
check "$(held $ID) $(says 'the registry has it on the yard road')" "1 $n said" "a claim handed for a scope on the yard road: refused"
anew; n=$(sessions)
check "$(run FAKE_PASS=both) $(state)" "0 $((n + 1)) none - 0 0 -" "the line taken out: the yard rule starts the pass again, and no entry is written" ;;

hand)
echo "a hand pass on Wednesday"
fresh; road fleet queue; n=$(sessions)
check "$(hand FAKE_PASS=both) $(state)" "0 $((n + 1)) ended complete 0 0 sha" "before the slot: the entry is put, claimed, and ended complete with its receipt's hash"
check "$(cy show | python3 -c 'import json,sys; print(json.load(sys.stdin)["due"])')" "$(at 6 7)" "  the entry has the slot's own instants"
check "$(tail -1 "$T/claims.log" | grep -cE '^[0-9a-f]{16}$') $(says "== claim: $week ended complete")" "1 said" "  its session ran with WEEKLY_CLAIM"
n=$(sessions)
check "$(hand) $(state)" "0 $n ended complete 0 0 sha" "a second start finds the pass: no session, the entry as it was"
check "$(hand WEEKLY_AGAIN=1 FAKE_PASS=both) $(state)" "0 $((n + 1)) ended complete 0 1 sha" "WEEKLY_AGAIN=1: a second pass, over the same bytes too, ends the entry it reopened" ;;

again)
echo "a second pass that comes to nothing"
fresh; road fleet queue; hand FAKE_PASS=both > /dev/null; n=$(sessions)
check "$(hand WEEKLY_AGAIN=1) $(says "an earlier pass of $week stands") $(state)" "1 $((n + 1)) said ended complete 0 1 sha" "WEEKLY_AGAIN=1 and a session that records nothing: FAILED, and the week keeps the pass it had"
check "$(hand) $(state)" "0 $((n + 1)) ended complete 0 1 sha" "  the next start finds it, and runs no session"
cy reopen --why=x > /dev/null; cy claim --hand --claim $ID > /dev/null
check "$(held $ID) $(says "an earlier pass of $week stands") $(state)" "1 $((n + 2)) said ended complete 0 2 sha" "a claimer's start on a reopened week whose session records nothing: FAILED too, never the first pass's receipt as its own"
echo "held the day's pull request is a draft" > "$T/pr-says"; n=$(sessions)
check "$(hand WEEKLY_AGAIN=1 | cut -d' ' -f2)" "$((n + 1))" "the first pass's pull request held: no bar to a second session"
anew; hand FAKE_PASS=both > /dev/null; n=$(sessions)
printf '#!/bin/sh\necho session >> "%s/sessions.log"\necho "API Error: 529"; exit 1\n' "$T" > "$T/dead-claude"; chmod +x "$T/dead-claude"
check "$(hand WEEKLY_AGAIN=1 WEEKLY_CLAUDE="$T/dead-claude") $(state)" "1 $((n + 1)) queued - 1 1 -" "a second session that died: given back for another try, never ended by the first pass's receipt"
anew; put fleet-knowledge beta fleet "$day" "$week" both; git -C "$V" pull -q --rebase origin main 2>/dev/null   # as in `right`
hand > /dev/null; first=$(cy show | grep -oE '[0-9a-f]{64}' | head -1); n=$(sessions)
printf '#!/bin/sh\nexit 1\n' > "$O/fleet-knowledge.git/hooks/pre-receive"; chmod +x "$O/fleet-knowledge.git/hooks/pre-receive"
check "$(hand WEEKLY_AGAIN=1 FAKE_PASS=both) $(state) ${#first}" "1 $((n + 1)) queued - 1 1 - 64" "a second pass whose push origin refused: given back too"
rm -f "$O/fleet-knowledge.git/hooks/pre-receive"; export DISPATCH_QUEUE_NOW=$((WED + 1200))
check "$(hand | cut -d' ' -f1) $(state) $(cy show | grep -c "$first" | sed 's/[1-9].*/first/')" "0 ended complete 1 1 sha first" "  and origin back: ended by a receipt, the reopened one kept in the entry's history" ;;

kept)
echo "which pass a reopened week keeps"
fresh; road fleet queue; hand FAKE_PASS=both > /dev/null; n=$(sessions)
printf '#!/bin/sh\nFAKE_PASS=both; . "%s/pass.sh"; echo "{" > "%s/evolve/$d.findings.json"; echo session >> "%s/sessions.log"\n' "$T" "$A" "$T" > "$T/torn-claude"; chmod +x "$T/torn-claude"
check "$(hand WEEKLY_AGAIN=1 WEEKLY_CLAUDE="$T/torn-claude") $(state)" "1 $((n + 1)) queued - 1 1 -" "a second session whose drafts could not be recorded: given back, never ended by the first pass's receipt"
yday=$(python3 -c 'import datetime as d; print(d.date.today() - d.timedelta(1))')
anew; put fleet-knowledge beta fleet "$yday" "$week" both; hand > /dev/null; n=$(sessions)
check "$(hand WEEKLY_AGAIN=1) $(state) $(hand)" "1 $((n + 1)) ended complete 0 1 sha 0 $((n + 1))" "a first pass of another day, and a second session that records nothing: the week keeps it, and no further session runs"
cy reopen --why=x > /dev/null
for i in 1 2 3; do cy claim --hand --claim "00112233445566b$i" > /dev/null; cy free --claim "00112233445566b$i" --why=x > /dev/null; done
check "$(state) $(hand WEEKLY_AGAIN=1) $(state)" "ended failed 3 2 - 1 $((n + 2)) ended complete 0 3 sha" "a reopened week that ended failed, reopened once more: it still keeps its whole pass"
anew; slot_entry; cy skip --of "$host" > /dev/null; DISPATCH_HOST=beta cy claim --hand --claim $ID --proof complete --sha256 "$(printf '%064d' 1)" > /dev/null
check "$(state) $(hand WEEKLY_AGAIN=1) $(state)" "ended complete 0 0 sha 1 $((n + 2)) ended complete 0 0 sha" "WEEKLY_AGAIN=1 on a host the week skips: refused before the reopening, the end stands"
next=$(python3 -c 'import datetime as d; print(d.date.today() + d.timedelta(1))'); anew; hand FAKE_PASS=both > /dev/null
printf '#!/bin/sh\nsed "s/^d=[^;]*;/d=%s;/" "%s/pass.sh" > "%s/late.sh"; FAKE_PASS=both; . "%s/late.sh"; echo session >> "%s/sessions.log"\n' "$next" "$T" "$T" "$T" "$T" > "$T/late-claude"; chmod +x "$T/late-claude"
check "$(hand WEEKLY_AGAIN=1 WEEKLY_NOW="$next" WEEKLY_CLAUDE="$T/late-claude" | cut -d' ' -f1) $(state) $(git -C "$A" ls-files --others evolve dreams | wc -l | tr -d ' ')" "0 ended complete 0 1 sha 0" "a second session that ran past midnight and left the next day's drafts: they are recorded"
anew; put fleet-knowledge beta fleet "$yday" "$week" both; hand > /dev/null
printf '#!/bin/sh\nmkdir -p "%s/evolve"; echo "{" > "%s/evolve/%s.findings.json"\n' "$A" "$A" "$day" > "$T/half-claude"; chmod +x "$T/half-claude"
check "$(hand WEEKLY_AGAIN=1 WEEKLY_NOW="$next" WEEKLY_CLAUDE="$T/half-claude" | cut -d' ' -f1) $(state)" "1 queued - 1 1 -" "  and drafts of its first day that cannot be recorded: given back" ;;

half)
echo "a half pass"
fresh; road fleet queue; n=$(sessions)
check "$(hand FAKE_PASS=dream) $(state)" "1 $((n + 1)) queued - 1 0 -" "a dream and no Evolve receipt: given back, no end"
case "$(tried)" in "half recorded"*) got=half ;; *) got=$(tried) ;; esac; check "$got" half "  for that reason, which a claimer reads"
printf '{"version": 1, "scope": "fleet", "cycle": "%s", "cutoff": "%sT21:00:00+00:00", "findings": []}\n' "$week" "$day" > "$A/evolve/$day.findings.json"
printf '# Evolve\n\nNothing.\n' > "$A/evolve/$day.md"
n=$(sessions)
check "$(DISPATCH_QUEUE_NOW=$((WED + 1200)) hand) $(state)" "0 $n ended complete 1 0 sha" "the next start here records Evolve's half under its claim and ends it, no session" ;;

claimer)
echo "a claimer's start"
fresh; road fleet queue; export DISPATCH_QUEUE_NOW=$SAT; taken $ID; n=$(sessions)
check "$(held $ID FAKE_PASS=both) $(state) $(tail -1 "$T/claims.log")" "0 $((n + 1)) ended complete 0 0 sha $ID" "--cycle C --claim ID: the pass runs under that claim and ends it"
anew; taken $ID; n=$(sessions)
check "$(held ffffffffffffffff) $(state) $(says 'its claim on .* is not its own')" "1 $n claimed - 0 0 - said" "an id that is not the entry's: no session, the other start's claim stands"
check "$(says 'no entry yet')" silent "  and the line says who has the week"
check "$(hand) $(says "claimed on $host")" "0 $n said" "a hand start while it is claimed: stops at busy, naming the host"
check "$(held $ID) $(state)" "1 $((n + 1)) queued - 1 0 -" "a session that records nothing: the claim is given back"
anew; taken $ID
check "$(held $ID WEEKLY_CLAUDE="$T/none") $(state)" "1 $((n + 1)) queued - 1 0 -" "no claude to run: given back"
anew; taken $ID; mv "$P/fleet-knowledge/AGENTS.md" "$T/agents"; road fleet queue 'login="acct-a"'
check "$(held $ID | cut -d' ' -f1) $(state | cut -d' ' -f1,3)" "1 queued 1" "a scope that is not ready, or a login that cannot run it: given back"
case "$(cy show)" in *acct-a*) got=named ;; *) got=silent ;; esac; check "$got" silent "  and the reason names no login"
printf '#!/bin/sh\necho session >> "%s/sessions.log"\npython3 "%s" cycles free --job pass.fleet --cycle "%s" --claim "$WEEKLY_CLAIM" --why=x > /dev/null\necho "Can'"'"'t reach the API server"; exit 1\n' "$T" "$DQ" "$week" > "$T/cut-claude"; chmod +x "$T/cut-claude"
road fleet queue 'login="none"'; anew; taken $ID; n=$(sessions)
check "$(held $ID WEEKLY_CLAUDE="$T/cut-claude" WEEKLY_RETRY_WAIT=0) $(says 'no second session ran') $(state)" "1 $((n + 1)) said queued - 1 0 -" "an API outage that outlasts the claim: no second session" ;;

silent)
echo "a store that does not answer"
fresh; road fleet queue; export DISPATCH_QUEUE_NOW=$SAT; hand FAKE_PASS=both > /dev/null; cy reopen --why=x > /dev/null; cy claim --claim $ID > /dev/null; n=$(sessions)
mv "$(cfg_own aurora/pass-slot)" "$T/slot"
check "$(held $ID) $(state)" "1 $n queued - 1 1 -" "a claimer's start that cannot read which receipts were reopened: given back, never ended by the old one"
mv "$T/slot" "$(cfg_own aurora/pass-slot)"
anew; taken $ID; n=$(sessions)
# the store goes away as the session ends, and comes back once the start has said that it waits
printf '#!/bin/sh\necho session >> "%s/sessions.log"\nFAKE_PASS=both sh "%s/pass.sh"\nmv "%s/cycles.git" "%s/gone"\n' "$T" "$T" "$T" "$T" > "$T/away-claude"; chmod +x "$T/away-claude"
rm -f "$lg"; ( for _ in $(seq 900); do grep -q 'nothing is recorded until it does' "$lg" 2>/dev/null && break; sleep 0.2; done; mv "$T/gone" "$T/cycles.git" ) & back=$!
check "$(held $ID WEEKLY_CLAUDE="$T/away-claude" WEEKLY_BEAT_S=3) $(says 'nothing is recorded until it does') $(state)" "0 $((n + 1)) said ended complete 0 0 sha" "at the record: asked again until it answers, and then recorded under the claim"
wait $back
anew; n=$(sessions); real=$(command -v git)
# the claim's push lands and its answer is lost: the store is then away until the start has given up asking
printf 'case " $* " in (*" push "*cycles*) if [ -e "%s/arm" ]; then rm "%s/arm"; "%s" "$@"; mv "%s/cycles.git" "%s/gone"; exit 128; fi ;; esac\n' "$T" "$T" "$real" "$T" "$T" > "$T/on-git"
slot_entry; : > "$T/arm"; rm -f "$lg"
( for _ in $(seq 900); do grep -q 'can be claimed cannot be told' "$lg" 2>/dev/null && break; sleep 0.1; done; mv "$T/gone" "$T/cycles.git" ) & back=$!
check "$(hand PATH="$T/gitdir:$PATH") $(state)" "1 $n queued - 1 0 -" "a hand claim that landed and whose answer was lost: given back, never left to its lease"
wait $back; rm -f "$T/arm"
echo 'NAME = "x"' > "$P/fleet-knowledge/secrets.py"; anew; echo 'NAME = "x"' > "$P/fleet-knowledge/secrets.py"
check "$(hand FAKE_PASS=both | cut -d' ' -f1) $(state)" "0 ended complete 0 0 sha" "an anchor with a secrets.py of its own: the claim's id is made all the same"
rm -f "$P/fleet-knowledge/secrets.py" ;;

stopped)
echo "a start cut off"
fresh; road fleet queue; export DISPATCH_QUEUE_NOW=$SAT; taken $ID; n=$(sessions); rm -f "$T/slow"
printf '#!/bin/sh\necho "session" >> "%s/sessions.log"\n: > "%s/slow"\nsleep 20\n' "$T" "$T" > "$T/slow-claude"; chmod +x "$T/slow-claude"
WEEKLY_CLAUDE="$T/slow-claude" "$W" aurora --scope fleet --cycle "$week" --claim $ID > /dev/null 2>&1 & pid=$!
ready=no; wait_mark "$T/slow" "$pid" && ready=yes
check "$ready" yes "the session reached its signal test's readiness marker"
kill "$pid"; wait "$pid" 2>/dev/null
check "$([ -e "$T/slow" ] && echo ran) $(state)" "ran queued - 1 0 -" "stopped by a signal in its session: given back"
anew; slot_entry; n=$(sessions); real=$(command -v git); rm -f "$T/pushing"
printf 'case " $* " in (*" push "*cycles*) [ -e "%s/pushing" ] || { : > "%s/pushing"; sleep 3; } ;; esac\n' "$T" "$T" > "$T/on-git"
WEEKLY_ANY_HOST=1 PATH="$T/gitdir:$PATH" "$W" aurora --scope fleet > /dev/null 2>&1 & pid=$!
ready=no; wait_mark "$T/pushing" "$pid" && ready=yes
check "$ready" yes "the claim push reached its signal test's readiness marker"
kill "$pid"; wait "$pid" 2>/dev/null; rc=$?; sleep 4
check "$rc $(sessions) $(state)" "143 $n queued - 1 0 -" "stopped while a hand start's claim is on its way: it waits for the answer, and gives the claim back" ;;

right)
echo "an end put right"
fresh; road fleet queue; export DISPATCH_QUEUE_NOW=$WED; n=$(sessions)
put fleet-knowledge beta fleet "$day" "$week" dream receipt=held unsent=1   # as a hold leaves it: nothing in the vault
git -C "$V" pull -q --rebase origin main 2>/dev/null   # as knowledge-commit does before its push, which its stand-in here does not
check "$(hand) $(state)" "1 $n ended held 0 0 sha" "a held receipt of the week: the entry ends held, no session"
check "$(hand) $(state)" "1 $n ended held 0 0 sha" "  and stays so"
export DISPATCH_QUEUE_NOW=$(at 7 12)
check "$(hand WEEKLY_AGAIN=1 FAKE_PASS=both) $(state)" "0 $((n + 1)) ended complete 0 1 sha" "WEEKLY_AGAIN=1 on Sunday: reopened, claimed, and ended by the new pass, the old receipt looked past"
export DISPATCH_QUEUE_NOW=$(at 7 22)
anew; n=$(sessions)
check "$(hand) $(sessions)" "1 $n $n" "past the week's close: no start"
put fleet-knowledge beta fleet "$day" "$week" both
check "$(hand) $(says '^FAILED')" "0 $n silent" "  and where the week has its whole pass by then: done, no failure"
anew; hand > /dev/null; cy lapse --proof none > /dev/null
check "$(state) $(hand) $(says '^FAILED .*ended none')" "ended none 0 0 - 1 $n said" "a week that lapsed with no pass: FAILED, never done"
put fleet-knowledge beta fleet "$day" "$week" both
check "$(hand) $(says '^FAILED') $(state)" "0 $n silent ended none 0 0 -" "  and once origin has its pass: done, the entry as it ended" ;;

quiet)
echo "a quiet week"
fresh; road fleet queue; n=$(sessions)
# this module over again with an evolve whose open earns quiet: the line is the real one's (evolve-pass.sh holds the real open to it)
mkdir "$T/mods"; for m in "$D"/../*/; do m=$(basename "$m"); [ "$m" = aurora ] || ln -s "$D/../$m" "$T/mods/$m"; done
cp -R "$D" "$T/mods/aurora"; m1=$(printf '%064d' 1) m2=$(printf '%064d' 2)
printf '#!/bin/sh\nif [ "$1" = open ]; then echo "evolve open fleet: quiet earned at \\$0 (cutoff x, manifest %s, baseline %s)"; exit 3; fi\nexec python3 "%s" "$@"\n' "$m1" "$m2" "$E" > "$T/mods/aurora/bin/evolve"
W="$T/mods/aurora/bin/weekly-run"
check "$(hand) $(state)" "0 $n ended quiet 0 0 -" "evolve open earns quiet: the entry ends quiet, no session"
check "$(cy show | python3 -c 'import json,sys; e=json.load(sys.stdin)["end"]; print(e["manifest"][-1], e["baseline"][-1])')" "1 2" "  with both hashes, which the barrier counts it by"
anew; W="$D/bin/weekly-run"; hand FAKE_PASS=both > /dev/null; W="$T/mods/aurora/bin/weekly-run"; cy reopen --why=x > /dev/null; n=$(sessions)
sed -i.bak 's/quiet earned at.*"; exit 3/nothing new; the complete receipt of '"$day"' is kept"; exit 3/' "$T/mods/aurora/bin/evolve"
check "$(hand) $(state)" "0 $n ended complete 0 1 sha" "evolve open keeps the day's complete receipt: the reopened entry ends by it, no session" ;;

vault)
echo "a scope whose records lie in the vault"
fresh; road atlas queue; n=$(sessions); vlg="$T/logs/$day-aurora-atlas.log"
W1() { rm -f "$vlg"; WEEKLY_ANY_HOST=1 "$W" aurora --scope atlas > "$T/run.out" 2>&1; echo "$? $(sessions)"; }
check "$(W1) $(CY=atlas state)" "1 $((n + 1)) queued - 1 0 -" "asked of evolve where, it is ready: a session runs, and one that records nothing gives the claim back"
put vault beta atlas "$day" "$week" evolve
git -C "$T/cycles.git" for-each-ref --format='delete %(refname)' | git -C "$T/cycles.git" update-ref --stdin; n=$(sessions)
check "$(W1) $(CY=atlas state)" "0 $n ended complete 0 0 sha" "another host's receipt in the vault: the entry ends complete, with a hash"
put vault main atlas "$day" "$week" evolve
printf '#!/bin/sh\necho session >> "%s/sessions.log"\ngit -C "%s" pull -q --rebase origin main\n' "$T" "$V" > "$T/pull-claude"; chmod +x "$T/pull-claude"
rm -f "$vlg"; WEEKLY_AGAIN=1 WEEKLY_ANY_HOST=1 WEEKLY_CLAUDE="$T/pull-claude" "$W" aurora --scope atlas > /dev/null 2>&1
check "$? $(grep -c "an earlier pass of $week stands" "$vlg" | sed 's/[1-9].*/said/') $(CY=atlas state)" "1 said ended complete 0 1 sha" "WEEKLY_AGAIN=1 and a session that only pulls the first pass's receipt: FAILED, the week as it was"
printf '#!/bin/sh\necho session >> "%s/sessions.log"\nmv "%s/vault.git" "%s/vault.gone"\n' "$T" "$O" "$O" > "$T/cut-claude"; chmod +x "$T/cut-claude"
rm -f "$vlg"; WEEKLY_AGAIN=1 WEEKLY_ANY_HOST=1 WEEKLY_CLAUDE="$T/cut-claude" "$W" aurora --scope atlas > /dev/null 2>&1
check "$? $(CY=atlas state)" "1 queued - 1 2 -" "  and where origin stops answering meanwhile: FAILED, given back, never done by the first pass's receipt"
mv "$O/vault.gone" "$O/vault.git"
git -C "$T/cycles.git" for-each-ref --format='delete %(refname)' | git -C "$T/cycles.git" update-ref --stdin; W1 > /dev/null; n=$(sessions)
st=$("$E" where atlas --day "$day" | sed -n 's/^staging //p')/evolve
printf '#!/bin/sh\necho session >> "%s/sessions.log"\nmkdir -p "%s"\nprintf "# Evolve\\n\\nNothing new.\\n" > "%s/%s.md"\necho '"'"'{"version": 1, "scope": "atlas", "cycle": "%s", "cutoff": "%sT05:00:00+00:00", "findings": []}'"'"' > "%s/%s.findings.json"\n' \
  "$T" "$st" "$st" "$day" "$week" "$day" "$st" "$day" > "$T/vault-claude"; chmod +x "$T/vault-claude"
printf '#!/bin/sh\nexit 1\n' > "$O/vault.git/hooks/pre-receive"; chmod +x "$O/vault.git/hooks/pre-receive"; export WEEKLY_CLAUDE="$T/vault-claude"
check "$(WEEKLY_AGAIN=1 W1) $(CY=atlas state)" "1 $((n + 1)) queued - 1 1 -" "a second pass whose push the vault's origin refused: given back"
rm -f "$O/vault.git/hooks/pre-receive"; check "$(W1) $(CY=atlas state)" "0 $((n + 1)) ended complete 1 1 sha" "  and origin back: sent, and the entry ends by it, no session"
export WEEKLY_CLAUDE="$T/fake-claude"
check "$(WEEKLY_AGAIN=1 W1) $(CY=atlas state)" "1 $((n + 2)) ended complete 0 2 sha" "  a session after that which writes nothing: FAILED, never told by the drafts sent before" ;;

reheld)
echo "a reopened hold of unchanged upstream bytes"
printf '{"account": "acct-n", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-n"}}\n' "$T" > "$T/picked"
printf '#!/bin/sh\ncat "%s/picked"\n' "$T" > "$T/acct"; chmod +x "$T/acct"; mkdir "$T/acct-n"
export WEEKLY_ACCOUNT="$T/acct"; B="$P/seal-knowledge"; fresh; reset_repo seal-knowledge
road seal queue "berths=[\"$host\",\"beta\"]" 'login="acct-n"' 'queue_repo="seal-knowledge"'
printf '#!/bin/sh\nmkdir -p "%s/dreams"\nprintf "# Dream\\n" > "%s/dreams/%s.md"\nprintf "# Upstream — %s\\n\\nSEALWORD\\n" > "%s/dreams/%s-upstream.md"\n' "$B" "$B" "$day" "$day" "$B" "$day" > "$T/held-draft"
rid_of() { CY=seal cy show 2>/dev/null | python3 -c 'import json, sys; e=json.load(sys.stdin); print((e.get("end") or {}).get("receipt_id", "-"))'; }
ends_rids() { CY=seal cy show 2>/dev/null | python3 -c 'import json, sys; e=json.load(sys.stdin); print(" ".join(x.get("receipt_id", "-") for x in e.get("ends", ())))'; }
sh "$T/held-draft"
rc=0; (cd "$B" && "$S" record seal --day "$day") > "$T/held-record" 2>&1 || rc=$?
check "$rc" 3 "the original draft is held inside the anchor"
seal_run() { rm -f "$slg"; env "$@" WEEKLY_ANY_HOST=1 "$W" aurora --scope seal > "$T/run.out" 2>&1; echo "$? $(sessions)"; }
n=$(sessions)
check "$(seal_run) $(CY=seal state)" "1 $n ended held 0 0 sha" "its first receipt ends the week held, without a session"
id1=$(rid_of)
check "${#id1}" 64 "  and persists the canonical held receipt_id"
printf '#!/bin/sh\necho session >> "%s/sessions.log"\nsh "%s/held-draft"\n"%s" record seal --day "%s"\n' "$T" "$T" "$S" "$day" > "$T/reheld-claude"; chmod +x "$T/reheld-claude"
check "$(seal_run WEEKLY_AGAIN=1 WEEKLY_CLAUDE="$T/reheld-claude") $(CY=seal state)" "1 $((n + 1)) ended held 0 1 sha" "the old hold is excluded before starting; a fresh hold of identical bytes ends this attempt held"
id2=$(rid_of)
check "$([ ${#id2} = 64 ] && [ "$id2" != "$id1" ] && echo new)" new "  with a distinct canonical receipt_id"
check "$(ends_rids)" "$id1" "  and the reopened end retains the original receipt_id"
check "$(seal_run) $(CY=seal state)" "1 $((n + 1)) ended held 0 1 sha" "the new hold prevents another automatic session"
check "$(seal_run WEEKLY_AGAIN=1) $(CY=seal state)" "1 $((n + 2)) queued - 1 2 -" "a reopened session that records no new hold cannot reuse the old held receipt"
# Retry after no new hold still permits a session
export DISPATCH_QUEUE_NOW=$((WED + 1200))
check "$(seal_run) $(CY=seal state)" "1 $((n + 3)) queued - 2 2 -" "no new hold still permits a retry session"
# Clean cycle for interrupt-before-settlement and forced end-write failure + cross-host lease-expiry recovery
printf '#!/bin/sh\necho session >> "%s/sessions.log"\nsh "%s/held-draft"\n"%s" record seal --day "%s"\n: > "%s/rec-done"\nsleep 20\n' "$T" "$T" "$S" "$day" "$T" > "$T/cut-reheld"; chmod +x "$T/cut-reheld"
git -C "$O/seal-knowledge.git" update-ref -d refs/regatta/cycles
reset_repo seal-knowledge; fresh; export DISPATCH_QUEUE_NOW=$WED
sh "$T/held-draft"; (cd "$B" && "$S" record seal --day "$day") > /dev/null 2>&1 || true
n=$(sessions)
check "$(seal_run) $(CY=seal state)" "1 $n ended held 0 0 sha" "fresh cycle: first hold settles held"
id_a=$(rid_of)
rm -f "$T/rec-done"
WEEKLY_AGAIN=1 WEEKLY_ANY_HOST=1 WEEKLY_CLAUDE="$T/cut-reheld" "$W" aurora --scope seal > /dev/null 2>&1 & pid=$!
ready=no; wait_mark "$T/rec-done" "$pid" && ready=yes
check "$ready" yes "reopened reheld run reached post-record marker before interruption"
kill "$pid"; wait "$pid" 2>/dev/null
check "$(CY=seal state) $(ends_rids)" "queued - 1 1 - $id_a" "SIGTERM before settlement leaves entry queued with durable receipt_id exclusion"
n=$(sessions); export DISPATCH_QUEUE_NOW=$((WED + 1200))
check "$(seal_run) $(CY=seal state)" "1 $n ended held 1 1 sha" "restart selects the fresh hold and settles held without another session"
id_b=$(rid_of)
check "$([ ${#id_b} = 64 ] && [ "$id_b" != "$id_a" ] && echo fresh)" fresh "  persisting the fresh hold's receipt_id"
# Forced end-write failure + recovery on another eligible host (beta) after lease expiry
printf '#!/bin/sh\necho session >> "%s/sessions.log"\nsh "%s/held-draft"\n"%s" record seal --day "%s"\nprintf "#!/bin/sh\\nexit 1\\n" > "%s/seal-knowledge.git/hooks/pre-receive"\nchmod +x "%s/seal-knowledge.git/hooks/pre-receive"\n' \
  "$T" "$T" "$S" "$day" "$O" "$O" > "$T/fail-end-claude"; chmod +x "$T/fail-end-claude"
n=$(sessions)
check "$(seal_run WEEKLY_AGAIN=1 WEEKLY_CLAUDE="$T/fail-end-claude") $(CY=seal state)" "1 $((n + 1)) claimed - 0 2 -" "forced end write failure leaves claim open with both prior receipt_ids durable"
rm -f "$O/seal-knowledge.git/hooks/pre-receive"
# Before lease expiry, another host sees busy and runs no session; after lease expiry, beta recovers and settles held without a session
n=$(sessions); export DISPATCH_QUEUE_NOW=$((WED + 1200 + 11000))
# Direct proof and receipt on beta with the store's durable exclusions select the fresh hold
p_out=$("$S" proof seal --cycle "$week" --past "held:$(CY=seal cy show | python3 -c 'import json,sys; e=json.load(sys.stdin); print(e["ends"][0]["sha256"])'):$id_a" \
  --past "held:$(CY=seal cy show | python3 -c 'import json,sys; e=json.load(sys.stdin); print(e["ends"][1]["sha256"])'):$id_b" 2>&1); p_rc=$?
r_id=$("$S" receipt seal --cycle "$week" --past "held:$(CY=seal cy show | python3 -c 'import json,sys; e=json.load(sys.stdin); print(e["ends"][0]["sha256"])'):$id_a" \
  --past "held:$(CY=seal cy show | python3 -c 'import json,sys; e=json.load(sys.stdin); print(e["ends"][1]["sha256"])'):$id_b" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin).get("receipt_id",""))')
check "$p_rc $([ ${#r_id} = 64 ] && [ "$r_id" != "$id_a" ] && [ "$r_id" != "$id_b" ] && echo fresh)" "3 fresh" "proof and receipt select the fresh identical-text hold after forced end-write failure"
check "$(seal_run DISPATCH_HOST=beta) $(CY=seal state)" "1 $n ended held 1 2 sha" "recovery on another eligible host after lease expiry settles held without another session"
check "$(rid_of)" "$r_id" "  persisting the fresh hold's canonical receipt_id"
# A later complete receipt of the exact same upstream bytes counts and settles complete
same_sha=$(CY=seal cy show | python3 -c 'import json,sys; print(json.load(sys.stdin)["end"]["sha256"])')
CY=seal cy reopen --why=fix > /dev/null
printf '' > "$B/.claude/words.txt"
python3 - "$O" "$B" "$V" "$seal" "$day" "$week" "$host" <<'PY'
import hashlib, json, os, subprocess, sys, tempfile
org, anchor, vault, label, day, week, host = sys.argv[1:8]
body = "# Upstream — %s\n\nSEALWORD\n" % day
sha = hashlib.sha256(body.encode()).hexdigest()
rc = {"receipt": "complete", "scope": label, "day": day, "cycle": week,
      "records_ref": "claude/%s/%s-scope-pass" % (host, day), "sha256": sha,
      "judge": "clean", "judge_rev": "aaaaaaaaaaaa", "time": day + "T12:00:00+00:00"}
def commit(repo, branch, files):
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(["git", "clone", "-q", "%s/%s.git" % (org, repo), t], check=True)
        there = subprocess.run(["git", "-C", t, "ls-remote", "--heads", "origin", branch], capture_output=True, text=True).stdout.strip()
        subprocess.run(["git", "-C", t, "checkout", "-q", *(["-B", branch, "origin/" + branch] if there else ["-b", branch])], check=True)
        for rel, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(t, rel)), exist_ok=True)
            open(os.path.join(t, rel), "w", encoding="utf-8").write(text)
        subprocess.run(["git", "-C", t, "add", "-A"], check=True)
        subprocess.run(["git", "-C", t, "commit", "--allow-empty", "-qm", "complete same bytes"], check=True)
        subprocess.run(["git", "-C", t, "push", "-q", "origin", branch], check=True)
commit("vault", "main", {"inbox/upstream/seal.md": body})
commit("seal-knowledge", "claude/%s/%s-scope-pass" % (host, day),
       {"dreams/%s.md" % day: "# Dream\n", "dreams/%s-receipt.json" % day: json.dumps(rc)})
PY
git -C "$V" pull -q --rebase origin main 2>/dev/null
n=$(sessions)
check "$(seal_run) $(CY=seal state)" "0 $n ended complete 0 3 sha" "a later complete receipt of the exact same bytes counts and settles complete"
check "$(CY=seal cy show | python3 -c 'import json,sys; print(json.load(sys.stdin)["end"]["sha256"])')" "$same_sha" "  matching the same text sha256" ;;

reheld-legacy)
echo "legacy held exclusions without receipt_id"
printf '{"account": "acct-n", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-n"}}\n' "$T" > "$T/picked"
printf '#!/bin/sh\ncat "%s/picked"\n' "$T" > "$T/acct"; chmod +x "$T/acct"; mkdir "$T/acct-n"
export WEEKLY_ACCOUNT="$T/acct"; B="$P/seal-knowledge"; fresh; reset_repo seal-knowledge
road seal queue "berths=[\"$host\",\"beta\"]" 'login="acct-n"' 'queue_repo="seal-knowledge"'
printf '#!/bin/sh\nmkdir -p "%s/dreams"\nprintf "# Dream\\n" > "%s/dreams/%s.md"\nprintf "# Upstream — %s\\n\\nSEALWORD\\n" > "%s/dreams/%s-upstream.md"\n' "$B" "$B" "$day" "$day" "$B" "$day" > "$T/held-draft"
seal_run() { rm -f "$slg"; env "$@" WEEKLY_ANY_HOST=1 "$W" aurora --scope seal > "$T/run.out" 2>&1; echo "$? $(sessions)"; }
# 1. Pre-write legacy ended held entry (sha256 only, no receipt_id): resolved durably before reopen/write
sh "$T/held-draft"; (cd "$B" && "$S" record seal --day "$day") > /dev/null 2>&1 || true
r_sha=$("$S" receipt seal --cycle "$week" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["sha256"])')
r_id1=$("$S" receipt seal --cycle "$week" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["receipt_id"])')
CY=seal cy put --due "$(at 6 7 utc)" --close "$(at 7 21 utc)" --deadline "$(at 7 23 utc)" > /dev/null
CY=seal cy claim --hand --claim "$ID" --proof held --sha256 "$r_sha" > /dev/null || true
check "$(CY=seal cy show | python3 -c 'import json,sys; print("receipt_id" in (json.load(sys.stdin).get("end") or {}))')" False "legacy ended held entry starts with no receipt_id"
printf '#!/bin/sh\necho session >> "%s/sessions.log"\nsh "%s/held-draft"\n"%s" record seal --day "%s"\nprintf "#!/bin/sh\\nexit 1\\n" > "%s/seal-knowledge.git/hooks/pre-receive"\nchmod +x "%s/seal-knowledge.git/hooks/pre-receive"\n' \
  "$T" "$T" "$S" "$day" "$O" "$O" > "$T/leg-claude"; chmod +x "$T/leg-claude"
n=$(sessions)
check "$(seal_run WEEKLY_AGAIN=1 WEEKLY_CLAUDE="$T/leg-claude") $(CY=seal state)" "1 $((n + 1)) claimed - 0 1 -" "WEEKLY_AGAIN=1 resolves legacy held entry durably before reopening and claiming"
check "$(CY=seal cy show | python3 -c 'import json,sys; print(json.load(sys.stdin)["ends"][0].get("receipt_id","-"))')" "$r_id1" "  persisting the original receipt_id before the new hold is recorded"
rm -f "$O/seal-knowledge.git/hooks/pre-receive"
export DISPATCH_QUEUE_NOW=$((WED + 11000)); n=$(sessions)
check "$(seal_run DISPATCH_HOST=beta) $(CY=seal state)" "1 $n ended held 1 1 sha" "  and recovery on beta settles the fresh hold without another session"
# 2. Pre-write legacy held entry whose identity cannot be established (0 matching receipts, or 2 ambiguous matching receipts): stops before reopen
git -C "$O/seal-knowledge.git" update-ref -d refs/regatta/cycles
export DISPATCH_QUEUE_NOW=$WED
CY=seal cy put --due "$(at 6 7 utc)" --close "$(at 7 21 utc)" --deadline "$(at 7 23 utc)" > /dev/null
CY=seal cy claim --hand --claim "$ID" --proof held --sha256 "$(printf '%064d' 9)" > /dev/null || true
n=$(sessions)
check "$(seal_run WEEKLY_AGAIN=1) $(CY=seal state)" "1 $n ended held 0 0 sha" "unestablishable legacy held entry (0 receipts) stops without reopening or starting a session"
git -C "$O/seal-knowledge.git" update-ref -d refs/regatta/cycles
reset_repo seal-knowledge; fresh; export DISPATCH_QUEUE_NOW=$WED
put seal-knowledge "$host" "$seal" "$day" "$week" dream name=seal receipt=held unsent=1 time="${day}T07:00:00.000001+00:00"
put seal-knowledge beta "$seal" "$day" "$week" dream name=seal receipt=held unsent=1 time="${day}T07:00:00.000002+00:00"
amb_sha=$("$S" receipt seal --cycle "$week" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["sha256"])')
CY=seal cy put --due "$(at 6 7 utc)" --close "$(at 7 21 utc)" --deadline "$(at 7 23 utc)" > /dev/null
CY=seal cy claim --hand --claim "$ID" --proof held --sha256 "$amb_sha" > /dev/null || true
n=$(sessions)
check "$(seal_run WEEKLY_AGAIN=1) $(CY=seal state)" "1 $n ended held 0 0 sha" "ambiguous legacy held entry (2 matching receipts) stops without reopening or starting a session"
# 3. Recovery on an entry with an unpinned legacy held end after an attempt started: stops and never absorbs a fresh hold
git -C "$O/seal-knowledge.git" update-ref -d refs/regatta/cycles
reset_repo seal-knowledge; fresh; export DISPATCH_QUEUE_NOW=$WED
sh "$T/held-draft"; (cd "$B" && "$S" record seal --day "$day") > /dev/null 2>&1 || true
CY=seal cy put --due "$(at 6 7 utc)" --close "$(at 7 21 utc)" --deadline "$(at 7 23 utc)" > /dev/null
CY=seal cy claim --hand --claim "$ID" --proof held --sha256 "$r_sha" > /dev/null || true
CY=seal cy reopen --why=manual > /dev/null
CY=seal cy claim --hand --claim "00112233445566bb" > /dev/null
sh "$T/held-draft"; (cd "$B" && "$S" record seal --day "$day") > /dev/null 2>&1 || true
export DISPATCH_QUEUE_NOW=$((WED + 11000)); n=$(sessions)
check "$(seal_run DISPATCH_HOST=beta) $(CY=seal state)" "1 $n claimed - 0 1 -" "recovery with an unpinned legacy held end refuses and never absorbs the fresh hold"
check "$(CY=seal cy show | python3 -c 'import json,sys; print("receipt_id" in json.load(sys.stdin)["ends"][0])')" False "  leaving the store untouched"
# 4. A complete receipt in git: nothing will write, so an identity that cannot be found stops nothing
legacy_put() { git -C "$O/seal-knowledge.git" update-ref -d refs/regatta/cycles 2>/dev/null
  reset_repo seal-knowledge; fresh; export DISPATCH_QUEUE_NOW=$WED
  CY=seal cy put --due "$(at 6 7 utc)" --close "$(at 7 21 utc)" --deadline "$(at 7 23 utc)" > /dev/null
  CY=seal cy claim --hand --claim "$ID" --proof held --sha256 "$(printf '%064d' 9)" > /dev/null || true; }
legacy_put; put seal-knowledge "$host" "$seal" "$day" "$week" both name=seal rev=aaaaaaaaaaaa; git -C "$V" pull -q origin main; n=$(sessions)
check "$(seal_run WEEKLY_AGAIN=1) $(CY=seal state)" "0 $n ended complete 0 1 sha" "a legacy held week put right since ends by its complete receipt, no session"
check "$(seal_run WEEKLY_AGAIN=) $(CY=seal state)" "0 $n ended complete 0 1 sha" "  and a later plain start leaves the ended week alone, whatever its history holds"
check "$(seal_run WEEKLY_AGAIN=1 | cut -d' ' -f2) $(CY=seal state)" "$n ended complete 0 1 sha" "  while WEEKLY_AGAIN=1, which would write, is refused: that hold cannot be pinned any more" ;;

scopes)
echo "a confidential scope"
fresh; road seal queue "berths=[\"$host\"]"; n=$(sessions)
WEEKLY_ANY_HOST=1 "$W" aurora --scope seal > /dev/null 2>&1; rc=$?
check "$rc $(sessions) $(grep -q 'its registry entry names no login' "$slg" && echo said) $(CY=seal state)" "1 $n said none - 0 0 -" "that names no login: refused, no claim" ;;

sealed)
echo "a confidential scope with a login"
printf '{"account": "acct-n", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-n"}}\n' "$T" > "$T/picked"
printf '#!/bin/sh\ncat "%s/picked"\n' "$T" > "$T/acct"; chmod +x "$T/acct"; mkdir "$T/acct-n"
export WEEKLY_ACCOUNT="$T/acct"; B="$P/seal-knowledge"; H="claude/$host"; fresh; reset_repo seal-knowledge
seal_run() { rm -f "$slg"; WEEKLY_ANY_HOST=1 "$W" aurora --scope seal > /dev/null 2>&1; echo "$? $(sessions)"; }
road seal queue "berths=[\"$host\"]" 'login="acct-n"'; mkdir -p "$B/evolve"; n=$(sessions)
put seal-knowledge "$host" "$seal" "$day" "$week" dream name=seal rev=aaaaaaaaaaaa; git -C "$V" pull -q origin main; git -C "$B" fetch -q origin "$H/$day-scope-pass:$H/$day-scope-pass"
printf '# Evolve\n\nNothing.\n' > "$B/evolve/$day.md"; echo '{' > "$B/evolve/$day.findings.json"
check "$(seal_run) $(CY=seal state)" "1 $n queued - 1 0 -" "its dream recorded, and Evolve's drafts here cannot be: half a pass, given back"
printf '{"version": 1, "scope": "%s", "cycle": "%s", "cutoff": "%sT05:00:00+00:00", "findings": []}\n' "$seal" "$week" "$day" > "$B/evolve/$day.findings.json"
export DISPATCH_QUEUE_NOW=$((WED + 1200)); echo "held the day's pull request is a draft" > "$T/pr-says"
check "$(seal_run) $(CY=seal state) $(grep -c '^FAILED .*no ready pull request lands it' "$slg")" "1 $n queued - 1 0 - 1" "  drafts that can be, and the dream's pull request held: FAILED, no try spent"
rm -f "$T/pr-says"
check "$(seal_run) $(CY=seal state) $(git -C "$O/seal-knowledge.git" show "$H/$day-scope-pass:evolve/$day-receipt.json" | grep -c complete)" "0 $n ended complete 1 0 sha 1" "  drafts that can be: recorded under the next claim, and the entry ends"
anew; reset_repo seal-knowledge; mkdir -p "$B/evolve"; put seal-knowledge "$host" "$seal" "$day" "$week" dream name=seal rev=aaaaaaaaaaaa
git -C "$V" pull -q origin main; git -C "$B" fetch -q origin "$H/$day-scope-pass:$H/$day-scope-pass"
printf '# Evolve\n\nNothing.\n' > "$B/evolve/$day.md"
printf '{"version": 1, "scope": "%s", "cycle": "%s", "cutoff": "%sT05:00:00+00:00", "findings": []}\n' "$seal" "$week" "$day" > "$B/evolve/$day.findings.json"
check "$(seal_run) $(CY=seal state) $(git -C "$O/seal-knowledge.git" show "$H/$day-scope-pass:evolve/$day-receipt.json" | grep -c complete)" "0 $n ended complete 1 0 sha 1" "the week ended by the dream already, and drafts here: recorded all the same"
road seal queue "berths=[\"$host\"]" 'login="acct-n"' 'queue_repo="hidden-queue"'; rm -f "$V/bulletin.md"
seal_run > /dev/null
check "$(grep -c hidden-queue "$slg" | sed 's/[1-9].*/log/') $(grep -rl hidden-queue "$V" --include='*.md' | wc -l | tr -d ' ')" "log 0" "a store that cannot be told: its repo is named in the log alone, never the vault's bulletin" ;;
*) echo "pass-claim: no section $1" >&2; exit 2 ;;
esac

echo; if [ "$fails" -eq 0 ]; then echo "pass-claim $1: all ok"; else echo "pass-claim $1: $fails failed"; exit 1; fi
