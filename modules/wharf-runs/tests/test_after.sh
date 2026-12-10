#!/usr/bin/env bash
# Tests for the queue's S9 (docs/dispatch-queue-2026-10-25.md): after-landed — bin/landed.py, the reader that
# proves a predecessor on origin/<main> with every refusal of AGENTS.md's vacuous-proof trap; `--after` in the
# entry, the claim that skips it until the predecessor landed (one case lands it in a bare-origin fixture and
# proves the waiting entry is claimed only after), the cards for a predecessor that will not land, the poll's
# reuse of a young hold, the fired run's merge of origin/main (a finish in the queue: test_finish_queue.sh, since
# finish-as-task). A suite of its own, apart from test_queue.sh, test_priority.sh and
# test_dispatch.sh, so no two steps edit one file's tail. Scratch HOME, bare repos as origin and the queue's home,
# a stand-in launchctl; no launchd job, session or network is touched. Every name is synthetic.
#   bash modules/wharf-runs/tests/test_after.sh
set -u
unset WEEKLY_RUN REGATTA_UNATTENDED CLAUDE_UNATTENDED CLAUDECODE CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME AUTOFINISH_CALLER_UNATTENDED
unset $(compgen -v | grep '^DISPATCH_')   # every DISPATCH_* a run carries (AGENTS.md: a fixed list goes stale)
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
fails=0
check() { if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; fails=$((fails+1)); fi; }
has()   { if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
hasnt() { if grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/home"; HL="$HOME/Library"; mkdir -p "$HL/LaunchAgents"
# a recursive delete under HOME goes through rm_own: only under this suite's own $T (the core's check, home_rm)
rm_own() { local p; for p; do case "$p" in */..|*/../*|*//*) ;; "${T:?}"/?*) rm -rf -- "$p"; continue ;; esac; echo "rm_own: refused $p, outside $T" >&2; return 1; done; }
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
# origin: a bare repo; REPO is this host's clone (the queue's claim and the reader run in it); OTHER is the
# predecessors' builder elsewhere, so REPO's reflog holds none of their commits (only a recorded sighting does)
git init -q --bare "$T/origin.git"
git clone -q "$T/origin.git" "$T/repo" 2>/dev/null
(cd "$T/repo" && printf -- '# Test repository\n' > AGENTS.md && echo x > f && git add . && git commit -qm init && git push -q origin main)
git clone -q "$T/origin.git" "$T/other" 2>/dev/null
OG=(git -C "$T/other")
BR=claude/laptop/2026-10-29
pred() {   # NAME [FILE]: a branch with a commit of its own, built in OTHER and pushed; prints SHA:FORK, a sighting
  "${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B "$BR-$1" origin/main
  echo "$1" > "$T/other/${2:-f-$1}"; "${OG[@]}" add -A; "${OG[@]}" commit -qm "build $1"; "${OG[@]}" push -q -f origin "$BR-$1"
  "${OG[@]}" checkout -q --detach; echo "$("${OG[@]}" rev-parse "$BR-$1"):$("${OG[@]}" rev-parse origin/main)"
}
land() {   # NAME: merged into origin/main (a merge commit)
  "${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B main origin/main
  "${OG[@]}" merge -q --no-ff -m "merge $1" "$BR-$1"; "${OG[@]}" push -q origin main; "${OG[@]}" checkout -q --detach
}
rebase_land() {   # NAME: landed as GitHub's rebase-merge leaves it — its commits replayed onto main, new shas
  "${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B main origin/main
  GIT_COMMITTER_DATE="@$(( $(date +%s) + 60 )) +0000" "${OG[@]}" cherry-pick "origin/main..$BR-$1" > /dev/null; "${OG[@]}" push -q origin main; "${OG[@]}" checkout -q --detach
}
main_edit() {   # FILE TEXT: a later landing on main that edits FILE
  "${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B main origin/main
  echo "$2" >> "$T/other/$1"; "${OG[@]}" add -A; "${OG[@]}" commit -qm "later $1"; "${OG[@]}" push -q origin main; "${OG[@]}" checkout -q --detach
}
L="$B/landed.py"
export LANDED_NO_GH=1   # road 3 (GitHub's merged PR) is never asked of a fixture path
judge() { python3 "$L" judge "$T/repo" "$BR-$1" "${@:2}"; }
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
QB="$B/dispatch-queue"; LA="$HL/LaunchAgents"; JD="$HOME"/.local/state/wharf-runs/jobs; QL="$HL/Logs/claude-weekly/queue.jsonl"
QC=(--cap 3 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
QGIT=(git --git-dir="$T/queue.git")
cat > "$T/qget.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
print(" ".join(json.dumps(d.get(k)) if isinstance(d.get(k), (list, dict)) else str(d.get(k)) for k in sys.argv[1:]))
PY
qget() { local k=$1; shift; "${QGIT[@]}" show "refs/regatta/queue:queue/$k.json" 2>/dev/null | python3 "$T/qget.py" "$@" 2>/dev/null; }
qreset() {
  "${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
  rm_own "$HL/Caches/run-seed/queue" "$HL/Caches/run-seed/queue-local" "$HL/Logs/claude-weekly/run-seed-runs"
  rm_own "$LA"/*.plist "$JD"/*.plist; rm -f "$T/calls" "$QL"
}
enq() { python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-$1" "${QC[@]}" "${@:2}"; }

echo "landed.py: a predecessor proved on origin/main, every vacuous proof refused (AGENTS.md's trap)"
judge never > "$T/out"; check "$?" "3" "never pushed: waiting (exit 3)"
has "$T/out" "waiting not on origin yet" "  said so"
S1=$(pred one)
judge one > "$T/out"; check "$?" "3" "pushed with work, not merged: waiting"
has "$T/out" "not on origin/main yet" "  not on origin/main yet"
check "$(python3 "$L" sighting "$T/repo" "$BR-one" | python3 "$T/qget.py" seen work fork)" "${S1%%:*} True ${S1#*:}" \
  "sighting: its tip on origin, work (main lacks it), and its fork, read in one ls-remote"
land one
judge one --sighting "$S1" > "$T/out"; check "$?" "0" "merged into origin/main, the sighting and its fork recorded before: landed"
has "$T/out" "every file it changed read so on origin/main" "  by the content road"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))))' "$T/repo/.git/claude/after-landed.json")" "['$BR-one']" \
  "  the proof kept in the repo's after-landed.json"
rm -f "$T/repo/.git/claude/after-landed.json"
judge one > "$T/out"; check "$?" "4" "merged, but no sighting here (built elsewhere, nothing recorded): could not tell, never landed"
has "$T/out" "reset onto main, reads the same" "  saying a reset branch reads the same"
S2=$(pred reset)
"${OG[@]}" fetch -q origin; "${OG[@]}" push -q -f origin "origin/main:refs/heads/$BR-reset"
judge reset --sighting "$S2" > "$T/out"; check "$?" "4" "a branch reset onto main after its sighting: its work never on main — not landed"
S3=$(pred rebased f-rebased)
rebase_land rebased
judge rebased > "$T/out"; check "$?" "0" "rebase-merged (new shas, its tip never an ancestor): landed, no sighting needed"
main_edit f-rebased "a later landing's line"
judge rebased > "$T/out"; check "$?" "0" "  and still after a later landing edits the same file (the S9 review: main's current files alone decayed)"
has "$T/out" "every file it changed read so on origin/main at" "  proved at the commit that landed it"
git -C "$T/repo" fetch -q origin "$BR-rebased:refs/archive/$BR-rebased"
"${OG[@]}" push -q origin --delete "$BR-rebased"
judge rebased > "$T/out"; check "$?" "0" "  and once GitHub deleted the ref and sync archived it (refs/archive/…)"
pred combined f-shared > /dev/null
main_edit f-shared "main's own line, before the landing"
"${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B main origin/main; echo combined-and-main > "$T/other/f-shared"
"${OG[@]}" add -A; "${OG[@]}" commit -qm "rebase-merge combined, its conflict resolved"; "${OG[@]}" push -q origin main; "${OG[@]}" checkout -q --detach
judge combined > "$T/out"; check "$?" "3" "a landing whose rebase combined edits: no content proof"
SC=$("${OG[@]}" rev-parse "origin/$BR-combined" 2>/dev/null || git -C "$T/repo" ls-remote origin "refs/heads/$BR-combined" | cut -f1)
mkdir -p "$T/repo/.git/claude"; echo "$BR-combined $SC via #7 2026-10-29" > "$T/repo/.git/claude/launched"
judge combined > "$T/out"; check "$?" "0" "  bin/pr merge's own launched record at its tip: landed (road 2)"
has "$T/out" "bin/pr merge recorded it: via #7" "  saying so"
rm -f "$T/repo/.git/claude/launched"
"${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B "$BR-net" origin/main
echo t > "$T/other/tmp-net"; "${OG[@]}" add -A; "${OG[@]}" commit -qm add; "${OG[@]}" rm -q tmp-net; "${OG[@]}" commit -qm drop
"${OG[@]}" push -q origin "$BR-net"; SN=$("${OG[@]}" rev-parse HEAD); "${OG[@]}" checkout -q --detach
judge net --sighting "$SN" > "$T/out"; check "$?" "3" "commits that net to nothing: no landing (\"no net change\" refused)"
S4=$(pred gone)
land gone
"${OG[@]}" push -q origin --delete "$BR-gone"
judge gone --sighting "$S4" --seen "${S4%%:*}" > "$T/out"; check "$?" "0" "merged, then its ref deleted from origin: landed from its sighting"
S5=$(pred drop)
"${OG[@]}" push -q origin --delete "$BR-drop"
git -C "$T/repo" fetch -q origin 2>/dev/null
judge drop --sighting "$S5" --seen "${S5%%:*}" > "$T/out"; check "$?" "3" "deleted from origin unmerged: no landing (a gone ref proves nothing)"
has "$T/out" "gone deleted from origin and not proved" "  gone, deleted unlanded"
S6=$(pred arch)
git -C "$T/repo" fetch -q origin "$BR-arch:refs/archive/$BR-arch"
"${OG[@]}" push -q origin --delete "$BR-arch"
judge arch --sighting "$S6" --seen "${S6%%:*}" > "$T/out"; check "$?" "3" "archived unmerged: no landing"
has "$T/out" "gone archived" "  gone, archived"
cat > "$T/anc.py" <<'PY'
import importlib.util, subprocess, sys
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("landed", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("landed", ld)); ld.exec_module(m)
real = m._git
def flaky(repo, *a, **k):   # every ancestor test fails as a fork failure would: rc 125, never a "no"
    return subprocess.CompletedProcess(a, 125, "", "fork failed") if a[:2] == ("merge-base", "--is-ancestor") else real(repo, *a, **k)
m._git = flaky
print(m.judge(sys.argv[2], sys.argv[3])[0])
PY
check "$(python3 "$T/anc.py" "$L" "$T/repo" "$BR-one")" "unknown" "an ancestor test that fails (not a plain no): could not tell, never handed on as proof"
git clone -q "$T/origin.git" "$T/lost" 2>/dev/null; git -C "$T/lost" remote set-url origin "$T/nowhere.git"
python3 "$L" judge "$T/lost" "$BR-one" > "$T/out"; check "$?" "4" "an origin that does not answer: could not tell (exit 4, never 1)"
check "$(python3 "$L" main "$T/repo")" "main" "main: the repo's main (workflow.json's, else main)"

echo "a closed unmerged PR proves supersession only while it holds every known tip"
SC=$(pred closed-park)
python3 - "$L" "$T/repo" "$BR-closed-park" "${SC%%:*}" > "$T/closed-proof.out" <<'PY'
import importlib.util, sys
from unittest.mock import patch
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("closed_landed", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(m)
repo, branch, tip = sys.argv[2:]
pr = {"number": 17, "state": "closed", "merged_at": None, "closed_at": "2026-12-01T12:00:00Z",
      "head": {"ref": branch, "sha": tip}, "base": {"ref": "main"}}
with patch.object(m, "_prs", return_value=[pr]):
    assert "#17 closed unmerged" in m.closed_unmerged(repo, branch, required_tip=tip)
    assert m.closed_unmerged(repo, branch, required_tip="f" * 40) is None
    newer = m._must(repo, "commit-tree", tip + "^{tree}", "-p", tip, "-m", "later commit").strip()
    assert m.closed_unmerged(repo, branch, required_tip=tip, seen=newer) is None
    # A closed PR with an older head cannot cover this branch, even while its name matches.
    pr["head"]["sha"] = m._out(repo, "rev-parse", "origin/main")
    assert m.closed_unmerged(repo, branch, required_tip=tip) is None
    pr["head"]["sha"] = tip
    with patch.object(m, "_prs", return_value=[pr, dict(pr, state="open")]):
        assert m.closed_unmerged(repo, branch, required_tip=tip) is None
    with patch.object(m, "_prs", side_effect=m.Unknown("API unavailable")):
        assert m.closed_unmerged(repo, branch, required_tip=tip) is None
    pr["merged_at"] = pr["closed_at"]
    assert m.closed_unmerged(repo, branch, required_tip=tip) is None
    pr["merged_at"] = None
    with patch.object(m, "heads", side_effect=m.Unknown("origin unavailable")):
        assert m.closed_unmerged(repo, branch, required_tip=tip) is None
print("ok")
PY
check "$? $(cat "$T/closed-proof.out")" "0 ok" "closed PR proof keeps open PRs, later or missing work, merged PRs and unanswered reads"

echo "the entry and the claim: --after holds it until the predecessor landed (a bare-origin fixture)"
qreset
SA=$(pred alpha); SA=${SA%%:*}
enq step --after "$BR-alpha" > "$T/out"; check "$?" "0" "enqueue --after a predecessor not landed: queued"
check "$(qget repo--step after | python3 -c 'import json,sys; a=json.load(sys.stdin)[0]; print(a["branch"].rsplit("-",1)[-1], a["seen"] == sys.argv[1], a["work"])' "$SA")" \
  "alpha True True" "  the entry carries the predecessor, its tip on origin and that it was work then"
python3 "$QB" claim "${QC[@]}" > "$T/out"
check "$(qget repo--step state)" "queued" "a claim with room: skipped, the predecessor not landed"
hasnt "$T/out" "claimed" "  nothing claimed"
python3 "$QB" list "${QC[@]}" > "$T/out"
has "$T/out" "after $BR-alpha (waiting not on origin/main yet" "the row says after <branch> and the claim's last word"
land alpha
python3 "$QB" claim "${QC[@]}" > "$T/out"
check "$(qget repo--step state)" "claimed" "the predecessor merged on origin: the next claim takes the entry"
P=$(ls "$JD"/org.example.claude.dispatch.repo.step.q*.plist 2>/dev/null | head -1)
check "$(plistget "$P" ProgramArguments 2>/dev/null | python3 -c 'import json,sys; a=json.load(sys.stdin); i=a.index("--after"); print(a[i+1].rsplit("-",1)[-1], a[-2])')" "alpha --from-queue" \
  "  its job is handed --after <predecessor>, to merge origin/main first"
qreset
enq keep --after "$BR-alpha2" > /dev/null 2>&1
enq keep > /dev/null
check "$(qget repo--keep after | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["branch"].rsplit("-",1)[-1])')" "alpha2" \
  "a later put naming no --after keeps the queued entry's (a retry never drops the dependency)"
enq bad --after main > /dev/null 2> "$T/err"; check "$?" "2" "--after main: refused (no claude/* branch)"
enq self --after "$BR-self" > /dev/null 2> "$T/err"; check "$?" "2" "--after its own branch: refused"
CLAUDE_UNATTENDED=dispatch enq unatt --after "$BR-alpha" > /dev/null 2>&1; check "$?" "0" "an unattended caller may pass --after: it only delays"

echo "the cards: a predecessor that will not land, or a step waiting past the bound — one each, the entry kept"
qreset
SG=$(pred gamma)
enq wait --after "$BR-gamma" > /dev/null
"${OG[@]}" push -q origin --delete "$BR-gamma"
python3 "$QB" claim "${QC[@]}" > /dev/null; python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(grep -c '"card": "after-gone"' "$QL")" "1" "deleted unlanded: one after-gone card over two claims"
check "$(grep '"card": "after-gone"' "$QL" | python3 -c 'import json,sys; e=json.loads(sys.stdin.read()); import os; print(e["branch"].rsplit("-",1)[-1], e["after"].rsplit("-",1)[-1], os.path.realpath(e["repo"]) == os.path.realpath(sys.argv[1]))' "$T/repo")" \
  "wait gamma True" "  naming both branches and the repo"
check "$(qget repo--wait state)" "queued" "  the entry stays queued (could-not-tell holds)"
qreset
pred delta > /dev/null
enq late --after "$BR-delta" > /dev/null
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 49 * 3600 )) python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(grep -c '"card": "after-overdue"' "$QL")" "1" "waiting past 48 h on a predecessor: an after-overdue card"
cat > "$T/poll.py" <<'PY'
import importlib.util, sys, types
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("dq", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld)); ld.exec_module(m)
calls = []
m._LANDED.append(types.SimpleNamespace(judge=lambda *a, **k: (calls.append(1), ("waiting", "not on origin/main yet", None))[1]))
e = {"repo": sys.argv[2], "branch": "claude/laptop/2026-10-29-p", "queued_at": m.now(),
     "after": [{"branch": "claude/laptop/2026-10-29-q", "seen": "", "work": False}]}
a = m.after_holds("fleet:p", e)
b = m.after_holds("fleet:p", e, cached=True)
c = m.after_holds("fleet:p", e)
print(len(calls), a == b == c, bool(a))
PY
check "$(python3 "$T/poll.py" "$QB" "$T/repo")" "2 True True" "the 60 s poll's claim reuses a hold judged within AFTER_RECHECK; every other claim judges again"

echo "the fired run: origin/main merged in first, a merge and never a rebase; a conflict is no start"
eval "$(sed -n '/^after_merge() {/,/^}/p' "$B/dispatch")"
git -C "$T/repo" fetch -q origin
git -C "$T/repo" worktree add -q "$T/wt" -b "$BR-next" origin/main 2>/dev/null
(cd "$T/wt" && echo n > f-next && git add -A && git commit -qm next)
pred epsilon > /dev/null; land epsilon
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"
  after_merge; echo "rc=$?"; after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== --after: merged origin/main into $BR-next (a merge, never a rebase)" "a claimed run merges origin/main into its branch"
check "$(git -C "$T/wt" rev-list --parents -n1 HEAD | wc -w | tr -d ' ')" "3" "  a merge commit (two parents), its own commit kept"
has "$T/out" "holds origin/main already" "  again: nothing to merge"
"${OG[@]}" checkout -q -B main origin/main; echo main-side > "$T/other/f-next"; "${OG[@]}" add -A; "${OG[@]}" commit -qm clash; "${OG[@]}" push -q origin main
(cd "$T/wt" && echo branch-side > f-next && git commit -qam mine)
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAILED: merging origin/main into $BR-next conflicts (--after); not running" "a conflicting merge: FAILED"
check "$([ -e "$(git -C "$T/wt" rev-parse --git-dir)/MERGE_HEAD" ] && echo merging || echo clean)" "clean" "  and aborted, the worktree as it was"
has "$T/out" "== --after: unmerged f-next" "  naming the unmerged path"
# node-git-identity: a merge git refuses with no conflict (no committer identity on this host, as a node's plain
# hostname gave none) is a host failure, handed back through host_fail; never "conflicts", which dropped the entry.
# under set -u bash 3.2 (the Macs' nightly) reads an empty array as unbound: qctx is never empty here, and the one-shot
# (whose afters landed.py would judge) runs under set +u
git -C "$T/wt" reset -q --hard origin/main; (cd "$T/wt" && echo n2 > f-next2 && git add -A && git commit -qm next2)
main_edit f-other "main moves on, no clash"
printf '[init]\n\tdefaultBranch = main\n' > "$T/noident"
eval "$(sed -n '/^host_fail() {/,/^}/p; /^queue_refused() {/,/^}/p' "$B/dispatch")"
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; set +u; afters=(); fromq=""; self_host=laptop   # a one-shot: the real host_fail says FAILED
  dry=0; start=0; probe=0
  export GIT_CONFIG_GLOBAL="$T/noident" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=user.useConfigOnly GIT_CONFIG_VALUE_0=true
  unset GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL EMAIL
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAILED: merging origin/main into $BR-next failed on laptop with no conflict (--after; git: fatal: " "no committer identity: a host failure with git's own words"
hasnt "$T/out" "conflicts (--after)" "  never called a conflict"
has "$T/out" "rc=1" "  and no start"
check "$([ -e "$(git -C "$T/wt" rev-parse --git-dir)/MERGE_HEAD" ] && echo merging || echo clean)" "clean" "  the worktree as it was"
cat > "$T/refuse.py" <<'PY'
import sys
assert sys.argv[1:5] == ["refused", "fleet:x", "--label", ""]
assert "--host-failure" in sys.argv
print("queue took host failure")
PY
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"; self_host=laptop
  dry=0; start=0; probe=0; qctx=(--host laptop); Q="$T/refuse.py"
  q_done() { echo "claim released"; }
  export GIT_CONFIG_GLOBAL="$T/noident" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=user.useConfigOnly GIT_CONFIG_VALUE_0=true
  unset GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL EMAIL
  after_merge; echo "rc=$? qback=${qback:-0} qnoclaim=${qnoclaim:-}" ) > "$T/out" 2>&1
has "$T/out" "queued again: merging origin/main into $BR-next failed on laptop with no conflict" "  a claimed entry is handed back through the real host_fail and queue_refused"
has "$T/out" "queue took host failure" "  the queue received --host-failure"
has "$T/out" "claim released" "  the old claim is released"
has "$T/out" "qback=1 qnoclaim=refused" "  cleanup keeps the queued entry and starts no next claim"
hasnt "$T/out" "FAILED:" "  the handed-back entry is never reported dropped"
has "$T/out" "rc=1" "  and still no start"
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== --after: merged origin/main into $BR-next" "  with an identity, the same merge goes through"
# A host's local edits can also refuse a clean merge. Keep those edits and return the claim with Git's error.
main_edit f-other "another landing"
printf 'local work\n' > "$T/wt/f-other"
cp "$T/wt/f-other" "$T/local-work"
before=$(git -C "$T/wt" rev-parse HEAD)
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"; self_host=laptop
  dry=0; start=0; probe=0; qctx=(--host laptop); Q="$T/refuse.py"
  q_done() { echo "claim released"; }
  after_merge; echo "rc=$? qback=${qback:-0} qnoclaim=${qnoclaim:-}" ) > "$T/out" 2>&1
has "$T/out" "queued again: merging origin/main into $BR-next failed on laptop with no conflict" "local edits refusing the merge: the claim is handed back"
has "$T/out" "Your local changes to the following files would be overwritten by merge" "  Git's real error is reported"
has "$T/out" "qback=1 qnoclaim=refused" "  cleanup preserves the queued entry"
has "$T/out" "rc=1" "  no run starts"
hasnt "$T/out" "conflicts (--after)" "  local edits are never called a branch conflict"
check "$(git -C "$T/wt" rev-parse HEAD)" "$before" "  the branch tip stays as it was"
check "$(cmp -s "$T/wt/f-other" "$T/local-work"; echo $?)" 0 "  local work is preserved"
git -C "$T/wt" checkout -- f-other
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-never"); fromq=""
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAILED: --after $BR-never has not landed" "a one-shot with no claim judges its predecessors at fire time"
# after-merge-drivers: a builder clone no session opened has no keel or union driver (sync.py sets them at a session
# start), so a seed's Routed: line and a landing's Status: line, adjacent in one plan header, conflicted as text and the
# seed was dropped (one-sandbox S5, 2026-12-01); after_merge installs the clone's drivers first, a failed install no stop
"${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B main origin/main; mkdir -p "$T/other/docs"
printf 'docs/**/*.md merge=keel\n' > "$T/other/.gitattributes"
cat > "$T/other/docs/plan-2026-01-01.md" <<'EOF'
# Plan
Status: answered — 0 of 0 decisions answered · action plan: 0 of 2 steps done
Routed: 2026-01-01T00:00:00Z · page base · claude/test/base

## Action plan

- **S1 — First** · session `worker` · after: — · status: not started

First step description.

- **S2 — Second** · session `worker` · after: S1 · status: not started
EOF
"${OG[@]}" add -A; "${OG[@]}" commit -qm "a plan"; "${OG[@]}" push -q origin main
git -C "$T/wt" fetch -q origin; git -C "$T/wt" reset -q --hard origin/main
sed -i.bak 's/page base · claude\/test\/base/page seed · claude\/test\/seed/' "$T/wt/docs/plan-2026-01-01.md" && rm -f "$T/wt/docs/plan-2026-01-01.md.bak"
git -C "$T/wt" commit -qam "Seed: routed"
sed -i.bak -e 's/Status: answered/Status: building/' -e 's/0 of 2 steps done/1 of 2 steps done/' \
  -e 's/after: — · status: not started/after: — · status: done 2026-01-02 claude\/test\/s1/' "$T/other/docs/plan-2026-01-01.md" \
  && rm -f "$T/other/docs/plan-2026-01-01.md.bak"
"${OG[@]}" commit -qam "S1 landed"; "${OG[@]}" push -q origin main; "${OG[@]}" checkout -q --detach
check "$(git -C "$T/repo" config --get merge.keel.driver)" "" "a driverless clone: no keel driver (the builder's)"
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"; p_merge="$T/no-list-merge"
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAILED: merging origin/main into $BR-next conflicts (--after)" "  an install that fails is no stop: the header conflicts as text, as main's code did"
has "$T/out" "== --after: unmerged docs/plan-2026-01-01.md" "  the plan header is the unmerged path"
check "$(git -C "$T/repo" config --get merge.keel.driver)" "" "  and no driver was written"
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"
  p_merge="$(dirname "$(dirname "$B")")/wharf/bin/list-merge"
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== --after: list-merge: wt: merges keel plan headers" "with list-merge: the clone's keel driver installed first, said in the log"
has "$T/out" "== --after: list-merge: wt: merges TODO.md and CHANGELOG.md by item" "  and its union driver"
has "$T/out" "== --after: merged origin/main into $BR-next" "  the same merge goes through clean"
has "$T/out" "rc=0" "  and the run starts"
has "$T/wt/docs/plan-2026-01-01.md" "Status: building — 0 of 0 decisions answered · action plan: 1 of 2 steps done" "  main's Status: line kept"
has "$T/wt/docs/plan-2026-01-01.md" "Routed: 2026-01-01T00:00:00Z · page seed · claude/test/seed" "  beside the seed's Routed: line"
case "$(git -C "$T/repo" config --get merge.keel.driver)" in *"list-merge"*" keel %O %A %B %P"*) r=set;; *) r=unset;; esac
check "$r" "set" "  in the clone's own config, which its worktrees share"

echo "dispatch: --after's words, and a brief's After: line"
"$B/dispatch" "$BR-x" --repo "$T/repo" --after main --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "--after main: refused"
has "$T/err" "--after takes a claude/* branch" "  said so"
"$B/dispatch" --start "/finish $BR-x" "$T/wt" "finish · x" --after "$BR-y" > /dev/null 2> "$T/err"; check "$?" "2" "--start takes no --after"
check "$(grep -c 'for b in ${afters\[@\]+"${afters\[@\]}"}; do' "$B/dispatch")" "3" "--after rides every road: the entry (queue_args), the peer's ssh line, the one-shot's plist"
"${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B "$BR-briefed" origin/main
mkdir -p "$T/other/docs/handoff"; printf '# briefed\n\nAfter: %s\n\nBuild it.\n' "$BR-zeta" > "$T/other/docs/handoff/2026-10-29-briefed.md"
"${OG[@]}" add -A; "${OG[@]}" commit -qm "Seed: briefed"; "${OG[@]}" push -q origin "$BR-briefed"; "${OG[@]}" checkout -q --detach
git -C "$T/repo" fetch -q origin
mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.off"
"$B/dispatch" "$BR-briefed" --repo "$T/repo" --on here > "$T/out" 2> "$T/err"; check "$?" "2" "a brief's After: line is read as --after: with no queue home, an unlanded predecessor refuses"
has "$T/err" "--after $BR-zeta has not landed" "  naming the brief's predecessor"
has "$T/err" "the next step waits for a run to end" "  in the cap's waiting words"
mv "$T/queue-repo.off" "$(cfg_own wharf-runs/queue-repo)"

echo "the S9 landing review's cases"
cat > "$T/sticky.py" <<'PY'
import importlib.util, sys, types
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("dq", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld)); ld.exec_module(m)
said = iter([("landed", "every file it changed read so on origin/main", None), ("waiting", "not on origin/main yet", None)])
calls = []
m._LANDED.append(types.SimpleNamespace(judge=lambda *a, **k: (calls.append(1), next(said))[1]))
e = {"id": "e1", "repo": sys.argv[2], "branch": "claude/laptop/2026-10-29-p", "queued_at": m.now(),
     "after": [{"branch": "claude/laptop/2026-10-29-q", "seen": "", "work": False}]}
print(m.after_holds("fleet:p", e), m.after_holds("fleet:p", e), len(calls))
PY
check "$(python3 "$T/sticky.py" "$QB" "$T/repo")" "None None 1" "a landed verdict is kept and never judged again (a later weaker read cannot unprove it)"
qreset
pred two-a > /dev/null; pred two-b > /dev/null
enq both --after "$BR-two-a" --after "$BR-two-b" > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null; python3 "$QB" list "${QC[@]}" > "$T/out"
has "$T/out" "after $BR-two-a (waiting not on origin/main yet" "two predecessors: the row names the first's hold"
has "$T/out" "after $BR-two-b (waiting not on origin/main yet" "  and the second's, never \"proved\" for a branch that still holds"
qreset
"${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B "$BR-roads" origin/main
mkdir -p "$T/other/docs/handoff"; printf '# roads\n\n- **After:** %s, and %s.\n' "$BR-eta" "$BR-theta" > "$T/other/docs/handoff/2026-10-29-roads.md"
"${OG[@]}" add -A; "${OG[@]}" commit -qm "Seed: roads"; "${OG[@]}" push -q origin "$BR-roads"; "${OG[@]}" checkout -q --detach
git -C "$T/repo" fetch -q origin
"$B/dispatch" "$BR-roads" --repo "$T/repo" --on here > "$T/out" 2> "$T/err"; check "$?" "0" "the queue's road: a direct dispatch with a brief's After: line queues"
check "$(qget repo--roads after | python3 -c 'import json,sys; print(" ".join(a["branch"].rsplit("-",1)[-1] for a in json.load(sys.stdin)))')" "eta theta" \
  "  the entry carries both predecessors from the brief (queue_args), each claude/* name on the line"
"$B/dispatch" "$BR-roads" --repo "$T/repo" --on here --at "$(days_from_now 2) 10:00" --after "$BR-iota" --dry-run > "$T/out" 2> "$T/err"
has "$T/out" "<string>--after</string><string>$BR-iota</string>" "the one-shot's road: its plist carries --after"
has "$T/out" "<string>--after</string><string>$BR-eta</string>" "  the brief's predecessors too"

echo "the second landing review's cases"
# road 3, GitHub's word, through the LANDED_PRS stand-in: the combined landing pr merge never records for itself
SC=$(git -C "$T/repo" ls-remote origin "refs/heads/$BR-combined" | cut -f1)
printf '{"%s": [{"number": 9, "state": "closed", "merged_at": "2026-10-29T01:00:00Z", "head": {"ref": "%s", "sha": "%s"}, "base": {"ref": "main"}}]}\n' \
  "$BR-combined" "$BR-combined" "$SC" > "$T/prs.json"
rm -f "$T/repo/.git/claude/after-landed.json"
LANDED_PRS="$T/prs.json" judge combined > "$T/out"; check "$?" "0" "a combined rebase-merge, no record: GitHub's merged PR at its tip proves it (road 3)"
has "$T/out" "its PR #9 merged into main at ${SC:0:7}" "  saying so"
cat > "$T/road0.py" <<'PY'
import importlib.util, sys
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("landed", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("landed", ld)); ld.exec_module(m)
print(m.judge(sys.argv[2], sys.argv[3], fetch=False, github="cached")[0])
PY
check "$(python3 "$T/road0.py" "$L" "$T/repo" "$BR-combined")" "landed" "the proof is kept in the repo's after-landed.json: helm's no-fetch read proves it there (road 0)"
printf '{"%s": [{"number": 9, "state": "open", "head": {"ref": "%s", "sha": "%s"}, "base": {"ref": "main"}}]}\n' "$BR-open" "$BR-open" "$SC" > "$T/prs-open.json"
pred open f-open > /dev/null
LANDED_PRS="$T/prs-open.json" judge open > /dev/null; check "$?" "3" "a PR still open: no landing"
pred ghdown > /dev/null
"${OG[@]}" push -q origin --delete "$BR-ghdown"; git -C "$T/repo" fetch -q --prune origin 2>/dev/null
echo '{ not json' > "$T/prs-bad.json"
LANDED_PRS="$T/prs-bad.json" judge ghdown --seen deadbeef > "$T/out"; check "$?" "4" "its ref gone and GitHub not answering: could not tell, never gone (no card)"
# road 2's vacuous proofs refused: a record pr merge would write for a branch reset onto main
mkdir -p "$T/repo/.git/claude"; echo "$BR-reset $(git -C "$T/repo" ls-remote origin "refs/heads/$BR-reset" | cut -f1) via #8 2026-10-29" > "$T/repo/.git/claude/launched"
judge reset > /dev/null; check "$?" "4" "pr merge's record for a branch reset onto main: no landing (its own proof took \"merged\")"
rm -f "$T/repo/.git/claude/launched"
# the brief, which /finish removes, is no path of the proof
"${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B "$BR-briefd" origin/main
mkdir -p "$T/other/docs/handoff"; echo brief > "$T/other/docs/handoff/2026-10-29-briefd.md"; echo work > "$T/other/f-briefd"
"${OG[@]}" add -A; "${OG[@]}" commit -qm "build briefd"; "${OG[@]}" push -q origin "$BR-briefd"
"${OG[@]}" checkout -q -B main origin/main; echo work > "$T/other/f-briefd"; "${OG[@]}" add -A; "${OG[@]}" commit -qm "briefd, finished"
"${OG[@]}" push -q origin main; "${OG[@]}" checkout -q --detach
judge briefd > /dev/null; check "$?" "0" "a tip still holding its brief: the brief is no path of the proof, its work is on main"
# a reflog fork at the branch's own work tip (dispatch's git branch … origin/<branch>) never drops earlier work
pred rf > /dev/null
git -C "$T/repo" fetch -q origin
git -C "$T/repo" branch -q --no-track "$BR-rf" "origin/$BR-rf"
git -C "$T/repo" worktree add -q "$T/wt-rf" "$BR-rf" 2>/dev/null
(cd "$T/wt-rf" && git checkout -q origin/main -- . && git rm -q f-rf && git commit -qm "take main's copy" && git push -q origin "$BR-rf")
judge rf > "$T/out"; check "$?" "3" "work taken back to main's copy on a branch dispatch created from origin/<branch>: no landing"

SX=$(pred moved f-moved); SX=${SX%%:*}
"${OG[@]}" checkout -q "$BR-moved"; echo more > "$T/other/f-moved2"; "${OG[@]}" add -A; "${OG[@]}" commit -qm "after the merge"; "${OG[@]}" push -q origin "$BR-moved"; "${OG[@]}" checkout -q --detach
printf '{"%s": [{"number": 11, "state": "closed", "merged_at": "%s", "head": {"ref": "%s", "sha": "%s"}, "base": {"ref": "main"}}]}\n' \
  "$BR-moved" "2026-01-01T00:00:00Z" "$BR-moved" "$SX" > "$T/prs-moved.json"
LANDED_PRS="$T/prs-moved.json" judge moved > /dev/null; check "$?" "3" "a merged PR, and work committed on the branch after it merged: no landing (road 3)"
printf '{"%s": [{"number": 11, "state": "closed", "merged_at": "%s", "head": {"ref": "%s", "sha": "%s"}, "base": {"ref": "main"}}]}\n' \
  "$BR-moved" "2099-01-01T00:00:00Z" "$BR-moved" "$SX" > "$T/prs-stale.json"
LANDED_PRS="$T/prs-stale.json" judge moved > /dev/null; check "$?" "3" "  a tip that descends from the PR's head, committed before it merged: work the PR never held, no landing"
# a copy from before /finish rewrote the branch: a sibling of the PR's head, never its descendant
SR=$(pred rewr f-rewr); SR=${SR%%:*}
"${OG[@]}" checkout -q "$BR-rewr"; "${OG[@]}" commit -q --amend -m "build rewr, curated"; SH=$("${OG[@]}" rev-parse HEAD)
"${OG[@]}" push -q origin "$SH:refs/pull/12/head"; "${OG[@]}" checkout -q --detach
printf '{"%s": [{"number": 12, "state": "closed", "merged_at": "%s", "head": {"ref": "%s", "sha": "%s"}, "base": {"ref": "main"}}]}\n' \
  "$BR-rewr" "2099-01-01T00:00:00Z" "$BR-rewr" "$SH" > "$T/prs-rewr.json"
LANDED_PRS="$T/prs-rewr.json" judge rewr > /dev/null; check "$?" "0" "  a tip committed before the PR merged, no descendant of its head (a copy from before /finish rewrote it): the PR stands"

echo "the third landing review's cases"
# road 1: a sighting whose work landed, while the branch went on with more work since
SD=$(pred desc f-desc); rebase_land desc
"${OG[@]}" checkout -q "$BR-desc"; echo more > "$T/other/f-desc2"; "${OG[@]}" add -A; "${OG[@]}" commit -qm "more"; "${OG[@]}" push -q origin "$BR-desc"; "${OG[@]}" checkout -q --detach
judge desc --sighting "$SD" > "$T/out"; check "$?" "3" "a sighting's work on main, the branch pushed again with more: no landing (road 1)"
has "$T/out" "waiting" "  waiting, as helm's read with no sighting says"
# road 3 with every ref gone: an older merged PR under the name, the sighting's work never in it
SG=$(pred gone3 f-gone3); git -C "$T/repo" fetch -q origin
"${OG[@]}" push -q origin --delete "$BR-gone3"; git -C "$T/repo" fetch -q --prune origin 2>/dev/null
MH=$(git -C "$T/repo" rev-parse origin/main)
printf '{"%s": [{"number": 13, "state": "closed", "merged_at": "%s", "head": {"ref": "%s", "sha": "%s"}, "base": {"ref": "main"}}]}\n' \
  "$BR-gone3" "2026-01-01T00:00:00Z" "$BR-gone3" "$MH" > "$T/prs-gone3.json"
LANDED_PRS="$T/prs-gone3.json" judge gone3 --seen "${SG%%:*}" --sighting "$SG" > "$T/out"; check "$?" "3" "every ref gone, an older merged PR under its name: the sighting's work holds it (road 3)"
has "$T/out" "gone" "  gone, as a deleted unlanded branch is"
# a fleet entry of a kind no queue runs (the old landing, put by hand or a replay): never claimed (bad_args)
qreset
enq fl > /dev/null
sleep 300 & W=$!
J=$("${QGIT[@]}" show "refs/regatta/queue:queue/repo--fl.json" | python3 -c 'import json,sys; d=json.load(sys.stdin); d.update(kind="landing", waiter_pid=int(sys.argv[1])); print(json.dumps(d))' "$W")
OLD=$("${QGIT[@]}" rev-parse refs/regatta/queue)
export GIT_INDEX_FILE="$T/qidx"; "${QGIT[@]}" read-tree "$OLD"
BL=$(printf '%s\n' "$J" | "${QGIT[@]}" hash-object -w --stdin)
"${QGIT[@]}" update-index --cacheinfo "100644,$BL,queue/repo--fl.json"
NT=$("${QGIT[@]}" write-tree); unset GIT_INDEX_FILE
"${QGIT[@]}" update-ref refs/regatta/queue "$("${QGIT[@]}" commit-tree "$NT" -p "$OLD" -m "a hand-written landing")"
check "$(qget repo--fl kind)" "landing" "  (the fleet entry now says kind landing)"
python3 "$QB" claim "${QC[@]}" > "$T/out"
check "$(qget repo--fl state)" "queued" "a fleet entry of kind landing: never claimed (no kind this queue runs)"
check "$(cat "$HL/Caches/run-seed/queue/claims/"*.json 2>/dev/null | grep -c 'landing\.')" "0" "  no landing reservation"
kill "$W" 2>/dev/null; { wait "$W"; } 2>/dev/null

echo "a predecessor in another repo: --after REPO:BRANCH, judged in that repo's clone (chrome-run-gaps, 2026-11-19)"
# a scope repo's step waited on a regatta branch, judged in its own clone, and read "waiting not on origin yet" for good
qreset
git init -q --bare "$T/origin2.git"
git clone -q "$T/origin2.git" "$T/repo2" 2>/dev/null
(cd "$T/repo2" && printf -- '# Second repository\n' > AGENTS.md && echo y > g && git add . && git commit -qm init && git push -q origin main)
git clone -q "$T/origin2.git" "$T/other2" 2>/dev/null
O2=(git -C "$T/other2")
"${O2[@]}" checkout -q -B "$BR-xr" origin/main; echo xr > "$T/other2/f-xr"; "${O2[@]}" add -A; "${O2[@]}" commit -qm "build xr"
"${O2[@]}" push -q origin "$BR-xr"; XS="$("${O2[@]}" rev-parse "$BR-xr"):$("${O2[@]}" rev-parse origin/main)"; "${O2[@]}" checkout -q --detach
XW="$T/repo2:$BR-xr"
python3 "$L" judge "$T/repo" "$BR-xr" > "$T/out"; check "$?" "3" "the other repo's branch, judged bare in the run's own repo: waiting (the case that never cleared)"
python3 "$L" judge "$T/repo" "$XW" > "$T/out"; check "$?" "3" "judged as REPO:BRANCH before it lands: waiting, in that repo's clone"
has "$T/out" "waiting not on origin/main yet" "  not on its origin/main yet"
enq xstep --after "$XW" > "$T/out"; check "$?" "0" "enqueue --after REPO:BRANCH: queued"
check "$(qget repo--xstep after | python3 -c 'import json, os, sys; a = json.load(sys.stdin)[0]; print(a["branch"].rsplit("-", 1)[-1], os.path.realpath(a["repo"]) == os.path.realpath(sys.argv[1]), a["work"])' "$T/repo2")" \
  "xr True True" "  the entry records the predecessor's repo, and its sighting taken there"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--xstep state)" "queued" "a claim before the other repo's PR merged: skipped"
python3 "$QB" list "${QC[@]}" > "$T/out"
has "$T/out" ":$BR-xr (waiting not on origin/main yet" "  the row names the predecessor by its REPO:BRANCH word"
"${O2[@]}" fetch -q origin; "${O2[@]}" checkout -q -B main origin/main
"${O2[@]}" merge -q --no-ff -m "merge xr" "$BR-xr"; "${O2[@]}" push -q origin main; "${O2[@]}" checkout -q --detach
python3 "$L" judge "$T/repo" "$XW" --sighting "$XS" > "$T/out"; check "$?" "0" "the other repo's PR merged: REPO:BRANCH reads landed (from the sighting the enqueue takes)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--xstep state)" "claimed" "  and the next claim takes the waiting entry"
P=$(ls "$JD"/org.example.claude.dispatch.repo.xstep.q*.plist 2>/dev/null | head -1)
check "$(plistget "$P" ProgramArguments 2>/dev/null | python3 -c 'import json, sys; a = json.load(sys.stdin); i = a.index("--after"); print(a[i + 1].endswith(":" + sys.argv[1]) and ":" in a[i + 1])' "$BR-xr")" "True" \
  "  its job is handed the REPO:BRANCH word, so the fired dispatch judges the same clone"
qreset
enq xgone --after "$T/no-such-repo:$BR-xr" > /dev/null 2> "$T/err"; check "$?" "2" "--after naming a repo with no clone here: refused"
has "$T/err" "names a repo with no clone here" "  said so"
enq xbad --after "../up:$BR-xr" > /dev/null 2> "$T/err"; check "$?" "2" "--after with a .. in its repo word: refused"
enq xown --after "$T/repo:$BR-xother" > /dev/null; check "$(qget repo--xown after | python3 -c 'import json, sys; print("repo" in json.load(sys.stdin)[0])')" "False" \
  "--after naming the run's own repo records a bare predecessor"
qreset
enq xbare --after "$BR-never-here" > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null; python3 "$QB" list "${QC[@]}" > "$T/out"
has "$T/out" "a predecessor in another repo is --after REPO:BRANCH" "a bare predecessor never seen on the repo's origin: its row says how to name another repo's"
qreset
"$B/dispatch" "$BR-xd" --repo "$T/repo" --after "repo2:$BR-xr" --dry-run > /dev/null 2> "$T/err"
hasnt "$T/err" "--after takes" "dispatch takes --after REPO:BRANCH"
# one spelling (the build review): a brief's absolute word and the entry's must compare equal, or the fired run on another
# host judges the brief's path again, which that host lacks
R2=$(cd "$T/repo2" && pwd -P)
check "$(python3 "$L" canon "$T/repo" "$T/repo:$BR-xr")" "$BR-xr" "canon: a word naming the run's own repo reads bare"
check "$(python3 "$L" canon "$T/repo" "$T/repo2/:$BR-xr")" "$R2:$BR-xr" "canon: another repo outside the projects folder by its real path"
PJ="$HOME"; PJ="$PJ/projects"; mkdir -p "$PJ"; ln -s "$T/repo2" "$PJ/linked2"   # the core's default projects folder
check "$(python3 "$L" canon "$T/repo" "linked2:$BR-xr")" "$R2:$BR-xr" "canon: a word through a link names the clone's real path"
"${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B "$BR-xbrief" origin/main
mkdir -p "$T/other/docs/handoff"; printf '# xbrief\n\nAfter: **%s/:%s**, and regatta#822:%s.\n' "$T/repo2" "$BR-xr" "$BR-glued" > "$T/other/docs/handoff/2026-10-29-xbrief.md"
"${OG[@]}" add -A; "${OG[@]}" commit -qm "Seed: xbrief"; "${OG[@]}" push -q origin "$BR-xbrief"; "${OG[@]}" checkout -q --detach
git -C "$T/repo" fetch -q origin
"$B/dispatch" "$BR-xbrief" --repo "$T/repo" --on here --at "$(days_from_now 2) 10:00" --after "$R2:$BR-xr" --dry-run > "$T/out" 2> "$T/err"
check "$(grep -o "<string>--after</string><string>[^<]*</string>" "$T/out" | sort | uniq -c | awk '{print $1}' | tr '\n' ' ')" "1 1 " \
  "a brief's REPO:BRANCH in another spelling and the typed word: one predecessor, carried once, beside the glued name"
has "$T/out" "<string>--after</string><string>$R2:$BR-xr</string>" "  in the queue's spelling"
has "$T/out" "<string>--after</string><string>$BR-glued</string>" "  a name glued to another word (#822:) reads bare, as before"
# the landing review: a branch with no brief canonicalises its typed words too, so the plist (and a peer's ssh line) carry
# the queue's spelling, never a path as typed
"${OG[@]}" checkout -q -B "$BR-xnob" origin/main; "${OG[@]}" push -q origin "$BR-xnob"; "${OG[@]}" checkout -q --detach
git -C "$T/repo" fetch -q origin
"$B/dispatch" "$BR-xnob" --repo "$T/repo" --on here --at "$(days_from_now 2) 10:00" --after "$T/repo2/:$BR-xr" --dry-run > "$T/out" 2> "$T/err"
has "$T/out" "<string>--after</string><string>$R2:$BR-xr</string>" "a branch with no brief: its typed REPO:BRANCH in the queue's spelling too"
# the brief's After: line, read by landed.py brief-afters (the landing review): several names glued by , ; + | are each a
# predecessor, a markdown link's URL adds no bare name beside its text, quotes are no part of a name
printf '%s\n' "claude/a1,claude/b1; claude/c1+claude/d1|claude/e1" "[linked2:$BR-xr](https://example.com/o/r/tree/$BR-xr) \"claude/f1\"." \
  "[the g1 branch](https://example.com/o/r/tree/claude/g1)" \
  | python3 "$L" brief-afters "$T/repo" > "$T/out"; check "$?" "0" "brief-afters reads the line"
check "$(tr '\n' ' ' < "$T/out")" "claude/a1 claude/b1 claude/c1 claude/d1 claude/e1 $R2:$BR-xr claude/f1 claude/g1 " \
  "  each glued name a predecessor, the link's text alone where it names one, else its URL's, a quoted name bare"
# a wrapped REPO:BRANCH followed by punctuation stays whole (the finish review: one strip pass left the backtick, and the
# bare name waited in the run's own repo), and a non-UTF-8 byte in the brief is no crash in a UTF-8 shell
# one run per form: brief-afters names a predecessor once, so three forms in one brief would read as one name
rc=0; : > "$T/out"
for w in "\`linked2:$BR-xr\`." "**linked2:$BR-xr**." "(linked2:$BR-xr)."; do
  printf '%s\n' "$w" | python3 "$L" brief-afters "$T/repo" >> "$T/out" || rc=$?
done; check "$rc" "0" "brief-afters reads wrapped words"
check "$(tr '\n' ' ' < "$T/out")" "$R2:$BR-xr $R2:$BR-xr $R2:$BR-xr " "  backticks, stars or parens before a full stop: the repo word kept"
printf 'claude/u1 caf\351\n' | LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 python3 "$L" brief-afters "$T/repo" > "$T/out" 2>&1
check "$?/$(cat "$T/out")" "0/claude/u1" "  a non-UTF-8 byte in a UTF-8 shell: read, not a crash"
# a brief written on another host names its own projects folder: read as this host's (the landing review: it stayed
# absolute, missed the entry's word, and every fire judged a path this host lacks)
check "$(python3 "$L" canon "$T/repo" "/srv/acct-b/projects/linked2:$BR-xr")" "$R2:$BR-xr" \
  "canon: another host's projects folder reads as this host's"
check "$(python3 "$L" canon "$T/repo" "/srv/acct-b/projects/nowhere2:$BR-xr")" "/srv/acct-b/projects/nowhere2:$BR-xr" \
  "  one this host has no clone of stays as written (enqueue refuses it)"
# a repo holding a folder named like the projects folder: the first, leftmost match that exists (the finish review)
mkdir -p "$PJ/linked3" "$PJ/nest/projects"; ln -s "$T/repo2" "$PJ/nest/projects/linked3"
check "$(python3 "$L" canon "$T/repo" "/srv/acct-b/projects/nest/projects/linked3:$BR-xr")" "$R2:$BR-xr" \
  "canon: a nested projects folder maps by the leftmost match, not a same-named repo at the top"
# the merge of a step whose predecessors are all elsewhere names none of them: this repo's history is pushed where the
# other repo's scope may not reach
git -C "$T/repo" fetch -q origin
git -C "$T/repo" worktree add -q "$T/wt2" -b "$BR-xmsg" origin/main 2>/dev/null
(cd "$T/wt2" && echo m > f-xmsg && git add -A && git commit -qm xmsg)
"${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B main origin/main; echo moved > "$T/other/f-xmain"; "${OG[@]}" add -A
"${OG[@]}" commit -qm "main moves"; "${OG[@]}" push -q origin main; "${OG[@]}" checkout -q --detach
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt2"; branch="$BR-xmsg"; afters=("$R2:$BR-xr"); fromq="fleet:x"
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== --after: merged origin/main into $BR-xmsg" "a step whose predecessors are all in other repos: this repo's main merged"
check "$(git -C "$T/wt2" log -1 --format=%B | grep -c -e "$R2" -e "$BR-xr")" "0" "  its merge message names no other repo's predecessor"

echo "park-prevention S1: the landed gate — a landed or closed branch is proved done before any run"
qreset
pred zeta f-zeta > /dev/null; rebase_land zeta
CLAUDE_UNATTENDED=dispatch enq zeta > "$T/out" 2> "$T/err"; check "$?" "0" "an unattended put on a landed branch: exit 0"
has "$T/out" '"result": "already landed: every file it changed read so on origin/main' "  saying already landed"
check "$(qget repo--zeta state)" "" "  nothing queued"
hasnt "$T/err" "waits for a run to end" "  never the cap's waiting words"
hasnt "$T/err" "FAILED" "  nor a failure's"
enq zeta > /dev/null; check "$(qget repo--zeta state)" "queued" "a person's put on it is never refused by the put's rule"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--zeta state)" "" "  its claim proves it landed before any run (an old-shape entry leaves by removal)"
check "$(ls "$JD"/org.example.claude.dispatch.repo.zeta.q*.plist 2>/dev/null | wc -l | tr -d ' ')" "0" "  no job written for it"
check "$(grep '"event": "claim-proved"' "$QL" | python3 -c 'import json,sys; e=json.loads(sys.stdin.readline()); print(e["road"], e["key"])')" \
  "landed fleet:repo--zeta" "  the queue log names the proof's road"
"${OG[@]}" checkout -q "$BR-zeta"; echo more > "$T/other/f-zeta-more"; "${OG[@]}" add -A; "${OG[@]}" commit -qm "more zeta"
"${OG[@]}" push -q origin "$BR-zeta"; "${OG[@]}" checkout -q --detach
CLAUDE_UNATTENDED=dispatch enq zeta > "$T/out"; has "$T/out" '"result": "queued"' "a branch pushed past its landed head: an unattended put queues it"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--zeta state)" "claimed" "  and its claim runs it"
qreset
CLAUDE_UNATTENDED=dispatch enq theta-never > "$T/out"; has "$T/out" '"result": "queued"' "a branch not on origin: an unattended put queues it"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--theta-never state)" "claimed" "  and its claim runs it"
qreset
pred iota f-iota > /dev/null; rebase_land iota
"${OG[@]}" checkout -q "$BR-iota"; mkdir -p "$T/other/docs/handoff"; echo "# the next round" > "$T/other/docs/handoff/2026-12-08-iota.md"
"${OG[@]}" add -A; "${OG[@]}" commit -qm "Seed: the next round of iota"; "${OG[@]}" push -q origin "$BR-iota"; "${OG[@]}" checkout -q --detach
CLAUDE_UNATTENDED=dispatch enq iota > "$T/out"; has "$T/out" '"result": "queued"' "a brief committed past the landed head: an unattended put queues it (a new round)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--iota state)" "claimed" "  and its claim runs it, though judge's content road reads no brief"
qreset
pred kappa f-kappa > /dev/null
git -C "$T/repo" fetch -q origin "$BR-kappa:refs/heads/$BR-kappa"   # this clone keeps the raw build
"${OG[@]}" checkout -q "$BR-kappa"; "${OG[@]}" commit -q --amend -m "build kappa, curated"; "${OG[@]}" push -q -f origin "$BR-kappa"
"${OG[@]}" checkout -q --detach; rebase_land kappa
"${OG[@]}" checkout -q "$BR-kappa"; echo more > "$T/other/f-kappa-more"; "${OG[@]}" add -A; "${OG[@]}" commit -qm "more kappa"
"${OG[@]}" push -q origin "$BR-kappa"; "${OG[@]}" checkout -q --detach
CLAUDE_UNATTENDED=dispatch enq kappa > "$T/out"; has "$T/out" '"result": "queued"' "an older raw copy here, origin past its landed head: an unattended put queues it"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--kappa state)" "claimed" "  and its claim runs it: origin's tip is the tip the proof must hold"
git -C "$T/repo" branch -q -D "$BR-kappa"
qreset
SE=$(pred eta); SE=${SE%%:*}
prs() {   # FILE STATE...: LANDED_PRS's stand-in, one PR of $BR-eta per state, its head the branch's tip
  local f=$1; shift
  python3 - "$f" "$BR-eta" "$SE" "$@" <<'PY'
import json, sys
f, br, sha = sys.argv[1:4]
json.dump({br: [{"number": 21 + i, "state": st, "merged_at": None, "closed_at": "2026-12-01T12:00:00Z" if st == "closed" else None,
                 "head": {"ref": br, "sha": sha}, "base": {"ref": "main"}} for i, st in enumerate(sys.argv[4:])]}, open(f, "w"))
PY
}
prs "$T/prs-closed.json" closed; prs "$T/prs-reopened.json" closed open
LANDED_PRS="$T/prs-closed.json" CLAUDE_UNATTENDED=dispatch enq eta > "$T/out"; check "$?" "0" "an unattended put whose closed unmerged PR covers its work: exit 0"
has "$T/out" '"result": "closed unmerged: its PR #21 closed unmerged at' "  saying closed unmerged (D2-B)"
check "$(qget repo--eta state)" "" "  nothing queued"
LANDED_PRS="$T/prs-closed.json" enq eta > /dev/null; check "$(qget repo--eta state)" "queued" "a person's put on a closed one queues"
LANDED_PRS="$T/prs-closed.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--eta state)" "claimed" "  and runs: a close ends only what an unattended put queued"
qreset
LANDED_PRS="$T/prs-reopened.json" CLAUDE_UNATTENDED=dispatch enq eta > "$T/out"; has "$T/out" '"result": "queued"' "a reopened pull request: an unattended put queues it"
check "$(qget repo--eta put_unattended)" "True" "  marked an unattended put"
LANDED_PRS="$T/prs-closed.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--eta state)" "" "  closed again before its claim: the claim proves it superseded, no run"
check "$(grep '"event": "claim-proved"' "$QL" | python3 -c 'import json,sys; e=json.loads(sys.stdin.readlines()[-1]); print(e["road"])')" \
  "superseded" "  its road superseded"
"${OG[@]}" checkout -q "$BR-eta"; echo more > "$T/other/f-eta-more"; "${OG[@]}" add -A; "${OG[@]}" commit -qm "more eta"
"${OG[@]}" push -q origin "$BR-eta"; "${OG[@]}" checkout -q --detach
LANDED_PRS="$T/prs-closed.json" CLAUDE_UNATTENDED=dispatch enq eta > "$T/out"; has "$T/out" '"result": "queued"' "a branch pushed past its closed head: an unattended put queues it"
LANDED_PRS="$T/prs-closed.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--eta state)" "claimed" "  and its claim runs it"

eval "$(sed -n '/^put_proved() {/,/^}/p' "$B/dispatch")"
( branch="$BR-zeta"; q_res="already landed: every file it changed read so on origin/main"; qerr=""
  put_proved; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "dispatch: $BR-zeta proved done, nothing runs — nothing queued, already landed: every file" "dispatch says nothing queued, and why"
has "$T/out" "(new work pushed past that head runs)" "  a landed branch's way on: new work, never a person's re-put"
has "$T/out" "rc=0" "  as done (its caller exits 0)"
hasnt "$T/out" "waits for a run to end" "  never the cap's waiting words"
( branch="$BR-eta"; q_res="closed unmerged: its PR #21 closed unmerged at abc1234"; qerr=""; put_proved ) > "$T/out" 2>&1
has "$T/out" "a person's dispatch still runs it" "  a closed one's: a person's dispatch runs it (D2-B)"
( branch="$BR-zeta"; q_res="queued"; qerr=""; put_proved; echo "rc=$?" ) > "$T/out" 2>&1
check "$(cat "$T/out")" "rc=1" "  any other answer is not its own"
echo
[ "$fails" = 0 ] && echo "test_after: all passed" || { echo "test_after: $fails failed"; exit 1; }
