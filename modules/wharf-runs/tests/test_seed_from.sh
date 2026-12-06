#!/usr/bin/env bash
# Tests for `pickup seed --from SCOPE` (confidential-reach S5): the one write out of a confidential scope,
# reviewed first by aurora's scope-pass (its scan, then the gate's scope.brief judge). A scratch HOME,
# config dir and registry, every name made up: `node` is confidential (node-knowledge, its word list
# naming PLUMWORD, and sec), `else` another confidential scope (other-conf), `pub` open (demo, the target);
# vlt is the vault and tenantrepo a tenant's. `claude` and `dispatch` are stand-ins. No network.
#   bash modules/wharf-runs/tests/test_seed_from.sh
set -u
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); T="$(cd "$T" && pwd -P)"; trap '[ -n "${KEEP:-}" ] || rm -rf "$T"' EXIT; [ -n "${KEEP:-}" ] && echo "scratch $T"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
fails=0
check() { if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; fails=$((fails+1)); fi; }
has()   { if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -30; fails=$((fails+1)); fi; }
hasnt() { if [ ! -f "$1" ]; then echo "  FAIL $3: no file $1 to read"; fails=$((fails+1)); elif grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -30; fails=$((fails+1)); else echo "  ok   $3"; fi; }

export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"   # PyYAML for the blueprint, as test_pickup
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(GATE_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(WEEKLY[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset PICKUP_NO_START PICKUP_NO_LAUNCH GH_TOKEN GITHUB_TOKEN VSCODE_PID TENANTS_FILE ASK_GH_API REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED REGATTA_DOOR   # the CLAUDE* pattern misses these (AGENTS.md's trap); a dispatched check run read every override case as unattended
export HOME="$T/u" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$T/gitconfig"
printf '[user]\n\tname = Test\n\temail = test\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"   # an address-free identity: the publish gate
export PICKUP_HOST=laptop PICKUP_SSH=/usr/bin/false PICKUP_PRS="$T/prs.json" PICKUP_VSCODE_WINDOW=1 PICKUP_VSCODE_CLI="$T/no-code"
export CLAUDE_CODE_ENTRYPOINT=cli CLAUDE_CODE_SESSION_ID=abcdef12-0000-4000-8000-000000000001
export CLAUDE_REPOS_JSON="$T/repos.json" ACCOUNTS_FILE="$T/accounts.json"
export GATE_TABLE="$T/models.json" GATE_LOG="$T/gate.jsonl" JEV_LOG="$T/jev.jsonl" CLAUDE_BIN="$T/claude" PICKUP_DISPATCH="$T/dispatch"
echo '[]' > "$PICKUP_PRS"
P="$T/u/projects"; mkdir -p "$P" "$T/u/.claude/projects" "$T/u/.claude/sessions"
repo() {  # repo <name> [workflow]: a git repo on main; with workflow, on the worktree workflow
  mkdir -p "$P/$1"; git -C "$P/$1" init -q
  [ -n "${2:-}" ] && { mkdir -p "$P/$1/.claude"; echo '{"checkpoint": true, "main": "main"}' > "$P/$1/.claude/workflow.json"; }
  git -C "$P/$1" add -A; git -C "$P/$1" commit -q --allow-empty -m init
}
repo node-knowledge workflow; repo sec workflow; repo other-conf workflow; repo vlt workflow; repo tenantrepo workflow
repo demo workflow
printf -- '# Test repository\n' > "$P/demo/AGENTS.md"; git -C "$P/demo" add -A; git -C "$P/demo" commit -qm contract
git init -q --bare "$T/origin.git"; git -C "$P/demo" remote add origin "$T/origin.git"; git -C "$P/demo" push -q origin main
printf '# the node'"'"'s own names\nPLUMWORD\n' > "$P/node-knowledge/.claude/words.txt"
cat > "$CLAUDE_REPOS_JSON" <<'EOF'
{"repos": {"node-knowledge": {}, "sec": {}, "other-conf": {}, "demo": {}, "vlt": {}, "tenantrepo": {}},
 "scopes": {"node": {"repos": ["node-knowledge", "sec"], "confidential": true},
            "else": {"repos": ["other-conf"], "confidential": true},
            "pub": {"repos": ["demo"]}}}
EOF
mkdir -p "$(cfg_own lighthouse)"; echo vlt > "$(cfg_own lighthouse/vault)"
printf '{"accounts": [{"label": "main", "home": "%s/.claude", "primary": true}], "tenants": {"own": {"repos": ["tenantrepo"]}}}\n' "$HOME" > "$ACCOUNTS_FILE"
cat > "$GATE_TABLE" <<'EOF'
{"defaults": {"claude": {"model": "opus"}},
 "sites": {"scope.brief": {"kind": "classify", "provider": "claude", "model": "sonnet"}}}
EOF
# the judge's stand-in: leak when the text says Larkspur (a made-up client's city), else clean
cat > "$T/claude" <<'EOF'
#!/bin/sh
in=$(cat); echo call >> "$(dirname "$0")/claude.calls"; printf '%s\n' "$in" > "$(dirname "$0")/claude.last"
case "$in" in *Larkspur*) v=leak; why="names the Larkspur depot";; *) v=clean; why="a generic engineering task";; esac
# {label, reason} when the schema asks a reason (scope-pass does since scope-judge-override), else a bare label
case " $* " in
  *'"reason"'*) printf '{"type": "result", "is_error": false, "total_cost_usd": 0.004, "structured_output": {"text": {"label": "%s", "reason": "%s"}}}\n' "$v" "$why" ;;
  *) printf '{"type": "result", "is_error": false, "total_cost_usd": 0.004, "structured_output": {"text": "%s"}}\n' "$v" ;;
esac
EOF
cat > "$T/dispatch" <<'EOF'
#!/bin/sh
echo "dispatch $*" >> "$(dirname "$0")/dispatch.calls"
echo "started: run · demo"
EOF
chmod +x "$T/claude" "$T/dispatch"
TODAY=$(date +%F)
NM="confidential:$(printf node | shasum -a 256 | cut -c1-8)"   # the core's scope_marker("node")
S() { (cd "${CWD:-$P/node-knowledge}" && python3 "$B/pickup" seed "$@" --no-fetch) > "$T/out" 2>&1; echo $?; }
nothing() {  # nothing <topic>: no branch, no loose object added since the mark, no review
  local n; n=$(git -C "$P/demo" count-objects | cut -d' ' -f1)
  [ "$n" = "$OBJ" ] && ! git -C "$P/demo" show-ref -q --verify "refs/heads/claude/laptop/$TODAY-$1" && echo none || echo "written ($n objects, was $OBJ)"
}
mark() { OBJ=$(git -C "$P/demo" count-objects | cut -d' ' -f1); : > "$T/claude.calls"; : > "$T/dispatch.calls"; }
brief() { printf '# %s — handoff\nTask: add a retry to the uploader\nTier: Opus 5.5 high\nWhy: %s\nStart here: bin/upload\nDone means: a test\nNot this: c\n' "$1" "$2" > "$T/$1.md"; }
brief clean "the nightly job drops a file now and then"

echo "refusals before anything is read or written"
mark
check "$(CWD="$P/demo" S alpha --from node --repo "$P/demo" --file "$T/clean.md")" 1 "a cwd outside the scope: refused"
has "$T/out" "is not in scope node: --from names the scope it runs in" "  naming why"
check "$(S alpha --from pub --repo "$P/demo" --file "$T/clean.md")" 1 "an open scope: refused"
has "$T/out" "scope pub is not confidential" "  an open scope's seed needs no --from"
check "$(S alpha --from nope --repo "$P/demo" --file "$T/clean.md")" 1 "an unknown scope: refused"
check "$(S alpha --from node --file "$T/clean.md")" 1 "no --repo: refused"
has "$T/out" "--from takes --repo" "  the target is named, never the cwd's repo"
check "$(S alpha --from node --repo "$P/sec" --file "$T/clean.md")" 1 "a target in the same confidential scope: refused"
has "$T/out" "sec is in confidential scope node" "  naming it"
check "$(S alpha --from node --repo "$P/other-conf" --file "$T/clean.md")" 1 "a target in another confidential scope: refused"
has "$T/out" "other-conf is in confidential scope else" "  naming it"
check "$(S alpha --from node --repo "$P/vlt" --file "$T/clean.md")" 1 "the owner's vault: refused"
has "$T/out" "vlt is the owner's vault" "  naming it"
check "$(S alpha --from node --repo "$P/tenantrepo" --file "$T/clean.md")" 1 "a tenant's repo: refused"
has "$T/out" "tenantrepo is tenant own's repo" "  naming the tenant"
check "$(S alpha --from node --repo "$P/demo" --file "$T/clean.md" --start)" 1 "--start: refused (dispatch or nothing)"
# S6's third landing review, item 5: a --note would ride with the run unreviewed, and dispatch refuses it for
# good; seed takes none, so it is refused before the seed is written or pushed (the check below: nothing)
check "$(S alpha --from node --repo "$P/demo" --file "$T/clean.md" --note "context")" 2 "--note: refused at the arguments, before anything is written"
has "$T/out" "unrecognized arguments: --note" "  seed takes no --note"
echo '{"accounts": [' > "$T/torn-accounts.json"
check "$(ACCOUNTS_FILE="$T/torn-accounts.json" S alpha --from node --repo "$P/demo" --file "$T/clean.md")" 1 "tenancy that will not read: refused (fails closed)"
has "$T/out" "could not say whether demo is a tenant's" "  saying so"
head -c 40 "$CLAUDE_REPOS_JSON" > "$T/torn.json"
check "$(CLAUDE_REPOS_JSON="$T/torn.json" S alpha --from node --repo "$P/demo" --file "$T/clean.md")" 1 "a torn registry: refused"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing alpha)" "0 none" "  no judge called, nothing written"

echo "the review: the scan, then the judge, before any write"
brief named "PLUMWORD asked for it"
mark; check "$(S beta --from node --repo "$P/demo" --file "$T/named.md")" 1 "a brief naming the node's word: refused"
has "$T/out" "the brief names confidential scope node" "  by the scan"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing beta)" "0 none" "  no judge, nothing written"
mark; check "$(S plumword-fix --from node --repo "$P/demo" --file "$T/clean.md")" 1 "a topic naming the node's word: refused (the branch name leaves too)"
check "$(nothing plumword-fix)" "none" "  nothing written"
brief own "the node asked for it"
mark; check "$(S theta --from node --repo "$P/demo" --file "$T/own.md")" 1 "a brief naming the scope itself: refused (S5's landing review)"
has "$T/out" "its own name, in the brief or the topic" "  before the bundle is built"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing theta)" "0 none" "  no judge, nothing written"
mark; check "$(S node-fix --from node --repo "$P/demo" --file "$T/clean.md")" 1 "a topic naming the scope: refused"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing node-fix)" "0 none" "  no judge, nothing written"
brief leaky "the Larkspur depot drops a file now and then"
mark; check "$(S gamma --from node --repo "$P/demo" --file "$T/leaky.md")" 1 "a brief the scan passes and the judge calls a leak: refused"
has "$T/out" "judged a leak by the gate's scope.brief judge" "  by the judge"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing gamma)" "1 none" "  one judge call, nothing written"
printf '{"sites": {"other.site": {"kind": "classify", "provider": "off"}}}\n' > "$T/no-row.json"
mark; check "$(GATE_TABLE="$T/no-row.json" S delta --from node --repo "$P/demo" --file "$T/clean.md")" 1 "no scope.brief row: refused, never a pass"
has "$T/out" "could not be judged" "  saying the judge could not tell"
check "$(nothing delta)" "none" "  nothing written"

echo "a clean brief: seeded with its review, started with its origin"
mark; check "$(S epsilon --from node --repo "$P/demo" --file "$T/clean.md" --dry-run)" 0 "--dry-run: reviewed, then says what it would do"
has "$T/out" "and docs/handoff/$TODAY-epsilon.review" "  naming the review"
has "$T/out" "a seed out of a confidential scope routes nothing" "  and routing nothing: keel would read the brief before its review (routed comments S2 beside S5)"
check "$(nothing epsilon)" "none" "  nothing written"
SN=claude/laptop/$TODAY-epsilon
mark; check "$(S epsilon --from node --repo "$P/demo" --file "$T/clean.md")" 0 "seed --from: exit 0"
has "$T/out" "reviewed: the brief leaving node is clean" "  reviewed first"
check "$(git -C "$P/demo" diff --name-only main $SN | tr '\n' ' ')" "docs/blueprints/$TODAY-epsilon.md docs/handoff/$TODAY-epsilon.md docs/handoff/$TODAY-epsilon.review " \
  "  one commit: the brief, its review and its blueprint"
git -C "$P/demo" show "$SN:docs/handoff/$TODAY-epsilon.review" > "$T/review.json"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["origin"], d["scan"], d["judge"], d["site"], d["provider"], d["model"], d["cost_usd"], bool(d["time"]))' "$T/review.json")" \
  "$NM clean clean scope.brief claude sonnet 0.004 True" "  the review: origin as the scope's marker, both verdicts, site, provider, model, cost, time"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["sha256"])' "$T/review.json")" \
  "$(git -C "$P/demo" show "$SN:docs/handoff/$TODAY-epsilon.md" | shasum -a 256 | cut -d' ' -f1)" "  its sha256 is the committed brief's"
git -C "$P/demo" log -1 --format=%B $SN > "$T/msg"
has "$T/msg" "Seeded-By: $NM/abcdef12 on laptop" "  Seeded-By carries the scope's marker"
hasnt "$T/msg" "node" "  never the scope's name, nor the node's repo"
check "$(git -C "$P/demo" grep -i -l node $SN -- docs | wc -l | tr -d ' ') $(git -C "$P/demo" grep -l retry $SN -- docs | wc -l | tr -d ' ')" "0 2" \
  "  no file of the seed names it either (the brief and blueprint found by a word they hold)"
has "$T/claude.last" "Branch: $SN" "  the judge read the branch name"
has "$T/claude.last" "Seeded-By: $NM/abcdef12 on laptop" "  and the Seeded-By line as sent"
check "$(git -C "$P/demo" rev-parse origin/$SN)" "$(git -C "$P/demo" rev-parse $SN)" "  pushed"
has "$T/dispatch.calls" "dispatch $SN --repo $P/demo --next --origin $NM" "  started by dispatch --next with the marker as --origin"
hasnt "$T/out" "vscode://" "  no tab"
(cd "$P/demo" && python3 "$B/pickup" show epsilon --no-fetch) > "$T/show" 2>&1
has "$T/show" "brief docs/handoff/$TODAY-epsilon.md" "  pickup reads the .md as the seed's brief, never the .review"
# confidential-reach S6: the review the verb wrote is the one dispatch's gate reads (the core's spawn_gate,
# spawn_review_ok), judged from the caller's directory as dispatch judges it
cat > "$T/gate.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import core_path
core_path.require()
import common
repo, ref, cwd, origin = sys.argv[2:6]
why, mark = common.spawn_gate(repo, ref, cwd, origin or None)[:2]
print("refused: %s" % why if why else "ok %s" % mark)
PY
gate() { python3 "$T/gate.py" "$B/../lib" "$P/demo" "$1" "${2:-$P/node-knowledge}" "${3:-}"; }
check "$(gate "$SN")" "ok $NM" "S6: the seed the verb wrote passes dispatch's gate from inside the node, its origin the review's marker"
check "$(gate "$SN" "$P/demo")" "ok $NM" "  and from an open caller (a --next of the spawned run)"
EM="confidential:$(printf else | shasum -a 256 | cut -c1-8)"
check "$(gate "$SN" "" "$EM")" "refused: its review's origin $NM is not the origin given ($EM)" "  an --origin other than its review's: refused"
check "$(gate main)" "refused: its seed carries no docs/handoff/*.review of its own topic: the brief was never reviewed on its way out" \
  "  an unreviewed branch asked from inside the node: refused (G2)"
check "$(gate main "$P/demo")" "ok None" "  the same branch from an open caller is an open run"
check "$(gate main "$P/sec")" "refused: its seed carries no docs/handoff/*.review of its own topic: the brief was never reviewed on its way out" \
  "  from the scope's other repo too: every checkout of the scope is inside it"
# A git read that fails is no verdict on the review: the core's _git_out answers None for a timeout as for a
# missing blob, and on a loaded Mac a sound seed was refused for good, "does not read as a review" (cr-s2-node,
# 2026-11-14). The first N cat-file reads of a path ending SUFFIX time out, or with HOW exit128, exit 128 as git
# does for a listed blob this clone lacks.
cat > "$T/gate_slow.py" <<'PY'
import subprocess, sys
sys.path.insert(0, sys.argv[1])
import core_path
core_path.require()
import common
repo, ref, cwd, suffix, n = sys.argv[2:7]
how = sys.argv[7] if len(sys.argv) > 7 else "timeout"
left = {"n": int(n)}
real = subprocess.run
def flaky(argv, *a, **k):
    if argv[:1] == ["git"] and argv[3:5] == ["cat-file", "blob"] and argv[-1].endswith(suffix) and left["n"] > 0:
        left["n"] -= 1
        if how == "exit128":
            return subprocess.CompletedProcess(argv, 128, b"", b"fatal: unable to read")
        raise subprocess.TimeoutExpired(argv, 30)
    return real(argv, *a, **k)
common.subprocess.run = flaky
v = common.spawn_gate(repo, ref, cwd)
print("refused (%s): %s" % ("final" if v.final else "for now", v.why) if v.why else "ok %s" % v.mark)
PY
slow() { python3 "$T/gate_slow.py" "$B/../lib" "$P/demo" "$SN" "$P/node-knowledge" "$1" "$2" "${3:-timeout}"; }
check "$(slow .review 1)" "ok $NM" "S6: a review read that fails once is tried again, and passes"
check "$(slow .review 2)" "refused (for now): git could not read docs/handoff/$TODAY-epsilon.review here (git cat-file timed out, twice), so its review cannot be judged yet" \
  "  one that fails twice: refused for now, never 'does not read as a review' for good"
check "$(slow epsilon.md 2)" "refused (for now): git could not read docs/handoff/$TODAY-epsilon.md here (git cat-file timed out, twice), so whether docs/handoff/$TODAY-epsilon.review vouches for it cannot be judged yet" \
  "  a brief read that fails twice: refused for now, never 'the seed does not carry' it"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common._git_blob(sys.argv[2], sys.argv[3], "docs/handoff/none.review"), common._git_blob(sys.argv[2], sys.argv[3], "docs")[1])' "$B/../lib" "$P/demo" "$SN")" \
  "(None, True, '') True" "  a path the seed's tree lacks, or holds as a folder, is absent: the final refusals stay"
check "$(slow .review 2 exit128)" "refused (for now): git could not read docs/handoff/$TODAY-epsilon.review here (git cat-file exit 128, twice), so its review cannot be judged yet" \
  "  a listed blob git will not give (exit 128) is said as such, never 'timed out'"
mkdir -p "$P/demo/docs"   # an empty folder: git sees nothing new in the fixture
check "$(python3 "$T/gate.py" "$B/../lib" "$P/demo/docs" "$SN" "$P/demo" "")" "ok $NM" \
  "  a repo named by a subfolder lists its review from the tree's root: never an open run without its origin"
git -C "$P/demo" branch -q "$SN-fix" "$SN"
git -C "$P/demo" commit-tree -p "$SN" -m "fix round" "$(GIT_INDEX_FILE="$T/fix.idx" sh -c 'git -C "$1" read-tree "$2" && printf "a later brief\n" | git -C "$1" hash-object -w --stdin | xargs -I{} git -C "$1" update-index --add --cacheinfo 100644,{},docs/handoff/2099-01-01-epsilon.md && git -C "$1" write-tree' _ "$P/demo" "$SN")" > "$T/fix.sha"
git -C "$P/demo" update-ref "refs/heads/$SN-fix" "$(cat "$T/fix.sha")"
check "$(python3 "$T/gate.py" "$B/../lib" "$P/demo" "$SN-fix" "$P/demo" "") | $(python3 "$T/gate.py" "$B/../lib" "$P/demo/docs" "$SN-fix" "$P/demo" "")" "ok $NM | ok $NM" \
  "  a later fix-round brief at the tip: the seed is found from a subfolder too (its log reads paths from the root), never a final refusal"
# The listing and the history the gate reads first (spawn-gate-lstree): a git command that times out N times
# (CMD: ls-tree, log) is no "no review here". From inside the node that was a refusal for good; from an open
# caller the seed's review went unseen and its run passed as an open one, with no origin marker.
cat > "$T/gate_unread.py" <<'PY'
import subprocess, sys
sys.path.insert(0, sys.argv[1])
import core_path
core_path.require()
import common
repo, ref, cwd, cmd, n = sys.argv[2:7]
left = {"n": int(n)}
real = subprocess.run
def stalled(argv, *a, **k):
    if argv[:1] == ["git"] and argv[3:4] == [cmd] and left["n"] > 0:
        left["n"] -= 1
        raise subprocess.TimeoutExpired(argv, 30)
    return real(argv, *a, **k)
common.subprocess.run = stalled
v = common.spawn_gate(repo, ref, cwd)
print("refused (%s): %s" % ("final" if v.final else "for now", v.why) if v.why else "ok %s" % v.mark)
PY
unread() { python3 "$T/gate_unread.py" "$B/../lib" "$P/demo" "${4:-$SN}" "$1" "$2" "$3"; }
UW="git could not read the branch here (git ls-tree timed out, twice), so whether it carries a review cannot be judged yet"
check "$(unread "$P/node-knowledge" ls-tree 99)" "refused (for now): $UW" \
  "spawn-gate-lstree: a listing that times out, asked from inside the node: refused for now, never 'carries no review' for good"
check "$(unread "$P/demo" ls-tree 99)" "refused (for now): $UW" \
  "  from an open caller: refused for now, never an open run without its origin"
check "$(unread "$P/demo" ls-tree 1) | $(unread "$P/node-knowledge" ls-tree 1)" "ok $NM | ok $NM" \
  "  a listing that times out once is tried again: the seed passes, its origin read from either caller"
check "$(unread "$P/demo" log 99)" "refused (for now): git could not read the branch here (git log timed out, twice), so whether it carries a review cannot be judged yet" \
  "  the seed's history read (seed_commit) that times out, from an open caller: refused for now"
check "$(unread "$P/demo" ls-tree 0 main) | $(unread "$P/demo" ls-tree 99 main)" "ok None | refused (for now): $UW" \
  "  an unreviewed branch from an open caller: open with no stall, and refused for now on one, as a review there could count"
mark; check "$(S zeta --from node --repo "$P/demo" --file "$T/clean.md" --no-start)" 0 "--no-start: seeded"
has "$T/out" "--next --repo $P/demo --origin $NM" "  the start line carries the marker"
check "$(wc -l < "$T/dispatch.calls" | tr -d ' ')" 0 "  and nothing started"
check "$(cd "$P/demo" && python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("pk", sys.argv[1]).load_module(); from pathlib import Path; print(m.branch_origin(Path(sys.argv[2]), {"name": sys.argv[3], "local": True}))' "$B/pickup" "$P/demo" "$SN")" "$NM" \
  "every start path reads the origin back from the branch's .review (S5's landing re-review)"
check "$(cd "$P/demo" && python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("pk", sys.argv[1]).load_module(); from pathlib import Path; print(m.branch_origin(Path(sys.argv[2]), {"name": "main", "local": True}))' "$B/pickup" "$P/demo")" "None" \
  "  a branch with no .review has none"
rm "$P/demo/AGENTS.md"; git -C "$P/demo" commit -qam "no contract"
cp "$P/demo/.claude/workflow.json" "$T/demo-workflow.json"
printf '{"checkpoint": false}\n' > "$P/demo/.claude/workflow.json"
mark; check "$(S eta --from node --repo "$P/demo" --file "$T/clean.md")" 1 "a repo dispatch does not take: refused before any write (its seed could never start)"
has "$T/out" "dispatch does not take demo" "  saying so"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing eta)" "0 none" "  no judge, nothing written"
cp "$T/demo-workflow.json" "$P/demo/.claude/workflow.json"
mark; check "$(S eta --from node --repo "$P/demo" --file "$T/clean.md" --no-start)" 0 "the workflow restored with no contract file: seeded"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" 1 "  the contract-free seed still passes the brief judge"
has "$T/out" "--next --repo $P/demo --origin $NM" "  its start line keeps the origin marker"
printf -- '# Test repository\n' > "$P/demo/AGENTS.md"; git -C "$P/demo" add -A; git -C "$P/demo" commit -qm contract

echo "the judge's reason, and the owner's override of its leak (scope-judge-override)"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["reason"])' "$T/review.json")" "a generic engineering task" \
  "a clean seed's review carries the judge's reason"
mark; check "$(S gamma --from node --repo "$P/demo" --file "$T/leaky.md")" 1 "a leak without the owner's word: refused as before"
has "$T/out" "judged a leak by the gate's scope.brief judge: names the Larkspur depot — nothing seeded" "  the refusal names the judge's reason"
has "$T/out" "saying \"override\" lets \`--override\` pass it (the scan stays a hard stop)" "  and how the owner passes it"
HD=$HOME; OV="$HD/Library/Caches/run-seed/overrule"; OM="$OV/$CLAUDE_CODE_SESSION_ID"
mark; check "$(S gamma --from node --repo "$P/demo" --file "$T/leaky.md" --override)" 1 "--override with no overrule mark: refused (an agent's flag alone)"
has "$T/out" "this session has none" "  naming the missing word"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing gamma)" "0 none" "  before the judge is asked: no call, nothing written"
mark; check "$(CWD="$P/demo" S gamma --repo "$P/demo" --file "$T/leaky.md" --override)" 1 "--override without --from: refused"
has "$T/out" "--override is for --from" "  saying so"
mkdir -p "$OV"; : > "$OM"; touch -t 202001010000 "$OM"
mark; check "$(S gamma --from node --repo "$P/demo" --file "$T/leaky.md" --override)" 1 "a mark from a turn long gone: refused"
check "$(nothing gamma)" "none" "  nothing written"
python3 -c 'import json, os, sys; at = json.load(open(sys.argv[1] + ".leak"))["at"]; os.utime(sys.argv[1], (at - 60, at - 60))' "$OM"
mark; check "$(S gamma --from node --repo "$P/demo" --file "$T/leaky.md" --override)" 1 "a word said before the leak it would answer: refused (the landing review)"
has "$T/out" "came before any leak it could answer" "  naming why"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing gamma)" "0 none" "  before the judge is asked"
: > "$OM"
mark; check "$(CLAUDE_UNATTENDED=1 S gamma --from node --repo "$P/demo" --file "$T/leaky.md" --override)" 1 "an unattended run, a mark present: refused"
has "$T/out" "an unattended run (CLAUDE_UNATTENDED=1) never has it" "  never the owner's word"
mark; check "$(S beta --from node --repo "$P/demo" --file "$T/named.md" --override)" 1 "a scan hit with the owner's word: refused, the scan is never overruled"
has "$T/out" "the brief names confidential scope node" "  by the scan"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing beta) $([ -f "$OM" ] && echo kept)" "0 none kept" "  no judge, nothing written, the mark not spent"
mark; check "$(GATE_TABLE="$T/no-row.json" S delta --from node --repo "$P/demo" --file "$T/clean.md" --override)" 1 "a judge that could not tell, with the owner's word: refused"
has "$T/out" "could not be judged" "  no judgment is no pass, override or not"
check "$(nothing delta) $([ -f "$OM" ] && echo kept)" "none kept" "  nothing written, the mark kept"
brief leaky3 "the Larkspur depot drops another file"
mark; check "$(S gamma3 --from node --repo "$P/demo" --file "$T/leaky3.md")" 1 "another brief's leak, refused: its bytes become the leak on record"
: > "$OM"
mark; check "$(S gamma --from node --repo "$P/demo" --file "$T/leaky.md" --override)" 1 "the owner's word for that leak passes no other brief's"
has "$T/out" "answered another brief's leak (its bytes differ)" "  naming why"
check "$(nothing gamma) $([ -f "$OM" ] && echo kept)" "none kept" "  nothing written, the mark kept"
mark; check "$(S gamma --from node --repo "$P/demo" --file "$T/leaky.md")" 1 "the leak refused again: its bytes on record"
: > "$OM"
GN=claude/laptop/$TODAY-gamma
mark; check "$(S gamma --from node --repo "$P/demo" --file "$T/leaky.md" --override --no-start)" 0 "a leak with the owner's word this turn: seeded"
has "$T/out" "the gate's judge said leak, passed on $(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.OWNER_NAME or "the owner")' "$B/../lib")'s word" "  saying the owner passed it"
git -C "$P/demo" show "$GN:docs/handoff/$TODAY-gamma.review" > "$T/greview.json"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["scan"], d["judge"], d["override"], d["reason"])' "$T/greview.json")" \
  "clean leak owner names the Larkspur depot" "  its review: scan clean, judge leak, override owner, the judge's reason"
check "$([ -f "$OM" ] && echo kept || echo spent) $([ -f "$OM.leak" ] && echo kept || echo spent)" "spent spent" "  the mark and its leak record spent: one word, one seed"
check "$(gate "$GN")" "ok $NM" "  dispatch's gate takes the owner's override as it takes a clean judge"
# override-intent S1 (the owner's D1-E): the gate's pass says it rests on the owner's override, and the start site's
# notice names it once, through helm's logbook road (a stand-in API here), with no reason and no brief in it
cat > "$T/ov.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import core_path
core_path.require()
import common
repo, ref, cwd, act = sys.argv[2:6]
v = common.spawn_gate(repo, ref, cwd, None)
if act == "verdict":
    print(v.why or "pass", (v.override or {}).get("code"), (v.override or {}).get("seed"))
else:
    print(common.override_notice(repo, v.override, None, "dispatch") if v.override else "no override")
PY
ov() { python3 "$T/ov.py" "$B/../lib" "$P/demo" "$1" "${3:-$P/node-knowledge}" "$2"; }
GC=$(python3 -c 'import json, sys; h = json.load(open(sys.argv[1]))["judged_sha256"]; print(h[:4] + "-" + h[4:8])' "$T/greview.json")
check "$(ov "$GN" verdict)" "pass $GC $(git -C "$P/demo" rev-parse "$GN")" "  the verdict says the pass rests on the owner's override: the judged hash's code and the seed"
check "$(ov "$SN" verdict)" "pass None None" "  a clean judge's pass carries none"
check "$(ov "$GN" notice)" "override notice $GC: not filed (no helm/logbook-repo value in the config dir); owed, filed again later" "  no logbook here: not filed, said, the start goes on"
owed() { python3 -c 'import json, sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common
try:
    print(" ".join(sorted(json.load(open(common.LOG_DIR / "override-owed.json")))) or "none")
except OSError:
    print("none")' "$B/../lib"; }
check "$(owed)" "$GC" "  and owed on this host: filed again by the daily read, its branch gone or not"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.override_notice(sys.argv[2], {"code": "7f3a-91c2"}, "b", "dispatch", dry=True))' "$B/../lib" "$P/demo")" \
  "override notice 7f3a-91c2: a dry run files nothing (a real start names it to the owner once)" "  a dry run (dispatch --dry-run, council run --check) files nothing"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common
a = common.override_key({"judged_sha256": "n/a", "sha256": "n/a", "x": 1}); b = common.override_key({"judged_sha256": "n/a", "sha256": "n/a", "x": 2})
print(common.override_key({"judged_sha256": "n/a", "sha256": "0123abcd" + "0" * 56}), a != b, len(a))' "$B/../lib")" "0123-abcd True 9" \
  "  a judged hash that will not read: the brief's hash, else the review's own bytes, never one shared key"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.override_notice(sys.argv[2], {"code": "1111-2222", "codes": ["1111-2222", "3333-4444"]}, "b", "dispatch", dry=True))' "$B/../lib" "$P/demo")" \
  "override notice 1111-2222: a dry run files nothing (a real start names it to the owner once); override notice 3333-4444: a dry run files nothing (a real start names it to the owner once)" \
  "  a seed carrying two override reviews: a notice for each code"
cat > "$T/gh" <<'PY'
#!/usr/bin/env python3
import json, os, sys
d = os.path.dirname(os.path.abspath(__file__))
method, path, body = sys.argv[3], sys.argv[4], sys.stdin.read()
open(os.path.join(d, "gh.calls"), "a").write("%s %s\n" % (method, path))
if method == "GET" and path.startswith("/repos/acme/logbook/issues?state=all&labels=override"):
    import time; time.sleep(0.3); print("[]")   # slow, so threads that do not wait for each other all post
elif method == "POST" and path == "/repos/acme/logbook/issues":
    open(os.path.join(d, "gh.posted"), "a").write(json.dumps(json.loads(body)) + "\n")
    print(json.dumps({"number": 3}))
else:
    sys.stderr.write("HTTP 404\n"); sys.exit(1)
PY
chmod +x "$T/gh"; mkdir -p "$(cfg_own helm)"; echo acme/logbook > "$(cfg_own helm/logbook-repo)"; echo @sam-test > "$(cfg_own helm/mention)"
check "$(ASK_GH_API="$T/gh" ov "$GN" notice)" "override notice $GC: filed, logbook issue #3" "  with a logbook: filed once, keyed by its code"
check "$(owed)" "none" "  filed: no longer owed"
python3 -c 'import json, sys; d = json.loads(open(sys.argv[1]).readline()); print(d["title"]); print(d["labels"]); print(d["body"])' "$T/gh.posted" > "$T/notice"
has "$T/notice" "override $GC: passed on the owner's word — demo $GN" "  its title: the code first, the open repo, the branch"
has "$T/notice" "['override']" "  label override"
has "$T/notice" "@sam-test" "  led by helm/mention: a phone push"
has "$T/notice" "override passed on your word — demo $GN, code $GC, seeded " "  the notice's text, as the design words it"
has "$T/notice" "Not yours: the branch is on origin." "  and what a notice the owner did not ask for means"
hasnt "$T/notice" "Larkspur" "  never the judge's reason (R14)"
hasnt "$T/notice" "Task: add a retry" "  never the brief's text (R14)"
check "$(ASK_GH_API="$T/gh" ov "$GN" notice) $(grep -c POST "$T/gh.calls")" "override notice $GC: named already (#3) 1" "  the next gate's pass: the local record names it, nothing filed twice"
check "$(ASK_GH_API="$T/gh" ov "$GN" notice "$P/demo") $(grep -c . "$T/gh.posted")" "override notice $GC: named already (#3) 1" "  and from an open caller (a --next of the spawned run)"
# council's arms judge in threads at once: one filing, every thread the same answer (the core's memo and lock)
mv "$T/gh.posted" "$T/gh.posted1"   # a code no record holds yet
check "$(ASK_GH_API="$T/gh" python3 -c 'import sys, threading; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common
out = []
ts = [threading.Thread(target=lambda: out.append(common.override_notice(sys.argv[2], {"code": "aaaa-bbbb"}, "b", "council"))) for _ in range(3)]
[t.start() for t in ts]; [t.join() for t in ts]
print(len(set(out)), out[0])' "$B/../lib" "$P/demo") $(grep -c . "$T/gh.posted")" "1 override notice aaaa-bbbb: filed, logbook issue #3 1" \
  "  three threads on one code: one issue, one answer"
for site in "$B/dispatch" "$B/dispatch-queue" "$B/harness" "$B/../../wharf/bin/council"; do
  check "$(grep -c 'override_notice(' "$site")" 1 "  $(basename "$site") files the notice where its spawn gate passed"
done
check "$(cd "$T" && mkdir -p acme/slugdir && ASK_GH_API="$T/gh" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common
print(common.override_notice("acme/slugdir", {"code": "5555-6666"}, "claude/x/2026-11-20-t", "the daily read"))' "$B/../lib" >/dev/null; tail -1 "$T/gh.posted" | python3 -c 'import json, sys; print(json.loads(sys.stdin.read())["title"])')" \
  "override 5555-6666: passed on the owner's word — acme/slugdir claude/x/2026-11-20-t" "  a GitHub slug is never read as a folder the caller stands in"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common
def boom(*a): raise KeyError("x")
common._ov_file = boom
print(common.override_notice("acme/demo", {"code": "7777-8888"}, "b", "dispatch"))' "$B/../lib") $(owed)" \
  "override notice 7777-8888: not filed (KeyError); owed, filed again later 7777-8888" "  a notice whose filing raised: said, and owed"
rm -f "$(cfg_own helm/mention)"
check "$(ASK_GH_API="$T/gh" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common
print(common.override_notice("acme/demo", {"code": "9999-0000"}, "b", "dispatch"))' "$B/../lib")" \
  "override notice 9999-0000: not filed (no helm/mention value: a notice with no mention pushes nothing); owed, filed again later" \
  "  a logbook but no mention: nothing filed (it would push nothing and count as named), owed"
# the fix round (round 3's S3s): a code filed already answers from the local record, keys or none
check "$(ASK_GH_API="$T/gh" ov "$GN" notice) $(owed)" "override notice $GC: named already (#3) 7777-8888 9999-0000" \
  "  a code on this host's record with helm/mention gone since: named already, never owed again"
echo @sam-test > "$(cfg_own helm/mention)"
ovn() { (cd "$1" && ASK_GH_API="$T/gh" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common
print(common.override_notice(sys.argv[2], {"code": sys.argv[3], "seed": sys.argv[4] or None}, None, "dispatch"))' "$B/../lib" "$2" "$3" "${4:-}"); }
lastitle() { tail -1 "$T/gh.posted" | python3 -c 'import json, sys; print(json.loads(sys.stdin.read())["title"])'; }
check "$(ovn "$P/demo" . abab-0001 >/dev/null; lastitle)" "override abab-0001: passed on the owner's word — demo (no branch)" \
  "  a relative checkout path (.): read as that checkout, never a repo named '.'"
check "$(ovn "$T" no-such-folder abab-0002)" "override notice abab-0002: not filed (no repo to name)" "  a relative name that is no folder and no owner/name: nothing to name"
BR="$T/brrepo"; git init -q "$BR"; git -C "$BR" commit -q --allow-empty -m base
git -C "$BR" checkout -q -b claude/x/2026-11-21-moved; git -C "$BR" commit -q --allow-empty -m seed; SEED=$(git -C "$BR" rev-parse HEAD)
git -C "$BR" commit -q --allow-empty -m "after the seed"; git -C "$BR" checkout -q main
check "$(ovn "$BR" "$BR" abab-0003 "$SEED" >/dev/null; lastitle)" "override abab-0003: passed on the owner's word — brrepo claude/x/2026-11-21-moved" \
  "  no branch passed and the tip moved past the seed: the one branch holding it is named"
git -C "$BR" branch claude/x/2026-11-21-other "$SEED"
check "$(ovn "$BR" "$BR" abab-0004 "$SEED" >/dev/null; lastitle)" "override abab-0004: passed on the owner's word — brrepo (no branch)" \
  "  two branches holding the seed: neither is guessed"
# a checkout with no GitHub origin is owed by its path, which a retry reads back; an entry nothing names is dropped
oweds() { python3 -c 'import json, sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common
try:
    d = json.load(open(common.LOG_DIR / "override-owed.json"))
except OSError:
    d = {}
print(d.get(sys.argv[2], {}).get("repo", "none"))' "$B/../lib" "$1"; }
rm -f "$(cfg_own helm/mention)"
ovn "$BR" "$BR" abab-0005 >/dev/null
check "$(oweds abab-0005)" "$BR" "  a checkout with no GitHub origin, not filed: owed by its path, never by its folder name"
echo @sam-test > "$(cfg_own helm/mention)"
python3 -c 'import json, sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common
p = common.LOG_DIR / "override-owed.json"; d = json.load(open(p)); d["dead-0006"] = {"repo": "demo", "branch": "", "names": [], "at": 0}
json.dump(d, open(p, "w"))' "$B/../lib"
rt=$(cd / && ASK_GH_API="$T/gh" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common
print("\n".join(common._ov_retry_owed(100)))' "$B/../lib")
check "$(printf '%s\n' "$rt" | grep -c "^override notice dead-0006: owed by 'demo', no GitHub repo and no checkout here: dropped, never filable$") $(oweds dead-0006)" "1 none" \
  "  an owed entry nothing could file by (a folder name, from before): dropped with one line, never retried daily"
check "$(printf '%s\n' "$rt" | grep -c '^override notice abab-0005: filed, logbook issue #3$') $(oweds abab-0005) $(lastitle)" \
  "1 none override abab-0005: passed on the owner's word — brrepo (no branch)" "  the path-owed one: filed by the daily read from anywhere, and no longer owed"
check "$(grep -c 'dry=dry' "$B/harness") $(grep -c 'start_refusal(self.bp, st, self.repo, dry=self.dry)' "$B/wharf")" "1 1" \
  "  wharf's dry pass (helm's disarmed tick) hands its dry flag to harness's spawn gate: no notice filed"
rm -rf "$(cfg_own helm)"
mark; check "$(S gamma2 --from node --repo "$P/demo" --file "$T/leaky.md" --override)" 1 "a second seed on the spent word: refused"
# a review that says leak with no override, written by hand: the gate refuses it (the core's _review_verdict)
FN=claude/laptop/$TODAY-forged
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d.pop("override"); print(json.dumps(d, indent=1))' "$T/greview.json" > "$T/forged.review"
git -C "$P/demo" branch -q "$FN" "$GN"
FT=$(GIT_INDEX_FILE="$T/forged.idx" sh -c 'git -C "$1" read-tree "$2" && git -C "$1" hash-object -w "$3" | xargs -I{} git -C "$1" update-index --add --cacheinfo 100644,{},"$4" && git -C "$1" write-tree' _ "$P/demo" "$GN" "$T/forged.review" "docs/handoff/$TODAY-gamma.review")
git -C "$P/demo" update-ref "refs/heads/$FN" "$(git -C "$P/demo" commit-tree -p "$GN" -m "forged" "$FT")"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(*common.spawn_review_ok(sys.argv[3], sys.argv[2], topic="gamma")[:2])' "$B/../lib" "$P/demo" "$FN")" \
  "False docs/handoff/$TODAY-gamma.review does not say clean by both the scan and the judge (or the owner's override of the judge)" \
  "  a leak review with no override: refused by dispatch's gate"

echo "the landing re-review's refusals"
repo acme-portal workflow; printf -- '# Test repository\n' > "$P/acme-portal/AGENTS.md"
sed 's/"else": {"repos": \["other-conf"\]/"else": {"repos": ["other-conf", "acme-*"]/' "$CLAUDE_REPOS_JSON" > "$T/glob.json"
mark; check "$(CLAUDE_REPOS_JSON="$T/glob.json" S iota --from node --repo "$P/acme-portal" --file "$T/clean.md")" 1 "an unregistered repo a confidential glob takes: refused"
has "$T/out" "acme-portal is in confidential scope else" "  naming the scope"
ln -s "$T/drive-away/tenants.json" "$T/tenants-link.json"
mark; check "$(TENANTS_FILE="$T/tenants-link.json" S kappa --from node --repo "$P/demo" --file "$T/clean.md")" 1 "a tenancy file written that does not read, no copy: refused (fails closed)"
has "$T/out" "tenancy file is written but does not read" "  saying so"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing kappa)" "0 none" "  no judge, nothing written"
mark; check "$(S plain --repo "$P/demo" --file "$T/clean.md" --no-start)" 1 "a plain seed out of a confidential scope: refused (it goes by --from)"
has "$T/out" "a seed out of it goes by --from" "  saying so"
check "$(nothing plain)" "none" "  nothing written"
check "$(CLAUDE_REPOS_JSON="$T/torn.json" S plain --repo "$P/demo" --file "$T/clean.md" --no-start)" 1 "  a torn registry: refused too"

echo "keel's lookout seed, --beside a branch, under the same scope checks (routed comments S3 beside S5)"
RB=claude/laptop/2026-10-27-run
git -C "$P/demo" checkout -q -b "$RB"; echo work > "$P/demo/work.txt"; git -C "$P/demo" add work.txt
git -C "$P/demo" commit -qm "the run's work"; git -C "$P/demo" checkout -q main
brief look "an answer on the run's page"
# the lookout's own form (keel's lookout_start), run in the doc's repo as it is: an open repo, a plain seed
mark; check "$(CWD="$P/demo" S lookseed --file "$T/look.md" --beside "$RB" --repo "$P/demo" --no-start)" 0 "the lookout's seed in its open repo: seeded"
LN=claude/laptop/$TODAY-lookseed
check "$(git -C "$P/demo" rev-parse "$LN^") $(wc -l < "$T/claude.calls" | tr -d ' ')" "$(git -C "$P/demo" rev-parse "$RB") 0" \
  "  off the run's tip, and no review: nothing leaves a scope"
git -C "$P/demo" log -1 --format=%B "$LN" > "$T/msg"
has "$T/msg" "Seeded-From: $RB" "  Seeded-From: names the run's branch"
has "$T/msg" "Seeded-By: demo/" "  Seeded-By names the repo it runs in, no marker"
# a confidential repo's own page: the lookout seeds beside its branch in that repo, in its scope
git -C "$P/sec" checkout -q -b "$RB"; echo work > "$P/sec/work.txt"; git -C "$P/sec" add work.txt
git -C "$P/sec" commit -qm "the run's work"; git -C "$P/sec" checkout -q main
printf -- '# Test repository\n' > "$P/sec/AGENTS.md"; git -C "$P/sec" add -A; git -C "$P/sec" commit -qm contract
check "$(CWD="$P/sec" S lookin --file "$T/look.md" --beside "$RB" --repo "$P/sec" --no-start)" 0 "the lookout's seed in a confidential repo, run there: seeded within its scope"
check "$(git -C "$P/sec" rev-parse "claude/laptop/$TODAY-lookin^")" "$(git -C "$P/sec" rev-parse "$RB")" "  off that run's tip"
# the cwd keel no longer inherits: a pass started inside a confidential scope, seeding an open repo
mark; check "$(S lookout2 --file "$T/look.md" --beside "$RB" --repo "$P/demo" --no-start)" 1 "a --beside seed from a cwd in a confidential scope into an open repo: refused (why the lookout runs pickup in the doc's repo)"
has "$T/out" "a seed out of it goes by --from" "  by confined_refusal"
check "$(nothing lookout2)" "none" "  nothing written"
# item 7 of S6's fourth landing review: pickup judges the caller as dispatch does — its session's own folder
# by record, and a repo the registry lists nowhere that a confidential glob takes
SDIR="$T/u/.claude/sessions"
printf '{"pid": 99998, "sessionId": "node-sess-7", "cwd": "%s", "updatedAt": 1}\n' "$P/demo" > "$SDIR/99998.json"
printf '{"pid": 99999, "sessionId": "node-sess-7", "cwd": "%s", "updatedAt": 99}\n' "$P/node-knowledge" > "$SDIR/99999.json"
mark; check "$(CWD="$P/demo" CLAUDE_CODE_SESSION_ID=node-sess-7 S look7 --file "$T/look.md" --repo "$P/demo" --no-start)" 1 \
  "item 7: a node session's \`cd <open repo> && pickup seed\`: refused by its session's folder (its newest record)"
has "$T/out" "a seed out of it goes by --from" "  by confined_refusal"
check "$(nothing look7)" "none" "  nothing written"
(cd "$P/demo" && CLAUDE_CODE_SESSION_ID=node-sess-7 python3 "$B/pickup" brief "$RB" --text 'Task: the step after' --no-fetch) > "$T/out" 2>&1
check "$?" "1" "  its \`pickup brief\` from the open repo: refused too"
has "$T/out" "a seed out of it goes by --from" "  saying so"
rm -f "$SDIR/99999.json"
mark; check "$(CWD="$P/demo" CLAUDE_CODE_SESSION_ID=node-sess-7 S look7b --file "$T/look.md" --repo "$P/demo" --no-start)" 0 \
  "  the same session whose newest record is the open repo: seeded (a resumed session is judged by its newest record)"
rm -f "$SDIR/99998.json"
repo glob-node workflow
sed 's/"node": {"repos": \["node-knowledge", "sec"\]/"node": {"repos": ["node-knowledge", "sec", "glob-*"]/' "$CLAUDE_REPOS_JSON" > "$T/glob7.json"
mark; check "$(CWD="$P/glob-node" CLAUDE_REPOS_JSON="$T/glob7.json" S look7c --file "$T/look.md" --repo "$P/demo" --no-start)" 1 \
  "  a caller in an unregistered repo a confidential glob takes: refused, as dispatch refuses it"
check "$(nothing look7c)" "none" "  nothing written"
mark; check "$(S lookout3 --from node --beside "$RB" --repo "$P/demo" --file "$T/clean.md")" 1 "--from SCOPE with --beside: refused (the review reads the brief alone, never a branch's commits)"
has "$T/out" "--from takes no --beside" "  saying so"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing lookout3)" "0 none" "  no judge, nothing written"

# a seed beside a spawn inherits its source's `.review` under the source's topic: by the core's one rule of
# which review counts (its own topic's: the fourth landing review, item 1) it is an open run, for the queue,
# the gate and pickup's branch_origin alike
Q="$(cd "$(dirname "$0")/.." && pwd)/bin/dispatch-queue"
git -C "$P/demo" checkout -q -b claude/laptop/2026-10-28-childtopic main
mkdir -p "$P/demo/docs/handoff"; echo '{"origin":"confidential:x"}' > "$P/demo/docs/handoff/2026-10-28-spawntopic.review"
git -C "$P/demo" add -A; git -C "$P/demo" commit -qm "a seed beside a spawn"; git -C "$P/demo" checkout -q main
cat > "$T/hasrev.py" <<'PY'
import sys, importlib.machinery, importlib.util
l = importlib.machinery.SourceFileLoader("dq", sys.argv[1]); sp = importlib.util.spec_from_loader("dq", l)
m = importlib.util.module_from_spec(sp); l.exec_module(m)
print(m.has_review(sys.argv[2], sys.argv[3]))
PY
check "$(python3 "$T/hasrev.py" "$Q" "$P/demo" claude/laptop/2026-10-28-childtopic)" "False" "dispatch-queue's has_review: a .review under another topic marks no spawn (item 1)"
check "$(python3 "$T/hasrev.py" "$Q" "$P/demo" "$RB")" "False" "  and a branch with none is not"
check "$(python3 "$T/hasrev.py" "$Q" "$P/demo" "$SN")" "True" "  a branch with its own topic's review is"
check "$(cd "$P/demo" && python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("pk", sys.argv[1]).load_module(); from pathlib import Path; print(m.branch_origin(Path(sys.argv[2]), {"name": sys.argv[3], "local": True}))' "$B/pickup" "$P/demo" claude/laptop/2026-10-28-childtopic)" "None" \
  "  pickup's branch_origin reads it so: no --origin for a seed beside a spawn"

echo "S6's fifth landing review: two scopes that share a repo; pickup next and open --note ask the gate first"
# item 2: a caller in two scopes is one scope's own run only where every scope it is in takes the repo — main's
# confined_refusal refused a caller in a repo two scopes share writing a repo of only one (the narrowed-guard trap)
repo shared workflow
sed 's/"node": {"repos": \["node-knowledge", "sec"\]/"node": {"repos": ["node-knowledge", "sec", "shared"]/; s/"else": {"repos": \["other-conf"\]/"else": {"repos": ["other-conf", "shared"]/' \
  "$CLAUDE_REPOS_JSON" > "$T/two5.json"
mark; check "$(CWD="$P/shared" CLAUDE_REPOS_JSON="$T/two5.json" S two5 --file "$T/look.md" --repo "$P/sec" --no-start)" 1 \
  "item 2: a caller in a repo node and else share, seeding a repo of node alone: refused, as main refused it"
has "$T/out" "a seed out of it goes by --from" "  by confined_refusal"
CWD="$P/shared" CLAUDE_REPOS_JSON="$T/two5.json" S two5own --file "$T/look.md" --repo "$P/shared" --no-start --dry-run > /dev/null
hasnt "$T/out" "a seed out of it goes by --from" "  the shared repo's own seed from inside it: no confined refusal (both scopes take it)"
printf '{"pid": 99997, "sessionId": "node-sess-5", "cwd": "%s", "updatedAt": 5}\n' "$P/other-conf" > "$SDIR/99997.json"
mark; check "$(CWD="$P/sec" CLAUDE_CODE_SESSION_ID=node-sess-5 S two5b --file "$T/look.md" --repo "$P/sec" --no-start)" 1 \
  "  a shell in node's repo whose session folder is in else, seeding node's repo: refused (else is not node's)"
rm -f "$SDIR/99997.json"
# the sixth landing review: `seed --from node` from a repo node and else share — the review vouches for node, and
# the session is in else too, whose text it may carry. Refused before scope-pass is asked
mark; check "$(CWD="$P/shared" CLAUDE_REPOS_JSON="$T/two5.json" S two6 --from node --repo "$P/demo" --file "$T/clean.md")" 1 \
  "sixth review: seed --from node from a repo node and else share: refused"
has "$T/out" "not node alone" "  saying the session is in two scopes"
check "$(nothing two6) $(wc -l < "$T/claude.calls" | tr -d ' ')" "none 0" "  nothing written, no judge asked"
printf '{"pid": 99995, "sessionId": "node-sess-6", "cwd": "%s", "updatedAt": 6}\n' "$P/other-conf" > "$SDIR/99995.json"
mark; check "$(CLAUDE_CODE_SESSION_ID=node-sess-6 S two6b --from node --repo "$P/demo" --file "$T/clean.md")" 1 \
  "  a shell in node whose session folder is in else: refused"
rm -f "$SDIR/99995.json"
# item 3: `pickup next` commits its prompt as a brief (seed_next) or hands it to a tab as --note; `pickup open
# --note` hands the note to a new session in the repo. From inside a node into an open repo no review read it
printf '{"pid": 99996, "sessionId": "node-sess-3", "cwd": "%s", "updatedAt": 3}\n' "$P/node-knowledge" > "$SDIR/99996.json"
git -C "$P/demo" checkout -q "$LN"; H0=$(git -C "$P/demo" rev-parse HEAD)
(cd "$P/demo" && CLAUDE_CODE_SESSION_ID=node-sess-3 python3 "$B/pickup" next "the next step, from the node" --no-fetch) > "$T/out" 2>&1
check "$?" "1" "item 3: a node session's \`cd <open repo> && pickup next\`: refused"
has "$T/out" "next: this session runs in a confidential scope" "  by confined_refusal, before anything is read"
check "$(git -C "$P/demo" rev-parse HEAD) $(git -C "$P/demo" status --porcelain | wc -l | tr -d ' ') $(wc -l < "$T/dispatch.calls" | tr -d ' ')" "$H0 0 0" \
  "  no brief committed or written, no dispatch"
git -C "$P/demo" checkout -q main; rm -f "$SDIR/99996.json"
(cd "$P/node-knowledge" && python3 "$B/pickup" open "$LN" --repo "$P/demo" --note "a note from the node" --fresh --dry-run --no-fetch) > "$T/out" 2>&1
check "$?" "1" "  \`pickup open --note\` from inside the node on an open repo's branch: refused"
has "$T/out" "open --note: this session runs in a confidential scope" "  by confined_refusal, before any road opens"
(cd "$P/node-knowledge" && python3 "$B/pickup" open "$LN" --repo "$P/demo" --fresh --dry-run --no-fetch) > "$T/out" 2>&1
hasnt "$T/out" "open --note:" "  the same open without a note: not refused by the gate (it hands on no text of the node's)"

echo "sandboxed-seed: every fence still refuses with ps refused, and the roads it lets by lay (docs/sandboxed-seed-2026-11-04.md)"
# a sandboxed Mac session is refused the exec of ps (EPERM): ps_refused.py stands in, each refusal a line of
# $T/ps.refused; a live registry entry with a start to check makes collect's walk reach ps (no other session's id)
PSR_PY="$(cd "$(dirname "$0")" && pwd)/ps_refused.py"
SX() { : > "$T/ps.refused"; (cd "${CWD:-$P/node-knowledge}" && PS_REFUSED_LOG="$T/ps.refused" python3 "$PSR_PY" "$B/pickup" seed "$@" --no-fetch) > "$T/out" 2>&1; echo $?; }
printf '{"pid": %s, "sessionId": "live-sbx-1", "cwd": "%s", "procStart": "Mon Jan  1 00:00:00 2001", "updatedAt": 1}\n' "$$" "$P/demo" > "$SDIR/$$.json"
mark; check "$(SX sbxplain --repo "$P/demo" --file "$T/clean.md" --no-start)" 1 "ps refused: a plain seed out of a confidential scope: refused"
has "$T/out" "a seed out of it goes by --from" "  by confined_refusal"
check "$(nothing sbxplain) $(wc -l < "$T/ps.refused" | tr -d ' ')" "none 0" "  nothing written, and ps never asked: the fence is before collect()"
printf '{"pid": 99999, "sessionId": "node-sess-sbx", "cwd": "%s", "updatedAt": 99}\n' "$P/node-knowledge" > "$SDIR/99999.json"
mark; check "$(CWD="$P/demo" CLAUDE_CODE_SESSION_ID=node-sess-sbx SX sbx7 --file "$T/look.md" --repo "$P/demo" --no-start)" 1 \
  "  a node session's \`cd <open repo> && pickup seed\`: refused by its session's folder (the registry, never ps)"
has "$T/out" "a seed out of it goes by --from" "  by confined_refusal"
check "$(nothing sbx7) $(wc -l < "$T/ps.refused" | tr -d ' ')" "none 0" "  nothing written, ps never asked"
rm -f "$SDIR/99999.json"
mark; check "$(CWD="$P/demo" SX sbxout --from node --repo "$P/demo" --file "$T/clean.md")" 1 "  seed --from node from a cwd outside it: refused"
has "$T/out" "is not in scope node" "  by from_scope_refusal"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(nothing sbxout) $(wc -l < "$T/ps.refused" | tr -d ' ')" "0 none 0" "  no judge, nothing written, ps never asked"
mark; check "$(CLAUDE_REPOS_JSON="$T/torn.json" SX sbxtorn --from node --repo "$P/demo" --file "$T/clean.md")" 1 "  a torn registry: refused"
check "$(nothing sbxtorn) $(wc -l < "$T/ps.refused" | tr -d ' ')" "none 0" "  nothing written, ps never asked"
# a fence after collect(): the scope-pass judge (a fresh topic's collect reads no registry since seed-fast)
mark; check "$(SX sbxleak --from node --repo "$P/demo" --file "$T/leaky.md")" 1 "  a brief the judge calls a leak, past the refused ps: refused"
has "$T/out" "judged a leak by the gate's scope.brief judge" "  by the judge"
check "$(nothing sbxleak) $(grep -c -- '-o lstart=' "$T/ps.refused")" "none 0" "  nothing written, and no registry read: a fresh topic's check judges no branch (seed-fast)"
SXN=claude/laptop/$TODAY-sbxfrom
mark; check "$(SX sbxfrom --from node --repo "$P/demo" --file "$T/clean.md")" 0 "ps refused: seed --from node, reviewed: seeded"
has "$T/out" "reviewed: the brief leaving node is clean" "  reviewed first"
check "$(git -C "$P/demo" diff --name-only main $SXN | tr '\n' ' ')" "docs/blueprints/$TODAY-sbxfrom.md docs/handoff/$TODAY-sbxfrom.md docs/handoff/$TODAY-sbxfrom.review " \
  "  the brief, its review and its blueprint"
has "$T/dispatch.calls" "dispatch $SXN --repo $P/demo --next --origin $NM" "  started by dispatch with the marker as --origin"
check "$(grep -c -- '-o lstart=' "$T/ps.refused")" "1" "  the live registry asked, and refused, once: after the seed (a fresh topic's check reads none since seed-fast)"
hasnt "$T/out" "PermissionError" "  never the sandbox's refusal"
mark; check "$(CWD="$P/demo" SX sbxopen --repo "$P/demo" --file "$T/clean.md" --no-start)" 0 "ps refused: an open repo's own plain seed: seeded"
has "$T/out" "seeded claude/laptop/$TODAY-sbxopen in demo" "  laid"
rm -f "$SDIR/$$.json"

echo
[ "$fails" -eq 0 ] && echo "all seed --from tests pass" || { echo "$fails seed --from test(s) FAILED"; exit 1; }
