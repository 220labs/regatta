#!/usr/bin/env bash
# A confidential scope's shared queue (scope-queue, 2026-11-16): the registry's `scopes.<name>.queue_repo` names one of
# the scope's own repos, whose origin holds the scope's queue ref, so any of the scope's berths claims what any host of
# the scope put — a putting host that is down, full or claims only force work never holds it. Cases: a scope's entry
# put on one host and claimed by its berth; never by a host off the berths, never under a torn registry; a spawn and a
# finish the same; an existing queue-local folder moved once; `dispatch --queue` naming a scope with no shared store;
# a scope's run stopped on a usage limit back in its own store (account-drain S5, R18).
# Run by test_queue.sh. Scratch HOME, bare repos as every origin, a stand-in launchctl; every name is synthetic.
#   bash modules/wharf-runs/tests/test_scope_queue.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset WEEKLY_RUN REGATTA_UNATTENDED CLAUDE_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME
unset $(compgen -v | grep '^DISPATCH_')
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
T=$(cd "$T" && pwd -P)
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/hm"; HL="$T/hm/Library"; mkdir -p "$HL/LaunchAgents"
export ACCOUNTS_FILE="$T/no-accounts.json"
fixture_gitconfig "$T/gitconfig"
cat > "$T/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
case "\$1" in
  print) [ -f "$T/running.\${2##*/}" ] && printf '\tstate = running\n';;
  bootout) rm -f "$T/running.\${2##*/}";;
esac
exit 0
EOF
chmod +x "$T/launchctl"
printf '%s\n' '#!/bin/sh' '[ "$1 $2" = "--user is-system-running" ] && [ "$#" = 2 ] || exit 1' 'echo running' > "$T/systemctl"
chmod +x "$T/systemctl"; export SYSTEMD_LAUNCHCTL_SYSTEMCTL="$T/systemctl"
export DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_DEFAULT_ON= DISPATCH_HOST=laptop
export DISPATCH_QUEUE_START_PAUSE=0   # a start word's retry after a lost swap waits no pause here (queue-claim-dead)
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
QB="$B/dispatch-queue"; LA="$HL/LaunchAgents"; JD="$HOME"/.local/state/wharf-runs/jobs; QL="$HL/Logs/claude-weekly/queue.jsonl"
QC=(--cap 3 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")

# every repo has a bare origin: the scope's queue rides on its knowledge repo's, and a berth fetches a branch from its own
mkrepo() {   # NAME: $T/NAME with origin $T/NAME.git, main pushed
  git init -q --bare "$T/$1.git"
  git init -q -b main "$T/$1"; (cd "$T/$1" && echo x > f && git add f && git commit -qm init && git remote add origin "$T/$1.git" && git push -q origin main)
}
mkrepo vault; mkrepo vaultkn; mkrepo tide
VR="$T/vault"; VK="$T/vaultkn"; OR="$T/tide"
reg() {   # QUEUE_REPO [BERTHS_JSON]: the scope vault (confidential: the vault repo and its knowledge repo), its queue repo
  printf '{"repos": {"%s": {}, "%s": {}, "%s": {}}, "scopes": {"vault": {"confidential": true, "repos": ["%s", "%s"], "berths": %s%s}}}\n' \
    "$VR" "$VK" "$OR" "$VR" "$VK" "${2:-[\"buildbox\"]}" "${1:+, \"queue_repo\": \"$1\"}" > "$T/repos.json"
}
export CLAUDE_REPOS_JSON="$T/repos.json"
reg "$VK"
VH=$(printf vault | shasum -a 256 | cut -c1-8)   # the scope's marker hex: what its shared store's queue ids name
SGIT=(git --git-dir="$T/vaultkn.git")
FGIT=(git --git-dir="$T/queue.git")
cat > "$T/qget.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
print(" ".join(",".join(sorted(d[k])) if isinstance(d.get(k), dict) else str(d.get(k)) for k in sys.argv[1:]))
PY
sget() { local k=$1; shift; "${SGIT[@]}" show "refs/regatta/queue:queue/$k.json" 2>/dev/null | python3 "$T/qget.py" "$@" 2>/dev/null; }
fget() { local k=$1; shift; "${FGIT[@]}" show "refs/regatta/queue:queue/$k.json" 2>/dev/null | python3 "$T/qget.py" "$@" 2>/dev/null; }
lget() { local f="$HL/Caches/run-seed/queue-local/$1/$2.json"; [ -f "$f" ] && python3 "$T/qget.py" "${@:3}" < "$f" 2>/dev/null; }
qplists() { ls "$JD"/org.example.claude.dispatch.*.plist 2>/dev/null; }
reset() {
  "${SGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null; "${FGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
  "${FGIT[@]}" update-ref -d refs/regatta/hosts 2>/dev/null
  rm_own "$HL/Caches/run-seed/queue" "$HL/Caches/run-seed/queue-local" "$HL/Logs/claude-weekly/run-seed-runs"
  rm_own "$LA"/*.plist "$JD"/*.plist "$T/calls" "$QL"
  rm -f "$T"/running.*
}
branch() {   # REPO TOPIC: a claude/* branch on origin
  git -C "$1" branch -q "claude/laptop/2026-11-16-$2" main && git -C "$1" push -q origin "claude/laptop/2026-11-16-$2"
}
enq() {   # HOST REPO TOPIC [flags]: one put, its JSON in $T/out
  DISPATCH_HOST=$1 python3 "$QB" enqueue --repo "$2" --branch "claude/laptop/2026-11-16-$3" "${QC[@]}" "${@:4}" > "$T/out" 2> "$T/err"
}
claim_as() { DISPATCH_HOST=$1 python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1; }
migrate() {   # [HOST]: migrate_local alone, as a sweep runs it
  python3 - "$QB" "${1:-laptop}" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
q.migrate_local(sys.argv[2])
PY
}
outget() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(" ".join(str(d.get(k)) for k in sys.argv[2:]))' "$T/out" "$@" 2>/dev/null; }

bash "$B/../tests/test_shared_builders.sh" || fails=$((fails+1))

echo "scope-queue: a scope's entry is put in its shared store and claimed by its berth, never by the putting host's queue"
reset; branch "$VR" a1
enq laptop "$VR" a1; check "$?" "0" "a vault run put on laptop (no berth of the scope): queued"
check "$(outget store result)" "scope=$VH queued" "  in the scope's shared store, named by its marker, never its name"
check "$(sget vault--a1 state from)" "queued laptop" "  on its queue repo's origin, the putting host named"
check "$(fget vault--a1 state)" "" "  never on the fleet's ref"
check "$(ls "$HL/Caches/run-seed/queue-local" 2>/dev/null | wc -l | tr -d ' ')" "0" "  and no queue-local folder"
claim_as laptop
check "$(sget vault--a1 state claimed_by)" "queued None" "the putting host, off the scope's berths, never claims it (it may be down or force-only)"
claim_as otherbox
check "$(sget vault--a1 state claimed_by)" "queued None" "a host the registry names nowhere never claims it either"
claim_as buildbox
check "$(sget vault--a1 state claimed_by)" "claimed buildbox" "the scope's berth claims it, whoever put it"
check "$(qplists | grep -c '\.a1\.')" "1" "  its job loaded"
mv_as() { DISPATCH_HOST=buildbox python3 "$QB" moves --cached-code "$@" "${QC[@]}" 2>/dev/null; }   # step-report's capture asks so
check "$(mv_as --store "scope=$VH" --json | grep -c "\"key\": \"scope=$VH:vault--a1\"")" "2" "  its put and its claim are in the scope's own moves log (moves --store)"
check "$(mv_as --json | grep -c vault--a1)" "0" "  and in no other's"
check "$(mv_as --store "scope=$VH" --json --key vault--a1 | grep -c .)" "2" "  found by the key alone too"
mv_as --store "scope=$VH" --audit > "$T/out2"; check "$?:$(grep -cE '^(protocol|ledger)' "$T/out2")" "0:0" "  whose audit is its own, with no word on the fleet's hosts"
mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.away"
mv_as --store "scope=$VH" --audit > "$T/out2"; check "$?:$(grep -c "the ref holds this host's" "$T/out2")" "0:1" "  and with no fleet home on the host"
check "$(grep -cE '^home [0-9a-f]{12}$' "$T/out2")" "1" "  which home it read, as a digest"
mv_as --json > /dev/null; check "$?" "4" "  where the fleet's own is exit 4"
mv "$T/queue-repo.away" "$(cfg_own wharf-runs/queue-repo)"
mv "$T/vaultkn.git" "$T/vaultkn.away"
mv_as --store "scope=$VH" --json > "$T/out2"; check "$?:$(grep -c . "$T/out2")" "5:2" "  a home that does not answer: this host's last fetch, exit 5"
mv_as --store "scope=$VH" --audit > /dev/null; check "$?" "5" "  and its audit says so too"
DISPATCH_HOST=buildbox python3 "$QB" moves --store "scope=$VH" "${QC[@]}" > /dev/null 2> "$T/err"
has "$T/err" "did not answer (the queue ref of scope=$VH does not read)" "  in words of its own: git's could name the scope's repo"
mv "$T/vaultkn.away" "$T/vaultkn.git"
mv_as --store "scope=00000000" --json > /dev/null; check "$?" "4" "  a store that is not here: exit 4"
mv_as --store "local=vault" --json > /dev/null; check "$?" "4" "  a node-local one keeps no moves log"
mv_as --store "" --json > "$T/out2"; check "$?:$(grep -c . "$T/out2")" "2:0" "  an empty one is none, never the fleet's"
P=$(qplists | grep '\.a1\.' | head -1)
check "$(python3 -c 'import plistlib, sys; print(" ".join(plistlib.load(open(sys.argv[1], "rb"))["ProgramArguments"]))' "$P" | grep -c -- "--from-queue scope=$VH:vault--a1")" "1" "  fired with the scope store's queue id"
check "$(python3 -c 'import plistlib, sys; e = plistlib.load(open(sys.argv[1], "rb"))["EnvironmentVariables"]; print(e.get("DISPATCH_QUEUE_HERE"), e.get("DISPATCH_QUEUE_SPAWN"))' "$P")" "None None" "  any berth may take it back, and it is no spawn"
DISPATCH_HOST=buildbox python3 "$QB" mine "scope=$VH:vault--a1" --label "$(basename "$P" .plist)" > "$T/out2" 2>&1
check "$?" "0" "  the fired job's mine finds its claim in the scope's store"

echo "  a berth with no room, or the putting host never sweeping, holds nothing: any other berth claims"
reset; reg "$VK" '["buildbox", "spare"]'; branch "$VR" a2
enq laptop "$VR" a2 --prefer laptop --typed   # typed: an untyped one on the laptop goes to the dispatch host (S3)
claim_as spare
check "$(sget vault--a2 state claimed_by)" "claimed spare" "an entry preferring a host off the berths is claimed by a berth at once (that preference holds nothing)"
reset; reg "$VK" '["laptop", "buildbox"]'; branch "$VR" a4
printf 'laptop:force\n' > "$(cfg_own wharf-runs/claim-floor)"
enq laptop "$VR" a4 --prefer laptop --typed
claim_as laptop
check "$(sget vault--a4 state claimed_by)" "queued None" "the putting host a berth that claims only force work: it leaves the scope's entry"
check "$(sget vault--a4 prefer_off | grep -cE '^[0-9]+$')" "1" "  its own pass lets go of the preference (prefer_off)"
check "$(sget vault--a4 prefer_why | grep -c 'claim-floor')" "1" "  saying why"
claim_as buildbox
check "$(sget vault--a4 state claimed_by)" "claimed buildbox" "  so the other berth claims at once, not after the grace: the laptop never in the way"
rm -f "$(cfg_own wharf-runs/claim-floor)"
reg "$VK"
echo "  shared-queue S3 (R14): a scope's entry the laptop puts preferring itself, untyped, prefers the dispatch host where it is a berth, else none"
reset; reg "$VK" '["laptop", "spare"]'; branch "$VR" a5; branch "$VR" a6
enq laptop "$VR" a5 --prefer laptop
check "$(sget vault--a5 state host prefer)" "queued  " "the dispatch host no berth of the scope: preferring no host, so any berth claims at once"
has "$QL" 'berths and clone hosts leave out buildbox' "  said in queue.jsonl, in words that name no scope (prefer-rerouted)"
reg "$VK" '["laptop", "buildbox"]'
enq laptop "$VR" a6 --prefer laptop
check "$(sget vault--a6 prefer)" "buildbox" "  the dispatch host a berth: preferring it"
reg "$VK"

echo "  the fence: a torn registry refuses the put and the claim; a scope's store never holds another scope's repo"
reset; branch "$VR" a3
enq laptop "$VR" a3
printf '{"repos": ' > "$T/torn.json"
CLAUDE_REPOS_JSON="$T/torn.json" claim_as buildbox
check "$(sget vault--a3 state claimed_by)" "queued None" "a torn registry at the claim: never claimed (fails closed)"
CLAUDE_REPOS_JSON="$T/torn.json" DISPATCH_HOST=laptop python3 "$QB" enqueue --repo "$VR" --branch claude/laptop/2026-11-16-a3b "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "a torn registry at the put: refused, exit 2"
check "$(sget vault--a3b state)" "" "  nothing written to the scope's store"
python3 - "$QB" "$VR" "$OR" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
own = {"repo": q.repo_word(sys.argv[2]), "branch": "claude/laptop/2026-11-16-f1", "state": "queued"}
other = {"repo": q.repo_word(sys.argv[3]), "branch": "claude/laptop/2026-11-16-f2", "state": "queued"}
print("own-berth", q.scope_fence(own, "buildbox", "vault"))
print("own-off", q.scope_fence(own, "laptop", "vault"))
print("open-plain", q.scope_fence(other, "buildbox", "vault"))
print("open-spawn", q.scope_fence(dict(other, spawn=True), "buildbox", "vault"))
PY
has "$T/out" "own-berth None" "the scope's own repo on a berth: passes the fence"
has "$T/out" "own-off its scope's berths leave out laptop" "  off the berths: refused"
has "$T/out" "open-plain its repo is not one of its scope's, and it is no spawn" "an open repo's plain entry in a scope's store: refused (only its runs and spawns ride there)"
has "$T/out" "open-spawn None" "  a spawn into an open repo: passes"

echo "  a spawn out of the scope rides in its source scope's store, marked, and its berth claims it"
reset
NM="confidential:$(printf vault | shasum -a 256 | cut -c1-8)"
spawnbr() {   # TOPIC: a seed branch in the open repo whose .review, origin vault's marker, vouches for its brief
  local b="claude/laptop/2026-11-16-$1" f="docs/handoff/2026-11-16-$1"
  git -C "$OR" checkout -q -b "$b" main
  mkdir -p "$OR/docs/handoff"; echo "# $1 brief" > "$OR/$f.md"
  printf '{"origin": "%s", "sha256": "%s", "scan": "clean", "judge": "clean"}\n' "$NM" "$(shasum -a 256 "$OR/$f.md" | cut -d' ' -f1)" > "$OR/$f.review"
  git -C "$OR" add docs; git -C "$OR" commit -qm "seed: $1"; git -C "$OR" checkout -q main; git -C "$OR" push -q origin "$b"
}
spawnbr s1
enq laptop "$OR" s1; check "$?" "0" "a seed carrying a review of the scope's: queued"
check "$(outget store confined)" "scope=$VH True" "  in its source scope's store, confined: its id, which the open caller sees, names no scope"
check "$(sget tide--s1 spawn state)" "True queued" "  marked a spawn"
check "$(fget tide--s1 state)" "" "  never on the fleet's ref"
claim_as laptop
check "$(sget tide--s1 state)" "queued" "  the putting host, off the berths, leaves it"
claim_as buildbox
check "$(sget tide--s1 state claimed_by)" "claimed buildbox" "  the berth claims it, the spawn gate judging it as a spawn"
P=$(qplists | grep '\.s1\.' | head -1)
check "$(python3 -c 'import plistlib, sys; print(plistlib.load(open(sys.argv[1], "rb"))["EnvironmentVariables"].get("DISPATCH_QUEUE_SPAWN"))' "$P")" "1" "  its job told it is a spawn (dispatch judges its caller as _spawn's)"
check "$(grep -c 'scope=\*:\*) \[ "${DISPATCH_QUEUE_SPAWN:-}" = 1 \]' "$B/dispatch")" "1" "  dispatch reads a scope store's id as a caller inside it, bar the claim's spawn word"

echo "  a finish of the scope's branch the same: put anywhere, landed by a berth (TODO.md's land-berths)"
reset; branch "$VR" l1
TIP=$(git -C "$VR" rev-parse "claude/laptop/2026-11-16-l1")
enq laptop "$VR" l1 --kind finish --tip "$TIP" --finish '{"by": "sweep", "rule": "C", "merge": false, "hold": false, "from": "laptop"}' --prefer laptop
check "$?:$(outget store)" "0:scope=$VH" "a finish of a vault branch: queued in the scope's store"
check "$(sget vault--l1 kind state)" "finish queued" "  as a finish"
python3 - "$QB" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
st = q.store_of("scope=" + q.scope_hex("vault"))
e = st.entries()["vault--l1"]
# the landing's own readiness is the finish-queue suites'; here the store's verdicts alone
print("laptop", q.scope_fence(e, "laptop", "vault"))
print("buildbox", q.scope_fence(e, "buildbox", "vault"))
print("hosts", ",".join(q.fleet_hosts(e, scope="vault")))
PY
has "$T/out" "laptop its scope's berths leave out laptop" "  the putting host, no berth, never lands it"
has "$T/out" "buildbox None" "  the scope's berth may"
has "$T/out" "hosts buildbox" "  the unclaimed card counts the berths alone"

echo "  the migration: an existing queue-local folder moves into the scope's store once, at the putting host's sweep"
reset; branch "$VR" m1; branch "$VR" m2
reg "" '["laptop", "buildbox"]'   # no queue_repo yet: today's local folder, which only a berth may put in
enq laptop "$VR" m1; check "$(outget store)" "local=vault" "a scope with no queue_repo: this host's own folder, as before"
enq laptop "$VR" m2
DISPATCH_HOST=laptop python3 "$QB" list "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "this host only, no shared queue: scope vault names no queue_repo" "dispatch --queue names the scope with no shared store, per entry"
DISPATCH_HOST=laptop python3 "$QB" list --json "${QC[@]}" > "$T/out" 2>&1
check "$(python3 -c 'import json, sys; print(sorted({e.get("store_note") for e in json.load(open(sys.argv[1]))["entries"]}))' "$T/out")" \
  "['this host only, no shared queue: scope vault names no queue_repo']" "  and its JSON (store_note)"
python3 - "$B/../../lighthouse/bin/hosts" "$T/out" > "$T/out3" 2>&1 <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("hosts", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(m)
v = m.queue_view(json.load(open(sys.argv[2])))
print("local_only", v["local_only"], "entries", len(v["entries"]), "leak", any("vault" in json.dumps(x) for x in v["entries"]))
PY
has "$T/out3" "local_only 2 entries 0 leak False" "  the Engine room counts them, naming nothing"
# m2 claimed here meanwhile: a claimed entry stays with its run
python3 - "$QB" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
q.Local("vault").do([{"op": "set", "key": "vault--m2", "fields": {"state": "running", "running_on": "laptop"}, "cond": {}}], "test")
PY
ID1=$(lget vault vault--m1 id)
reg "$VK"
DISPATCH_HOST=laptop python3 "$QB" list "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "this host only until the next sweep moves it into scope=$VH" "  once the scope has one, the listing says the move is due"
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "moved local=vault:vault--m1 into its scope's shared queue: queued" "the putting host's sweep moves the queued entry"
check "$(sget vault--m1 state id)" "queued $ID1" "  the same entry, its id kept"
check "$(lget vault vault--m1 state)" "" "  its local file gone"
check "$(lget vault vault--m2 state)" "running" "  a running entry stays with its run"
check "$(grep -c '"event": "scope-migrated"' "$QL")" "1" "  one event per moved entry"
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(grep -c '"event": "scope-migrated"' "$QL")" "1" "  once: the next sweep moves nothing again"
claim_as buildbox
check "$(sget vault--m1 state claimed_by)" "claimed buildbox" "  and the berth claims it there"

echo "  a stale local copy never moves over a newer word of its branch (the build review)"
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" x1; branch "$VR" x2
enq laptop "$VR" x1; enq laptop "$VR" x2
reg "$VK" '["laptop", "buildbox"]'
# x1: re-dispatched from another berth while the laptop was away, and run there (gone from the store); x2: re-dispatched, still queued
enq buildbox "$VR" x1; enq buildbox "$VR" x2; NEW2=$(sget vault--x2 id)
python3 - "$QB" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
q.store_of("scope=" + q.scope_hex("vault")).do([{"op": "remove", "key": "vault--x1", "why": "it ran"}], "test")
PY
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(sget vault--x1 state)" "" "a step that ran in the store meanwhile is never queued again by the laptop's old copy"
check "$(sget vault--x2 id from)" "$NEW2 buildbox" "a newer put of the branch in the store is kept, never replaced by the old copy"
check "$(lget vault vault--x1 state)$(lget vault vault--x2 state)" "" "  both stale local copies go"
check "$(grep -c '"result": "superseded' "$QL")" "2" "  each said, superseded"

echo "  a tombstone holds no run: a newer local put of its branch moves over it; drain_land's old pin is dropped"
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" z1; branch "$VR" z2
enq laptop "$VR" z1
python3 - "$QB" "$VR" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
# main's drain_land wrote a moved landing pinned to its host, typed: z2's entry as such a move left it, its tip on origin
e = dict(q.Local("vault").entries()["vault--z1"], id="drained", key="vault--z2", branch="claude/laptop/2026-11-16-z2", topic="z2",
         host="laptop", pin_kind="typed", pinned_why=q.DRAINED_WHY, tip=q.origin_tip(sys.argv[2], "claude/laptop/2026-11-16-z2"))
q.Local("vault").do([{"op": "put", "key": "vault--z2", "entry": e}], "test")
PY
reg "$VK" '["laptop", "buildbox"]'
python3 - "$QB" "$VR" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
# the store holds an ended finish of z1's branch (a tombstone): no run, which any put replaces
t = {"id": "tomb", "key": "vault--z1", "repo": q.repo_word(sys.argv[2]), "branch": "claude/laptop/2026-11-16-z1", "kind": "finish",
     "state": "ended", "tip": "0" * 40, "ended_at": q.now()}
q.store_of("scope=" + q.scope_hex("vault")).do([{"op": "put", "key": "vault--z1", "entry": t}], "test")
PY
printf 'laptop:force\n' > "$(cfg_own wharf-runs/claim-floor)"
ZID=$(lget vault vault--z1 id)
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(sget vault--z1 id state)" "$ZID queued" "a newer local build over the branch's tombstone in the store: moved, never dropped as superseded"
check "$(sget vault--z2 host pin_kind prefer)" "  buildbox" "drain_land's old typed pin to the putting host: dropped, a preference kept — on the laptop the dispatch host's (shared-queue S3)"
rm -f "$(cfg_own wharf-runs/claim-floor)"

echo "  shared-queue S3 (R14): on the laptop, a drained landing it moves prefers no host where the dispatch host is no berth"
reset; reg "" '["laptop", "spare"]'; branch "$VR" z3; branch "$VR" z4
enq laptop "$VR" z3
python3 - "$QB" "$VR" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
e = dict(q.Local("vault").entries()["vault--z3"], id="drained4", key="vault--z4", branch="claude/laptop/2026-11-16-z4", topic="z4",
         host="laptop", pin_kind="typed", pinned_why=q.DRAINED_WHY, tip=q.origin_tip(sys.argv[2], "claude/laptop/2026-11-16-z4"))
q.Local("vault").do([{"op": "put", "key": "vault--z4", "entry": e}], "test")
PY
reg "$VK" '["laptop", "spare"]'
migrate laptop
check "$(sget vault--z4 state host pin_kind prefer)" "queued   " "the drained landing moved, its pin dropped, preferring no host: buildbox, the dispatch host, is no berth of the scope"
has "$QL" '"road": "migrate"' "  the reroute said in queue.jsonl (prefer-rerouted)"

echo "  the fix round: a relayed run since the put, a tip its tombstone ran, a drained landing origin lacks (TODO.md's scope-queue-left)"
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" r1; branch "$VR" r2; branch "$VR" f1; branch "$VR" d1; branch "$VR" d2
enq laptop "$VR" r1; enq laptop "$VR" r2; enq laptop "$VR" d1; enq laptop "$VR" d2
# d1's tip a commit origin has not got yet; d2's one origin moved past (the branch went on)
git -C "$VR" checkout -q claude/laptop/2026-11-16-d1 && (cd "$VR" && echo d1 > d1f && git add d1f && git commit -qm d1)
D1TIP=$(git -C "$VR" rev-parse HEAD); D2TIP=$(git -C "$VR" rev-parse claude/laptop/2026-11-16-d2)
git -C "$VR" checkout -q claude/laptop/2026-11-16-d2 && (cd "$VR" && echo d2 > d2f && git add d2f && git commit -qm d2 && git push -q origin claude/laptop/2026-11-16-d2) && git -C "$VR" checkout -q main
FTIP=$(git -C "$VR" rev-parse "claude/laptop/2026-11-16-f1")
enq laptop "$VR" f1 --kind finish --tip "$FTIP" --finish '{"by": "sweep", "rule": "C", "merge": false, "hold": false, "from": "laptop"}' --prefer laptop
check "$(lget vault vault--f1 kind state)" "finish queued" "  (a local finish to move)"
python3 - "$QB" "$D1TIP" "$D2TIP" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
# d1, d2 as main's drain_land left a moved landing: a finish pinned here, typed
for t, tip in (("d1", sys.argv[2]), ("d2", sys.argv[3])):
    q.Local("vault").do([{"op": "set", "key": "vault--" + t, "cond": {}, "fields": {
        "kind": "finish", "tip": tip, "host": "laptop", "pin_kind": "typed", "pinned_why": q.DRAINED_WHY}}], "test")
PY
R1ID=$(lget vault vault--r1 id); R2ID=$(lget vault vault--r2 id)
reg "$VK" '["laptop", "buildbox"]'
python3 - "$QB" "$VR" "$FTIP" "$HL/Caches/run-seed/queue-local/vault" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
st, rw = q.store_of("scope=" + q.scope_hex("vault")), q.repo_word(sys.argv[2])
put = lambda t: int(json.load(open("%s/vault--%s.json" % (sys.argv[4], t)))["put_at"])
def relayed(t, at):
    return {"id": "rel-" + t, "key": "vault--" + t, "repo": rw, "branch": "claude/laptop/2026-11-16-" + t, "kind": "build",
            "state": q.RELAYED, "relayed_at": at, "ran_on": "buildbox"}
# R: r1's run was relayed on a berth after the laptop's put (its newer word); r2's before it (the put is the newer word)
# F: f1's tip ran on a berth already, its tombstone in the store
st.do([{"op": "put", "key": "vault--r1", "entry": relayed("r1", put("r1") + 5)},
       {"op": "put", "key": "vault--r2", "entry": relayed("r2", put("r2") - 600)},
       {"op": "put", "key": "vault--f1", "entry": {"id": "tomb-f1", "key": "vault--f1", "repo": rw, "kind": "finish",
        "branch": "claude/laptop/2026-11-16-f1", "state": "ended", "tip": sys.argv[3], "outcome": "launched",
        "ran_on": "buildbox", "ended_at": q.now()}}], "test")
PY
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(sget vault--r1 id state)" "rel-r1 relayed" "R: a relayed run of the branch since the put is kept, never queued again by the old copy"
check "$(lget vault vault--r1 state)" "" "  its stale local copy goes"
check "$(grep -c '"result": "superseded: the branch'"'"'s run was relayed there since this put"' "$QL")" "1" "  said, superseded by the relay"
check "$(sget vault--r2 id)" "$R2ID" "  a relay older than the put holds no run: the put moves over it (the sweep's claim may take it at once)"
check "$(sget vault--f1 id state)" "tomb-f1 ended" "F: a finish whose tip the store's tombstone ran: the tombstone stays"
check "$(lget vault vault--f1 state)" "" "  and the local copy goes, never held every sweep"
check "$(grep -c '"result": "superseded: its tip ran ' "$QL")" "1" "  said, superseded by the run of its tip"
check "$(grep '"event": "scope-migrate-held"' "$QL" | grep -vc 'vault--d1')" "0" "  nothing held (bar d1, below)"
check "$(sget vault--d1 state)" "" "a drained landing whose tip origin lacks stays here, pinned (a berth's run would fail on it; a typed pin in the store is never judged again)"
check "$(lget vault vault--d1 host pin_kind state)" "laptop typed queued" "  its pin as it was"
has "$QL" "origin lacks its tip yet: kept here" "  said, held"
check "$(sget vault--d2 host pin_kind prefer)" "  buildbox" "a drained landing whose tip origin moved past: moved, unpinned (origin holds it)"
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(grep -c '"event": "scope-migrated"' "$QL")" "4" "  each once: the next sweep moves nothing again"
git -C "$VR" push -q origin claude/laptop/2026-11-16-d1
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(sget vault--d1 host pin_kind prefer)$(lget vault vault--d1 state)" "  buildbox" "  once its tip is pushed, the next sweep moves d1 too, unpinned"
[ -n "$R1ID" ] || { echo "  FAIL r1 had no local id"; fails=$((fails+1)); }

echo "  the build review: a newer local put over an older queued one; what no berth may take; two scopes in one folder"
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" q1
enq laptop "$VR" q1 --priority high; QID1=$(lget vault vault--q1 id)
reg "$VK" '["laptop", "buildbox"]'
python3 - "$QB" "$VR" "$HL/Caches/run-seed/queue-local/vault" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
put = int(json.load(open(sys.argv[3] + "/vault--q1.json"))["put_at"])
old = dict(json.load(open(sys.argv[3] + "/vault--q1.json")), id="older-q1", priority="low", put_at=put - 3600,
           queued_at=put - 3600, **{"from": "buildbox"})
q.store_of("scope=" + q.scope_hex("vault")).do([{"op": "put", "key": "vault--q1", "entry": old}], "test")
PY
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(sget vault--q1 id priority from)" "$QID1 high laptop" "an older queued put of the branch in the store: the newer local put replaces it"
check "$(lget vault vault--q1 state)" "" "  its local copy gone"

# a spawn into an open repo that no berth of its scope clones: queued here before queue_repo, kept here after it
reset
printf '{"repos": {"%s": {}, "%s": {}, "%s": {"hosts": ["laptop"]}}, "scopes": {"vault": {"confidential": true, "repos": ["%s", "%s"], "berths": ["buildbox"]}}}\n' \
  "$VR" "$VK" "$OR" "$VR" "$VK" > "$T/repos.json"
branch "$OR" s9
DISPATCH_HOST=laptop python3 "$QB" enqueue --repo "$OR" --branch claude/laptop/2026-11-16-s9 --cwd "$VR" "${QC[@]}" > "$T/out" 2> "$T/err"
check "$(ls "$HL"/Caches/run-seed/queue-local/*/tide--s9.json 2>/dev/null | wc -l | tr -d ' ')" "1" "  (a spawn queued here, no shared store yet)"
printf '{"repos": {"%s": {}, "%s": {}, "%s": {"hosts": ["laptop"]}}, "scopes": {"vault": {"confidential": true, "repos": ["%s", "%s"], "berths": ["buildbox"], "queue_repo": "%s"}}}\n' \
  "$VR" "$VK" "$OR" "$VR" "$VK" "$VK" > "$T/repos.json"
printf 'laptop:force\n' > "$(cfg_own wharf-runs/claim-floor)"   # the sweep's own claim would take the kept entry
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
rm -f "$(cfg_own wharf-runs/claim-floor)"
check "$(sget tide--s9 state)" "" "a spawn no berth of its scope may take (none clones its repo): never moved into the store"
check "$(ls "$HL"/Caches/run-seed/queue-local/*/tide--s9.json 2>/dev/null | wc -l | tr -d ' ')" "1" "  kept here, where it runs as before"
has "$QL" "no berth of its scope may take it there: kept here" "  said, held"
DISPATCH_HOST=laptop python3 "$QB" list "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "this host only, held here at each sweep: no berth of its scope may take it there" "  the listing names the hold beside the entry, never a move the next sweep never makes"
hasnt "$T/out" "until the next sweep moves it" "  and no move is promised for it"
DISPATCH_HOST=laptop python3 "$QB" list --json "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "held here at each sweep" "  --json's store_note too (the Engine room's label)"

# two confidential scopes whose names spell one folder: it moves into neither
reset
printf '{"repos": {"%s": {}, "%s": {}, "%s": {}}, "scopes": {"v_w": {"confidential": true, "repos": ["%s"], "berths": ["laptop", "buildbox"]}, "v w": {"confidential": true, "repos": ["%s", "%s"], "berths": ["laptop", "buildbox"], "queue_repo": "%s"}}}\n' \
  "$VR" "$VK" "$OR" "$OR" "$VR" "$VK" "$VK" > "$T/repos.json"   # the scope with a store last: the old map's winner
python3 - "$QB" "$OR" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
e = {"id": "vw-1", "key": "tide--c1", "repo": q.repo_word(sys.argv[2]), "branch": "claude/laptop/2026-11-16-c1", "kind": "build",
     "state": "queued", "put_at": q.now(), "queued_at": q.now(), "args": [], "env": {}}
q.Local("v_w").do([{"op": "put", "key": "tide--c1", "entry": e}], "test")
PY
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$("${SGIT[@]}" show "refs/regatta/queue:queue/tide--c1.json" 2>/dev/null | wc -c | tr -d ' ')" "0" "a folder two scopes' names spell: its entry never reaches either scope's store"
check "$(lget v_w tide--c1 state)" "queued" "  kept here"
has "$QL" "two confidential scopes' names spell this folder" "  said, held"
DISPATCH_HOST=laptop python3 "$QB" list "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "two confidential scopes' names spell this folder, so it moves into neither" "  and dispatch --queue says why"

echo "  the build review: a torn or offline read never reads as no entry, or as no retirement"
# cancel under a torn registry: unknown (4), the entry kept for a later cancel
reset; reg "$VK" '["buildbox"]'; branch "$VR" c2; enq laptop "$VR" c2
CLAUDE_REPOS_JSON="$T/torn.json" DISPATCH_HOST=laptop python3 "$QB" cancel --repo "$VR" --branch claude/laptop/2026-11-16-c2 "${QC[@]}" > "$T/out" 2>&1
check "$?" "4" "cancel of a scope's branch under a torn registry: unknown (4), never 'nothing queued'"
has "$T/out" "queue unreadable — scope=*" "  said"
check "$(sget vault--c2 state)" "queued" "  the entry still there"
# has: an open repo sent from inside the scope, its store then unreachable
reset; reg "$VK" '["buildbox"]'
git -C "$OR" branch -q claude/laptop/2026-11-16-h1 main; git --git-dir="$T/tide.git" fetch -q "$OR" "+refs/heads/claude/laptop/2026-11-16-h1:refs/heads/claude/laptop/2026-11-16-h1"
DISPATCH_HOST=laptop python3 "$QB" enqueue --repo "$OR" --branch claude/laptop/2026-11-16-h1 --cwd "$VR" "${QC[@]}" > "$T/out" 2> "$T/err"
check "$(outget store)" "scope=$VH" "  (an open branch sent from inside the scope: in its store)"
mv "$T/vaultkn.git" "$T/vaultkn.gone"
DISPATCH_HOST=laptop python3 "$QB" has --repo "$OR" --branch claude/laptop/2026-11-16-h1 > "$T/out" 2>&1
check "$?" "4" "has, its scope's store unreachable and its last fetch naming the branch: unknown (4), never 'no entry'"
DISPATCH_HOST=laptop python3 "$QB" has --repo "$OR" --branch claude/laptop/2026-11-16-h2 > "$T/out" 2>&1
check "$?" "4" "  a missing cached key proves no absence for a possible scoped spawn"
mv "$T/vaultkn.gone" "$T/vaultkn.git"
# dispatch-keep-note: a scope's store judges a note at the claim for an entry that is no spawn, so a noteless re-put
# from inside the scope keeps no note there (the build's landing review); a spawn's note is kept (judged as _spawn's)
reset; reg "$VK" '["buildbox"]'
git -C "$OR" branch -q claude/laptop/2026-11-16-kn main; git --git-dir="$T/tide.git" fetch -q "$OR" "+refs/heads/claude/laptop/2026-11-16-kn:refs/heads/claude/laptop/2026-11-16-kn"
DISPATCH_HOST=laptop python3 "$QB" enqueue --repo "$OR" --branch claude/laptop/2026-11-16-kn --cwd "$VR" --arg=--note --arg=unjudged "${QC[@]}" > "$T/out" 2> "$T/err"
check "$(outget store):$(sget tide--kn confined spawn args)" "scope=$VH:True None ['--note', 'unjudged']" "  (an open branch sent from inside the scope with a note: confined in its store, no spawn)"
DISPATCH_HOST=laptop python3 "$QB" enqueue --repo "$OR" --branch claude/laptop/2026-11-16-kn --cwd "$VR" --replace "${QC[@]}" > "$T/out" 2> "$T/err"
check "$?:$(sget tide--kn state args)" "0:queued []" "a noteless re-put of a confined entry in a scope's store keeps no note (its claim would drop the step for good)"
python3 - "$QB" "$VK" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
e = {"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "confined": True, "spawn": True, "args": ["--note", "answer"]}}
q.apply_op(e, {"op": "put", "key": "k", "note_free": True, "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "confined": True, "spawn": True, "args": []}})
print(e["k"]["args"])
e = {"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "confined": True, "args": ["--note", "unjudged"]}}
q.apply_op(e, {"op": "put", "key": "k", "note_free": True, "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "confined": True, "spawn": True, "args": []}})
print(e["k"]["args"], e["k"].get("spawn"))
PY
check "$(sed -n 1p "$T/out")" "['--note', 'answer']" "  a spawn's re-put in a scope's store (note_free): its resumed answer kept"
check "$(sed -n 2p "$T/out")" "[] True" "  a spawn put over a confined non-spawn entry with a note: none carried (nothing judges a spawn's note)"
# claim: the fleet's ref torn, so no retirement word read this pass: no claim from a scope's store either
reset; reg "$VK" '["buildbox"]'; branch "$VR" w1; branch "$OR" w2
enq laptop "$VR" w1; enq laptop "$OR" w2
GQ=(git --git-dir="$T/queue.git")
blob=$(printf 'not json' | "${GQ[@]}" hash-object -w --stdin)
base=$("${GQ[@]}" rev-parse refs/regatta/queue)
qtree=$("${GQ[@]}" rev-parse "$base^{tree}:queue")
root=$(printf '040000 tree %s\tqueue\n100644 blob %s\tretired.json\n' "$qtree" "$blob" | "${GQ[@]}" mktree)
c=$("${GQ[@]}" commit-tree "$root" -p "$base" -m torn); "${GQ[@]}" update-ref refs/regatta/queue "$c"
claim_as buildbox
check "$(fget tide--w2 state claimed_by)" "queued None" "the fleet's ref torn: no fleet claim"
check "$(sget vault--w1 state claimed_by)" "queued None" "  nor a claim from the scope's store, which relies on the fleet's retirement word"
has "$QL" "the fleet's retirement word did not read" "  said"

echo "  the build review's round 2: scope folders by marker, one registry read, the older put's guard, drained and held pins"
mkdir -p "$T/casedisk"; touch "$T/casedisk/Mixed"
if [ -e "$T/casedisk/mixed" ]; then CASEBLIND=True; else CASEBLIND=False; fi
python3 - "$QB" "$VR" "$T/casedisk" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
a, b = q.Scope("a b", "https://example.invalid/a.git"), q.Scope("a_b", "https://example.invalid/b.git")
print("folders", a.clone != b.clone and a.outbox_d != b.outbox_d)
print("case", sorted(q.scopes_by_word(["Acme", "acme"], fold=True)["acme"]))
print("keep", sorted(q.scopes_by_word(["Acme", "acme"], fold=False)["acme"]), q.scopes_by_word(["a b", "a_b"], fold=False)["a_b"])
print("probe", q.case_blind(sys.argv[3]), q.scopes_by_word(["Acme", "acme"])["acme"] == (["Acme", "acme"] if q.case_blind(q.cache() / "queue-local") else ["acme"]))
# the registry tears between two reads: one read judges every scope, so w1 (the case above's, in the scope's store) is found
# or the call says unknown; two reads listed no scope store and said no word (the fence trap)
real = q.common.read_registry
seq = []
q.common.read_registry = lambda *x, **k: seq.pop(0) if seq else (None, True)
seq[:] = [real()]
torn = []
found = q.find(sys.argv[2], "claude/laptop/2026-11-16-w1", torn, scopes_word=True)
print("find", any(s.name.startswith("scope=") for s, _, _, _ in found) or "scope=*" in [s.name for s, _ in torn])
seq[:] = [(None, True), real()]   # rows read its stores first: torn there, whole at a second read
bad = []
got = q.rows(all_=True, bad_stores=bad)[0]
print("rows", any(k == "vault--w1" for _, k, _ in got) or "scope=*" in [b["store"] for b in bad])
PY
has "$T/out" "folders True" "two scopes whose names spell one word: each its own clone and outbox (the folder by marker)"
has "$T/out" "case ['Acme', 'acme']" "  scopes_by_word joins names a case-blind disk holds in one folder"
has "$T/out" "keep ['acme'] ['a b', 'a_b']" "  and keeps them apart on a case-keeping disk; a b and a_b joined on either"
has "$T/out" "probe $CASEBLIND True" "  the disk is probed (as ls finds it here), and the default folds by that probe"
has "$T/out" "find True" "find's torn word and the stores it lists are one registry read"
has "$T/out" "rows True" "  rows' too"

# the older put carries enqueue's guard: a queued step whose waiting session is live is never replaced
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" g2
enq laptop "$VR" g2; GID=$(lget vault vault--g2 id)
reg "$VK" '["laptop", "buildbox"]'
python3 - "$QB" "$HL/Caches/run-seed/queue-local/vault" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
e = json.load(open(sys.argv[2] + "/vault--g2.json"))
q.Local("vault").do([{"op": "set", "key": "vault--g2", "cond": {}, "fields": {"by": "sess-laptop"}}], "test")
old = dict(e, id="older-g2", by="sess-other", waiter="w", put_at=int(e["put_at"]) - 3600, queued_at=int(e["put_at"]) - 3600)
q.store_of("scope=" + q.scope_hex("vault")).do([{"op": "put", "key": "vault--g2", "entry": old}], "test")
q.waiter_live = lambda cur: True   # the other session waits on its step
print(q.migrate_local("laptop"))
PY
check "$(sget vault--g2 id)" "older-g2" "an older queued step whose session waits on it: never replaced by the migration (enqueue's guard)"
check "$(lget vault vault--g2 state)" "" "  and the local copy goes: the store holds the branch's step, never two claimable copies"
has "$QL" "superseded: the store holds the branch's step, busy queued by session" "  said, superseded"
claim_as laptop; claim_as buildbox
check "$(ls "$JD"/org.example.claude.dispatch.*g2*.plist 2>/dev/null | wc -l | tr -d ' ')" "1" "  both hosts claim: one run of the branch, never two"

# the same finish queued there already: the local copy goes, never a second landing of its tip
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" g3
G3TIP=$(git -C "$VR" rev-parse "claude/laptop/2026-11-16-g3")
enq laptop "$VR" g3 --kind finish --tip "$G3TIP" --finish '{"by": "sweep", "rule": "C", "merge": false, "hold": false, "from": "laptop"}' --prefer laptop
reg "$VK" '["laptop", "buildbox"]'
python3 - "$QB" "$HL/Caches/run-seed/queue-local/vault" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
e = json.load(open(sys.argv[2] + "/vault--g3.json"))
old = dict(e, id="older-g3", put_at=int(e["put_at"]) - 3600, queued_at=int(e["put_at"]) - 3600, **{"from": "buildbox"})
q.store_of("scope=" + q.scope_hex("vault")).do([{"op": "put", "key": "vault--g3", "entry": old}], "test")
PY
printf 'laptop:force\n' > "$(cfg_own wharf-runs/claim-floor)"
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
rm -f "$(cfg_own wharf-runs/claim-floor)"
check "$(sget vault--g3 id)$(lget vault vault--g3 state)" "older-g3" "the same finish queued there already: the store's kept, the local copy goes"
has "$QL" "superseded: the store holds its finish" "  said, superseded"

# enqueue: a spawn preferring a host off the berths, its worktree holding work: never pinned to that host in the store
reset
printf '{"repos": {"%s": {}, "%s": {}, "%s": {"hosts": ["laptop", "buildbox"]}}, "scopes": {"vault": {"confidential": true, "repos": ["%s", "%s"], "berths": ["buildbox"], "queue_repo": "%s"}}}\n' \
  "$VR" "$VK" "$OR" "$VR" "$VK" "$VK" > "$T/repos.json"
branch "$OR" p1
git -C "$OR" worktree add -q "$T/wt-p1" claude/laptop/2026-11-16-p1 && (cd "$T/wt-p1" && echo p > pf && git add pf && git commit -qm p1)
DISPATCH_HOST=laptop python3 "$QB" enqueue --repo "$OR" --branch claude/laptop/2026-11-16-p1 --cwd "$VR" --prefer laptop "${QC[@]}" > "$T/out" 2> "$T/err"
check "$(outget store)" "local=vault" "a run asked from inside the scope whose worktree here holds work, put off the berths: in the scope's folder here"
check "$(sget tide--p1 state)" "transferring" "  its shared ownership reservation is not claimable by a berth"
check "$(lget vault tide--p1 host prefer)" "laptop " "  pinned here, its preference spent"
check "$(lget vault tide--p1 pinned_why | grep -c .)" "1" "  with why"
migrate   # the sweep's migration alone: its claim would take the pinned step here (a pin is claimed whatever its floor)
check "$(sget tide--p1 state)$(lget vault tide--p1 host)" "transferringlaptop" "  the sweep keeps it here while the shared reservation excludes peer claims"
git -C "$T/wt-p1" push -q origin claude/laptop/2026-11-16-p1
migrate   # the sweep's migration alone: its claim would take the pinned step here (a pin is claimed whatever its floor)
check "$(sget tide--p1 state host prefer confined)$(lget vault tide--p1 state)" "queued   True" "  once origin holds it, the next sweep moves it into the store, unpinned"
# the scope's own run, the same: put off the berths with held work, in the scope's folder here, pinned
branch "$VR" p2
git -C "$VR" worktree add -q "$T/wt-p2" claude/laptop/2026-11-16-p2 && (cd "$T/wt-p2" && echo p > pf && git add pf && git commit -qm p2)
DISPATCH_HOST=laptop python3 "$QB" enqueue --repo "$VR" --branch claude/laptop/2026-11-16-p2 --cwd "$VR" --prefer laptop "${QC[@]}" > "$T/out" 2> "$T/err"
check "$(outget store)$(sget vault--p2 state)" "local=vaulttransferring" "the scope's own step stays local with a shared ownership reservation"
check "$(lget vault vault--p2 host)" "laptop" "  pinned here"
# a berth's own put with held work: pinned in the store, as on main's fleet
branch "$VR" p3
git -C "$VR" worktree add -q "$T/wt-p3" claude/laptop/2026-11-16-p3 && (cd "$T/wt-p3" && echo p > pf && git add pf && git commit -qm p3)
DISPATCH_HOST=buildbox python3 "$QB" enqueue --repo "$VR" --branch claude/laptop/2026-11-16-p3 --cwd "$VR" --prefer buildbox "${QC[@]}" > "$T/out" 2> "$T/err"
check "$(outget store)$(sget vault--p3 host)" "scope=${VH}buildbox" "  a berth's put with held work: in the store, pinned to that berth"

# drain_land into a scope: through the scope's folder, pinned until origin holds the tip
reset; reg "$VK" '["laptop", "buildbox"]'; branch "$VR" g4
git -C "$VR" worktree add -q "$T/wt-g4" claude/laptop/2026-11-16-g4 && (cd "$T/wt-g4" && echo g > gf && git add gf && git commit -qm g4)
G4TIP=$(git -C "$T/wt-g4" rev-parse HEAD); G4GD=$(git -C "$T/wt-g4" rev-parse --absolute-git-dir)
mkdir -p "$G4GD/claude" "$HL/Caches/run-seed/queue-local/_land"
AF="autofinish"
printf '{"tip": "%s", "by": "sweep", "rule": "C"}\n' "$G4TIP" > "$G4GD/claude/$AF.json"
printf '{"state": "queued", "repo": "%s", "branch": "claude/laptop/2026-11-16-g4", "queued_at": 1}\n' "$VR" > "$HL/Caches/run-seed/queue-local/_land/g4.json"
printf 'laptop:force\n' > "$(cfg_own wharf-runs/claim-floor)"
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
rm -f "$(cfg_own wharf-runs/claim-floor)"
check "$(sget vault--g4 state)" "" "a drained landing of a scope whose tip origin lacks: never in the store unpinned"
check "$(lget vault vault--g4 host pin_kind kind)" "laptop typed finish" "  kept in the scope's folder here, pinned, for the migration to judge"

echo "  the build review's round 1 (the fresh loop): no berth may take it, a live run beside it, reef's demand, a torn word, a raced put, a held spawn's note"
# a confined put and a spawn of an open repo no berth clones: this host's own folders, as main queued them
reset
printf '{"repos": {"%s": {}, "%s": {}, "%s": {"hosts": ["laptop"]}}, "scopes": {"vault": {"confidential": true, "repos": ["%s", "%s"], "berths": ["buildbox"], "queue_repo": "%s"}}}\n' \
  "$VR" "$VK" "$OR" "$VR" "$VK" "$VK" > "$T/repos.json"
branch "$OR" c9
DISPATCH_HOST=laptop python3 "$QB" enqueue --repo "$OR" --branch claude/laptop/2026-11-16-c9 --cwd "$VR" "${QC[@]}" > "$T/out" 2> "$T/err"
check "$?$(outget store)" "0local=vault" "a confined put no berth of its scope may take: queued in the scope's folder here, never refused"
spawnbr r9
enq laptop "$OR" r9
check "$?$(outget store)" "0local=_spawn" "  a spawn the same: in _spawn here, as on main"
check "$(sget tide--c9 state)$(sget tide--r9 state)" "transferringtransferring" "  neither shared reservation is claimable"

# a spawn's --next beside a live run here, off the berths: in _spawn here, never pinned to this host in the store
reset; reg "$VK" '["buildbox"]'
spawnbr r8
git -C "$OR" worktree add -q "$T/wt-r8" claude/laptop/2026-11-16-r8
sleep 600 & SP=$!
mkdir -p "$HL/Logs/claude-weekly/run-seed-runs"
printf '{"session": "sess-r8", "repo": "%s", "branch": "claude/laptop/2026-11-16-r8", "pid": %d, "started": %d}\n' "$OR" "$SP" "$(date +%s)" > "$HL/Logs/claude-weekly/run-seed-runs/r8.json"
enq laptop "$OR" r8 --prefer laptop
check "$(outget store)$(sget tide--r8 state)" "local=_spawntransferring" "a spawn beside its live run here stays in _spawn with shared ownership reserved"
check "$(lget _spawn tide--r8 running_on)" "None" "  no running_on, main's shape for a node-local entry"
migrate
check "$(sget tide--r8 state)$(lget _spawn tide--r8 state)" "transferringqueued" "  the migration holds it locally and reserves shared ownership while its branch runs here"
has "$QL" "its branch runs here: kept until its run ends" "  said, held"
kill $SP 2>/dev/null; wait $SP 2>/dev/null
python3 -c 'import json, sys, time; p = sys.argv[1]; d = json.load(open(p)); d["ended"] = int(time.time()); json.dump(d, open(p, "w"))' "$HL/Logs/claude-weekly/run-seed-runs/r8.json"
migrate
check "$(sget tide--r8 state)$(lget _spawn tide--r8 state)" "queued" "  once the run ended, the next sweep moves it into the store"

# reef's run demand judges a scope store's entry by the scope's fence: its berth counts it, a host off the berths does not
reset; reg "$VK" '["buildbox"]'; branch "$VR" c1
enq laptop "$VR" c1
DISPATCH_HOST=buildbox python3 "$QB" claimable --json "${QC[@]}" > "$T/out" 2>&1
check "$(outget count)" "1" "claimable (reef's demand) on a berth counts the scope store's entry"
DISPATCH_HOST=laptop python3 "$QB" claimable --json "${QC[@]}" > "$T/out" 2>&1
check "$(outget count)" "0" "  and on a host off the berths, none"

# a run's word under a torn registry: said unknown (4), never dropped with exit 0
reset; reg "$VK" '["buildbox", "laptop"]'; branch "$VR" w12
enq buildbox "$VR" w12
cp "$T/repos.json" "$T/repos.good"; printf '{"repos": {' > "$T/repos.json"
DISPATCH_HOST=laptop python3 "$QB" started --repo "$VR" --branch claude/laptop/2026-11-16-w12 --session s1 "${QC[@]}" > "$T/out" 2>&1
check "$?" "4" "a run's started word under a torn registry: unknown (4), the scope store unread"
has "$T/out" "queue unreadable" "  said"
cp "$T/repos.good" "$T/repos.json"

# the migration's older-put replace is over the entry it judged only: a newer put landed since its read is kept
reset; reg "$VK" '["buildbox", "laptop"]'; branch "$VR" m14
enq buildbox "$VR" m14
sleep 1.2; reg "" '["buildbox", "laptop"]'
enq laptop "$VR" m14; M14L=$(lget vault vault--m14 id)
reg "$VK" '["buildbox", "laptop"]'
python3 - "$QB" "$T/stale.json" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
json.dump(q.store_of("scope=" + q.scope_hex("vault")).entries(), open(sys.argv[2], "w"))
PY
sleep 1.2
enq buildbox "$VR" m14 --priority high; M14P2=$(sget vault--m14 id)
python3 - "$QB" "$T/stale.json" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
stale, real, n = json.load(open(sys.argv[2])), q.Scope.entries, [0]
def entries(self, *a, **k):   # the migration's read taken before the newer put landed
    n[0] += 1
    if n[0] == 1:
        self.removals = []
        return json.loads(json.dumps(stale))
    return real(self, *a, **k)
q.Scope.entries = entries
print("migrate", q.migrate_local("laptop"))
PY
check "$(sget vault--m14 id priority)" "$M14P2 high" "a newer put landed between the migration's read and its write: kept, never replaced by the stale copy"
check "$(lget vault vault--m14 id)" "$M14L" "  the local copy kept, judged again next sweep"

# a held spawn's note names its hold, never the _spawn folder's general word
reset; reg "$VK" '["buildbox"]'
spawnbr k1
git -C "$OR" worktree add -q "$T/wt-k1" claude/laptop/2026-11-16-k1 && (cd "$T/wt-k1" && echo p > pf && git add pf && git commit -qm k1)
enq laptop "$OR" k1 --prefer laptop
check "$(outget store)" "local=_spawn" "  (a seeded spawn with work here, off the berths: in _spawn)"
migrate
DISPATCH_HOST=laptop python3 "$QB" list "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "this host only, held here at each sweep:" "a held spawn's listing names its hold"
hasnt "$T/out" "one that has moves at the next sweep" "  never the _spawn folder's 'moves at the next sweep'"

echo "  the build review's round 2: a plain put's held work, a berth's stale branch, a relative origin, reef under an unread fleet, a hold's cause"
# a plain put (no --prefer) whose worktree here holds work: judged as a preferring one is
reset; reg "$VK" '["buildbox"]'; branch "$VR" h5
git -C "$VR" worktree add -q "$T/wt-h5" claude/laptop/2026-11-16-h5 && (cd "$T/wt-h5" && echo h > hf && git add hf && git commit -qm h5)
enq laptop "$VR" h5
check "$(outget store)$(sget vault--h5 state)$(lget vault vault--h5 host)" "local=vaulttransferringlaptop" "a plain put with held work stays pinned locally with shared ownership reserved"
# the work no longer held here, a pin to a berth meets that reservation: put in this host's folder, then moved to the
# store at once, since the berth reads only the store and this host may sleep before its next sweep (the landing
# review, round 1)
git -C "$T/wt-h5" reset -q --hard HEAD~1
enq laptop "$VR" h5 --pin buildbox --why "the vault disk"
check "$?:$(outget store)" "0:scope=$VH" "a pin to a berth meeting this host's own reservation: moved into the store by the put itself"
check "$(sget vault--h5 state host)" "queued buildbox" "  queued there, pinned to the berth"
# queue-root-cause S13: a person's pinned put moves another branch's waiting entry too, and that move is the sweep's
reset; reg "$VK" '["buildbox"]'; branch "$VR" h7; branch "$VR" h8
for n in h7 h8; do git -C "$VR" worktree add -q "$T/wt-$n" claude/laptop/2026-11-16-$n && (cd "$T/wt-$n" && echo h > hf && git add hf && git commit -qm $n); enq laptop "$VR" $n; done
(cd "$T/wt-h7" && git push -q origin HEAD); git -C "$T/wt-h8" reset -q --hard HEAD~1
enq laptop "$VR" h8 --actor person --pin buildbox --why "the vault disk"
cat > "$T/last_actor.py" <<'PY'
import json, subprocess, sys
g, ref = ["git", "--git-dir=" + sys.argv[1]], "refs/regatta/queue"
files = subprocess.run(g + ["ls-tree", "-r", "--name-only", ref, "log/"], capture_output=True, text=True).stdout.split()
rows = [json.loads(x) for f in files for x in subprocess.run(g + ["show", ref + ":" + f], capture_output=True, text=True).stdout.splitlines()]
print([x["actor"] for x in rows if str(x.get("key")).endswith(":" + sys.argv[2])][-1])
PY
check "$(sget vault--h7 state) $(python3 "$T/last_actor.py" "$T/vaultkn.git" vault--h7)" "queued sweep" "a person's pinned put that migrates another branch's entry: that move is the sweep's"
reset; reg "$VK" '["buildbox", "laptop"]'; branch "$VR" h6
git -C "$VR" worktree add -q "$T/wt-h6" claude/laptop/2026-11-16-h6 && (cd "$T/wt-h6" && echo h > hf && git add hf && git commit -qm h6)
enq laptop "$VR" h6
check "$(outget store)$(sget vault--h6 host)" "scope=${VH}laptop" "  a berth's plain put with held work: in the store, pinned to it"

# a berth's own stale copy of a branch: the claim judges origin's tip, never drops the entry on the old head
reset; reg "$VK" '["buildbox"]'
spawnbr st4
DISPATCH_HOST=laptop python3 "$QB" enqueue --repo "$OR" --branch claude/laptop/2026-11-16-st4 --cwd "$VR" "${QC[@]}" > "$T/out" 2> "$T/err"
check "$(outget store)" "scope=$VH" "  (a confined put of a reviewed seed, in the store)"
git -C "$OR" update-ref refs/heads/claude/laptop/2026-11-16-st4 main   # the berth's own head is older: no review there
claim_as buildbox
check "$(sget tide--st4 state)" "claimed" "a berth whose own head of the branch is older than origin's: judged on origin's tip, claimed"
hasnt "$QL" "its seed carries no docs/handoff" "  never dropped on the stale head"

# Run dispatch's first spawn judgement alone, with its real functions and gate, before its launch path can move HEAD.
python3 - "$B/dispatch" "$T/spawn-first.sh" <<'PY'
import sys
from pathlib import Path
src = Path(sys.argv[1]).read_text()
functions = []
for name in ("spawn_judge", "spawn_tip", "spawn_verdict"):
    functions.append(name + "() {" + src.split(name + "() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n")
Path(sys.argv[2]).write_text("\n".join(functions))
PY
cat >> "$T/spawn-first.sh" <<'SH'
here=$1; core="$here/../regatta/hooks"; repo=$2; branch=$3
start=0; dry=0; fromq="scope=$4:tide--${branch##*-}"; squeue="confidential:$4"
origin=""; origin_marker="confidential:$4"; stopic="${branch##*-}"; note=""; ssid=""; spawn_why=""; spawn_final=0
spawn_verdict; rc=$?
printf '%s:%s:%s\n' "$rc" "$spawn_final" "$sref"
SH
ST4TIP=$(git -C "$OR" rev-parse refs/remotes/origin/claude/laptop/2026-11-16-st4)
check "$(bash "$T/spawn-first.sh" "$B/.." "$OR" claude/laptop/2026-11-16-st4 "$VH")" "0:0:$ST4TIP" \
  "dispatch first judges the claimed st4 on origin, before its stale local head is moved"

echo "  the capped findings: the run's actual tip, refused puts, an empty retired fleet and migration holds"
# A local head ahead of origin is the tree the run uses. Origin's unreviewed tip cannot fail that reviewed local work.
reset; reg "$VK" '["laptop", "buildbox"]'
branch "$OR" ahead7
git -C "$OR" worktree add -q "$T/wt-ahead7" claude/laptop/2026-11-16-ahead7
mkdir -p "$T/wt-ahead7/docs/handoff"
echo '# ahead7 brief' > "$T/wt-ahead7/docs/handoff/2026-11-16-ahead7.md"
printf '{"origin": "%s", "sha256": "%s", "scan": "clean", "judge": "clean"}\n' "$NM" \
  "$(shasum -a 256 "$T/wt-ahead7/docs/handoff/2026-11-16-ahead7.md" | cut -d' ' -f1)" > "$T/wt-ahead7/docs/handoff/2026-11-16-ahead7.review"
git -C "$T/wt-ahead7" add docs; git -C "$T/wt-ahead7" commit -qm 'seed: ahead7'
A7TIP=$(git -C "$T/wt-ahead7" rev-parse HEAD)
enq laptop "$OR" ahead7
check "$(outget store)$(sget tide--ahead7 host)" "scope=${VH}laptop" "an ahead reviewed head is pinned to its berth"
claim_as laptop
check "$(sget tide--ahead7 state)" "claimed" "the claim judges the ahead local head, which carries its review"
check "$(bash "$T/spawn-first.sh" "$B/.." "$OR" claude/laptop/2026-11-16-ahead7 "$VH")" "0:0:$A7TIP" \
  "dispatch first judges that same ahead head"
# Origin and local diverge: the run may settle to origin. A final refusal there is handed back, never dropped.
git -C "$OR" checkout -q -b remote-ahead7 main
echo remote > "$OR/remote7"; git -C "$OR" add remote7; git -C "$OR" commit -qm remote
git -C "$OR" push -q origin remote-ahead7:claude/laptop/2026-11-16-ahead7
git -C "$OR" checkout -q main
python3 - "$QB" "$OR" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
e = {"repo": q.repo_word(sys.argv[2]), "branch": "claude/laptop/2026-11-16-ahead7", "spawn": True}
why, final = q.claim_refusal(e, "scope=" + q.scope_hex("vault"))
print("diverged", bool(why), final, "handed back" in (why or ""))
PY
has "$T/out" "diverged True False True" "a final verdict on a diverged branch is handed back by the claim"
D7TIP=$(git -C "$OR" rev-parse refs/remotes/origin/claude/laptop/2026-11-16-ahead7)
check "$(bash "$T/spawn-first.sh" "$B/.." "$OR" claude/laptop/2026-11-16-ahead7 "$VH")" "1:0:$D7TIP" \
  "dispatch judges origin on divergence and hands its final refusal back too"
git -C "$OR" update-ref -d refs/heads/claude/laptop/2026-11-16-st4
check "$(bash "$T/spawn-first.sh" "$B/.." "$OR" claude/laptop/2026-11-16-st4 "$VH")" "0:0:$ST4TIP" \
  "with no local head, dispatch judges origin's reviewed tip"

# A fire-time refusal still checks held work, and keeps the refusal's cooldown on the entry.
reset; reg "$VK" '["buildbox"]'; branch "$VR" refused7
git -C "$VR" worktree add -q "$T/wt-refused7" claude/laptop/2026-11-16-refused7
echo local > "$T/wt-refused7/held7"; git -C "$T/wt-refused7" add held7; git -C "$T/wt-refused7" commit -qm held
enq laptop "$VR" refused7 --refused 'no room'
check "$(outget store)$(sget vault--refused7 state)$(lget vault vault--refused7 host refused_by)" "local=vaulttransferringlaptop laptop" \
  "a refused put with held work stays pinned in its local folder, its refused_by kept"

# The fleet register still governs scope demand when the fleet has no queue entries at all.
reset; reg "$VK" '["buildbox"]'; branch "$VR" retired7
enq laptop "$VR" retired7
python3 - "$QB" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
q.retirement_sample = lambda *a: q.now() - q.RETIRE_FLOOR - 1   # a host with a sufficiently old sample
print("retire", q.Fleet(q.home()).do([{"op": "retire", "host": "buildbox", "record": {
    "at": q.now(), "who": "acct-a", "why": "test", "from": "laptop"}}], "test", defer=False))
PY
check "$?" "0" "  the retirement fixture writes its register"
has "$T/out" "retire ['retired']" "  the fleet retirement is recorded with no fleet queue entry"
DISPATCH_HOST=buildbox python3 "$QB" claimable --json "${QC[@]}" > "$T/out" 2>&1
check "$(outget count)" "0" "a retired berth counts no scope demand even with an empty fleet"

# A newer store entry supersedes its old local copy before the migration asks about a live run or held work.
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" live7
enq laptop "$VR" live7
reg "$VK" '["laptop", "buildbox"]'
python3 - "$QB" "$HL/Caches/run-seed/queue-local/vault/vault--live7.json" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
e = json.load(open(sys.argv[2]))
q.store_of("scope=" + q.scope_hex("vault")).do([{"op": "put", "key": e["key"], "entry": dict(
    e, id="store-live7", state="running", running_on="laptop", claimed_by="laptop")}], "test")
q.records = lambda: [dict(e, session="sess-live7")]
q.rec_alive = lambda r: True
print(q.migrate_local("laptop"))
PY
check "$(lget vault vault--live7 state)$(sget vault--live7 id state)" "store-live7 running" \
  "a live store run supersedes the local copy before the live-run hold, leaving one run"

# Same topic, different branch: a live run does not hold this branch's migration.
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" topic7
enq laptop "$VR" topic7
reg "$VK" '["laptop", "buildbox"]'
python3 - "$QB" "$VR" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
q.records = lambda: [{"repo": sys.argv[2], "branch": "claude/buildbox/2026-11-17-topic7", "session": "other-topic7"}]
q.rec_alive = lambda r: True
print(q.migrate_local("laptop"))
PY
check "$(lget vault vault--topic7 state):$(sget vault--topic7 state)" ":queued" \
  "another branch sharing the topic never holds this branch's migration"

# A failed held-work judgement says unknown; it never asserts that origin lacks work.
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" unknown7
enq laptop "$VR" unknown7
reg "$VK" '["buildbox"]'
python3 - "$QB" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
def unread(*a, **kw):
    raise RuntimeError("stand-in: git did not answer")
q.held_here = unread
q.migrate_local("laptop")
PY
DISPATCH_HOST=laptop python3 "$QB" list "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "its worktree here could not be judged: kept here" "a migration hold says its worktree could not be judged"
hasnt "$T/out" "holds work origin lacks" "  an unread worktree proves no work is missing at origin"

# a queue_repo whose origin is relative: resolved against its repo, whatever the caller's cwd
reset
mkdir -p "$T/rel/proj"; git init -q --bare "$T/rel/relkn.git"
git init -q -b main "$T/rel/proj/relkn"; (cd "$T/rel/proj/relkn" && echo x > f && git add f && git commit -qm init && git remote add origin ../../relkn.git)
python3 - "$QB" "$T/rel/proj/relkn" "$T/rel/relkn.git" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
os.chdir("/")
reg = {"repos": {sys.argv[2]: {}}, "scopes": {"rel": {"confidential": True, "repos": [sys.argv[2]], "berths": ["buildbox"], "queue_repo": sys.argv[2]}}}
url, why = q.scope_store_url("rel", reg)
print("url", url == os.path.normpath(sys.argv[3]), why)
PY
has "$T/out" "url True None" "a relative origin is resolved against its repo, never the caller's cwd"

# reef's demand counts no scope store's entry in a pass whose fleet read failed, as the claim takes none
reset; reg "$VK" '["buildbox"]'; branch "$VR" d13
enq laptop "$VR" d13
mv "$T/queue.git" "$T/queue.gone"
DISPATCH_HOST=buildbox python3 "$QB" claimable --json "${QC[@]}" > "$T/out" 2>&1
check "$(outget count)" "0" "claimable under an unread fleet: no scope store's entry counted (the claim takes none then)"
mv "$T/queue.gone" "$T/queue.git"

# a held spawn's hold names its cause (the held work), and goes once its scope has no store
reset; reg "$VK" '["buildbox"]'
spawnbr k2
git -C "$OR" worktree add -q "$T/wt-k2" claude/laptop/2026-11-16-k2 && (cd "$T/wt-k2" && echo p > pf && git add pf && git commit -qm k2)
enq laptop "$OR" k2 --prefer laptop
migrate
DISPATCH_HOST=laptop python3 "$QB" list "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "held here at each sweep: its worktree here holds work origin lacks" "a held spawn's note names the held work, never the berths"
reg "" '["buildbox"]'; migrate
DISPATCH_HOST=laptop python3 "$QB" list "${QC[@]}" > "$T/out" 2>&1
hasnt "$T/out" "held here at each sweep" "  once its scope has no store, the old hold is no word on it"
printf '{"repos": ' > "$T/repos.json"
DISPATCH_HOST=laptop python3 "$QB" list "${QC[@]}" > "$T/out" 2>&1
hasnt "$T/out" "held here at each sweep" "  nor under a torn registry"

echo "  a torn registry hides no scope store from the readers"
reset; reg "$VK"; branch "$VR" t1; enq laptop "$VR" t1
printf '{"repos": ' > "$T/torn.json"
CLAUDE_REPOS_JSON="$T/torn.json" DISPATCH_HOST=laptop python3 "$QB" has --repo "$VR" --branch claude/laptop/2026-11-16-t1 > /dev/null 2>&1
check "$?" "4" "has under a torn registry: unknown (4), never 'no entry'"
CLAUDE_REPOS_JSON="$T/torn.json" DISPATCH_HOST=laptop python3 "$QB" list --json "${QC[@]}" > "$T/out" 2>&1
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["unreadable"], [b["store"] for b in d["bad_stores"]])' "$T/out")" "True ['scope=*']" \
  "  list --json names every scope store unreadable, so queue_holds holds every branch"

echo "  a berth whose fetch of the branch fails hands the entry back; only origin's no is final"
python3 - "$QB" "$VR" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, subprocess, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
e = {"repo": q.repo_word(sys.argv[2]), "branch": "claude/laptop/2026-11-16-nowhere", "state": "claimed", "spawn": True}
print("missing", q.claim_refusal(e, "scope=" + q.scope_hex("vault"))[1])
real = subprocess.run
def down(cmd, *a, **k):
    if "fetch" in cmd:
        return subprocess.CompletedProcess(cmd, 128, "", "fatal: unable to access origin: Could not resolve host")
    return real(cmd, *a, **k)
q.subprocess.run = down
why, final = q.claim_refusal(e, "scope=" + q.scope_hex("vault"))
print("down", final, "handed back" in why)
PY
has "$T/out" "missing True" "a branch origin has not got: final, as a local store's absent branch"
has "$T/out" "down False True" "a fetch that fails otherwise: handed back, never dropped"

echo "  the fleet's own home under another spelling is still the fleet's home"
python3 - "$QB" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
scp = "git" + chr(64) + "github.com:acct-o/q.git"   # built, not written: the publish gate reads that shape as an address
print(q.url_key("https://github.com/acct-o/q.git") == q.url_key(scp) == q.url_key("ssh://git" + chr(64) + "GitHub.com/Acct-O/Q/"))
PY
has "$T/out" "True" "https, scp and ssh spellings of one repo compare equal, its path's case included"

echo "  an offline scope store treats missing cached keys as unknown"
python3 - "$B/queue_holds.py" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("qh", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(m)
H = m.Holds._store_holds
print("empty", H("/x/repo", "claude/a/2026-11-16-b", [{"store": "scope=g", "keys": []}]))
print("named", H("/x/repo", "claude/a/2026-11-16-b", [{"store": "scope=g", "keys": ["repo--b"]}]))
print("torn", H("/x/repo", "claude/a/2026-11-16-b", [{"store": "scope=g", "why": "torn"}]))
print("local-empty", H("/x/repo", "claude/a/2026-11-16-b", [{"store": "local=g", "keys": []}]))
PY
has "$T/out" "empty True" "an offline scope store with an empty last fetch proves no absence"
has "$T/out" "named True" "  one that named the branch holds it"
has "$T/out" "torn True" "  one with no listing at all holds every branch (fails closed)"
has "$T/out" "local-empty True" "  a local store's rule unchanged"

echo "  a spawn's folder (_spawn) moves into its source scope's store, marked a spawn"
reset; reg "" '["laptop", "buildbox"]'
spawnbr s2
enq laptop "$OR" s2; check "$(outget store)" "local=_spawn" "a spawn whose scope has no shared store: this host's _spawn folder, as before"
reg "$VK"
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "moved local=_spawn:tide--s2 into its scope's shared queue" "the putting host's sweep moves it to its source scope's store"
check "$(sget tide--s2 spawn state)" "True queued" "  marked a spawn there"
check "$(lget _spawn tide--s2 state)" "" "  its local file gone"

echo "  a scope whose queue_repo is no repo of its own, or the fleet's home, has no shared store"
reset; branch "$VR" n1
reg "$OR" '["laptop", "buildbox"]'; enq laptop "$VR" n1
check "$(outget store)" "local=vault" "a queue_repo outside the scope: no shared store, the local folder"
DISPATCH_HOST=laptop python3 "$QB" list "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "is not one of its repos" "  said per entry"
python3 - "$QB" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
print(q.scope_store_url("vault", {"repos": {}, "scopes": {"vault": {"confidential": True, "repos": ["a"], "queue_repo": "a"}}})[1])
PY
has "$T/out" "names no berths" "a scope with no berths: no shared store (only berths claim from one)"
reset; branch "$VR" n2; reg "$VK" '["laptop", "buildbox"]'
echo "$T/vaultkn.git" > "$(cfg_own wharf-runs/queue-repo)"
enq laptop "$VR" n2
check "$(outget store)" "local=vault" "a queue_repo whose origin is the fleet's own home: no shared store (a scope's entries never go there)"
check "$(sget vault--n2 state)" "" "  nothing written to that ref"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"

echo "  confirmed follow-up: a local head without a worktree still protects its unpushed work"
reset; reg "$VK" '["laptop", "buildbox"]'; branch "$VR" no-wt10
git -C "$VR" checkout -q claude/laptop/2026-11-16-no-wt10
echo unpushed > "$VR/no-wt10"; git -C "$VR" add no-wt10; git -C "$VR" commit -qm 'unpushed branch with no worktree'
git -C "$VR" checkout -q main
enq laptop "$VR" no-wt10
check "$(outget store):$(sget vault--no-wt10 host)" "scope=$VH:laptop" "a berth's unpushed head without a worktree is pinned to that berth"
reset; reg "$VK" '["buildbox"]'
enq laptop "$VR" no-wt10
check "$(outget store):$(lget vault vault--no-wt10 host)" "local=vault:laptop" "off the berths, that head stays local instead of sharing origin's older tip"
git -C "$VR" push -q origin claude/laptop/2026-11-16-no-wt10
migrate
check "$(lget vault vault--no-wt10 state):$(sget vault--no-wt10 state host)" ":queued " "once pushed, the unchecked head's automatic pin clears and migration proceeds"

echo "  finish-evidence-redo S5: a prepared build's landing moves to the scope's store where it names its evidence"
for named in ', "evidence": "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"' ''; do
  k=ev${#named}; reset; reg "" '["laptop", "buildbox"]'; branch "$VR" $k
  git -C "$VR" worktree add -q "$T/wt-$k" claude/laptop/2026-11-16-$k
  python3 - "$(git -C "$T/wt-$k" rev-parse --absolute-git-dir)/claude" claude/laptop/2026-11-16-$k "$(git -C "$T/wt-$k" rev-parse HEAD)" <<'PY'
import json, os, sys
d, branch, tip = sys.argv[1:]
os.makedirs(d)
rec = {"branch": branch, "tip": tip, "intent_ref": "4" * 40}
json.dump(rec, open(d + "/landing-ready.json", "w"))
json.dump({"branch": branch, "ended": 1, "outcome": "clean", "preparation": rec}, open(d + "/build-review.json", "w"))
PY
  enq laptop "$VR" $k --kind finish --tip "$(git -C "$T/wt-$k" rev-parse HEAD)" --prefer laptop \
    --finish "{\"by\": \"sweep\", \"rule\": \"C\", \"from\": \"laptop\"$named}"
  reg "$VK" '["laptop", "buildbox"]'; migrate
  check "$(lget vault vault--$k state):$(sget vault--$k state)" "$([ -n "$named" ] && echo :queued || echo queued:)" \
    "  $([ -n "$named" ] && echo "its evidence named: moved" || echo "naming none, held for the preparation: kept here")"
done

echo "  confirmed follow-up: a writes-only migration rechecks automatic finish pins"
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" finish-pin10
git -C "$VR" worktree add -q "$T/wt-finish-pin10" claude/laptop/2026-11-16-finish-pin10
echo local > "$T/wt-finish-pin10/work10"; git -C "$T/wt-finish-pin10" add work10; git -C "$T/wt-finish-pin10" commit -qm 'held finish work'
F10TIP=$(git -C "$T/wt-finish-pin10" rev-parse HEAD)
enq laptop "$VR" finish-pin10 --kind finish --tip "$F10TIP" --finish '{"by":"sweep","rule":"C","from":"laptop"}' --prefer laptop
python3 - "$QB" "$VR" > "$T/finish-fixture.out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
b = "claude/laptop/2026-11-16-finish-pin10"
why = q.held_here(sys.argv[2], b)
assert why, "the finish fixture must hold unpushed work"
q.Local("vault").do([{"op": "set", "key": "vault--finish-pin10", "cond": {"state": "queued"},
                      "fields": {"host": "laptop", "pin_kind": "", "pinned_why": why, "prefer": ""}}], "automatic finish pin fixture")
PY
check "$?" "0" "  the finish fixture carries an automatic held-work pin"
check "$(outget store):$(lget vault vault--finish-pin10 host pin_kind)" "local=vault:laptop " "the automatic finish pin is distinct from a typed pin"
reg "$VK" '["buildbox"]'
echo 'laptop:writes' > "$(cfg_own wharf-runs/queue-mode)"
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(lget vault vault--finish-pin10 state host):$(sget vault--finish-pin10 state)" "queued laptop:" "a writes-only sweep retains the automatic pin while work is genuinely held"
git -C "$T/wt-finish-pin10" push -q origin claude/laptop/2026-11-16-finish-pin10
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(lget vault vault--finish-pin10 state):$(sget vault--finish-pin10 state host pin_kind)" ":queued  " "after the push, writes-only migration clears the automatic finish pin and publishes"
# A genuine typed pin survives the same migration, and remains local when this host is off the berths.
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" typed-pin10
F10TIP=$(git -C "$VR" rev-parse claude/laptop/2026-11-16-typed-pin10)
enq laptop "$VR" typed-pin10 --kind finish --tip "$F10TIP" --finish '{"by":"sweep","rule":"C","from":"laptop"}' --pin laptop --why 'physical resource'
reg "$VK" '["buildbox"]'
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(lget vault vault--typed-pin10 state host pin_kind):$(sget vault--typed-pin10 state)" "queued laptop typed:" "a writes-only sweep retains a genuine typed finish pin"
rm -f "$(cfg_own wharf-runs/queue-mode)"

echo "  a peer claim recovers a scoped claim left behind after the retirement commit"
reset; reg "$VK" '["laptop", "buildbox"]'; branch "$VR" retire-peer10
enq laptop "$VR" retire-peer10
python3 - "$QB" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
old = q.now() - q.RETIRE_FLOOR - 60
q.store_of("scope=" + q.scope_hex("vault")).do([{"op": "set", "key": "vault--retire-peer10", "cond": {"state": "queued"},
    "fields": {"state": "claimed", "claimed_by": "buildbox", "running_on": "buildbox", "claimed_at": old, "seen_at": old, "job": "old-job"}}], "old scoped claim")
q.retirement_sample = lambda *a: old
# Only the fleet commit: a crash here leaves scoped cleanup for a peer's claim or sweep.
assert q.Fleet(q.home()).do([{"op": "retire", "host": "buildbox", "record": {
    "at": q.now(), "who": "acct-a", "why": "test host reclaimed", "from": "laptop"}}], "retirement interrupted after commit", defer=False) == ["retired"]
PY
check "$?" "0" "  the fleet retirement committed before scoped cleanup"
check "$(sget vault--retire-peer10 state claimed_by)" "claimed buildbox" "  the old scoped claim is still present before the peer's pass"
claim_as laptop
check "$(sget vault--retire-peer10 state claimed_by)" "claimed laptop" "  the peer's claim reconciles retirement and takes the freed scoped entry"

reset; reg "$VK" '["laptop", "buildbox"]'
echo "  confirmed review fixes: reserved transfers, retirement, held work, writes-only replay and offline routing"
python3 - "$QB" "$VR" "$OR" > "$T/review-fixes.out" 2>&1 <<'PY'
import contextlib, importlib.machinery, importlib.util, io, json, threading, unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
import sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
vr, opened = sys.argv[2:4]
ldh = importlib.machinery.SourceFileLoader("qh", str(q.HERE / "queue_holds.py"))
qh = importlib.util.module_from_spec(importlib.util.spec_from_loader(ldh.name, ldh)); ldh.exec_module(qh)

class PowerLoss(BaseException):
    pass

class ConfirmedFixes(unittest.TestCase):
    def setUp(self):
        self.loc = q.Local("vault")
        self.st = q.store_of("scope=" + q.scope_hex("vault"))
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(q, "held_here", return_value=None))
        self.stack.enter_context(patch.object(q, "records", return_value=[]))
        self.stack.enter_context(patch.object(q, "local_stores", return_value=[self.loc]))
        self.stack.enter_context(patch.object(q, "scope_stores", return_value={"vault": (self.st, None)}))
        topic = "review9-" + self._testMethodName
        self.key = "vault--" + topic
        self.e = {"id": topic, "key": self.key, "repo": q.repo_word(vr), "branch": "claude/laptop/2026-11-16-" + topic,
                  "state": "queued", "priority": "normal", "put_at": q.now(), "queued_at": q.now(), "args": [], "env": {}}

    def local_put(self):
        self.assertEqual(self.loc.do([{"op": "put", "key": self.key, "entry": self.e}], "test"), ["queued"])

    def claim(self, host):
        return {"op": "claim", "key": self.key, "host": host, "at": q.now(), "cond": {"id": self.e["id"]}}

    def test_transfer_blocks_both_interleaved_local_claims(self):
        self.local_put()
        real, answers, workers = self.st.do, [], []
        def publish(ops, *a, **kw):
            self.assertEqual(self.loc.entries()[self.key]["state"], q.TRANSFERRING)
            self.assertEqual(self.loc.do([self.claim("laptop")], "interleaved claim"), ["taken"])
            finished = threading.Event()
            def claim_on_another_local_reader():
                answers.extend(q.Local("vault").do([self.claim("laptop")], "concurrent claim"))
                finished.set()
            worker = threading.Thread(target=claim_on_another_local_reader)
            workers.append(worker); worker.start()
            self.assertFalse(finished.wait(0.1), "the local lock covers publication too")
            got = real(ops, *a, **kw)
            self.assertEqual(real([self.claim("buildbox")], "peer claims"), ["claimed"])
            return got
        with patch.object(self.st, "do", side_effect=publish):
            q.migrate_local("laptop")
        for worker in workers:
            worker.join(3)
            self.assertFalse(worker.is_alive())
        self.assertEqual(answers, ["gone"])
        self.assertNotIn(self.key, self.loc.entries())
        self.assertEqual(self.st.entries()[self.key]["claimed_by"], "buildbox")

    def test_local_claim_wins_before_reservation(self):
        self.local_put()
        read = self.loc.entries
        def snapshot():
            rows = read()
            self.assertEqual(self.loc.do([self.claim("laptop")], "claim before reserve"), ["claimed"])
            return rows
        with patch.object(self.loc, "entries", side_effect=snapshot):
            q.migrate_local("laptop")
        self.assertEqual(read()[self.key]["state"], "claimed")
        self.assertNotIn(self.key, self.st.entries())
        self.loc.do([{"op": "remove", "key": self.key, "cond": {"id": self.e["id"]}}], "fixture cleanup")

    def test_transfer_recovers_before_publication(self):
        self.local_put()
        with patch.object(self.st, "do", side_effect=PowerLoss):
            with self.assertRaises(PowerLoss):
                q.migrate_local("laptop")
        self.assertEqual(self.loc.entries()[self.key]["state"], q.TRANSFERRING)
        self.assertEqual(self.loc.do([self.claim("laptop")], "claim after crash"), ["taken"])
        self.assertTrue(self.loc.do([{"op": "put", "key": self.key, "entry": dict(self.e, id="replacement")}], "new put")[0].startswith("busy"))
        with patch.object(self.loc, "sync", side_effect=OSError("disk did not sync")), patch.object(self.st, "do") as publish:
            q.migrate_local("laptop")
            publish.assert_not_called()
        self.assertEqual(self.loc.entries()[self.key]["state"], q.TRANSFERRING)
        q.migrate_local("laptop")
        self.assertNotIn(self.key, self.loc.entries())
        self.assertEqual(self.st.entries()[self.key]["id"], self.e["id"])

    def redriven(self, topic, n=3):
        """A queued job of the local store whose machine tries (N) and asks are spent, an ask of it not yet confirmed."""
        self.key, tip = "vault--" + topic, "a" * 40
        held = {"send": {"rid": "c" * 32, "tip": tip, "at": 9, "host": "laptop", "park": {"id": topic, "job": "d" * 32, "lease": 2, "gen": 1,
                                                                                         "at": 5, "code": "other", "tip": tip}}}
        row = {tip + " other": {"n": n, "waits": 1, "at": 9}}
        self.e = dict(self.e, id=topic, key=self.key, branch="claude/laptop/2026-11-16-" + topic, job_id="d" * 32, step=1, step_since=0,
                      history=[], lease_n=2, park_gen=1, tip=tip, redrive={"tries": row, "relays": dict(row), "held": held})
        return tip

    def redrive(self, store, act, **kw):
        rd, ns = q.redrive_lib(), SimpleNamespace(**vars(q))
        return rd.commit(ns, store, rd.operation(ns, store, self.key, store.entries()[self.key], act, **kw))

    def test_no_copy_of_a_moved_job_grants_a_fourth_try(self):
        for cut in ("none", "before", "after"):
            with self.subTest(cut=cut):
                tip = self.redriven("redrive9-" + cut)
                self.local_put()
                real, was = self.st.do, self.loc.entries()[self.key]["redrive"]
                def publish(ops, *a, **kw):
                    self.assertEqual(self.redrive(self.loc, "close", rid="c" * 32, result="failed"), "busy transferring to its scope's queue")
                    if cut != "before":
                        got = real(ops, *a, **kw)
                    if cut != "none":
                        raise PowerLoss
                    return got
                with patch.object(self.st, "do", side_effect=publish):
                    with contextlib.suppress(PowerLoss):
                        q.migrate_local("laptop")
                if cut != "none":
                    self.assertEqual(self.loc.entries()[self.key]["state"], q.TRANSFERRING)
                    self.assertEqual(self.redrive(self.loc, "wake", tip=tip), "busy transferring to its scope's queue")
                    q.migrate_local("laptop")
                self.assertNotIn(self.key, self.loc.entries())
                self.assertEqual(self.st.entries()[self.key]["redrive"], was, "each count, its delay and the open ask, unchanged")
                park = {"code": "other", "why": "HTTP 503 from the routing service", "at": 5, "tip": tip, "by": "buildbox"}
                self.st.do([{"op": "set", "key": self.key, "fields": {"state": "parked", "park": park}}], "parked again at that tip")
                self.assertEqual(self.redrive(self.st, "wake", tip=tip), "refused: its 3 tries are spent")
                self.assertEqual(self.redrive(self.st, "send"), "refused: its 3 tries are spent")
                self.assertEqual(self.redrive(self.st, "close", rid="c" * 32, result="failed"), "closed", "the ask's end finds it here")

    def test_a_local_fallback_takes_the_spend_along_and_brings_it_back(self):
        tip = self.redriven("redrive9-fallback", n=2)
        spend = self.e["redrive"]
        self.assertEqual(self.st.do([{"op": "put", "key": self.key, "entry": self.e}], "the shared job"), ["queued"])
        put = {"op": "put", "key": self.key, "person": True,
               "entry": {**{f: self.e[f] for f in ("key", "repo", "branch", "tip")}, "id": "fallback", "state": "queued", "from": "laptop",
                         "put_at": q.now(), "queued_at": q.now(), "args": [], "env": {}}}
        # a home that answers the write and no fetch after it: the put is made, and says so
        with patch.object(self.st, "entries", side_effect=q.Unreachable("down")):
            self.assertEqual(q.local_fallback_put(self.loc, self.st, put, drop_unread=True), "queued")
        local = self.loc.entries()[self.key]
        self.assertEqual((local["redrive"], local["park_gen"]), (spend, 1))
        spent = dict(spend, tries={tip + " other": {"n": 3, "waits": 1, "at": 30}}, held={})
        self.loc.do([{"op": "set", "key": self.key, "fields": {"redrive": spent, "park_gen": 4}}], "spent here, its ask closed")
        # a second put here re-keys the store's copy, whose spend is the older one: the local one stands, over a power cut too
        again, real = dict(put, entry=dict(put["entry"], id="again")), self.loc.do
        def cut(ops, why, *a, **kw):
            if why.startswith("activate"):
                raise PowerLoss
            return real(ops, why, *a, **kw)
        with patch.object(self.loc, "do", side_effect=cut), self.assertRaises(PowerLoss):
            q.local_fallback_put(self.loc, self.st, again)
        self.assertEqual(q.local_fallback_put(self.loc, self.st, again), "queued")
        self.assertEqual(self.loc.entries()[self.key]["redrive"], spent)
        q.migrate_local("laptop")
        self.assertNotIn(self.key, self.loc.entries())
        got = self.st.entries()[self.key]
        self.assertEqual((got["id"], got["redrive"], got["park_gen"]), ("again", spent, 4))

    def test_a_cut_after_a_plain_reserve_keeps_the_stores_newer_spend(self):
        tip = self.redriven("redrive9-reserve", n=1)
        self.st.do([{"op": "put", "key": self.key, "entry": self.e}], "the shared job")
        put = lambda i: {"op": "put", "key": self.key, "person": True, "entry": {**{f: self.e[f] for f in ("key", "repo", "branch", "tip")}, "id": i,
                         "state": "queued", "from": "laptop", "put_at": q.now(), "queued_at": q.now(), "args": [], "env": {}}}
        self.assertEqual(q.local_fallback_put(self.loc, self.st, put("first")), "queued")
        # the shared copy left that fallback meanwhile (its host was retired), and spent more
        newer = dict(self.st.entries()[self.key], id="elsewhere", state="queued", lease_n=6, park_gen=4,
                     redrive={"tries": {tip + " other": {"n": 2, "waits": 1, "at": 40}}, "held": {}})
        for f in ("local_owner", "fallback_store", "fallback_url", "fallback_local", "fallback_pending"):
            newer.pop(f, None)
        base = self.st.fetch()
        entries = self.st.read(base)
        entries[self.key] = newer
        self.assertEqual(self.st.push(self.st.write(entries, "moved on"), base)[0], "ok")
        real = self.loc.do
        def cut(ops, why, *a, **kw):
            if why.startswith("activate"):
                raise PowerLoss
            return real(ops, why, *a, **kw)
        with patch.object(self.loc, "do", side_effect=cut), self.assertRaises(PowerLoss):
            q.local_fallback_put(self.loc, self.st, put("second"))
        q.migrate_local("laptop")
        got = self.st.entries()[self.key]
        self.assertEqual((got["id"], got["redrive"]["tries"][tip + " other"]["n"], got["park_gen"]), ("second", 2, 4))

    def test_a_start_a_later_run_settled_stays_settled_over_an_older_copy(self):
        tip = "a" * 40
        start = {"start": {"rid": "b" * 32, "tip": tip, "at": 9, "host": "laptop", "park": {"id": "x", "job": "d" * 32, "lease": 2, "gen": 1,
                                                                                         "at": 5, "code": "G1", "tip": tip}}}
        for n, theirs in enumerate((None, {"tries": {tip + " G4": {"n": 1, "waits": 0, "at": 3}}}, {"held": start})):
            with self.subTest(older=theirs):
                self.redriven("redrive9-settled%d" % n, n=1)
                self.e.update(lease_n=3, history=[{"i": 0, "n": 3, "host": "laptop", "cls": "host", "code": "disk"}],
                              redrive=dict(self.e["redrive"], held=start))
                older = dict(self.e, id="older", put_at=1, history=[], lease_n=2)
                older.pop("redrive")
                self.assertEqual(self.st.do([{"op": "put", "key": self.key, "entry": dict(older, **({"redrive": theirs} if theirs else {}))}],
                                            "an older put"), ["queued"])
                self.local_put()
                q.migrate_local("laptop")
                got = self.st.entries()[self.key]
                self.assertEqual((got["id"], got["redrive"]["held"], got["redrive"]["tries"][tip + " other"]["n"]), (self.e["id"], {}, 1))

    def test_another_branchs_fallback_gives_a_new_job_nothing(self):
        self.redriven("redrive9-branch")
        self.st.do([{"op": "put", "key": self.key, "entry": self.e}], "the shared job")
        put = lambda i, branch: {"op": "put", "key": self.key, "person": True, "entry": dict({f: self.e[f] for f in (
            "key", "repo", "tip", "state", "put_at", "queued_at", "args", "env")}, id=i, branch=branch, job_id=i * 32, step=1, step_since=0,
            history=[], lease_n=0, **{"from": "laptop"})}
        self.assertEqual(q.local_fallback_put(self.loc, self.st, put("e", self.e["branch"])), "queued")
        # its run's end while the home does not answer: a tombstone here, the shared reservation standing
        p = self.loc.dir / (self.key + ".json")
        p.write_text(json.dumps(dict(json.loads(p.read_text()), state="ended", outcome="failed", kind="finish", ended_at=9)))
        self.assertTrue(q.ledger_tomb(self.loc.entries()[self.key]))
        self.assertEqual(q.local_fallback_put(self.loc, self.st, put("f", self.e["branch"].replace("laptop", "buildbox"))), "queued")
        for store in (self.loc, self.st):
            self.assertFalse({"redrive", "park_gen"} & set(store.entries()[self.key]), store.name)

    def test_a_done_fallbacks_spend_is_no_new_jobs(self):
        self.redriven("redrive9-done")
        self.e["redrive"]["held"] = {}
        self.st.do([{"op": "put", "key": self.key, "entry": self.e}], "the shared job")
        new = lambda i: {"op": "put", "key": self.key, "person": True, "entry": dict({f: self.e[f] for f in (
            "key", "repo", "branch", "tip", "state", "put_at", "queued_at", "args", "env")}, id=i, job_id=i * 32, step=1, step_since=0,
            history=[], lease_n=0, **{"from": "laptop"})}
        self.assertEqual(q.local_fallback_put(self.loc, self.st, new("e")), "queued")
        local = self.loc.entries()[self.key]
        self.assertEqual((local["redrive"], local["lease_n"]), (self.e["redrive"], 2), "with its lease number, which settles a start")
        self.loc.do([{"op": "set", "key": self.key, "fields": {"state": "done", "proof": {"road": "cancelled"}}}], "cancelled")
        self.assertEqual(q.local_fallback_put(self.loc, self.st, new("f")), "queued")
        for store in (self.loc, self.st):
            self.assertFalse({"redrive", "park_gen"} & set(store.entries()[self.key]), store.name)

    def test_a_spend_nobody_read_back_stops_the_redrives_alone(self):
        got = q.fallback_spend(SimpleNamespace(view=lambda: ({}, "down"), name="scope=x"), "k", {"id": "a"}, {"park_gen": 1})
        self.assertEqual((sorted(got), got["redrive"]["tries"]), (["park_gen", "redrive"], None))
        with self.assertRaises(ValueError):
            q.redrive_lib().spent(got, "tries", "other", "a" * 40)

    def test_a_spend_nobody_read_back_is_read_as_the_fallback_goes_home(self):
        for second in (False, True):   # a second put here re-keys the store's copy, which keeps its own record then too
            with self.subTest(second=second):
                tip = self.redriven("redrive9-home%d" % second, n=2)
                spend = self.e["redrive"]
                self.st.do([{"op": "put", "key": self.key, "entry": self.e}], "the shared job")
                put = lambda i: {"op": "put", "key": self.key, "person": True, "entry": {**{f: self.e[f] for f in ("key", "repo", "branch", "tip")},
                                 "id": i, "state": "queued", "from": "laptop", "put_at": q.now(), "queued_at": q.now(), "args": [], "env": {}}}
                said, real = [], q.event
                with patch.object(self.st, "view", side_effect=q.Torn("cut")), patch.object(q, "event", lambda kind, **kw: (said.append(kind), real(kind, **kw))):
                    self.assertEqual(q.local_fallback_put(self.loc, self.st, put("one")), "queued")
                    if second:
                        self.assertEqual(q.local_fallback_put(self.loc, self.st, put("two")), "queued")
                self.assertIn("scope-spend-unread", said)
                with self.assertRaises(ValueError):
                    q.redrive_lib().spent(self.loc.entries()[self.key], "tries", "other", tip)
                self.assertEqual(self.st.entries()[self.key]["redrive"], spend)
                q.migrate_local("laptop")
                self.assertNotIn(self.key, self.loc.entries())
                got = self.st.entries()[self.key]
                self.assertEqual((got["id"], got["state"], got["redrive"], got["park_gen"]), ("two" if second else "one", "queued", spend, 1))
        rd, tip = q.redrive_lib(), "a" * 40
        row = lambda n: {"tries": {tip + " other": {"n": n, "waits": 0, "at": n}}, "relays": {}, "held": {}}
        got = {"redrive": {"tries": None, "unread": [row(2)]}, "park_gen": 1}
        rd.reread(got, {"redrive": row(1), "park_gen": 3})
        self.assertEqual((got["redrive"], got["park_gen"]), (row(2), 3), "what the fallback spent itself counts too")
        for mine, theirs in ((row("x"), row(1)), (row(1), {"tries": None, "unread": []})):
            got = {"redrive": {"tries": None, "unread": [mine]}}
            rd.reread(got, {"redrive": theirs})
            self.assertIn("unread", got["redrive"], "one that still does not read opens no budget")

    def test_a_put_over_an_older_shared_copy_keeps_the_higher_counts(self):
        tip = self.redriven("redrive9-over", n=1)
        shared = dict(self.e, id="older", put_at=1, redrive={"tries": {tip + " other": {"n": 2, "waits": 0, "at": 20}, tip + " no-brief": {"n": 1, "waits": 0, "at": 3}}})
        rd, new = q.redrive_lib(), dict(self.e)
        self.assertEqual(self.st.do([{"op": "put", "key": self.key, "entry": shared}], "an older put"), ["queued"])
        self.local_put()
        q.migrate_local("laptop")
        got = self.st.entries()[self.key]["redrive"]
        self.assertNotIn("closed", got)
        self.assertEqual(got["tries"], {tip + " other": {"n": 2, "waits": 1, "at": 20}, tip + " no-brief": {"n": 1, "waits": 0, "at": 3}})
        self.assertEqual((got["relays"], got["held"]), (self.e["redrive"]["relays"], self.e["redrive"]["held"]))
        start = lambda rid, lease: {"start": {"rid": rid, "at": lease, "park": {"lease": lease}}}
        for shut, other in ((["mine"], []), ([], ["mine"])):
            got = {"redrive": {"held": start("mine", 7), "closed": shut}}
            rd.carry(got, {"redrive": {"held": start("mine", 7) if shut else {}, "closed": other, "more": 1}})
            self.assertEqual((got["redrive"]["held"], got["redrive"]["closed"]), ({}, ["mine"]), "one closed in either copy stays closed")
        for mine, theirs in ((7, 3), (3, 7)):
            got = {"redrive": {"held": start("mine", mine)}, "park_gen": mine}
            rd.carry(got, {"redrive": {"held": start("theirs", theirs)}, "park_gen": theirs})
            self.assertEqual((got["redrive"]["held"]["start"]["park"]["lease"], got["park_gen"]), (7, 7), "the later reservation stays")
        rd.carry(new, dict(shared, redrive={"tries": {tip + " other": {"n": 1}}}))
        with self.assertRaises(ValueError):
            rd.spent(new, "tries", "other", tip)
        flat = len(json.dumps(new))
        for _ in range(3):
            rd.carry(new, dict(new, redrive=dict(new["redrive"], more=1)))
        self.assertLess(len(json.dumps(new)), flat + 60, "a record merged again does not grow")
        rd.carry(new, shared)
        with self.assertRaises(ValueError):
            rd.spent(new, "tries", "other", tip)   # nor does a later copy that reads forget it

    def test_transfer_recovers_after_peer_consumed_it_and_receipt_is_old(self):
        self.local_put()
        real = self.st.do
        def consumed(ops, *a, **kw):
            real(ops, *a, **kw)
            self.assertEqual(real([self.claim("buildbox")], "peer claims"), ["claimed"])
            real([{"op": "remove", "key": self.key, "cond": {"id": self.e["id"]}}], "peer finished")
            raise PowerLoss
        with patch.object(self.st, "do", side_effect=consumed):
            with self.assertRaises(PowerLoss):
                q.migrate_local("laptop")
        base = self.st.fetch(); entries = self.st.read(base)
        for row in self.st.removals:
            if row.get("migration") == self.e["id"]:
                row["at"] = 1
        self.st.removals = q.removal_log(self.st.removals, [], "trim aged departures", self.st.name)
        self.assertTrue(any(r.get("migration") == self.e["id"] for r in self.st.removals))
        self.assertEqual(self.st.push(self.st.write(entries, "aged receipt"), base)[0], "ok")
        # A direct replay is idempotent even after the shared entry left; recovery then removes the local reservation.
        self.assertEqual(real([{"op": "put", "key": self.key, "entry": self.e, "migration": self.e["id"], "absent": True}], "replay"), ["queued"])
        self.assertNotIn(self.key, self.st.entries())
        q.migrate_local("laptop")
        self.assertNotIn(self.key, self.loc.entries())
        self.assertNotIn(self.key, self.st.entries())

    def test_scoped_start_requires_current_fleet_retirement_word(self):
        self.st.do([{"op": "put", "key": self.key, "entry": self.e}, self.claim("laptop")], "claim for start")
        a = SimpleNamespace(qid=self.st.name + ":" + self.key, label="", json=False)
        retired = {}
        def mine():
            with contextlib.redirect_stdout(io.StringIO()):
                return q.cmd_mine(a, None)
        with patch.object(q, "split_qid", return_value=(self.st, self.key)), patch.object(q, "flush", return_value=[]), \
             patch.object(q.Hosts, "start_permission", side_effect=lambda *a: ("retired", "retired") if retired else ("pushed", "")) as read:
            self.assertEqual(mine(), 0)
            self.assertGreater(read.call_count, 0)
            retired["laptop"] = {"retired": True}
            self.assertEqual(mine(), 3)
        with patch.object(q, "split_qid", return_value=(self.st, self.key)), patch.object(q, "flush", return_value=[]), \
             patch.object(q.Hosts, "start_permission", side_effect=q.Unreachable("fleet offline")) as sp:
            self.assertEqual(mine(), 4)
            self.assertEqual(sp.call_count, 2)   # asked once more from a fresh read, then unanswered (queue-claim-dead)
        # an unpublished start permission on the first ask, taken on the second: the start goes on (queue-claim-dead)
        with patch.object(q, "split_qid", return_value=(self.st, self.key)), patch.object(q, "flush", return_value=[]), \
             patch.object(q.Hosts, "start_permission", side_effect=[q.Unreachable("start permission was not published: "
                                                                                 "! [rejected] (stale info)"), ("pushed", "")]) as sp:
            self.assertEqual(mine(), 0)
            self.assertEqual(sp.call_count, 2)
        retired.clear(); real = self.st.do
        def retire_during_permission(*a, **kw):
            result = real(*a, **kw); retired["laptop"] = {"retired": True}; return result
        with patch.object(q, "split_qid", return_value=(self.st, self.key)), patch.object(q, "flush", return_value=[]), \
             patch.object(self.st, "do", side_effect=retire_during_permission), patch.object(q.Hosts, "start_permission", side_effect=lambda *a: ("retired", "retired") if retired else ("pushed", "")):
            self.assertEqual(mine(), 3)

    def test_scoped_put_inspects_held_work_even_when_this_berth_lacks_a_need(self):
        with patch.object(q, "features", return_value={"laptop": set(), "buildbox": {"codex"}}), \
             patch.object(q, "held_here", return_value="commits origin lacks") as held:
            with contextlib.redirect_stdout(io.StringIO()):
                rc = q.main(["enqueue", "--repo", vr, "--branch", self.e["branch"], "--needs", "codex"])
            self.assertEqual(rc, 0)
            held.assert_called_once()
        self.assertEqual(self.loc.entries()[self.key]["host"], "laptop")
        self.assertEqual(self.st.entries()[self.key]["state"], q.TRANSFERRING)
        self.loc.do([{"op": "remove", "key": self.key, "cond": {}}], "fixture cleanup")

    def test_unread_held_work_keeps_a_scoped_put_local(self):
        with patch.object(q, "held_here", side_effect=RuntimeError("git unavailable")):
            with contextlib.redirect_stdout(io.StringIO()):
                rc = q.main(["enqueue", "--repo", vr, "--branch", self.e["branch"]])
            self.assertEqual(rc, 0)
        self.assertIn("could not be judged", self.loc.entries()[self.key]["pinned_why"])
        self.assertEqual(self.st.entries()[self.key]["state"], q.TRANSFERRING)
        self.loc.do([{"op": "remove", "key": self.key, "cond": {}}], "fixture cleanup")

    def test_local_fallback_preserves_a_shared_running_or_claimed_owner(self):
        for state in ("running", "claimed", "queued"):
            with self.subTest(state=state):
                peer = dict(self.e, id="peer-" + state, state=state, running_on="buildbox", claimed_by="buildbox")
                self.st.do([{"op": "put", "key": self.key, "entry": peer}], "peer fixture")
                with patch.object(q, "held_here", side_effect=RuntimeError("git unavailable")), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(q.main(["enqueue", "--repo", vr, "--branch", self.e["branch"]]), 3)
                self.assertNotIn(self.key, self.loc.entries())
                self.assertEqual(self.st.entries()[self.key]["id"], peer["id"])
                self.st.do([{"op": "remove", "key": self.key, "cond": {}}], "cleanup peer fixture")

    def test_local_fallback_reserves_shared_ownership_and_releases_on_end(self):
        with patch.object(q, "held_here", side_effect=RuntimeError("git unavailable")), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(q.main(["enqueue", "--repo", vr, "--branch", self.e["branch"]]), 0)
        local = self.loc.entries()[self.key]
        self.assertEqual(self.loc.do([dict(self.claim("laptop"), cond={"id": local["id"]})], "claim local"), ["claimed"])
        self.assertEqual(self.st.do([dict(self.claim("buildbox"), cond={"id": local["id"]})], "peer cannot claim reservation"), ["taken"])
        self.assertTrue(self.st.do([{"op": "put", "key": self.key, "entry": self.e}], "peer cannot replace reservation")[0].startswith("busy"))
        self.loc.do([{"op": "remove", "key": self.key, "cond": {"id": local["id"]}}], "local run ended")
        self.assertNotIn(self.key, self.st.entries())

    def test_local_fallback_loses_to_a_racing_shared_claim(self):
        self.st.do([{"op": "put", "key": self.key, "entry": self.e}], "queued peer fixture")
        real, once = self.st.push, []
        def peer_claims_before_reservation(*a, **kw):
            if not once:
                once.append(True)
                peer = q.Scope(self.st.scope, self.st.url)
                self.assertEqual(peer.do([self.claim("buildbox")], "peer claims first"), ["claimed"])
            return real(*a, **kw)
        with patch.object(q, "route", return_value=(self.st, False)), patch.object(self.st, "push", side_effect=peer_claims_before_reservation), \
             patch.object(q, "held_here", side_effect=RuntimeError("git unavailable")), contextlib.redirect_stdout(io.StringIO()), patch.object(q.time, "sleep"):
            self.assertEqual(q.main(["enqueue", "--repo", vr, "--branch", self.e["branch"]]), 3)
        self.assertNotIn(self.key, self.loc.entries())
        self.assertEqual(self.st.entries()[self.key]["claimed_by"], "buildbox")

    def test_local_end_recovers_an_interrupted_shared_release(self):
        put = {"op": "put", "key": self.key, "entry": dict(self.e, **{"from": "laptop"})}
        q.local_fallback_put(self.loc, self.st, put)
        with patch.object(q, "release_local_fallback", side_effect=PowerLoss):
            with self.assertRaises(PowerLoss):
                self.loc.do([{"op": "remove", "key": self.key, "cond": {"id": self.e["id"]}}], "end before release")
        self.assertNotIn(self.key, self.loc.entries())
        self.assertEqual(self.st.entries()[self.key]["state"], q.TRANSFERRING)
        q.migrate_local("laptop")
        self.assertNotIn(self.key, self.st.entries())

    def test_local_release_waits_for_durable_local_departure(self):
        put = {"op": "put", "key": self.key, "entry": dict(self.e, **{"from": "laptop"})}
        q.local_fallback_put(self.loc, self.st, put)
        with patch.object(self.loc, "sync_directory", side_effect=OSError("disk did not sync")), \
             patch.object(q, "release_local_fallback") as release:
            with self.assertRaises(OSError):
                self.loc.do([{"op": "remove", "key": self.key, "cond": {"id": self.e["id"]}}], "end awaiting sync")
            release.assert_not_called()
        self.assertEqual(self.st.entries()[self.key]["state"], q.TRANSFERRING)
        q.migrate_local("laptop")
        self.assertNotIn(self.key, self.st.entries())

    def test_local_finish_end_retries_an_unread_reservation_release(self):
        put = {"op": "put", "key": self.key, "entry": dict(self.e, kind=q.FINISH, **{"from": "laptop"})}
        q.local_fallback_put(self.loc, self.st, put)
        with patch.object(q, "release_local_fallback"):
            self.loc.do([{"op": "set", "key": self.key, "fields": {"state": "ended"}, "cond": {"id": self.e["id"]}}], "local finish ended")
        self.assertEqual(self.st.entries()[self.key]["state"], q.TRANSFERRING)
        q.migrate_local("laptop")
        self.assertNotIn(self.key, self.st.entries())
        self.assertEqual(self.loc.entries()[self.key]["state"], "ended")

    def test_local_fallback_offline_is_unclaimable_and_recovers(self):
        with patch.object(q, "store_of", return_value=self.st), patch.object(q, "route", return_value=(self.st, False)), \
             patch.object(self.st, "do", side_effect=q.Unreachable("scope offline")), \
             patch.object(q, "held_here", side_effect=RuntimeError("git unavailable")), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(q.main(["enqueue", "--repo", vr, "--branch", self.e["branch"]]), 4)
        # the finish review's item 11: exit 4 says "not scheduled", so the staged intent goes with it — no offline
        # ownership, and no later sweep activates a put its caller was told was refused
        self.assertNotIn(self.key, self.loc.entries())
        q.migrate_local("laptop")
        self.assertNotIn(self.key, self.loc.entries())
        self.assertNotIn(self.key, self.st.entries())

    def test_local_fallback_recovers_after_shared_reservation_before_activation(self):
        put = {"op": "put", "key": self.key, "entry": dict(self.e, **{"from": "laptop"})}
        real = self.loc.do
        def crash_on_activation(ops, *a, **kw):
            if ops[0].get("fields", {}).get("state") == "queued":
                raise PowerLoss
            return real(ops, *a, **kw)
        with patch.object(self.loc, "do", side_effect=crash_on_activation):
            with self.assertRaises(PowerLoss):
                q.local_fallback_put(self.loc, self.st, put)
        self.assertEqual(self.loc.do([self.claim("laptop")], "local after crash"), ["taken"])
        self.assertEqual(self.st.do([self.claim("buildbox")], "peer after crash"), ["taken"])
        q.migrate_local("laptop")
        self.assertNotIn(self.key, self.loc.entries())
        self.assertEqual(self.st.entries()[self.key]["state"], "queued")

    def test_unpinned_local_finish_is_safe_before_any_migration(self):
        self.e.update(kind=q.FINISH, tip="1" * 40, finish={"by": "sweep", "rule": "A", "from": "laptop"})
        self.local_put()
        for held, at, possession in (("uncommitted work", "1" * 40, True), (None, "2" * 40, False), (None, None, False)):
            with self.subTest(held=held, at=at), patch.object(q, "held_here", return_value=held) as check_held, \
                 patch.object(q, "origin_tip", return_value=at), patch.object(q, "origin_holds", return_value=possession):
                q.migrate_local("laptop")
                check_held.assert_called()
                self.assertEqual(self.loc.entries()[self.key]["state"], "queued")
                self.assertNotIn(self.key, self.st.entries())
        with patch.object(q, "held_here", side_effect=OSError("unread worktree")):
            q.migrate_local("laptop")
            self.assertIn(self.key, self.loc.entries())
        with patch.object(q, "origin_tip", return_value="1" * 40), patch.object(q, "origin_holds", return_value=True) as possession:
            q.migrate_local("laptop")
            possession.assert_called_once()
        self.assertNotIn(self.key, self.loc.entries())
        self.assertEqual(self.st.entries()[self.key]["state"], "queued")

    def test_writes_only_sweep_replays_all_shared_stores_and_migrates_without_claims(self):
        fleet, calls = q.Fleet(q.home()), []
        with patch.object(q, "claims_here", return_value=False), patch.object(q, "retirement_view", return_value={}), \
             patch.object(q, "stores", return_value=[fleet, self.st, self.loc]), \
             patch.object(q, "flush", side_effect=lambda s, **kw: calls.append(s.name) or []), \
             patch.object(q, "migrate_local", side_effect=lambda h: calls.append("migrate") or []), \
             patch.object(q, "sample_soon"), patch.object(q, "_claim", side_effect=AssertionError("must not claim")):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(q._sweep(None, SimpleNamespace()), 0)
        self.assertEqual(calls, ["fleet", self.st.name, "migrate"])

    def test_offline_missing_keys_are_unknown_for_own_scope_and_spawns(self):
        for keys in ([], ["vault--an-older-key"]):
            h = qh.Holds()
            h.read = lambda: ([], [{"store": self.st.name, "keys": keys}], "scope offline")
            self.assertIsNotNone(h.why(vr, self.e["branch"]))
            self.assertIsNotNone(h.why(opened, self.e["branch"]))
        reg, _ = q.common.read_registry()
        reg["scopes"]["other"] = {"confidential": True, "repos": [opened], "berths": ["buildbox"]}
        with patch.object(qh, "_common", return_value=q.common), patch.object(q.common, "read_registry", return_value=(reg, False)):
            h = qh.Holds(); h.read = lambda: ([], [{"store": "scope=" + q.scope_hex("other"), "keys": []}], "other offline")
            self.assertIsNone(h.why(vr, self.e["branch"]), "routing forbids this confidential repo in the other scope")
        with patch.object(qh, "_common", return_value=None):
            self.assertTrue(qh.Holds._store_holds(vr, self.e["branch"], [{"store": self.st.name, "keys": []}]))

    def retired_entry(self, **extra):
        self.gone = "gone-" + self._testMethodName
        old = q.now() - q.RETIRE_FLOOR - 60
        e = dict(self.e, state="claimed", claimed_by=self.gone, running_on=self.gone, claimed_at=old,
                 seen_at=old, job="old-job", session="")
        e.update(extra)
        self.st.do([{"op": "put", "key": self.key, "entry": e}], "retirement fixture")
        return e

    def retire_args(self):
        return SimpleNamespace(verb="retire", name=self.gone, why="test host reclaimed", dry_run=False)

    @contextlib.contextmanager
    def retirement_context(self):
        with patch.object(q, "caller_unattended", return_value=False), patch.object(q, "caller_scopes", return_value=([], None)), \
             patch.object(q, "retirement_sample", return_value=q.now() - q.RETIRE_FLOOR - 60), patch.object(q, "card"), \
             contextlib.redirect_stdout(io.StringIO()):
            yield

    def test_retirement_refuses_recent_scoped_activity(self):
        self.retired_entry(seen_at=q.now() - 1)
        with self.retirement_context():
            with self.assertRaises(q.Refused):
                q.cmd_retire(self.retire_args(), None)
        self.assertNotIn(self.gone, q.retirement_view())
        self.assertEqual(self.st.entries()[self.key]["state"], "claimed")

    def test_retirement_refuses_unread_scoped_activity(self):
        self.retired_entry()
        with self.retirement_context(), patch.object(self.st, "entries", side_effect=q.Unreachable("scope offline")):
            with self.assertRaises(q.Refused):
                q.cmd_retire(self.retire_args(), None)
        self.assertNotIn(self.gone, q.retirement_view())

    def test_retirement_freshness_is_rechecked_after_a_lost_fleet_lease(self):
        self.retired_entry()
        fleet = q.Fleet(q.home())
        def lost(*a, **kw):
            self.st.do([{"op": "set", "key": self.key, "cond": {"id": self.e["id"]}, "fields": {"seen_at": q.now()}}], "new scoped activity")
            return "lost", "the fleet lease moved"
        with self.retirement_context(), patch.object(fleet, "push", side_effect=lost) as push, patch.object(q.time, "sleep"):
            with self.assertRaises(q.Refused):
                fleet.do([{"op": "retire", "host": self.gone, "record": {"at": q.now(), "who": "acct-a", "why": "test", "from": "laptop"}}], "retire after race", defer=False)
            self.assertEqual(push.call_count, 1)
        self.assertNotIn(self.gone, q.retirement_view())

    def start_fence_fixture(self):
        self.retired_entry()
        hs = q.Hosts(q.home())
        self.assertEqual(hs.put(self.gone, {"host": self.gone, "at": q.now() - q.RETIRE_FLOOR - 60})[0], "pushed")
        a = SimpleNamespace(qid=self.st.name + ":" + self.key, label="", json=False)
        return hs, a

    def test_scoped_authorization_invalidates_retirement_publication_lease(self):
        hs, a = self.start_fence_fixture()
        fleet, mine = q.Fleet(q.home()), []
        real = fleet.push
        def authorize_before_publication(*args, **kw):
            with patch.object(q, "split_qid", return_value=(self.st, self.key)), patch.object(q, "host_name", return_value=self.gone):
                mine.append(q.cmd_mine(a, None))
            return real(*args, **kw)
        record = {"at": q.now(), "who": "acct-a", "why": "test", "from": "laptop"}
        with patch.object(fleet, "push", side_effect=authorize_before_publication) as pushes, patch.object(q, "scoped_retirement_recent"), \
             patch.object(q, "flush", return_value=[]), contextlib.redirect_stdout(io.StringIO()), patch.object(q.time, "sleep"):
            with self.assertRaises(q.Refused):
                fleet.do([{"op": "retire", "host": self.gone, "record": record}], "race retirement", defer=False)
            self.assertEqual(pushes.call_count, 1)
        self.assertEqual(mine, [0])
        self.assertNotIn(self.gone, q.retirement_view())
        self.assertGreater(hs.starts(hs.fetch())[self.gone], record["at"] - 2)
        self.assertEqual(self.st.entries()[self.key]["state"], "claimed")

    def test_retirement_winning_fence_refuses_scoped_start(self):
        hs, a = self.start_fence_fixture()
        real, attempts = q.Hosts.push, []
        def retire_before_authorization(store, *args, **kw):
            if not attempts:
                attempts.append(True)
                record = {"at": q.now(), "who": "acct-a", "why": "test", "from": "laptop"}
                q.Fleet(q.home()).do([{"op": "retire", "host": self.gone, "record": record}], "retirement won", defer=False)
            return real(store, *args, **kw)
        with patch.object(q.Hosts, "push", new=retire_before_authorization), patch.object(q, "scoped_retirement_recent"), \
             patch.object(q, "split_qid", return_value=(self.st, self.key)), patch.object(q, "host_name", return_value=self.gone), \
             patch.object(q, "flush", return_value=[]), contextlib.redirect_stdout(io.StringIO()), patch.object(q.time, "sleep"):
            self.assertEqual(q.cmd_mine(a, None), 3)
        self.assertNotIn(self.gone, hs.starts(hs.fetch()))

    def test_start_fence_cannot_authorize_an_unpublished_or_torn_word(self):
        hs, a = self.start_fence_fixture()
        with patch.object(hs, "push", return_value=("down", "offline")):
            with self.assertRaises(q.Unreachable):
                hs.start_permission(self.gone)
        self.assertNotIn(self.gone, hs.starts(hs.fetch()))
        with patch.object(hs, "starts", side_effect=q.Torn("torn activity")):
            with self.assertRaises(q.Torn):
                hs.start_permission(self.gone)

    def test_retirement_recovers_scoped_claims_and_running_outcomes(self):
        e = self.retired_entry()
        ops = []
        for suffix, fields in (("waiting", {"state": "waiting"}), ("build", {"state": "running", "session": "old-build"}),
                               ("finish", {"state": "running", "session": "old-finish", "kind": q.FINISH, "tip": "1" * 40}),
                               ("pin", {"host": self.gone, "pin_kind": "typed", "pin_why": "physical resource"})):
            k = self.key + "-" + suffix
            ops.append({"op": "put", "key": k, "entry": dict(e, id=e["id"] + suffix, key=k, **fields)})
        self.st.do(ops, "other scoped states")
        with self.retirement_context():
            self.assertEqual(q.cmd_retire(self.retire_args(), None), 0)
        entries = self.st.entries()
        self.assertEqual(entries[self.key]["state"], "queued")
        self.assertFalse(entries[self.key].get("claimed_by"))
        self.assertEqual(entries[self.key + "-waiting"]["state"], "queued")
        self.assertNotIn(self.key + "-build", entries)
        self.assertEqual((entries[self.key + "-finish"]["state"], entries[self.key + "-finish"]["outcome"]), ("ended", "died"))
        self.assertEqual(entries[self.key + "-pin"]["host"], self.gone)
        self.assertEqual(self.st.do([self.claim("buildbox")], "peer claim after retirement"), ["claimed"])

    def test_retirement_cleanup_retries_after_scope_publication_failed(self):
        self.retired_entry()
        with self.retirement_context(), patch.object(self.st, "do", side_effect=q.Unreachable("scope write failed")):
            self.assertEqual(q.cmd_retire(self.retire_args(), None), 4)
        self.assertIn(self.gone, q.retirement_view())
        self.assertEqual(self.st.entries()[self.key]["state"], "claimed")
        with self.retirement_context():
            self.assertEqual(q.cmd_retire(self.retire_args(), None), 0)
        self.assertEqual(self.st.entries()[self.key]["state"], "queued")

    def test_retirement_cleanup_does_not_reset_a_newer_claim(self):
        self.retired_entry()
        real = self.st.do
        def race(ops, *a, **kw):
            real([{"op": "set", "key": self.key, "cond": {"id": self.e["id"]},
                   "fields": {"claimed_by": "buildbox", "running_on": "buildbox", "claimed_at": q.now(), "seen_at": q.now(), "job": "new-job"}}], "peer's newer claim")
            return real(ops, *a, **kw)
        with patch.object(self.st, "do", side_effect=race), patch.object(q, "card") as card:
            q.reconcile_scope_retirements(self.st, {self.gone: {"at": q.now(), "why": "test"}})
            card.assert_not_called()
        self.assertEqual(self.st.entries()[self.key]["claimed_by"], "buildbox")

    def test_writes_only_sweep_recovers_retired_scoped_claims(self):
        self.retired_entry()
        retired = {self.gone: {"at": q.now(), "why": "test"}}
        with patch.object(q, "claims_here", return_value=False), patch.object(q, "retirement_view", return_value=retired), \
             patch.object(q, "stores", return_value=[self.st]), patch.object(q, "flush", return_value=[]), \
             patch.object(q, "migrate_local", return_value=[]), patch.object(q, "sample_soon"), patch.object(q, "card"), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(q._sweep(None, SimpleNamespace()), 0)
        self.assertEqual(self.st.entries()[self.key]["state"], "queued")

    def test_cached_retirement_word_never_recovers_a_scoped_claim(self):
        self.retired_entry()
        retired = {self.gone: {"at": q.now(), "why": "test"}}
        with patch.object(q, "claims_here", return_value=False), patch.object(q, "retirement_view", side_effect=[q.Unreachable("fleet offline"), retired]), \
             patch.object(q, "stores", return_value=[self.st]), patch.object(q, "flush", return_value=[]), \
             patch.object(q, "migrate_local", return_value=[]), patch.object(q, "sample_soon"), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(q._sweep(None, SimpleNamespace()), 0)
        self.assertEqual(self.st.entries()[self.key]["state"], "claimed")

    def test_retirement_releases_a_retired_hosts_fallback_reservation(self):
        # the finish review's item 8: only the owner's sweep released it, so a gone host blocked the branch for good
        self.gone = "gone-" + self._testMethodName
        e = dict(self.e, state=q.TRANSFERRING, local_owner=self.gone, fallback_store=self.st.name,
                 fallback_local="local=vault", fallback_pending=True)
        self.st.do([{"op": "put", "key": self.key, "entry": e, "fallback": e["id"]}], "fallback fixture")
        self.assertEqual(self.st.entries()[self.key]["state"], q.TRANSFERRING)
        with patch.object(q, "card") as card, patch.object(q, "event"):
            q.reconcile_scope_retirements(self.st, {self.gone: {"at": q.now(), "why": "test"}})
        self.assertNotIn(self.key, self.st.entries())
        card.assert_called_once()
        other = dict(e, local_owner="buildbox")   # another host's reservation stays
        self.st.do([{"op": "put", "key": self.key, "entry": other, "fallback": other["id"]}], "fallback fixture")
        with patch.object(q, "card"), patch.object(q, "event"):
            q.reconcile_scope_retirements(self.st, {self.gone: {"at": q.now(), "why": "test"}})
        self.assertEqual(self.st.entries()[self.key]["state"], q.TRANSFERRING)

unittest.main(argv=[sys.argv[0]], verbosity=2)
PY
check "$?" "0" "confirmed findings: transfer and recovery interleavings, start authorization, puts, replay and offline holds"
cat "$T/review-fixes.out"

# the finish review's fixes (2026-11-19): a local fallback's own puts, its unread reservation, cancel, a store with no home
fr_publish() { git --git-dir="$T/vault.git" fetch -q "$VR" "+refs/heads/$1:refs/heads/$1"; }
fr_held() {   # TOPIC: the branch's worktree holds a commit origin lacks
  git -C "$VR" worktree add -q "$T/wt-$1" "claude/laptop/2026-11-16-$1" && (cd "$T/wt-$1" && echo "$1" > "$1f" && git add "$1f" && git commit -qm "$1")
}
fr_live() {   # TOPIC PID: a run record of the branch on this host
  mkdir -p "$HL/Logs/claude-weekly/run-seed-runs"
  printf '{"session":"s-%s","repo":"%s","branch":"claude/laptop/2026-11-16-%s","pid":%s}\n' "$1" "$VR" "$1" "$2" > "$HL/Logs/claude-weekly/run-seed-runs/$1.json"
}
fr_set() {   # TOPIC K=V…: fields of the local entry
  python3 - "$HL/Caches/run-seed/queue-local/vault/vault--$1.json" "${@:2}" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
for kv in sys.argv[2:]:
    k, v = kv.split("=", 1); d[k] = v
json.dump(d, open(p, "w"))
PY
}
echo "== the finish review's fixes"
# items 3 and 11: an unread reservation drops the staged intent, so "not scheduled" is true and no sweep activates it
reset; reg "$VK" '["buildbox"]'; branch "$VR" fc1; fr_held fc1
mv "$T/vaultkn.git" "$T/vaultkn.gone"
enq laptop "$VR" fc1
check "$?" "4" "an unread reservation: the put says unread (4)"
check "$(lget vault vault--fc1 state)" "" "and leaves no staged intent behind"
mv "$T/vaultkn.gone" "$T/vaultkn.git"
migrate
check "$(lget vault vault--fc1 state)/$(sget vault--fc1 state)" "/" "no later sweep activates the refused put"
# item 3: a transferring local entry is cancelled, its reservation released
enq laptop "$VR" fc1 > /dev/null
check "$(lget vault vault--fc1 state)/$(sget vault--fc1 state local_owner)" "queued/transferring laptop" "a fallback with its reservation"
fr_set fc1 state=transferring
DISPATCH_HOST=laptop python3 "$QB" cancel --repo "$VR" --branch claude/laptop/2026-11-16-fc1 "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "cancelled the queue entry local=vault:vault--fc1" "a transferring local entry is cancelled"
check "$(lget vault vault--fc1 state)/$(sget vault--fc1 state)" "/" "its local copy and shared reservation both go"
# item 2: a re-dispatch after the work reached origin keeps its new word
reset; reg "$VK" '["buildbox"]'; branch "$VR" fc2; fr_held fc2
enq laptop "$VR" fc2 --priority low > /dev/null
fr_publish claude/laptop/2026-11-16-fc2
enq laptop "$VR" fc2 --priority high
check "$?/$(outget store result)" "0/local=vault queued" "a re-dispatch over this host's own fallback goes to its folder"
migrate
check "$(sget vault--fc2 state priority)" "queued high" "and the store takes the new word once the work is on origin"
# item 7: the fallback's live run puts its --next: queued behind the run, never busy
reset; reg "$VK" '["buildbox"]'; branch "$VR" fc3; fr_held fc3
enq laptop "$VR" fc3 > /dev/null
fr_set fc3 state=running running_on=laptop session=s-fc3
fr_live fc3 $$
fr_publish claude/laptop/2026-11-16-fc3
enq laptop "$VR" fc3 --prefer laptop
check "$?/$(outget store result)" "0/local=vault queued" "a fallback's own --next is queued in its folder"
check "$(lget vault vault--fc3 state running_on)/$(sget vault--fc3 state local_owner)" "queued laptop/transferring laptop" \
      "behind its live run, the shared reservation re-keyed"
(cd "$T/wt-fc3" && echo more >> fc3f && git commit -qam more)
fr_set fc3 state=running running_on=laptop session=s-fc3
enq laptop "$VR" fc3 --prefer laptop
check "$?/$(outget result)" "0/queued" "the same with work still held"
rm -f "$HL/Logs/claude-weekly/run-seed-runs/fc3.json"
# item 10: the scope's own run, live off the berths, puts its next step into this host's folder
reset; reg "$VK" '["buildbox"]'; branch "$VR" fc4
git -C "$VR" worktree add -q "$T/wt-fc4" claude/laptop/2026-11-16-fc4
fr_live fc4 $$
enq laptop "$VR" fc4 --prefer laptop
check "$(outget store result)" "local=vault queued" "an off-berths live run's --next stays in this host's folder"
check "$(sget vault--fc4 running_on)" "None" "and never sits in the store pinned to a host no berth is"
rm -f "$HL/Logs/claude-weekly/run-seed-runs/fc4.json"
# item 12: no fleet home: a scope's store is claimed by none, as mine would refuse its start
reset; reg "$VK" '["laptop", "buildbox"]'; branch "$VR" fc5
enq buildbox "$VR" fc5 > /dev/null
mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.off"
claim_as laptop
check "$(sget vault--fc5 state claimed_by)" "queued None" "no fleet home: no scope entry is claimed"
mv "$T/queue-repo.off" "$(cfg_own wharf-runs/queue-repo)"
# round 2, item 1: a re-dispatch over a queued fallback while the scope's origin is unreachable keeps the first step,
# and its shared reservation is re-keyed, never released first
reset; reg "$VK" '["buildbox"]'; branch "$VR" fc6; fr_held fc6
enq laptop "$VR" fc6 --priority low > /dev/null
FC6=$(lget vault vault--fc6 id)
mv "$T/vaultkn.git" "$T/vaultkn.gone"
enq laptop "$VR" fc6 --priority high
check "$?" "4" "a re-dispatch with the scope's origin unreachable says unread (4)"
check "$(lget vault vault--fc6 state priority id)" "queued low $FC6" "and the queued step it would replace stays as it was"
mv "$T/vaultkn.gone" "$T/vaultkn.git"
check "$(sget vault--fc6 state local_owner id)" "transferring laptop $FC6" "its shared reservation still names it"
enq laptop "$VR" fc6 --priority high > /dev/null
FC6B=$(lget vault vault--fc6 id)
check "$(lget vault vault--fc6 priority)/$(sget vault--fc6 state id)" "high/transferring $FC6B" "a reachable re-dispatch re-keys the reservation"
# round 2, item 7: a respelled origin of the same queue repo still releases the fallback's reservation
reset; reg "$VK" '["buildbox"]'; branch "$VR" fc7; fr_held fc7
enq laptop "$VR" fc7 > /dev/null
git -C "$VK" remote set-url origin "file://$T/vaultkn.git"
DISPATCH_HOST=laptop python3 "$QB" cancel --repo "$VR" --branch claude/laptop/2026-11-16-fc7 "${QC[@]}" > "$T/out" 2>&1
check "$(lget vault vault--fc7 state)/$(sget vault--fc7 state)" "/" "a cancel under a respelled origin releases the shared reservation"
git -C "$VK" remote set-url origin "$T/vaultkn.git"
reset; reg "$VK"
echo "== dispatch <branch> --cancel with no --repo reaches a scope's entry (chrome-run-gaps, 2026-11-19)"
# typed inside the scope's repo (or from another host by --cancel --on HOST), dispatch's repo was its default, the
# primary, so the cancel looked for the primary's entry and left the scope's queued: "nothing scheduled … here"
reset; reg "$VK" '["buildbox"]'; branch "$VR" cx1
enq laptop "$VR" cx1 > /dev/null
check "$(sget vault--cx1 state)" "queued" "(a vault entry in the scope's shared store)"
(cd "$VR" && DISPATCH_HOST=laptop "$B/dispatch" claude/laptop/2026-11-16-cx1 --cancel > "$T/out" 2>&1); check "$?" "0" "dispatch <branch> --cancel, no --repo: exit 0"
check "$(sget vault--cx1 state)" "" "  the scope's entry is cancelled"
has "$T/out" "its entry is $VR's" "  read back from the entry's own repo, and said"
# a host with no fleet home holds a scope's queue-local entry: the cancel asked the queue only where one was configured
reset; reg "" '["laptop", "buildbox"]'; branch "$VR" cx2   # no queue_repo: the local folder, which only a berth may put in
mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.off"
enq laptop "$VR" cx2 > /dev/null
check "$(lget vault vault--cx2 state)" "queued" "(a vault entry in queue-local, on a host with no fleet home)"
(cd "$VR" && DISPATCH_HOST=laptop "$B/dispatch" claude/laptop/2026-11-16-cx2 --cancel > "$T/out" 2>&1); check "$?" "0" "dispatch <branch> --cancel there: exit 0"
check "$(lget vault vault--cx2 state)" "" "  the queue-local entry is cancelled too"
mv "$T/queue-repo.off" "$(cfg_own wharf-runs/queue-repo)"
# the same branch queued in two repos, no --repo: named, nothing cancelled
reset; reg "$VK" '["buildbox"]'; branch "$VR" cx3; branch "$OR" cx3
enq laptop "$VR" cx3 > /dev/null; enq laptop "$OR" cx3 > /dev/null
(cd "$VR" && DISPATCH_HOST=laptop "$B/dispatch" claude/laptop/2026-11-16-cx3 --cancel > "$T/out" 2>&1); check "$?" "2" "one branch queued in two repos, no --repo: refused"
has "$T/out" "is queued in 2 repos" "  naming both"
check "$(sget vault--cx3 state)/$(fget tide--cx3 state)" "queued/queued" "  and cancelling neither"
(cd "$VR" && DISPATCH_HOST=laptop "$B/dispatch" claude/laptop/2026-11-16-cx3 --cancel --repo "$VR" > "$T/out" 2>&1)
check "$(sget vault--cx3 state)/$(fget tide--cx3 state)" "/queued" "  --repo names the one meant"
# a fleet entry of another repo alone is a sibling's paired branch (the build review: the peer leg took it): named, kept
reset; reg "$VK" '["buildbox"]'; branch "$OR" cx4
enq laptop "$OR" cx4 > /dev/null
(cd "$VR" && DISPATCH_HOST=laptop "$B/dispatch" claude/laptop/2026-11-16-cx4 --cancel > "$T/out" 2>&1); check "$?" "0" "the branch queued in the fleet for another repo only, no --repo: exit 0"
check "$(fget tide--cx4 state)" "queued" "  that entry is kept: never read back from the fleet"
has "$T/out" "the fleet holds $OR's" "  and named, with the --repo that cancels it"
# an open repo's spawn in queue-local/_spawn is no scope's own entry (the finish review: the read-back cancelled it): named, kept
reset; reg "$VK" '["buildbox"]'; branch "$OR" cx5spawn
enq laptop "$OR" cx5spawn > /dev/null
SP="$HL/Caches/run-seed/queue-local/_spawn"; mkdir -p "$SP"
"${FGIT[@]}" show refs/regatta/queue:queue/tide--cx5spawn.json \
  | python3 -c 'import json, sys; e = json.load(sys.stdin); e.update(spawn=True, confined=True); print(json.dumps(e))' > "$SP/tide--cx5spawn.json"
"${FGIT[@]}" update-ref -d refs/regatta/queue; rm_own "$HL/Caches/run-seed/queue"
check "$(lget _spawn tide--cx5spawn state)/$(fget tide--cx5spawn state)" "queued/" "(an open repo's spawn of the branch in _spawn, the fleet empty)"
(cd "$VR" && DISPATCH_HOST=laptop "$B/dispatch" claude/laptop/2026-11-16-cx5spawn --cancel > "$T/out" 2>&1); check "$?" "0" "the branch held only as an open repo's spawn, no --repo: exit 0"
check "$(lget _spawn tide--cx5spawn state)" "queued" "  the spawn is kept: never read back"
has "$T/out" "no confidential scope's own" "  and named, with the --repo that cancels it"
echo "  the peer leg of a cancel meant for the primary reads no other repo's entry back (chrome-run-gaps' landing review)"
# dispatch's default peer (the dispatch host) gets the same cancel over ssh; where this side cancelled the primary's own
# entry, or --repo was typed, that leg read back the branch's one other entry (a scope repo's of the same name) and
# cancelled it too. The stand-in ssh runs the leg here as buildbox, over the same stores
printf 'buildbox:bbox\n' > "$(cfg_own wharf-runs/ssh)"
cat > "$T/ssh-peer" <<EOF
#!/bin/sh
for a; do last=\$a; done
echo "\$last" >> "$T/ssh.calls"
[ -z "\${STUB_PEER_RC:-}" ] || exit "\$STUB_PEER_RC"
[ -z "\${STUB_PEER_SAYS:-}" ] || { echo "\$STUB_PEER_SAYS"; exit 0; }
DISPATCH_HOST=buildbox DISPATCH_DEFAULT_ON= exec bash -c "\$last"
EOF
chmod +x "$T/ssh-peer"
P0=$(cd "$(git -C "$B" rev-parse --path-format=absolute --git-common-dir)/.." && pwd -P)   # dispatch's default repo here
primary_entry() {   # TOPIC [K=V...]: a fleet entry of the primary for the branch, copied from tide's (no enqueue in the real checkout)
  python3 - "$QB" "$P0" "claude/laptop/2026-11-16-$1" "tide--$1" "${@:2}" > /dev/null 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
st = q.store_of("fleet")
e = dict(st.entries()[sys.argv[4]])
k = q.key_of(sys.argv[2], sys.argv[3])
e.update(id=e["id"] + "p", key=k, repo=q.repo_word(sys.argv[2]))
e.update(x.split("=", 1) for x in sys.argv[5:])
st.do([{"op": "put", "key": k, "entry": e}], "test: the primary's entry", defer=False)
PY
}
PK5=$(python3 -c 'import os, re, sys; print(re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(sys.argv[1]) + "--cx5"))' "$P0")
reset; reg "$VK" '["buildbox"]'; branch "$VR" cx5; branch "$OR" cx5
enq laptop "$VR" cx5 > /dev/null; enq laptop "$OR" cx5 > /dev/null; primary_entry cx5
check "$(sget vault--cx5 state)/$(fget "$PK5" state)" "queued/queued" "(the branch queued for the primary in the fleet, and for the vault in its store)"
: > "$T/ssh.calls"
DISPATCH_DEFAULT_ON=buildbox DISPATCH_SSH="$T/ssh-peer" DISPATCH_HOST=laptop "$B/dispatch" claude/laptop/2026-11-16-cx5 --cancel > "$T/out" 2>&1
check "$?" "0" "dispatch <branch> --cancel, no --repo, the primary's entry here: exit 0"
check "$(fget "$PK5" state)" "" "  the primary's entry is cancelled"
check "$(grep -c 'DISPATCH_CANCEL_EXACT=1 ' "$T/ssh.calls")" "1" "  its peer leg is marked exact"
check "$(sget vault--cx5 state)" "queued" "  and the vault's entry of the same name is kept, on both legs"
reset; reg "$VK" '["buildbox"]'; branch "$VR" cx6
enq laptop "$VR" cx6 > /dev/null
: > "$T/ssh.calls"
DISPATCH_DEFAULT_ON=buildbox DISPATCH_SSH="$T/ssh-peer" DISPATCH_HOST=laptop "$B/dispatch" claude/laptop/2026-11-16-cx6 --cancel --repo "$P0" > "$T/out" 2>&1
check "$?" "0" "--cancel --repo <the primary>, which holds nothing: exit 0"
check "$(grep -c 'DISPATCH_CANCEL_EXACT=1 ' "$T/ssh.calls")" "1" "  its peer leg is marked exact (keel's lookout types --repo)"
check "$(sget vault--cx6 state)" "queued" "  and neither leg reads the vault's entry back"
: > "$T/ssh.calls"
DISPATCH_DEFAULT_ON=buildbox DISPATCH_SSH="$T/ssh-peer" DISPATCH_HOST=laptop "$B/dispatch" claude/laptop/2026-11-16-cx6 --cancel > "$T/out" 2>&1
check "$?/$(sget vault--cx6 state)" "0/" "no --repo and nothing of the primary's on either leg: the read-back still cancels the vault's entry"
check "$(grep -c 'DISPATCH_CANCEL_EXACT=1 ' "$T/ssh.calls")" "1" "  read back here, once: the peer leg is marked exact and reads nothing back"
# the read-back is decided once for both legs (the second review): a primary's one-shot the dispatch host clears is what
# the cancel meant, so this side reads nothing back after it
reset; reg "$VK" '["buildbox"]'; branch "$VR" cx7
enq laptop "$VR" cx7 > /dev/null
STUB_PEER_SAYS="cancelled org.example.claude.dispatch.regatta.cx7" DISPATCH_DEFAULT_ON=buildbox DISPATCH_SSH="$T/ssh-peer" DISPATCH_HOST=laptop \
  "$B/dispatch" claude/laptop/2026-11-16-cx7 --cancel > "$T/out" 2>&1
check "$?/$(sget vault--cx7 state)" "0/queued" "the dispatch host cleared the primary's one-shot: the vault's entry of the same name is kept"
# the second review: a dispatch host that did not answer may hold the primary's job, so nothing is read back
DISPATCH_DEFAULT_ON=buildbox DISPATCH_SSH="$T/ssh-peer" STUB_PEER_RC=255 DISPATCH_HOST=laptop \
  "$B/dispatch" claude/laptop/2026-11-16-cx7 --cancel > "$T/out" 2>&1
check "$(sget vault--cx7 state)" "queued" "the dispatch host did not answer: the vault's entry is kept"
has "$T/out" "no other repo's entry is read back" "  and the line says how to name the one meant"
# a finish's tombstone of the primary under the same name is no entry of it: the read-back still runs, on either road
reset; reg "$VK" '["buildbox"]'; branch "$VR" cx8; branch "$OR" cx8
enq laptop "$VR" cx8 > /dev/null; enq laptop "$OR" cx8 > /dev/null; primary_entry cx8 state=ended kind=finish outcome=merged
DISPATCH_HOST=laptop python3 "$QB" cancel --repo "$OR" --branch claude/laptop/2026-11-16-cx8 "${QC[@]}" > /dev/null 2>&1   # only its copy was wanted
PK8=$(python3 -c 'import os, re, sys; print(re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(sys.argv[1]) + "--cx8"))' "$P0")
check "$(fget "$PK8" state)/$(sget vault--cx8 state)" "ended/queued" "(the primary's tombstone of the branch, and the vault's live entry)"
DISPATCH_HOST=laptop "$B/dispatch" claude/laptop/2026-11-16-cx8 --cancel > "$T/out" 2>&1
check "$?/$(sget vault--cx8 state)" "0/" "the primary holds only a tombstone: the vault's entry is read back and cancelled"
enq laptop "$VR" cx8 > /dev/null
DISPATCH_DEFAULT_ON=buildbox DISPATCH_SSH="$T/ssh-peer" DISPATCH_HOST=laptop "$B/dispatch" claude/laptop/2026-11-16-cx8 --cancel > "$T/out" 2>&1
check "$?/$(sget vault--cx8 state)" "0/" "  and with the dispatch host's leg too (both saw only the tombstone)"
# the fix round's last review: this leg's own cancel that takes the primary's entry and then crashes (exit 5, its line
# never printed) is no answer to read back after; the vault's entry of the same name stays
cat > "$T/qcrash-cancel.py" <<'PY'
import os, runpy, subprocess, sys
if os.environ.get("DISPATCH_HOST") == "laptop" and sys.argv[1:2] == ["cancel"] and "--repo-default" not in sys.argv:
    subprocess.run([sys.executable, os.environ["QREAL"]] + sys.argv[1:], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    sys.exit(5)
sys.argv[0] = os.environ["QREAL"]
runpy.run_path(os.environ["QREAL"], run_name="__main__")
PY
reset; reg "$VK" '["buildbox"]'; branch "$VR" cx9; branch "$OR" cx9
enq laptop "$VR" cx9 > /dev/null; enq laptop "$OR" cx9 > /dev/null; primary_entry cx9
DISPATCH_HOST=laptop python3 "$QB" cancel --repo "$OR" --branch claude/laptop/2026-11-16-cx9 "${QC[@]}" > /dev/null 2>&1   # only its copy was wanted
PK9=$(python3 -c 'import os, re, sys; print(re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(sys.argv[1]) + "--cx9"))' "$P0")
check "$(fget "$PK9" state)/$(sget vault--cx9 state)" "queued/queued" "(the branch queued for the primary in the fleet, and for the vault in its store)"
DISPATCH_QUEUE_BIN="$T/qcrash-cancel.py" QREAL="$QB" DISPATCH_DEFAULT_ON=buildbox DISPATCH_SSH="$T/ssh-peer" DISPATCH_HOST=laptop \
  "$B/dispatch" claude/laptop/2026-11-16-cx9 --cancel > "$T/out" 2>&1
check "$(fget "$PK9" state)/$(sget vault--cx9 state)" "/queued" "this leg's cancel took the primary's entry and crashed (exit 5): the vault's entry is kept"
rm -f "$(cfg_own wharf-runs/ssh)"

echo "  --after naming a confidential scope's branch: only that scope's own entry may (chrome-run-gaps' landing review)"
reset; reg "$VK" '["buildbox"]'; branch "$OR" af1; branch "$VR" af2; branch "$VK" afp
enq laptop "$OR" af1 --after "$VK:claude/laptop/2026-11-16-afp"; check "$?" "2" "an open repo's fleet entry waiting on a vault branch: refused"
has "$T/err" "confidential scope's" "  said so"
check "$(fget tide--af1 state)" "" "  and nothing queued"
enq laptop "$VR" af2 --after "$VK:claude/laptop/2026-11-16-afp"; check "$?" "0" "the vault's own entry waiting on another vault repo's branch: queued"
check "$("${SGIT[@]}" show refs/regatta/queue:queue/vault--af2.json 2>/dev/null | python3 -c 'import json, sys; print(bool(json.load(sys.stdin)["after"][0].get("repo")))')" "True" "  in the scope's store, the predecessor's repo recorded"
branch "$VR" af3; enq laptop "$VR" af3 --after "$OR:claude/laptop/2026-11-16-af1" 2>/dev/null; check "$?" "0" "a vault entry waiting on an open repo's branch: queued"

echo "scope-anywhere: a scope fenced by its logins — a berth claims its repo's entry only where its tenant's login is here"
cat > "$T/acct-ten" <<EOF
#!/bin/sh
echo "\$*" >> "$T/ten.calls"; pwd -P > "$T/ten.cwd"
[ "\$#" = 5 ] && [ "\$1" = tenancy ] && [ "\$3" = --provider ] && [ "\$5" = --json ] || { echo "account: usage" >&2; exit 2; }
case "\$4" in claude|codex|antigravity) ;; *) echo "account: invalid choice" >&2; exit 2;; esac
case "\$(cat "$T/ten.rc" 2>/dev/null || echo 0)" in
  0) printf '%s\n' '{"tenant": "acme", "logins": ["acct-lab"], "here": ["acct-lab"], "why": null}'; exit 0;;
  3) printf '%s\n' '{"tenant": "acme", "logins": ["acct-lab"], "here": [], "why": "tenant acme runs on acct-lab only"}'; exit 3;;
  4) printf '%s\n' '{"tenant": null, "logins": [], "here": [], "why": "no tenant here holds it"}'; exit 4;;
  *) echo "Traceback: boom" >&2; exit 1;;
esac
EOF
chmod +x "$T/acct-ten"
reg_logins() {   # BERTHS_JSON [FENCE]: the vault scope with its store, fenced by FENCE (default logins)
  printf '{"repos": {"%s": {}, "%s": {}, "%s": {}}, "scopes": {"vault": {"confidential": true, "repos": ["%s", "%s"], "berths": %s, "queue_repo": "%s", "fence": "%s"}}}\n' \
    "$VR" "$VK" "$OR" "$VR" "$VK" "$1" "$VK" "${2-logins}" > "$T/repos.json"
}
tclaim() {   # RC HOST: claim as HOST with the stand-in account answering RC
  echo "$1" > "$T/ten.rc"; DISPATCH_ACCOUNT="$T/acct-ten" claim_as "$2"
}
reset; rm -f "$T/ten.calls"; reg_logins '["buildbox", "farbox"]'; branch "$VR" la1
enq laptop "$VR" la1; check "$(outget store result)" "scope=$VH queued" "a logins-fenced scope's run is put in its own store, as any scope's (never the fleet's ref)"
check "$(fget vault--la1 state)" "" "  nothing on the fleet's ref"
tclaim 3 farbox
check "$(sget vault--la1 state claimed_by)" "queued None" "a berth where no login of the repo's tenant is set up (account tenancy exit 3): never claimed"
check "$(grep -c "^tenancy $VR --provider claude --json\$" "$T/ten.calls")" "1" "  it asked account tenancy once, for the repo's key and the entry's CLI"
check "$(grep -c '"event": "tenancy-refused"' "$QL")" "1" "  the tool's own answer in this host's queue.jsonl"
tclaim 4 farbox
check "$(sget vault--la1 state claimed_by)" "queued None" "no tenancy there names the repo (exit 4): never claimed (fails closed)"
tclaim crash farbox
check "$(sget vault--la1 state claimed_by)" "queued None" "an account that crashes: never claimed"
tclaim 0 laptop
check "$(sget vault--la1 state claimed_by)" "queued None" "a host off the berths with the tenant's login: never claimed (the berths still fence)"
tclaim 0 farbox
check "$(sget vault--la1 state claimed_by)" "claimed farbox" "a berth where a login of the tenant is set up: claims it"

reset; rm -f "$T/ten.calls"; reg_logins '["buildbox"]' hosts; branch "$VR" la2
enq laptop "$VR" la2; tclaim 3 buildbox
# the claim's own login-room ask (queue-root-cause S4) is a `pick`, never a tenancy question
check "$(sget vault--la2 state claimed_by):$(grep -qs '^tenancy ' "$T/ten.calls" && echo asked || echo unasked)" "claimed buildbox:unasked" "a scope fenced by its hosts (any other word): its berth claims, no tenancy asked"

echo "  the sweep: this host's own word, never a tenant's name; an account that does not answer is no word"
reset; reg_logins '["buildbox"]'; branch "$VR" la3
enq laptop "$VR" la3
echo 3 > "$T/ten.rc"; DISPATCH_ACCOUNT="$T/acct-ten" DISPATCH_HOST=buildbox python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(sget vault--la3 state):$(sget vault--la3 inelig_buildbox | grep -cE '^[0-9]+$')" "queued:1" "a berth with no login of the tenant writes that it may not take it (inelig_<host>)"
"${SGIT[@]}" show refs/regatta/queue:queue/vault--la3.json > "$T/la3.json" 2>/dev/null
hasnt "$T/la3.json" "acme" "  the scope's store holds no tenant's name"
hasnt "$T/la3.json" "acct-lab" "  nor a login of it"
reset; reg_logins '["buildbox"]'; branch "$VR" la4
enq laptop "$VR" la4
echo crash > "$T/ten.rc"; DISPATCH_ACCOUNT="$T/acct-ten" DISPATCH_HOST=buildbox python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(sget vault--la4 state) $(sget vault--la4 inelig_buildbox)" "queued None" "an account that does not answer: no word written (no verdict), nothing claimed"
reset; reg_logins '["buildbox"]'; branch "$VR" la5
enq laptop "$VR" la5
hold="$(cfg_own lighthouse/.accounts.json.pending-tenancy)"; mkdir -p "$(dirname "$hold")"; echo pending > "$hold"
echo 4 > "$T/ten.rc"; rm -f "$T/ten.calls"
DISPATCH_ACCOUNT="$T/acct-ten" DISPATCH_HOST=buildbox python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(sget vault--la5 state) $(sget vault--la5 inelig_buildbox) $(sget vault--la5 nohost_since)" "queued None None" "node-up's pending tenancy: a wait, no word written and no unclaimed clock started"
check "$(test -f "$T/ten.calls" && echo asked || echo unasked)" "unasked" "  account, which names no tenant during the hold, is not asked"
rm -f "$hold"
DISPATCH_ACCOUNT="$T/acct-ten" DISPATCH_HOST=buildbox python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(sget vault--la5 inelig_buildbox | grep -cE '^[0-9]+$')" "1" "  the hold gone: the same answer is a word again"

echo "  logins_fence: this host alone, the scope's own repos alone, the entry's own CLI"
reg_logins '["buildbox"]'
cat > "$T/lf.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
own = {"repo": q.repo_word(sys.argv[2]), "branch": "claude/laptop/2026-11-16-lf", "state": "queued"}
spawn = {"repo": q.repo_word(sys.argv[3]), "branch": "claude/laptop/2026-11-16-lf", "state": "queued", "spawn": True}
print("peer", q.logins_fence(own, "otherbox"))
print("spawn", q.logins_fence(spawn, "buildbox"))
print("own", q.logins_fence(own, "buildbox"))
print("codex", q.logins_fence(dict(own, branch="claude/laptop/2026-11-16-lf2", harness="codex"), "buildbox"))
print("finish", q.logins_fence(dict(own, kind=q.FINISH, harness="codex"), "buildbox"))
PY
rm -f "$T/ten.calls"; echo 3 > "$T/ten.rc"
DISPATCH_ACCOUNT="$T/acct-ten" DISPATCH_HOST=buildbox python3 "$T/lf.py" "$QB" "$VR" "$OR" > "$T/out" 2>&1
has "$T/out" "peer None" "another host's tenancy is never read here: its own sweep says it"
has "$T/out" "spawn None" "a spawn into an open repo is no scope repo: no tenancy binds it"
has "$T/out" "own its repo runs on its tenant's logins alone, and none of them for claude is set up here" "the scope's own repo: refused in fixed words"
hasnt "$T/out" "acme" "  never the tenant's name"
check "$(grep -c -- '--provider codex' "$T/ten.calls")" "1" "a Codex build asks for a Codex login of the tenant (a Claude one alone is no host for it)"
check "$(grep -c -- '--provider claude' "$T/ten.calls")" "1" "  a finish runs Claude: asked once, the answer reused within a pass"
printf '{"repos": ' > "$T/torn.json"
CLAUDE_REPOS_JSON="$T/torn.json" DISPATCH_ACCOUNT="$T/acct-ten" DISPATCH_HOST=buildbox python3 "$T/lf.py" "$QB" "$VR" "$OR" > "$T/out" 2>&1
has "$T/out" "own the registry will not read" "a torn registry: refused, as every fence"
rm -f "$T/ten.calls"; DISPATCH_ACCOUNT="$T/no-such-account" DISPATCH_HOST=buildbox python3 "$T/lf.py" "$QB" "$VR" "$OR" > "$T/out" 2>&1
has "$T/out" "own its repo's tenancy does not read here (account did not answer)" "an account that cannot be run: no verdict, never a pass"
mkdir -p "$T/hm/projects" "$T/cwd-elsewhere"; rm -f "$T/ten.cwd"; echo 3 > "$T/ten.rc"
(cd "$T/cwd-elsewhere" && DISPATCH_ACCOUNT="$T/acct-ten" DISPATCH_HOST=buildbox python3 "$T/lf.py" "$QB" "$VR" "$OR" > "$T/out" 2>&1)
check "$(cat "$T/ten.cwd" 2>/dev/null)" "$(cd "$T/hm/projects" && pwd -P)" "account asked from the projects folder, never the caller's cwd (a same-named folder there reads as a path)"

echo "  logins_fence and a preference: a refusal lets go of it, a crash (no verdict) never does"
reset; rm -f "$T/ten.calls"; reg_logins '["buildbox", "farbox"]'; branch "$VR" lp1
enq laptop "$VR" lp1 --prefer farbox
tclaim crash farbox
check "$(sget vault--lp1 state prefer_off)" "queued None" "an account that crashes on the preferred berth: the preference kept (no verdict releases nothing)"
tclaim 3 farbox
check "$(sget vault--lp1 prefer_off | grep -cE '^[0-9]+$')" "1" "  no login of the tenant there (exit 3): its own pass lets go of the preference"
reg "$VK"

echo "account-drain S5 (R18): a scope's run stopped on a usage limit goes back to its scope's own store, for its berths alone"
cat > "$T/srq.py" <<'PY'
import importlib.machinery as m, importlib.util as u, json, os, subprocess, sys, time
from pathlib import Path
l = m.SourceFileLoader("dq", sys.argv[1]); q = u.module_from_spec(u.spec_from_loader("dq", l)); l.exec_module(q)
vr, topic, why, T = sys.argv[2], sys.argv[3], sys.argv[4], Path(sys.argv[5])
br = "claude/laptop/2026-11-16-" + topic
wt = T / ("wt-" + topic)
subprocess.run(["git", "-C", vr, "worktree", "add", "-q", str(wt), br], check=True, capture_output=True)
h, sid, t = q.host_name(), "s-%s-0000" % topic, q.now()
store, _ = q.route(vr, br, vr)
k = q.key_of(str(Path(vr).resolve()), br)
store.do([{"op": "set", "key": k, "fields": {"state": "running", "running_on": h, "claimed_by": h, "claimed_at": t - 700,
                                             "seen_at": t - 60, "session": sid}}], "seed")
open(wt / "f", "a").write("half of it, uncommitted\n")
brief = "docs/handoff/2026-11-16-%s.md" % topic
(wt / "docs/handoff").mkdir(parents=True, exist_ok=True)
(wt / brief).write_text("# %s\n\nTier: worker\n\nBuild it.\n" % topic)
st = {"session": sid, "branch": br, "repo": vr, "topic": topic, "wt": str(wt), "brief": brief, "started": t - 600,
      "model": "opus-x", "effort": "high", "prio": "normal", "depth": 1, "pid": 1, "proc_start": "x", "mode": "rc"}
d = q.logdir() / "run-seed-runs"; d.mkdir(parents=True, exist_ok=True)
path = str(d / ("%s.json" % topic)); json.dump(st, open(path, "w"))
real = q.rc_mod()
class RC:
    def __getattr__(self, n):
        return getattr(real, n)
    def live(self, reap=True):
        return [(path, json.load(open(path)))]
    def warm(self, s):
        return why == "lid"
    def parked(self, s):
        return why == "lid"
    def limit_turn(self, s, rec=None):
        return {"text": "You've hit your 5-hour limit", "at": t, "uuid": "stop"}
    def last_answer(self, s, record=None):
        return "Half built."
    def end_run(self, p, s, reason):
        cur = json.load(open(p)); cur.update(ended=int(time.time()), end_reason=reason); json.dump(cur, open(p, "w"))
        return 0
q.rc_mod = lambda: RC()
if os.environ.get("SRQ_TORN"):
    open(os.environ["CLAUDE_REPOS_JSON"], "w").write('{"repos": {}, "scopes": {"vault": ')
rc = q.main(["requeue", "--all", "--host", h, "--why", why, "--launchctl", sys.argv[6]])
print("RC %s" % rc)
print("ENDED %s" % bool(json.load(open(path)).get("ended")))
PY
srq() { DISPATCH_HOST=buildbox python3 "$T/srq.py" "$QB" "$VR" "$@" "$T" "$T/launchctl" > "$T/srq.out" 2>&1; }
reset; branch "$VR" lim1
enq laptop "$VR" lim1
srq lim1 limit
has "$T/srq.out" "RC 0" "a berth's run of the scope stopped on a limit: requeued"
has "$T/srq.out" "queued again for its scope's berths, in the scope's own store" "  said so"
check "$(sget vault--lim1 state from running_on requeued_from)" "queued laptop None buildbox" "  its entry queued again in the scope's own store, stamped requeued_from"
check "$(fget vault--lim1 state)" "" "  never on the fleet's ref"
check "$("${SGIT[@]}" show "refs/regatta/queue:queue/vault--lim1.json" | python3 -c 'import json,sys; print(sorted(json.load(sys.stdin).get("refused_by") or {}))')" "[]" "  no skip: a limit stop's own berth may take it back"
check "$(git --git-dir="$T/vault.git" log -1 --format=%s claude/laptop/2026-11-16-lim1 | cut -c1-8)" "Requeue:" "  the run's work kept on its branch on the scope repo's origin"
claim_as laptop; claim_as otherbox
check "$(sget vault--lim1 state claimed_by)" "queued None" "  a host off the berths never claims it back"
claim_as buildbox
check "$(sget vault--lim1 state claimed_by)" "claimed buildbox" "  the scope's berth does"

reset; branch "$VR" lim2
enq laptop "$VR" lim2
SRQ_TORN=1 srq lim2 limit
reg "$VK"
has "$T/srq.out" "left lim2 (vault): the scope registry does not read — re-queued nothing" "a torn registry re-queues nothing, and says so"
has "$T/srq.out" "ENDED False" "  the run is not ended"
check "$(sget vault--lim2 state running_on)" "running buildbox" "  its entry left as it was"
check "$(fget vault--lim2 state)" "" "  and nothing on the fleet's ref"

reset; branch "$VR" lim3
enq laptop "$VR" lim3
srq lim3 lid
has "$T/srq.out" "confidential — a scope's queue is never requeued from here (only a limit or sign-out stop" "a lid's requeue leaves a scope's run where it is"
check "$(sget vault--lim3 state)" "running" "  its entry still running"

reset; reg ""; branch "$VR" lim4
enq laptop "$VR" lim4
srq lim4 limit
reg "$VK"
has "$T/srq.out" "confidential — a scope's queue is never requeued from here (its scope has no shared store: queue_repo)" "a scope with no shared store (this host's queue-local folder): its run is left, saying why"
has "$T/srq.out" "ENDED False" "  never ended with no outbox a sweep could replay its op from"

echo "a --pin of another berth (handback-host-queue): the scope's shared store, pinned there, never its ssh road"
reset; reg "$VK" '["laptop", "buildbox"]'; branch "$VR" pq1
enq laptop "$VR" pq1 --pin buildbox --why "the vault disk"
check "$?:$(sget vault--pq1 state host pin_kind)" "0:queued buildbox typed" "a pin to another berth: put in the scope's store, pinned there"
branch "$OR" pq2
enq laptop "$OR" pq2 --cwd "$VR" --pin buildbox --why "the vault disk"
check "$?" "0" "an open repo asked from inside the node (confined), pinned to another berth: never refused by the scope's fence"
has "$T/out" '"confined": true' "  put confined"
enq laptop "$VR" pq1 --pin spare --why "a test"
check "$?" "3" "a pin to a host off the scope's berths: refused"
has "$T/err" "the repo's berths and clone hosts leave out spare" "  saying why"
check "$(python3 "$QB" pin-road --repo "$VR" --branch claude/laptop/2026-11-16-pq1 "${QC[@]}")" "queue" "pin-road: a scope with a shared store is the queue's road"
# a spawn: the open repo's branch, its source the marker the put carries (queue_args' --arg=--origin), never a bare flag
check "$(python3 "$QB" pin-road --repo "$OR" --branch claude/laptop/2026-11-16-pq2 --origin "confidential:$VH" "${QC[@]}")" "queue" "  a spawn whose source scope has a shared store: the queue's road, read from its marker"
# a confined put pinned off the scope's berths lands in this host's folder (enqueue's fallback): pin-road says so, so
# dispatch keeps the one-shot road for it (the landing review, round 1)
check "$(python3 "$QB" pin-road --repo "$OR" --branch claude/laptop/2026-11-16-pq2 --cwd "$VR" --pin spare "${QC[@]}")" "local" "  a confined put pinned to a host off the berths: this host's own folder, the one-shot road"
check "$(python3 "$QB" pin-road --repo "$OR" --branch claude/laptop/2026-11-16-pq2 --cwd "$VR" --pin buildbox "${QC[@]}")" "queue" "  the same pinned to a berth: the queue's road"
enq laptop "$VR" pq1 --resume --dry-run
check "$?" "2" "enqueue --resume --dry-run: refused as a usage error, never a resume written"
has "$T/err" "never a --resume" "  saying why"
check "$(sget vault--pq1 state)" "queued" "  the entry as it was"
reg "" '["laptop", "buildbox"]'
check "$(python3 "$QB" pin-road --repo "$VR" --branch claude/laptop/2026-11-16-pq1 "${QC[@]}")" "local" "  one with none is this host's own folder, which no berth reads: dispatch keeps the one-shot road there"
reg "$VK"

echo "shared_builders: unpinned work waits on its own queue, and an allowed yard may claim it"
reset; reg "$VK" '["laptop", "buildbox"]'; branch "$VR" sb1
python3 - "$T/repos.json" "$OR" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1]); d = json.loads(p.read_text())
d["scopes"]["vault"].update(shared_builders="none", yard="laptop")
d["scopes"]["open"] = {"repos": [sys.argv[2]], "berths": ["buildbox"]}
p.write_text(json.dumps(d))
PY
enq laptop "$VR" sb1
check "$?:$(sget vault--sb1 state)" "0:queued" "none: an unpinned put still queues"
claim_as buildbox
check "$(sget vault--sb1 state claimed_by)" "queued None" "none: the shared berth never claims it"
enq laptop "$VR" sb1 --pin buildbox --why "the fixture disk"
check "$?" "3" "none: a typed pin to the shared berth is refused"
has "$T/err" "shared_builders refuses every builder on shared nodes for this scope." "  the key's one sentence"
claim_as laptop
check "$(sget vault--sb1 state claimed_by)" "claimed laptop" "none: the scope's own yard claims its waiting work"
reset; branch "$VR" sb2
# No yard may take this copy yet: both berths also serve another scope. A put remains queued.
python3 - "$T/repos.json" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1]); d = json.loads(p.read_text())
d["scopes"]["vault"].pop("yard")
d["scopes"]["open"]["berths"].append("laptop")
p.write_text(json.dumps(d))
PY
enq laptop "$VR" sb2
check "$?:$(sget vault--sb2 state)" "0:queued" "none: all berths shared still permits an unpinned put"
claim_as laptop; claim_as buildbox
check "$(sget vault--sb2 state claimed_by)" "queued None" "none: it waits for an eligible berth, unparked"
python3 - "$T/repos.json" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1]); d = json.loads(p.read_text())
del d["scopes"]["vault"]["shared_builders"]
p.write_text(json.dumps(d))
PY
claim_as buildbox
check "$(sget vault--sb2 state claimed_by)" "claimed buildbox" "removing the key restores legacy claims on existing work"

echo
[ "$fails" = 0 ] && echo "scope-queue: all passed" || echo "scope-queue: $fails failed"
[ "$fails" = 0 ]
