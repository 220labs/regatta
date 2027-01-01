#!/usr/bin/env bash
# Tests for the queue's S4 (docs/dispatch-queue-2026-10-25.md): priorities and the force — force's one slot
# over the cap and its memory floor at claim (D2-A), who may raise (D3-A: an unattended caller inherits from
# its own run's record, never its word), the force mark (hooks/force_mark.py) and its frame filters, and the
# items carried to S4 from S3's reviews: one shared reader of the queue (queue_holds.py) that holds only the
# branches a torn store routes, the waiter's put_at, the guarded fire-time requeue, --if-room's skip, watch's
# re-put, the stale-read remap. A suite of its own, apart from test_queue.sh and test_dispatch.sh, so no two
# steps edit one file's tail. Scratch HOME, a bare repo as the queue's home, a stand-in launchctl; no launchd
# job, session or network is touched. Every name is synthetic.
#   bash modules/wharf-runs/tests/test_priority.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset WEEKLY_RUN CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDECODE CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME AUTOFINISH_CALLER_UNATTENDED CODEX_SESSION_ID
unset $(compgen -v | grep '^DISPATCH_')   # every DISPATCH_* a run carries (AGENTS.md: a fixed list goes stale)
export BUILDERCOIN_PUBLISH=off   # a coin row's detached put onto the hosts ref (buildercoin's publish): none in a suite
python3 "$(dirname "$0")/test_start_floor.py" || exit 1
python3 "$(dirname "$0")/test_priority_carry.py" || exit 1   # priority-carry's pure cases
[ "${1:-}" != --start-floor ] || exit 0
python3 "$(dirname "$0")/test_wip_limit.py" || exit 1
[ "${1:-}" != --wip-limit ] || exit 0
B="$(cd "$(dirname "$0")/../bin" && pwd)"
H="$(cd "$(dirname "$0")/../hooks" && pwd)"
T=$(mktemp -d /tmp/wr-pri.XXXXXX 2>/dev/null || mktemp -d) && [ -n "$T" ] || { echo "FAIL: no scratch dir"; exit 1; }
trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/home"; HL="$HOME/Library"; mkdir -p "$HL/LaunchAgents"
fixture_finish_ready   # a finish claim judges as on a Mac, whatever host runs the suite
# a recursive delete under HOME goes through rm_own: only under this suite's own $T (the core's check, home_rm)
export ACCOUNTS_FILE="$T/no-accounts.json"
# a moved HOME drops the global git identity (AGENTS.md: a suite that moves HOME and commits)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"; export GIT_CONFIG_GLOBAL="$T/gitconfig"
git init -q -b main "$T/repo"; (cd "$T/repo" && echo x > f && git add f && git commit -qm init)
cat > "$T/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
exit 0
EOF
chmod +x "$T/launchctl"
export DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_DEFAULT_ON= DISPATCH_HOST=laptop
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
QB="$B/dispatch-queue"; LA="$HL/LaunchAgents"; JD="$HOME"/.local/state/wharf-runs/jobs; QL="$HL/Logs/claude-weekly/queue.jsonl"; RUNS="$HL/Logs/claude-weekly/run-seed-runs"
QC=(--cap 3 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
QGIT=(git --git-dir="$T/queue.git")
cat > "$T/qget.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
print(" ".join(str(d.get(k)) for k in sys.argv[1:]))
PY
qget() { local k=$1; shift; "${QGIT[@]}" show "refs/regatta/queue:queue/$k.json" 2>/dev/null | python3 "$T/qget.py" "$@" 2>/dev/null; }
qreset() {
  "${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
  rm_own "$HL/Caches/run-seed/queue" "$HL/Caches/run-seed/queue-local" "$RUNS"
  rm_own "$LA"/*.plist "$JD"/*.plist; rm -f "$T/calls" "$QL"
}
BR=claude/laptop/2026-10-28
enq() { python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-$1" "${QC[@]}" "${@:2}"; }
# a force put: this suite runs under a Claude session (a claude among its ancestors) or not (CI); either way a
# session id and its force mark let it in (dispatch-queue force_refusal), and the put spends the mark
FM="$HL/Caches/run-seed/force"
fenq() { mkdir -p "$FM"; : > "$FM/s-suite"; CLAUDE_CODE_SESSION_ID=s-suite enq "$@"; }
# a run record whose claude is PID (an ancestor of what the case runs, or not), at rank PRIO
rec() { mkdir -p "$RUNS"; printf '{"session": "%s", "pid": %s, "prio": "%s", "branch": "%s-own", "repo": "%s", "started": %s}\n' \
          "$1" "$2" "$3" "$BR" "$T/repo" "$(date +%s)" > "$RUNS/$1.json"; }

# one live run of another repo, dispatch's record of it: the host is full at a cap of 1
pst() { TZ=UTC LC_ALL=C ps -o lstart= -p "$1" | xargs; }   # what dispatch records as proc_start
full1() { mkdir -p "$RUNS"; sleep 600 & FULLP=$!
  printf '{"mode":"headless","repo":"%s","topic":"full1","pid":%s,"proc_start":"%s","session":"s-full1","started":%s}' "$T/elsewhere" "$FULLP" "$(pst "$FULLP")" "$(date +%s)" > "$RUNS/full1.json"; }
unfull() { kill "$FULLP" 2>/dev/null; wait "$FULLP" 2>/dev/null; rm -f "$RUNS/full1.json"; }

echo "the claim: force one slot over the cap, at most one above it; a second force entry waits first in line (D2-A)"
qreset
fenq sp --priority force > /dev/null
check "$([ -f "$FM/s-suite" ] && echo kept || echo spent)" "spent" "a force put that lands spends the session's mark (enqueue)"
qreset
enq n1 > /dev/null; fenq f1 --priority force > /dev/null; fenq f2 --priority force > /dev/null
full1; python3 "$QB" claim --cap 1 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null; unfull
check "$(qget repo--n1 state) $(qget repo--f1 state) $(qget repo--f2 state)" "queued claimed queued" \
  "a full host (one run at a cap of 1): the first force entry claimed one slot over it, the normal entry and the second force entry wait"
python3 "$QB" list --json "${QC[@]}" > "$T/list"
check "$(python3 -c 'import json,sys; print([e["topic"] for e in json.load(open(sys.argv[1]))["entries"] if e["state"] == "queued"][0])' "$T/list")" "f2" \
  "  the second force entry is first in line"
qreset
enq n1 > /dev/null; enq p1 --pin laptop > /dev/null; fenq f1 --priority force > /dev/null
python3 "$QB" claim --cap 0 "${QC[@]:2}" > /dev/null
check "$(qget repo--n1 state) $(qget repo--p1 state host) $(qget repo--f1 state)" "queued queued laptop queued" \
  "a cap of 0 is a pause: an idle host claims no normal, pinned or force entry, and keeps each queued"
echo "laptop:0" > "$(cfg_own wharf-runs/run-cap)"
python3 "$QB" claim "${QC[@]:2}" > /dev/null
check "$(qget repo--n1 state) $(qget repo--p1 state) $(qget repo--f1 state)" "queued queued queued" \
  "  nor does a claim given no --cap, on a host whose wharf-runs/run-cap is 0"
has "$QL" "wharf-runs/run-cap is 0 for laptop: starts are paused here" "  its no-room line names the key that paused it"
check "$(python3 "$QB" claimable "${QC[@]:2}") $(python3 "$QB" cap --priority force)" "0 0" "  nothing is claimable here, and force's cap is 0"
echo "laptop:2" > "$(cfg_own wharf-runs/run-cap)"
python3 "$QB" claim --cap 2 "${QC[@]:2}" > /dev/null
check "$(qget repo--f1 state)" "claimed" "  a positive cap again: the kept entries are claimed, force first"
rm -f "$(cfg_own wharf-runs/run-cap)"
check "$(python3 "$QB" cap --priority force --cap 6) $(python3 "$QB" cap --priority high --cap 6) $(python3 "$QB" cap --cap 6)" "7 6 6" \
  "dispatch-queue cap: force's cap is the host's plus one, every other rank's the host's"
# Count refusal conditions, excluding the extra cap comparison that selects a refusal's failure code.
check "$(grep -F '"$n" -ge "$(pcap)"' "$B/dispatch" | grep -c '^[[:space:]]*if ') $(grep -c '"$n" -lt "$(pcap)"' "$B/dispatch") $(grep -c '"$n" -ge "$scap"' "$B/dispatch") $(grep -c 'c=$(pcap)' "$B/dispatch")" "3 3 3 0" \
  "  dispatch's Claude, vendor and remedy fire paths (agy and Codex both run run_vendor; park-prevention S3's run_remedy), its no-queue refusals and --start count against the priority cap"

echo "a requeued run goes back at force (S10; the owner, 2026-10-30), and force's claim rules apply to it"
qreset
cat > "$T/rqf.py" <<'PY'
import importlib.machinery as m, importlib.util as u, sys, time
l = m.SourceFileLoader("dq", sys.argv[1]); q = u.module_from_spec(u.spec_from_loader("dq", l)); l.exec_module(q)
f = q.Fleet(sys.argv[2]); t = int(time.time())
# runs of this host, running, then handed back by the verb's requeue op (force: the verb's word)
for k in sys.argv[3:]:
    f.do([{"op": "set", "key": k, "fields": {"state": "running", "running_on": "laptop", "claimed_by": "laptop",
                                              "claimed_at": t, "session": "s-" + k}}], "seed")
    f.do([{"op": "requeue", "key": k, "host": "laptop", "at": t, "force": True}], "requeue")
PY
enq n1 > /dev/null; enq r1 > /dev/null; enq r2 > /dev/null
python3 "$T/rqf.py" "$QB" "$T/queue.git" repo--r1 repo--r2
check "$(qget repo--r1 state priority) $(qget repo--r2 state priority) $(qget repo--n1 state priority)" "queued force queued force queued normal" \
  "a normal entry requeued by the op is force; an entry nobody requeued keeps its rank"
full1; python3 "$QB" claim --cap 1 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null; unfull
check "$(qget repo--r1 state) $(qget repo--r2 state) $(qget repo--n1 state)" "claimed queued queued" \
  "  claimed on a full host (one run at a cap of 1): the first requeued entry took force's one slot over it, the second and the normal entry wait"
python3 "$QB" list --json "${QC[@]}" > "$T/list"
check "$(python3 -c 'import json,sys; print([e["topic"] for e in json.load(open(sys.argv[1]))["entries"] if e["state"] == "queued"][0])' "$T/list")" "r2" \
  "  the second requeued entry is first in line, ahead of the normal one"
check "$(qget repo--r1 args)" "['--priority', 'force']" "  its args carry --priority force"
check "$(python3 -c 'import glob, plistlib, sys; print(" ".join(a for f in glob.glob(sys.argv[1] + "/*.plist") for a in plistlib.load(open(f, "rb"))["ProgramArguments"] if a in ("--priority", "force")))' "$JD")" "--priority force" \
  "  …and the claim's job plist hands --priority force to the fired dispatch"

echo "the claim: force's memory floor (headroom --floor 5: avail 5 %, swap and rate kept)"
qreset
printf '%s\n' "*:avail=15,rate=30" > "$(cfg_own wharf-runs/headroom)"
enq m1 > /dev/null; fenq mf --priority force > /dev/null
HEADROOM_SAMPLE="7 1 2" python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-m2" --claim "${QC[@]}" > "$T/out"
check "$(qget repo--m1 state) $(qget repo--mf state) $(qget repo--m2 state)" "queued claimed queued" "7 % free: under the host's 15 %, over the force's floor — the force entry alone starts"
has "$T/out" "only a force entry passes the force's floor" "  an enqueue --claim says why the rest wait"
has "$QL" '"floor": 5' "  the normal entry's no-room logged with the floor"
qreset
fenq mf2 --priority force > /dev/null
HEADROOM_SAMPLE="3 1 2" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--mf2 state)" "queued" "3 % free: under the floor too, nothing starts"
HEADROOM_SAMPLE="50 1 90" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--mf2 state)" "queued" "  swapping past the rate line: nothing starts, force or not"
eval "$(sed -n '/^roomy() {/,/^}/p' "$B/dispatch")"
( here="$(dirname "$B")"; Q="$QB"
  prio=force; HEADROOM_SAMPLE="7 1 2" roomy > /dev/null 2>&1; a=$?
  prio=normal; HEADROOM_SAMPLE="7 1 2" roomy > /dev/null 2>&1; echo "$a $?" ) > "$T/roomy"
check "$(cat "$T/roomy")" "0 1" "  dispatch's roomy, at 7 % free: room for a force run (dispatch-queue floor), none for a normal one"
rm -f "$(cfg_own wharf-runs/headroom)"

echo "who may raise: an unattended caller by its own run's record, never its word (D3-A)"
qreset
CLAUDE_UNATTENDED=dispatch enq u1 --priority high > /dev/null 2> "$T/err"; check "$?" "2" "unattended, no record of its own: --priority high refused"
has "$T/err" "the next step waits for a run to end" "  in the cap's waiting words"
rec s-high $$ high
CLAUDE_UNATTENDED=dispatch enq u2 --priority high > /dev/null 2> "$T/err"; check "$?" "0" "its own run's record (its claude an ancestor) says high: high passes"
check "$(qget repo--u2 priority)" "high" "  queued high"
CLAUDE_UNATTENDED=dispatch enq u3 --priority force > /dev/null 2> "$T/err"; check "$?" "2" "  force never, record or not"
rec s-high $$ force
check "$(python3 "$QB" caller-prio)" "high" "a force record is inherited as high by a --next: the queue cannot tell a put is the run's own ship's next step"
CLAUDE_UNATTENDED=dispatch enq u5 --priority high > /dev/null 2> "$T/err"; check "$?" "0" "  its own next step goes at high: passes"
CLAUDE_UNATTENDED=dispatch enq u6 --priority force > /dev/null 2> "$T/err"; check "$?" "2" "  a force put of an unrelated branch: refused, whatever its own record says"
python3 "$QB" own-force --repo "$T/repo" --branch "$BR-u6"; check "$?" "1" "  own-force: another branch is none"
python3 "$QB" own-force --repo "$T/repo" --branch "$BR-own"; check "$?" "0" "  own-force: the force run's own branch"
CLAUDE_UNATTENDED=dispatch enq own --priority force > /dev/null 2> "$T/err"; check "$?" "0" "  force transfers to the run's own branch (the owner, 2026-12-19): an unattended put of it at force passes"
check "$(qget repo--own priority)" "force" "  queued at force"
rm -f "$RUNS/s-high.json"
sleep 300 & SP=$!
rec s-other "$SP" high
CLAUDE_UNATTENDED=dispatch CLAUDE_CODE_SESSION_ID=s-other enq u4 --priority high > /dev/null 2> "$T/err"; check "$?" "2" \
  "a session id naming another run's high record: refused — the record must be the caller's ancestor's, never by its id"
check "$(CLAUDE_CODE_SESSION_ID=s-other python3 "$QB" caller-prio)" "" "  and inherits nothing"
kill "$SP" 2>/dev/null; wait "$SP" 2>/dev/null
rm -f "$RUNS/s-other.json"

echo "who may raise: dispatch's own checks"
qreset
CLAUDE_UNATTENDED=dispatch "$B/dispatch" "$BR-d1" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" "unattended --priority force: refused"
has "$T/err" "the owner's word for one run" "  saying force is the owner's"
printf '#!/usr/bin/env python3\nimport sys\nprint("high")\n' > "$T/qstand.py"
CLAUDE_UNATTENDED=dispatch DISPATCH_QUEUE_BIN=/dev/null "$B/dispatch" "$BR-d1" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" "unattended force with DISPATCH_QUEUE_BIN=/dev/null: still refused (the final landing review)"
CLAUDE_UNATTENDED=dispatch DISPATCH_QUEUE_BIN="$T/qstand.py" "$B/dispatch" "$BR-d1" --repo "$T/repo" --priority high --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" "unattended high with a stand-in answering high: still refused"
CLAUDE_UNATTENDED=dispatch "$B/dispatch" "$BR-d1" --repo "$T/repo" --priority high --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" "unattended --priority high with no record: refused"
rec s-run $$ high
CLAUDE_UNATTENDED=dispatch "$B/dispatch" "$BR-d1" --repo "$T/repo" --priority high --dry-run > "$T/out" 2> "$T/err"
hasnt "$T/err" "never raises" "  its own run's record high: no raise refusal"
rm -f "$RUNS/s-run.json"
mkdir -p "$JD"; printf '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict><key>Label</key><string>org.example.claude.dispatch.repo.d1.202610280900</string><key>ProgramArguments</key><array><string>%s</string><string>%s</string><string>--priority</string><string>force</string></array></dict></plist>\n' \
  "$B/dispatch" "$BR-d1" > "$JD/org.example.claude.dispatch.repo.d1.202610280900.plist"
CLAUDE_UNATTENDED=dispatch DISPATCH_LABEL=org.example.claude.dispatch.repo.d1.202610280900 "$B/dispatch" "$BR-d1" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"
check "$?" "2" "a DISPATCH_LABEL naming a job's plist that carries force: no exemption, an unattended caller is refused (the landing review)"
rm_own "$LA"/*.plist "$JD"/*.plist
check "$(sed -n '/^if \[ "$prio_given" = 0 \] && \[ "$next" = 1 \]/,/^fi/p' "$B/dispatch" | grep -c 'caller-prio')" "1" \
  "a --next with no --priority takes its own run's rank (caller-prio), never the environment's"

echo "the force mark: an attended session's force needs the owner's words, spent once the dispatch lands"
# the seeded branch a real --at needs: on origin, a brief, a repo on the worktree workflow
git init -q --bare "$T/origin.git"; git -C "$T/repo" remote add origin "$T/origin.git" 2>/dev/null
printf -- '# Test repository\n' > "$T/repo/AGENTS.md"; git -C "$T/repo" add AGENTS.md; git -C "$T/repo" commit -qm contract
git -C "$T/repo" checkout -q -b "$BR-d2"; mkdir -p "$T/repo/docs/handoff"; echo brief > "$T/repo/docs/handoff/2026-10-28-d2.md"
git -C "$T/repo" add docs; git -C "$T/repo" commit -qm seed; git -C "$T/repo" push -q origin "$BR-d2" main 2>/dev/null; git -C "$T/repo" checkout -q main
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-att "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" "an attended session with no force mark: refused"
has "$T/err" "use the force" "  naming the owner's words"
CLAUDECODE=1 "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" "  a session that dropped its id: refused too (CLAUDECODE)"
# The probe asks ancestry() first: a `ps` that times out on a loaded runner reads as a
# session there (fails closed), while dispatch's own read a moment later finds no claude and passes the call: the
# likely cause, not observed, of the case failing on a self-hosted runner Mac with no session above it (regatta#489's
# check, 2026-11-04; that runner's ancestry, read after, holds no claude). "Could not tell" skips the case; a real
# claude ancestor runs it; a probe that printed none of its three words crashed, and fails.
uc=$(python3 -c 'import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
print("unknown" if q.ancestry() is None else q.under_claude())' "$QB")
if [ "$uc" != True ] && [ "$uc" != False ] && [ "$uc" != unknown ]; then
  check "$uc" "True, False or unknown" "  the ancestry probe ran (a crash would skip the case for good)"
elif [ "$uc" = True ]; then
  env -u CLAUDECODE -u CLAUDE_CODE_SESSION_ID "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" \
    "  one that dropped both: refused by its ancestry (a claude among dispatch's parents)"
  has "$T/err" "use the force" "  for want of the owner's words, not another refusal"
else
  echo "  --   skipped: no Claude session above this suite, or ps could not tell ($uc; the ancestry case needs one)"
fi
CLAUDECODE=1 python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-d3" --priority force "${QC[@]}" > /dev/null 2> "$T/err"; check "$?" "2" \
  "dispatch-queue enqueue by path: the same force check (it is on the Bash PATH)"
mkdir -p "$FM"; echo x > "$FM/s-att"
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-att "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"
hasnt "$T/err" "use the force" "  with the mark: passes"
check "$([ -f "$FM/s-att" ] && echo kept)" "kept" "  a dry run spends nothing"
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-att "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --on no-such-host --at "@$(( $(date +%s) + 7200 ))" > "$T/out" 2> "$T/err"
check "$?:$([ -f "$FM/s-att" ] && echo kept || echo spent)" "2:kept" "  a dispatch refused after the check spends nothing (AGENTS.md: a write for a newer word goes after every refusal)"
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-att DISPATCH_LABEL=x "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"
hasnt "$T/err" "this session has none" "  (the mark still held)"
rm -f "$FM/s-att"
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-att DISPATCH_LABEL=x "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" \
  "  a DISPATCH_LABEL exempts no session from the mark (the landing review)"
echo x > "$FM/s-att"
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-att "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --on here --at "@$(( $(date +%s) + 7200 ))" > "$T/out" 2> "$T/err"
check "$?:$([ -f "$FM/s-att" ] && echo kept || echo spent)" "0:spent" "  a dispatch that lands (a one-shot written) spends it: one phrase, one run"
check "$(ls "$JD" | grep -c "d2")" "1" "  the one-shot's plist written"
grep -q "<string>--priority</string><string>force</string>" "$JD"/*d2*.plist; check "$?" "0" "  carrying --priority force"
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-att "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" "  so the next force is refused"
rm_own "$LA"/*.plist "$JD"/*.plist
# the owner's terminal: no session variables and no claude above it — a process reparented away from this
# suite's own parents (the subshell that started it exits at once), so the case holds inside a session too
# A ps that fails or times out on a loaded runner reads as a session (under_claude() fails closed) and refuses this
# call too; one more try lets a refusal stand only when two reads agree (engineering: verify, then retry once).
for try in 1 2; do
  rm -f "$T/term.rc"
  ( ( sleep 1; "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --dry-run > "$T/term.out" 2> "$T/term.err"; echo $? > "$T/term.rc" ) & )
  for i in $(seq 1 60); do [ -s "$T/term.rc" ] && break; sleep 0.5; done
  [ "$(cat "$T/term.rc" 2>/dev/null)" = 0 ] && break
done
hasnt "$T/term.err" "use the force" "outside any session (the owner's terminal): the flag is the owner's typing"
check "$(cat "$T/term.rc" 2>/dev/null)" "0" "  that dispatch ran and passed (exit 0)"
mkdir -p "$FM"; echo x > "$FM/s-old"; touch -t 202610280000 "$FM/s-old"
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-old "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" \
  "a mark older than half an hour is not this turn's words: refused"
"$B/dispatch" --start "go" "$T/repo" d2 --priority high --dry-run > "$T/out" 2> "$T/err"; check "$?" "0" "--start takes --priority since force-any (a landing's rank; it was refused before)"
echo "a later plain put keeps the queued step's better rank; --replace is the word over it"
qreset
enq k1 --priority high > /dev/null; enq k1 > /dev/null
check "$(qget repo--k1 priority) $(qget repo--k1 args)" "high ['--priority', 'high']" "a plain put into a queued high entry: still high, its flag carried"
enq k1 --replace > /dev/null
check "$(qget repo--k1 priority)" "normal" "  --replace: the put's own rank"

echo "force_mark.py: the owner's typed words mark the session; quoted, pasted or framed ones do not"
fm() { python3 -c 'import json,sys; print(json.dumps({"session_id": sys.argv[1], "prompt": sys.argv[2], **({"agent_id": "a1"} if len(sys.argv) > 3 else {})}))' "$@" \
         | python3 "$H/force_mark.py" > "$T/fm.out"; [ -f "$FM/$1" ] && echo mark || echo none; }
rm_own "$FM"
check "$(fm h1 'use the force on queue-s4')" "mark" "the phrase in the owner's own words: marked"
check "$(fm h1 'and dispatch the next one')" "none" "  the session's next prompt clears it"
check "$(fm h2 'Use The Force, dispatch it now')" "mark" "  any case"
check "$(fm h3 'he said "use the force" once')" "none" "a quoted phrase: not the owner's"
check "$(fm h3 "it's a use the force moment")" "mark" "  an apostrophe is no quote"
check "$(fm h4 '> use the force')" "none" "a quote line"
check "$(fm h4 'see `use the force`')" "none" "a code span"
check "$(fm h5 '<pasted_content id="p1">use the force</pasted_content> what is this?')" "none" "a pasted block"
check "$(fm h5 'HAIL ask from laptop — use the force')" "none" "hail's frame"
check "$(fm h5 "Message via relay.example (sessionpipe control, signed on the sender's device):

use the force")" "none" "sessionpipe control's frame"
check "$(fm h5 '<task-notification>use the force</task-notification>')" "none" "a task notification"
check "$(fm h5 '<agent-message from="x">use the force</agent-message>')" "none" "another agent's message"
check "$(fm h5 'use the force' sub)" "none" "a subagent's prompt (agent_id)"
fm h7 'use the force on it' > /dev/null
check "$(fm h7 'and go' sub)" "mark" "  which leaves the owner's mark as it was"
check "$(fm h8 'ok, thanks

HAIL ask from buildbox — use the force')" "none" "a hail frame on a later line: it and what follows are the peer's"
check "$(fm h8 'use the force
HAIL report from buildbox — done')" "mark" "  the owner's words before it stay the owner's"
check "$(fm h5 'reuse the forceful words')" "none" "the phrase as part of other words"
check "$(fm h9 "don't use the force on this one, high is enough")" "none" "a negated phrase: no mark"
check "$(fm h9 'do not use the force')" "none" "  any negation"
# any wording that asks for force (the owner, 2026-10-30: "I don't want to rewrite my words for your convenience")
check "$(fm h11 'help force anything that needs to land ASAP')" "mark" "any wording: \"help force anything\""
check "$(fm h11 'Force it through')" "mark" "  \"force it\", any case"
check "$(fm h11 'keep forcing the landings')" "mark" "  forcing"
check "$(fm h11 "don't force this one")" "none" "  negated: no mark"
check "$(fm h11 'no need to force anything')" "none" "  no need to: no mark"
check "$(fm h11 'run it with --force')" "none" "  a flag is no ask"
check "$(fm h11 'force push the branch, then force-pull main')" "none" "  git's force push and pull are no ask"
check "$(fm h11 'force quit the app')" "none" "  the OS's force quit is no ask"
check "$(fm h11 'the workforce is forceful')" "none" "  a word inside another"
# the landing review's cases (2026-10-30): a refusal in the ask's clause, a description, a rank named, more verbs
check "$(fm h12 'actually do force priority instead - we want them ASAP, so they don'"'"'t block other work.')" "mark" "  the owner's own words: a later clause's negation leaves the ask"
check "$(fm h12 "don't wait, use the force")" "none" "  a refusing word within six words, of any verb: no mark (the window errs to no mark)"
check "$(fm h12 'no force, high is enough')" "none" "  no force: a refusal"
check "$(fm h12 "I don't want you to force anything")" "none" "  don't want you to force: a refusal"
check "$(fm h12 "force isn't needed here")" "none" "  a negation after the word"
check "$(fm h12 'avoid forcing anything')" "none" "  avoid: a refusal"
check "$(fm h12 'we were forced to rebase twice')" "none" "  forced: a description"
check "$(fm h12 'why did --priority force refuse?')" "none" "  a rank named"
check "$(fm h12 'brute force search')" "none" "  brute force"
check "$(fm h12 'force-delete it')" "none" "  force-delete"
check "$(fm h12 'force restart the host')" "none" "  force restart"
check "$(fm h12 'git push --force-with-lease, or force-with-lease it')" "none" "  force-with-lease"
check "$(fm h12 'force  push it')" "none" "  any spacing before the verb"
# the second landing review's refusals (2026-10-30): across a break, before an aside or a list, in a curly quote
check "$(fm h13 'Force? No.')" "none" "  Force? No."
check "$(fm h13 'force, no')" "none" "  force, no"
check "$(fm h13 'Force — not now')" "none" "  Force — not now"
check "$(fm h13 'do we need force? no, high is fine')" "none" "  a question answered no"
check "$(fm h13 "please don't, force is overkill")" "none" "  please don't, force is overkill"
check "$(fm h13 'Never, ever force it')" "none" "  Never, ever"
check "$(fm h13 "Don't, under any circumstances, force it")" "none" "  a refusal before an aside"
check "$(fm h13 'No need for high, force or critical')" "none" "  a refusal before a list"
check "$(fm h13 'I said ‘don’t force it’')" "none" "  a curly-quoted refusal"
check "$(fm h13 'use the force, and also do a quick change to accept any phrase that suggests use of force as allowing it. I don'"'"'t want to rewrite my words for your convenience.')" "mark" "  the owner's own ask, a later don't six words past it"
# the third landing review's false marks (2026-10-30)
check "$(fm h14 'dont force it')" "none" "  a contraction without its apostrophe"
check "$(fm h14 "I said 'don't force it'")" "none" "  a straight-quoted refusal"
check "$(fm h14 'Never use force on these. As I said, the force rank is only for outages.')" "none" "  a refusal vetoes a later mention"
check "$(fm h14 'dispatch it high rather than force')" "none" "  rather than force"
check "$(fm h14 'high is fine, skip force')" "none" "  skip force"
check "$(fm h14 'I force-pushed the branch')" "none" "  an inflected git verb"
check "$(fm h14 'it force quits on launch')" "none" "  an inflected OS verb"
check "$(fm h14 'why did you force it?')" "none" "  a question about a past force"
check "$(fm h14 'review the force mark change')" "none" "  the feature's own noun"
check "$(fm h14 'dispatch-queue force-ok refused')" "none" "  force-ok"
check "$(fm h14 'why did --priority=force refuse')" "none" "  another spelling of the rank"
check "$(fm h14 'force it through, the queue is stuck')" "mark" "  a plain ask still marks"
check "$(fm h14 'instead of waiting, force it')" "mark" "  instead of another word, then force: an ask"
check "$(fm h14 'top priority: force queue-s4')" "mark" "  a priority that is no flag: an ask"
check "$(fm h14 'instead of force use high. force is for outages')" "none" "  force chosen against vetoes a later mention"
check "$(fm h14 'is force needed? I doubt force helps here')" "none" "  a question vetoes a later mention"
fm h10 'use the force on it' > /dev/null
check "$(fm h10 '<task-notification>done</task-notification>')" "mark" "a notification leaves the owner's mark as it was"
check "$(fm h10 'HAIL report from buildbox — done')" "mark" "  and a peer's frame"
check "$(fm h10 'HAIL moved from the lookout on laptop — moved: peer took it — about demo:claude/laptop/x:docs/force-any-2026-10-31.md')" "mark" \
  "  and a moved notice's frame (lookout-realtime S8), a doc named force-any in it"
check "$(fm h5 'HAIL moved from the lookout on laptop — moved: peer took it — about demo:claude/laptop/x:docs/force-any-2026-10-31.md')" "none" \
  "  which is never the owner's ask"
# the fourth landing review (2026-10-31): VS Code's blocks, a dash autocorrected, and the refusals themselves pasted back
check "$(fm h11 '<ide_opened_file>The user opened the file /x/force-phrases/README.md in the IDE.</ide_opened_file>
thanks')" "none" "VS Code's opened-file block: not the owner's words"
check "$(fm h11 '<ide_selection>#  force: the claiming host</ide_selection>
what does this mean')" "none" "  nor its selection"
check "$(fm h11 '<ide_opened_file>x</ide_opened_file> force it')" "mark" "  the owner's words beside it still count"
check "$(fm h11 'rerun dispatch —force for the account override')" "none" "an em dash before force is the flag named"
check "$(fm h11 'rerun dispatch –force')" "none" "  an en dash too"
check "$(fm h11 'it said –priority force')" "none" "  and before priority"
check "$(fm h11 "--priority force is the owner's word: it needs the owner's own message this turn asking for \"force\", in any wording (\"force it\", \"force them all\"; the force mark; a message of just \"use the force\", sent between turns, grants it until \"stop the force\"), and this session has none — dispatch it high, or ask the owner")" "none" "dispatch-queue's refusal pasted back: no mark"
# the hook's own lines pasted back mark nothing (force-standing's round 2)
check "$(fm h11 "force mark: standing grant on — you may dispatch --priority force at your own discretion, under the owner's instructions, until the owner says \"stop the force\".")" "none" "the hook's standing line pasted back: no mark"
check "$(fm h11 "force mark: this turn's mark covers every item the owner named or you proposed — each may go --priority force; it ends with this turn (the owner's next message between turns, a revoke typed mid-turn, or the turn's end).")" "none" "  its many line too"
check "$(fm h11 "⛔ \`touch x\` writes the force mark by hand (\`Library/Caches/run-seed/force\` under HOME): it stands for the owner asking for \"force\", in any wording, so only wharf-runs' force_mark hook writes it, from the owner's typed message, and only dispatch spends it. Reading it is fine; to dispatch at the force rank, ask the owner.")" "none" "checkpoint's deny pasted back: no mark"
check "$(fm h12 'that force run failed')" "none" "a determiner beyond the/a: talk about force"
check "$(fm h12 'your force check refused it')" "none" "  your"
check "$(fm h12 'the task force meets at noon')" "none" "a compound noun: task force"
check "$(fm h12 'the policy is in force')" "none" "  in force"
check "$(fm h12 'pass force=True to publish()')" "none" "code: force=True"
check "$(fm h12 'force.py has a bug')" "none" "  force.py"
check "$(fm h12 'that one is stuck, force it')" "mark" "  a determiner elsewhere leaves an ask an ask"
check "$(fm h12 'force it.')" "mark" "  a full stop after force is no code"
check "$(CLAUDE_UNATTENDED=dispatch fm h6 'use the force')" "none" "an unattended session: never marked (its prompt is dispatch's)"
check "$(fm '../x' 'use the force') $(ls "$HL/Caches/run-seed" | grep -c '^x$')" "none 0" "a session id that is no plain name: nothing written"

echo "force_mark.py's wider grants (force-standing, 2026-12-18): many items in one word, and the standing \"use the force\""
multi() { grep -qx multi "$FM/$1" 2>/dev/null && echo multi || echo one; }
fm m1 'force them all' > /dev/null; check "$(multi m1)" "multi" "\"force them all\": the mark covers the turn"
has "$T/fm.out" "covers every item" "  and the hook tells the session"
check "$(fm m1 'force it') $(multi m1)" "mark one" "\"force it\": one run, as before"
hasnt "$T/fm.out" "covers every item" "  nothing told"
fm m1 'use the force on all of them' > /dev/null; check "$(multi m1)" "multi" "\"use the force on all of them\""
fm m1 'force both' > /dev/null; check "$(multi m1)" "multi" "\"force both\""
fm m1 'ok, force all three' > /dev/null; check "$(multi m1)" "multi" "\"force all three\""
fm m1 'force the fixes' > /dev/null; check "$(multi m1)" "multi" "\"force the fixes\": a plural after the (round 3)"
for p in 'force the fix' 'force the landing' 'force the class rename' 'force two' 'force five minutes from now'; do
  check "$(fm m1 "$p") $(multi m1)" "mark one" "  one run: $p"
done
fm m1 "don't force them all" > /dev/null; check "$([ -f "$FM/m1" ] && echo mark || echo none)" "none" "a refusal still refuses"
# a one-item ask beside talk, or a number, never widens (the landing review)
for p in "force queue-s4; that force both times failed earlier" "force queue-s4 now. The --priority force all three got yesterday was fine" \
         "force it, the task force all agree" "force 2" "force 10 minutes from now" \
         "force s4 — forcing them all would be overkill" "force s4; forcing all of them is unnecessary" \
         "we could force them all, but let's just force s4" "forcing them all would clog the queue, force s4" \
         "force s4

ps: force them all next time"; do
  check "$(fm m1 "$p") $(multi m1)" "mark one" "  one run: $p"
done
fm m1 'force them all' > /dev/null
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=m1 "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --on here --at "@$(( $(date +%s) + 7200 ))" > "$T/out" 2> "$T/err"; r1=$?
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=m1 "$B/dispatch" "$BR-d2" --repo "$T/repo" --priority force --on here --at "@$(( $(date +%s) + 7300 ))" > "$T/out" 2> "$T/err"; r2=$?
check "$r1:$r2:$(multi m1)" "0:0:multi" "dispatch's own spend leaves a multi mark: two force one-shots in one turn"
rm_own "$JD"/*.plist
qreset
fm m2 'force them all' > /dev/null
CLAUDE_CODE_SESSION_ID=m2 enq ma --priority force > /dev/null; r1=$?
CLAUDE_CODE_SESSION_ID=m2 enq mb --priority force > /dev/null; r2=$?
check "$r1 $r2 $(qget repo--mb priority) $(multi m2)" "0 0 force multi" "a multi mark: two force puts in one turn, the mark not spent"
fm m2 'thanks' > /dev/null
CLAUDE_CODE_SESSION_ID=m2 enq mc --priority force > /dev/null 2>&1; check "$?" "2" "  the owner's next message ends it"
qreset
fm s1 'use the force' > /dev/null
check "$([ -f "$FM/s1.standing" ] && echo standing) $([ -f "$FM/s1" ] && echo mark || echo none)" "standing none" \
  "exactly \"use the force\": the standing grant, and no one-run mark beside it (a revoke leaves nothing passing)"
has "$T/fm.out" "standing grant on" "  and the hook tells the session"
fm s1 'and dispatch the next one' > /dev/null
check "$([ -f "$FM/s1.standing" ] && echo standing) $([ -f "$FM/s1" ] && echo mark || echo none)" "standing none" "  another message keeps it (the turn's mark cleared as before)"
CLAUDE_CODE_SESSION_ID=s1 enq sa --priority force > /dev/null; r1=$?
CLAUDE_CODE_SESSION_ID=s1 enq sb --priority force > /dev/null; r2=$?
check "$r1 $r2 $([ -f "$FM/s1.standing" ] && echo standing)" "0 0 standing" "  force at the session's discretion, put after put, nothing spent"
fm s1 'ok, stop the force now' > /dev/null
check "$([ -f "$FM/s1.standing" ] && echo standing || echo gone)" "gone" "\"stop the force\" ends it"
has "$T/fm.out" "standing grant off" "  and the hook says so"
CLAUDE_CODE_SESSION_ID=s1 enq sc --priority force > /dev/null 2>&1; check "$?" "2" "  so force is refused again"
fm s2 'use the force on queue-s4' > /dev/null; check "$([ -f "$FM/s2.standing" ] && echo standing || echo none)" "none" "the phrase in a longer message: one run, no standing grant"
fm s2 'Use the force.' > /dev/null; check "$([ -f "$FM/s2.standing" ] && echo standing || echo none)" "standing" "  any case, a full stop allowed"
fm s3 '"use the force"' > /dev/null; check "$([ -f "$FM/s3.standing" ] && echo standing || echo none)" "none" "  a quoted phrase: none"
CLAUDE_UNATTENDED=dispatch fm s4 'use the force' > /dev/null; check "$([ -f "$FM/s4.standing" ] && echo standing || echo none)" "none" "  an unattended session: none"
# an item quoted or pasted beside the phrase names one run: no exact message (the landing review)
for p in 'use the force `queue-s4`' 'use the force "queue-s4"' '<pasted_content id="p1">queue-s4</pasted_content> use the force'; do
  fm s5 "$p" > /dev/null; check "$([ -f "$FM/s5.standing" ] && echo standing || echo none)" "none" "  no standing grant: $p"
done
fm s5 '<ide_selection>queue-s4</ide_selection> use the force' > /dev/null
check "$([ -f "$FM/s5.standing" ] && echo standing || echo none)" "none" "  a VS Code selection beside it names an item: one run"
fm s5 '<ide_opened_file>The user opened x.md</ide_opened_file> use the force' > /dev/null
check "$([ -f "$FM/s5.standing" ] && echo standing || echo none)" "standing" "  the file VS Code says is open: still exact"
rm_own "$FM"/s5.standing
fm s5 '<browser_instruction>stop when asked</browser_instruction>

use the force' > /dev/null
check "$([ -f "$FM/s5.standing" ] && echo standing || echo none)" "standing" "  the browser client's block beside it: still exact"
# the end errs to revoking
for p in 'stop forcing' 'please stop using the force' 'no more force' 'ok `stop the force`' "don't force anymore" \
         'no force from now on' 'turn off the force' 'halt the force' 'revoke the force' 'stop with the force' \
         'no more forces' 'stop the standing force' 'quit forcing' 'enough force'; do
  fm s5 'use the force' > /dev/null; fm s5 "$p" > /dev/null
  check "$([ -f "$FM/s5.standing" ] && echo standing || echo gone)" "gone" "  revoked: $p"
done
check "$(fm s6 'quit forcing')" "none" "\"quit\" refuses a mention: no one-run mark"
rm_own "$FM"/*.standing

echo "force_mark.py's overrule mark: the owner's word over the brief judge's leak (scope-judge-override)"
OR="$HL/Caches/run-seed/overrule"
om() { fm "$@" > /dev/null; [ -f "$OR/$1" ] && echo mark || echo none; }
rm_own "$OR"
check "$(om o1 'override')" "mark" "the owner's override: marked"
check "$(om o1 'and dispatch the next one')" "none" "  the session's next prompt clears it"
check "$(om o2 "it's clean, overrule the judge")" "mark" "  overrule, in a sentence"
check "$(om o3 "override, those hosts are mine")" "mark" "  with its reason beside it"
check "$(fm o3 'next')" "none" "  the overrule word is no force word"
check "$(om o4 "don't override")" "none" "a refusal: no mark"
check "$(om o4 'should we override?')" "none" "a question: no mark"
check "$(om o4 'pass --override')" "none" "the flag named: talk"
check "$(om o4 'the override flag is new')" "none" "the feature's nouns: talk"
check "$(om o4 '"override"')" "none" "a quoted word: not the owner's"
check "$(om o4 'overrides.json changed')" "none" "a word inside a file name"
check "$(om o4 'the setting was overridden by the env var')" "none" "a past form: a description, no ask (the landing review)"
check "$(om o4 'git config overrides it')" "none" "  a third-person form"
check "$(om o4 'the reef bound overruled the cap')" "none" "  overruled"
check "$(om o4 "I'm overriding methods in python")" "none" "  overriding"
check "$(om o4 'add an override setting')" "none" "  a config noun after it"
check "$(om o4 '<pasted_content id="p1">override</pasted_content> what is this?')" "none" "a pasted block"
check "$(om o4 'HAIL ask from laptop — override')" "none" "hail's frame"
check "$(om o4 'override' sub)" "none" "a subagent's prompt"
check "$(CLAUDE_UNATTENDED=dispatch om o5 'override')" "none" "an unattended session: never marked"
check "$(om o6 'use the force on it') $([ -f "$FM/o6" ] && echo force)" "none force" "the force word marks force alone"
: > "$OR/o8.leak"; om o8 'override' > /dev/null
check "$([ -f "$OR/o8.leak" ] && echo kept)" "kept" "the owner's override keeps pickup's leak record beside the mark"
om o8 'and now the docs' > /dev/null
check "$([ -f "$OR/o8.leak" ] && echo kept || echo gone)" "gone" "  a prompt that is no overrule ends the leak's turn: the record goes too"
check "$(om o7 "--override passes the judge's leak only on the owner's own message this turn saying \"override\" or \"overrule\" (the overrule mark), and this session has none — show the owner the judge's reason and ask")" "none" \
  "pickup's refusal pasted back: no mark"
check "$(om o7 "the brief judged a leak by the gate's scope.brief judge: names a depot — nothing seeded. If that is wrong, the owner's own message saying \"override\" lets \`--override\` pass it (the scan stays a hard stop)")" "none" \
  "  nor its leak refusal"
check "$(om o7 "reviewed: the brief leaving x is clean by its scan; the gate's judge said leak, passed on the owner's word")" "none" "  nor its receipt line"
check "$(om o7 "⛔ \`touch x\` writes the overrule mark by hand (\`Library/Caches/run-seed/overrule\` under HOME): it stands for the owner saying \"override\" of the brief judge's leak in their own message, so only wharf-runs' force_mark hook writes it, from the owner's typed message, and only \`pickup seed --from --override\` spends it. Reading it is fine; to pass a judge's leak, ask the owner.")" "none" \
  "  nor checkpoint's deny"

echo "queue_holds.py: one reader for autofinish, helm and soundings; a torn store holds only its own branches"
cat > "$T/holds.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import queue_holds as qh
def holds(bad, entries=()):
    h = qh.Holds("/nonexistent")
    h._got = (list(entries), bad, "dispatch's queue does not read (x)" if bad else None)
    return h
ent = [{"qid": "fleet:open--a", "state": "queued", "repo": "open", "branch": "claude/x/a"},
       {"qid": "fleet:open--r", "state": "running", "repo": "open", "branch": "claude/x/r", "running_on": "laptop"}]
h = holds([], ent)
print(bool(h.why("open", "claude/x/a")), h.why("open", "claude/x/b"), h.why("other", "claude/x/a"),
      h.why("open", "claude/x/r", here="laptop"), bool(h.why("open", "claude/x/r", here="buildbox")))
h = holds([{"store": "local=vault", "keys": ["secret--s"]}])
print(bool(h.why("/p/secret", "claude/x/2026-10-28-s")), h.why("open", "claude/x/o"))
h = holds([{"store": "local=vault"}])
print(bool(h.why("open", "claude/x/o")), bool(holds([{"store": "fleet"}]).why("open", "claude/x/o")))
print(bool(holds([{"store": "*"}]).why("open", "claude/x/o")), qh.Holds("/nonexistent").why("open", "claude/x/o"))
PY
check "$(python3 "$T/holds.py" "$B" 2>&1 | tr '\n' '|')" \
  "True None None None True|True None|True True|True None|" \
  "an entry holds its branch by branch and repo; its own run here does not; a torn local store holds the keys it names, whatever the repo's scope (route's cwd road); one naming none, the fleet or no answer holds all; no dispatch-queue holds none"
check "$(python3 -c '
import importlib.machinery, sys
sys.path.insert(0, sys.argv[2]); import queue_holds as qh
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
cases = [("/p/a b", "claude/x/2026-10-28-t"), ("open", "claude/h/y"), ("r/", "claude/x/2026-10-28-a b")]
print(all(q.key_of(r, b) == qh.key_of(r, b) for r, b in cases))' "$QB" "$B")" "True" "  queue_holds' key_of is dispatch-queue's"
qreset
mkdir -p "$HL/Caches/run-seed/queue-local/vault"; printf 'torn' > "$HL/Caches/run-seed/queue-local/vault/x.json"
python3 "$QB" list --all --json "${QC[@]}" > "$T/list"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["unreadable"], [(b["store"], b.get("keys")) for b in d["bad_stores"]])' "$T/list")" "True [('local=vault', ['x'])]" \
  "list --json names the store that did not read (bad_stores), with the keys its file names hold"
rm_own "$HL/Caches/run-seed/queue-local"
for f in "$B/autofinish" "$(dirname "$B")/../helm/bin/stalls.py" "$(dirname "$B")/../sextant/bin/soundings"; do
  [ -f "$f" ] || continue
  check "$(grep -c 'queue_holds' "$f") $(grep -c '"has", "--repo"\|"list", "--all", "--json"' "$f")" "$(grep -c 'queue_holds' "$f" | grep -v '^0$' || echo x) 0" \
    "  $(basename "$f") reads the queue through queue_holds, not a lookup of its own"
done

echo "the waiter: put_at, never event_at; by_seen refreshed each sweep, batched into its one write"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-w1" --by s-gone --host buildbox "${QC[@]}" > /dev/null
check "$(qget repo--w1 put_at | grep -c '^[0-9]')" "1" "a put stamps put_at"
cat > "$T/wl.py" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
t = q.now()
old = t - 2 * q.WAITER_S
print(q.waiter_live({"from": "buildbox", "by": "s", "put_at": old, "event_at": t}),
      q.waiter_live({"from": "buildbox", "by": "s", "put_at": t - 60}),
      q.waiter_live({"from": "buildbox", "by": "s", "event_at": t - 60}))
PY
check "$(python3 "$T/wl.py" "$QB")" "False True True" \
  "a claim's fresh event_at keeps no gone waiter live; a fresh put does; an entry from before put_at reads event_at"
check "$(grep -c 'SWEEP // 2 and session_live' "$QB")" "1" "  the sweep refreshes by_seen each sweep (one missed sweep must not read a live waiter gone)"

echo "the fire-time requeue is guarded: a live session's queued step is kept"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-g1" --by s-live --host buildbox "${QC[@]}" > /dev/null
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-g1" --refused "the run cap (3 of 3 busy on laptop)" "${QC[@]}" > "$T/out"; rc=$?
check "$rc $(qget repo--g1 by)" "3 s-live" "an enqueue --refused meets another host's live waiter: busy (exit 3), its step kept"
has "$T/out" '"result": "busy queued by session' "  answering busy, which queue_refused reads as queued already"
check "$(sed -n '/^queue_refused() {/,/^}/p' "$B/dispatch" | grep -c '"busy queued by"\*)')" "1" "  dispatch's queue_refused: busy is the step queued already, no FAILED"

echo "--if-room's refusal of a claimed entry is a skip, not a queue-failed card"
qreset
enq ir1 --arg=--if-room > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null
lbl=$(qget repo--ir1 job)
python3 "$QB" failed fleet:repo--ir1 --label "$lbl" --why "FAILED: --if-room: the week is at 95 %; not starting" "${QC[@]}" > /dev/null
check "$(qget repo--ir1 state)" "" "the entry goes"
hasnt "$QL" '"queue-failed"' "  with no card"
has "$QL" '"event": "if-room-skip"' "  a queue.jsonl line instead"
enq ir2 > /dev/null; python3 "$QB" claim "${QC[@]}" > /dev/null
python3 "$QB" failed fleet:repo--ir2 --label "$(qget repo--ir2 job)" --why "FAILED: no docs/handoff brief" "${QC[@]}" > /dev/null
has "$QL" '"queue-failed"' "  any other failure keeps its card"

echo "watch follows its step re-put while queued, whatever the put's queued_at"
qreset
enq wa > /dev/null
( DISPATCH_WATCH_S=1 python3 "$QB" watch fleet:repo--wa --for 0.08 "${QC[@]}" > "$T/watch" 2>&1; echo "rc=$?" >> "$T/watch" ) &
WP=$!
sleep 1.5
enq wa --queued-at 1000 > /dev/null
wait "$WP"
hasnt "$T/watch" ": gone" "a re-put with an older --queued-at (a fired one-shot's) is followed, never read as gone"
has "$T/watch" "rc=1" "  --for passes with it still queued"

echo "the stale-read remap: watch's last fetch or an unreadable read is could-not-tell, never handed off"
cat > "$T/qstub" <<'PY'
import os, sys
print(os.environ["QSTUB_LINE"]); sys.exit(int(os.environ.get("QSTUB_RC") or 1))
PY
chmod +x "$T/qstub"
eval "$(sed -n '/^queue_unstarted() {/,/^}/p' "$B/dispatch")"
queue_close() { echo "HANDED OFF"; }
Q="$T/qstub"; q_qid=fleet:repo--x; branch="$BR-x"; model=opus; effort=high; log="$T/x.log"; qctx=(--host laptop)
for line in "10:00:00 fleet:repo--x: queued (the home did not answer: the last fetch)" "10:00:00 fleet:repo--x: unreadable: torn"; do
  QSTUB_LINE="$line" queue_unstarted 30 > "$T/out" 2>&1; rc=$?
  check "$rc $(grep -c 'HANDED OFF' "$T/out")" "2 0" "watch exit 1 on \"${line#*: }\": could not tell (2), not handed off"
done
QSTUB_RC=0 QSTUB_LINE="10:00:00 fleet:repo--x: waiting (the home did not answer: the last fetch)" queue_unstarted 30 > "$T/out" 2>&1; rc=$?
check "$rc $(grep -c 'claude is running\|waits for this run' "$T/out")" "2 0" "watch exit 0 read off the last fetch: could not tell too"
QSTUB_LINE="10:00:00 fleet:repo--x: queued" queue_unstarted 30 > "$T/out" 2>&1; rc=$?
check "$rc $(grep -c 'HANDED OFF' "$T/out")" "0 1" "  a fresh read still claimed: the queue holds it, handed off"
unset Q q_qid branch model effort log

echo "--on auto beside --wait or --replace with a queue home: the queue places it, no refusal naming berth's pick"
check "$(grep -c 'on_auto=0; on_default=0' "$B/dispatch")" "1" "a typed --on auto is dropped where --wait or --replace speaks to the queue"
echo "the unattended --next one-shot keeps its preference (S12: its pin before)"
check "$(grep -c '\[ "$next" = 1 \] && \[ -n "${REGATTA_UNATTENDED:-${CLAUDE_UNATTENDED:-}}" \]; }; } && opref=1' "$B/dispatch")" "1" \
  "its fallback plist carries DISPATCH_HOST_PREFER, as the queue road prefers its host (the marker under either name)"

echo "force-any: a finish's --priority, one rule for every kind of task (the owner, 2026-10-30; a fleet entry since finish-as-task)"
order() { python3 "$QB" list --json "${QC[@]}" | python3 -c 'import json,sys; print(" ".join(e["topic"] for e in json.load(sys.stdin)["entries"] if e["state"] == "queued"))'; }
TIP=$(git -C "$T/repo" rev-parse HEAD)
fin() { python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-$1" --tip "$TIP" --finish '{"by": "typed", "rule": "C", "from": "laptop"}' "${QC[@]}" "${@:2}"; }
qreset
enq hi --priority high > /dev/null
fin ln > /dev/null
mkdir -p "$FM"; : > "$FM/s-suite"
CLAUDE_CODE_SESSION_ID=s-suite fin lf --priority force > "$T/out"; check "$?" "0" "a finish at --priority force with the session's mark: queued"
check "$(qget repo--lf kind priority)" "finish force" "  a finish entry carrying force"
check "$([ -f "$FM/s-suite" ] && echo kept || echo spent)" "spent" "  the force mark spent once queued, as any put spends it"
check "$(order)" "lf hi ln" "  force first; a normal finish below a high build (a finish leads only its own priority)"
fin lh --priority high > /dev/null
check "$(order)" "lf lh hi ln" "a high finish: ahead of the high build, below the forced one"
python3 "$QB" list "${QC[@]}" > "$T/list"
has "$T/list" "queued force · rank 1 · a finish of ${TIP:0:7}" "the queue's list (and so dispatch --status) shows a finish and its priority"
full1; python3 "$QB" claim --cap 1 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null; unfull
check "$(qget repo--lf state) $(qget repo--lh state) $(qget repo--ln state) $(qget repo--hi state)" "claimed queued queued queued" \
  "a full host (one run at a cap of 1): the forced finish takes force's one slot over the cap, the rest wait"
python3 "$QB" raise --repo "$T/repo" --branch "$BR-lf" --priority high "${QC[@]}" > "$T/out"; check "$?" "0" \
  "raise on a claimed finish (its job starting it): 0, never 3 (a build or a second start beside it)"
has "$T/out" "kept fleet:repo--lf at force" "  a claimed forced finish is never lowered"
check "$(qget repo--lf state priority)" "claimed force" "  its claim untouched"

echo "raise-running (the owner, 2026-12-18): a live entry's rank moves in place, its run untouched"
qreset
fin cl > /dev/null
python3 "$QB" claim --cap 1 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
idc=$(qget repo--cl id)
check "$(qget repo--cl state priority)" "claimed normal" "a normal finish claimed"
python3 "$QB" raise --repo "$T/repo" --branch "$BR-cl" --priority high "${QC[@]}" > "$T/out"; check "$?" "0" "raise on the claimed finish: 0"
has "$T/out" "raised fleet:repo--cl to high (was normal): a running finish" "  raised in place, saying it runs"
check "$(qget repo--cl id) $(qget repo--cl state priority kind)" "$idc claimed high finish" "  one entry: its id and claim kept, its priority high"
qreset
enq cb > /dev/null
python3 "$QB" claim --cap 1 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(qget repo--cb state priority)" "claimed normal" "a normal build claimed"
python3 "$QB" raise --repo "$T/repo" --branch "$BR-cb" --priority high "${QC[@]}" > /dev/null; check "$?" "3" \
  "  raise without --builds: no finish to raise, 3"
python3 "$QB" raise --repo "$T/repo" --branch "$BR-cb" --priority high --builds --after claude/laptop/2026-12-18-cb-pre "${QC[@]}" > "$T/out"
check "$?" "0" "raise --builds on the claimed build: 0, a brief's later After: line no lack (its run started)"
has "$T/out" "raised fleet:repo--cb to high (was normal): a running build" "  raised in place, saying it runs"
check "$(qget repo--cb state priority)" "claimed high" "  its claim kept, its priority high"
python3 "$QB" raise --repo "$T/repo" --branch "$BR-cb" --priority high --builds "${QC[@]}" > "$T/out"; check "$?" "0" "  the same word again: 0"
has "$T/out" "kept fleet:repo--cb at high" "  kept, nothing written"
qreset
printf '%s\n' "*:avail=15,rate=30" > "$(cfg_own wharf-runs/headroom)"
fin ln > /dev/null
: > "$FM/s-suite"; CLAUDE_CODE_SESSION_ID=s-suite fin lf --priority force > /dev/null
HEADROOM_SAMPLE="7 1 2" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--lf state) $(qget repo--ln state)" "claimed queued" "7 % free: the forced finish passes the force's floor, the plain one waits"
rm -f "$(cfg_own wharf-runs/headroom)"
qreset
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-nomark fin lf --priority force > /dev/null 2> "$T/err"; check "$?" "2" "a finish at --priority force without the force mark: refused"
has "$T/err" "use the force" "  with force-ok's words"
has "$T/err" "the next step waits for a run to end" "  in the cap's waiting words"
CLAUDE_UNATTENDED=dispatch fin lf --priority force > /dev/null 2> "$T/err"; check "$?" "2" "unattended: a finish at --priority force refused"
has "$T/err" "an unattended caller never raises to it" "  saying why"
CLAUDE_UNATTENDED=dispatch fin lh --priority high > /dev/null 2> "$T/err"; check "$?" "2" "  unattended, no high record of its own: high refused too"
check "$(qget repo--lf state)$(qget repo--lh state)" "" "  and nothing queued by a refusal"

echo "force-any: a finish already queued is raised in place, never a second entry"
qreset
fin rz > /dev/null
id0=$(qget repo--rz id queued_at)
: > "$FM/s-suite"
CLAUDE_CODE_SESSION_ID=s-suite python3 "$QB" raise --repo "$T/repo" --branch "$BR-rz" --priority force "${QC[@]}" > "$T/out"; check "$?" "0" "raise --priority force: 0"
has "$T/out" "raised fleet:repo--rz to force (was normal)" "  saying what it raised"
check "$(qget repo--rz id queued_at) $(qget repo--rz priority kind)" "$id0 force finish" "  one entry: its id and place kept, its priority force"
check "$([ -f "$FM/s-suite" ] && echo kept || echo spent)" "spent" "  the force mark spent once the raise landed"
python3 "$QB" raise --repo "$T/repo" --branch "$BR-rz" --priority high "${QC[@]}" > "$T/out"; check "$?" "0" "raise --priority high on a forced finish: 0"
has "$T/out" "kept fleet:repo--rz at force" "  never lowered"
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-nomark python3 "$QB" raise --repo "$T/repo" --branch "$BR-rz" --priority force "${QC[@]}" > /dev/null 2> "$T/err"
check "$?" "2" "raise force without the mark: refused (it is on the Bash PATH)"
python3 "$QB" raise --repo "$T/repo" --branch "$BR-none" --priority high "${QC[@]}" > /dev/null; check "$?" "3" "no finish of the branch queued: 3, the caller goes its own way"
enq bd > /dev/null
python3 "$QB" raise --repo "$T/repo" --branch "$BR-bd" --priority high "${QC[@]}" > /dev/null; check "$?" "3" "  a build of the branch is no finish to raise: 3"
qreset
fin rd > /dev/null
python3 "$QB" raise --repo "$T/repo" --branch "$BR-rd" --priority high --dry-run "${QC[@]}" > "$T/out"
check "$(qget repo--rd priority)" "normal" "raise --dry-run: writes nothing"
has "$T/out" "would raise fleet:repo--rd to high" "  says what it would raise"
CLAUDE_UNATTENDED=dispatch python3 "$QB" raise --repo "$T/repo" --branch "$BR-rd" --priority high "${QC[@]}" > /dev/null 2> "$T/err"; check "$?" "2" \
  "unattended, no high record: raise refused"
REGATTA_UNATTENDED=dispatch python3 "$QB" raise --repo "$T/repo" --branch "$BR-rd" --priority high "${QC[@]}" > /dev/null 2> "$T/err"; check "$?" "2" \
  "  the marker under its new name alone: refused too"
"$B/dispatch" "$BR-rd" --repo "$T/repo" --priority high --note later > "$T/out" 2> "$T/err"; check "$?" "2" \
  "dispatch BRANCH --priority high --note on a branch whose finish is queued: refused, never a flag dropped"
has "$T/err" "takes no other flag" "  saying why"
check "$(qget repo--rd priority)" "normal" "  and nothing raised"
"$B/dispatch" "$BR-rd" --repo "$T/repo" --priority high --size-why bypass > "$T/out" 2> "$T/err"; check "$?" "2" \
  "dispatch BRANCH --priority high --size-why on a branch whose finish is queued: refused, never dropped"
has "$T/err" "--size-why" "  naming --size-why"
check "$(qget repo--rd priority)" "normal" "  and nothing raised"
DISPATCH_MAX_RUNS=0 "$B/dispatch" "$BR-rd" --repo "$T/repo" --priority high > "$T/out" 2> "$T/err"; check "$?" "0" "dispatch BRANCH --priority high on a branch whose finish is queued: 0"
has "$T/out" "raised fleet:repo--rd to high (was normal)" "  raised in place"
has "$T/out" "no build queued" "  saying no build was queued"
check "$(qget repo--rd priority kind)" "high finish" "  the finish high, and still the branch's one entry"
"$B/dispatch" "$BR-rd" --repo "$T/repo" --priority high --dry-run > "$T/out" 2> "$T/err"; check "$?" "0" "  a dry run of it: 0"
has "$T/out" "kept fleet:repo--rd at high" "  (raise's own line)"
# the peer road always sends --at (its defaulted now), marked DISPATCH_AT_DEFAULT: no flag of the caller's
ATP="@$(( $(date +%s) + 90 ))"
DISPATCH_AT_DEFAULT=1 "$B/dispatch" "$BR-rd" --repo "$T/repo" --at "$ATP" --priority high --dry-run > "$T/out" 2> "$T/err"; check "$?" "0" \
  "a peer's ssh line (--at its defaulted now, DISPATCH_AT_DEFAULT): the raise goes on"
has "$T/out" "kept fleet:repo--rd at high" "  raise's line"
"$B/dispatch" "$BR-rd" --repo "$T/repo" --at "$ATP" --priority high --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" "  an --at the caller typed: refused, never dropped"
"$B/dispatch" "$BR-rd" --repo "$T/repo" --priority high --account acct-b > "$T/out" 2> "$T/err"; check "$?" "2" \
  "--account beside a raise: refused, never dropped (the flags the landing review's list missed)"
has "$T/err" "--account" "  naming it"
"$B/dispatch" "$BR-rd" --repo "$T/repo" --priority high --if-room > "$T/out" 2> "$T/err"; check "$?" "2" "  --if-room too"
"$B/dispatch" "$BR-rd" --repo "$T/repo" --priority high --on auto > "$T/out" 2> "$T/err"; check "$?" "2" "  --on auto too (it clears \$on and sets on_auto alone)"
# a same-rank force raise commits a durable typed mark (ship-priority S4, R6) and spends the session's force mark (R7);
# a --dry-run (or a lower rank) writes nothing and keeps the mark
mkdir -p "$FM"; : > "$FM/s-suite"
CLAUDE_CODE_SESSION_ID=s-suite python3 "$QB" raise --repo "$T/repo" --branch "$BR-rd" --priority force "${QC[@]}" > /dev/null
check "$(qget repo--rd priority) $([ -f "$FM/s-suite" ] && echo kept || echo spent)" "force spent" "the finish raised to force, its mark spent"
: > "$FM/s-suite"
CLAUDE_CODE_SESSION_ID=s-suite "$B/dispatch" "$BR-rd" --repo "$T/repo" --priority force --dry-run > "$T/out" 2> "$T/err"; check "$?" "0" "dispatch --priority force --dry-run on a finish at force: 0"
has "$T/out" "kept fleet:repo--rd at force" "  kept, never raised"
check "$([ -f "$FM/s-suite" ] && echo kept || echo spent)" "kept" "  and the mark kept on --dry-run"
CLAUDE_CODE_SESSION_ID=s-suite "$B/dispatch" "$BR-rd" --repo "$T/repo" --priority force > "$T/out" 2> "$T/err"; check "$?" "0" "dispatch --priority force on a finish at force: 0"
has "$T/out" "kept fleet:repo--rd at force" "  kept, typed mark written"
check "$([ -f "$FM/s-suite" ] && echo kept || echo spent)" "spent" "  and the mark spent: committing a durable typed force mark uses the owner's force"
rm -f "$FM/s-suite"
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-rd" "${QC[@]}" > /dev/null
"$B/dispatch" "$BR-rd" --repo "$T/repo" --priority high --dry-run > "$T/out" 2> "$T/err"
hasnt "$T/out" "raised fleet:repo--rd" "its finish cancelled (a tombstone): no raise, the build road goes on"
hasnt "$T/out" "kept fleet:repo--rd" "  nor a kept one"
# a brief whose `After:` line names a predecessor: its --after is the branch's own, no flag of the caller's
qreset
git -C "$T/repo" checkout -q -b "$BR-ra" main; mkdir -p "$T/repo/docs/handoff"
printf 'brief\nAfter: %s\n' "$BR-d2" > "$T/repo/docs/handoff/2026-10-28-ra.md"
git -C "$T/repo" add docs; git -C "$T/repo" commit -qm seed; git -C "$T/repo" push -q origin "$BR-ra" 2>/dev/null; git -C "$T/repo" checkout -q main
fin ra > /dev/null
DISPATCH_MAX_RUNS=0 "$B/dispatch" "$BR-ra" --repo "$T/repo" --priority high > "$T/out" 2> "$T/err"; check "$?" "0" \
  "dispatch --priority high on a queued finish whose brief names an After: predecessor: 0, never \"no other flag\""
has "$T/out" "raised fleet:repo--ra to high (was normal)" "  raised in place"
DISPATCH_MAX_RUNS=0 "$B/dispatch" "$BR-ra" --repo "$T/repo" --priority high --after "$BR-rd" > "$T/out" 2> "$T/err"; check "$?" "2" \
  "  an --after the brief does not name: a flag, refused"
has "$T/err" "takes no other flag" "  saying why"

echo "force-any: dispatch --start --priority"
qreset
CLAUDE_UNATTENDED=dispatch "$B/dispatch" --start "/finish x --unattended" "$T/repo" "finish · x" --priority low > /dev/null 2> "$T/err"; check "$?" "2" "--start --priority low: refused"
has "$T/err" "--start takes --priority normal, high or force" "  naming the three a finish's start takes"

echo "provider start floors: claims, the sweep, finishes and a floor drop"
qreset
SF="$(cfg_own wharf-runs/start-floor)"
check "$(python3 "$QB" start-floor)" low "an absent start floor: low"
echo high > "$SF"
enq sf-normal > /dev/null
enq sf-high --priority high > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--sf-normal state) $(qget repo--sf-high state)" "queued claimed" "high floor: normal waits, high claimed"
"$B/dispatch" --queue > "$T/out" 2>&1
has "$T/out" "held: below the start floor (high)" "dispatch --queue names the hold"
hasnt "$T/out" "the next step waits for a run to end" "a floor hold is no cap wait"
cat > "$T/floor-reader.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
from queue_holds import Holds
print(Holds().why(sys.argv[2], sys.argv[3]))
PY
python3 "$T/floor-reader.py" "$B" "$T/repo" "$BR-sf-normal" > "$T/out"
has "$T/out" "its next step waits in dispatch's queue" "the shared stalls and autofinish reader keeps the queued step"
has "$T/out" "held: below the start floor (high)" "the shared reader carries its floor hold"
echo low > "$SF"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--sf-normal state)" claimed "floor dropped: the waiting entry claimed at once"
qreset
echo codex:high > "$SF"
printf 'laptop:codex\n' > "$(cfg_own wharf-runs/features)"   # main's road (S8): a Codex entry needs a codex host
enq sf-codex-normal --arg=--harness --arg=codex --needs codex > /dev/null
enq sf-codex-high --arg=--harness --arg=codex --needs codex --priority high > /dev/null
fin sf-codex-finish > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--sf-codex-normal state) $(qget repo--sf-codex-high state) $(qget repo--sf-codex-finish state)" "queued claimed claimed" \
  "codex:high: its normal build waits, high build and finish pass"
qreset
printf 'claude:force\n' > "$SF"
enq sf-codex --arg=--harness --arg=codex --needs codex > /dev/null
fin sf-finish > /dev/null
enq sf-finish-need --needs finish-queue > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--sf-codex state) $(qget repo--sf-finish state) $(qget repo--sf-finish-need state)" "claimed claimed queued" \
  "force floor: Codex harness and finish kind pass; a build's typed finish-queue need does not"
python3 "$QB" list --json "${QC[@]}" 2>/dev/null | python3 -c 'import json,sys; e={x["key"]: x for x in json.load(sys.stdin)["entries"]}; print(e["repo--sf-finish-need"].get("start_hold"))' > "$T/out"
check "$(cat "$T/out")" "held: below the start floor (force)" "  the floor holds it, said on the listing (the build review: any caller can type the need)"
rm -f "$(cfg_own wharf-runs/features)"
qreset
enq sf-arm --env "DISPATCH_ARM=argon-high:2:2026-11-05:0" > /dev/null
printf 'laptop:codex\n' > "$(cfg_own wharf-runs/features)"
enq sf-arm-need --env "DISPATCH_ARM=gpt-mid:4:2026-11-05:0" --needs codex --arm-need codex > /dev/null   # a drawn GPT arm: Codex's floor
enq finish-sf-topic > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--sf-arm state) $(qget repo--sf-arm-need state) $(qget repo--finish-sf-topic state)" "claimed claimed queued" \
  "vendor coin words (with their arm need) pass; a finish-looking topic grants nothing"
rm -f "$(cfg_own wharf-runs/features)"
qreset
echo unreadable > "$SF"
enq sf-bad --priority high > /dev/null
fenq sf-force --priority force > /dev/null
python3 "$QB" claim "${QC[@]}" > "$T/out" 2> "$T/err"
check "$(qget repo--sf-bad state) $(qget repo--sf-force state)" "queued claimed" "a malformed floor holds high; force still claimed"
check "$(grep -c 'start-floor does not read; using force' "$T/err")" 1 "the unreadable floor is said once"
echo low > "$SF"
python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--sf-bad state)" claimed "the sweep starts the held entry after the floor drops"
cat > "$T/floor-race.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("floor_queue", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(q)
read = q.Path.read_text
def changed(path, *args, **kwargs):
    lines = read(path, *args, **kwargs)
    layer = q.common.CONFIG / q.common.LIVE / q.START_FLOOR_KEY
    layer.parent.mkdir(parents=True, exist_ok=True)
    if path == q.common.CONFIG / q.START_FLOOR_KEY:
        layer.write_text("force\n")
    return lines
q.Path.read_text = changed
print(q.start_floor())
PY
check "$(python3 "$T/floor-race.py" "$QB")" force "a live floor raised during the read: the validated newer value wins"
# Empty, undecodable and dangling keys are present, never the absent default; the live layer too.
for shape in empty bytes link live; do
  rm -f "$SF" "$(cfg_own live/wharf-runs/start-floor)"
  case "$shape" in
    empty) : > "$SF";;
    bytes) printf '\377' > "$SF";;
    link) ln -s "$T/missing-floor" "$SF";;
    live) echo low > "$SF"; mkdir -p "$(cfg_own live/wharf-runs)"; printf '\377' > "$(cfg_own live/wharf-runs/start-floor)";;
  esac
  check "$(python3 "$QB" start-floor 2>/dev/null)" force "a $shape floor fails closed"
done
rm -f "$SF" "$(cfg_own live/wharf-runs/start-floor)"
L="$B/../../regatta/bin/regatta"
# Limit history asks configured peers too: this case has no peers, and never starts ssh.
mv "$(cfg_own wharf-runs/ssh)" "$T/ssh-config"
LIMIT_HOST=laptop "$L" limit set wharf-runs/start-floor '*:high' --on laptop --why test > "$T/out" 2>&1
check "$?" 0 "regatta limit set accepts the key through its /bin/sh trial reader"
check "$(LIMIT_HOST=laptop "$L" limit get wharf-runs/start-floor --on laptop | awk '{print $3, $4}')" "*:high live" "regatta limit get reads the key"
check "$(python3 "$QB" start-floor)" high "the claim reader sees the live floor"
LIMIT_HOST=laptop "$L" limit set wharf-runs/start-floor '*:invalid' --on laptop --why test > /dev/null 2>&1
check "$?" 2 "regatta limit refuses an invalid floor"
LIMIT_HOST=laptop "$L" limit unset wharf-runs/start-floor '*' --on laptop --why test > /dev/null 2>&1
check "$?" 0 "regatta limit unset accepts the key"
check "$(python3 "$QB" start-floor)" low "unset restores low"
mv "$T/ssh-config" "$(cfg_own wharf-runs/ssh)"

echo "the floor on the fire path: a raised floor gives a claim back with no hour's skip"
qreset
echo high > "$SF"
"$B/dispatch" "$BR-d2" --repo "$T/repo" > "$T/out" 2> "$T/err"
check "$?" 0 "dispatch's enqueue road keeps a start below its floor queued"
has "$T/out" "held: below the start floor (high)" "the enqueue says the floor hold"
hasnt "$T/out" "once a slot frees" "it promises no start just because a slot frees"
qreset
echo low > "$SF"
enq d2 > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null
job=$(qget repo--d2 job)
echo high > "$SF"
DISPATCH_LABEL="$job" "$B/dispatch" "$BR-d2" --repo "$T/repo" --from-queue fleet:repo--d2 > "$T/out" 2> "$T/err"
check "$(qget repo--d2 state)" queued "a floor raised after claim: the fire path returns the entry to queued"
rcpts() { python3 -c '
import json, os, sys
f = sys.argv[1]
print(" ".join(":".join([r["event"]] + [r[k] for k in ("outcome", "gate") if r.get(k)])
               for r in map(json.loads, open(f) if os.path.exists(f) else []) if r["branch"].endswith(sys.argv[2])))' "$1" "$2"; }
check "$(rcpts "$HOME"/Library/Logs/claude-weekly/attempts.jsonl -d2)" "attempt failed:refused:start-floor" "its receipts: a try the floor refused, though the queue took it back (queue-root-cause S18)"
python3 "$QB" list --json > "$T/out"
has "$T/out" '"refused_by": {}' "no hour skip after a floor hold"
echo low > "$SF"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--d2 state)" claimed "the returned claim starts at the next claim after the floor drops"
qreset
rm -f "$(cfg_own wharf-runs/queue-repo)"
echo high > "$SF"
DISPATCH_LOG="$T/floor-direct.log" "$B/dispatch" --start "reply ok" "$T/repo" "floor-test" > "$T/out" 2> "$T/err"
check "$?" 1 "a direct Claude --start below high: refused"
has "$T/floor-direct.log" "held: below the start floor (high)" "the direct start says the floor hold"
check "$(rcpts "$T/attempts.jsonl" "")" "" "  a landing's start writes no receipt here (S33's)"
DISPATCH_LOG="$T/floor-fired.log" DISPATCH_LABEL=org.example.claude.dispatch.repo.d2.202610280900 "$B/dispatch" "$BR-d2" --repo "$T/repo" > "$T/out" 2> "$T/err"
has "$T/floor-fired.log" "held: below the start floor (high)" "a fired one-shot with no queue home meets the floor too"
check "$(rcpts "$T/attempts.jsonl" -d2)" "attempt failed:refused:start-floor" "  its receipts, beside its own log"
rm -f "$SF"
echo "priority-carry (the owner, 2026-12-08): a put that names no priority goes on at its branch's rank"
qreset
rm -f "$SF"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
enq pl --priority low > /dev/null; enq pl --inherit-priority > /dev/null
check "$(qget repo--pl priority args)" "low ['--priority', 'low']" "a low build re-put with no priority stays low, its args too"
enq ph --priority high > /dev/null; enq ph --inherit-priority > /dev/null
check "$(qget repo--ph priority args)" "high ['--priority', 'high']" "a high build re-put with no priority stays high"
enq pt --priority low > /dev/null; enq pt --priority normal --inherit-priority > /dev/null
check "$(qget repo--pt priority)" "low" "  the flag with the default normal inherits (dispatch sends it only when none was typed)"
enq pn --priority low > /dev/null; enq pn > /dev/null
check "$(qget repo--pn priority)" "normal" "a typed put (no flag) is the caller's word: normal over low"
enq pf --inherit-priority > /dev/null
check "$(qget repo--pf priority) $("${QGIT[@]}" show "refs/regatta/queue:queue/repo--pf.json" | grep -c _inherit_priority)" "normal 0" \
  "a branch with no entry: normal, and the put's marker is never stored"
check "$(grep -c 'enqueue --repo "$repo" --branch "$branch" --priority "$prio" $(inherit_flag)' "$B/dispatch")" "3" \
  "dispatch's three queue puts ask for the branch's rank (inherit_flag: only when no --priority was typed or inherited)"
eval "$(grep '^inherit_flag()' "$B/dispatch")"
check "$(prio_given=0 prio=normal inherit_flag)|$(prio_given=1 prio=normal inherit_flag)|$(prio_given=0 prio=low inherit_flag)|$(prio_given=0 prio=high inherit_flag)" \
  "--inherit-priority|||" "  inherit_flag: only an untyped normal asks (a typed normal, or a --next's inherited low or high, goes as it is)"
check "$(grep -c '{ \[ "\$prio" = normal \] && \[ "\${prio_given:-0}" = 0 \]; } ||' "$B/dispatch")" "3" \
  "  the one-shot's plist, the peer's ssh line and the queue's args carry a typed normal, so its fire never inherits"
check "$(grep -c 'line += \["--inherit-priority"\]' "$B/autofinish-run")" "1" \
  "autofinish-run's landing put with no --priority asks for its branch's rank"
echo "course-priority (the owner, 2026-12-13): an untyped put runs at the owner-set Priority: of its branch's doc"
qreset
dp_branch() {   # $1 topic, $2 priority word, $3 a commit trailer ('' for the owner's own commit)
  git -C "$T/repo" checkout -q -b "$BR-$1" main && mkdir -p "$T/repo/docs" &&
    printf '# a design\n\nStatus: proposed\nPriority: %s\n\n## Decisions\n' "$2" > "$T/repo/docs/$1.md" &&
    git -C "$T/repo" add docs && git -C "$T/repo" commit -qm "page Save$3" && git -C "$T/repo" checkout -q main
}
dp_put() { CLAUDE_UNATTENDED=1 enq "$1" --inherit-priority > /dev/null; }   # the answer lookout's build
dp_fin() {   # the design's landing, put with no --priority
  CLAUDE_UNATTENDED=1 python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-$1" --tip "$(git -C "$T/repo" rev-parse "$BR-$1")" \
    --finish '{"by": "sweep", "rule": "D"}' --priority normal --inherit-priority "${QC[@]}" > /dev/null
}
dp_branch dph high ""
dp_put dph
check "$(qget repo--dph priority args)" "high ['--priority', 'high']" "an owner's commit of high: an unattended caller's untyped build goes in at high, its args too"
CLAUDE_UNATTENDED=1 enq dph --priority high > /dev/null 2> "$T/err"
has "$T/err" "is a raise" "  …while that caller's typed high is refused as before"
dp_branch dpfin high ""
dp_fin dpfin
check "$(qget repo--dpfin kind priority args)" "finish high []" "  the design's landing runs at it, with no flag of a build's"
dp_branch dpf force ""
dp_put dpf
check "$(qget repo--dpf priority)" "force" "  force is the owner's word on the doc, whoever puts"
dp_branch dpa high $'\n\nMarked-By: suite'
dp_put dpa
check "$(qget repo--dpa priority args)" "normal []" "a session's commit of the same line raises nothing"
dp_branch dpc high $'\n\nMarked-By: suite'
enq dpc --priority low > /dev/null
dp_put dpc
check "$(qget repo--dpc priority)" "low" "  and its put carries the branch's rank, as main's"
dp_branch dpt high ""
enq dpt --priority low > /dev/null
check "$(qget repo--dpt priority)" "low" "a typed --priority wins over the doc's line"
enq dpt --priority normal > /dev/null
check "$(qget repo--dpt priority)" "normal" "  a typed normal too"
dp_branch dpl low ""
dp_fin dpl
check "$(qget repo--dpl kind priority)" "finish normal" "a low doc's landing is not put under the floor (R7)"
dp_branch dpb low ""
dp_put dpb
check "$(qget repo--dpb priority args)" "low ['--priority', 'low']" "  its build runs at low"
dp_branch dpo high ""
DISPATCH_DOC_PRIORITY=0 dp_put dpo
check "$(qget repo--dpo priority)" "normal" "DISPATCH_DOC_PRIORITY=0 turns the read off"
cat > "$T/dp.py" <<'PY'
import importlib.machinery as m, importlib.util as u, pathlib, sys
l = m.SourceFileLoader("dq", sys.argv[1]); q = u.module_from_spec(u.spec_from_loader("dq", l)); l.exec_module(q)
q.KEEL = pathlib.Path(sys.argv[2])
out, stub, asked = [], q.KEEL, []
q.common.tool = lambda name: asked.append(name)   # no installed keel either
for body in ("print('high')", "print('')", "print('high'); raise SystemExit(1)", "print('urgent')"):
    stub.write_text(body)
    out.append(q.doc_priority("r", "b"))
q.KEEL = stub.parent / "absent"
out.append(q.doc_priority("r", "b"))
stub.write_text("print('low')")
q.common.tool = lambda name: stub   # an installed plugin's keel, no sibling of this module's folder
print(out + [q.doc_priority("r", "b")], asked)
PY
check "$(python3 "$T/dp.py" "$QB" "$T/keel-stub")" "['high', '', None, None, None, 'low'] ['keel']" \
  "doc_priority: a word, none, no read where keel fails, answers no rank or is absent; an installed keel is asked"
echo "a ship's word (ship-priority S2)"
qreset
QR=$(cd "$T/repo" && git rev-parse HEAD); git -C "$T/repo" branch -f "$BR-sp" "$QR"; git -C "$T/repo" branch -f "$BR-sq" "$QR"
typed() { "${QGIT[@]}" show refs/regatta/queue:ships.json 2>/dev/null | python3 -c 'import json, sys; print(" ".join("%s=%s@%s" % (k, w["word"], w["at"]) for k, w in sorted(json.load(sys.stdin)["typed"].items())))' 2>/dev/null; }
CLAUDE_CODE_SESSION_ID=s-att enq sp --priority high > /dev/null
check "$(typed)" "" "an attended put with no word that its rank was typed leaves no mark"
CLAUDE_CODE_SESSION_ID=s-att DISPATCH_QUEUE_NOW=5000 enq sp --priority high --rank-said now > /dev/null
CLAUDE_CODE_SESSION_ID=s-att enq sq --priority low --rank-said 4000 > /dev/null
check "$(typed)" "repo--sp=high@5000 repo--sq=low@4000" "  a typed one does, at the time it was said"
qreset
CLAUDE_CODE_SESSION_ID=s-att enq sp --priority high --rank-said 0 > /dev/null; CLAUDE_UNATTENDED=1 enq sq --priority low --rank-said now > /dev/null
check "$(typed)" "" "  a --next's carried rank and an unattended caller's leave none"
CLAUDE_CODE_SESSION_ID=s-att DISPATCH_QUEUE_NOW=6000 python3 "$QB" raise --repo "$T/repo" --branch "$BR-sq" --priority high --builds "${QC[@]}" > /dev/null
check "$(typed)" "repo--sq=high@6000" "  a raise is typed by itself"
check "$(grep -c -e '--priority "$prio" $(inherit_flag) $(said_flag) ' -e ' raise .*--priority "$prio" $(said_flag) ' "$B/dispatch")" "4" "dispatch says it on its three puts and its raise"
eval "$(sed -n -e '/^said_flag()/p' -e '/^said_env()/,/^}/p' "$B/dispatch")"
queue_word() { echo "${said_by:-}"; }
said() { rank_said=$3; prio_given=$1; prio=$2; said_by=${4:-}; echo "$(said_flag)|$(said_env 77)"; }
check "$(said 1 high "") $(said 0 high "") $(said 0 normal "") $(said 1 high 0) $(said 1 normal 55)" \
  "--rank-said now|77 |0 | --rank-said 0|0 --rank-said 55|55" "  typed now, a --next's, none, and what a one-shot or a peer was handed"
check "$(said 1 high "" tick | cut -d'|' -f2) $(said 1 high "" person | cut -d'|' -f2)" "0 77" "  a machine road's own flag is handed on as no one's word"
qreset
python3 "$(dirname "$0")/test_ship_priority.py" "$QB" "$T" > "$T/ship-priority.out" 2>&1
check "$?" "0" "ship-priority S2's cases (tests/test_ship_priority.py)"
cat "$T/ship-priority.out"
[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; exit 1; }
