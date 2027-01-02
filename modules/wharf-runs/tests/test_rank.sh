#!/usr/bin/env bash
# Tests for the queue's rank on every claim road (queue-rank, 2026-10-31): a build re-dispatched while its own run
# was busy (`enqueue` → `replaced`) was claimed as that run's --next, reserved `waiting`, and took the run's slot
# the moment it parked — ahead of four landings queued 1-3 h on a full host (the laptop's queue.jsonl, 00:42 PDT).
# Each road — enqueue --claim (dispatch's own call), claim (the fire path's end), claim --event-at (the watcher's,
# as its run parks), sweep (and the kick, which only kickstarts it), poll — meets the same scene: the cap full, a
# finish queued (finish-as-task: a fleet entry like a build, ranked ahead of a build of the same priority), the
# build re-queued as its run's slot frees; the finish takes the slot, the build waits. Then
# the label: a claim through dispatch builds its job's label from `wharf-runs/label-prefix`, never the previous
# prefix. A suite of its own, apart from test_queue.sh, test_after.sh and test_dispatch.sh, so no two steps edit
# one file's tail. Scratch HOME, bare repos as origin and the queue's home, a stand-in launchctl; no launchd job,
# session or network is touched. Every name is synthetic.
#   bash modules/wharf-runs/tests/test_rank.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset WEEKLY_RUN CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDECODE CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME AUTOFINISH_CALLER_UNATTENDED
unset $(compgen -v | grep '^DISPATCH_')   # every DISPATCH_* a run carries (AGENTS.md: a fixed list goes stale)
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d)
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
PIDS=()
trap 'for p in "${PIDS[@]+"${PIDS[@]}"}"; do kill "$p" 2>/dev/null; done; rm -rf "$T"' EXIT
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
# this suite's host `laptop` stands for any host: the laptop rule (shared-queue S3: no own scope, its default preference
# for itself sent to the dispatch host) has its own cases, which name the laptop with REGATTA_LAPTOP
echo travelbook > "$(cfg_own regatta/laptop)"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if ! grep -qF -- "$2" "$1" 2>/dev/null; then echo "  ok   $3"; else echo "  FAIL $3: unexpected [$2]"; fails=$((fails+1)); fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/h"; HL="$T/h/Library"; mkdir -p "$HL/LaunchAgents"
fixture_finish_ready   # a finish claim judges as on a Mac, whatever host runs the suite
# a recursive delete under HOME goes through rm_own: only under this suite's own $T (the core's check, home_rm)
export ACCOUNTS_FILE="$T/no-accounts.json"
# a moved HOME drops the global git identity (AGENTS.md: a suite that moves HOME and commits)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"; export GIT_CONFIG_GLOBAL="$T/gitconfig"
cat > "$T/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
exit 0
EOF
chmod +x "$T/launchctl"
export DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_DEFAULT_ON= DISPATCH_HOST=laptop
git init -q --bare "$T/origin.git"
git clone -q "$T/origin.git" "$T/repo" 2>/dev/null
(cd "$T/repo" && printf -- '# Test repository\n' > AGENTS.md && echo x > f && git add . && git commit -qm init && git push -q origin main)
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
BR=claude/laptop/2026-10-31
QB="$B/dispatch-queue"; LA="$HL/LaunchAgents"; JD="$HOME"/.local/state/wharf-runs/jobs; QL="$HL/Logs/claude-weekly/queue.jsonl"
RUNS="$HL/Logs/claude-weekly/run-seed-runs"
QC2=(--cap 2 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
QGIT=(git --git-dir="$T/queue.git")
cat > "$T/qget.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
print(" ".join(json.dumps(d.get(k)) if isinstance(d.get(k), (list, dict)) else str(d.get(k)) for k in sys.argv[1:]))
PY
cat > "$T/jget.py" <<'PY'
import json, sys
d = json.loads(sys.stdin.read().strip().splitlines()[-1])
print(" ".join(json.dumps(d.get(k)) for k in sys.argv[1:]))
PY
qget() { local k=$1; shift; "${QGIT[@]}" show "refs/regatta/queue:queue/$k.json" 2>/dev/null | python3 "$T/qget.py" "$@" 2>/dev/null; }
fin() {   # TOPIC [flags]: a finish of $BR-TOPIC queued, as autofinish-run's put makes one (dispatch --queue-finish)
  python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-$1" --tip "$(git -C "$T/repo" rev-parse HEAD)" \
    --finish '{"by": "sweep", "rule": "A", "from": "laptop"}' "${QC2[@]}" "${@:2}" > /dev/null
}
pst() { TZ=UTC LC_ALL=C ps -o lstart= -p "$1" | xargs; }   # what dispatch records as proc_start
live() { sleep 600 & PIDS+=("$!"); LIVE=$!; }   # a stand-in process; its pid in LIVE
rec() {   # TOPIC PID SESSION [QID]: a busy run's record, as dispatch-rc writes one
  mkdir -p "$RUNS"
  printf '{"mode":"headless","repo":"%s","topic":"%s","branch":"%s-%s","pid":%s,"proc_start":"%s","session":"%s","started":%s%s}' \
    "$T/repo" "$1" "$BR" "$1" "$2" "$(pst "$2")" "$3" "$(date +%s)" "${4:+, \"queue\": \"$4\"}" > "$RUNS/00000000-0000$RANDOM-repo.$1.json"
}
qreset() {
  { for p in "${PIDS[@]+"${PIDS[@]}"}"; do kill "$p"; wait "$p"; done; } 2>/dev/null; PIDS=()
  "${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
  rm_own "$HL/Caches/run-seed/queue" "$HL/Caches/run-seed/queue-local" "$RUNS"
  rm_own "$LA"/*.plist "$JD"/*.plist; rm -f "$T/calls" "$QL"
}
reserved() { python3 "$QB" reserved "${QC2[@]}"; }
qload() { python3 -c 'import importlib.machinery, sys; sys.dont_write_bytecode = True; q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module(); print(eval(sys.argv[2]))' "$QB" "$1"; }

# The scene, cap 2: another topic's run busy, and the build `pcf` claimed, started and busy (its record names its
# entry); a finish queued behind them. The host is full.
scene() {
  qreset
  live; rec other "$LIVE" s-other
  python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-pcf" "${QC2[@]}" > /dev/null
  python3 "$QB" claim "${QC2[@]}" > /dev/null
  python3 "$QB" started fleet:repo--pcf --session s-pcf "${QC2[@]}" > /dev/null
  live; PCF=$LIVE; rec pcf "$PCF" s-pcf fleet:repo--pcf
  # preferring this host, as autofinish-run's put does: the re-queued --next prefers it too (its run's host), and in one
  # tier the finish ranks first (shared-queue S3: a tier is ranked before finish-before-build)
  fin ship --prefer laptop
}
requeue() {   # the build re-dispatched on the host its branch runs on: its live entry replaced (item 19's road)
  python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-pcf" "${QC2[@]}" "$@"
}
free() { { kill "$PCF"; wait "$PCF"; } 2>/dev/null; }   # the build's earlier run ends: its slot frees

echo "the scene: cap 2 full, a finish queued, the build's own run busy"
scene
check "$(qget repo--pcf state running_on) $(qget repo--ship kind state) $(reserved)" "running laptop finish queued 0" \
  "  the build's entry running here, the finish queued, no reservation outstanding"
requeue > "$T/out"
check "$(python3 "$T/jget.py" result < "$T/out")" '"replaced"' "  a re-dispatch of the build replaces its live entry"

road() {   # NAME CMD...: the road's claim, run twice — the build's run still busy, then just after it freed
  local name=$1; shift
  echo "road: $name"
  scene; requeue > /dev/null
  "$@" > "$T/out" 2>&1
  check "$(qget repo--pcf state) $(qget repo--ship state) $(reserved)" "queued queued 0" \
    "  the build re-queued while its run is busy: not claimed as that run's --next, nothing reserved (the finish ranks ahead)"
  free
  "$@" > "$T/out" 2>&1
  check "$(qget repo--ship state) $(qget repo--pcf state)" "claimed queued" "  its run's slot frees: the finish takes it, the build waits"
  check "$(cat "$HL/Caches/run-seed/queue/claims/"*.json 2>/dev/null | python3 -c 'import json,sys; print(" ".join(sorted(json.loads(l)["qid"] for l in sys.stdin.read().replace("}{", "}\n{").splitlines() if l.strip())))')" \
    "fleet:repo--ship" "  one reservation, the finish's"
}
road "enqueue --claim (dispatch's own call)" python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-pcf" --claim "${QC2[@]}"
road "claim (the fire path's end)" python3 "$QB" claim "${QC2[@]}"
road "claim --event-at (the watcher's, as its run parks)" python3 "$QB" claim --event-at "$(date +%s)" "${QC2[@]}"
road "sweep (and a kick, which kickstarts it)" python3 "$QB" sweep "${QC2[@]}"
road "poll" python3 "$QB" poll "${QC2[@]}"

echo "two claims while the run is busy: the finish its full host released keeps its tier here (shared-queue S3's landing review)"
scene; requeue > /dev/null
python3 "$QB" claim "${QC2[@]}" > /dev/null 2>&1
check "$([ "$(qget repo--ship prefer_off)" != None ] && echo released)" "released" "  the first claim on the full host releases the finish's preference"
python3 "$QB" claim "${QC2[@]}" > /dev/null 2>&1
check "$(qget repo--pcf state) $(qget repo--ship state) $(reserved)" "queued queued 0" \
  "  a second claim still takes no --next ahead of it: a preference released here stays tier 2 here"
free
python3 "$QB" claim "${QC2[@]}" > /dev/null 2>&1
check "$(qget repo--ship state) $(qget repo--pcf state)" "claimed queued" "  its run's slot frees: the finish takes it"

echo "road: the enqueue's own JSON says why"
scene
requeue --claim > "$T/out"
check "$(python3 "$T/jget.py" result claimed < "$T/out")" '"replaced" []' "  replaced, claimed nothing"
has "$T/out" '"no_room": "the run cap (2 of 2 busy on laptop)"' "  naming the cap"
has "$QL" '"keys": ["fleet:repo--ship", "fleet:repo--pcf"]' "  the no-room line lists the finish first, the build behind it"

echo "the rule's edges: rank, not a blanket wait"
scene
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-ship" "${QC2[@]}" > /dev/null   # the finish cancelled: its tombstone ranks nowhere
requeue --claim > "$T/out"
check "$(python3 "$T/jget.py" claimed < "$T/out")" '["fleet:repo--pcf"]' \
  "nothing ranked ahead waits: a live run's --next is still claimed on a full host (item 7)"
check "$(reserved)" "0" "  reserved waiting: the run it follows holds the one slot, never both"
qreset
live; rec other "$LIVE" s-other
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-older" "${QC2[@]}" > /dev/null
sleep 1
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-pcf" "${QC2[@]}" > /dev/null
live; rec pcf "$LIVE" s-pcf
python3 "$QB" claim "${QC2[@]}" > /dev/null
check "$(qget repo--older state) $(qget repo--pcf state) $(reserved)" "queued queued 0" \
  "an older build waiting with no room ranks ahead of a live run's --next too (age, after priority): neither claimed"

git clone -q "$T/origin.git" "$T/other" 2>/dev/null
OG=(git -C "$T/other")
pred() { "${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B "$BR-$1" origin/main
  echo "$1" > "$T/other/f-$1"; "${OG[@]}" add -A; "${OG[@]}" commit -qm "build $1"; "${OG[@]}" push -q -f origin "$BR-$1"; "${OG[@]}" checkout -q --detach; }
landp() { "${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B main origin/main
  "${OG[@]}" merge -q --no-ff -m "merge $1" "$BR-$1"; "${OG[@]}" push -q origin main; "${OG[@]}" checkout -q --detach; }
export LANDED_NO_GH=1

echo "an own finish ahead (its topic has a record not ended, its pid dead) finds no room: the stop holds for the --next behind it"
qreset
live; rec other "$LIVE" s-other
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-pcf" "${QC2[@]}" > /dev/null
python3 "$QB" claim "${QC2[@]}" > /dev/null
python3 "$QB" started fleet:repo--pcf --session s-pcf "${QC2[@]}" > /dev/null
live; PCF=$LIVE; rec pcf "$PCF" s-pcf fleet:repo--pcf
sleep 30 & SH=$!; rec ship "$SH" s-ship; kill "$SH"; wait "$SH" 2>/dev/null
fin ship --prefer laptop   # as the scene's: one tier with the re-queued --next (shared-queue S3)
requeue > /dev/null
python3 "$QB" claim "${QC2[@]}" > "$T/out" 2>&1
check "$(qget repo--pcf state) $(qget repo--ship state) $(reserved)" "queued queued 0" "  the --next waits, nothing reserved"

echo "an --after entry ahead, its predecessor landed, on a full host: the room filter sets it aside; judged in rank order, landed, it holds the --next behind it"
qreset
live; rec other "$LIVE" s-other
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-pcf" "${QC2[@]}" > /dev/null
python3 "$QB" claim "${QC2[@]}" > /dev/null
python3 "$QB" started fleet:repo--pcf --session s-pcf "${QC2[@]}" > /dev/null
live; PCF=$LIVE; rec pcf "$PCF" s-pcf fleet:repo--pcf
pred alpha
# preferring this host as the --next behind it does: one tier (shared-queue S3, R10), so its ship's start decides, before
# the --next's own (ship-order S1: a branch put again keeps its first put's place)
AGED=(--queued-at "$(( $(date +%s) - 3600 ))")
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-older" --after "$BR-alpha" --prefer laptop "${AGED[@]}" "${QC2[@]}" > /dev/null
landp alpha
sleep 1
requeue > /dev/null
python3 "$QB" claim "${QC2[@]}" > "$T/out" 2>&1
check "$(qget repo--older state) $(qget repo--pcf state)" "queued queued" "  neither claimed"
has "$QL" '"keys": ["fleet:repo--older", "fleet:repo--pcf"]' "  the no-room line lists the kept entry first, the --next behind it"
requeue --claim > "$T/out"
has "$T/out" '"no_room": "the run cap (2 of 2 busy on laptop; fleet:repo--older ranks ahead, waiting for a slot)"' \
  "  the enqueue's JSON names the entry ahead (dispatch prints it)"
free
python3 "$QB" claim "${QC2[@]}" > "$T/out" 2>&1
check "$(qget repo--older state) $(qget repo--pcf state)" "claimed queued" "  the slot frees: the --after entry takes it, the --next waits"
qreset

echo "an --after entry ahead whose predecessor has not landed waits on it, not on a slot: it stops nothing behind it"
live; rec other "$LIVE" s-other
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-pcf" "${QC2[@]}" > /dev/null
python3 "$QB" claim "${QC2[@]}" > /dev/null
python3 "$QB" started fleet:repo--pcf --session s-pcf "${QC2[@]}" > /dev/null
live; PCF=$LIVE; rec pcf "$PCF" s-pcf fleet:repo--pcf
pred beta
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-older" --after "$BR-beta" "${AGED[@]}" "${QC2[@]}" > /dev/null
sleep 1
requeue --claim > "$T/out"
check "$(python3 "$T/jget.py" claimed < "$T/out")" '["fleet:repo--pcf"]' \
  "  the live run's --next is claimed past it (without the after test, a chain --after its own run's branch deadlocks)"
check "$(qget repo--older state) $(reserved)" "queued 0" "  the --after entry still queued; the --next reserved waiting"
qreset

echo "the label: a claim through dispatch takes wharf-runs/label-prefix, never the previous one"
qreset
echo org.next.claude > "$(cfg_own wharf-runs/label-prefix)"
echo org.example.claude > "$(cfg_own wharf-runs/label-prefix-previous)"
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-lbl" "${QC2[@]}" > /dev/null
"$B/dispatch" --claim > "$T/out" 2>&1; check "$?" "0" "dispatch's claim road (the watcher's call): exit 0"
check "$(qget repo--lbl state)" "claimed" "  the entry claimed"
check "$(qget repo--lbl job | cut -d. -f1-5)" "org.next.claude.dispatch.repo" "  its job's label under the current prefix"
check "$(ls "$JD" | grep -c '^org\.next\.claude\.dispatch\.repo\.lbl\.q[0-9]*\.plist$') $(ls "$JD" | grep -c '^org\.example\.claude\.dispatch')" "1 0" \
  "  its plist under it, none under the previous prefix"
has "$QL" '"label": "org.next.claude.dispatch.repo.lbl.q' "  and the claimed line in queue.jsonl names it"
check "$(grep -ohE '\b(org|dev|com|info|net|io)\.[a-z0-9]+\.claude\b' "$B/dispatch" "$B/dispatch-queue" "$B/dispatch-rc" | sort -u | tr '\n' ' ')" "org.regatta.claude " \
  "no owner's prefix is spelled in dispatch, dispatch-queue or dispatch-rc: each label comes from the config key, the public default aside"
echo org.example.claude > "$(cfg_own wharf-runs/label-prefix)"; rm -f "$(cfg_own wharf-runs/label-prefix-previous)"
qreset

echo "the landing slot (landing-slot): from cap 2 up, a build below force leaves the last free slot to a claimable landing"
qreset
live; rec other "$LIVE" s-other
fin ship
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --claim "${QC2[@]}" > "$T/out"
check "$(python3 "$T/jget.py" result claimed < "$T/out")" '"queued" ["fleet:repo--ship"]' \
  "1 of 2 busy, a normal landing queued: a high build is refused the last slot, and the landing takes it"
check "$(qget repo--bhi state) $(qget repo--ship state) $(reserved)" "queued claimed 1" \
  "  the high build waits queued, the landing holds the second slot"
has "$T/out" '"no_room": "the run cap (2 of 2 busy on laptop)"' \
  "  enqueue's JSON reports the full count once the landing took the last slot (no stale kept-slot reason)"
has "$QL" '"busy": 2, "cap": 2' "  queue.jsonl's no-room event reports 2 of 2 busy"
hasnt "$QL" '"landing":' "  …with no landing or kept-slot key for a landing already claimed"
qreset
live; rec other "$LIVE" s-other
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --claim "${QC2[@]}" > "$T/out"
check "$(qget repo--bhi state)" "claimed" "no landing queued: the same high build takes the last slot"
qreset
fin skipped
python3 "$QB" claim "${QC2[@]}" > /dev/null
python3 "$QB" refused fleet:repo--skipped --label "$(qget repo--skipped job)" --why "held earlier" "${QC2[@]}" > /dev/null
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-elsewhere" --tip "$(git -C "$T/repo" rev-parse HEAD)" \
  --finish '{"by": "sweep", "rule": "A", "from": "buildbox"}' --pin buildbox --host buildbox --cap 0 \
  --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
live; rec other "$LIVE" s-other
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --claim "${QC2[@]}" > "$T/out"
check "$(qget repo--bhi state) $(qget repo--elsewhere state) $(qget repo--skipped state)" "claimed queued queued" \
  "landings pinned elsewhere or in this host's refused_by hour hold no slot here: the high build takes it"
qreset
fin ship
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --claim --cap 1 \
  --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > "$T/out"
check "$(qget repo--bhi state) $(qget repo--ship state)" "claimed queued" \
  "cap 1: the high build takes the one slot even with a landing queued"
FM="$HL/Caches/run-seed/force"
qreset
live; rec other "$LIVE" s-other
fin ship
mkdir -p "$FM"; : > "$FM/s-force"
CLAUDE_CODE_SESSION_ID=s-force python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority force --claim "${QC2[@]}" > "$T/out"
check "$(qget repo--bhi state) $(qget repo--ship state)" "claimed queued" \
  "at force, 1 of 2 busy: the build takes the slot ahead of the queued landing"
qreset
live; rec other "$LIVE" s-other
live; rec other2 "$LIVE" s-other2
fin ship
mkdir -p "$FM"; : > "$FM/s-force"
CLAUDE_CODE_SESSION_ID=s-force python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority force --claim "${QC2[@]}" > "$T/out"
check "$(qget repo--bhi state) $(qget repo--ship state)" "claimed queued" \
  "at force, 2 of 2 busy: force keeps its one slot over the cap unchanged"
qreset
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-ship" --tip "$(git -C "$T/repo" rev-parse HEAD)" \
  --priority high --finish '{"by": "typed", "rule": "C", "from": "laptop"}' "${QC2[@]}" > /dev/null
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bnorm" --claim "${QC2[@]}" > "$T/out"
check "$(qget repo--ship state) $(qget repo--bnorm state)" "claimed claimed" \
  "0 of 2 busy, one high landing and one normal build: the landing takes slot 1 and the build takes slot 2"
qreset
# claim-start-room (2026-11-17): a finish's start (`dispatch --start … "finish · ship"`, topic finish-ship) counts its
# branch's busy build run like any other, so the claim counts it too. Until then the claim left the run out and
# reserved the finish `waiting` on its slot: both entries were claimed here, and the finish's start then counted the
# build run and the high build's slot, 2 of 2, and gave its claim back ("N other runs are busy", a build Mac's finishes)
startn() {   # TOPIC QID: the count the start of QID takes, as dispatch's (dispatch-rc live --no-reap, plus qreserved)
  echo $(( $(python3 "$B/dispatch-rc" live --no-reap "$T/repo" "$1") + $(python3 "$QB" reserved --except "$2" "${QC2[@]}") ))
}
live; rec ship "$LIVE" s-ship
fin ship
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --claim "${QC2[@]}" > "$T/out"
check "$(qget repo--bhi state) $(qget repo--ship state)" "queued claimed" \
  "a landing behind its branch's busy build run needs a slot of its own: it takes the free one, the high build waits"
check "$(reserved)" "1" "  its reservation holds a slot, never \`waiting\` on the build run's"
check "$(startn finish-ship fleet:repo--ship)" "1" "  and its start's count (the build run) is below the cap the claim judged: the start agrees"
qreset
live; rec other "$LIVE" s-other
live; rec ship "$LIVE" s-ship
fin ship
python3 "$QB" claim "${QC2[@]}" > "$T/out"
check "$(qget repo--ship state) $(reserved)" "queued 0" \
  "cap 2, another run and the branch's own build run busy: the finish is refused at the claim, never claimed for its start to refuse"
has "$QL" '"busy": 2, "cap": 2, "event": "no-room", "host": "laptop", "keys": ["fleet:repo--ship"]' "  its no-room line: 2 of 2, the count its start would take"
check "$(startn finish-ship fleet:repo--ship)" "2" "  (the start's count: 2, at the cap)"
check "$(qget repo--ship running_on) $(python3 "$QB" claimable "${QC2[@]}" 2>/dev/null | head -1)" "laptop 1" \
  "  reef's demand counts it (claimable): its branch runs here, yet it waits for a slot of its own"
check "$(qload 'q.start_topic({"kind": "finish", "branch": "claude/laptop/2026-10-31-Ship_x.y"}), q.start_topic({"branch": "claude/laptop/2026-10-31-ship"})')" \
  "('finish-ship-x-y', 'ship')" "  start_topic: a finish's is dispatch's slug of its NAME, a build's its branch's topic"
qreset
printf '#!/bin/sh\necho "$*" >> "%s/calls"\ncase "$*" in *bootstrap*ship*) exit 1;; esac\nexit 0\n' "$T" > "$T/lc-fail"; chmod +x "$T/lc-fail"
live; rec other "$LIVE" s-other
fin ship
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bnorm" --claim --cap 2 --launchctl "$T/lc-fail" --prefix org.example.claude \
  --jobbin "$B/dispatch" > "$T/out" 2>&1
check "$(qget repo--ship state) $(qget repo--bnorm state)" "queued claimed" \
  "a landing whose start fails keeps no slot: the build behind it takes the last one"
has "$QL" '"start-failed"' "  the landing's start failed in that claim"
qreset
QC3=(--cap 3 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
live; rec other "$LIVE" s-other
live; rec other2 "$LIVE" s-other2
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-hi" --priority high "${QC3[@]}" > /dev/null
fin ship
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bnorm" --claim "${QC3[@]}" > "$T/out"
check "$(qget repo--hi state) $(qget repo--ship state) $(qget repo--bnorm state)" "queued claimed queued" \
  "cap 3, 2 busy, high build + normal landing + normal build: the landing takes slot 3, both builds wait (probe8)"
has "$T/out" '"no_room": "the run cap (3 of 3 busy on laptop)"' "  ctx.no_room reports 3 of 3 busy"
has "$QL" '"keys": ["fleet:repo--hi", "fleet:repo--bnorm"]' "  no-room lists both held builds"
has "$QL" '"busy": 3, "cap": 3' "  …with busy=3"
hasnt "$QL" '"landing":' "  …and no landing key once the landing claimed the slot"
hasnt "$QL" '"last slot kept' "  …and no kept-slot why"
qreset
live; rec other "$LIVE" s-other
live; rec other2 "$LIVE" s-other2
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-hi" --priority high "${QC3[@]}" > /dev/null
fin ship
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bnorm" --claim --cap 3 --launchctl "$T/lc-fail" --prefix org.example.claude \
  --jobbin "$B/dispatch" > "$T/out" 2>&1
check "$(qget repo--hi state) $(qget repo--ship state) $(qget repo--bnorm state)" "claimed queued queued" \
  "cap 3, 2 busy: when the landing's start fails, the high build held for it ahead of it is claimed in the same pass (D1-A, probe7)"
has "$T/out" '"claimed": ["fleet:repo--hi"]' "  enqueue's JSON names the reclaimed high build"
has "$T/out" '"no_room": "the run cap (3 of 3 busy on laptop)"' "  …and reports 3 of 3 busy for the normal build behind it"
hasnt "$QL" '"landing":' "  no stale landing key in queue.jsonl"
qreset
printf '#!/bin/sh\necho "$*" >> "%s/calls"\ncase "$*" in *bootstrap*lnorm*|*bootstrap*ship2*) exit 1;; esac\nexit 0\n' "$T" > "$T/lc-lnorm"; chmod +x "$T/lc-lnorm"
live; rec other "$LIVE" s-other
# the landings prefer this host as the builds beside them do (autofinish-run's put does): one tier, so a finish ranks
# first within each priority (shared-queue S3, R10)
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-lhi" --tip "$(git -C "$T/repo" rev-parse HEAD)" \
  --priority high --finish '{"by": "typed", "rule": "C", "from": "laptop"}' --prefer laptop "${QC3[@]}" > /dev/null
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --prefer laptop "${QC3[@]}" > /dev/null
fin lnorm --prefer laptop
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bnorm" --prefer laptop --claim --cap 3 --launchctl "$T/lc-lnorm" \
  --prefix org.example.claude --jobbin "$B/dispatch" > "$T/out" 2>&1
check "$(qget repo--lhi state) $(qget repo--bhi state prefer_off) $(qget repo--lnorm state) $(qget repo--bnorm state)" \
  "claimed claimed None queued queued" \
  "cap 3, 1 busy: a high landing claimed before narrowing does not suppress reclaiming the high build when the later landing fails"
check "$([ "$(qget repo--bnorm prefer_off)" != None ] && echo released || echo kept)" "released" \
  "  prefer_off stays unset on the reclaimed high build and releases only the normal build past 3 of 3"
has "$T/out" '"claimed": ["fleet:repo--lhi", "fleet:repo--bhi"]' "  enqueue's JSON names both claimed entries"
has "$T/out" '"no_room": "the run cap (3 of 3 busy on laptop)"' "  …and reports 3 of 3 busy"
has "$QL" '"keys": ["fleet:repo--bnorm"]' "  no-room lists only the normal build behind the full cap"
qreset
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-ship1" --tip "$(git -C "$T/repo" rev-parse HEAD)" \
  --priority high --finish '{"by": "typed", "rule": "C", "from": "laptop"}' --prefer laptop "${QC2[@]}" > /dev/null   # b1's tier (S3)
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-b1" --priority high --prefer laptop "${QC2[@]}" > /dev/null
fin ship2
python3 "$QB" claim --cap 2 --launchctl "$T/lc-lnorm" --prefix org.example.claude --jobbin "$B/dispatch" > "$T/out" 2>&1
check "$(qget repo--ship1 state) $(qget repo--b1 state prefer_off) $(qget repo--ship2 state)" "claimed claimed None queued" \
  "cap 2, 0 busy: high landing takes slot 1, normal landing fails start, held high build reclaims slot 2 with prefer kept"
hasnt "$QL" '"event": "no-room"' "  no spurious no-room event when slot 2 is filled by the reclaimed build"
qreset
printf '#!/bin/sh\necho "$*" >> "%s/calls"\ncase "$*" in *bootstrap*ship1*) if [ ! -f "%s/stole" ]; then : > "%s/stole"; mkdir -p "%s/hb/Library/LaunchAgents"; HOME="%s/hb" DISPATCH_HOST=buildbox python3 "%s" claim --cap 1 --launchctl "%s/launchctl" --prefix org.example.claude --jobbin "%s/dispatch" >/dev/null 2>&1; fi;; esac\nexit 0\n' \
  "$T" "$T" "$T" "$T" "$T" "$QB" "$T" "$B" > "$T/lc-cas"; chmod +x "$T/lc-cas"
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-ship1" --tip "$(git -C "$T/repo" rev-parse HEAD)" \
  --priority high --finish '{"by": "typed", "rule": "C", "from": "laptop"}' --prefer laptop "${QC2[@]}" > /dev/null   # b1's tier (S3)
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-b1" --priority high --prefer laptop "${QC2[@]}" > /dev/null
fixture_finish_ready "$T/hb/.claude"   # the peer's moved HOME: off Darwin a host claims a finish only with /finish there
fin ship2
python3 "$QB" claim --cap 2 --launchctl "$T/lc-cas" --prefix org.example.claude --jobbin "$B/dispatch" > "$T/out" 2>&1
check "$(qget repo--ship1 state claimed_by) $(qget repo--b1 state claimed_by prefer_off) $(qget repo--ship2 state claimed_by)" \
  "claimed laptop claimed laptop None claimed buildbox" \
  "cap 2, 0 busy: when the later landing loses CAS to a peer, the high build held for it reclaims slot 2 with prefer kept"
hasnt "$QL" '"event": "no-room"' "  no no-room or prefer-released when CAS loss leaves slot 2 to the reclaimed build"
rm_own "$T/hb"; rm -f "$T/stole"
qreset
# landing-slot-s3 (3): a pass that stopped on a held start lock re-claims nothing. The landing narrows the high build,
# its start fails (the stand-in launchctl takes the start lock for a live pid as it refuses), and the finish behind it,
# one this host handed back already (so no landing: it keeps no slot), meets that lock: before the fix the re-claim
# waited on the same lock again (150 s more, past the 300 s of autofinish-run's `dispatch --claim`). Handed back, not
# absorbed: a finish is never absorbed now (claim-start-room), so one that stayed a landing left `not landings` alone
# to stop the re-claim and lock_stop untested; and a build behind the landing stops at its kept slot before the lock
# (claim-start-room's review, round 1). The module loaded with start_lock's wait cut to 1 s, its misses counted
cat > "$T/q-lock.py" <<'PQ'
import argparse, functools, importlib.machinery, sys
sys.dont_write_bytecode = True
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
ctx = argparse.Namespace(host=None, cap=3, launchctl=sys.argv[2], prefix="org.example.claude", jobbin=sys.argv[3], rch="")
short, misses = functools.partial(q.start_lock, wait=1), [0]
def counted(*a, **k):
    got = short()
    misses[0] += got is None
    return got
q.start_lock = counted
got = q.claim(ctx, sample=False)
print(len(got), misses[0], ctx.no_room)
PQ
live; rec other "$LIVE" s-other
# the finish behind the landing: pinned here, queued and handed back on a clock 100 s ahead (DISPATCH_QUEUE_NOW), so it
# ranks behind the landing queued below and its hand-back still reads recent (no landing of this host's)
fut=$(( $(date +%s) + 100 ))
printf '#!/bin/sh\necho "$*" >> "%s/calls"\ncase "$*" in *bootstrap*abs*) exit 1;; esac\nexit 0\n' "$T" > "$T/lc-abs"; chmod +x "$T/lc-abs"
DISPATCH_QUEUE_NOW=$fut python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-abs" --tip "$(git -C "$T/repo" rev-parse HEAD)" \
  --pin laptop --finish '{"by": "sweep", "rule": "A", "from": "laptop"}' "${QC2[@]}" > /dev/null
DISPATCH_QUEUE_NOW=$fut python3 "$QB" claim --cap 3 --launchctl "$T/lc-abs" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--abs state handed_back_at | tr -d ' ' | cut -d: -f1)" 'queued{"laptop"' \
  "  the finish behind it was handed back here once: no landing of this host's"
live; rec abs "$LIVE" s-abs
live; LKH=$LIVE
SLD="$HL/Caches/run-seed/start.lock"
printf '#!/bin/sh\necho "$*" >> "%s/calls"\ncase "$*" in *bootstrap*ship*) mkdir -p "%s"; echo %s > "%s/pid"; exit 1;; esac\nexit 0\n' \
  "$T" "$SLD" "$LKH" "$SLD" > "$T/lc-lock"; chmod +x "$T/lc-lock"
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-hi" --priority high "${QC3[@]}" > /dev/null
fin ship --pin laptop   # pinned here as the finish behind it is: one tier (shared-queue S3), so age keeps that finish behind
rm -f "$HL/Caches/run-seed/claim-owed"
check "$(python3 "$T/q-lock.py" "$QB" "$T/lc-lock" "$B/dispatch" 2>&1)" "0 1 the start lock is held" \
  "a dropped landing, then a handed-back finish meeting a held start lock: one wait on the lock, no re-claim behind it"
check "$(qget repo--hi state) $(qget repo--ship state) $(qget repo--abs state)" "queued queued queued" \
  "  the high build, the landing and the handed-back finish all stay queued"
has "$QL" '"why": "the start lock is held: a run is starting here"' "  the pass's no-room names the held lock"
check "$([ -f "$HL/Caches/run-seed/claim-owed" ] && echo owed)" "owed" \
  "  the claim that gave up on the lock leaves claim-owed, for the start holding it to claim once (dispatch's owed_claim)"
rm -f "$HL/Caches/run-seed/claim-owed"
rm_own "$SLD"
qreset
# the build review (2026-11-08), one case each. A landing this host handed back keeps no slot: its job refuses again
# (a dirty tree, a held lock) and the kept slot would sit idle each pass, so a high build takes it; the landing still
# claims by rank. Pinned here, its refusal writes no refused_by (no hour's skip), only handed_back_at
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-ship" --tip "$(git -C "$T/repo" rev-parse HEAD)" \
  --pin laptop --finish '{"by": "typed", "rule": "C", "from": "laptop"}' "${QC2[@]}" > /dev/null
python3 "$QB" claim --cap 2 --launchctl "$T/lc-fail" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--ship state handed_back_at | tr -d ' ' | cut -d: -f1)" 'queued{"laptop"' \
  "a pinned landing whose start failed here is back to queued, its hand-back stamped for this host"
live; rec other "$LIVE" s-other
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --claim "${QC2[@]}" > "$T/out" 2>&1
check "$(qget repo--bhi state) $(qget repo--ship state)" "claimed queued" \
  "  cap 2, 1 busy: the high build takes the last slot, never kept for a landing this host just handed back"
hasnt "$QL" '"last slot kept' "  …and no kept-slot why"
qreset
# the mark is per host (round 2): a preferring landing handed back here, then by a peer, still keeps no slot here
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-ship" --tip "$(git -C "$T/repo" rev-parse HEAD)" \
  --prefer laptop --finish '{"by": "typed", "rule": "C", "from": "laptop"}' "${QC2[@]}" > /dev/null
python3 "$QB" claim --cap 2 --launchctl "$T/lc-fail" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
mkdir -p "$T/hb/Library/LaunchAgents"; fixture_finish_ready "$T/hb/.claude"
HOME="$T/hb" DISPATCH_HOST=buildbox python3 "$QB" claim --cap 2 --launchctl "$T/lc-fail" --prefix org.example.claude \
  --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--ship state handed_back_at | python3 -c 'import json, sys; s, d = sys.stdin.read().split(" ", 1); print(s, " ".join(sorted(json.loads(d))))')" \
  "queued buildbox laptop" "a preferring landing handed back here and then by a peer carries both hosts' marks"
live; rec other "$LIVE" s-other
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --claim "${QC2[@]}" > /dev/null 2>&1
check "$(qget repo--bhi state) $(qget repo--ship state)" "claimed queued" \
  "  cap 2, 1 busy here: the high build takes the last slot; the peer's later refusal never wiped this host's mark"
rm_own "$T/hb"
qreset
# a node-local landing's qid names its scope: a no-room why that names one never reaches the fleet ref's prefer_why
cat > "$T/q-scrub.py" <<'PQ'
import importlib.machinery, sys
sys.dont_write_bytecode = True
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
s = [x for x in q.stores() if isinstance(x, q.Fleet)][0]
entries, _ = s.view()
q.prefer_release(s, [(k, e) for k, e in entries.items()], "laptop",
                 "the run cap (1 of 2 busy on laptop; last slot kept for local=acme_corp:repo--ship, waiting for a slot)")
PQ
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bpref" --prefer laptop "${QC2[@]}" > /dev/null
python3 "$T/q-scrub.py" "$QB" > /dev/null 2>&1
check "$(qget repo--bpref prefer_why)" "the run cap (1 of 2 busy on laptop; last slot kept for a node-local entry, waiting for a slot)" \
  "a released build's prefer_why names no node-local entry's scope"
qreset
live; rec other "$LIVE" s-other
pred gamma
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bold" --after "$BR-gamma" "${QC2[@]}" > /dev/null
landp gamma
sleep 1
fin ship
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bnew" --claim --cap 2 --launchctl "$T/lc-fail" --prefix org.example.claude \
  --jobbin "$B/dispatch" > "$T/out" 2>&1
check "$(qget repo--ship state) $(qget repo--bold state) $(qget repo--bnew state)" "queued claimed queued" \
  "an --after build is room-filtered on the plain cap: when the landing ahead fails, it takes the slot ahead of a newer plain build"
qreset
live; rec xx "$LIVE" s-xx
live; rec cc "$LIVE" s-cc
fin yy
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-xx" --priority high --claim "${QC2[@]}" > "$T/out"
check "$(qget repo--xx state) $(qget repo--yy state)" "claimed queued" \
  "2 of 2 busy: a live run's own --next is never narrowed by a landing that cannot claim either"
qreset
live; rec other "$LIVE" s-other
sleep 0 & DP=$!; wait "$DP"; rec ship "$DP" s-ship
fin ship
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --claim "${QC2[@]}" > "$T/out"
check "$(qget repo--bhi state) $(qget repo--ship state)" "queued claimed" \
  "a landing whose build's record is unended but its run dead is no own landing: the last slot is kept for it"
qreset
live; mkdir -p "$RUNS"
printf '{"mode":"headless","repo":"%s","topic":"ship","branch":"%s-ship","pid":%s,"proc_start":"%s","session":"s-sib","started":%s}' \
  "$T/sibling" "$BR" "$LIVE" "$(pst "$LIVE")" "$(date +%s)" > "$RUNS/00000000-0000$RANDOM-sib.ship.json"
fin ship
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --claim "${QC2[@]}" > "$T/out"
check "$(qget repo--bhi state) $(qget repo--ship state)" "queued claimed" \
  "a landing whose topic runs in a sibling repo is no own landing: the last slot is kept for it"
qreset
live; mkdir -p "$RUNS"
printf '{"mode":"headless","repo":"%s","topic":"bhi","branch":"%s-bhi","pid":%s,"proc_start":"%s","session":"s-sib","started":%s}' \
  "$T/sibling" "$BR" "$LIVE" "$(pst "$LIVE")" "$(date +%s)" > "$RUNS/00000000-0000$RANDOM-sib.bhi.json"
fin ship
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --claim "${QC2[@]}" > "$T/out"
check "$(qget repo--bhi state) $(qget repo--ship state)" "queued claimed" \
  "a build whose topic runs only in a sibling repo is narrowed as any build: the landing takes the last slot"
qreset

# own-cap the tighter ceiling: its last own slot is kept for the queued landing as the total's is (own-cap's landing review)
QC7=(--cap 7 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
printf 'laptop:2\n' > "$(cfg_own wharf-runs/own-cap)"
live; rec other "$LIVE" s-other
fin ship
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bhi" --priority high --claim "${QC7[@]}" > "$T/out"
check "$(qget repo--bhi state) $(qget repo--ship state)" "queued claimed" \
  "own-cap 2, 1 own busy, run-cap 7: the high build waits and the landing takes the last own slot"
has "$T/out" '"no_room": "the own run cap (2 of 2 own runs busy); the next step waits for a run to end"' \
  "  …the build's why is the own cap, no longer naming the landing it claimed, counted again with it (own-cap's fix round)"
rm -f "$(cfg_own wharf-runs/own-cap)"
qreset
# a live run's --next (an own entry): its count leaves its own run out, its reason counts every own run (own-cap's fix round)
printf 'laptop:2\n' > "$(cfg_own wharf-runs/own-cap)"
live; rec bnx "$LIVE" s-bnx; live; rec o1 "$LIVE" s-o1; live; rec o2 "$LIVE" s-o2
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bnx" --claim "${QC7[@]}" > "$T/out" 2>&1
check "$(qget repo--bnx state)" "queued" "own-cap 2, three own runs busy, one the branch's own: its --next waits"
has "$T/out" '"no_room": "the own run cap (3 of 2 own runs busy); the next step waits for a run to end"' \
  "  …saying every own run busy, its own included"
rm -f "$(cfg_own wharf-runs/own-cap)"
qreset
printf 'bad\n' > "$(cfg_own wharf-runs/own-cap)"
live
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bmal" --claim "${QC7[@]}" > "$T/out" 2>&1
check "$(qget repo--bmal state)" "queued" "an own-cap that does not read holds the claim"
has "$QL" '"why": "wharf-runs/own-cap does not read; starts held; the next step waits for a run to end"' \
  "  …and the no-room event says why (own-cap's fix round)"
rm -f "$(cfg_own wharf-runs/own-cap)"
qreset

echo "the order (shared-queue-scopes S3, R10-R13; ship-order S3): priority, this host's own scope, a finish first, the older ship; a pin or a preference breaks a tie"
# a confidential scope `vault` (its repo, its own store on that repo's origin); its berths the claiming host `buildbox`
git init -q --bare "$T/vault.git"
git init -q -b main "$T/vault"; (cd "$T/vault" && echo x > f && git add f && git commit -qm init && git remote add origin "$T/vault.git" && git push -q origin main)
VR="$T/vault"; VBR=claude/laptop/2026-11-26
sreg() {   # BERTHS_JSON [QUEUE_REPO]: the scope vault, its berths, its shared store's repo (none: a node-local folder)
  printf '{"repos": {"%s": {}, "%s": {}}, "scopes": {"vault": {"confidential": true, "repos": ["%s"], "berths": %s%s}}}\n' \
    "$VR" "$T/repo" "$VR" "$1" "${2:+, \"queue_repo\": \"$2\"}" > "$T/repos.json"
}
export CLAUDE_REPOS_JSON="$T/repos.json"
QC9=(--cap 9 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
SGIT=(git --git-dir="$T/vault.git")
sget() { local k=$1; shift; "${SGIT[@]}" show "refs/regatta/queue:queue/$k.json" 2>/dev/null | python3 "$T/qget.py" "$@" 2>/dev/null; }
sreset() { qreset; "${SGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null; }
vbr() { git -C "$VR" branch -q "$VBR-$1" main && git -C "$VR" push -q origin "$VBR-$1"; }
qas() { DISPATCH_HOST=$1 python3 "$QB" "${@:2}"; }
vput() { qas "$1" enqueue --repo "$VR" --branch "$VBR-$2" "${@:3}" > /dev/null; }   # HOST TOPIC [flags]: a vault run
oput() { qas "$1" enqueue --repo "$T/repo" --branch "$BR-$2" "${@:3}" > /dev/null; }  # HOST TOPIC [flags]: an open run
finas() {   # HOST TOPIC [flags]: a finish of an open branch, as autofinish-run's put makes one
  qas "$1" enqueue --kind finish --repo "$T/repo" --branch "$BR-$2" --tip "$(git -C "$T/repo" rev-parse HEAD)" \
    --finish "{\"by\": \"sweep\", \"rule\": \"A\", \"from\": \"$1\"}" "${@:3}" > /dev/null
}
order() {   # [HOST]: the keys HOST claimed, in claim order (queue.jsonl's `claimed` lines)
  python3 -c 'import json, sys
print(" ".join(d["key"].split(":", 1)[1] for d in map(json.loads, open(sys.argv[1])) if d.get("event") == "claimed" and d.get("host") == sys.argv[2]))' "$QL" "${1:-buildbox}" 2>/dev/null
}
tiers() {   # HOST: the queued rows of HOST's list --json, in its order, KEY:TIER each
  qas "$1" list --json "${QC9[@]}" 2>/dev/null | python3 -c 'import json, sys
print(" ".join("%s:%s" % (e["qid"].split(":", 1)[1], e.get("tier")) for e in json.load(sys.stdin)["entries"] if e["state"] == "queued"))'
}

sreset; sreg '["buildbox"]' "$VR"; vbr o1
vput buildbox o1 --priority high
mkdir -p "$FM"; : > "$FM/s-force"
CLAUDE_CODE_SESSION_ID=s-force oput buildbox f1 --priority force
qas buildbox claim "${QC9[@]}" > /dev/null 2>&1
check "$(order)" "repo--f1 vault--o1" "a forced outside build is claimed before a high own-scope one: priority first"

sreset; sreg '["buildbox"]' "$VR"; vbr o2
oput buildbox old; finas laptop land; sleep 1
vput buildbox o2
check "$(tiers buildbox)" "vault--o2:0 repo--land:3 repo--old:3" "list --json in buildbox's order, each queued row's tier: its own scope's build first (R13)"
qas buildbox list "${QC9[@]}" > "$T/out" 2>&1
has "$T/out" "rank 1 · queued 0 min ago · tier 0" "  the plain list says the tier"
check "$(head -1 "$T/out" | cut -c1-12)" "o2          " "  its first row the own-scope build"
check "$(tiers laptop)" "repo--land:3 repo--old:3 vault--o2:3" "  the same queue in another host's order (no berth of the scope): tier 3, the finish first, then by age"
qas buildbox claim "${QC9[@]}" > /dev/null 2>&1
check "$(order)" "vault--o2 repo--land repo--old" "a normal own-scope build is claimed before an older open build and before an open landing"
has "$QL" '"tier": 0' "  the claimed line says its tier"

# ship-order S3: before it the whole tier went first, so a pinned or preferring newcomer passed every older ship
OLD=$(( $(date +%s) - 3600 ))
sreset
oput laptop rest --queued-at "$OLD"
oput buildbox pref --prefer buildbox --queued-at "$(( OLD + 60 ))"
oput laptop pin --pin buildbox --why "a live system only there" --queued-at "$(( OLD + 120 ))"
qas buildbox claim "${QC9[@]}" > /dev/null 2>&1
check "$(order)" "repo--rest repo--pref repo--pin" "an older ship no host is named for goes before a newer one preferring here, and that before a newer one pinned here"
check "$(grep '"event": "claimed"' "$QL" | grep -o '"tier": [0-9]' | tr -dc '0-9')" "321" "  each claimed line still says its tier"

sreset
oput laptop rest --queued-at "$OLD"
oput buildbox pref --prefer buildbox --queued-at "$OLD"
oput laptop pin --pin buildbox --why "a live system only there" --queued-at "$OLD"
qas buildbox claim "${QC9[@]}" > /dev/null 2>&1
check "$(order)" "repo--pin repo--pref repo--rest" "between ships of one start: pinned here, then preferring here, then the rest"

sreset
pred gate
oput laptop waits --after "$BR-gate" --queued-at "$OLD"; oput laptop away --prefer spare
oput laptop other --queued-at "$(( OLD + 60 ))"; oput buildbox pref --prefer buildbox
qas buildbox claim "${QC2[@]}" > /dev/null 2>&1
check "$(order) $(qget repo--waits state)" "repo--other repo--pref queued" "no slot waits for the order: the older entry whose step has not landed is passed, and the next ones run"
oput laptop next; landp gate
qas buildbox claim --cap 3 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(order) $(qget repo--next state)" "repo--other repo--pref repo--waits queued" "  and it kept its place: first of what is left once its step landed"

sreset
oput buildbox b5 --prefer buildbox; sleep 1
finas buildbox f5 --prefer buildbox
qas buildbox claim "${QC9[@]}" > /dev/null 2>&1
check "$(order)" "repo--f5 repo--b5" "inside a band a finish before a build, the build the older"

sreset; sreg '["laptop", "buildbox"]' "$VR"; vbr o6
vput buildbox o6
check "$(REGATTA_LAPTOP=laptop tiers laptop)" "vault--o6:3" "the laptop given a berth of the scope still has no own scope: tier 3 there (R11)"
check "$(REGATTA_LAPTOP=laptop tiers buildbox)" "vault--o6:0" "  the other berth's own"

sreset; sreg '["buildbox"]'; vbr o7
vput buildbox o7
check "$(tiers buildbox)" "vault--o7:0" "a scope with no shared store here: its node-local folder's entry is tier 0 on its host"
printf '{"repos": ' > "$T/repos.json"
check "$(tiers buildbox)" "vault--o7:3" "  a torn registry gives no tier 0 (the fence trap: an unread registry is no scope's)"
sreg '["buildbox"]' "$VR"

sreset; sreg '["buildbox"]' "$VR"; vbr o8
live; rec other "$LIVE" s-other
finas laptop l8; sleep 1
vput buildbox o8
qas buildbox claim "${QC2[@]}" > /dev/null 2>&1
check "$(sget vault--o8 state) $(qget repo--l8 state)" "claimed queued" \
  "cap 2, 1 busy: a normal own-scope build takes the last slot ahead of an outside normal landing (R12)"
sreset; live; rec other "$LIVE" s-other
finas laptop l8b; sleep 1
oput buildbox b8
qas buildbox claim "${QC2[@]}" > /dev/null 2>&1
check "$(qget repo--b8 state) $(qget repo--l8b state)" "queued claimed" "  an outside normal build in its place leaves that slot to the landing, as before"
sreset; live; rec other "$LIVE" s-other; vbr o8c
finas laptop l8c --priority high; sleep 1
vput buildbox o8c
qas buildbox claim "${QC2[@]}" > /dev/null 2>&1
check "$(sget vault--o8c state) $(qget repo--l8c state)" "queued claimed" "  and an own-scope build yields it to a high landing: priority first"
sreset; live; rec other "$LIVE" s-other; vbr o8d
oput buildbox b8d --priority high; sleep 1
finas laptop l8d; sleep 1
vput buildbox o8d
qas buildbox claim "${QC2[@]}" > /dev/null 2>&1
check "$(qget repo--b8d state) $(sget vault--o8d state) $(qget repo--l8d state)" "claimed queued queued" \
  "  a high outside build ahead of them takes it: the landing an own-scope build outranks narrows no build ahead (R10, R12)"
sreset; vbr o8e
live; mkdir -p "$RUNS"
printf '{"mode":"headless","repo":"%s","topic":"o8e","branch":"%s","pid":%s,"proc_start":"%s","session":"s-o8e","started":%s}' \
  "$VR" "$VBR-o8e" "$LIVE" "$(pst "$LIVE")" "$(date +%s)" > "$RUNS/00000000-0000$RANDOM-vault.o8e.json"
oput buildbox b8e --priority high; sleep 1
finas laptop l8e; sleep 1
CLAUDE_CODE_SESSION_ID=s-o8e vput buildbox o8e --by s-o8e
qas buildbox claim "${QC2[@]}" > /dev/null 2>&1
check "$(qget repo--b8e state) $(sget vault--o8e state) $(qget repo--l8e state)" "queued queued claimed" \
  "  but an own-scope --next of a live run between them (it takes its run's slot, never the free one) leaves the landing its slot"

sreset; sreg '["buildbox", "spare"]' "$VR"; vbr o9
vput spare o9 --prefer spare
qas buildbox claim "${QC9[@]}" > /dev/null 2>&1
check "$(sget vault--o9 state prefer)" "queued spare" "an own-scope entry preferring another berth waits out that berth's grace: the tier orders, it never claims past a preference"
sreset

echo "the ship that began first (ship-order S1), on the real roads: its re-put branch ahead of a newer one, in the claim and the listing"
qreset
# a live row on the ledger's protocol, as every fleet host has: a cancel leaves the job's tombstone
printf '{"host": "laptop", "protocol": 6, "at": %s, "load": {}, "mem": {}, "limits": {}, "headroom": {"room": true}, "slots": {"busy": 0, "cap": 2}, "runs": []}\n' "$(date +%s)" > "$T/row.json"
python3 "$QB" hosts put --file "$T/row.json" --refresh > /dev/null
put() { python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-$1" "${QC2[@]}" "${@:2}"; }
put first --queued-at "$(( $(date +%s) - 172800 ))" > /dev/null; put newer > /dev/null
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-first" "${QC2[@]}" > /dev/null
sleep 1; put first > "$T/out"; put urgent --priority high > /dev/null
check "$(python3 "$T/jget.py" rank < "$T/out")" "1" "the put's own JSON says its place: first, though put last"
check "$(tiers laptop)" "repo--urgent:3 repo--first:3 repo--newer:3" "  a higher band still goes ahead of it"
python3 "$QB" list "${QC2[@]}" > "$T/out" 2>&1
check "$(grep -c "ship since $(python3 -c 'import time; print(time.strftime("%Y-%m-%d", time.localtime(time.time() - 172800)))') " "$T/out")" "1" "  the listing says since when, for that one alone"
python3 "$QB" claim "${QC2[@]}" > /dev/null 2>&1
check "$(qget repo--urgent state) $(qget repo--first state) $(qget repo--newer state)" "claimed claimed queued" "  and cap 2 claims the two, the newer one waiting"
qreset

echo "a redo takes its step's place in line (ship-order S2): tests/test_ship_from.py"
python3 "$(dirname "$0")/test_ship_from.py" > "$T/ship-from.out" 2>&1
check "$?" "0" "ship-order S2's cases (tests/test_ship_from.py)"
tail -30 "$T/ship-from.out"

echo
[ "$fails" = 0 ] && echo "test_rank: all passed" || { echo "test_rank: $fails failed"; exit 1; }
