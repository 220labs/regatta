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
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset WEEKLY_RUN REGATTA_UNATTENDED CLAUDE_UNATTENDED CLAUDECODE CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME AUTOFINISH_CALLER_UNATTENDED
unset $(compgen -v | grep '^DISPATCH_')   # every DISPATCH_* a run carries (AGENTS.md: a fixed list goes stale)
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d /tmp/wr-aft.XXXXXX 2>/dev/null || mktemp -d) && [ -n "$T" ] || { echo "FAIL: no scratch dir"; exit 1; }
trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/home"; HL="$HOME/Library"; mkdir -p "$HL/LaunchAgents"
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

echo "a branch's pull requests are asked of GitHub once an hour, and at once when one closed since (ev26-dead-waits)"
python3 - "$L" "$T/repo" "$BR-closed-park" "${SC%%:*}" > "$T/pr-end.out" 2>&1 <<'PY'
import importlib.util, sys, time
from unittest.mock import patch
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("pr_end_landed", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(m)
repo, branch, tip = sys.argv[2:]
pr = {"number": 17, "state": "open", "merged_at": None, "closed_at": None, "head": {"ref": branch, "sha": tip}, "base": {"ref": "main"}}
asked, answer = [], [[pr]]
def prs(*a):
    asked.append(1)
    if isinstance(answer[0], Exception):
        raise answer[0]
    return answer[0]
def end(closes=None):
    with patch.object(m, "_prs", side_effect=prs), patch.object(m, "recent_closes", return_value=closes or {}):
        return m.pr_end(repo, branch, 3000)[0]
assert (end(), end(), len(asked)) == ("open", "open", 1), asked
pr.update(state="closed", closed_at="2026-12-01T12:00:00Z")
assert (end(), len(asked)) == ("open", 1)                       # within the hour the kept word stands
with patch.object(m, "live_tip", return_value="f" * 40):         # pushed since this pass read origin: no close of that work
    assert (end({branch: time.time()}), m.proofs(repo)[branch]["pr_end"]["word"]) == ("unknown", "open")
asked.clear(); asked.append(1)
assert end({branch: time.time()}) == "closed"                   # closed since, by GitHub's newest page: asked now
n = len(asked)
m.keep_proof(repo, branch, pr_end=None); answer[0] = m.Unknown("API unavailable")
assert (end(), end(), len(asked)) == ("unknown", "unknown", n + 1)   # a failed ask is kept too, never hammered
m.keep_proof(repo, branch, pr_end=None); answer[0] = [dict(pr, merged_at="2026-12-01T12:00:00Z", head={"ref": branch, "sha": tip})]
assert end() == "merged"
m.keep_proof(repo, branch, pr_end=None); answer[0] = [dict(pr, head={"ref": branch, "sha": "f" * 40})]
assert end() == "unknown"                                       # closed, its head not here: no answer, never `none`
m.keep_proof(repo, branch, pr_end=None); answer[0] = None
assert end() == "none" and not m.proofs(repo)[branch].get("pr_end")
m._RECENT.clear()
class Core:
    repo_slug = staticmethod(lambda u: "o/r")
    api = staticmethod(lambda *a: (200, [dict(pr, closed_at="2026-12-01T12:00:00Z"),
                                         dict(pr, merged_at="2026-12-02T12:00:00Z", head={"ref": "landed"}), {"head": None},
                                         dict(pr, merged_at="2026-12-02T12:00:00Z", head={"ref": "aside"}, base={"ref": "release"})]))
with patch.object(m, "core", return_value=Core), patch.dict(m.os.environ):
    m.os.environ.pop("LANDED_NO_GH", None)
    assert (list(m.recent_closes(repo)), list(m.recent_merges(repo))) == ([branch], ["landed"])
print("ok")
PY
check "$? $(tail -1 "$T/pr-end.out")" "0 ok" "pr_end: open, closed, merged, none and unknown, one ask an hour, a fresh close asked at once"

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
echo "a predecessor nothing is left to land (ev26-dead-waits): carded at the first look, never at the bound"
revived() { grep -c '"event": "after-revived"' "$QL"; }
overdue() { grep -c '"card": "after-overdue"' "$QL"; }
at() { DISPATCH_QUEUE_NOW=$(( $(date +%s) + $1 * 3600 )) python3 "$QB" claim "${QC[@]}" > /dev/null; }   # a claim HOURS on
gone() { grep -c '"card": "after-gone"' "$QL" 2>/dev/null || true; }
gonewhy() { grep '"card": "after-gone"' "$QL" | tail -1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["why"])'; }
closedpr() {   # FILE NAME STATE: LANDED_PRS's stand-in, one unmerged PR of $BR-NAME, its head the branch's tip
  python3 - "$1" "$BR-$2" "$("${OG[@]}" rev-parse "$BR-$2")" "$3" <<'PY'
import json, sys
f, br, sha, st = sys.argv[1:]
json.dump({br: [{"number": 31, "state": st, "merged_at": None, "closed_at": "2026-12-01T12:00:00Z" if st == "closed" else None,
                 "head": {"ref": br, "sha": sha}, "base": {"ref": "main"}}]}, open(f, "w"))
PY
}
qreset
pred dw-cancel > /dev/null
enq dw-cancel > /dev/null
enq dw-wait --after "$BR-dw-cancel" > /dev/null
python3 "$QB" sweep "${QC[@]}" --cap 0 > /dev/null 2>&1
check "$(gone)" "0" "a predecessor still queued: no card"
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-dw-cancel" "${QC[@]}" > /dev/null
closedpr "$T/prs-dw-open.json" dw-cancel open
LANDED_PRS="$T/prs-dw-open.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(gone)" "0" "  cancelled with its pull request open: a person may still land it, no card"
rm -f "$T/repo/.git/claude/after-landed.json"   # else its open word stands for the hour
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(gone)" "1" "  cancelled, nothing left to land it: an after-gone card at the next look"
case "$(gonewhy)" in *"$BR-dw-wait waits on $BR-dw-cancel, which is cancelled in the queue"*) w=ok;; *) w="$(gonewhy)";; esac
check "$w" "ok" "  saying it was cancelled in the queue"
python3 "$QB" claim "${QC[@]}" > /dev/null
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 49 * 3600 )) python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(gone) $(grep -c '"card": "after-overdue"' "$QL")" "1 0" "  later claims, and the bound, file no second card for it"
check "$(qget repo--dw-wait state)" "queued" "  the entry stays queued"
enq dw-cancel > /dev/null; python3 "$QB" sweep "${QC[@]}" --cap 0 > /dev/null 2>&1
check "$(gone) $(grep -c '"event": "after-revived"' "$QL")" "1 1" "  dispatched again: its card is withdrawn, once"
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-dw-cancel" "${QC[@]}" > /dev/null
python3 "$QB" sweep "${QC[@]}" --cap 0 > /dev/null 2>&1
check "$(gone)" "2" "  cancelled again: a new cause, a new card, at the first sweep of a full host"
enq dw-wait --after "$BR-dw-cancel" > /dev/null; enq dw-cancel > /dev/null
python3 "$QB" sweep "${QC[@]}" --cap 0 > /dev/null 2>&1
check "$(gone) $(revived)" "2 2" "  both dispatched again: the card of the entry's older put is withdrawn too"
qreset
pred dw-old > /dev/null; enq dw-old > /dev/null; enq dw-long --after "$BR-dw-old" > /dev/null
at 49; python3 "$QB" cancel --repo "$T/repo" --branch "$BR-dw-old" "${QC[@]}" > /dev/null; at 50
check "$(gone) $(overdue)" "1 1" "overdue, then cancelled: a card for each"
enq dw-old > /dev/null; at 51
check "$(gone) $(revived) $(overdue)" "1 1 2" "  dispatched again: the bound's card is said again, since helm drops both"
qreset
pred dw-del > /dev/null; enq dw-del > /dev/null; enq dw-left --after "$BR-dw-del" > /dev/null
"${OG[@]}" push -q origin ":$BR-dw-del"
for i in 1 2 3; do python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1; at "$i"; done
python3 "$QB" sweep "${QC[@]}" --cap 0 > /dev/null 2>&1
check "$(gone) $(revived)" "1 0" "deleted from origin under its own live entry: one card, never withdrawn while it is gone"
qreset
pred dw-back > /dev/null; enq dw-hope --after "$BR-dw-back" > /dev/null
"${OG[@]}" push -q origin ":$BR-dw-back"; at 1
"${OG[@]}" push -q origin "$BR-dw-back"; at 49
check "$(gone) $(revived) $(overdue)" "1 1 1" "deleted, then pushed again by hand: withdrawn, and the bound counts"
qreset
pred dw-lost > /dev/null; enq dw-again --after "$BR-dw-lost" > /dev/null
"${OG[@]}" push -q origin ":$BR-dw-lost"
python3 "$QB" sweep "${QC[@]}" --cap 0 > /dev/null 2>&1
enq dw-again --after "$BR-dw-lost" > /dev/null
python3 "$QB" sweep "${QC[@]}" --cap 0 > /dev/null 2>&1
check "$(gone) $(revived)" "1 0" "deleted, then the waiting step put again: its card stands while origin lacks the branch"
qreset
pred dw-shut > /dev/null; enq dw-shut > /dev/null
closedpr "$T/prs-shut.json" dw-shut closed
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-dw-shut" "${QC[@]}" > /dev/null
"${OG[@]}" push -q origin ":$BR-dw-shut"
git -C "$T/repo" for-each-ref --format='%(refname)' | grep "$BR-dw-shut\$" | while read -r r; do git -C "$T/repo" update-ref -d "$r"; done
enq dw-after-shut --after "$BR-dw-shut" > /dev/null
LANDED_PRS="$T/prs-shut.json" python3 "$QB" sweep "${QC[@]}" --cap 0 > /dev/null 2>&1
check "$(gone)" "1" "cancelled, its pull request closed and no ref of it left anywhere: carded at the first sweep"
qreset
pred dw-gonelive > /dev/null; enq dw-gonelive > /dev/null; enq dw-put --after "$BR-dw-gonelive" > /dev/null
"${OG[@]}" push -q origin ":$BR-dw-gonelive"; at 1
enq dw-put --after "$BR-dw-gonelive" > /dev/null; at 2
check "$(gone) $(revived)" "1 0" "deleted under the predecessor's own live entry, then the waiting step put again: the card stands"
qreset
pred dw-side > /dev/null; enq dw-put --after "$BR-dw-side" > /dev/null
closedpr "$T/prs-side.json" dw-side closed
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); r=next(iter(d.values()))[0]; r.update(merged_at=r["closed_at"], base={"ref": "release"}); json.dump(d, open(p,"w"))' "$T/prs-side.json"
"${OG[@]}" push -q origin ":$BR-dw-side"; export LANDED_PRS="$T/prs-side.json"; at 1
enq dw-put --after "$BR-dw-side" > /dev/null; at 2; unset LANDED_PRS
check "$(gone) $(revived)" "1 0" "  and with its pull request merged into another branch than main"
qreset
pred dw-stale > /dev/null; git -C "$T/repo" fetch -q origin "$BR-dw-stale:$BR-dw-stale"
"${OG[@]}" checkout -q "$BR-dw-stale"; "${OG[@]}" commit -q --amend -m "build dw-stale, rewritten"
"${OG[@]}" push -q -f origin "$BR-dw-stale"; "${OG[@]}" checkout -q --detach
closedpr "$T/prs-stale0.json" dw-stale closed
sed 's/2026-12-01T12:00:00Z/2099-12-01T12:00:00Z/' "$T/prs-stale0.json" > "$T/prs-stale.json"   # closed after the copy here was made
enq dw-put --after "$BR-dw-stale" > /dev/null
LANDED_PRS="$T/prs-stale.json" python3 "$QB" sweep "${QC[@]}" --cap 0 > /dev/null 2>&1
check "$(gone)" "1" "closed unmerged, this clone holding a copy from before a rewrite: carded at the first sweep"
python3 - "$QB" "$T/repo" "$BR-dw-stale" <<'PY' > "$T/out" 2>&1
import importlib.util, sys
from importlib.machinery import SourceFileLoader
from unittest.mock import patch
ld = SourceFileLoader("dq", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld)); ld.exec_module(m)
with patch.object(m.common, "read_registry", return_value=(None, True)):
    try:
        print("answered", m.after_job(sys.argv[3], sys.argv[2]))
    except m.Torn:
        print("torn")
PY
has "$T/out" "torn" "a scope registry that does not read: could not tell, never a predecessor with no entry"
qreset
pred dw-two > /dev/null; pred dw-other > /dev/null; enq dw-two > /dev/null
enq dw-both --after "$BR-dw-two" --after "$BR-dw-other" > /dev/null
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-dw-two" "${QC[@]}" > /dev/null; at 0
rebase_land dw-two; at 1; at 2
check "$(gone) $(revived)" "1 1" "cancelled, then landed by hand while another predecessor is waited for: its card is withdrawn, once"
qreset
pred dw-again2 > /dev/null; closedpr "$T/prs-m0.json" dw-again2 closed
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); r=next(iter(d.values()))[0]; r["merged_at"]=r["closed_at"]; json.dump(d, open(sys.argv[2],"w"))' "$T/prs-m0.json" "$T/prs-m.json"
"${OG[@]}" checkout -q "$BR-dw-again2"; echo more > "$T/other/f-more"; "${OG[@]}" add -A; "${OG[@]}" commit -qm "more work"
"${OG[@]}" push -q origin "$BR-dw-again2"; "${OG[@]}" checkout -q --detach
git -C "$T/repo" fetch -q origin "$BR-dw-again2"
enq dw-again2 > /dev/null; enq dw-put --after "$BR-dw-again2" > /dev/null
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-dw-again2" "${QC[@]}" > /dev/null
LANDED_PRS="$T/prs-m.json" python3 "$QB" sweep "${QC[@]}" --cap 0 > /dev/null 2>&1
check "$(gone)" "1" "cancelled with an older pull request of its name merged, the work since in none: carded at the first sweep"
python3 - "$QB" "$T/repo" "$BR-dw-again2" <<'PY' > "$T/out" 2>&1
import importlib.util, sys, time
from importlib.machinery import SourceFileLoader
from unittest.mock import patch
ld = SourceFileLoader("dq", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld)); ld.exec_module(m)
repo, branch = sys.argv[2:]
s = next(x for x in m.stores() if m.open_fleet(x))
print("cancelled", m.after_job(branch, repo))
with patch.object(m.Fleet, "locked", side_effect=m.Unreachable("this host's queue clone is busy")):
    try:
        s.fetch()
    except m.Unreachable:
        m._AFTER_STORES.clear()
try:
    print("answered", m.after_job(branch, repo))
except m.Unreachable:
    print("no answer")
s.fetch(); m._AFTER_STORES.clear()
print("fetched again", m.after_job(branch, repo)[1])
fleet = m.after_stores()
with patch.object(m, "after_stores", return_value=fleet + [("scope=x", None, [])]):
    print("a scope unread", m.after_job(branch, repo)[1])
    try:
        print("answered", m.after_job(branch + "-unknown", repo))
    except m.Unreachable:
        print("no word of an unknown one")
    with patch.object(m.landed_mod(), "recent_merges", return_value={branch + "-redo": 5}):
        print("redo", m.after_redo(branch, repo, m.landed_mod()) == branch + "-redo")
k, run = m.key_of(repo, branch), {"branch": branch, "repo": repo, "state": m.DONE, "running_on": "buildbox", "proof": {"road": "cancelled"}}
for name, at in (("a run not freed", m.now()), ("a run of a host long gone", m.now() - 3 * 86400)):
    with patch.object(m, "after_stores", return_value=[("fleet", {k: dict(run, seen_at=at, done_at=m.now())}, [])]):
        print(name, m.after_job(branch, repo)[0])
e = dict(s.entries()["repo--dw-put"], refused_by={m.host_name(): m.now()}, refused_until={m.host_name(): m.now() + 3000})
with patch.object(m, "after_holds") as holds:
    m.dead_wait_card(s, "fleet:repo--dw-put", e, m.host_name(), m.now())
print("refused here:", holds.call_args[1]["quiet"])
e = dict(e, prefer="buildbox", put_at=m.now(), queued_at=m.now(), refused_by={"buildbox": m.now()}, refused_until={"buildbox": m.now() + 3000})
with patch.object(m, "after_holds") as holds:
    m.dead_wait_card(s, "fleet:repo--dw-put", e, m.host_name(), m.now())
print("refused by the preferred host:", holds.call_args and holds.call_args[1]["quiet"])
PY
has "$T/out" "cancelled (False, 'cancelled in the queue')" "after_job: a cancelled job"
has "$T/out" "no answer" "  its queue not fetched this pass (a busy clone, or a home down): could not tell"
has "$T/out" "fetched again cancelled in the queue" "  fetched since: told"
has "$T/out" "a scope unread cancelled in the queue" "  another scope's queue unread: the fleet's word stands"
has "$T/out" "no word of an unknown one" "  but no queue's word on a job it does not know"
has "$T/out" "redo True" "  and the redo is still named"
has "$T/out" "a run not freed True" "  its run not freed yet: live"
has "$T/out" "a run of a host long gone False" "  never for good"
has "$T/out" "refused here: False" "the sweep's own look files on a host that refused the entry within the hour"
has "$T/out" "refused by the preferred host: False" "  and on one the preferred host's refusal lets in"
qreset
pred dw-full > /dev/null
enq dw-full > /dev/null; enq dw-behind --after "$BR-dw-full" > /dev/null
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-dw-full" "${QC[@]}" > /dev/null
rm -f "$QL"
python3 - "$QB" "$T/repo" <<'PY' > "$T/out" 2>&1
import importlib.util, sys
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("dq", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld)); ld.exec_module(m)
s = next(x for x in m.stores() if m.open_fleet(x))
e = s.entries()["repo--dw-behind"]
m.dead_wait_card(s, "fleet:repo--dw-behind", dict(e, host="elsewhere"), m.host_name(), m.now())
print("elsewhere", len(m.cards_seen()))
from unittest.mock import patch
for name, word in (("only_refusal", "this host takes only entries that need codex"), ("claim_floor_refusal", "only force entries")):
    with patch.object(m, name, return_value=word):
        m.dead_wait_card(s, "fleet:repo--dw-behind", e, m.host_name(), m.now())
with patch.object(m, "repo_path", side_effect=lambda w: m.Path("/nonexistent/clone")):
    m.dead_wait_card(s, "fleet:repo--dw-behind", e, m.host_name(), m.now() + 49 * 3600)
print("refused", len(m.cards_seen()))
with patch.object(m, "wip_limit_hold", return_value="held: repo has 9 open PRs (limit 3)"):
    m.dead_wait_card(s, "fleet:repo--dw-behind", dict(e, not_before=m.now() + 7200), m.host_name(), m.now())
print("passing hold", len(m.cards_seen()))
m.dead_wait_card(s, "fleet:repo--dw-behind", e, m.host_name(), m.now())
m.dead_wait_card(s, "fleet:repo--dw-behind", e, m.host_name(), m.now())
PY
has "$T/out" "elsewhere 0" "the sweep's own look: a host the entry is not pinned to files none"
has "$T/out" "passing hold 1" "  one that only the open-PR limit and a backoff hold back is carded"
has "$T/out" "refused 0" "  nor one whose only line, claim floor or missing clone keeps it off the entry"
check "$(gone)" "1" "  one that may files it once, with no claim and so no room needed"
qreset
pred dw-closed > /dev/null; pred dw-closed-redo > /dev/null; rebase_land dw-closed-redo
enq dw-next --after "$BR-dw-closed" > /dev/null
closedpr "$T/prs-dw.json" dw-closed closed
LANDED_PRS="$T/prs-dw.json" python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
LANDED_PRS="$T/prs-dw.json" python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
check "$(gone)" "1" "its pull request closed unmerged: one card over two sweeps"
case "$(gonewhy)" in *"closed unmerged (its PR #31 closed unmerged at "*"its redo $BR-dw-closed-redo merged, so dispatch $BR-dw-next --cancel"*) w=ok;; *) w="$(gonewhy)";; esac
check "$w" "ok" "  naming the close and the redo that merged"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d[sys.argv[2]]["pr_end"]["at"] -= 4000; json.dump(d, open(p,"w"))' "$T/repo/.git/claude/after-landed.json" "$BR-dw-closed"
LANDED_PRS="$T/no-such.json" DISPATCH_QUEUE_NOW=$(( $(date +%s) + 49 * 3600 )) python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(gone) $(grep -c '"card": "after-overdue"' "$QL")" "1 0" "  GitHub silent since, past the bound: no second card for one cause"
check "$(qget repo--dw-next state after | grep -c "queued .*dw-closed\"")" "1" "  the entry queued on the same predecessor, never repointed"
qreset
pred dw-late > /dev/null
enq dw-late > /dev/null; enq dw-one --after "$BR-dw-late" > /dev/null
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-dw-late" "${QC[@]}" > /dev/null
echo '{}' > "$T/prs-none.json"; LANDED_PRS="$T/prs-none.json" python3 "$QB" claim "${QC[@]}" > /dev/null
closedpr "$T/prs-late.json" dw-late open; enq dw-two --after "$BR-dw-late" > /dev/null
LANDED_PRS="$T/prs-late.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(grep '"card": "after-gone"' "$QL" | grep -c '"key": "fleet:repo--dw-two"')" "0" "a pull request opened since GitHub was asked: asked again before a new card, none filed"
qreset
pred dw-slow > /dev/null
enq dw-patient --after "$BR-dw-slow" > /dev/null
python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1; python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(grep -c '"card": "after-' "$QL")" "0" "a predecessor that is only slow: no card"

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
eval "$(sed -n '/^after_merge() {/,/^}/p; /^merge_run_left() {/,/^}/p; /^merge_id() {/,/^}/p; /^lock_live() {/,/^}/p; /^unmerged_z() {/,/^}/p; /^unmerged_said() {/p; /^sm_left=/p; /^lend_traps() {/,/^}/p; /^unlend_traps() /p; /^merge_conflict() {/,/^}/p; /^plan_work() {/,/^}/p; /^read_mode() {/,/^}/p' "$B/dispatch")"
core="${core:-$(cd "$B/../../regatta/hooks" && pwd)}"; start_floor_gate() { :; }   # the floor's own cases: 3k, 3n and test_queue
git -C "$T/repo" fetch -q origin
git -C "$T/repo" worktree add -q "$T/wt" -b "$BR-next" origin/main 2>/dev/null
(cd "$T/wt" && echo n > f-next && git add -A && git commit -qm next)
pred epsilon > /dev/null; land epsilon
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"
  after_merge; echo "rc=$?"; after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== --after: merged origin/main into $BR-next (a merge, never a rebase)" "a claimed run merges origin/main into its branch"
check "$(git -C "$T/wt" rev-list --parents -n1 HEAD | wc -w | tr -d ' ')" "3" "  a merge commit (two parents), its own commit kept"
check "$(git -C "$T/wt" log -1 --format=%B)" "Merge origin/main: this step's predecessors landed there (1) (dispatch --after)" \
  "  its message counts the predecessors and names no branch, so no host"
has "$T/out" "holds origin/main already" "  again: nothing to merge"
"${OG[@]}" checkout -q -B main origin/main; echo main-side > "$T/other/f-next"; "${OG[@]}" add -A; "${OG[@]}" commit -qm clash; "${OG[@]}" push -q origin main
(cd "$T/wt" && echo branch-side > f-next && git commit -qam mine)
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"; mode=ask
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAILED: merging origin/main into $BR-next conflicts (--after); not running" "a conflicting merge: FAILED"
check "$([ -e "$(git -C "$T/wt" rev-parse --git-dir)/MERGE_HEAD" ] && echo merging || echo clean)" "clean" "  and aborted, the worktree as it was"
has "$T/out" "== --after: unmerged f-next" "  naming the unmerged path"
# queue-no-eat S14, fix round 2: a merge already open (a person's, or a killed run's) is a person's merge state, its own
# class, never merge-conflict's wake; the open merge is left as it stands
git -C "$T/wt" merge -q origin/main > /dev/null 2>&1
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; queue_refused() { return 1; }
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAILED: a merge is already open in $T/wt; not running" "a merge already open: not running"
has "$T/out" "FAIL_CLASS=job:merge-left" "  a person's merge state in its own class"
hasnt "$T/out" "merge-conflict" "  never merge-conflict's wake"
check "$([ -e "$(git -C "$T/wt" rev-parse --git-dir)/MERGE_HEAD" ] && echo merging || echo clean)" "merging" "  the open merge left as it stands"
git -C "$T/wt" merge --abort
# node-git-identity: a merge git refuses with no conflict (no committer identity on this host, as a node's plain
# hostname gave none) is a host failure, handed back through host_fail; never "conflicts", which dropped the entry.
# under set -u bash 3.2 (the Macs' nightly) reads an empty array as unbound: qctx is never empty here, and the one-shot
# has its predecessor's landing stubbed
git -C "$T/wt" reset -q --hard origin/main; (cd "$T/wt" && echo n2 > f-next2 && git add -A && git commit -qm next2)
main_edit f-other "main moves on, no clash"
printf '[init]\n\tdefaultBranch = main\n' > "$T/noident"
eval "$(sed -n '/^host_fail() {/,/^}/p; /^queue_refused() {/,/^}/p' "$B/dispatch")"
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq=""; self_host=laptop   # a one-shot: the real host_fail says FAILED
  dry=0; start=0; probe=0
  python3() { if [ "${2:-}" = judge ]; then echo "landed stub"; return 0; fi; command python3 "$@"; }
  export GIT_CONFIG_GLOBAL="$T/noident" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=user.useConfigOnly GIT_CONFIG_VALUE_0=true
  unset GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL EMAIL
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAILED: merging origin/main into $BR-next failed on laptop with no conflict (--after; git: fatal: " "no committer identity: a host failure with git's own words"
hasnt "$T/out" "conflicts (" "  never called a conflict"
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
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"; mode=ask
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
( here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wt"; branch="$BR-next"; afters=("$BR-epsilon"); fromq="fleet:x"; p_merge="$T/no-list-merge"; mode=ask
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

echo "fire-merge-main: a run with no --after starts on current main; only a conflict no merge run settled stops it"
eval "$(sed -n '/^fit_screen_name() {/,/^}/p; /^screen_guard() {/,/^}/p; /^screen_live() {/,/^}/p; /^base_merge() {/,/^}/p; /^base_unmerge() {/,/^}/p; /^base_took() /p; /^base_back() /p' "$B/dispatch")"
git -C "$T/repo" fetch -q origin
git -C "$T/repo" worktree add -q "$T/wtb" -b "$BR-base" origin/main 2>/dev/null
(cd "$T/wtb" && echo b > f-base-own && git add -A && git commit -qm "Seed: base")
main_edit f-base-main "main moves past the seed"
# base_merge in a subshell with the fire path's variables; BM_WORD is wharf-runs/base-merge in the config for this
# call alone (base_merge reads it from a fresh dispatch), BM_UNDO runs base_unmerge after it, as an exit with no
# session started does
bmvars() { here="$(dirname "$B")"; repo="$T/repo"; wt="$T/wtb"; branch="$BR-base"; dforge=github; cache="$T/bmcache"; core="$(cd "$B/../../regatta/hooks" && pwd)"
  rname=repo; topic=base; p_merge=""; bm_tip=""; bm_pre=""; bm_live=""; fromq=""; afters=(); sm_left=0; sm_left_ref=""; mode=ask; self_host=laptop; }
bm() { [ -z "${BM_WORD:-}" ] || printf '%s\n' "$BM_WORD" > "$(cfg_own wharf-runs/base-merge)"
  ( bmvars; base_merge "$@"; echo "rc=$? kept=${bm_tip:+yes}"; [ -z "${BM_UNDO:-}" ] || { m="$bm_tip"; base_unmerge; [ "${bm_undone:-}" != "$m" ] || echo "undone said"; } ) > "$T/out" 2>&1
  [ -z "${BM_WORD:-}" ] || rm -f "$(cfg_own wharf-runs/base-merge)"; }
mergehead() { [ -e "$(git -C "$T/wtb" rev-parse --git-dir)/MERGE_HEAD" ] && echo merging || echo clean; }
seed=$(git -C "$T/wtb" rev-parse HEAD)
bm
has "$T/out" "== base merge: merged origin/main into $BR-base (main ahead by 1; a merge, never a rebase)" "a branch behind main: origin/main merged in before its run"
has "$T/out" "rc=0 kept=yes" "  and the run starts, the merge kept for it"
check "$(git -C "$T/wtb" rev-list --parents -n1 HEAD | wc -w | tr -d ' '):$(git -C "$T/wtb" rev-parse HEAD^1)" "3:$seed" "  a merge commit, the seed its first parent"
check "$(git -C "$T/wtb" log -1 --format=%s)" "Merge origin/main: the run starts on current main (dispatch)" "  its message says why"
check "$(cat "$T/wtb/f-base-main")" "main moves past the seed" "  main's change in the run's tree"
bmkept=$(git -C "$T/wtb" rev-parse HEAD); git -C "$T/wtb" reset -q --hard "$seed"
printf '{"scopes": {"zeta": {"confidential": true, "repos": []}}}' > "$T/hw-scoped.json"
( export CLAUDE_REPOS_JSON="$T/hw-scoped.json" GIT_AUTHOR_EMAIL="t@"zeta-agent.tail.test GIT_COMMITTER_EMAIL="t@"zeta-agent.tail.test; bm )
check "$(git -C "$T/wtb" log -1 --format='%an %ae %cn %ce')" "node node@node node node@node" "  on a host whose git address names a confidential scope: a stand-in's merge (scope-host-names)"
printf '{"scopes":' > "$T/hw-scoped.json"; git -C "$T/wtb" reset -q --hard "$seed"
( export CLAUDE_REPOS_JSON="$T/hw-scoped.json"; bm )
check "$(git -C "$T/wtb" log -1 --format='%an %ce')" "dispatch dispatch@dispatch" "    and under a torn registry a fixed name, no host's"
printf '{"scopes": {"zeta": {"confidential": true, "repos": []}}}' > "$T/hw-scoped.json"
mkdir -p "$T/hw-badcfg/regatta"; echo not/absolute > "$T/hw-badcfg/regatta/projects"   # a config the core will not load
check "$(REGATTA_CONFIG="$T/hw-badcfg" CLAUDE_REPOS_JSON="$T/hw-scoped.json" wt="$T/wtb" merge_id 2> "$T/out" | tr '\n' ' ')" \
  "GIT_AUTHOR_EMAIL=dispatch@dispatch GIT_AUTHOR_NAME=dispatch GIT_COMMITTER_EMAIL=dispatch@dispatch GIT_COMMITTER_NAME=dispatch " \
  "    as it is where the core does not load, which has judged nothing"
has "$T/out" "== git identity: the core gave none (exit 1)" "    and the log says so"
mkdir -p "$T/hw-oldcore/hooks" "$T/hw-oldcore/bin"; printf 'import sys\nsys.exit(2)\n' > "$T/hw-oldcore/bin/regatta"
check "$(core="$T/hw-oldcore/hooks" wt="$T/wtb" merge_id 2>&1)" "" "    a core from before the command: git's own names, as before"
# the session's own names: a registry torn for a moment does not name the whole run (session_ident asks again)
eval "$(sed -n '/^session_ident() {/,/^}/p' "$B/dispatch")"
sid() ( torn=$1; whole=$2; : > "$T/sid"   # torn for so many waits, then what the whole registry gives
  sleep() { echo s >> "$T/sid"; }
  merge_id() { if [ "$(wc -l < "$T/sid")" -lt "$torn" ]; then echo GIT_AUTHOR_NAME=dispatch; else echo "$whole"; fi; }
  echo "$(session_ident)/$(wc -l < "$T/sid" | tr -d ' ')" )
check "$(sid 0 '') $(sid 2 '') $(sid 1 GIT_AUTHOR_NAME=node) $(sid 9 '')" "/0 /2 GIT_AUTHOR_NAME=node/1 GIT_AUTHOR_NAME=dispatch/3" \
  "    a registry torn as the run starts is read again before its session is named, the fixed name only where it stays torn"
said() ( bad=$1; : > "$T/sid"   # a core that fails so many times, then answers that git's own names serve
  sleep() { :; }
  merge_id() { echo s >> "$T/sid"; if [ "$(wc -l < "$T/sid")" -le "$bad" ]; then echo GIT_AUTHOR_NAME=dispatch; echo "gave none" >&2; fi; }
  session_ident 2>&1 | tr '\n' ' ' )
check "$(said 1)/$(said 9)" " /gave none GIT_AUTHOR_NAME=dispatch " "    the log says the core gave none only where that answer stands"
git -C "$T/wtb" reset -q --hard "$bmkept"
merged=$(git -C "$T/wtb" rev-parse HEAD)
bm
has "$T/out" "== base merge: $BR-base holds origin/main already" "a branch that holds main: no merge"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  no merge commit made"
has "$T/out" "rc=0 kept=" "  and the run starts"
main_edit f-base-main "main moves again"
BM_UNDO=1 bm
has "$T/out" "== base merge: taken back, no run started on it ($BR-base at ${merged:0:10} again)" "a merge no session took: taken back at exit"
check "$(git -C "$T/wtb" rev-parse HEAD):$(mergehead)" "$merged:clean" "  the branch at its own tip again, nothing left open"
has "$T/out" "undone said" "  and the merge is named for the try's receipt, whose record may hold it as the end (queue-root-cause S18)"
# the mark holds until a session starts: a refusal or hand-back before it takes the merge back before its word
eval "$(sed -n '/^cleanup() {/,/^}/p; /^queue_claim_lost() {/,/^}/p' "$B/dispatch")"
main_edit f-base-main "main moves for cleanup"
( bmvars; drop_lock() { :; }; rm_job() { :; }; fromq=""; landq=""; dry=0; qdone=0; qsig=""; qnoclaim=""; qchain=""
  unset DISPATCH_LABEL; trap cleanup EXIT; base_merge; echo "merged=$bm_tip" ) > "$T/out" 2>&1
has "$T/out" "== base merge: merged origin/main into $BR-base" "cleanup itself, after a merge no session took:"
has "$T/out" "== base merge: taken back, no run started on it ($BR-base at ${merged:0:10} again)" "  taken back at exit"
check "$(git -C "$T/wtb" rev-parse HEAD):$(mergehead)" "$merged:clean" "  the tip went back"
( bmvars; dry=1; start=0; probe=0; base_merge; queue_refused "the run cap (2 of 2 busy on laptop)"; echo "rc=$? tip=$bm_tip" ) > "$T/out" 2>&1
has "$T/out" "== base merge: taken back, no run started on it" "a hand-back road (the run cap's queue_refused): taken back before its word"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the tip went back"
( bmvars; lose_queue_join() { :; }; state="$T/none.json"; cpid=""; base_merge; base_took
  echo "taken=${bm_tip:-none} live=${bm_live:+yes}"; queue_claim_lost; echo "after=${bm_tip:-none}" ) > "$T/out" 2>&1
has "$T/out" "taken=none live=yes" "a session started on it (base_took): the mark moves off bm_tip, no exit takes it back"
has "$T/out" "== base merge: taken back, no run started on it" "  its claim moved before any turn (queue_claim_lost): given back, taken back"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the tip went back"
# answer-road-redo S4: a vendor run the owner's C stopped ran nothing and pushed nothing, so its base merge goes back
# too; run_vendor's own lines, on the state run-vendor writes
eval "stop_back() {
$(sed -n '/^  if .*owner_stop/,/^  fi/p' "$B/dispatch")
}"
printf '{"owner_stop": true, "tip": "the merge"}' > "$T/stop.json"; printf '{"outcome": "held"}' > "$T/held.json"
( bmvars; state="$T/stop.json"; base_merge; base_took; stop_back; echo "after=${bm_tip:-none}" ) > "$T/out" 2>&1
has "$T/out" "== base merge: taken back, no run started on it" "an answered Cap park C: the merge no run used is taken back"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the tip went back"
check "$(python3 -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s["tip"], s["owner_stop"])' "$T/stop.json")" "$merged True" \
  "  and the run's record names it, not the merge"
( bmvars; state="$T/held.json"; base_merge; base_took; stop_back ) > "$T/out" 2>&1
hasnt "$T/out" "taken back" "  any other held end keeps it"
git -C "$T/wtb" reset -q --hard "$merged"
( bmvars; dry=1; start=0; probe=0; base_merge; base_took; queue_refused "after a turn"; echo "kept=$(git -C "$wt" rev-parse HEAD)" ) > "$T/out" 2>&1
hasnt "$T/out" "taken back" "a session that took it: a later refusal never takes it back"
git -C "$T/wtb" reset -q --hard "$merged"
( bmvars; base_merge; (cd "$wt" && echo own > f-base-turn && git add -A && git commit -qm turn); base_unmerge
  echo "tip=$(git -C "$wt" log -1 --format=%s)" ) > "$T/out" 2>&1
has "$T/out" "== base merge: kept, $BR-base moved past it" "a commit after the merge: base_unmerge keeps it, said"
has "$T/out" "tip=turn" "  the commit stands"
git -C "$T/wtb" reset -q --hard "$merged"
# each launch takes it (base_took): run_headless and run-vendor before their session, run_rc once its screen started,
# and park-prevention S3's run_remedy before its launcher
check "$(grep -c '^  base_took' "$B/dispatch")" "4" "each road's launch takes the merge (base_took, four roads)"
check "$(sed -n '/^queue_started() {/,/^}/p' "$B/dispatch" | grep -c 'bm_tip=')" "0" "  queue_started no longer clears it before any turn"
main_edit f-clash "main side"
(cd "$T/wtb" && echo branch-side > f-clash && git add -A && git commit -qm clash)
own=$(git -C "$T/wtb" rev-parse HEAD)
bm vendor
has "$T/out" "== base merge: conflicts in f-clash: left to run-vendor's merge" "a vendor build's conflict: aborted, left to run-vendor, the path named"
has "$T/out" "rc=0 kept=" "  and the run starts all the same"
hasnt "$T/out" "FAILED" "  no FAILED"
check "$(git -C "$T/wtb" rev-parse HEAD):$(mergehead)" "$own:clean" "  the branch as it was, no merge open"
bm   # a Claude build's, in mode ask: its merge run refuses (the merge-run road's own cases: ships-default S2 below)
has "$T/out" "FAILED: merging origin/main into $BR-base conflicts (base merge); not running" "a Claude build's conflict its merge run refuses: no start (R9)"
has "$T/out" "rc=1 kept=" "  the fire path stops"
check "$(git -C "$T/wtb" rev-parse HEAD):$(mergehead)" "$own:clean" "  the branch as it was, no merge open"
BM_WORD=off bm
has "$T/out" "== base merge: off (wharf-runs/base-merge); the run starts on its own base" "wharf-runs/base-merge off: no merge"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$own" "  the branch untouched though main moved"
echo local > "$T/wtb/f-base-own"
bm
has "$T/out" "== base merge: uncommitted work in $T/wtb; the run starts on its own base, that work as it stands" "uncommitted tracked work: left as it stands, unmerged"
check "$(git -C "$T/wtb" rev-parse HEAD):$(cat "$T/wtb/f-base-own")" "$own:local" "  the tip and the work untouched"
git -C "$T/wtb" checkout -q -- f-base-own
git -C "$T/wtb" reset -q --hard "$merged"   # off the clash: main's next merge is clean
# an origin that does not answer (a url given by GIT_CONFIG_* is a second url, and fetch takes the first: set it)
git -C "$T/repo" remote set-url origin "$T/no-such-origin.git"
bm
git -C "$T/repo" remote set-url origin "$T/origin.git"
has "$T/out" "== base merge: origin/main did not fetch (" "a fetch that fails: said"
has "$T/out" "rc=0 kept=" "  and the run starts on its own base"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the branch as it was"
( export GIT_CONFIG_GLOBAL="$T/noident" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=user.useConfigOnly GIT_CONFIG_VALUE_0=true
  unset GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL EMAIL; bm )
has "$T/out" "== base merge: git refused to merge origin/main with no conflict (git: fatal: " "no committer identity (a node's or builder's): git's own words"
has "$T/out" "rc=0 kept=" "  and the run starts on its own base"
check "$(git -C "$T/wtb" rev-parse HEAD):$(mergehead)" "$merged:clean" "  the branch as it was, no merge open"
# the fire path's two lines, as dispatch has them: --after's strict merge where the step waits on a predecessor,
# else the base merge; an --after conflict is still FAILED and starts nothing
callsite=$(grep -E '^  \[ \$\{#afters\[@\]\} -(eq|gt) 0 \] \|\| (after_merge|base_merge)' "$B/dispatch")
check "$(printf '%s\n' "$callsite" | wc -l | tr -d ' ')" "2" "the fire path holds one merge line for each road"
(cd "$T/wtb" && echo branch-side > f-clash && git add -A && git commit -qm clash)
own=$(git -C "$T/wtb" rev-parse HEAD)
( bmvars
  afters=("$BR-epsilon"); fromq="fleet:x"; brief_afters=()
  eval "$callsite"; echo "past the merge lines" ) > "$T/out" 2>&1
has "$T/out" "FAILED: merging origin/main into $BR-base conflicts (--after); not running" "an --after step's conflict: still FAILED"
hasnt "$T/out" "past the merge lines" "  and no run starts"
hasnt "$T/out" "== base merge:" "  the base merge never runs beside --after"
( bmvars
  afters=(); fromq=""; brief_afters=(); merge_for=vendor
  eval "$callsite"; echo "past the merge lines" ) > "$T/out" 2>&1
has "$T/out" "== base merge: conflicts in f-clash: left to run-vendor's merge" "the same conflict in a vendor build with no --after: one line"
has "$T/out" "past the merge lines" "  and the run goes on"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$own" "  on its own base"
( bmvars; brief_afters=(); merge_for=""
  eval "$callsite"; echo "past the merge lines" ) > "$T/out" 2>&1
has "$T/out" "FAILED: merging origin/main into $BR-base conflicts (base merge); not running" "  in a Claude build whose merge run refuses: FAILED"
hasnt "$T/out" "past the merge lines" "  and no run starts"
check "$(grep -c '^  if vendor_pending || { \[ -n "\$remedy_code" \] && \[ -n "\$fromq" \]; }; then merge_for=vendor; fi$' "$B/dispatch")" "1" "  the fire path says which build it is (vendor or claimed remedy)"
merge_for_line=$(sed -n '/^  merge_for=""$/{N;p;}' "$B/dispatch")
check "$( ( vendor_pending() { return 1; }; remedy_code=merge; fromq=fleet:x; eval "$merge_for_line"; echo "$merge_for" ) )" "vendor" \
  "  a claimed remedy leaves an origin/main conflict to run-vendor's merge"
check "$( ( vendor_pending() { return 1; }; remedy_code=merge; fromq=""; eval "$merge_for_line"; echo "$merge_for" ) )" "" \
  "  a direct non-queued run with DISPATCH_REMEDY stays on the Claude merge road"
check "$( ( vendor_pending() { return 1; }; remedy_code=""; fromq=fleet:x; eval "$merge_for_line"; echo "$merge_for" ) )" "" \
  "  a plain claimed Claude build stays on the Claude merge road"
check "$( ( vendor_pending() { return 0; }; remedy_code=""; fromq=""; eval "$merge_for_line"; echo "$merge_for" ) )" "vendor" \
  "  a vendor build leaves its conflict to run-vendor's merge"
check "$(sed -n '/^  if \[ "\$sm_left" = 1 \]; then$/,/^  fi$/p' "$B/dispatch" | grep -c 'after_merge || exit 1; else base_merge || exit 1')" "1" \
  "  a vendor build that fell back to Claude takes the conflict left to run-vendor by its own road"
# a merge run left alive in the worktree: no run starts beside it, whichever build
touch "$(git -C "$T/wtb" rev-parse --absolute-git-dir)/claude/merge-run-left" 2>/dev/null \
  || { mkdir -p "$(git -C "$T/wtb" rev-parse --absolute-git-dir)/claude"; touch "$(git -C "$T/wtb" rev-parse --absolute-git-dir)/claude/merge-run-left"; }
bm vendor
has "$T/out" "FAILED: a merge run was left alive in $T/wtb (set); not running" "a merge run left alive in the worktree: no start"
has "$T/out" "rc=1" "  the fire path stops"
rm -f "$(git -C "$T/wtb" rev-parse --absolute-git-dir)/claude/merge-run-left"
check "$(awk '/landed.py" judge "\$wt" "\$branch" --required-tip/ && !j {j=NR} /\|\| base_merge/ && !m {m=NR} END {print (j && m && j < m) ? "before" : "after"}' "$B/dispatch")" \
  "before" "the landed proof reads the tip before the base merge, as before --after's"
check "$(awk '/restore-brief "\$wt"/ && !r {r=NR} /^  brief="\$wt\/\$rel"/ && !b {b=NR} /\|\| base_merge/ && !m {m=NR} /shipqueue.py" step/ && !s {s=NR} END {print (r && b && m && s && r < m && b < m && m < s) ? "between" : "out of place"}' "$B/dispatch")" \
  "between" "  once the brief is found (restore-brief judges its receipt on the unmerged tip), before its doc is read"
# an open merge (an interrupted run's, conflicted): left as it stands, MERGE_HEAD kept for the next turn
git -C "$T/wtb" reset -q --hard "$merged"
(cd "$T/wtb" && echo branch-side > f-clash && git add -A && git commit -qm clash)
own=$(git -C "$T/wtb" rev-parse HEAD)
git -C "$T/wtb" merge -q origin/main > /dev/null 2>&1
bm
has "$T/out" "== base merge: a merge is already open in $T/wtb; the run starts as it stands" "an open conflicted merge: already open, said"
check "$(mergehead)" "merging" "  MERGE_HEAD still there"
git -C "$T/wtb" merge --abort
git -C "$T/wtb" reset -q --hard "$merged"
# a path main adds standing ignored here: git would stop on it with no conflict
main_edit f-added "main adds a file"
printf 'f-added\n' >> "$(git -C "$T/wtb" rev-parse --git-path info/exclude)"
echo local-ignored > "$T/wtb/f-added"
bm
has "$T/out" "== base merge: origin/main adds a path that stands untracked or ignored in $T/wtb (f-added); the run starts on its own base" \
  "a path main adds standing ignored in the worktree: skipped, the path named"
check "$(git -C "$T/wtb" rev-parse HEAD):$(cat "$T/wtb/f-added")" "$merged:local-ignored" "  the tip and the file untouched"
rm -f "$T/wtb/f-added"
# a screen of this topic still listed: run_rc's refusal, met before the merge
mkdir -p "$T/bmcache/screen"
printf '#!/bin/sh\nprintf "There is a screen on:\\n\\t4242.run-repo-base\\t(Detached)\\n"\nexit 1\n' > "$T/bmscreen"; chmod +x "$T/bmscreen"
DISPATCH_SCREEN="$T/bmscreen" bm
has "$T/out" "== base merge: a run of base is still going (screen run-repo-base); its tree is left as it stands" "a screen of the topic listed: no merge under a live run"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the tip untouched"
# literal dot in topic name: regex '.' would match baseXv1; literal comparison matches only base.v1
printf '#!/bin/sh\nprintf "There is a screen on:\\n\\t4242.run-repo-baseXv1\\t(Detached)\\n"\nexit 1\n' > "$T/bmscreen-dot"
chmod +x "$T/bmscreen-dot"
( bmvars; topic="base.v1"; DISPATCH_SCREEN="$T/bmscreen-dot" base_merge ) > "$T/out" 2>&1
has "$T/out" "== base merge: merged origin/main into $BR-base" "a literal dot in topic: baseXv1 does not block base.v1"
git -C "$T/wtb" reset -q --hard "$merged"
printf '#!/bin/sh\nprintf "There is a screen on:\\n\\t4242.run-repo-base.v1\\t(Detached)\\n"\nexit 1\n' > "$T/bmscreen-dot2"
chmod +x "$T/bmscreen-dot2"
( bmvars; topic="base.v1"; DISPATCH_SCREEN="$T/bmscreen-dot2" base_merge ) > "$T/out" 2>&1
has "$T/out" "== base merge: a run of base.v1 is still going (screen run-repo-base.v1); its tree is left as it stands" \
  "  while exact base.v1 listed on nonzero -ls blocks the merge"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the tip stays put"
# shortened target and legacy full name both block on nonzero -ls exit
BM_LONG="base-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
BM_SOCK=$(python3 "$B/dispatch-rc" screen-name "run-repo-$BM_LONG" "$T/bmcache/screen")
printf '#!/bin/sh\nprintf "There is a screen on:\\n\\t4242.%s\\t(Detached)\\n"\nexit 1\n' "$BM_SOCK" > "$T/bmscreen-short"
chmod +x "$T/bmscreen-short"
( bmvars; topic="$BM_LONG"; DISPATCH_SCREEN="$T/bmscreen-short" base_merge ) > "$T/out" 2>&1
has "$T/out" "== base merge: a run of $BM_LONG is still going (screen $BM_SOCK); its tree is left as it stands" \
  "a shortened screen target listed on nonzero -ls blocks base_merge"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the tip stays put"
printf '#!/bin/sh\nprintf "There is a screen on:\\n\\t4242.run-repo-%s\\t(Detached)\\n"\nexit 1\n' "$BM_LONG" > "$T/bmscreen-leg"
chmod +x "$T/bmscreen-leg"
( bmvars; topic="$BM_LONG"; DISPATCH_SCREEN="$T/bmscreen-leg" base_merge ) > "$T/out" 2>&1
has "$T/out" "== base merge: a run of $BM_LONG is still going (screen run-repo-$BM_LONG); its tree is left as it stands" \
  "a legacy full screen name listed on nonzero -ls also blocks base_merge"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the tip stays put"
# listing failure skips merge cleanly; impossible SCREENDIR still checks original name so headless/vendor merges run
printf '#!/bin/sh\nexit 2\n' > "$T/bmscreen-fail"; chmod +x "$T/bmscreen-fail"
DISPATCH_SCREEN="$T/bmscreen-fail" bm
has "$T/out" "== base merge: skipped (could not list screens:" "a failing screen -ls skips base_merge"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the tip stays put"
printf '#!/bin/sh\nexit 1\n' > "$T/bmscreen-empty"; chmod +x "$T/bmscreen-empty"
BM_DEEP="$T/dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd"
mkdir -p "$BM_DEEP/screen"
( bmvars; cache="$BM_DEEP"; topic="$BM_LONG"; DISPATCH_SCREEN="$T/bmscreen-empty" base_merge ) > "$T/out" 2>&1
has "$T/out" "== base merge: merged origin/main into $BR-base" \
  "an impossible SCREENDIR still lets base_merge run when no original screen is live (headless/vendor)"
git -C "$T/wtb" reset -q --hard "$merged"
rm -rf "$T/bmcache/screen" "$BM_DEEP"
# the switch, trimmed and lower-cased, read by a fresh dispatch at each call; an unknown word said in the run's log
BM_WORD=" OFF " bm
has "$T/out" "== base merge: off (wharf-runs/base-merge)" "the switch trimmed and lower-cased: ' OFF ' is off"
BM_WORD=maybe bm
has "$T/out" "== base merge: wharf-runs/base-merge reads maybe, which is not off: on, the default here" "  an unknown word: a line in the run's log"
has "$T/out" "== base merge: merged origin/main into $BR-base" "  and it reads on"
git -C "$T/wtb" reset -q --hard "$merged"
# the spawn judgement reads the tip before the merge: unpushed_beyond lists a merge's path both sides changed (--cc),
# so judged at HEAD an inside-scope run's merge of a CHANGELOG would read as unreviewed work (spawn_back, final)
git -C "$T/repo" worktree add -q "$T/wtc" -b "$BR-cc" origin/main 2>/dev/null
main_edit CHANGELOG.md "$(printf 'one\ntwo\nthree\nfour')"
git -C "$T/wtc" pull -q --ff-only origin main
(cd "$T/wtc" && printf "branch's own line\n" >> CHANGELOG.md && git add -A && git commit -qm "the branch's CHANGELOG line" && git push -q origin "$BR-cc")
"${OG[@]}" fetch -q origin; "${OG[@]}" checkout -q -B main origin/main
{ printf "main's new top line\n"; cat "$T/other/CHANGELOG.md"; } > "$T/cl" && mv "$T/cl" "$T/other/CHANGELOG.md"
"${OG[@]}" commit -qam "main adds a CHANGELOG line"; "${OG[@]}" push -q origin main; "${OG[@]}" checkout -q --detach
( bmvars; wt="$T/wtc"; branch="$BR-cc"; base_merge; echo "pre=$bm_pre" ) > "$T/out" 2>&1
has "$T/out" "== base merge: merged origin/main into $BR-cc" "a pushed CHANGELOG line, and main adds one to the same file: merged clean"
pre=$(sed -n 's/^pre=//p' "$T/out")
ub() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.unpushed_beyond(sys.argv[2], sys.argv[3], "cc"))' "$B/../lib" "$T/wtc" "$1"; }
check "$(ub HEAD)" "['CHANGELOG.md']" "  judged at HEAD, the merge reads as unpushed work (--cc)"
check "$(ub "$pre")" "[]" "  judged at the tip before it, nothing: the inside-scope judgement passes"
check "$(grep -c 'spawn_judge "\$wt" "\${stored_pre:-\${bm_pre:-HEAD}}"' "$B/dispatch")" "2" "  both fire-path judgements (dispatch's, run_vendor's) read that tip"
# an --after merge is judged at HEAD, whatever answers went in under it: a merge run may have typed its resolution
judged() { ( eval "$(sed -n '/^after_judged() {/,/^}/p' "$B/dispatch")"; wt="$T/wtc"; bm_pre=""; stored_pre=answers; after_judged "$1"; echo "${stored_pre:-${bm_pre:-HEAD}}" ); }
check "$(judged "$pre") $(judged "$(git -C "$T/wtc" rev-parse HEAD)")" "HEAD answers" "an --after merge that moved the tip: the spawn check reads HEAD; none made: the tip before the answers"
check "$(grep -A2 -E '^ .*after_merge .*\|\| exit 1' "$B/dispatch" | grep -cE '^ +(\[ .* \|\| )?after_judged "\$mpre"$')" "2" "  asked after each of the two"
# fix round 2: the switch's word survives the startup's own warnings, a live lock holds the tree, and the two
# no-turn roads of the launch take the merge back
printf 'laptop:x\n' > "$(cfg_own wharf-runs/run-cap)"
BM_WORD=off bm
rm -f "$(cfg_own wharf-runs/run-cap)"
has "$T/out" "== base merge: off (wharf-runs/base-merge)" "a run-cap line that is no cap warns first, and off still reads off"
hasnt "$T/out" "run-cap" "  the startup's own warning is not relayed"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  no merge"
HK="$(cd "$B/../../regatta/hooks" && pwd)"
owner() { python3 -c 'import sys, time; sys.path.insert(0, sys.argv[1]); import common; common.write_owner(sys.argv[2], sys.argv[3], "b", handover=(time.time() if sys.argv[4] == "1" else None))' \
  "$HK" "$(git -C "$T/wtb" rev-parse --absolute-git-dir)/claude" "$1" "$2"; }
mkdir -p "$(git -C "$T/wtb" rev-parse --absolute-git-dir)/claude"
owner s-person 0
( bmvars; base_merge; echo "tip=${bm_tip:-none}" ) > "$T/out" 2>&1
has "$T/out" "== base merge: session s-person holds $T/wtb (its lock is live); the run starts on its own base" \
  "a live session's lock on the worktree (a person's tab): no merge under it"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the tip untouched"
owner s-person 1
( bmvars; base_merge; echo "tip=${bm_tip:-none}" ) > "$T/out" 2>&1
has "$T/out" "== base merge: merged origin/main into $BR-base" "  a lock handed over (a typed dispatch's): merged"
rm -f "$(git -C "$T/wtb" rev-parse --absolute-git-dir)/claude/owner.json"
git -C "$T/wtb" reset -q --hard "$merged"
# run_vendor's refusal for now (vrc=4, run-vendor's own, before any turn): its stand-in run-vendor passes the pre-flight
# and refuses the run; the rest of the road stubbed
mkdir -p "$T/vh/bin"
cat > "$T/vh/bin/run-vendor" <<'PY'
import json, os, sys
if "--preflight" in sys.argv:
    sys.exit(0)
print("words=%s" % [os.environ.get(k) for k in ("REGATTA_QUEUE_ACTOR", "AUTOFINISH_SWEEP")])
path = sys.argv[sys.argv.index("--record") + 1]
with open(path) as f:
    state = json.load(f)
state.update(ended=1, end_reason="vendor start refused: another session holds this worktree")
with open(path, "w") as f:
    json.dump(state, f)
sys.exit(4)
PY
printf 'print(0)\n' > "$T/vh/bin/dispatch-rc"
eval "$(sed -n '/^run_vendor() {/,/^}/p' "$B/dispatch")"
( bmvars; base_merge; echo "merged=$bm_tip"; here="$T/vh"
  spawn_judge() { return 0; }; record_dispatched() { return 0; }; roomy() { return 0; }; refresh_cap() { :; }; take_lock() { return 0; }
  own_full() { return 1; }; pcap() { echo 9; }; qreserved() { echo 0; }; start_floor_gate() { :; }; skipper_chain() { :; }
  resolve_mode() { :; }; queue_start_fence() { :; }; new_state() { state="$T/vstate.json"; echo '{}' > "$state"; }
  chain_record() { :; }; record() { :; }; drop_lock() { :; }; queue_started() { :; }; owed_claim() { :; }; set_fail_class() { :; }
  caffeinate() { :; }; pstart() { echo 0; }; log="$T/vlog"; crec=(x=y)
  vendor_cancelled=0; arm_word=""; harness=""; model_given=0; effort_given=0; vendor_cli=x; vendor_kind=x; model=m; effort=e
  brief="$T/wtb/f-base-own"; rel=f-base-own; max_s=60; sid=s-vendor; mode_torn=1; chain=(); qcode=""; dry=1; start=0; probe=0; self_host=laptop; fromq=""
  export REGATTA_QUEUE_ACTOR=tick AUTOFINISH_SWEEP=1
  run_vendor; echo "past run_vendor" ) > "$T/out" 2>&1
has "$T/out" "== base merge: merged origin/main into $BR-base" "run_vendor's refusal for now (vrc=4):"
has "$T/out" "words=[None, None]" "  the vendor's launcher carries neither the put's actor nor the sweep's mark (queue-root-cause S15)"
check "$(grep -A3 '^  env -u DISPATCH_MODE -u REGATTA_QUEUE_ACTOR -u AUTOFINISH_SWEEP ' "$B/dispatch" | grep -c '^  python3 "$here/bin/run-vendor" "$wt" --cli')" "2" "  nor does a remedy's"
has "$T/out" "== base merge: taken back, no run started on it ($BR-base at ${merged:0:10} again)" "  the merge taken back before the queue's word"
has "$T/out" "FAILED: another session holds this worktree" "  and the refusal cause said"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the tip went back"
git -C "$T/wtb" reset -q --hard "$merged"
# run_rc's never-started block, twice (dispatch-rc NEVER_STARTED): each try takes the merge as its screen starts
rcblock=$(awk '/^  run_rc "\$prompt" "\$wt"/ && !s {s=1} s && /^  echo "== exit \$rc at/ {exit} s {print}' "$B/dispatch")
( bmvars; base_merge
  run_rc() { base_took; tries=$((tries + 1)); return 3; }; tries=0
  queue_unstart() { :; }; set_fail_class() { :; }; take_lock() { return 0; }; own_full() { return 1; }; start_floor_gate() { :; }
  drop_lock() { :; }; dry=1; start=0; probe=0; prompt=p; self_host=laptop
  eval "$rcblock"; echo "tries=$tries tip=${bm_tip:-none}" ) > "$T/out" 2>&1
has "$T/out" "FAILED: never started interactively, twice" "run_rc never started, twice:"
has "$T/out" "== base merge: taken back, no run started on it ($BR-base at ${merged:0:10} again)" "  the merge taken back before host_fail's word"
has "$T/out" "tries=2 tip=none" "  after both tries"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  the tip went back"
# fix round 3: a session a lost claim ended that outlives the wait keeps the merge; a lock that does not read holds
# the tree; a switch read that fails says why
git -C "$T/wtb" reset -q --hard "$merged"
( bmvars; lose_queue_join() { :; }; state="$T/none.json"
  sh -c 'trap "" TERM; sleep 30' & cpid=$!
  base_merge; base_took; queue_claim_lost; kill -9 "$cpid" 2>/dev/null; wait "$cpid" 2>/dev/null
  echo "after=${bm_tip:-none}:${bm_live:-none}" ) > "$T/out" 2>&1
has "$T/out" "== base merge: kept: the session is still ending" "a lost claim's session that ignores TERM past the 10 s wait: the merge kept"
has "$T/out" "after=none:none" "  the mark dropped, so no exit takes it back later"
hasnt "$T/out" "taken back" "  never reset under it"
check "$(git -C "$T/wtb" rev-parse HEAD^1)" "$merged" "  the merge stands"
git -C "$T/wtb" reset -q --hard "$merged"
printf '{"session": "s-x", "branch": "b", "seen": null}\n' > "$(git -C "$T/wtb" rev-parse --absolute-git-dir)/claude/owner.json"
( bmvars; base_merge ) > "$T/out" 2>&1
has "$T/out" "== base merge: $T/wtb's lock could not be read: not merged, the run starts on its own base" "a lock that does not read (seen null): fails closed"
check "$(git -C "$T/wtb" rev-parse HEAD)" "$merged" "  no merge"
rm -f "$(git -C "$T/wtb" rev-parse --absolute-git-dir)/claude/owner.json"
mkdir -p "$T/bh/bin"; printf '#!/bin/sh\necho "dispatch: the config would not read" >&2\nexit 2\n' > "$T/bh/bin/dispatch"; chmod +x "$T/bh/bin/dispatch"
( bmvars; here="$T/bh"; base_merge ) > "$T/out" 2>&1
has "$T/out" "== base merge: dispatch --base-merge gave no word (exit 2: the config would not read): on, the default" "a switch read that fails: its last word said, on"
git -C "$T/wtb" reset -q --hard "$merged"
# its switch is a live limit: dispatch --base-merge, the limits file's trial reader, reads the config and its live layer
check "$("$B/dispatch" --base-merge 2>/dev/null)" "on" "dispatch --base-merge: on by default"
printf 'off\n' > "$(cfg_own wharf-runs/base-merge)"
check "$("$B/dispatch" --base-merge 2>/dev/null)" "off" "  off in the config"
mkdir -p "$(cfg_own live/wharf-runs)"; printf 'on\n' > "$(cfg_own live/wharf-runs/base-merge)"
check "$("$B/dispatch" --base-merge 2>/dev/null)" "on" "  the live layer over the config (regatta limit set)"
rm -f "$(cfg_own live/wharf-runs/base-merge)"; printf 'maybe\n' > "$(cfg_own wharf-runs/base-merge)"
"$B/dispatch" --base-merge > "$T/out" 2>&1
has "$T/out" "wharf-runs/base-merge reads maybe, which is not off: on, the default here" "  a word that is not off reads on, said"
rm -f "$(cfg_own wharf-runs/base-merge)"
# deny-prompting's switch, the same shape: dispatch --deny-prompting, the limits file's trial reader
check "$("$B/dispatch" --deny-prompting 2>/dev/null)" "on" "dispatch --deny-prompting: on by default"
printf ' Off\n' > "$(cfg_own wharf-runs/deny-prompting)"
check "$("$B/dispatch" --deny-prompting 2>/dev/null)" "off" "  off in the config, trimmed and lower-cased"
printf 'on\n' > "$(cfg_own live/wharf-runs/deny-prompting)"
check "$("$B/dispatch" --deny-prompting 2>/dev/null)" "on" "  the live layer over the config (regatta limit set)"
rm -f "$(cfg_own live/wharf-runs/deny-prompting)"; printf 'maybe\n' > "$(cfg_own wharf-runs/deny-prompting)"
"$B/dispatch" --deny-prompting > "$T/out" 2>&1
has "$T/out" "wharf-runs/deny-prompting reads maybe, which is not off: on, the default here" "  a word that is not off reads on, said"
rm -f "$(cfg_own wharf-runs/deny-prompting)"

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
m._LANDED.append(types.SimpleNamespace(judge=lambda *a, **k: (calls.append(1), next(said))[1],
                                     origin_tip=lambda *a: "a" * 40, live_tip=lambda *a: "a" * 40))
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

echo "ships-default S2: start merge on every Claude build, info/attributes, merge-run road and R11 skips"
# D1-A (2026-12-12): base_merge is the one road with no predecessor. s2 sets its variables; a case then names its own
s2() { bmvars; repo="$T/s2-repo"; cache="$T/s2cache"; rname=s2-repo; mode=default; log="$T/s2.log"; }
# 1. No predecessor: merges origin/main; again: holds origin/main already
git init -q --bare "$T/s2-origin.git"
git clone -q "$T/s2-origin.git" "$T/s2-repo" 2>/dev/null
(cd "$T/s2-repo" && printf -- '# S2 repo\n' > AGENTS.md && echo base > base.txt && git add -A && git commit -qm init && git push -q origin main)
git clone -q "$T/s2-origin.git" "$T/s2-other" 2>/dev/null
S2O=(git -C "$T/s2-other")
git -C "$T/s2-repo" worktree add -q "$T/s2-wt" -b "$BR-s2a" origin/main 2>/dev/null
(cd "$T/s2-wt" && echo branch > br.txt && git add -A && git commit -qm "branch work")
"${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo main-moved > "$T/s2-other/m1.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main moves"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
( s2; wt="$T/s2-wt"; branch="$BR-s2a"
  p_merge="$(dirname "$(dirname "$B")")/wharf/bin/list-merge"
  set_fail_class() { :; }
  base_merge; echo "rc=$?"; base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== base merge: merged origin/main into $BR-s2a (main ahead by 1; a merge, never a rebase)" "no predecessor: merges origin/main"
check "$(git -C "$T/s2-wt" rev-list --parents -n1 HEAD | wc -w | tr -d ' ')" "3" "  is a merge commit (two parents)"
check "$(git -C "$T/s2-wt" log -1 --format=%s)" "Merge origin/main: the run starts on current main (dispatch)" "  merge message assumes no predecessor"
has "$T/out" "== base merge: $BR-s2a holds origin/main already" "  main already held: skipped cleanly"
hasnt "$T/out" "--after" "  no --after wording when no predecessor"

# 2. Header conflict (Routed vs Status) with NO committed .gitattributes: list-merge install's info/attributes settles it
"${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
mkdir -p "$T/s2-other/docs"
cat > "$T/s2-other/docs/plan-2026-12-05.md" <<'EOF'
# Plan
Status: answered — 0 of 0 decisions answered · action plan: 0 of 2 steps done
Routed: 2026-12-05T00:00:00Z · page base · claude/test/base

## Action plan

- **S1 — First** · session `worker` · after: — · status: not started

- **S2 — Second** · session `worker` · after: S1 · status: not started
EOF
"${S2O[@]}" add -A; "${S2O[@]}" commit -qm "add plan"; "${S2O[@]}" push -q origin main
git -C "$T/s2-repo" fetch -q origin
git -C "$T/s2-repo" worktree add -q "$T/s2-hdr" -b "$BR-s2hdr" origin/main 2>/dev/null
sed -i.bak 's/page base · claude\/test\/base/page seed · claude\/test\/seed/' "$T/s2-hdr/docs/plan-2026-12-05.md" && rm -f "$T/s2-hdr/docs/plan-2026-12-05.md.bak"
git -C "$T/s2-hdr" commit -qam "Seed: routed"
sed -i.bak -e 's/Status: answered/Status: building/' -e 's/0 of 2 steps done/1 of 2 steps done/' \
  -e 's/after: — · status: not started/after: — · status: done 2026-12-06 claude\/test\/s1/' "$T/s2-other/docs/plan-2026-12-05.md" \
  && rm -f "$T/s2-other/docs/plan-2026-12-05.md.bak"
"${S2O[@]}" commit -qam "S1 landed"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
rm -f "$T/s2-repo/.git/info/attributes"
git -C "$T/s2-repo" config --unset merge.keel.driver 2>/dev/null || true
git -C "$T/s2-repo" config --unset merge.union.driver 2>/dev/null || true
check "$([ -e "$T/s2-hdr/.gitattributes" ] && echo yes || echo no)" "no" "header conflict without .gitattributes: none committed"
( s2; wt="$T/s2-hdr"; branch="$BR-s2hdr"
  p_merge="$(dirname "$(dirname "$B")")/wharf/bin/list-merge"
  set_fail_class() { :; }
  base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "rc=0" "  base_merge settles Routed/Status conflict via list-merge install info/attributes"
has "$T/s2-hdr/docs/plan-2026-12-05.md" "Status: building — 0 of 0 decisions answered · action plan: 1 of 2 steps done" "  main Status kept"
has "$T/s2-hdr/docs/plan-2026-12-05.md" "page seed · claude/test/seed" "  seed Routed kept"
has "$T/s2-repo/.git/info/attributes" "docs/**/*.md merge=keel" "  clone info/attributes carries docs/**/*.md merge=keel"
hasnt "$T/s2-repo/.git/info/attributes" "allowlist" "  never writes .helloworld/allowlist.txt"

# 3. Real conflict going to the merge-run road (R9): resolved, held, wait, and mode=ask
git -C "$T/s2-repo" fetch -q origin
git -C "$T/s2-repo" worktree add -q "$T/s2-cf" -b "$BR-s2cf" origin/main 2>/dev/null
(cd "$T/s2-cf" && echo branch-v > clash.txt && git add -A && git commit -qm "branch clash")
"${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo main-v > "$T/s2-other/clash.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main clash"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
cat > "$T/merge-stub.sh" <<'EOF'
#!/usr/bin/env python3
import json, os, pathlib, re, subprocess, sys
args = sys.argv[1:]
prompt, wt = args[1], args[2]
msid = args[args.index("--session-id") + 1]
action = os.environ.get("STUB_MERGE_ACTION", "resolve")
gd = pathlib.Path(subprocess.check_output(["git", "-C", wt, "rev-parse", "--absolute-git-dir"], text=True).strip()) / "claude"
own = json.loads((gd / "owner.json").read_text()) if (gd / "owner.json").exists() else {}
mark = json.loads((gd / "merge-run-live").read_text())
assert mark["session"] == msid and mark["tip"] in prompt
tag = "merge-run-" + msid
assert mark["tagged"] and mark["tip"] + " -m " + tag in prompt
pathlib.Path(os.environ["STUB_MERGE_SEEN"]).write_text(json.dumps({
    "merge_for": os.environ.get("DISPATCH_MERGE_FOR"),
    "work": os.environ.get("DISPATCH_WORK"),
    "owner_session": own.get("session"),
    "msid": msid,
    "merge_qid": os.environ.get("DISPATCH_MERGE_QID"),
    "receipt": os.environ.get("DISPATCH_MERGE_RECEIPT"),
    "receipt_file": (gd / "merge-receipt").read_text().strip() if (gd / "merge-receipt").exists() else None,
}))
if action == "wait":
    print("FAILED: run cap reached; not running")
    sys.exit(1)
m_tip = re.search(r"git merge --no-edit ([0-9a-f]{7,40})", prompt)
m_ver = re.search(r"Write the file (\S+), one line", prompt)
tip, verdict = m_tip.group(1), pathlib.Path(m_ver.group(1))
subprocess.run(["git", "-C", wt, "merge", "--no-edit", tip, "-m", tag], capture_output=True)
assert (gd.parent / "MERGE_MSG").read_bytes().splitlines()[0] == tag.encode()
if action == "held":
    verdict.write_text("HELD: could not reconcile both intents\n")
    sys.exit(0)
(pathlib.Path(wt) / "clash.txt").write_text("both intents kept\n")
subprocess.run(["git", "-C", wt, "add", "clash.txt"], check=True)
verdict.write_text("MERGED: suites passed\n")
sys.exit(0)
EOF
chmod +x "$T/merge-stub.sh"
# queue-no-eat S14: the launcher checks the staged merge (VENDOR_CHECK: `--only <suite>` or `--local-why`, STUB_CHECK_RC its
# exit) and a judge of another model reads the three diffs before it commits (VENDOR_MERGE_JUDGE, argv `<cli>
# <model>`, the prompt on stdin; STUB_JUDGE pass, fail or crash, each call a line in STUB_JUDGE_SEEN): every merge run
# from here on meets both, so no case reaches the real check or a real model
cat > "$T/merge-judge.sh" <<'EOF'
#!/usr/bin/env python3
import json, os, sys
prompt = sys.stdin.read()
assert prompt.startswith("You judge one git merge.") and "=== MERGE ===" in prompt, prompt[:200]
if os.environ.get("STUB_JUDGE_SEEN"):
    with open(os.environ["STUB_JUDGE_SEEN"], "a") as f:
        f.write(json.dumps({"cli": sys.argv[1], "model": sys.argv[2]}) + "\n")
act = os.environ.get("STUB_JUDGE", "pass")
if act == "crash":
    sys.exit(1)
print(json.dumps({"main": "kept", "branch": "kept" if act == "pass" else "lost",
                  "verdict": "pass" if act == "pass" else "fail", "why": "the stub said " + act}))
EOF
printf '#!/bin/sh\ncase "$2" in --only|--local-why) ;; *) exit 98;; esac\necho "$2 $3" >> "%s/merge-check.calls"\nexit "${STUB_CHECK_RC:-0}"\n' "$T" > "$T/merge-check.sh"
chmod +x "$T/merge-judge.sh" "$T/merge-check.sh"
export VENDOR_MERGE_JUDGE="$T/merge-judge.sh" VENDOR_CHECK="$T/merge-check.sh"
# 3a. mode=ask refuses merge run immediately and parks in job merge-conflict
rm -f "$T/merge-seen.json"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf; mode=ask
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_SEEN="$T/merge-seen.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "rc=1" "real conflict in mode ask: refused, no build start"
has "$T/out" "FAIL_CLASS=job:merge-conflict" "  parks in job merge-conflict"
has "$T/out" "== base merge: unmerged clash.txt" "  names the unmerged path"
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo skipped)" "skipped" "  never starts a merge run in mode ask"
# 3b. MergeWait (dispatch --start refuses): waits, does NOT park in merge-conflict
rm -f "$T/merge-seen.json"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf;
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  queue_refused() { return 1; }
  VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_ACTION=wait STUB_MERGE_SEEN="$T/merge-seen.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "rc=1" "real conflict whose merge run cannot start: waits (exit 1)"
has "$T/out" "FAIL_CLASS=wait:merge-run-wait" "  classified as wait, not merge-conflict"
has "$T/out" "the next step waits for a run to end" "  uses the cap's waiting words"
# 3c. Merge run writes HELD: aborted and parked in job merge-conflict, naming unmerged paths
rm -f "$T/merge-seen.json"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf;
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_ACTION=held STUB_MERGE_SEEN="$T/merge-seen.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "rc=1" "real conflict whose merge run writes HELD: refused"
has "$T/out" "FAIL_CLASS=job:merge-conflict" "  parks in job merge-conflict"
has "$T/out" "== base merge: unmerged clash.txt" "  names the unmerged path"
has "$T/out" "could not reconcile both intents" "  keeps the merge run's reason"
check "$([ -e "$(git -C "$T/s2-cf" rev-parse --git-dir)/MERGE_HEAD" ] && echo merging || echo clean)" "clean" "  tree aborted and clean"
# 3d. Merge run resolves cleanly (new main tip so ledger allows a fresh run): committed with Merge-run trailer
echo main-v2 > "$T/s2-other/clash.txt"; "${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo main-v2 > "$T/s2-other/clash.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main clash 2"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
rm -f "$T/merge-seen.json"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf;
  work_json='{"version":1,"original_id":"aaaaaaaaaaaaaaaaaaaaaaaa","bundle_id":"bbbbbbbbbbbbbbbbbbbbbbbb","kind":"task","members":["unspecified"]}'
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_ACTION=resolve STUB_MERGE_SEEN="$T/merge-seen.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "rc=0" "real conflict resolved by merge run: proceeds (rc=0)"
has "$T/out" "== base merge: merged origin/main into $BR-s2cf (resolved by merge run)" "  logged as resolved by merge run"
check "$(git -C "$T/s2-cf" log -1 --format=%B | grep -c '^Merge-run: suites passed$')" "1" "  committed with Merge-run: suites passed trailer"
check "$(cat "$T/s2-cf/clash.txt")" "both intents kept" "  merged content kept"
check "$(tail -n 1 "$T/merge-check.calls")" "--local-why merge check: the launcher's staged merge" "  the launcher, not the run, checked the staged merge (no module suite: the scoped local line, its reason given)"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1]))[-1]; print(d["check"], d["judge"]["cli"], d["judge"]["model"], d["judge"]["verdict"])' "$(git -C "$T/s2-cf" rev-parse --path-format=absolute --git-common-dir)/claude/merge-runs.json")" \
  "passed claude opus pass" "  and Opus judged the Sonnet run's merge before its commit (S14, D4-A)"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["merge_for"], d["owner_session"]==d["msid"])' "$T/merge-seen.json")" \
  "start-merge:$BR-s2cf True" "  merge run carried non-empty DISPATCH_MERGE_FOR and held worktree owner lock"
check "$(python3 -c 'import json,sys; print(json.loads(json.load(open(sys.argv[1]))["work"])["original_id"])' "$T/merge-seen.json")" "aaaaaaaaaaaaaaaaaaaaaaaa" "  and the work of the build it starts for (work-sizing S10)"
check "$([ -e "$(git -C "$T/s2-cf" rev-parse --git-dir)/claude/owner.json" ] && echo left || echo gone)" "gone" "  owner lock cleaned up after start merge run"
# 3e (round 1's review): the merge run puts back the lock it replaced, dispatch's hand-over to the run included
echo main-v3 > "$T/s2-other/clash.txt"; "${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo main-v3 > "$T/s2-other/clash.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main clash 3"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
CFGD=$(git -C "$T/s2-cf" rev-parse --absolute-git-dir)
mkdir -p "$CFGD/claude"
python3 -c 'import json, sys, time; json.dump({"session": "typed-sid", "branch": sys.argv[2], "seen": time.time(), "handover": True, "handover_by": "dispatch"}, open(sys.argv[1], "w"))' "$CFGD/claude/owner.json" "$BR-s2cf"
rm -f "$T/merge-seen.json"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf;
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_ACTION=resolve STUB_MERGE_SEEN="$T/merge-seen.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "resolved by merge run" "a merge run over dispatch's hand-over lock: resolved"
hasnt "$T/out" "== base merge: == " "  run-vendor's own lines carry one prefix"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("session"), d.get("handover_by"))' "$CFGD/claude/owner.json" 2>/dev/null)" \
  "typed-sid dispatch" "  the hand-over lock written back as it was"
rm -f "$CFGD/claude/owner.json"
# 3f: a vendor build behind predecessors merges before the ship reads; its conflict is left to run-vendor's own merge
echo main-v4 > "$T/s2-other/clash.txt"; "${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo main-v4 > "$T/s2-other/clash.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main clash 4"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
BEFORE_CF=$(git -C "$T/s2-cf" rev-parse HEAD)
rm -f "$T/merge-seen.json"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf; afters=("$BR-epsilon"); fromq="fleet:x"; brief_afters=()
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_ACTION=resolve STUB_MERGE_SEEN="$T/merge-seen.json" after_merge vendor; echo "rc=$?"; echo "sm_left=$sm_left"; echo "sm_left_ref=$sm_left_ref" ) > "$T/out" 2>&1
has "$T/out" "rc=0" "a vendor build's conflict: no refusal here"
has "$T/out" "left to run-vendor's merge" "  left to run-vendor's merge"
hasnt "$T/out" "FAIL_CLASS" "  no class set"
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo skipped)" "skipped" "  no Claude merge run started"
check "$(git -C "$T/s2-cf" rev-parse HEAD)" "$BEFORE_CF" "  HEAD untouched"
check "$([ -e "$CFGD/MERGE_HEAD" ] && echo merging || echo clean)" "clean" "  the merge aborted"
check "$(grep -c '^sm_left=1$' "$T/out")" "1" "  left marked, so a fallback to Claude still merges first"
check "$(sed -n 's/^sm_left_ref=//p' "$T/out")" "$(git -C "$T/s2-repo" rev-parse origin/main)" \
  "  the ship reads are pointed at origin's main, not the branch's older doc (fix round 1's review)"
check "$(grep -c 'shipqueue.py" waits "$wt" "$brief" ${sm_left_ref:+--ref' "$B/dispatch")" "1" "  dispatch's waits read takes that ref"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf
  VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_SEEN="$T/merge-seen.json" base_merge vendor; echo "rc=$? sm_left=$sm_left ref=${sm_left_ref:-none} pre=${bm_pre:-none}" ) > "$T/out" 2>&1
has "$T/out" "rc=0 sm_left=1 ref=none pre=none" "  with no predecessor: left marked, the ship reads stay on the branch's own base"
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo skipped)" "skipped" "  and no Claude merge run"
# 3g (round 2's review): a claimed build says `waiting` for its merge run, whose start leaves the claim's slot out; the
# merge stays when no run follows (the ledger reads that tip as merged), and the claim is read again after it
cat > "$T/qstub.py" <<'EOF'
import os, sys
open(os.environ["QSTUB_LOG"], "a").write(" ".join(sys.argv[1:3]) + "\n")
EOF
eval "$(sed -n '/^queue_unsure() {/,/^}/p' "$B/dispatch")"
echo main-v5 > "$T/s2-other/clash.txt"; "${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo main-v5 > "$T/s2-other/clash.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main clash 5"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
rm -f "$T/merge-seen.json" "$T/q.log"; BEFORE_CF=$(git -C "$T/s2-cf" rev-parse HEAD)
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf; fromq=q-s2cf; dry=0;
  Q="$T/qstub.py"; qctx=(--host laptop); DISPATCH_LABEL=job-s2cf; QSTUB_LOG="$T/q.log"; export QSTUB_LOG
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_ACTION=resolve STUB_MERGE_SEEN="$T/merge-seen.json" base_merge; echo "rc=$?"
  echo "head=$(git -C "$wt" rev-parse HEAD)"; echo "pre=$bm_pre"; base_unmerge; echo "after=$(git -C "$wt" rev-parse HEAD)" ) > "$T/out" 2>&1
has "$T/out" "resolved by merge run" "a claimed build's merge run: resolved"
check "$(tr '\n' '|' < "$T/q.log" 2>/dev/null)" "waiting q-s2cf|mine q-s2cf|" "  says waiting before it, and reads its claim again after"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("merge_qid"))' "$T/merge-seen.json")" "q-s2cf" \
  "  the merge run's start is told the claim whose slot it serves"
check "$(sed -n 's/^head=//p' "$T/out")" "$(sed -n 's/^after=//p' "$T/out")" "  the merge a merge run made is never taken back"
hasnt "$T/out" "taken back" "  …and no line says so"
check "$(sed -n 's/^pre=//p' "$T/out")" "$BEFORE_CF" "  the spawn judgement reads the tip before it (bm_pre)"
# 3g2: a claim that moved during its merge run ends the job before any run, and its receipt has the gate (S18)
cat > "$T/qmoved.py" <<'EOF'
import sys
if sys.argv[1] == "mine":
    print("it is queued"); sys.exit(3)
EOF
echo main-v5b > "$T/s2-other/clash.txt"; "${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo main-v5b > "$T/s2-other/clash.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main clash 5b"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf; fromq=q-s2cf; dry=0; Q="$T/qmoved.py"; qctx=(--host laptop); DISPATCH_LABEL=job-s2cf
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; q_done() { echo Q_DONE; }; queue_unreserve() { echo UNRESERVED; }
  VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_ACTION=resolve STUB_MERGE_SEEN="$T/merge-seen.json" base_merge; echo "went on" ) > "$T/out" 2>&1; rc=$?
has "$T/out" "is not this job's claim after its merge run (it is queued); not running" "a claim that moved during its merge run: no run starts"
has "$T/out" "FAIL_CLASS=wait:claim-moved" "  the receipt's gate is claim-moved"
hasnt "$T/out" "went on" "  the job ends there"
check "$rc:$(grep -c -e '^Q_DONE$' -e '^UNRESERVED$' "$T/out")" "0:2" "  as a stale job: the queue is sent nothing, its slot is let go"
# 3h: a merge run that could not tell (a crash, exit 3 from run-vendor's wrapper) is this host's, never a conflict
echo main-v6 > "$T/s2-other/clash.txt"; "${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo main-v6 > "$T/s2-other/clash.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main clash 6"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
BEFORE_CF=$(git -C "$T/s2-cf" rev-parse HEAD)
rm -rf "$CFGD/claude"; : > "$CFGD/claude"   # run-vendor's mkdir of its claude folder then raises: Python's own error
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; host_fail() { echo "HOST_FAIL $1 [$2]"; }
  VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_SEEN="$T/merge-seen.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
rm -f "$CFGD/claude"; mkdir -p "$CFGD/claude"
has "$T/out" "HOST_FAIL start merge run could not tell on laptop (exit 3" "a merge run's crash: handed back as this host's"
has "$T/out" "[start-merge-run]" "  under its own reason"
hasnt "$T/out" "merge-conflict" "  never parked as a conflict"
check "$(git -C "$T/s2-cf" rev-parse HEAD)" "$BEFORE_CF" "  HEAD untouched"
# 3i: uncommitted work in the worktree (a killed run's leftovers): a build with no predecessor starts on it as before S2
echo "a killed run's edit" > "$T/s2-cf/clash.txt"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; host_fail() { echo "HOST_FAIL $1 [$2]"; }
  base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== base merge: uncommitted work in" "uncommitted work: the start merge is skipped"
has "$T/out" "rc=0" "  the build goes on"
hasnt "$T/out" "HOST_FAIL" "  no host failure, which would repeat on every fire here"
check "$(git -C "$T/s2-cf" status --porcelain --untracked-files=no)" " M clash.txt" "  the edit kept"
git -C "$T/s2-cf" checkout -q -- clash.txt
# 3j (fix round 1's review): an untracked leftover beside a real conflict: the merge run takes a clean tree only and
# would park the step, so a build with no predecessor starts on its tip as before S2, no merge run started
echo main-v7 > "$T/s2-other/clash.txt"; "${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo main-v7 > "$T/s2-other/clash.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main clash 7"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
echo "a killed run's new file" > "$T/s2-cf/leftover.txt"
BEFORE_CF=$(git -C "$T/s2-cf" rev-parse HEAD); rm -f "$T/merge-seen.json"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; host_fail() { echo "HOST_FAIL $1 [$2]"; }
  VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_SEEN="$T/merge-seen.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "(unmerged clash.txt) beside untracked files" "untracked leftover and a conflict: the start merge is skipped"
has "$T/out" "rc=0" "  the build goes on"
hasnt "$T/out" "merge-conflict" "  never parked as a conflict"
check "$([ -e "$T/merge-seen.json" ] && echo started || echo none)" "none" "  no merge run started"
check "$(git -C "$T/s2-cf" rev-parse HEAD)" "$BEFORE_CF" "  HEAD untouched"
check "$(git -C "$T/s2-cf" rev-parse -q --verify MERGE_HEAD >/dev/null && echo open || echo none)" "none" "  no merge left open"
check "$(cat "$T/s2-cf/leftover.txt")" "a killed run's new file" "  the leftover kept"
rm -f "$T/s2-cf/leftover.txt"

# Round 1 of the second loop. 3k: each way a merge run ends short of a verdict, on one main tip
echo main-v8 > "$T/s2-other/clash.txt"; "${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo main-v8 > "$T/s2-other/clash.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main clash 8"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
git -C "$T/s2-repo" fetch -q origin
BEFORE_CF=$(git -C "$T/s2-cf" rev-parse HEAD)
cfopen() { git -C "$T/s2-cf" rev-parse -q --verify MERGE_HEAD > /dev/null && echo open || echo none; }
cf() {   # ACTION [SETTINGS]: the conflict case's fire, under a case's own settings
  ( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf
    set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; host_fail() { echo "HOST_FAIL $1 [$2]"; }; queue_refused() { return 1; }
    eval "${2:-}"
    VENDOR_MERGE_RUN="$T/merge-stub.sh" STUB_MERGE_ACTION="$1" STUB_MERGE_SEEN="$T/merge-seen.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
}
rm -f "$T/merge-seen.json"
cf resolve 'mode=""; read_mode() { echo "0 ask ask"; }'
has "$T/out" "the branch's mode is ask, so no merge run starts" "a scope, ship or step in mode ask, no --mode typed: the mode the fire will run by is read first"
has "$T/out" "FAIL_CLASS=job:merge-conflict" "  parked for a person"
cf resolve 'mode=""; read_mode() { echo "1 ask ask"; }'
has "$T/out" "HOST_FAIL start merge run could not tell on laptop (exit 3: could not tell: the branch's mode does not read here" "a torn registry: this host's failure"
hasnt "$T/out" "merge-conflict" "  never parked as a conflict"
cf resolve 'export TMPDIR="$T/no-such-dir"'
has "$T/out" "HOST_FAIL start merge run could not tell on laptop (exit 3: the unmerged paths could not be listed here)" "no temp file to list the paths: this host's failure"
hasnt "$T/out" "merge-conflict" "  never parked as a conflict"
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo none)" "none" "  and none of the three started a merge run"
check "$(grep -c 'DISPATCH_TASK="${topic:-}" python3 "$here/bin/run-vendor"' "$B/dispatch")" "1" "  run-vendor is told the step, whose own mode it reads"
cf resolve 'start_floor_gate() { echo "held: below the start floor (high)"; exit 1; }'
has "$T/out" "held: below the start floor" "a build below the start floor: held before its merge run"
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo none):$(cfopen)" "none:none" "  no merge run started, no merge left open"
for i in 1 2 3 4; do cf wait; done
has "$T/out" "FAIL_CLASS=wait:merge-run-wait" "a fourth refused start on one main tip still waits: a start merge holds no slot"
hasnt "$T/out" "merge-conflict" "  never parked as a conflict"
# work-sizing S10: a brief changed since the claim: the merge run serves the work the fire plans, not the claim's
CFB="docs/handoff/${BR##*/}-s2cf.md"; mkdir -p "$T/s2-cf/docs/handoff"; echo "Task: another task" > "$T/s2-cf/$CFB"
git -C "$T/s2-cf" add "$CFB"; git -C "$T/s2-cf" commit -qm "brief: another task"; rm -f "$T/merge-seen.json"
cf wait 'work_json='"'"'{"version":1,"original_id":"aaaaaaaaaaaaaaaaaaaaaaaa","bundle_id":"bbbbbbbbbbbbbbbbbbbbbbbb","kind":"task","members":["unspecified"]}'"'"
check "$(python3 -c 'import json,sys; print(json.loads(json.load(open(sys.argv[1]))["work"])["original_id"])' "$T/merge-seen.json")" \
  "$(python3 "$B/runwhy.py" work --repo "$T/s2-cf" --branch "$BR-s2cf" | python3 -c 'import json,sys; print(json.load(sys.stdin)["original_id"])')" "a brief changed since the claim: the merge run is handed the new task's work"
git -C "$T/s2-cf" reset -q --hard HEAD~1
# the fix round's finding 4: a `started` row whose launcher may still run (its pid and start time match, or no start
# time to compare) waits for it; one whose pid another process holds now (another start time) is a run cut short
LEDG="$(git -C "$T/s2-cf" rev-parse --path-format=absolute --git-common-dir)/claude/merge-runs.json"
cp "$LEDG" "$T/ledger.keep"
ledrow() {   # PID PID_START (- for none): a `started` row on the waiting row's branch and main tip
  python3 - "$LEDG" "$1" "$2" <<'PY'
import json, sys, time
p, pid, start = sys.argv[1], int(sys.argv[2]), sys.argv[3]
rows = json.load(open(p))
at = 1 if start.startswith("stale:") else int(time.time())
start = start[len("stale:"):] if start.startswith("stale:") else start
row = dict(branch=rows[-1]["branch"], main=rows[-1]["main"], session="s-live", at=at, outcome="started", pid=pid)
if start != "-":
    row["pid_start"] = start
json.dump(rows + [row], open(p, "w"))
PY
}
mystart=$(TZ=UTC LC_ALL=C ps -o lstart= -p $$ | xargs)
for st in "$mystart" -; do
  cp "$T/ledger.keep" "$LEDG"; ledrow $$ "$st"; rm -f "$T/merge-seen.json"
  cf resolve
  has "$T/out" "may still run; the next step waits for a run to end" "a merge run's launcher still alive (start ${st:0:3}): the fire waits"
  has "$T/out" "FAIL_CLASS=wait:merge-run-wait" "  a wait, never parked as a conflict"
  check "$([ -e "$T/merge-seen.json" ] && echo ran || echo none):$(cfopen)" "none:none" "  no second merge run, no merge left open"
done
cp "$T/ledger.keep" "$LEDG"; ledrow $$ "Thu Jan 1 00:00:00 1970"; rm -f "$T/merge-seen.json"
cf wait
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo none)" "ran" "a pid another process holds now (another start time): the run was cut short, a new one is asked"
hasnt "$T/out" "merge-conflict" "  never parked as a spent tip"
cp "$T/ledger.keep" "$LEDG"; ledrow $$ "stale:$mystart"; rm -f "$T/merge-seen.json"
cf wait
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo none)" "ran" "a row past the launcher's own bound, whatever its pid answers: cut short, a new run is asked"
cp "$T/ledger.keep" "$LEDG"
# round 1 of the fix round's review: while a launcher works, its live mark (MERGE_LIVE) makes either road wait, read
# before the lock and the open merge its run holds (base_merge would start beside them, after_merge park on them)
livemark() { printf '{"pid": %s, "pid_start": "%s", "at": %s, "branch": "x"}\n' "$1" "$2" "$(date +%s)" > "$CFGD/claude/merge-run-live"; }
livemark $$ "$mystart"
for crash in 1 137 143; do
  ( s2; wt="$T/s2-cf"; python3() { return "$crash"; }
    host_fail() { echo "HOST_FAIL $1 [$2]"; }; set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
    merge_run_left; echo "rc=$?" ) > "$T/out" 2>&1
  has "$T/out" "(exit $crash); not running [start-merge-run]" "a restart probe exiting $crash is this host's failure"
  hasnt "$T/out" "merge-left" "  no permanent park on a probe crash"
done
git -C "$T/s2-cf" merge -q --no-edit origin/main > /dev/null 2>&1   # the live run's open merge
check "$(cfopen)" "open" "a merge run's launcher at work, its merge open"
rm -f "$T/merge-seen.json"
cf resolve
has "$T/out" "a merge run's launcher still works in $T/s2-cf" "  the base road waits for it"
has "$T/out" "FAIL_CLASS=wait:merge-run-wait" "  in the waiting class"
hasnt "$T/out" "merge-conflict" "  never parked, never started beside it"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf; afters=("$BR-epsilon"); fromq="fleet:x"; brief_afters=(); dforge=none
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; queue_refused() { return 1; }
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAIL_CLASS=wait:merge-run-wait" "  the --after road waits for it too"
hasnt "$T/out" "merge-conflict" "  never parked on its open merge"
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo none)" "none" "  no second merge run on either road"
git -C "$T/s2-cf" merge --abort
sh -c ':' & deadpid=$!; wait "$deadpid"
livemark "$deadpid" "$mystart"
HEAD_CF=$(git -C "$T/s2-cf" rev-parse HEAD)
livemark2() { printf '{"pid": %s, "pid_start": "%s", "at": %s, "branch": "x", "head": "%s"}\n' "$1" "$2" "$(date +%s)" "$HEAD_CF" > "$CFGD/claude/merge-run-live"; }
livemark2 "$deadpid" "$mystart"
git -C "$T/s2-cf" merge -q --no-edit origin/main > /dev/null 2>&1   # what its session, alive past it, holds
rm -f "$T/merge-seen.json"
cf resolve
has "$T/out" "FAILED: a merge run was left alive in $T/s2-cf (its launcher died and its session may still work" \
  "a killed launcher's mark beside an open merge: its session may still work, marked left alive"
has "$T/out" "FAIL_CLASS=job:merge-left" "  a person's merge state in its own class, never merge-conflict's wake (S14 review, finding 2)"
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo none):$([ -e "$CFGD/claude/merge-run-left" ] && echo marked || echo none)" \
  "none:marked" "  no run beside it, and the tree marked as a merge run's that could not be ended"
has "$CFGD/claude/merge-run-left" "reset to $HEAD_CF" "  the mark names the tip to reset to"
check "$([ -e "$CFGD/claude/merge-run-live" ] && echo kept || echo gone)" "gone" "  the dead launcher's own mark is spent: the left-alive mark carries its text"
git -C "$T/s2-cf" merge --abort; rm -f "$CFGD/claude/merge-run-left"
mkdir -p "$CFGD/claude"; printf '{"session": "s-merge", "branch": "x", "seen": %s}' "$(date +%s)" > "$CFGD/claude/owner.json"
cf resolve
check "$(grep -c 'left alive' "$T/out")" "0" "  once a person removed that mark, the dead session's lock is base_merge's ordinary live lock, never a second park"
livemark2 "$deadpid" "$mystart"
cf resolve
has "$T/out" "FAILED: a merge run was left alive in $T/s2-cf" "  a killed launcher's mark beside its live lock: marked alike"
rm -f "$CFGD/claude/merge-run-left" "$CFGD/claude/owner.json"
livemark2 "$deadpid" "$mystart"
( s2; wt="$T/s2-cf"; set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; host_fail() { echo "HOST_FAIL $1 [$2]"; }
  core="$T/no-such-core"; merge_run_left; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "HOST_FAIL a merge run's lock in $T/s2-cf could not be read" "  a lock read that crashed (no core): this host's, never a free tree"
has "$T/out" "rc=1" "  and nothing starts"
( s2; wt="$T/s2-cf"; set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; merge_run_left; echo "rc=$?" ) > "$T/out" 2>&1
check "$(cat "$T/out"):$([ -e "$CFGD/claude/merge-run-live" ] && echo kept || echo gone)" "rc=0:gone" \
  "  a killed launcher's mark with nothing it left at work: no wait, and the mark is spent"
git -C "$T/s2-cf" merge -q --no-edit origin/main > /dev/null 2>&1
( s2; wt="$T/s2-cf"; set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; merge_run_left; echo "rc=$?" ) > "$T/out" 2>&1
check "$(cat "$T/out")" "rc=0" "  so a later open merge of the tree's own is no merge run's: base_merge's ordinary road"
git -C "$T/s2-cf" merge --abort
livemark "$deadpid" "$mystart"
cf wait
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo none)" "ran" "a mark its killed launcher left: no wait, the run is asked"
check "$([ -e "$CFGD/claude/merge-run-live" ] && echo kept || echo gone)" "gone" "  and the launcher's own mark is gone once it ends"
cp "$T/ledger.keep" "$LEDG"
# A reboot ends even the session that outlived its launcher. Stop base_merge at the no-remote skip
# after merge_run_left so we can inspect the recovered tree before the next merge starts.
cutgit() { git -C "$T/s2-cf" "$@"; }
cutrefs() { cutgit for-each-ref --format='%(refname)' refs/merge-runs/; }
# The one ref beside $cut_ref, dropped once read: "<what FILE holds there> <its parents>"
cutkept() {
  local ref
  ref=$(cutrefs | grep -vxF -- "$cut_ref")
  cutgit show "$ref:$1"; cutgit show -s --format=%P "$ref"; cutgit update-ref -d "$ref"
}
# The resolver's edits predate the restart, as its merge does. A case about work done since it writes after this.
cutedits() {
  if [ -f "$cutdir/../MERGE_HEAD" ] && [ -f "$cutdir/../index" ]; then
    python3 - "$cutdir/.." "$((cut_at + 2))" <<'PY'
import os, pathlib, subprocess, sys
gd = pathlib.Path(sys.argv[1]).resolve()
link = gd / "gitdir"
wt = pathlib.Path(link.read_text().strip()).parent if link.is_file() else gd.parent
git = ["git", "-C", str(wt)]
names = subprocess.check_output(git + ["diff", "--name-only", "-z", "HEAD"])
names += subprocess.check_output(git + ["diff", "--name-only", "-z", "HEAD", "MERGE_HEAD"])
for name in names.split(b"\0"):
    path = os.path.join(os.fsencode(wt), name)
    if name and os.path.lexists(path):
        os.utime(path, (int(sys.argv[2]),) * 2, follow_symlinks=False)
os.utime(wt, (int(sys.argv[2]),) * 2)   # a removal's time is its folder's, and every fixture file is in this one
subprocess.run(git + ["update-index", "-q", "--refresh"], capture_output=True)
PY
  fi
}
cutage() {
  cutedits
  if [ -f "$cutdir/../MERGE_HEAD" ]; then
    python3 -c 'import os, sys; os.utime(sys.argv[1], (int(sys.argv[2]),) * 2)' "$cutdir/../MERGE_HEAD" "$((cut_at + 2))"
  fi
}
cutmark() {
  local br=${3:-$BR-s2cf}
  cutage
  if [ -f "$cutdir/../MERGE_HEAD" ]; then printf 'merge-run-s-cut\n' > "$cutdir/../MERGE_MSG"; fi
  printf '{"pid": %s, "at": %s, "branch": "%s", "head": "%s", "tip": "%s", "session": "s-cut", "tagged": true}' \
    "$deadpid" "$cut_at" "$br" "$1" "${2:-$cut_other}" > "$cutdir/merge-run-live"
  printf '{"pid": %s, "seconds": 60}' "$deadpid" > "$cutdir/merge-run-file-bound"
  printf '{"session": "s-cut", "branch": "%s", "seen": %s}' "$br" "$((cut_at + 1))" > "$cutdir/owner.json"
}
cutmarks() {
  local mark
  for mark in merge-run-live merge-run-left merge-run-file-bound owner.json; do
    if [ -e "$cutdir/$mark" ]; then echo "$mark"; cat "$cutdir/$mark"; fi
  done
}
cutfire() { REGATTA_BOOTED_AT="$1" cf resolve 'dforge=none'; }
cutstart() { cutedits; cutfire "$1"; }
cutprobe() {
  REGATTA_BOOTED_AT="$1" python3 "$B/run-vendor" "$T/s2-cf" --cli claude --branch "$BR-s2cf" \
    --merge-restart-check > "$T/cut-probe" 2>&1
  echo "$?"
}
cutdir="$CFGD/claude"; cut_at=$(( $(date +%s) - 1200 )); cut_boot=$((cut_at + 600))
cutleftage() {
  python3 -c 'import os, sys; os.utime(sys.argv[1], (int(sys.argv[2]),) * 2)' "$cutdir/merge-run-left" "$((cut_at + 15))"
}
cutlegacy() {
  printf '{"pid": %s, "at": %s, "branch": "%s", "head": "%s"%s}' \
    "${1:-$deadpid}" "$cut_at" "$BR-s2cf" "$HEAD_CF" "${2:-}" > "$cutdir/merge-run-live"
}
cutowner() {
  # The resolver's heartbeat follows cutage's merge-open sample, unlike a later dispatch refusal.
  printf '{"session":"s-cut","branch":"%s","seen":%s}' "$BR-s2cf" "$((cut_at + 5))" > "$cutdir/owner.json"
}
cutlegacy
cutstart "$cut_boot"
check "$(cutmarks):$(cfopen)" ":none" "a reboot before ledger or owner acquisition spends only the dead live mark"
has "$T/out" "rc=0" "  the clean build continues"
# This merge of the very same tips was opened after reboot. Keep a person's staged work and unresolved files.
cut_other=$(cutgit rev-parse origin/main)
cutmark "$HEAD_CF"; rm -f "$cutdir/owner.json" "$cutdir/merge-run-file-bound"
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
echo manual >> "$T/s2-cf/base.txt"; cutgit add base.txt
python3 -c 'import os, sys; os.utime(sys.argv[1], (int(sys.argv[2]),) * 2)' "$CFGD/MERGE_HEAD" "$((cut_boot + 60))"
cut_before="$(cutgit ls-files -s):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)"
cutstart "$((cut_boot + 300))"
has "$T/out" "cannot tie the open merge" "no dispatch between reboots: a manual merge lacks the resolver's message"
check "$(cfopen):$(cutrefs):$(cutgit ls-files -s):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)" "open::$cut_before" \
  "  both the staged work and unresolved conflict survive without an intervening observation"
cutlegacy "$deadpid" ",\"session\":\"s-cut\",\"tip\":\"$cut_other\""
cutstart "$((cut_boot + 300))"
has "$T/out" "cannot tie the open merge" "a legacy launcher alone cannot identify a replacement merge either"
cut_before="$(cutgit ls-files -s):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)"
cutstart "$cut_boot"
has "$T/out" "MERGE_HEAD was written outside" "a postboot merge of the same two commits is left alone"
check "$(cfopen):$(cutrefs):$(cutgit ls-files -s):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)" "open::$cut_before" \
  "  index, worktree and mark preserved without a snapshot"
cutstart "$((cut_boot + 300))"
has "$T/out" "MERGE_HEAD was written outside" "a second reboot cannot turn that manual merge into the launcher's"
check "$(cfopen):$(cutrefs):$(cutgit ls-files -s):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)" "open::$cut_before" \
  "  the same manual resolution and conflict survive both boots"
cutgit merge --abort
# A legacy refusal can postdate a person's replacement merge. Neither two reboots without recovery
# nor the five-minute clock margin turns that refusal into evidence that the resolver opened it.
for timeline in legacy margin; do
  cutgit merge -q --no-edit origin/main > /dev/null 2>&1
  cutlegacy; cutowner
  printf '{"pid":%s,"seconds":60}' "$deadpid" > "$cutdir/merge-run-file-bound"
  printf '[{"pid":%s,"at":%s,"branch":"%s","session":"s-cut","main":"%s","outcome":"started"}]' \
    "$deadpid" "$((cut_at + 1))" "$BR-s2cf" "$cut_other" > "$LEDG"
  rm -f "$cutdir/merge-run-left" "$cutdir/merge-run-boot"
  if [ "$timeline" = legacy ]; then
    cut_first=$((cut_at + 600)); cut_opened=$((cut_at + 660)); cut_left_at=$((cut_at + 670)); cut_second=$((cut_at + 900))
  else
    cut_first=$((cut_at + 100)); cut_opened=$((cut_at + 150)); cut_left_at=$((cut_at + 200)); cut_second=$((cut_at + 600))
  fi
  echo "manual $timeline" >> "$T/s2-cf/base.txt"; cutgit add base.txt
  python3 -c 'import os, sys; os.utime(sys.argv[1], (int(sys.argv[2]),) * 2)' "$CFGD/MERGE_HEAD" "$cut_opened"
  if [ "$timeline" = legacy ]; then
    # Model the old dispatcher: no restart probe, but its real fallback writes the left mark.
    REGATTA_BOOTED_AT="$cut_first" cf resolve 'dforge=none; python3() { case "$*" in *" --merge-restart") return 3;; *) command python3 "$@";; esac; }'
  else
    cutstart "$cut_first"
  fi
  has "$T/out" "its session may still work" "$timeline timeline: the first refusal writes a left mark"
  check "$([ -e "$cutdir/merge-run-boot" ] && echo present || echo absent)" absent "  no recovery observed the first boot"
  python3 -c 'import os, sys; os.utime(sys.argv[1], (int(sys.argv[2]),) * 2)' "$cutdir/merge-run-left" "$cut_left_at"
  cut_before="$(cutgit rev-parse HEAD):$(cutgit ls-files -s):$(cat "$T/s2-cf/base.txt"):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)"
  cut_probe_rc=0
  REGATTA_BOOTED_AT="$cut_second" python3 "$B/run-vendor" "$T/s2-cf" --cli claude --branch "$BR-s2cf" \
    --merge-restart-check > "$T/cut-probe" 2>&1 || cut_probe_rc=$?
  check "$cut_probe_rc" 4 "$timeline timeline: the queue cannot admit an ambiguous legacy merge"
  cutstart "$cut_second"
  has "$T/out" "cannot tie the open merge" "$timeline timeline: a refusal timestamp is no merge-ownership proof"
  has "$T/out" "FAIL_CLASS=job:merge-left" "  the next start still refuses"
  check "$(cfopen):$(cutrefs):$(cutgit rev-parse HEAD):$(cutgit ls-files -s):$(cat "$T/s2-cf/base.txt"):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)" \
    "open::$cut_before" "  staged work, conflict, HEAD and all marks survive, without a snapshot"
  if [ "$(cfopen)" = open ]; then cutgit merge --abort; fi
  rm -f "$cutdir/merge-run-left" "$cutdir/merge-run-live" "$cutdir/merge-run-file-bound" "$cutdir/owner.json"
done
cp "$T/ledger.keep" "$LEDG"
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
cut_other=$(cutgit rev-parse MERGE_HEAD)
echo "resolved before restart" > "$T/s2-cf/clash.txt"; cutgit add clash.txt
cut_tree=$(cutgit write-tree)
cutage
cutlegacy "$$" ",\"pid_start\":\"$mystart\",\"session\":\"s-cut\",\"tip\":\"$cut_other\""
cut_before=$(cutmarks); cutstart "$cut_boot"
has "$T/out" "FAIL_CLASS=wait:merge-run-wait" "a matching live launcher takes precedence over an old timestamp"
check "$(cfopen):$(cutgit write-tree):$(cutrefs):$(cutmarks)" "open:$cut_tree::$cut_before" "  live merge, index and mark untouched"
cutmark "$cut_other"; cut_before=$(cutmarks)
cutstart "$cut_boot"
has "$T/out" "FAIL_CLASS=job:merge-left" "restart with HEAD off the marked tip refuses the start"
check "$(cfopen):$(cutgit write-tree):$(cutrefs):$(cutmarks)" "open:$cut_tree::$cut_before" "  merge, index and marks untouched"
for mismatch in branch tip owner; do
  case "$mismatch" in
    branch) cutmark "$HEAD_CF" "$cut_other" "$BR-other";;
    tip) cutmark "$HEAD_CF" "$(cutgit rev-parse HEAD^)"; rm -f "$cutdir/owner.json";;
    owner) cutmark "$HEAD_CF"; printf '{"session":"other","seen":%s,"branch":"%s"}' "$cut_at" "$BR-s2cf" > "$cutdir/owner.json";;
  esac
  cut_before=$(cutmarks); cutstart "$cut_boot"
  has "$T/out" "FAIL_CLASS=job:merge-left" "restart refuses a different $mismatch at the same HEAD"
  check "$(cfopen):$(cutgit write-tree):$(cutrefs):$(cutmarks)" "open:$cut_tree::$cut_before" "  unrelated merge and marks untouched"
done
cutmark "$HEAD_CF"; cut_before=$(cutmarks)
mv "$CFGD/index" "$T/cut-index"
cutstart "$cut_boot"
has "$T/out" "FAIL_CLASS=job:merge-left" "a missing index cannot be saved as an empty tree"
check "$(cfopen):$(cutrefs):$(cutmarks)" "open::$cut_before" "  missing index holds the merge and its marks"
mv "$T/cut-index" "$CFGD/index"
cutgit update-ref refs/merge-runs HEAD   # block creation of any child ref
cutstart "$cut_boot"
has "$T/out" "FAIL_CLASS=job:merge-left" "failed to keep the staged merge: refused"
check "$(cfopen):$(cutgit write-tree):$(cutmarks)" "open:$cut_tree:$cut_before" "  nothing aborted or removed"
cutgit update-ref -d refs/merge-runs
# A merge outlives one build, then a follow-up build wraps its bound with another launcher PID.
check "$(cutprobe "$cut_boot")" 0 "the plain preboot merge bound passes the recovery probe"
python3 - "$B" "$cutdir" "$deadpid" "$cut_at" <<'PY'
import contextlib, json, runpy, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
rv = runpy.run_path(sys.argv[1] + "/run-vendor")
import check_bound as cb
state, pid, at = Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
mark = state / rv["FILE_MARK"]
mark.unlink()
with patch.object(cb, "dead", return_value=False), patch.object(cb, "began", return_value="preboot"), \
        patch.object(cb.time, "time", return_value=at), contextlib.ExitStack() as scopes:
    build = scopes.enter_context(contextlib.ExitStack())
    with patch.object(cb.os, "getpid", return_value=pid + 1):
        build.enter_context(rv["file_bound"](state, 3600, True, bound=1200, build=True))
    with patch.object(cb.os, "getpid", return_value=pid):
        scopes.enter_context(rv["file_bound"](state, 3600, True))
    build.close()
    with patch.object(cb.os, "getpid", return_value=pid + 2):
        scopes.enter_context(rv["file_bound"](state, 3600, True, bound=1200, build=True))
    saved = mark.read_bytes()
    row = json.loads(saved)
    assert row["pid"] == pid + 2 and row["build"] is True
    merge = json.loads(row["enclosing"])
    assert merge["pid"] == pid and merge["build"] is False and not merge["enclosing"]
mark.write_bytes(saved)   # a reboot leaves the real writer's surviving-merge layout
PY
check "$?" 0 "the real writer leaves the surviving merge inside the follow-up build's bound"
cut_before=$(cutmarks)
check "$(cutprobe "$cut_boot")" 0 "a follow-up build's PID does not block recovery of its preboot merge"
check "$(cutmarks)" "$cut_before" "  the wrapped-bound probe changes no mark"
cp "$cutdir/merge-run-file-bound" "$T/wrapped-bound"
python3 - "$cutdir/merge-run-file-bound" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1]); row = json.loads(p.read_text())
merge = json.loads(row["enclosing"]); merge["pid"] += 1000
row["enclosing"] = json.dumps(merge); p.write_text(json.dumps(row))
PY
cut_bad=$(cutmarks)
check "$(cutprobe "$cut_boot")" 4 "an unrelated merge PID inside a build wrapper still refuses recovery"
has "$T/cut-probe" "the file bound belongs to another launcher" "  the original ownership refusal remains"
check "$(cutmarks)" "$cut_bad" "  refused wrapped-bound recovery preserves every mark"
cp "$T/wrapped-bound" "$cutdir/merge-run-file-bound"
cutstart "$cut_boot"
cut_ref=$(cutrefs)
has "$T/out" "rc=0" "resolved merge cut by restart: the start goes on"
has "$T/out" "kept at refs/merge-runs/" "  says where the resolution was saved"
check "$(cutgit show -s --format='%T %P' "$cut_ref")" "$cut_tree $HEAD_CF $cut_other" "  exactly the staged tree with both parents"
check "$(cfopen):$(cutgit rev-parse HEAD):$(cutgit status --porcelain):$(cutmarks)" "none:$HEAD_CF::" "  clean at the marked tip, all marks gone"
# The resolver restores a foreign build-only chain before judgment; reboot can interrupt that judgment too.
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
echo "resolved before judgment restart" > "$T/s2-cf/clash.txt"; cutgit add clash.txt
cutmark "$HEAD_CF"
python3 - "$B" "$cutdir" "$cut_at" <<'PY'
import contextlib, json, runpy, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
rv = runpy.run_path(sys.argv[1] + "/run-vendor")
import check_bound as cb
state, at = Path(sys.argv[2]), int(sys.argv[3])
mark = state / rv["FILE_MARK"]
mark.unlink()
with patch.object(cb, "began", return_value="preboot"), patch.object(cb.time, "time", return_value=at), \
        contextlib.ExitStack() as builds:
    with patch.object(cb, "space", return_value="another namespace"):
        for _ in range(2):
            builds.enter_context(rv["file_bound"](state, 3600, True, bound=1200, build=True))
    saved = mark.read_bytes()
    assert cb.dead(json.loads(saved)) is False   # this writer cannot prove a foreign launcher dead
    with rv["file_bound"](state, 3600, True):
        assert json.loads(mark.read_text())["build"] is False
    assert mark.read_bytes() == saved   # the merge bound ended before judgment completed
mark.write_bytes(saved)   # interruption leaves only the restored builds, with no merge scope
PY
check "$?" 0 "ending a merge bound restores the foreign build-only chain exactly before judgment"
cp "$cutdir/merge-run-file-bound" "$T/build-only-bound"
rm "$cutdir/merge-run-file-bound"
check "$(cutprobe "$cut_boot")" 0 "an interrupted judgment with no bound passes the reboot probe"
cp "$T/build-only-bound" "$cutdir/merge-run-file-bound"
cut_before=$(cutmarks)
check "$(cutprobe "$cut_boot")" 0 "the restored build-only chain does not block the same interrupted judgment"
check "$(cutmarks)" "$cut_before" "  a build-only probe leaves all markers unchanged"
cp "$cutdir/owner.json" "$T/build-only-owner"
printf '{"session":"another","branch":"%s","seen":%s}' "$BR-s2cf" "$cut_at" > "$cutdir/owner.json"
cut_bad=$(cutmarks)
check "$(cutprobe "$cut_boot")" 4 "a build-only chain cannot excuse an unrelated merge owner"
check "$(cutmarks)" "$cut_bad" "  the refused owner and the build-only chain stay unchanged"
cp "$T/build-only-owner" "$cutdir/owner.json"
cutstart "$cut_boot"
has "$T/out" "rc=0" "reboot recovers interrupted judgment despite the restored build-only chain"
check "$(cutkept clash.txt)" "$(printf '%s\n%s %s' 'resolved before judgment restart' "$HEAD_CF" "$cut_other")" \
  "  the judged tree is kept with both merge parents before abort"
check "$(cfopen):$(cutgit rev-parse HEAD):$(cutgit status --porcelain):$(cutmarks):$(cutrefs)" "none:$HEAD_CF:::$cut_ref" \
  "  recovery clears the merge and build-only chain, leaving the clean marked tip"
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
cutmark "$HEAD_CF"
cut_text=$(cat "$T/s2-cf/clash.txt")
cutstart "$cut_boot"
has "$T/out" "rc=0" "unresolved merge cut by restart: the start goes on"
has "$T/out" "unmerged files, the working files kept at refs/merge-runs/restart-" "  says where the files went"
check "$(cutkept clash.txt)" "$(printf '%s\n%s %s' "$cut_text" "$HEAD_CF" "$cut_other")" "  the conflict as it stood, with both parents"
check "$(cutrefs):$(cfopen):$(cutgit rev-parse HEAD):$(cutgit status --porcelain):$(cutmarks)" "$cut_ref:none:$HEAD_CF::" "  no other ref, merge or marks"
if [ "$(uname -s)" = Linux ]; then
  cutgit merge -q --no-edit origin/main > /dev/null 2>&1
  cutgit config core.quotePath false
  printf '100644 %s 2\tbad-\377\000' "$(cutgit rev-parse HEAD:clash.txt)" | cutgit update-index -z --index-info
  cutgit ls-files -u | python3 -c 'import sys; assert b"bad-\xff" in sys.stdin.buffer.read()'
  check "$?" 0 "the conflict listing contains a raw non-UTF-8 pathname"
  cutmark "$HEAD_CF"; cutstart "$cut_boot"
  has "$T/out" "unmerged files, the working files kept at refs/merge-runs/restart-" "non-UTF-8 conflict names do not prevent recovery"
  cutkept clash.txt > /dev/null
  check "$(cutrefs):$(cfopen):$(cutgit status --porcelain):$(cutmarks)" "$cut_ref:none::" "  clean, with one ref for its files"
  cutgit config --unset core.quotePath
fi
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
cutmark "$HEAD_CF"; cut_index=$(cutgit ls-files -u)
cutstart "$((cut_at - 60))"
has "$T/out" "its session may still work" "a mark newer than boot still becomes a left mark"
cut_before=$(cutmarks)
for boot in unread "$((cut_at - 60))" "$((cut_at + 30))"; do
  cutstart "$boot"
  has "$T/out" "FAIL_CLASS=job:merge-left" "left mark without a clear restart (boot $boot): refused"
  check "$(cfopen):$(cutgit ls-files -u):$(cutrefs):$(cutmarks)" "open:$cut_index:$cut_ref:$cut_before" "  unmerged index, refs and marks unchanged"
done
cutstart "$cut_boot"
has "$T/out" "rc=0" "a later boot frees a build that was already waiting"
cutkept clash.txt > /dev/null
check "$(cfopen):$(cutmarks):$(cutrefs)" "none::$cut_ref" "  dispatch's left mark cleared with the dead session's lock and bound"
# Old marks have neither tip nor session. A unique ledger row proves both, even before the resolver opened a merge.
cutmark "$HEAD_CF"
cutlegacy
cutstart "$((cut_at - 60))"
has "$cutdir/merge-run-left" "reset to $HEAD_CF" "a lock alone parked the previous start"
cut_row=$(printf '{"pid":%s,"at":%s,"branch":"%s","session":"s-cut","main":"%s","outcome":"started"}' \
  "$deadpid" "$((cut_at + 1))" "$BR-s2cf" "$cut_other")
cut_before=$(cutmarks)
for rows in '' "$cut_row,$cut_row"; do
  printf '[%s]' "$rows" > "$LEDG"; cutstart "$cut_boot"
  has "$T/out" "no unique merge ledger entry" "missing or ambiguous launcher identity holds an older mark"
  check "$(cutmarks)" "$cut_before" "  no lock or mark removed"
done
printf '[%s]' "$cut_row" > "$LEDG"
echo local > "$T/s2-cf/other-edit"
cutstart "$cut_boot"
has "$T/out" "FAIL_CLASS=job:merge-left" "a lock alone cannot clear another edit"
check "$(cutmarks):$(cat "$T/s2-cf/other-edit")" "$cut_before:local" "  the edit and the marks stay"
rm -f "$T/s2-cf/other-edit"
cutstart "$cut_boot"
has "$T/out" "rc=0" "reboot clears a parked lock before the resolver opened its merge"
check "$(cutmarks):$(cutrefs)" ":$cut_ref" "  no snapshot for a lock alone"
# No merge yet, and the resolver's lock has aged out. Only a matching started row proves whose lock it is.
cut_recent=$cut_at; cut_at=$((cut_recent - 9000))
for prior in unrelated s-cut; do
  cutmark "$HEAD_CF"; cutlegacy
  if [ "$prior" = unrelated ]; then
    printf '[]\n' > "$LEDG"
    printf '{"session":"prior","seen":%s}' "$((cut_at - 1))" > "$cutdir/owner.json"
  else
    printf '[%s]\n' "$cut_row" | sed "s/\"at\":[0-9]*/\"at\":$cut_at/" > "$LEDG"
  fi
  cut_lock=$(cat "$cutdir/owner.json"); cutstart "$cut_boot"
  has "$T/out" "rc=0" "expired $prior lock with a legacy live mark and no merge"
  if [ "$prior" = unrelated ]; then
    check "$(cutmarks)" "$(printf 'owner.json\n%s' "$cut_lock")" "  before ledger acquisition the prior expired owner survives"
  else
    check "$(cutmarks)" "" "  the ledger proves the expired resolver lock should go too"
  fi
done
cut_at=$cut_recent
for second in 09 11; do
  cutgit merge -q --no-edit origin/main > /dev/null 2>&1
  cutage; cutlegacy "$deadpid" ',"pid_start":"Thu Jan 1 00:00:10 1970"'; cutowner
  cutstart "$((cut_at - 60))"; cutleftage
  printf '[%s]\n' "$cut_row" | sed 's/"pid":/"pid_start":"Thu Jan 1 00:00:12 1970","pid":/' > "$LEDG"
  cutstart "$cut_boot"
  has "$T/out" "no unique merge ledger entry" "two seconds apart is a different launcher"
  printf '[%s]\n' "$cut_row" | sed "s/\"pid\":/\"pid_start\":\"Thu Jan 1 00:00:$second 1970\",\"pid\":/" > "$LEDG"
  cutstart "$cut_boot"
  has "$T/out" "unmerged files, the working files kept at refs/merge-runs/restart-" "a one-second ps discrepancy (10 vs $second) still identifies the legacy launcher"
  check "$(cfopen):$(cutmarks)" "none:" "  the parked merge and its marks are cleared"
done
for missing in ledger mark; do
  cutgit merge -q --no-edit origin/main > /dev/null 2>&1
  cutage; cutlegacy "$deadpid" ',"pid_start":"first"'; cutowner
  printf '[%s]\n' "$cut_row" | sed 's/"pid":/"pid_start":"second","pid":/' > "$LEDG"
  cutstart "$cut_boot"
  has "$T/out" "no unique merge ledger entry" "conflicting process starts refuse recovery"
  if [ "$missing" = ledger ]; then printf '[%s]' "$cut_row" > "$LEDG"; else cutlegacy; fi
  cutstart "$((cut_at - 60))"; cutleftage
  cutstart "$cut_boot"
  has "$T/out" "unmerged files, the working files kept at refs/merge-runs/restart-" "a missing $missing process start allows the matching legacy merge"
  check "$(cfopen):$(cutmarks)" "none:" "  matching ledger tip recovered"
done
# A preboot left mark and its ledger row refer to a now-reused PID with no start time.
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
cut_at=$((cut_boot - 305)); cutage; cutlegacy "$$"; cutowner
printf '[%s]' "$cut_row" | sed "s/\"pid\":$deadpid/\"pid\":$$/;s/\"at\":[0-9]*/\"at\":$((cut_boot - 295))/" > "$LEDG"
printf 'merge run left: its launcher died and its session may still work: %s; end its session, reset to %s, then remove this file\n' \
  "$(cat "$cutdir/merge-run-live")" "$HEAD_CF" > "$cutdir/merge-run-left"
cutleftage; cut_at=$cut_recent
rm -f "$cutdir/merge-run-live" "$T/merge-seen.json"
REGATTA_BOOTED_AT="$cut_boot" cf wait
has "$T/out" "unmerged files, the working files kept at refs/merge-runs/restart-" "the reboot proves a reused pid cannot own the parked merge"
check "$([ -f "$T/merge-seen.json" ] && echo ran)" ran "  the verified mark lets the ledger retry even inside the clock margin"
# A legacy remedy's resolver record links the restored outer lock to this run during judgment.
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
cutgit checkout --ours -- clash.txt; cutgit add clash.txt
cutage; cutlegacy
printf '[%s]' "$cut_row" | sed 's/"pid":/"remedy":"merge","pid":/' > "$LEDG"
printf '{"session":"outer","branch":"%s","seen":%s}' "$BR-s2cf" "$((cut_at + 5))" > "$cutdir/owner.json"
cut_record="$HL/Logs/claude-weekly/run-seed-runs/cut.json"; mkdir -p "$(dirname "$cut_record")"
for parent in another outer; do
  printf '{"session":"s-cut","merge_for":"%s","started":%s,"branch":"%s","wt":"%s"}' \
    "$parent" "$((cut_at + 3))" "$BR-s2cf" "$(cd "$T/s2-cf" && pwd -P)" > "$cut_record"
  cutstart "$cut_boot"
  if [ "$parent" = another ]; then
    has "$T/out" "another session" "an unrelated outer lock holds the remedy"
  else
    has "$T/out" "staged merge kept" "the resolver record proves the legacy remedy's restored lock"
    check "$(cfopen):$(cutmarks)" "none:" "  judgment interrupted, dead outer lock cleared"
  fi
done
rm -f "$cut_record"
for prior in handover expired; do
  cutgit merge -q --no-edit origin/main > /dev/null 2>&1
  cutgit checkout --ours -- clash.txt; cutgit add clash.txt
  cutmark "$HEAD_CF"
  if [ "$prior" = handover ]; then
    printf '{"session":"prior","seen":%s,"handover":true}' "$cut_at" > "$cutdir/owner.json"
  else
    printf '{"session":"prior","seen":%s}' "$((cut_at - 9000))" > "$cutdir/owner.json"
  fi
  cut_lock=$(cat "$cutdir/owner.json")
  echo "$prior" > "$T/s2-cf/staged"; cutgit add staged
  cutstart "$cut_boot"
  has "$T/out" "rc=0" "restart during judgment after restoring a $prior lock"
  check "$(cfopen):$(cat "$cutdir/owner.json")" "none:$cut_lock" "  restored lock preserved"
done
cp "$T/ledger.keep" "$LEDG"
for kind in owned ownerless; do
  cutgit merge -q --no-edit origin/main > /dev/null 2>&1
  cutmark "$HEAD_CF"
  if [ "$kind" = ownerless ]; then
    rm -f "$cutdir/owner.json"; cutstart "$((cut_at - 60))"
    has "$cutdir/merge-run-left" "reset to $HEAD_CF" "the open merge alone parked the start"
  fi
  cut_before=$(cutmarks)
  echo extra >> "$T/s2-cf/base.txt"; echo unknown > "$T/s2-cf/other-edit"
  cutstart "$cut_boot"
  has "$T/out" "worktree is not clean" "edits the $kind merge does not hold: the start waits"
  check "$(cfopen):$(tail -1 "$T/s2-cf/base.txt"):$(cat "$T/s2-cf/other-edit"):$(cutmarks)" "open:extra:unknown:$cut_before" \
    "  before the abort: the merge, the edits and the marks stay"
  for one in base.txt other-edit; do
    if [ "$one" = base.txt ]; then rm -f "$T/s2-cf/other-edit"
    else cutgit checkout -- base.txt; echo unknown > "$T/s2-cf/other-edit"; fi
    check "$(cutprobe "$cut_boot")" 4 "  $one alone: the queue does not admit the merge"
    has "$T/cut-probe" "$one' is not part of the merge" "  and the line names it"
  done
  rm -f "$T/s2-cf/other-edit"
  cutstart "$cut_boot"
  has "$T/out" "rc=0" "clean worktree can finish $kind cleanup"
  check "$(cfopen):$(cutmarks)" "none:" "  verified marks cleared on retry"
done
# B claims an expired lock after recovery's first read. The claim must prevent abort as well as cleanup.
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
cutmark "$HEAD_CF"
REGATTA_BOOTED_AT="$cut_boot" python3 - "$B" "$T/s2-cf" "$cutdir" <<'PY'
import contextlib, fcntl, json, runpy, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
rv = runpy.run_path(sys.argv[1] + "/run-vendor")
wt, state = map(Path, sys.argv[2:])
sys.path.insert(0, str(Path(sys.argv[1]).parents[1] / "wharf/hooks"))
import checkpoint
core = rv["common"]
guard, flock = core.owner_locked, fcntl.flock
owner = state / "owner.json"
row = json.loads((state / "merge-run-live").read_text())
row["at"] -= core.OWNER_TTL
(state / "merge-run-live").write_text(json.dumps(row))
core.write_owner(state, row["session"], row["branch"], seen=row["at"] + 1)
@contextlib.contextmanager
def race(directory):
    with patch.object(core, "owner_locked", guard):
        assert checkpoint.claim(state, "B", row["branch"])
        with guard(directory):
            # A nonblocking attempt makes the interleaving deterministic, without a timing race or a hung suite.
            with patch.object(fcntl, "flock", lambda fd, flags: flock(fd, flags | fcntl.LOCK_NB)):
                for take in (checkpoint.claim, core.write_owner):
                    try:
                        take(state, "C", row["branch"])
                    except BlockingIOError:
                        continue
                    raise AssertionError("claim or replacement ran inside recovery's lock")
            yield
with patch.object(core, "owner_locked", race):
    try:
        rv["restart_merge"](wt)
    except rv["v"].Refused as ex:
        assert "owner.json changed" in str(ex), ex
    else:
        raise AssertionError("replacement owner was cleared")
assert not checkpoint.claim(state, "C", row["branch"])
assert core.read_owner(state)["session"] == "B"
assert not list(state.glob(".owner.json.*"))
assert (state.parent / "MERGE_HEAD").is_file()
PY
check "$?" 0 "replacement ownership prevents abort and survives an intervening third claimant"
# The reverse order: a claimant arrives just as recovery calls git. Stop immediately after the real abort.
cutmark "$HEAD_CF"; rm -f "$cutdir/owner.json"; cutstart "$((cut_at - 60))"
cut_before=$(cutmarks)
REGATTA_BOOTED_AT="$cut_boot" python3 - "$B" "$T/s2-cf" "$cutdir" "$BR-s2cf" <<'PY'
import fcntl, runpy, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
rv = runpy.run_path(sys.argv[1] + "/run-vendor")
wt, state = map(Path, sys.argv[2:4])
sys.path.insert(0, str(Path(sys.argv[1]).parents[1] / "wharf/hooks"))
import checkpoint
git, flock = rv["v"].git, fcntl.flock
class Interrupted(Exception):
    pass
def before_abort(repo, *args):
    if args != ("merge", "--abort"):
        return git(repo, *args)
    with patch.object(fcntl, "flock", lambda fd, flags: flock(fd, flags | fcntl.LOCK_NB)):
        try:
            checkpoint.claim(state, "new", sys.argv[4])
        except BlockingIOError:
            pass
        else:
            raise AssertionError("a claimant could enter before git aborted")
    git(repo, *args)
    raise Interrupted
with patch.object(rv["v"], "git", before_abort):
    try:
        rv["restart_merge"](wt)
    except Interrupted:
        pass
    else:
        raise AssertionError("never reached abort")
PY
check "$?" 0 "the owner lock excludes claims before git aborts"
check "$(cfopen):$(cutmarks)" "none:$cut_before" "an interrupted abort leaves the ownerless parked mark"
cutstart "$cut_boot"
has "$T/out" "rc=0" "retry completes after interruption immediately after abort"
check "$(cfopen):$(cutmarks)" "none:" "  ownerless parked mark and bound cleared"
# A transient live read must leave the normal retryable wait in charge. Then interrupt owner cleanup
# on both sides of its rename, first with a replacement and then with a signal after removal.
cutmark "$HEAD_CF"
REGATTA_BOOTED_AT="$cut_boot" python3 - "$B" "$T/s2-cf" "$cutdir" <<'PY'
import json, runpy, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
rv = runpy.run_path(sys.argv[1] + "/run-vendor")
wt, state = map(Path, sys.argv[2:])
live, owner = state / "merge-run-live", state / "owner.json"
saved, mark = owner.read_bytes(), live.read_bytes()
with patch.object(Path, "read_bytes", side_effect=PermissionError):
    assert rv["restart_merge"](wt) is False
assert live.read_bytes() == mark and owner.read_bytes() == saved
rename = Path.rename
def replace(path, target):
    if path == owner:
        owner.write_text('{"session":"replacement"}')
    return rename(path, target)
with patch.object(Path, "rename", replace):
    try:
        rv["restart_merge"](wt)
    except rv["v"].Refused as ex:
        assert "owner.json changed" in str(ex), ex
    else:
        raise AssertionError("removed a replacement written at the last owner read")
assert json.loads(owner.read_text())["session"] == "replacement" and live.read_bytes() == mark
owner.write_bytes(saved)
spend = rv["_spend_merge_mark"]
def stop(path, data):
    spend(path, data)
    if path == owner:
        raise SystemExit(143)
with patch.dict(rv["restart_merge"].__globals__, _spend_merge_mark=stop):
    try:
        rv["restart_merge"](wt)
    except SystemExit as ex:
        assert ex.code == 143
    else:
        raise AssertionError("never removed the dead owner")
assert not owner.exists() and live.read_bytes() == mark
PY
check "$?" 0 "unreadable live mark retries, a last-instant owner survives, and owner removal precedes the live mark"
cutstart "$cut_boot"
check "$(cutmarks)" "" "the next start completes cleanup after a signal immediately after owner removal"
has "$T/out" "rc=0" "  the start continues"
# The tag proves who opened the merge, never who worked in it since. Hand work after the restart stays, a second
# restart included, and the refusal says why, where to reset and which mark to remove.
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
cutmark "$HEAD_CF"; cut_refs=$(cutrefs)
echo "by hand" >> "$T/s2-cf/base.txt"; cutgit add base.txt; echo "half done" > "$T/s2-cf/clash.txt"
cut_before="$(cutgit ls-files -s):$(cat "$T/s2-cf/base.txt"):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)"
check "$(cutprobe "$cut_boot")" 4 "hand work after the restart: the queue does not admit the merge"
for boot in "$cut_boot" "$(($(date +%s) + 2))"; do
  while [ "$(date +%s)" -lt "$boot" ]; do sleep 1; done
  cutfire "$boot"
  has "$T/out" "changed since the restart" "hand work in the resolver's merge is refused (boot $boot)"
  check "$(cfopen):$(cutrefs):$(cutgit ls-files -s):$(cat "$T/s2-cf/base.txt"):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)" \
    "open:$cut_refs:$cut_before" "  staged and half-done work, marks and refs untouched"
done
has "$T/out" "reset to $HEAD_CF, then remove $cutdir/merge-run-live" "  the line names the tip and the mark"
# With no start between two restarts nothing notes the first, and a staged removal has no time of its own. The files
# are kept all the same.
rm -f "$cutdir/merge-run-boot"; cutgit rm -q --cached base.txt; rm -f "$T/s2-cf/base.txt"
cut_ref=$cut_refs
cutstart "$cut_boot"
has "$T/out" "rc=0" "half-done work no clock can tell from the resolver's: the start goes on"
cut_new=$(cutrefs | grep -vxF -- "$cut_refs")
check "$(cutgit ls-tree --name-only "$cut_new" base.txt)" "" "  the removal is in the kept commit"
check "$(cutkept clash.txt)" "$(printf 'half done\n%s %s' "$HEAD_CF" "$cut_other")" "  and so is the half-done file"
check "$(cfopen):$(cutgit status --porcelain):$(cutmarks)" "none::" "  clean, all marks gone"
# A conflict settled after the restart as the branch's own text, or by a removal, leaves nothing that differs from HEAD.
for how in ours removed unstaged; do
  cutgit merge -q --no-edit origin/main > /dev/null 2>&1
  cutmark "$HEAD_CF"
  case "$how" in
    ours) cutgit checkout -q --ours -- clash.txt; cutgit add clash.txt;;
    removed) cutgit rm -q clash.txt > /dev/null 2>&1;;
    unstaged) rm -f "$T/s2-cf/clash.txt";;
  esac
  cut_before="$(cutgit ls-files -s):$(cutmarks)"
  check "$(cutprobe "$cut_boot")" 4 "a conflict settled since the restart ($how): the queue does not admit the merge"
  cutfire "$cut_boot"
  has "$T/out" "'clash.txt' changed since the restart" "  the start says which file"
  check "$(cfopen):$(cutrefs):$(cutgit ls-files -s):$(cutmarks)" "open:$cut_refs:$cut_before" "  nothing kept, aborted or removed"
  rm -f "$cutdir/merge-run-boot"
  cutgit merge --abort
done
# Another session took the merge over before the restart and has been idle since: its lock still names it.
cut_recent=$cut_at; cut_at=$((cut_recent - 9000))
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
echo theirs > "$T/s2-cf/clash.txt"; cutmark "$HEAD_CF"
printf '{"session":"s-other","branch":"%s","seen":%s}' "$BR-s2cf" "$((cut_at + 60))" > "$cutdir/owner.json"
cut_before="$(cat "$T/s2-cf/clash.txt"):$(cutmarks)"
check "$(cutprobe "$cut_boot")" 4 "an idle session's lock from after the run began: the queue does not admit the merge"
cutstart "$cut_boot"
has "$T/out" "another session" "  the start says whose it may be"
check "$(cfopen):$(cutrefs):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)" "open:$cut_refs:$cut_before" "  its merge, file and lock stay"
cutgit merge --abort; rm -f "$cutdir/merge-run-live" "$cutdir/merge-run-file-bound" "$cutdir/owner.json"
cut_at=$cut_recent
# The owner lock's guard does not open as a finished run puts the lock back: the run's merge must still be judged.
python3 - "$B" "$T" <<'PY'
import runpy, sys, threading
from pathlib import Path
sys.path.insert(0, sys.argv[1])
rv = runpy.run_path(sys.argv[1] + "/run-vendor")
gd = Path(sys.argv[2]) / "guard-shut"
(gd / "owner.lock").mkdir(parents=True)
owner = {"lock": threading.RLock(), "pause": threading.Event(), "taken": True}
owner["pause"].set()
rv["_drop_merge_owner"](gd, owner, "x")
assert not owner["pause"].is_set() and "taken" not in owner
PY
check "$?" 0 "a guard file that does not open costs no finished merge run"
# The launcher's own scratch files are the dead run's: they never hold it, and none is left to keep the worktree.
cut_exclude="$(cutgit rev-parse --path-format=absolute --git-path info/exclude)"; mkdir -p "$(dirname "$cut_exclude")"
cp "$cut_exclude" "$T/cut-exclude" 2>/dev/null || : > "$T/cut-exclude"
for listed in no yes; do
  grep -v 'merge-run-' "$T/cut-exclude" > "$cut_exclude"
  [ "$listed" = no ] || echo '/.merge-run-*' >> "$cut_exclude"
  cutgit merge -q --no-edit origin/main > /dev/null 2>&1
  echo "MERGED" > "$T/s2-cf/.merge-run-s-cut"; mkdir "$T/s2-cf/.merge-check-s-cut"; echo log > "$T/s2-cf/.merge-check-s-cut/1"
  cutmark "$HEAD_CF"; cutstart "$cut_boot"
  has "$T/out" "rc=0" "the dead run's verdict and check folder (excluded: $listed): the start goes on"
  check "$(cd "$T/s2-cf" && ls -d .merge-* 2>/dev/null)" "" "  both removed"
  cut_ref=$cut_refs; cutkept clash.txt > /dev/null
done
cp "$T/cut-exclude" "$cut_exclude"
# Before the landed proof only an open merge ends the start: a landed branch's leftover mark is no reason to park it.
for merging in no yes; do
  printf 'left by hand\n' > "$cutdir/merge-run-left"
  [ "$merging" = no ] || cutgit merge -q --no-edit origin/main > /dev/null 2>&1
  for early in "" early; do
    ( s2; wt="$T/s2-cf"; set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; merge_run_left $early; echo "rc=$?" ) > "$T/out" 2>&1
    want=1; [ "$merging:$early" != no:early ] || want=0
    check "$(tail -n 1 "$T/out")" "rc=$want" "a mark left by hand (merge open: $merging, ${early:-at the merge})"
  done
  [ "$merging" = no ] || cutgit merge --abort
done
rm -f "$cutdir/merge-run-left"
# A core older than the owner lock's guard: a merge run still takes and gives back the lock, and recovery stands aside.
python3 - "$B" "$T" <<'PY'
import json, runpy, sys, threading
from pathlib import Path
sys.path.insert(0, sys.argv[1])
rv = runpy.run_path(sys.argv[1] + "/run-vendor")
core = rv["common"]
def write_owner(state, session, branch, handover=None, seen=None, handover_by=None):
    (Path(state) / "owner.json").write_text(json.dumps({"session": session, "branch": branch}))
core.write_owner = write_owner
del core.owner_locked
gd = Path(sys.argv[2]) / "old-core"
gd.mkdir()
owner = {"lock": threading.RLock(), "pause": threading.Event()}
rv["_take_merge_owner"](gd, owner, "s-new", "x", None, lambda *a: None)
assert json.loads((gd / "owner.json").read_text())["session"] == "s-new"
rv["_drop_merge_owner"](gd, owner, "x")
assert not (gd / "owner.json").exists() and not owner["pause"].is_set()
assert rv["restart_merge"](gd) is False
PY
check "$?" 0 "a core with no owner_locked: the merge run works as before, recovery stands aside"
# Two recoveries of the same work in one second make one commit: its ref already standing is no refusal.
for again in first second; do
  cutgit merge -q --no-edit origin/main > /dev/null 2>&1
  cutmark "$HEAD_CF"
  GIT_AUTHOR_DATE="@$cut_at +0000" GIT_COMMITTER_DATE="@$cut_at +0000" cutstart "$cut_boot"
  has "$T/out" "rc=0" "the same work kept in the same second ($again): the start goes on"
done
cut_ref=$cut_refs; cutkept clash.txt > /dev/null
check "$(cfopen):$(cutrefs)" "none:$cut_refs" "  one ref for both"
# A file is absent by the merge itself (main deleted it, a side renamed it) or by the resolver's own choice before the
# restart. Only one removed since holds the merge, and an index written since says nothing.
python3 - "$B" "$T" <<'PY'
import os, runpy, subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
rv = runpy.run_path(sys.argv[1] + "/run-vendor")
wt = Path(sys.argv[2]) / "gone-by-main"
wt.mkdir()
def git(*args, ok=True):
    r = subprocess.run(["git", "-C", str(wt), "-c", "user.name=t", "-c", "user.email=t", *args],
                       capture_output=True, text=True)
    assert r.returncode == 0 or not ok, r.stderr
    return r.stdout.strip()
def write(**files):
    for name, text in files.items():
        (wt / name).write_text(text)
    git("add", "-A")
    git("commit", "-qm", "c")
git("init", "-q", "-b", "main")
write(dropped="a", clash="base", ours_old="o\n" * 40, main_old="m\n" * 40, settled="s", helper="h")
git("checkout", "-qb", "side")
git("mv", "ours_old", "ours_new")
git("rm", "-q", "settled")
write(clash="side", main_old="m\n" * 40 + "side\n")
git("checkout", "-q", "main")
git("rm", "-q", "dropped")
git("mv", "main_old", "main_new")
write(clash="main", added="a", ours_old="o\n" * 40 + "main\n", settled="s2")
tip = git("rev-parse", "HEAD")
git("checkout", "-q", "side")
git("merge", "-q", tip, ok=False)
git("rm", "-qf", "settled")
boot = 2000
def age():
    for path in (*wt.iterdir(), wt):
        if path.name != ".git":
            os.utime(path, (1000, 1000))
look = lambda: rv["_restart_untouched"](wt, tip, "s-cut", boot)
age()
assert not any((wt / name).exists() for name in ("dropped", "ours_old", "main_old", "settled"))
git("status")
assert (wt / ".git/index").stat().st_mtime > boot
look()
for name in ("added", "helper"):   # one the merge brought, one it never touched
    git("rm", "-qf", name)
    try:
        look()
    except rv["v"].Refused as ex:
        assert name in str(ex), ex
    else:
        raise AssertionError("a removal since the restart was not seen: " + name)
    git("checkout", "-q", tip, "--", name)
    age()
    look()
PY
check "$?" 0 "a deletion or rename of the merge's own never holds it, a removal since the restart does"
# A git that fails once is this host's failure, never a park. A live launcher's merge is not touched by it.
mkdir "$T/cut-fail"
printf '#!/bin/sh\ncase "$*" in *"rev-parse --absolute-git-dir") echo "cannot fork(): Resource temporarily unavailable" >&2; exit 128;; esac\nexec "%s" "$@"\n' \
  "$(command -v git)" > "$T/cut-fail/git"
chmod +x "$T/cut-fail/git"
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
cutlegacy "$$" ",\"pid_start\":\"$mystart\""; cut_before=$(cutmarks)
REGATTA_BOOTED_AT="$((cut_at - 60))" cf resolve 'dforge=none; python3() { PATH="$T/cut-fail:$PATH" command python3 "$@"; }'
has "$T/out" "(exit 5); not running [start-merge-run]" "a git that fails beside a live launcher is the host's failure"
hasnt "$T/out" "merge-left" "  never a park"
check "$(cfopen):$(cutmarks)" "open:$cut_before" "  merge and mark untouched"
cutgit merge --abort; rm -f "$cutdir/merge-run-live"
# A file staged as deleted that exists again: git would refuse the abort, so no ref is written for it.
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
cutgit checkout --ours -- clash.txt; cutgit add clash.txt; cutgit rm -q --cached base.txt
cutmark "$HEAD_CF"
python3 -c 'import os, sys; os.utime(sys.argv[1], (int(sys.argv[2]),) * 2)' "$T/s2-cf/base.txt" "$((cut_at + 2))"
check "$(cutprobe "$cut_boot")" 4 "a file staged as deleted that exists again: the queue does not admit the merge"
has "$T/cut-probe" "staged as deleted and exists again" "  and says so"
check "$(cfopen):$(cutrefs)" "open:$cut_refs" "  no ref, and the merge stays"
cut_branch=$(cat "$cutdir/../HEAD"); printf '%s\n' "$HEAD_CF" > "$cutdir/../HEAD"
check "$(cutprobe "$cut_boot")" 4 "a detached HEAD is judged, not taken for a git that failed"
printf '%s\n' "$cut_branch" > "$cutdir/../HEAD"
cutgit add base.txt; cutgit merge --abort; cutgit reset -q --hard "$HEAD_CF"
rm -f "$cutdir/merge-run-live" "$cutdir/merge-run-file-bound" "$cutdir/owner.json"
# A staged file edited again before the restart: git would refuse the abort, so nothing is tried or written.
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
echo resolved > "$T/s2-cf/clash.txt"; cutgit add clash.txt; echo again >> "$T/s2-cf/clash.txt"
cutmark "$HEAD_CF"; cut_before="$(cutgit ls-files -s):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)"
check "$(cutprobe "$cut_boot")" 4 "a staged file edited again: the queue does not admit the merge"
cutstart "$cut_boot"
has "$T/out" "edited again after it was staged" "  the start says so"
check "$(cfopen):$(cutrefs):$(cutgit ls-files -s):$(cat "$T/s2-cf/clash.txt"):$(cutmarks)" "open:$cut_refs:$cut_before" \
  "  no snapshot, and the merge stays"
# A stop during the abort is delivered after git ends, so no index.lock is left for the retry to fail on.
cutgit add clash.txt; cutmark "$HEAD_CF"
REGATTA_BOOTED_AT="$cut_boot" python3 - "$B" "$T/s2-cf" <<'PY'
import os, runpy, signal, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
rv = runpy.run_path(sys.argv[1] + "/run-vendor")
wt, git, ended = Path(sys.argv[2]), rv["v"].git, []
def stopped(signum, frame):
    raise SystemExit(128 + signum)
signal.signal(signal.SIGTERM, stopped)
def stop_in_abort(repo, *args):
    if args != ("merge", "--abort"):
        return git(repo, *args)
    os.kill(os.getpid(), signal.SIGTERM)
    out = git(repo, *args)
    ended.append(True)
    return out
with patch.object(rv["v"], "git", stop_in_abort):
    try:
        rv["restart_merge"](wt)
    except SystemExit as ex:
        assert ex.code == 143 and ended, (ex.code, ended)
    else:
        raise AssertionError("the stop was lost")
PY
check "$?:$(cfopen):$([ -e "$cutdir/../index.lock" ] && echo locked || echo free)" "0:none:free" "a stop waits for the abort to end"
cutstart "$cut_boot"
check "$(tail -1 "$T/out"):$(cutmarks)" "rc=0:" "  the next start completes the cleanup"
# With no merge open there is nothing to clear: a merge since committed, or a dirty tree, never parks on a dead mark.
for state in moved dirty; do
  cutmark "$HEAD_CF"; rm -f "$cutdir/owner.json"
  if [ "$state" = moved ]; then cutmark "$cut_other"; rm -f "$cutdir/owner.json"; else echo local > "$T/s2-cf/other-edit"; fi
  cutstart "$cut_boot"
  check "$(tail -1 "$T/out"):$([ -e "$cutdir/merge-run-live" ] && echo kept || echo gone)" "rc=0:gone" \
    "a dead mark with no open merge and HEAD or the tree $state: spent, no park"
  rm -f "$T/s2-cf/other-edit"
done
rm -f "$cutdir/merge-run-file-bound"
# A writer ignoring the lock can still replace the dead session's lock while git aborts.
cutgit merge -q --no-edit origin/main > /dev/null 2>&1
cutmark "$HEAD_CF"
mkdir "$T/cut-bin"
cat > "$T/cut-bin/git" <<'SH'
#!/bin/sh
case "$*" in
  *"merge --abort")
    "$CUT_GIT" "$@" || exit 1
    printf '%s' '{"session":"new"}' > "$CUT_LOCK"
    exit $?;;
esac
exec "$CUT_GIT" "$@"
SH
chmod +x "$T/cut-bin/git"
REGATTA_BOOTED_AT="$cut_boot" cf resolve 'dforge=none; export CUT_GIT="$(command -v git)" CUT_LOCK="$cutdir/owner.json"; export PATH="$T/cut-bin:$PATH"'
has "$T/out" "FAIL_CLASS=job:merge-left" "owner changed during abort: no start beside it"
check "$(cfopen):$(cat "$cutdir/owner.json")" 'none:{"session":"new"}' "  the replacement lock survives"
rm -f "$cutdir/merge-run-live" "$cutdir/merge-run-file-bound" "$cutdir/owner.json"
# 3l: a stop. The stub opens the merge, writes the run record merge_started reads, and stays
cat > "$T/merge-stay.sh" <<'PY'
#!/usr/bin/env python3
import json, os, pathlib, re, subprocess, sys, time
a = sys.argv[1:]
if a[0] == "--end":
    time.sleep(2)   # a real end takes seconds: the window a second signal lands in
    sys.exit(0)
runs = pathlib.Path.home() / "Library/Logs/claude-weekly/run-seed-runs"
runs.mkdir(parents=True, exist_ok=True)
(runs / "s2-stay.json").write_text(json.dumps({"session": a[a.index("--session-id") + 1]}))
subprocess.run(["git", "-C", a[2], "merge", "--no-edit", re.search(r"git merge --no-edit ([0-9a-f]{7,40})", a[1]).group(1)], capture_output=True)
seen = pathlib.Path(os.environ["STUB_MERGE_SEEN"])
tmp = seen.with_suffix(".tmp")
tmp.write_text("%d %d" % (os.getpid(), os.getppid()))
tmp.replace(seen)
time.sleep(120)
PY
chmod +x "$T/merge-stay.sh"
gone() {   # an orphan a container's first process never reaps is a zombie: ended all the same
  local st
  for _ in $(seq 1 300); do st=$(ps -o stat= -p "$1" 2>/dev/null); case "$st" in ""|Z*) echo gone; return;; esac; sleep 0.1; done
  echo alive
}
stay() {   # the fire in the background, its merge run at work: $cfp its shell, $stp the stub, $rvp run-vendor
  rm -f "$T/merge-seen.json"
  ( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf; dry=0; start=0; probe=0
    set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; host_fail() { echo "HOST_FAIL $1 [$2]"; }
    export VENDOR_MERGE_RUN="$T/merge-stay.sh" STUB_MERGE_SEEN="$T/merge-seen.json"; base_merge; echo "rc=$?" ) > "$T/out" 2>&1 &
  cfp=$!
  for _ in $(seq 1 600); do [ -s "$T/merge-seen.json" ] && break; sleep 0.1; done
  read -r stp rvp < "$T/merge-seen.json"
}
stay
check "$(cfopen)" "open" "a one-shot with no claim, its merge run at work"
kill -TERM "$cfp"; wait "$cfp"; check "$?" "143" "  TERM to its shell alone: it exits on it"
check "$(gone "$rvp"):$(gone "$stp"):$(cfopen):$(git -C "$T/s2-cf" rev-parse HEAD)" "gone:gone:none:$BEFORE_CF" \
  "  the merge run stopped with it, the merge undone"
stay
kill -TERM "$rvp"; sleep 1; kill -TERM "$rvp" 2>/dev/null
wait "$cfp"
check "$(cfopen):$(git -C "$T/s2-cf" status --porcelain | wc -l | tr -d ' ')" "none:0" "a second signal during the undo: the merge is still undone, the tree clean"
has "$T/out" "HOST_FAIL start merge run stopped by signal on laptop (exit 143)" "  handed back as a signal"
cf resolve
has "$T/out" "resolved by merge run" "a stopped merge run is tried again on the same main tip, as its signal's hand-back asks"
rcpt=$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print("ok" if d["receipt"] and (d["receipt_file"] or "").split() == [d["receipt"], "normal"] else "bad %r" % d)' "$T/merge-seen.json")
check "$rcpt" "ok" "  its start is handed the floor's one-use receipt, which the worktree's file holds with the build's priority"
check "$([ -e "$CFGD/claude/merge-receipt" ] && echo kept || echo spent)" "spent" "  a receipt the start never spent is removed once the run ends"
# 3m: the left-alive mark stands before every skip
mkdir -p "$CFGD/claude"; touch "$CFGD/claude/merge-run-left"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf; afters=("$BR-epsilon"); fromq="fleet:x"; brief_afters=(); dforge=none
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAILED: a merge run was left alive in $T/s2-cf" "a merge run left alive: no start behind predecessors either, read before its other words"
rm -f "$CFGD/claude/merge-run-left"
check "$(sed -n '/^base_merge() {/,/^}/p' "$B/dispatch" | awk '/merge_run_left \|\|/ && !l {l=NR} /base merge: off|= off/ && !s {s=NR} END {print (l && s && l < s) ? "before" : "after"}')" \
  "before" "  nor with the base-merge switch off"
check "$(sed -n '/^after_merge() {/,/^}/p' "$B/dispatch" | awk '/merge_run_left \|\|/ && !l {l=NR} /landed.py" curated/ && !c {c=NR} END {print (l && c && l < c) ? "before" : "after"}')" \
  "before" "  nor on a curated branch"
# 3o (queue-no-eat S14): one judged merge road. A judge's fail parks the step as a conflict, the tip's one run spent
s14tip() {   # a new main tip clashing with the branch, so the ledger allows a fresh run
  echo "main-$1" > "$T/s2-other/clash.txt"; "${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
  echo "main-$1" > "$T/s2-other/clash.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main clash $1"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
  git -C "$T/s2-repo" fetch -q origin
}
s14tip s14a
BEFORE_CF=$(git -C "$T/s2-cf" rev-parse HEAD)
rm -f "$T/merge-seen.json" "$T/judge-seen"
cf resolve 'export STUB_JUDGE=fail STUB_JUDGE_SEEN="$T/judge-seen"'
has "$T/out" "FAIL_CLASS=job:merge-conflict" "a merge its judge fails: parked as a conflict, with the S11 wake"
has "$T/out" "the judge (claude, opus) did not pass the merge (fail)" "  its reason the judge's"
check "$(git -C "$T/s2-cf" rev-parse HEAD):$(cfopen):$(git -C "$T/s2-cf" status --porcelain | wc -l | tr -d ' ')" "$BEFORE_CF:none:0" \
  "  nothing the judge held reached the branch, the tree clean"
rm -f "$T/merge-seen.json"
cf resolve 'export STUB_JUDGE_SEEN="$T/judge-seen"'
has "$T/out" "a merge run already ran on main" "  the next fire on the same main tip earns no second run"
has "$T/out" "FAIL_CLASS=job:merge-conflict" "  parked again, no wait"
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo none):$(wc -l < "$T/judge-seen" | tr -d ' ')" "none:1" "  no merge run, no second judging"
# 3p: a judge with no result is the host's (exit 3), never a hold: undone, its ledger row `unjudged`, the next fire runs
s14tip s14b
rm -f "$T/merge-seen.json"
cf resolve 'export STUB_JUDGE=crash'
has "$T/out" "HOST_FAIL start merge run could not tell on laptop (exit 3: " "a judge that gave no result: this host's failure"
has "$T/out" "gave no result" "  saying the judge gave none"
hasnt "$T/out" "merge-conflict" "  never parked as a conflict"
check "$(git -C "$T/s2-cf" rev-parse HEAD):$(cfopen)" "$BEFORE_CF:none" "  the merge undone"
rm -f "$T/merge-seen.json"
cf resolve
has "$T/out" "resolved by merge run" "  the next fire on the same main tip runs and judges again, and merges on its pass"
BEFORE_CF=$(git -C "$T/s2-cf" rev-parse HEAD)
# 3q: the launcher's own check fails: held as a conflict, and no judge is asked
s14tip s14c
rm -f "$T/merge-seen.json" "$T/judge-seen"
cf resolve 'export STUB_CHECK_RC=1 STUB_JUDGE_SEEN="$T/judge-seen"'
has "$T/out" "FAIL_CLASS=job:merge-conflict" "a merge whose launcher's check fails: parked as a conflict"
has "$T/out" "the launcher's check did not pass (exit 1" "  its reason the check's"
check "$([ -e "$T/judge-seen" ] && echo judged || echo none):$(git -C "$T/s2-cf" rev-parse HEAD)" "none:$BEFORE_CF" "  never put to the judge, nothing on the branch"
# 3r: run-vendor's exit 5, a person's merge state (a merge already open, a merge run left alive): its own class, no
# wake, no grant (S14 review, finding 2)
mkdir -p "$T/here5/bin"
printf '#!/usr/bin/env python3\nimport sys\nprint("held: a merge is already open in this worktree", file=sys.stderr)\nsys.exit(5)\n' > "$T/here5/bin/run-vendor"
printf 'clash.txt\0' > "$T/fz5"
( s2; wt="$T/s2-cf"; branch="$BR-s2cf"; topic=s2cf; here="$T/here5"
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }; host_fail() { echo "HOST_FAIL $1 [$2]"; }; queue_refused() { return 1; }
  start_floor_gate() { :; }; read_mode() { echo "0 default default"; }
  merge_conflict "base merge" main "$(git -C "$T/s2-cf" rev-parse origin/main)" "clash.txt" "$T/fz5"; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAIL_CLASS=job:merge-left" "run-vendor's exit 5: a person's merge state, its own class"
has "$T/out" "meets a person's merge state in $T/s2-cf" "  said so"
has "$T/out" "held: a merge is already open in this worktree" "  with run-vendor's reason"
hasnt "$T/out" "merge-conflict" "  never merge-conflict's wake"
# 3s (fix round 2, finding 4): no writes wall here for the Claude judge's turn: the host's (exit 3), before the resolver
# is paid; no merge run starts and the tip stays unspent for a host that can judge it
s14tip s14d
rm -f "$T/merge-seen.json" "$T/judge-seen"
cf resolve 'export VENDOR_MERGE_JUDGE="" REMEDY_NO_WALL="fixture: no wall" STUB_JUDGE_SEEN="$T/judge-seen"'
has "$T/out" "HOST_FAIL start merge run could not tell on laptop (exit 3: " "no writes wall for the judge: this host's failure"
has "$T/out" "no writes wall here for its judge's turn (fixture: no wall)" "  saying why"
hasnt "$T/out" "merge-conflict" "  never parked as a conflict"
check "$([ -e "$T/merge-seen.json" ] && echo ran || echo none):$([ -e "$T/judge-seen" ] && echo judged || echo none):$(git -C "$T/s2-cf" rev-parse HEAD):$(cfopen)" \
  "none:none:$BEFORE_CF:none" "  no merge run, no judge, nothing on the branch"
# 3n: a merge run's start skips the floor, and its count leaves its build's claim out, on merge_conflict's one-use
# receipt (merge_pick) alone, never on a word a caller can type (DISPATCH_MERGE_FOR, DISPATCH_MERGE_QID; the fix
# round's finding 6, and round 2 of its review)
eval "$(sed -n '/^qreserved() {/,/^}/p' "$B/dispatch")"
cat > "$T/qres.py" <<'PY'
import sys
print(1 if "--except" in sys.argv and sys.argv[-1] == "q-mine" else 2)
PY
claims=$( Q="$T/qres.py"; qctx=(--host laptop); qkeys=x; fromq=""; landq=""; DISPATCH_MERGE_QID=q-mine
  for mp in 1 0; do merge_pick=$mp; qreserved; done | tr -d '\n' )
check "$claims" "12" "a merge run's count leaves its build's claim out on the receipt, never on the typed claim alone"
eval "$(sed -n '/^start_floor_gate() {/,/^}/p' "$B/dispatch")"
floor=$( for mp in 1 0; do
  ( dry=0; prio=normal; start=1; landq=""; finish_pick=0; DISPATCH_MERGE_FOR=s-build; DISPATCH_MERGE_QID=q-mine; merge_pick=$mp
    Q="$T/qres.py"; qctx=(--host laptop)
    self_host=laptop; shared_builders_gate() { :; }   # policy is covered by test_shared_builders; this case judges the floor receipt
    python3() { case "$1" in (-c|-I) exit 7;; (*) command python3 "$@";; esac; }; start_floor_gate && echo pass ) || echo judged
  done | tr '\n' ' ' )
check "$floor" "pass judged " "  the floor passes on the receipt its build's check left; the typed words alone are judged as any start"
eval "take_receipt() {
$(sed -n '/^  if \[ -n "\$merge_receipt" \]; then$/,/^  merge_receipt=""$/p' "$B/dispatch")
}"
rcpt() { ( ldir="$T/s2-cf"; merge_pick=0; merge_receipt="$1"; take_receipt; echo "$merge_pick" ) }
printf 'n-1\n' > "$CFGD/claude/merge-receipt"
got="$(rcpt n-2)$(rcpt n-1)$(rcpt n-1)$(rcpt '')$([ -e "$CFGD/claude/merge-receipt" ] && echo kept || echo spent)"
check "$got" "0100spent" "  the receipt is the nonce the file holds, once: a wrong word, a second use or none passes nothing"
# the fix round's review, round 1: the receipt carries its build's priority, so a force build's merge run starts in the
# room its build was claimed into (force's slot over the cap); pcap reads it, the start's own priority stays its own
rcptp() { ( ldir="$T/s2-cf"; merge_pick=0; merge_prio=""; merge_receipt="$1"; take_receipt; echo "$merge_pick:${merge_prio:-none}" ) }
printf 'n-3 force\n' > "$CFGD/claude/merge-receipt"; got="$(rcptp n-3)"
printf 'n-4 normal\n' > "$CFGD/claude/merge-receipt"; got="$got $(rcptp n-4)"
printf 'n-5 force\n' > "$CFGD/claude/merge-receipt"; got="$got $(rcptp 'n-5 force')"
check "$got" "1:force 1:none 0:none" "  a force build's receipt lends its start force's room; a normal one lends none; a typed word with the priority passes nothing"
rm -f "$CFGD/claude/merge-receipt"
cat > "$T/capstub.py" <<'PY'
import sys
print(4 if "--priority" in sys.argv and sys.argv[sys.argv.index("--priority") + 1] == "force" else 3)
PY
eval "$(sed -n '/^pcap() {/,/^}/p' "$B/dispatch")"
got=$( for mp in force ""; do ( prio=normal; merge_prio=$mp; max_runs=3; slotshare=""; qctx=(--host x --cap 3); QG="$T/capstub.py"; pcap ); done | tr '\n' ' ' )
check "$got" "4 3 " "  pcap: a merge run on a force receipt meets force's cap, one without it the plain cap"
# 3o: the no-pick hold of a vendor build whose conflict is left to run-vendor: the side that changed it wins
eval "$(sed -n '/^held_at() {/p; /^held_both() {/,/^}/p' "$B/dispatch")"
cat > "$T/keelstub-held.py" <<'PY'
import os, sys
ref = sys.argv[sys.argv.index("--ref") + 1]
rc = int(os.environ["HELD_HEAD"] if ref == "HEAD" else os.environ["HELD_MAIN"] if ref == "refs/remotes/origin/main" else os.environ["HELD_BASE"])
print("held: by %s" % ref if rc == 3 else "free")
sys.exit(rc)
PY
hb() {   # HEAD MAIN BASE: keel's exits there
  ( s2; wt="$T/s2-cf"; brief=b.md; p_keel="$T/keelstub-held.py"; sm_left_ref=refs/remotes/origin/main
    export HELD_HEAD=$1 HELD_MAIN=$2 HELD_BASE=$3
    held_why=$(held_at "$sm_left_ref"); hrc=$?; held_both; echo "$hrc" )
}
check "$(hb 3 0 0) $(hb 0 3 3) $(hb 0 3 0) $(hb 3 0 3) $(hb 3 3 0) $(hb 1 3 3)" "3 0 3 0 3 3" \
  "held: a hold or a release only one side has is read, whichever side; the branch unread leaves main's word"

# 4. No-remote repo (dforge = none): skipped cleanly
( s2; wt="$T/s2-wt"; branch="$BR-s2a"; dforge=none
  base_merge; echo "rc=$?" ) > "$T/out" 2>&1
check "$(cat "$T/out")" "rc=0" "no-remote repo (dforge=none): nothing to merge, no line, the run starts"
( s2; wt="$T/s2-wt"; branch="$BR-s2a"; afters=(other-step); dforge=none
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAILED: refused for good, --after (the brief's After: line)" "  a fire-time After: line there: refused for good, as the put does"
has "$T/out" "FAIL_CLASS=job:refused-for-good" "  with its class"
has "$T/out" "rc=1" "  no start"
# 4b. An origin that holds no main (dispatch's suites' fixtures push none): the run starts on its own base; behind a
# predecessor it still fails, as --after waits on that main
git init -q --bare "$T/s2-nomain.git"
git init -q -b work "$T/s2-nm"; git -C "$T/s2-nm" config user.email t@t; git -C "$T/s2-nm" config user.name t
git -C "$T/s2-nm" commit -q --allow-empty -m seed; git -C "$T/s2-nm" remote add origin "$T/s2-nomain.git"
git -C "$T/s2-nm" push -q origin work
NMHEAD=$(git -C "$T/s2-nm" rev-parse HEAD)
( s2; repo="$T/s2-nm"; wt="$T/s2-nm"; branch=work
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== base merge: origin/main did not fetch (" "an origin with no main: said"
has "$T/out" "rc=0" "  and the run starts"
check "$(git -C "$T/s2-nm" rev-parse HEAD)" "$NMHEAD" "  HEAD untouched"
( s2; repo="$T/s2-nm"; wt="$T/s2-nm"; branch=work; set +u; afters=(other-step); fromq=""
  set_fail_class() { :; }
  python3() { if [ "${2:-}" = judge ]; then echo "landed stub"; return 0; fi; command python3 "$@"; }
  after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "FAILED: origin/main did not fetch on laptop, and --after merges it first" "  behind a predecessor: still a failure"
has "$T/out" "rc=1" "  exits 1"

# 5. R11: curated branches (held PR, ready PR, -raw backup, launched records, unread PRs) skipped; open draft PR still merges
git -C "$T/s2-repo" fetch -q origin
git -C "$T/s2-repo" worktree add -q "$T/s2-cur" -b "$BR-s2cur" origin/main 2>/dev/null
(cd "$T/s2-cur" && echo fix > cur.txt && git add -A && git commit -qm "curated commit")
"${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo main-ahead > "$T/s2-other/ahead.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main ahead"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
BEFORE_CUR=$(git -C "$T/s2-cur" rev-parse HEAD)
# 5a. Fix round on a held PR
printf '{"%s": [{"number": 42, "state": "open", "draft": false, "labels": [{"name": "hold"}]}]}\n' "$BR-s2cur" > "$T/pr-held.json"
( s2; wt="$T/s2-cur"; branch="$BR-s2cur"
  LANDED_PRS="$T/pr-held.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== base merge: skipped (has held PR #42)" "fix round on a held PR: start merge skipped"
check "$(git -C "$T/s2-cur" rev-parse HEAD)" "$BEFORE_CUR" "  HEAD untouched"
# 5b. Open ready PR (no hold label)
printf '{"%s": [{"number": 43, "state": "open", "draft": false, "labels": []}]}\n' "$BR-s2cur" > "$T/pr-ready.json"
( s2; wt="$T/s2-cur"; branch="$BR-s2cur"
  LANDED_PRS="$T/pr-ready.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== base merge: skipped (has ready PR #43)" "ready PR: start merge skipped"
check "$(git -C "$T/s2-cur" rev-parse HEAD)" "$BEFORE_CUR" "  HEAD untouched"
# 5c. -raw backup
git -C "$T/s2-repo" branch -q "$BR-s2cur-raw" "$BEFORE_CUR"
( s2; wt="$T/s2-cur"; branch="$BR-s2cur"
  base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== base merge: skipped (has $BR-s2cur-raw backup)" "-raw backup: start merge skipped"
check "$(git -C "$T/s2-cur" rev-parse HEAD)" "$BEFORE_CUR" "  HEAD untouched"
git -C "$T/s2-repo" branch -q -D "$BR-s2cur-raw"
# 5c'. behind a predecessor too: nothing merges main into a curated branch
( s2; wt="$T/s2-cur"; branch="$BR-s2cur"; afters=("$BR-epsilon"); fromq="fleet:x"; brief_afters=()
  LANDED_PRS="$T/pr-held.json" after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== --after: skipped (has held PR #42)" "a curated branch behind a predecessor: --after's merge skipped"
check "$(git -C "$T/s2-cur" rev-parse HEAD)" "$BEFORE_CUR" "  HEAD untouched"
# 5d. Launched record in autofinish.json
CUR_GD=$(git -C "$T/s2-cur" rev-parse --path-format=absolute --git-dir)
mkdir -p "$CUR_GD/claude"
printf '{"outcome": "launched", "branch": "%s"}\n' "$BR-s2cur" > "$CUR_GD/claude/autofinish.json"
( s2; wt="$T/s2-cur"; branch="$BR-s2cur"
  base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== base merge: skipped (has launched autofinish record)" "launched autofinish record: start merge skipped"
check "$(git -C "$T/s2-cur" rev-parse HEAD)" "$BEFORE_CUR" "  HEAD untouched"
rm -f "$CUR_GD/claude/autofinish.json"
# 5e. Launched record in common git dir's claude/launched
mkdir -p "$T/s2-repo/.git/claude"
printf '%s %s via #44 2026-12-06\n' "$BR-s2cur" "$BEFORE_CUR" > "$T/s2-repo/.git/claude/launched"
( s2; wt="$T/s2-cur"; branch="$BR-s2cur"
  base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== base merge: skipped (has launched record)" "common-dir launched record: start merge skipped"
check "$(git -C "$T/s2-cur" rev-parse HEAD)" "$BEFORE_CUR" "  HEAD untouched"
rm -f "$T/s2-repo/.git/claude/launched"
# 5f. Unreadable PRs fail safe (skip rather than merge blindly)
echo '{ bad' > "$T/pr-bad.json"
( s2; wt="$T/s2-cur"; branch="$BR-s2cur"
  LANDED_PRS="$T/pr-bad.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== base merge: skipped (could not check curated state:" "unreadable PR state: fails safe and skips"
check "$(git -C "$T/s2-cur" rev-parse HEAD)" "$BEFORE_CUR" "  HEAD untouched"
# 5g. Open draft PR with no hold label: NOT curated, still merges origin/main
printf '{"%s": [{"number": 45, "state": "open", "draft": true, "labels": []}]}\n' "$BR-s2cur" > "$T/pr-draft.json"
( s2; wt="$T/s2-cur"; branch="$BR-s2cur"
  LANDED_PRS="$T/pr-draft.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== base merge: merged origin/main into $BR-s2cur" "open draft unheld PR: start merge still runs"

# the fix round's review, round 1: a branch that holds main already starts without asking GitHub, read or not
BEFORE_CUR=$(git -C "$T/s2-cur" rev-parse HEAD)
( s2; wt="$T/s2-cur"; branch="$BR-s2cur"; set +u; afters=(other-step); fromq=""
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  python3() { if [ "${2:-}" = judge ]; then echo "landed stub"; return 0; fi; command python3 "$@"; }
  LANDED_PRS="$T/pr-bad.json" after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== --after: $BR-s2cur holds origin/main already" "an --after step holding main: started, the curated state never asked"
has "$T/out" "rc=0" "  rc 0"
hasnt "$T/out" "after-curated-unread" "  no wait on GitHub's answer"
"${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo unread > "$T/s2-other/unread.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main past the curated branch"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
# Round 1's review. 5h: the curated state unread behind predecessors is a wait, never a skip (--after always merged)
BEFORE_CUR=$(git -C "$T/s2-cur" rev-parse HEAD)
( s2; wt="$T/s2-cur"; branch="$BR-s2cur"; set +u; afters=(other-step); fromq=""
  set_fail_class() { echo "FAIL_CLASS=$1:$2"; }
  python3() { if [ "${2:-}" = judge ]; then echo "landed stub"; return 0; fi; command python3 "$@"; }
  LANDED_PRS="$T/pr-bad.json" after_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "rc=1" "unread curated state behind a predecessor: no start"
has "$T/out" "FAIL_CLASS=wait:after-curated-unread" "  a wait"
has "$T/out" "the next step waits for a run to end" "  in the cap's waiting words"
check "$(git -C "$T/s2-cur" rev-parse HEAD)" "$BEFORE_CUR" "  HEAD untouched"
# 5i: a build's own check --ci PR (ready, labelled hold, check's mark in its body) is no curation: main still merges
check "$(sed -n 's/^CHECK_CI_MARK = \("[^"]*"\).*/\1/p' "$(dirname "$B")/bin/landed.py")" \
  "$(sed -n 's/^MARK = \("[^"]*"\).*/\1/p' "$(dirname "$B")/bin/check_ci.py")" "  landed.py's mark is check_ci's MARK"
"${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B main origin/main
echo ci-pr > "$T/s2-other/ci-pr.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main past the CI PR"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
python3 - "$T/pr-ci.json" "$BR-s2cur" <<'PY'
import json, sys
json.dump({sys.argv[2]: [{"number": 46, "state": "open", "draft": False, "labels": [{"name": "hold"}],
                          "body": "WIP\n\n<!-- wharf-runs check --ci -->\nBuild CI labelled this pull request `hold`."}]},
          open(sys.argv[1], "w"))
PY
( s2; wt="$T/s2-cur"; branch="$BR-s2cur"
  LANDED_PRS="$T/pr-ci.json" base_merge; echo "rc=$?" ) > "$T/out" 2>&1
has "$T/out" "== base merge: merged origin/main into $BR-s2cur" "a ready held PR with check --ci's mark: the start merge runs"
hasnt "$T/out" "skipped (has" "  never read as curated"

# 5j: a record of a landing the branch has moved past says nothing of the work on it now; a git that fails is no "clear"
curd() { python3 "$(dirname "$B")/bin/landed.py" curated "$T/s2-cur" "$BR-s2cur" 2>&1; echo "rc=$?"; }
printf '{}\n' > "$T/pr-none.json"; export LANDED_PRS="$T/pr-none.json"
OLD_CUR=$(git -C "$T/s2-cur" rev-parse HEAD~1); NOW_CUR=$(git -C "$T/s2-cur" rev-parse HEAD)
printf '%s %s via #44 2026-12-06\n' "$BR-s2cur" "$OLD_CUR" > "$T/s2-repo/.git/claude/launched"
check "$(curd | tail -1)" "rc=3" "a launched record the branch has moved past: clear, so main still merges"
printf '%s %s via #44 2026-12-06\n' "$BR-s2cur" "$NOW_CUR" >> "$T/s2-repo/.git/claude/launched"
check "$(curd | tail -1)" "rc=0" "  the tip's own record: curated"
rm -f "$T/s2-repo/.git/claude/launched"
printf '{"outcome": "launched", "branch": "%s", "tip": "%s"}\n' "$BR-s2cur" "$OLD_CUR" > "$CUR_GD/claude/autofinish.json"
check "$(curd | tail -1)" "rc=3" "  the lander's record alike: moved past, clear"
printf '{"outcome": "launched", "branch": "%s", "tip": "%s", "pushed": "%s"}\n' "$BR-s2cur" "$OLD_CUR" "$NOW_CUR" > "$CUR_GD/claude/autofinish.json"
check "$(curd | tail -1)" "rc=0" "  the tip it pushed: curated"
rm -f "$CUR_GD/claude/autofinish.json"
mkdir -p "$T/badgit"
realgit=$(command -v git)
rawf="$(git -C "$T/s2-cur" rev-parse --path-format=absolute --git-common-dir)/refs/heads/$BR-s2cur-raw"
mkdir -p "$(dirname "$rawf")"; echo garbage > "$rawf"
check "$(curd | tail -1)" "rc=4" "  a -raw backup ref that does not read (a malformed loose ref): unknown, never clear"
rm -f "$rawf"
for bad in show-ref for-each-ref git-common-dir; do
  printf '#!/bin/sh\ncase "$*" in *%s*) exit 128;; esac\nexec %s "$@"\n' "$bad" "$realgit" > "$T/badgit/git"; chmod +x "$T/badgit/git"
  badrc=$(PATH="$T/badgit:$PATH"; curd | tail -1)
  check "$badrc" "rc=4" "  git failing at $bad: unknown, never clear"
done
# round 2 of the fix round's review: a launched record on the tip, and merge-base alone failing: unknown, never clear
printf '{"outcome": "launched", "branch": "%s", "tip": "%s"}\n' "$BR-s2cur" "$(git -C "$T/s2-cur" rev-parse HEAD)" > "$CUR_GD/claude/autofinish.json"
check "$(curd | tail -1)" "rc=0" "  a launched record on the tip: curated"
printf '#!/bin/sh\ncase "$*" in *merge-base*) exit 128;; esac\nexec %s "$@"\n' "$realgit" > "$T/badgit/git"; chmod +x "$T/badgit/git"
badrc=$(PATH="$T/badgit:$PATH"; curd | tail -1)
check "$badrc" "rc=4" "  git failing at merge-base beside it: unknown, never clear"
rm -f "$CUR_GD/claude/autofinish.json"
unset LANDED_PRS

# 6. Fire path: a vendor build no session took keeps its tip; a Claude build merges main before its first turn
git -C "$T/s2-repo" fetch -q origin
"${S2O[@]}" fetch -q origin; "${S2O[@]}" checkout -q -B "$BR-s2vend" origin/main
mkdir -p "$T/s2-other/docs/handoff"
printf '# s2vend\nTask: vendor build test\nTier: worker\n' > "$T/s2-other/docs/handoff/2026-12-06-s2vend.md"
"${S2O[@]}" add -A; "${S2O[@]}" commit -qm "Seed: s2vend"; "${S2O[@]}" push -q origin "$BR-s2vend"
VSEED=$("${S2O[@]}" rev-parse HEAD)
"${S2O[@]}" checkout -q -B "$BR-s2cl" origin/main
mkdir -p "$T/s2-other/docs/handoff"
printf '# s2cl\nTask: claude build test\nTier: worker\n' > "$T/s2-other/docs/handoff/2026-12-06-s2cl.md"
"${S2O[@]}" add -A; "${S2O[@]}" commit -qm "Seed: s2cl"; "${S2O[@]}" push -q origin "$BR-s2cl"
"${S2O[@]}" checkout -q -B main origin/main
echo after-seed > "$T/s2-other/after-seed.txt"; "${S2O[@]}" add -A; "${S2O[@]}" commit -qm "main past seeds"; "${S2O[@]}" push -q origin main; "${S2O[@]}" checkout -q --detach
mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.off2"
# Vendor build (--harness codex), refused by its pre-flight here: base_merge's merge is taken back, HEAD at VSEED
DISPATCH_LOG="$T/vfire.log" DISPATCH_LABEL=org.example.claude.dispatch.s2repo.s2vend \
  "$B/dispatch" "$BR-s2vend" --repo "$T/s2-repo" --harness codex > "$T/vfire.out" 2>&1 || true
check "$(git -C "$T/s2-repo/.claude/worktrees/s2vend" rev-parse HEAD)" "$VSEED" \
  "vendor build fire path, no session started: the branch at its own tip"
has "$T/vfire.log" "== base merge: merged origin/main into $BR-s2vend" "  one road merged it (the fire log)"
has "$T/vfire.log" "== base merge: taken back, no run started on it" "  and took it back"
hasnt "$T/vfire.log" "== --after:" "  never --after's"
# Claude build (no --after): fire path merges origin/main before Claude's first turn
cat > "$T/claude-stub" <<'EOF'
#!/bin/sh
git rev-list --parents -n1 HEAD > "$STUB_CLAUDE_SEEN"
git log -1 --format=%s >> "$STUB_CLAUDE_SEEN"
echo "done"
EOF
chmod +x "$T/claude-stub"
rm -f "$T/claude-seen"
STUB_CLAUDE_SEEN="$T/claude-seen" DISPATCH_CLAUDE="$T/claude-stub" DISPATCH_LOG="$T/cfire.log" \
  DISPATCH_LABEL=org.example.claude.dispatch.s2repo.s2cl \
  "$B/dispatch" "$BR-s2cl" --repo "$T/s2-repo" --headless > "$T/cfire.out" 2>&1
check "$(head -1 "$T/claude-seen" | wc -w | tr -d ' ')" "3" "Claude build fire path (no --after): first turn starts on a 2-parent merge commit"
check "$(sed -n 2p "$T/claude-seen")" "Merge origin/main: the run starts on current main (dispatch)" "  with base merge commit message"
has "$T/cfire.log" "== base merge: merged origin/main into $BR-s2cl (main ahead by 1; a merge, never a rebase)" "  logged in fire log"
# An existing remote-backed worktree must recover before even an up-to-date --ff-only. Leave the next base
# merge off so the first turn sees exactly what recovery left, with a real branch fetch and synchronization.
printf 'off\n' > "$(cfg_own wharf-runs/base-merge)"
for kind in resolved unmerged; do
  topic="s2cut-$kind"; cutwt="$T/s2-repo/.claude/worktrees/$topic"
  git -C "$T/s2-repo" worktree add -q "$cutwt" -b "$BR-$topic" origin/main^
  mkdir -p "$cutwt/docs/handoff"
  printf 'Task: test restart\nTier: worker\n' > "$cutwt/docs/handoff/2026-12-06-$topic.md"
  echo branch > "$cutwt/after-seed.txt"
  cg=(git -C "$cutwt")
  "${cg[@]}" add -A; "${cg[@]}" commit -qm "Seed: $topic"; "${cg[@]}" push -q origin "$BR-$topic"
  cuthead=$("${cg[@]}" rev-parse HEAD)
  "${cg[@]}" merge -q --no-edit origin/main > /dev/null 2>&1
  check "$("${cg[@]}" diff --name-only --diff-filter=U)" after-seed.txt "remote $kind fixture starts with a conflict"
  if [ "$kind" = resolved ]; then
    echo both > "$cutwt/after-seed.txt"; "${cg[@]}" add after-seed.txt
    kept="staged merge kept at refs/merge-runs/"
  else
    kept="unmerged files, the working files kept at refs/merge-runs/restart-"
  fi
  cutdir=$("${cg[@]}" rev-parse --absolute-git-dir)/claude; mkdir -p "$cutdir"
  cutmark "$cuthead" "$("${cg[@]}" rev-parse origin/main)" "$BR-$topic"
  if [ "$kind" = unmerged ]; then
    # An ordinary put has to get past the parked ledger entry before the fire below can even see the mark.
    mv "$T/queue-repo.off2" "$(cfg_own wharf-runs/queue-repo)"
    qreset
    python3 "$QB" enqueue --repo "$T/s2-repo" --branch "$BR-$topic" "${QC[@]}" > "$T/cut-put"
    cutkey="s2-repo--$topic"
    printf 'merge run left: its launcher died and its session may still work: %s; end its session, reset to %s, then remove this file\n' \
      "$(cat "$cutdir/merge-run-live")" "$cuthead" > "$cutdir/merge-run-left"
    rm -f "$cutdir/merge-run-live"; cutleftage
    cutpark() {
      python3 - "$QB" "$cutkey" "$((cut_at + 20))" <<'PY'
import importlib.util, sys
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld))
ld.exec_module(q)
store, key = q.Fleet(q.home()), sys.argv[2]
e = store.entries()[key]
if not q.ledger(e):
    e.update(job_id="cut-job", history=[], step=1, step_since=0, lease_n=0, needs=q.keep_needs(e.get("needs")))
q.ledger_park(e, int(sys.argv[3]), "merge needs attention", "job", "merge-left", "laptop")
assert store.do([{"op": "set", "key": key, "fields": e}], "park interrupted merge", defer=False) == ["set"]
PY
    }
    cutpark
    cutjob=$(qget "$cutkey" job_id)
    check "$(qget "$cutkey" state)" parked "the queue holds an actual merge-left ledger entry"
    cutput() {
      DISPATCH_MAX_RUNS=0 REGATTA_BOOTED_AT="$cut_boot" "$B/dispatch" "$BR-$topic" --repo "$T/s2-repo" > "$T/cut-dispatch" 2>&1
    }
    printf 'manual merge\n' > "$cutdir/../MERGE_MSG"
    cutput
    check "$(qget "$cutkey" state)" parked "ordinary dispatch cannot wake an unrelated manual merge"
    printf 'merge-run-s-cut\n' > "$cutdir/../MERGE_MSG"
    cut_before=$(cutmarks)
    cutput
    check "$(qget "$cutkey" state host job_id)" "queued laptop $cutjob" "ordinary dispatch wakes the same interrupted job on its host"
    check "$(cutmarks):$("${cg[@]}" diff --name-only --diff-filter=U)" "$cut_before:after-seed.txt" "  admission leaves recovery to the fire"
    cutpark
    REGATTA_BOOTED_AT="$cut_boot" python3 "$QB" sweep "${QC[@]}" --cap 0 > "$T/cut-sweep" 2>&1
    check "$(qget "$cutkey" state host job_id)" "queued laptop $cutjob" "the host's sweep wakes an existing preboot park without a new put"
    qreset
    mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.off2"
  fi
  REGATTA_BOOTED_AT="$cut_boot" STUB_CLAUDE_SEEN="$T/$topic.seen" DISPATCH_CLAUDE="$T/claude-stub" \
    DISPATCH_LOG="$T/$topic.log" DISPATCH_LABEL="org.example.claude.dispatch.s2repo.$topic" \
    "$B/dispatch" "$BR-$topic" --repo "$T/s2-repo" --headless > "$T/$topic.out" 2>&1
  has "$T/$topic.log" "$kept" "remote $kind merge recovered before synchronization"
  check "$(awk 'NR==1 {print $1}' "$T/$topic.seen"):$("${cg[@]}" status --porcelain)" "$cuthead:" "  first turn reached at the clean original tip"
done
rm -f "$(cfg_own wharf-runs/base-merge)"
# Probe merges nothing
PROBE_HEAD=$(git -C "$T/s2-repo" rev-parse HEAD)
DISPATCH_CLAUDE="$T/claude-stub" "$B/dispatch" --probe --repo "$T/s2-repo" --headless > "$T/pfire.out" 2>&1
check "$(git -C "$T/s2-repo" rev-parse HEAD)" "$PROBE_HEAD" "probe merges nothing"
mv "$T/queue-repo.off2" "$(cfg_own wharf-runs/queue-repo)"

# 6b. merge-run-double-slot: a claimed build waiting on its start-merge run counts one slot in held()/busy(), not two
echo "merge-run-double-slot: waiting claim plus live start-merge run counts one slot"
qreset
ln -s "$T/repo" "$T/repo-link"
cat > "$T/merge-slot.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys

qb, launchctl, repo, repo_link, other, shell_pid = sys.argv[1:7]
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("dq_merge_slot", qb)
spec = importlib.util.spec_from_loader(loader.name, loader)
q = importlib.util.module_from_spec(spec)
loader.exec_module(q)

runs_dir = q.logdir() / "run-seed-runs"
claims = q.claims_dir()


def clear():
    for d in (runs_dir, claims):
        if d.is_dir():
            for p in d.glob("*.json"):
                p.unlink(missing_ok=True)
    runs_dir.mkdir(parents=True, exist_ok=True)
    claims.mkdir(parents=True, exist_ok=True)


def write_res(qid, topic, rp, waiting=True, pid=None):
    r = {"qid": qid, "at": q.now(), "label": "org.example.claude.dispatch.t." + qid,
         "pid": os.getpid() if pid is None else int(pid), "repo": rp, "topic": topic}
    if waiting:
        r["waiting"] = True
    q._reswrite(qid, "a", r)


def write_run(name, topic, rp, merge_for=None, ended=None):
    st = {"session": "s-" + name, "branch": "claude/laptop/2026-10-29-" + topic,
          "repo": rp, "topic": topic, "pid": os.getpid(), "mode": "headless", "started": q.now()}
    if merge_for is not None:
        st["merge_for"] = merge_for
    if ended is not None:
        st["ended"] = ended
    (runs_dir / (name + ".json")).write_text(json.dumps(st))


def counts():
    return len(q.held(launchctl)), q.busy(launchctl, own_only=True, publish=False)


# Waiting claim alone: held=1, busy=1
clear()
write_res("fleet:m1", "s2cf", repo, waiting=True)
assert counts() == (1, 1), f"waiting alone: {counts()}"

# Waiting claim + live start-merge run of same repo: held=0, busy=1 (one slot, not two)
write_run("m1", "merge-s2cf", repo, merge_for="start-merge:claude/laptop/2026-10-29-s2cf")
assert counts() == (0, 1), f"waiting + live start-merge: {counts()}"

# Once the merge run ends, the waiting claim holds its 1 slot again
write_run("m1", "merge-s2cf", repo, merge_for="start-merge:claude/laptop/2026-10-29-s2cf", ended=q.now())
assert counts() == (1, 1), f"waiting + ended start-merge: {counts()}"

# Same repo via symlink (same_repo check)
clear()
write_res("fleet:m2", "s2cf", repo, waiting=True)
write_run("m2", "merge-s2cf", repo_link, merge_for="start-merge:claude/laptop/2026-10-29-s2cf")
assert counts() == (0, 1), f"symlink repo spelling: {counts()}"

# Slugified topic (uppercase/underscore/dot in branch topic -> dispatch --start slug)
clear()
write_res("fleet:m3", "Foo_Bar.1", repo, waiting=True)
write_run("m3", "merge-foo-bar-1", repo, merge_for="start-merge:claude/laptop/2026-10-29-Foo_Bar.1")
assert counts() == (0, 1), f"slugified topic: {counts()}"

# A same-repo start-merge run of another topic never absorbs this claim
clear()
write_res("fleet:m8", "s2cf", repo, waiting=True)
write_run("m8", "merge-zzz", repo, merge_for="start-merge:claude/laptop/2026-10-29-zzz")
assert counts() == (1, 2), f"other topic: {counts()}"

# Two topics with one slug (foo_bar, foo-bar): foo_bar's merge run absorbs foo_bar's claim alone
clear()
write_res("fleet:m9", "foo-bar", repo, waiting=True)
write_run("m9", "merge-foo-bar", repo, merge_for="start-merge:claude/laptop/2026-10-29-foo_bar")
assert counts() == (1, 2), f"same slug, other branch: {counts()}"
write_res("fleet:m9b", "foo_bar", repo, waiting=True)
assert counts() == (1, 2), f"same slug, own branch absorbed: {counts()}"

# A matching branch still needs its expected start slug
clear()
write_res("fleet:m10", "s2cf", repo, waiting=True)
write_run("m10", "merge-zzz", repo, merge_for="start-merge:claude/laptop/2026-10-29-s2cf")
assert counts() == (1, 2), f"own branch, wrong start slug: {counts()}"

# A topic with no ASCII letters or digits slugs to bare merge; the branch identifies its claim
clear()
write_res("fleet:m11", "---", repo, waiting=True)
write_run("m11", "merge", repo, merge_for="start-merge:claude/laptop/2026-10-29----")
assert counts() == (0, 1), f"bare merge slug, own branch: {counts()}"

# Unrelated merge-<topic> runs (missing merge_for, or vendor build's session id) still count 2
for label, mf in (("no-merge-for", None), ("vendor-merge-for", "s-vendor-1")):
    clear()
    write_res("fleet:m4", "s2cf", repo, waiting=True)
    write_run("m4", "merge-s2cf", repo, merge_for=mf)
    assert counts() == (1, 2), f"{label}: {counts()}"

# Start-merge run in a different repo does not absorb this repo's waiting claim
clear()
write_res("fleet:m5", "s2cf", repo, waiting=True)
write_run("m5", "merge-s2cf", other, merge_for="start-merge:claude/laptop/2026-10-29-s2cf")
assert counts() == (1, 2), f"other repo: {counts()}"

# Non-waiting claim is not absorbed by a live start-merge run
clear()
write_res("fleet:m6", "s2cf", repo, waiting=False)
write_run("m6", "merge-s2cf", repo, merge_for="start-merge:claude/laptop/2026-10-29-s2cf")
assert counts() == (1, 2), f"non-waiting claim: {counts()}"

# Empty topics and another branch's punctuation-only topic never match a bare merge slug
for bad in ("", "---"):
    clear()
    write_res("fleet:m7", bad, repo, waiting=True)
    write_run("m7", "merge", repo, merge_for="start-merge:claude/laptop/2026-10-29-x")
    assert counts() == (1, 2), f"bad topic {bad!r}: {counts()}"

# Leave a waiting reservation in place for the CLI `reserved` check below
clear()
write_res("fleet:m1", "s2cf", repo, waiting=True, pid=shell_pid)
print("ok")
PY
check "$(python3 "$T/merge-slot.py" "$QB" "$T/launchctl" "$T/repo" "$T/repo-link" "$T/other" "$$")" "ok" \
  "waiting claim + live merge-<topic> start-merge run counts 1 slot in held()/busy(); unrelated runs count 2"
printf '{"session": "s-cli", "branch": "%s-s2cf", "repo": "%s", "topic": "merge-s2cf", "merge_for": "start-merge:%s-s2cf", "pid": %s, "mode": "headless", "started": %s}\n' \
  "$BR" "$T/repo" "$BR" "$$" "$(date +%s)" > "$HL/Logs/claude-weekly/run-seed-runs/m1.json"
check "$(python3 "$QB" reserved "${QC[@]}")" "0" "  dispatch-queue reserved prints 0 while that start-merge run is live"
rm -f "$HL/Logs/claude-weekly/run-seed-runs/m1.json"
check "$(python3 "$QB" reserved "${QC[@]}")" "1" "  and 1 once the start-merge run is gone"
# the topic held() expects is the one dispatch's own start line writes: its slug line, evaluated, against _start_slug
slug_line=$(grep '^\[ "\$start" = 1 \] && topic=\$(printf' "$B/dispatch")
check "$(printf '%s\n' "$slug_line" | grep -c .)" "1" "  dispatch has the one start-slug line held() mirrors"
want=$(python3 - "$QB" <<'PY'
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("dq_slug", sys.argv[1])
spec = importlib.util.spec_from_loader(loader.name, loader)
q = importlib.util.module_from_spec(spec)
loader.exec_module(q)
print(" ".join(q._start_slug("merge", t) for t in ("s2cf", "Foo_Bar.1", "---")))
PY
)
got=$(for t in s2cf Foo_Bar.1 ---; do ( start=1; lname="merge · $t"; topic=x; eval "$slug_line"; printf '%s ' "$topic" ); done)
check "${got% }" "$want" "  dispatch --start's slug of merge · <topic> equals _start_slug (s2cf, Foo_Bar.1, ---)"
check "$want" "merge-s2cf merge-foo-bar-1 merge" "  and both give the topics the cases above write"
# the slug's input is the claim's topic only through two hand-offs before that line: dispatch passes the build's
# topic to run-vendor, and run-vendor names the merge run `merge · <topic>`; either changing would bring back two
# slots with every case above still green (the landing review's fourth finding)
check "$(grep -c -- '--topic "${topic:-$branch}"' "$B/dispatch")" "1" "  dispatch hands its merge run the build's topic"
check "$(grep -c '"--start", prompt, str(wt), "merge · " + topic,' "$B/run-vendor")" "1" \
  "  run-vendor names that run merge · <topic>"
rm -f "$T/repo-link"
qreset

echo "dead-vendor-dirty-tree: an --after start clears dead vendor edits held in an origin snapshot before merging main"
eval "$(sed -n '/^after_merge() {/,/^}/p; /^base_merge() {/,/^}/p; /^merge_run_left() {/,/^}/p; /^merge_id() {/,/^}/p; /^lock_live() {/,/^}/p; /^unmerged_z() {/,/^}/p; /^unmerged_said() {/p; /^sm_left=/p; /^lend_traps() {/,/^}/p; /^unlend_traps() /p; /^merge_conflict() {/,/^}/p; /^plan_work() {/,/^}/p; /^read_mode() {/,/^}/p; /^fit_screen_name() {/,/^}/p; /^screen_guard() {/,/^}/p; /^screen_live() {/,/^}/p; /^base_unmerge() {/,/^}/p; /^base_took() /p; /^base_back() /p' "$B/dispatch")"
(
  core="${core:-$(cd "$B/../../regatta/hooks" && pwd)}"; here="$(dirname "$B")"; p_merge=""
  export HOME="$T/dv-home"; HL="$T/dv-home/Library"; mkdir -p "$HL/Logs/claude-weekly/run-seed-runs" "$T/dv-bin"
  cat > "$T/dv-bin/git" <<'SH'
#!/bin/sh
case " $* " in *" ls-remote "*) echo "LS_REMOTE:$*" >> "${DV_TRACE:-/dev/null}" ;; esac
exec "$DV_REAL_GIT" "$@"
SH
  chmod +x "$T/dv-bin/git"
  export DV_REAL_GIT; DV_REAL_GIT="$(command -v git)"; export PATH="$T/dv-bin:$PATH"
  git init -q --bare "$T/dv-orig.git"
  git init -q -b main "$T/dv-repo"
  git -C "$T/dv-repo" config user.name t; git -C "$T/dv-repo" config user.email t@t
  printf 'ignored.log\n' > "$T/dv-repo/.gitignore"
  printf 'f0\n' > "$T/dv-repo/f.txt"; printf 'g0\n' > "$T/dv-repo/g.txt"
  git -C "$T/dv-repo" add .; git -C "$T/dv-repo" commit -qm init
  git -C "$T/dv-repo" remote add origin "$T/dv-orig.git"; git -C "$T/dv-repo" push -q origin main
  br="claude/laptop/2026-12-30-dv"
  git -C "$T/dv-repo" worktree add -q -b "$br" "$T/dv-wt" origin/main
  git -C "$T/dv-wt" push -q origin "$br"
  base_head=$(git -C "$T/dv-wt" rev-parse HEAD)
  git -C "$T/dv-repo" checkout -q main
  printf 'main-f\n' > "$T/dv-repo/f.txt"; git -C "$T/dv-repo" commit -qam "main touches f"
  git -C "$T/dv-repo" push -q origin main; git -C "$T/dv-repo" checkout -q --detach

  make_snap() {
    python3 - "$T/dv-wt" "$br" "$base_head" "$B" "${1:-push}" <<'PY'
import os, pathlib, sys
wt, br, head, b, mode = sys.argv[1:]
sys.path.insert(0, b)
import vendorcheckpoint as c
cp = c.Checkpoints(pathlib.Path(wt), "codex", {}, lambda: None, recorded=True)
tree = cp.tree(head)
body = f"wip\n\n{c.TAG}\nBranch-Key: {c.siderefs.branch_key(br)}\nSnapshot-Time: 1\nReason: cap\n"
env = dict(os.environ, GIT_AUTHOR_NAME="Codex", GIT_AUTHOR_EMAIL="t@t",
           GIT_COMMITTER_NAME="Codex", GIT_COMMITTER_EMAIL="t@t")
sha = cp.command("commit-tree", "--no-gpg-sign", tree, "-p", head, data=body.encode(), env=env).decode().strip()
ref = cp.cp.wip_ref(br)
if mode == "push":
    cp.command("push", "-qf", "origin", f"{sha}:{ref}")
print(ref, sha)
PY
  }
  write_rec() {
    printf '{"mode":"vendor","branch":"%s","repo":"%s","wt":"%s","pid":%s,"session":"s-dv","started":100,"agent":"codex","snapshot":{"ref":"%s","sha":"%s","pushed":true},"checkpoint_trust":"%s"}\n' \
      "$br" "$T/dv-repo" "$T/dv-wt" "$1" "$2" "$3" "$(cd "$B" && python3 -c 'import sys, vendorcheckpoint as c; print(c.code_trust(sys.argv[1]))' "$T/dv-wt")" > "$HL/Logs/claude-weekly/run-seed-runs/dv.json"
  }
  run_after() {
    ( repo="$T/dv-repo"; wt="$T/dv-wt"; branch="$br"; afters=("$BR-epsilon"); fromq="fleet:x"; self_host=laptop; dry=0; start=0; probe=0; mode=ask
      qctx=(--host laptop); Q="$T/dv-q.py"; dforge=""; python3() { case "${2:-}" in judge) echo landed;; main) echo main;; curated) return 3;; *) command python3 "$@";; esac; }
      q_done() { :; }; host_fail() { echo "HOST_FAIL:$1"; qback=1; return 1; }; set_fail_class() { :; }
      after_merge; echo "rc=$?" ) > "$1" 2>&1
  }
  # 6. Clean worktree: zero ls-remote calls
  : > "$T/dv-trace"
  DV_TRACE="$T/dv-trace" run_after "$T/dv-out-clean"
  git -C "$T/dv-wt" reset -q --hard "$base_head"
  # 1. Held snapshot in after_merge: cleared even on colliding file, ignored kept, merged, and restored when disjoint
  printf 'ign\n' > "$T/dv-wt/ignored.log"; printf 'edit-f\n' > "$T/dv-wt/f.txt"; printf 'u1\n' > "$T/dv-wt/u.txt"
  read -r ref sha <<< "$(make_snap push)"; write_rec 999999 "$ref" "$sha"; printf '%s %s\n' "refs/wip/claude/recovery-$sha" "$sha" > "$T/dv-ref1"
  run_after "$T/dv-out-1"
  printf '%s:%s:%s' "$(cat "$T/dv-wt/ignored.log")" "$(git -C "$T/dv-wt" status --porcelain -uall)" "" > "$T/dv-state-1"
  git -C "$T/dv-wt" reset -q --hard "$base_head"
  printf 'g-edit\n' > "$T/dv-wt/g.txt"; printf 'u1\n' > "$T/dv-wt/u.txt"
  read -r ref sha <<< "$(make_snap push)"; write_rec 999999 "$ref" "$sha"
  run_after "$T/dv-out-1b"
  python3 - "$T/dv-wt" "$B" <<'PY'
import pathlib, sys
sys.path.insert(0, sys.argv[2])
import vendorcheckpoint as c
c.Checkpoints(pathlib.Path(sys.argv[1]), "codex", {"session": "next"}, lambda: None).restore()
PY
  printf '%s:%s' "$(cat "$T/dv-wt/u.txt")" "$(cat "$T/dv-wt/g.txt")" > "$T/dv-state-1b"
  git -C "$T/dv-wt" reset -q --hard "$base_head"; rm -f "$T/dv-wt/u.txt"
  # 2. One file modified after snapshot: nothing removed, refusal names file
  printf 'edit-f\n' > "$T/dv-wt/f.txt"; printf 'edit-g\n' > "$T/dv-wt/g.txt"
  read -r ref sha <<< "$(make_snap push)"; write_rec 999999 "$ref" "$sha"
  printf 'changed-after\n' > "$T/dv-wt/g.txt"
  run_after "$T/dv-out-2"
  cat "$T/dv-wt/g.txt" > "$T/dv-g-2"
  git -C "$T/dv-wt" checkout -- f.txt g.txt
  # 3. Local-only snapshot: nothing removed
  printf 'edit-f\n' > "$T/dv-wt/f.txt"
  git -C "$T/dv-orig.git" update-ref -d "$ref" 2>/dev/null || true
  read -r ref sha <<< "$(make_snap local)"; write_rec 999999 "$ref" "$sha"
  run_after "$T/dv-out-3"
  cat "$T/dv-wt/f.txt" > "$T/dv-f-3"
  # 4. Untracked file lacking from snapshot + live pid: nothing touched
  read -r ref sha <<< "$(make_snap push)"
  printf 'u-lacking\n' > "$T/dv-wt/extra.txt"
  run_after "$T/dv-out-4"
  cat "$T/dv-wt/extra.txt" > "$T/dv-extra-4"
  rm -f "$T/dv-wt/extra.txt"
  sleep 30 & sp=$!
  write_rec "$sp" "$ref" "$sha"
  : > "$T/dv-trace2"
  DV_TRACE="$T/dv-trace2" run_after "$T/dv-out-5a"
  cat "$T/dv-wt/f.txt" > "$T/dv-f-5a"
  kill "$sp" 2>/dev/null || true; wait "$sp" 2>/dev/null || true
  git -C "$T/dv-wt" checkout -- f.txt
  # 5. a start with no --after goes on over the same held edits, on its own base, as it always did
  git -C "$T/dv-wt" reset -q --hard "$base_head"
  printf 'edit-f\n' > "$T/dv-wt/f.txt"
  read -r ref sha <<< "$(make_snap push)"; write_rec 999999 "$ref" "$sha"
  ( repo="$T/dv-repo"; wt="$T/dv-wt"; branch="$br"; dforge=""; topic="dv"; self_host=laptop; fromq=""; start=1
    python3() { case "${2:-}" in main) echo main;; curated) return 3;; *) command python3 "$@";; esac; }
    here="$T/dv-h"; mkdir -p "$here/bin"
    printf '#!/bin/sh\necho on\n' > "$here/bin/dispatch"; chmod +x "$here/bin/dispatch"
    ln -sf "$B/vendorcheckpoint.py" "$here/bin/vendorcheckpoint.py"
    merge_run_left() { :; }; screen_live() { return 1; }; merge_conflict() { :; }
    base_merge; echo "rc=$?" ) > "$T/dv-bm-out" 2>&1
  cat "$T/dv-wt/f.txt" > "$T/dv-f-bm"
)
read -r dv_ref1 dv_sha1 < "$T/dv-ref1"
dv_br="claude/laptop/2026-12-30-dv"
has "$T/dv-out-clean" "== --after: merged origin/main into $dv_br" "dead-vendor clean after_merge succeeds"
check "$(wc -l < "$T/dv-trace" | tr -d ' ')" "0" "  with zero ls-remote network calls on a clean tree"
has "$T/dv-out-1" "== dead vendor work in $dv_br is held in $dv_ref1 (${dv_sha1:0:12})" "after_merge: cleared dead vendor dirt naming recovery ref"
check "$(git --git-dir="$T/dv-orig.git" rev-parse "$dv_ref1" 2>/dev/null)" "$dv_sha1" "  origin holds immutable recovery ref after after_merge"
has "$T/dv-out-1" "== --after: merged origin/main into $dv_br" "  and merged origin/main"
has "$T/dv-out-1" "rc=0" "  so the build starts"
check "$(cat "$T/dv-state-1")" "ign::" "  ignored file kept and worktree clean"
check "$(cat "$T/dv-state-1b")" "u1:g-edit" "  next run's Checkpoints.restore brings back snapshot work over merged main"
has "$T/dv-out-2" "HOST_FAIL:" "after_merge modified after snapshot: refuses"
has "$T/dv-out-2" "g.txt" "  refusal names file changed after snapshot"
has "$T/dv-out-2" "f.txt" "  and colliding overwritten file"
check "$(cat "$T/dv-g-2")" "changed-after" "  nothing removed"
has "$T/dv-out-3" "HOST_FAIL:" "after_merge local-only snapshot: refuses"
has "$T/dv-out-3" "f.txt" "  names unsaved file"
check "$(cat "$T/dv-f-3")" "edit-f" "  nothing removed"
has "$T/dv-out-4" "extra.txt" "after_merge extra untracked: refusal names it"
check "$(cat "$T/dv-extra-4")" "u-lacking" "  nothing removed"
check "$(cat "$T/dv-f-5a")" "edit-f" "after_merge live run: edits untouched"
check "$(wc -l < "$T/dv-trace2" | tr -d ' ')" "0" "  and no ls-remote call"
has "$T/dv-bm-out" "== base merge: uncommitted work in $T/dv-wt; the run starts on its own base" "base_merge over held edits: skips the merge"
check "$(cat "$T/dv-f-bm")" "edit-f" "  and leaves them in the tree"

# End-to-end dispatch: a clearing's recovery ref reaches each later Claude run's prompt, past a refused start, a run that
# ended badly, a real checkpoint push and a vendor run's fallback
(
  export HOME="$T/dve-home"; mkdir -p "$T/dve-home/Library/Logs/claude-weekly/run-seed-runs"
  mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.dve"
  mv "$(cfg_own wharf-runs/base-merge)" "$T/base-merge.dve" 2>/dev/null || true
  git init -q --bare "$T/dve-orig.git"
  git init -q -b main "$T/dve-repo"
  git -C "$T/dve-repo" config user.name t; git -C "$T/dve-repo" config user.email t@t
  printf 'ignored.log\n' > "$T/dve-repo/.gitignore"
  printf '# Test repo\n' > "$T/dve-repo/AGENTS.md"
  printf 'f0\n' > "$T/dve-repo/f.txt"
  git -C "$T/dve-repo" add .; git -C "$T/dve-repo" commit -qm init
  git -C "$T/dve-repo" remote add origin "$T/dve-orig.git"; git -C "$T/dve-repo" push -q origin main
  dbr="claude/laptop/2026-12-30-dve"
  dwt="$T/dve-repo/.claude/worktrees/dve"
  git -C "$T/dve-repo" worktree add -q -b "$dbr" "$dwt" origin/main
  mkdir -p "$dwt/docs/handoff" "$dwt/.claude"
  printf '# dve\nTask: dead vendor recovery prompt test\nTier: worker\n' > "$dwt/docs/handoff/2026-12-30-dve.md"
  printf '{"checkpoint": true}\n' > "$dwt/.claude/workflow.json"
  git -C "$dwt" add docs .claude; git -C "$dwt" commit -qm "Seed: dve"; git -C "$dwt" push -q origin "$dbr"
  DVE_HEAD=$(git -C "$dwt" rev-parse HEAD)
  git -C "$T/dve-repo" checkout -q main
  printf 'main1\n' > "$T/dve-repo/m1.txt"; git -C "$T/dve-repo" add m1.txt; git -C "$T/dve-repo" commit -qm "main m1"
  git -C "$T/dve-repo" push -q origin main; git -C "$T/dve-repo" checkout -q --detach
  dve_snap() {
    python3 - "$dwt" "$dbr" "$1" "$B" "$T/dve-home/Library/Logs/claude-weekly/run-seed-runs/$2" "$3" <<'PY'
import json, os, pathlib, sys
wt, br, head, b, rec_path, started = sys.argv[1:]
sys.path.insert(0, b)
import vendorcheckpoint as c
cp = c.Checkpoints(pathlib.Path(wt), "codex", {}, lambda: None, recorded=True)
tree = cp.tree(head)
body = f"wip\n\n{c.TAG}\nBranch-Key: {c.siderefs.branch_key(br)}\nSnapshot-Time: {started}\nReason: cap\n"
env = dict(os.environ, GIT_AUTHOR_NAME="Codex", GIT_AUTHOR_EMAIL="t@t",
           GIT_COMMITTER_NAME="Codex", GIT_COMMITTER_EMAIL="t@t")
sha = cp.command("commit-tree", "--no-gpg-sign", tree, "-p", head, data=body.encode(), env=env).decode().strip()
ref = cp.cp.wip_ref(br)
cp.command("push", "-qf", "origin", f"{sha}:{ref}")
rec = {"mode": "vendor", "branch": br, "repo": str(pathlib.Path(wt).parents[2]), "wt": wt,
       "pid": 999999, "session": "s-dve-" + started, "started": int(started), "agent": "codex",
       "snapshot": {"ref": ref, "sha": sha, "pushed": True}, "checkpoint_trust": c.code_trust(wt)}
pathlib.Path(rec_path).write_text(json.dumps(rec) + "\n")
print(ref, sha)
PY
  }
  cat > "$T/dve-claude" <<EOF
#!/bin/sh
printf '%s\n' "\$*" > "\$DVE_SEEN"
if [ "\${DVE_DO_CLAUDE_PUSH:-0}" = 1 ]; then
  printf 'claude-work\n' > cl-work.txt
  git add cl-work.txt
  git commit -qm "claude work"
  gd=\$(git rev-parse --absolute-git-dir)/claude
  rm -f "\$gd/wip-pushed"
  python3 "$B/../../wharf/hooks/checkpoint.py" push "\$PWD" --spaced >/dev/null 2>&1 || exit 9
fi
printf 'done\n'
exit "\${DVE_EXIT:-0}"
EOF
  chmod +x "$T/dve-claude"
  # 1. a start the run cap refuses tells no one; each Claude run after it is told, whatever the last one's exit
  printf 'keep-e1\n' > "$dwt/ignored.log"; printf 'edit-e1\n' > "$dwt/f.txt"
  read -r ref1 sha1 <<< "$(dve_snap "$DVE_HEAD" dve1.json 100)"
  echo "refs/wip/claude/recovery-$sha1" > "$T/dve-r1"; echo "$sha1" > "$T/dve-s1"
  python3 "$B/vendorcheckpoint.py" dead-dirt "$dwt" > "$T/dve-clear1" 2>&1
  gd_dve="$(git -C "$dwt" rev-parse --absolute-git-dir)/claude"
  DISPATCH_MAX_RUNS=0 DISPATCH_CLAUDE="$T/dve-claude" DISPATCH_LOG="$T/dve-e1a.log" \
    DISPATCH_LABEL=org.example.claude.dispatch.dve.dve \
    "$B/dispatch" "$dbr" --repo "$T/dve-repo" --headless > "$T/dve-e1a.out" 2>&1; echo "rc=$?" > "$T/dve-e1a.rc"
  cat "$gd_dve/dead-vendor-recovery" > "$T/dve-e1a.note"
  # an answer reaches the branch between the starts
  git -C "$T/dve-repo" checkout -q -b dve-ans "$DVE_HEAD"
  git -C "$T/dve-repo" commit -q --allow-empty -m "Docs: an answer"
  git -C "$T/dve-repo" push -q origin "dve-ans:refs/heads/$dbr"
  git -C "$T/dve-repo" checkout -q --detach; git -C "$T/dve-repo" branch -q -D dve-ans
  DVE_SEEN="$T/dve-e1x.prompt" DVE_EXIT=1 DISPATCH_CLAUDE="$T/dve-claude" DISPATCH_LOG="$T/dve-e1x.log" \
    DISPATCH_LABEL=org.example.claude.dispatch.dve.dve \
    "$B/dispatch" "$dbr" --repo "$T/dve-repo" --headless > "$T/dve-e1x.out" 2>&1
  cat "$gd_dve/dead-vendor-recovery" > "$T/dve-e1x.note"
  DVE_SEEN="$T/dve-e1b.prompt" DVE_DO_CLAUDE_PUSH=1 CLAUDE_HOOK_NO_GITHUB=1 \
    DISPATCH_CLAUDE="$T/dve-claude" DISPATCH_LOG="$T/dve-e1b.log" \
    DISPATCH_LABEL=org.example.claude.dispatch.dve.dve \
    "$B/dispatch" "$dbr" --repo "$T/dve-repo" --headless > "$T/dve-e1b.out" 2>&1; echo "rc=$?" > "$T/dve-e1b.rc"
  git -C "$dwt" rev-parse HEAD > "$T/dve-clhead"
  git --git-dir="$T/dve-orig.git" rev-parse "$ref1" > "$T/dve-orig-wip" 2>/dev/null || true
  git --git-dir="$T/dve-orig.git" rev-parse "refs/wip/claude/recovery-$sha1" > "$T/dve-orig-rec1" 2>/dev/null || true
  # 2. a vendor run (--harness codex) that falls back to Claude
  git -C "$dwt" push -q origin "$dbr"
  e2_base=$(git -C "$dwt" rev-parse HEAD)
  printf 'edit-e2\n' > "$dwt/f.txt"
  read -r ref2 sha2 <<< "$(dve_snap "$e2_base" dve2.json 200)"
  echo "refs/wip/claude/recovery-$sha2" > "$T/dve-r2"
  python3 "$B/vendorcheckpoint.py" dead-dirt "$dwt" > "$T/dve-clear2" 2>&1
  printf 'claude\n' > "$(cfg_own wharf-runs/draw-override)"
  printf '{"repos": {}, "scopes": {"open": {"repos": ["*"]}}}\n' > "$T/dve-open.json"
  CLAUDE_REPOS_JSON="$T/dve-open.json" DVE_SEEN="$T/dve-e2.prompt" DVE_DO_CLAUDE_PUSH=0 \
    DISPATCH_CLAUDE="$T/dve-claude" DISPATCH_LOG="$T/dve-e2.log" \
    DISPATCH_LABEL=org.example.claude.dispatch.dve.dve \
    "$B/dispatch" "$dbr" --repo "$T/dve-repo" --harness codex --headless > "$T/dve-e2.out" 2>&1; echo "rc=$?" > "$T/dve-e2.rc"
  rm -f "$(cfg_own wharf-runs/draw-override)"
  mv "$T/queue-repo.dve" "$(cfg_own wharf-runs/queue-repo)"
  [ ! -f "$T/base-merge.dve" ] || mv "$T/base-merge.dve" "$(cfg_own wharf-runs/base-merge)"
)
dve_r1=$(cat "$T/dve-r1"); dve_s1=$(cat "$T/dve-s1"); dve_r2=$(cat "$T/dve-r2")
has "$T/dve-clear1" "is held in $dve_r1" "the dead vendor run's edits are cleared"
check "$(cat "$T/dve-e1a.rc")" "rc=1" "  a start the run cap refuses"
has "$T/dve-e1a.note" "\"$dve_s1\": false" "  tells no run of them"
has "$T/dve-e1x.prompt" "\`git show $dve_r1\`" "a Claude run is told where they are, past a commit that reached the branch meanwhile"
has "$T/dve-e1x.note" "\"$dve_s1\": true" "  and the note says so"
check "$(cat "$T/dve-e1b.rc")" "rc=0" "the next Claude run starts, the last one having ended badly"
has "$T/dve-e1b.prompt" "\`git show $dve_r1\`: take what is still missing, and ignore what the branch already has" "  told the same"
check "$(cat "$T/dve-orig-wip")" "$(cat "$T/dve-clhead")" "  its checkpoint push replaces refs/wip/<branch>"
check "$(cat "$T/dve-orig-rec1")" "$dve_s1" "  while origin still holds the recovery ref"
check "$(cat "$T/dve-e2.rc")" "rc=0" "a vendor run that falls back to Claude after a second clearing"
has "$T/dve-e2.log" "fallback to Opus before any vendor turn" "  (it did fall back)"
has "$T/dve-e2.prompt" "\`git show $dve_r1\`" "  tells it of the first"
has "$T/dve-e2.prompt" "\`git show $dve_r2\`" "  and of the second"

# 7. R11 grep: list the known main mergers across modules/; one more fails it
cat > "$T/check_mergers.py" <<'PY'
import pathlib, re, sys

root = pathlib.Path(sys.argv[1])
# Every git merge of a ref (fix round 1's review: `merge --no-edit` alone let other spellings pass): a shell call with
# any global or merge flags before origin/..., a $variable, a %s or a sha, and a Python call whose git argv holds
# "merge"; read-only, abort, ff-only and check-attr forms are no merger
REF = r'(?:origin/\S+|"?\$\{?\w+|%s|[0-9a-f]{7,40}\b)'
sh_call = re.compile(r'\bgit\b(?:\s+(?:-[cC]\s+\S+|--?[A-Za-z][\w-]*(?:=\S+)?))*\s+merge'
                     r'(?:\s+(?:-m\s+(?:"[^"]*"|\'[^\']*\'|\S+)|--?[A-Za-z][\w-]*(?:=\S+)?))*\s+' + REF)
py_call = re.compile(r'\bgit\w*\([^)]*["\']merge["\']\s*,|["\']git["\'][^]]*["\']merge["\']\s*,'
                     r'|["\']merge["\']\s*,\s*["\']-(?:-no-|m)')   # the last: an argv broken over lines
# The known main mergers, by file and enclosing function (docs/ships-default-2026-12-05.md R11 counted five; main's
# fire-merge-main added base_merge, 2026-12-10). The build prompt's is a line of the loop's template, prose by its name
# alone (attended-review-split S10)
TEMPLATE = "modules/wharf-runs/lib/review-loop.md"
known = {
    ("modules/wharf-runs/bin/dispatch", "after_merge"),
    ("modules/wharf-runs/bin/dispatch", "base_merge"),
    (TEMPLATE, ""),                                              # the build prompt's merge before prepare
    ("modules/wharf-runs/bin/check_ci.py", "merge_origin_main"),
    ("modules/wharf-runs/bin/run-vendor", "merge_main"),         # its start and check merges
    ("modules/wharf-runs/bin/run-vendor", "merge_run"),          # a builder turn's open merge
    ("modules/wharf-runs/lib/mergeprompt.py", "merge_prompt"),   # the same merge, a Claude merge run's prompt
    ("modules/wharf-runs/bin/run-vendor", "remedy_merge"),       # park-prevention S3: a merge remedy's launcher merge
    ("modules/wharf-runs/bin/run-vendor", "sandbox_prompt"),     # park-prevention S3: a sandbox remedy's snapshot merge
    ("modules/wharf-runs/bin/remedy.py", "_open_merge"),         # remedy-wall S2: a remedy's merge in its private candidate
}
if not (root / "modules/wharf-runs/bin/remedy.py").is_file():   # the public twin's tree, which does not hold it
    known = {k for k in known if k[0] != "modules/wharf-runs/bin/remedy.py"}
# The sites whose merge is left open, or settled by a commit that writes its own message; every other known one commits,
# so it carries -m: git's own subject names the branch merged into, and so its host (node-identity-redo S4, R7)
left_open = {
    ("modules/wharf-runs/bin/run-vendor", "merge_run"),
    ("modules/wharf-runs/lib/mergeprompt.py", "merge_prompt"),
    ("modules/wharf-runs/bin/run-vendor", "sandbox_prompt"),
    ("modules/wharf-runs/bin/remedy.py", "_open_merge"),
}
GIVEN = re.compile(r'\s-m\s|["\']-m["\']')


def given(ln):
    """Every merge call on line LN gives its own message: read from each call's verb to its end (a Python call's first
    `)`), never from the line's other words (the template's sentence holds more than its merge)."""
    calls = [m.group(0) for m in sh_call.finditer(ln)] or [ln[m.start():].split(")", 1)[0] for m in re.finditer(r'["\']merge["\']', ln)]
    return all(GIVEN.search(re.split(r'\bmerge\b', c, maxsplit=1)[1]) for c in calls)


SH_FN = re.compile(r'(\w+)\(\) *\{')
PY_FN = re.compile(r'(\s*)def (\w+)\(')


def enclosing(lines, i):
    """The function line I sits in: a shell one up to its closing brace at column 0, else the nearest Python def above
    it at a smaller indent than every line between (a nested function that ended is no home); '' outside both."""
    ind = len(lines[i]) - len(lines[i].lstrip())
    for j in range(i, -1, -1):
        m = PY_FN.match(lines[j])
        if m and len(m.group(1)) < ind:
            return m.group(2)
        if j < i and lines[j].startswith("}"):
            return ""
        m = SH_FN.match(lines[j])
        if m and (j == i or not lines[j].rstrip().endswith("}")):
            return m.group(1)
        if lines[j].strip():
            ind = min(ind, len(lines[j]) - len(lines[j].lstrip()))
    return ""


found = set()
extra = []
bare = []
for p in sorted((root / "modules").rglob("*")):
    if not p.is_file() or "__pycache__" in p.parts or "tests" in p.parts:
        continue
    rel = p.relative_to(root).as_posix()
    if (p.suffix in (".md", ".svg", ".png", ".json") and rel != TEMPLATE) or ".pyc" in p.name:
        continue
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    for i, ln in enumerate(lines, 1):
        if ln.lstrip().startswith("#"):
            continue
        if re.search(r'--(?:ff-only|abort|continue|quit)\b|check-attr', ln):
            continue
        if sh_call.search(ln) or py_call.search(ln):
            site = (rel, enclosing(lines, i - 1))
            if site in known:
                found.add(site)
                if site not in left_open and not given(ln):
                    bare.append(f"{rel}:{i}: {ln.strip()[:100]}")
            else:
                extra.append(f"{rel}:{i}: {ln.strip()[:100]}")

if extra:
    print("EXTRA: " + "; ".join(extra))
    sys.exit(1)
missing = sorted(known - found)
if missing:
    print("MISSING: " + ", ".join(f"{r}:{k}" for r, k in missing))
    sys.exit(1)
if bare:
    print("NO -m: " + "; ".join(bare))
    sys.exit(1)
print(f"OK:{len(found)}")
PY
REPO_ROOT="$(cd "$B/../../.." && pwd)"
mergers=9
[ ! -f "$B/remedy.py" ] || mergers=10   # not published
known_bins() {
  cp "$B/dispatch" "$B/check_ci.py" "$B/run-vendor" "$T/fake-mod/modules/wharf-runs/bin/"
  [ ! -f "$B/remedy.py" ] || cp "$B/remedy.py" "$T/fake-mod/modules/wharf-runs/bin/"
}
check "$(python3 "$T/check_mergers.py" "$REPO_ROOT")" "OK:$mergers" "R11 grep: lists exactly the known main mergers' sites across modules/"
mkdir -p "$T/fake-mod/modules/wharf-runs/bin" "$T/fake-mod/modules/other/bin"
known_bins
mkdir -p "$T/fake-mod/modules/wharf-runs/lib"
cp "$B/../lib/mergeprompt.py" "$B/../lib/review-loop.md" "$T/fake-mod/modules/wharf-runs/lib/"
check "$(python3 "$T/check_mergers.py" "$T/fake-mod")" "OK:$mergers" "  the isolated known sites include the public prompt helper"
printf '#!/bin/sh\ngit merge --no-edit origin/main\ngit -C "$wt" merge -m x origin/main\ngit -c a=b merge --no-ff "$tip"\n' > "$T/fake-mod/modules/other/bin/sixth"
printf 'subprocess.run(["git", "merge", "--no-ff", "origin/main"])\nv.git(wt, "merge", tip)\ngit("check-attr", "merge", "--", rel)\n' > "$T/fake-mod/modules/other/bin/sixth.py"
python3 "$T/check_mergers.py" "$T/fake-mod" > "$T/m6.out"; check "$?" "1" "  another main merger fails the grep check"
has "$T/m6.out" "modules/other/bin/sixth" "  naming the sixth merger"
for n in sixth:2 sixth:3 sixth:4 sixth.py:1 sixth.py:2; do has "$T/m6.out" "modules/other/bin/$n:" "  in any spelling ($n)"; done
hasnt "$T/m6.out" "sixth.py:3:" "  a check-attr read is no merger"
rm -rf "$T/fake-mod/modules/other"   # one more merge in a known file, outside the known functions
printf 'third_road() {\n  git -C "$wt" merge --no-edit "$merging"\n}\n' >> "$T/fake-mod/modules/wharf-runs/bin/dispatch"
python3 "$T/check_mergers.py" "$T/fake-mod" > "$T/m6.out"; check "$?" "1" "  a new merge in dispatch itself, in a function not known: fails too"
# node-identity-redo S4: each of the six committing sites without its -m fails, named by its file
for site in "bin/dispatch|dispatch --after)|" "bin/dispatch|the run starts on current main|" "lib/review-loop.md|before the build is prepared|" \
    "bin/check_ci.py|the check runs on current main|" "bin/run-vendor|REMEDY_MERGE|" "bin/run-vendor|the vendor build runs|"; do
  f=${site%%|*}; w=${site#*|}; w=${w%|}
  known_bins
  cp "$B/../lib/review-loop.md" "$T/fake-mod/modules/wharf-runs/lib/"
  python3 - "$T/fake-mod/modules/wharf-runs/$f" "$w" <<'PY'
import re, sys
p, w = sys.argv[1:]
lines = open(p, encoding="utf-8").read().split("\n")
hit = [i for i, ln in enumerate(lines) if w in ln and "merge" in ln and "-m" in ln]
assert len(hit) == 1, (w, hit)
i = hit[0]   # the flag and its message both go, as a call that never gave one reads
given = r"""-m "[^"]*" |-m '[^']*' |"-m", (?:"[^"]*"|[A-Z_]+)(?: % [^,]+)?, """
lines[i], n = re.subn(given, lambda m: "" if w.rstrip('"') in m.group(0) else m.group(0), lines[i])
assert n, w
open(p, "w", encoding="utf-8").write("\n".join(lines))
PY
  python3 "$T/check_mergers.py" "$T/fake-mod" > "$T/m6.out"; check "$?" "1" "  a committing merge without -m fails ($f: $w)"
  has "$T/m6.out" "NO -m: modules/wharf-runs/$f:" "  and is named"
done
known_bins
cp "$B/../lib/review-loop.md" "$T/fake-mod/modules/wharf-runs/lib/"
python3 - "$T/fake-mod/modules/wharf-runs/bin/check_ci.py" <<'PY'
import re, sys
s = open(sys.argv[1], encoding="utf-8").read()
s, n = re.subn(r'"-m", "[^"]*", "origin/main"\)', '"origin/main"); self.git("commit", "--amend", "-m", "x")', s)
assert n == 1, n
open(sys.argv[1], "w", encoding="utf-8").write(s)
PY
python3 "$T/check_mergers.py" "$T/fake-mod" > "$T/m6.out"; check "$?" "1" "  a later call's -m on the merge's own line does not stand for it"

echo
python3 "$(dirname "$0")/test_landed_scans.py" "$QB" "$T" > "$T/scans.out" 2>&1
check "$?" "0" "75-entry sweeps share origin reads and tip-keyed content scans"
cat "$T/scans.out"
python3 "$(dirname "$0")/test_landed_tips.py" > "$T/tips.out" 2>&1
check "$?" "0" "a predecessor's recorded tip this clone never fetched is asked of origin by its sha: tests/test_landed_tips.py"
cat "$T/tips.out"
[ "$fails" = 0 ] && echo "test_after: all passed" || { echo "test_after: $fails failed"; exit 1; }
