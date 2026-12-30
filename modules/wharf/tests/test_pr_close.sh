#!/usr/bin/env bash
# Tests for `pr close <N> --reason TEXT [--superseded-by M] [--dry-run]` and the close of what a verified
# landing supersedes (pr-rerun-close S5, S6): the proofs P1 and P2, each guard, a head that moves meanwhile,
# the exit codes (0 closed, 2 not now, 3 refused), and no branch or worktree ever deleted.
# Synthetic bare origin, faked GitHub API. No network.
#   bash modules/wharf/tests/test_pr_close.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"
[ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2
. "$_SL"
unset CLAUDE_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS REGATTA_UNATTENDED CLAUDE_CODE_SESSION_ID
B="$(cd "$(dirname "$0")/.." && pwd)"
PR="$B/libexec/pr"
T=$(mktemp -d) && [ -n "$T" ] && [ -d "$T" ] || exit 2
T=$(cd "$T" && pwd -P) || exit 2
trap 'rm -rf "$T"' EXIT
export T REGATTA_CONFIG="$T/regatta-config"; unset REGATTA_HOME REGATTA_LEGACY
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

cat > "$T/run.py" <<'PY'
import importlib.machinery, importlib.util, json, os, re, subprocess, sys
loader = importlib.machinery.SourceFileLoader("prmod", sys.argv[1])
spec = importlib.util.spec_from_loader("prmod", loader)
pr = importlib.util.module_from_spec(spec)
loader.exec_module(pr)

STATE = os.path.join(os.environ["T"], "state.json")
state = json.load(open(STATE))
cfg = state.get("env", {})
pr.common.token = lambda: cfg.get("token", "tok")
pr.common.repo_slug = lambda url: cfg.get("slug", "o/r")
pr.common.forge = lambda *a, **k: cfg.get("forge", "github")
pr.common.find_pr = lambda *a, **k: state["pulls"].get(str(cfg.get("find")))
reads = {}
if cfg.get("stall"):   # one git verb never answers
    real = subprocess.run
    def run(cmd, *a, **k):
        if cfg["stall"] in cmd and not (cfg.get("once") and reads.get("stalled")):
            reads["stalled"] = 1
            raise subprocess.TimeoutExpired(cmd="git", timeout=1)
        return real(cmd, *a, **k)
    subprocess.run = run

def api(method, path, body=None, tok=None, timeout=15):
    if cfg.get("cut") and reads.get("cut"):   # the line dropped at the close
        return 0, None
    reads["cut"] = method == "PATCH"
    for err in state.get("errors", []):
        if err["method"] == method and re.search(err["match"], path):
            if err.get("applied"):   # GitHub took the write and its answer was lost
                state["pulls"][path.split("/")[-1]].update(body)
            return err["code"], None
    m = re.fullmatch(r"/repos/o/r/pulls/(\d+)", path)
    if m and m.group(1) in state["pulls"]:
        n = m.group(1)
        p = state["pulls"][n]
        if method == "GET":
            reads[n] = reads.get(n, 0) + 1
            if reads[n] > 1:
                p = dict(p, **state.get("later", {}).get(n, {}))
            return 200, p
        p.update(body)
        json.dump(state, open(STATE, "w"))
        print("PATCH", n, json.dumps(body))
        return 200, p
    m = re.fullmatch(r"/repos/o/r/pulls/(\d+)/commits\?per_page=100&page=(\d+)", path)
    if m and method == "GET":
        rows = [{"commit": {"message": t}} for t in state.get("commits", {}).get(m.group(1), [])][:250]
        at = (int(m.group(2)) - 1) * 100
        return 200, rows[at:at + 100]
    m = re.fullmatch(r"/repos/o/r/issues/(\d+)/comments(?:\?per_page=100&page=(\d+))?", path)
    if m and method == "GET":
        if state.get("on_list"):   # a push that lands while the comments are listed
            state["later"] = state["on_list"]
        if state.get("push"):   # one GitHub's API does not name yet
            subprocess.run(["git", "-C", *state["push"]], check=True)
        return 200, [{"body": t} for t in state.get("comments", {}).get(m.group(1), [])][(int(m.group(2)) - 1) * 100:][:100]
    if m and method == "POST":
        state.setdefault("comments", {}).setdefault(m.group(1), []).append(body["body"])
        json.dump(state, open(STATE, "w"))
        print("COMMENT", m.group(1), json.dumps(body["body"]))
        return 201, {"id": 1}
    if method != "GET":
        print("UNHANDLED", method, path)
    return 404, None

pr.common.api = api
sys.argv = ["pr"] + sys.argv[2:]
try:
    pr.main()
    print("EXIT 0")
except SystemExit as e:
    if e.code not in (None, 0) and not isinstance(e.code, int):
        print(e.code)
    print("EXIT", e.code if isinstance(e.code, int) else (0 if e.code is None else 1))
PY
prrun() { out=$1; shift; (cd "$R" && python3 "$T/run.py" "$PR" "$@") > "$out" 2>&1; }
# st <python statement over `s`>...: the fake GitHub's state
st() { python3 - "$T/state.json" "$@" <<'PY'
import json, os, sys
s = json.load(open(sys.argv[1])) if os.path.exists(sys.argv[1]) else {"pulls": {}}
def pull(n, ref, sha, state="open", repo="o/r", base="main", **k):
    s["pulls"][str(n)] = dict({"number": n, "title": "t%s" % n, "state": state, "merged_at": None,
        "head": {"ref": ref, "sha": sha, "repo": {"full_name": repo}}, "base": {"ref": base}}, **k)
for line in sys.argv[2:]:
    exec(line)
json.dump(s, open(sys.argv[1], "w"))
PY
}
fresh() {
  O="$T/$1.git"; R="$T/$1"; W="$T/$1-other"
  git init -q --bare -b main "$O"; git clone -q "$O" "$R" 2>/dev/null
  printf 'one\n' > "$R/code.py"; git -C "$R" add -A; git -C "$R" commit -qm base; git -C "$R" push -q origin main
  git clone -q "$O" "$W" 2>/dev/null
  rm -f "$T/state.json"; st "pass"
}
tip() { git -C "$O" rev-parse "$1"; }
# work <branch> <file>: a branch off origin/main with one commit, pushed, kept here as a local branch
work() { git -C "$R" fetch -q origin; git -C "$R" checkout -q -b "$1" origin/main; printf '%s\n' "$2" > "$R/$2"
  git -C "$R" add -A; git -C "$R" commit -qm "$1"; git -C "$R" push -q origin "$1"; git -C "$R" checkout -q --detach origin/main; }
# land <file>: main gets the same file in a commit of its own
land() { git -C "$W" checkout -q main; git -C "$W" pull -q; printf '%s\n' "$1" > "$W/$1"; git -C "$W" add -A
  git -C "$W" commit -qm "land $1"; git -C "$W" push -q origin main; }
# took <branch> <M> <branch taken>: M's branch is built on the taken head with work of its own; GitHub keeps its head
took() { git -C "$R" fetch -q origin; git -C "$R" checkout -q -B "$1" "origin/$3"; printf '%s\n' "$2" > "$R/m$2.py"
  git -C "$R" add -A; git -C "$R" commit -qm "$1"; git -C "$R" push -qf origin "$1"
  git -C "$O" update-ref "refs/pull/$2/head" "$(tip "$1")"; git -C "$R" checkout -q --detach origin/main; }
# closed <out> <n> <what>; stays <out> <exit> <why> <what>: the pull request is still open and nothing was written
closed() { has "$1" "EXIT 0" "$3: exit 0"; has "$1" "PATCH $2 {\"state\": \"closed\"}" "$3: closed"; }
stays() { has "$1" "EXIT $2" "$4: exit $2"; has "$1" "$3" "$4: says why"; lacks "$1" "PATCH" "$4: not closed"; lacks "$1" "COMMENT" "$4: no comment"; }

echo "== P1: the work is on the base"
fresh p1
work claude/t/anc a.py; A=$(tip claude/t/anc)
git -C "$W" fetch -q origin; git -C "$W" merge -q --ff-only origin/claude/t/anc; git -C "$W" push -q origin main
st "pull(10, 'claude/t/anc', '$A')"
prrun "$T/dry.out" close 10 --reason "Landed by hand" --dry-run
stays "$T/dry.out" 0 "would close (its head is on main); claude/t/anc stays" "--dry-run"
prrun "$T/anc.out" close '#10' --reason='Landed by hand,
in two lines: $x=1'
closed "$T/anc.out" 10 "ancestor of the base"
has "$T/anc.out" 'COMMENT 10 "Landed by hand,\nin two lines: $x=1"' "the reason is the comment, as it was given"
has "$T/anc.out" "[r#10 (t10)](https://github.com/o/r/pull/10) — closed (its head is on main)" "the line links the pull request"
check "$(tip claude/t/anc)" "$A" "the branch on origin stays"
check "$(git -C "$R" rev-parse claude/t/anc)" "$A" "the local branch stays"
prrun "$T/again.out" close 10 --reason again
stays "$T/again.out" 3 "it is not open (closed)" "a closed pull request"

work claude/t/same b.py; land b.py; land later.py
st "pull(11, 'claude/t/same', '$(tip claude/t/same)')"
prrun "$T/same.out" close 11 --reason r
closed "$T/same.out" 11 "every changed file identical (branches.prove)"
work claude/t/none c.py; git -C "$R" checkout -q claude/t/none; git -C "$R" revert --no-edit HEAD > /dev/null
git -C "$R" push -q origin claude/t/none; git -C "$R" checkout -q --detach origin/main
st "pull(12, 'claude/t/none', '$(tip claude/t/none)')"
prrun "$T/none.out" close 12 --reason r
closed "$T/none.out" 12 "zero net diff"
# a history of its own, with main's tree
U=$(git -C "$R" commit-tree -m own "origin/main^{tree}"); git -C "$R" push -q origin "$U:refs/heads/claude/t/own"
st "pull(13, 'claude/t/own', '$U')"
prrun "$T/own.out" close 13 --reason r
closed "$T/own.out" 13 "the base's own tree"
# a stacked one that puts its base's change back, once each side took in main's next commit: two merge bases, and
# against the newer one the head changes nothing
git -C "$R" checkout -q -B claude/t/low origin/main; printf 'two\n' > "$R/code.py"; git -C "$R" commit -qam low
git -C "$R" checkout -q -B claude/t/top; printf 'one\n' > "$R/code.py"; git -C "$R" commit -qam back
GIT_COMMITTER_DATE="$(($(date +%s) + 60)) +0000" land next.py; git -C "$R" fetch -q origin
for b in low top; do git -C "$R" checkout -q "claude/t/$b"; git -C "$R" merge -q --no-edit origin/main; git -C "$R" push -q origin "claude/t/$b"; done
git -C "$R" checkout -q --detach origin/main
check "$(git -C "$R" merge-base --all claude/t/low claude/t/top | grep -c .)" "2" "the head and its base have two merge bases"
st "pull(15, 'claude/t/top', '$(tip claude/t/top)', base='claude/t/low')"
prrun "$T/two.out" close 15 --reason r
stays "$T/two.out" 3 "its work is not on claude/t/low" "a change undone, seen against one merge base alone"
# a name git reads as a pattern, or that text mode rewrites, is not "identical" for being found on neither side
for name in ':a.md' $'c\rd'; do
  git -C "$R" checkout -q -B claude/t/odd origin/main; printf 'x\n' > "$R/$name"; git -C "$R" add -A
  git -C "$R" commit -qm odd; git -C "$R" push -qf origin claude/t/odd; git -C "$R" checkout -q --detach origin/main
  st "pull(14, 'claude/t/odd', '$(tip claude/t/odd)')"
  prrun "$T/odd.out" close 14 --reason r
  stays "$T/odd.out" 3 "its work is not on main" "an oddly named file main lacks"
done
# and one with a decomposed accent, which Apple's git composes in an argument (so the tree is written by hand)
N=$( { git -C "$R" ls-tree -z origin/main; printf '100644 blob %s\te\314\201.md\0' "$(git -C "$R" rev-parse origin/main:code.py)"; } | git -C "$R" mktree -z)
N=$(git -C "$R" commit-tree -m nfd -p origin/main "$N"); git -C "$R" push -q origin "$N:refs/heads/claude/t/nfd"
st "pull(16, 'claude/t/nfd', '$N')"
prrun "$T/nfd.out" close 16 --reason r; stays "$T/nfd.out" 3 "its work is not on main" "a file named with a decomposed accent, which main lacks"
# the branch's merge would change main at that name (merge_adds; None where this git has no merge-tree -X)
check "$(cd "$(dirname "$PR")/../hooks" && python3 -c 'import sys, branches; r = branches.merge_adds(sys.argv[1], sys.argv[2], "origin/main"); print("ok" if r in (None, ["c\rd"]) else r)' \
  "$R" "$(tip claude/t/odd)")" "ok" "merge_adds names a file whose name holds a carriage return"
# and at a submodule its .gitmodules hides from git's diffs
git -C "$R" checkout -q -B claude/t/sub origin/main; printf '[submodule "m"]\n\tpath = m\n\turl = ./m\n\tignore = all\n' > "$R/.gitmodules"
git -C "$R" add .gitmodules; git -C "$R" update-index --add --cacheinfo "160000,$A,m"; git -C "$R" commit -qm sub
check "$(cd "$(dirname "$PR")/../hooks" && python3 -c 'import sys, branches; r = branches.merge_adds(sys.argv[1], "claude/t/sub", "origin/main"); print("ok" if r in (None, [".gitmodules", "m"]) else r)' \
  "$R")" "ok" "merge_adds names a submodule set to ignore = all"
git -C "$R" checkout -q --detach origin/main

echo "== refusals"
work claude/t/new n.py; N=$(tip claude/t/new)
st "pull(20, 'claude/t/new', '$N')"
prrun "$T/new.out" close 20 --reason "superseded by #30"
stays "$T/new.out" 3 "its work is not on main; a merged pull request that took it is named with --superseded-by M" "not obsolete"
st "pull(21, 'claude/t/anc', '$A', repo='x/r')" "pull(22, 'feature', '$A')"
prrun "$T/fork.out" close 21 --reason r; stays "$T/fork.out" 3 "was renamed since origin was set" "a fork's"
st "pull(23, 'claude/t/anc', '$A', repo='O/R')"
prrun "$T/case.out" close 23 --reason r --dry-run; stays "$T/case.out" 0 "would close" "GitHub's name in another letter case is no fork"
prrun "$T/feat.out" close 22 --reason r; stays "$T/feat.out" 3 "not a claude/* branch" "a branch that is not claude/*"
prrun "$T/404.out" close 99 --reason r; stays "$T/404.out" 3 "no such pull request" "an unknown number"
prrun "$T/noreason.out" close 20; stays "$T/noreason.out" 2 "--reason needs text" "no reason"
prrun "$T/blank.out" close 20 --reason " "; stays "$T/blank.out" 2 "--reason needs text" "a blank reason"
prrun "$T/usage.out" close --reason r; stays "$T/usage.out" 2 "usage: pr close" "no number"
prrun "$T/flag.out" close 20 --reason r --force; stays "$T/flag.out" 2 "unknown option --force" "an unknown option"
prrun "$T/eat.out" close 20 --reason --dry-run
stays "$T/eat.out" 2 "--reason needs a value, and the next word is --dry-run" "a reason left out before --dry-run"
prrun "$T/eat2.out" close 20 --reason --superseded-by=30
stays "$T/eat2.out" 2 "--reason needs a value" "a reason left out before --superseded-by"
prrun "$T/by0.out" close 20 --reason r --superseded-by x; stays "$T/by0.out" 2 "--superseded-by needs" "a --superseded-by that is no number"

echo "== P2: a merged landing took the head whole and says so"
took claude/t/big 30 claude/t/new; M=$(tip claude/t/big)
# as after a merge: its branch is gone, here and on origin, and only refs/pull/30/head holds the head
git -C "$O" update-ref -d refs/heads/claude/t/big; git -C "$R" branch -qD claude/t/big; git -C "$R" fetch -qp
merged() { st "pull(20, 'claude/t/new', '$N')" "s['commits'] = {'30': $2}" \
  "pull(30, 'claude/t/big', '$M', state='closed', merged_at='2026-01-01T00:00:00Z', $1)"; }
for said in 'Supersedes #20' 'body\r\n\r\nReplaces: #20.\r\nmore' '  closes #20  '; do
  merged "body='$said'" "[]"
  prrun "$T/p2.out" close 20 --reason r --superseded-by 30
  closed "$T/p2.out" 20 "said in the body [$said]"
  has "$T/p2.out" "superseded by merged [r#30 (t30)](https://github.com/o/r/pull/30), which took its head" "  and names the proof"
done
merged "body=None" "['x'] * 100 + ['subject\r\n\r\nSupersedes #20\r\n']"
prrun "$T/p2c.out" close 20 --reason r --superseded-by '#30'
closed "$T/p2c.out" 20 "said in a commit message on the second page, CRLF"
for said in 'This replaces #20 in part' 'Supersedes #20 and #21' 'Supersedes #200' '- Supersedes #20' 'Supersedes o/r#20'; do
  merged "body='$said'" "[]"
  prrun "$T/inl.out" close 20 --reason r --superseded-by 30
  stays "$T/inl.out" 3 "has no line \`Supersedes #20\`" "no statement of its own [$said]"
done
merged "body='Supersedes #20', base={'ref': 'other'}" "[]"
prrun "$T/base.out" close 20 --reason r --superseded-by 30; stays "$T/base.out" 3 "[r#30 (t30)](https://github.com/o/r/pull/30) did not merge into main" "merged elsewhere"
st "pull(31, 'claude/t/big', '$M', body='Supersedes #20')"
prrun "$T/unm.out" close 20 --reason r --superseded-by 31; stays "$T/unm.out" 3 "[r#31 (t31)](https://github.com/o/r/pull/31) is not another, merged" "a #M not merged"
prrun "$T/self.out" close 20 --reason r --superseded-by 20; stays "$T/self.out" 3 "[r#20 (pull request)](https://github.com/o/r/pull/20) is not another, merged" "a pull request naming itself"
# what #M's own head holds is not left behind: a checkout of it, or #N's local branch moved up to it
merged "body='Supersedes #20'" "[]"; git -C "$R" worktree add -q --detach "$T/wt-m" "$M"; printf 'draft\n' > "$T/wt-m/draft.txt"
prrun "$T/mdirt.out" close 20 --reason r --superseded-by 30
stays "$T/mdirt.out" 3 "holds 1 uncommitted path(s)" "a detached worktree at #M's head, with an untracked file"
rm "$T/wt-m/draft.txt"; prrun "$T/mhead.out" close 20 --reason r --superseded-by 30 --dry-run
stays "$T/mhead.out" 0 "would close (superseded by merged" "  and a clean one holds nothing"
git -C "$T/wt-m" commit -q --allow-empty -m past; prrun "$T/mpast.out" close 20 --reason r --superseded-by 30
stays "$T/mpast.out" 3 "off the branch, holds commits its head" "  but a commit past #M's head is refused"
work claude/t/same2 s2.py; took claude/t/mo 32 claude/t/same2; land s2.py
git -C "$T/wt-m" checkout -q --detach "$(tip claude/t/mo)"; git -C "$R" update-ref refs/heads/claude/t/new "$M"
prrun "$T/mloc.out" close 20 --reason r --superseded-by 30 --dry-run
stays "$T/mloc.out" 0 "would close (superseded by merged" "the local branch moved up to #M's head"
git -C "$R" update-ref refs/heads/claude/t/new "$N"
st "pull(24, 'claude/t/same2', '$(tip claude/t/same2)')" "pull(32, 'claude/t/mo', '$(tip claude/t/mo)', state='closed', merged_at='2026-01-01T00:00:00Z', body='Supersedes #24')"
prrun "$T/mp1.out" close 24 --reason r --superseded-by 32 --dry-run
stays "$T/mp1.out" 0 "would close (every changed file identical on main)" "the same where its files read the same on the base"
prrun "$T/mno.out" close 24 --reason r; stays "$T/mno.out" 3 "off the branch, holds commits its head" "  and with no #M named it is refused"
git -C "$T/wt-m" checkout -q --detach origin/main
prrun "$T/mbad.out" close 24 --reason r --superseded-by 30 --dry-run
stays "$T/mbad.out" 0 "would close (every changed file identical on main)" "a #M that does not name it takes nothing from the first proof"

merged "body='Supersedes #20'" "[]"
git -C "$W" fetch -q origin; git -C "$W" checkout -q -b claude/t/new origin/claude/t/new; printf 'more\n' > "$W/more.py"
git -C "$W" add -A; git -C "$W" commit -qm more; git -C "$W" push -q origin claude/t/new; git -C "$W" checkout -q main
st "pull(20, 'claude/t/new', '$(tip claude/t/new)')"
prrun "$T/post.out" close 20 --reason r --superseded-by 30
stays "$T/post.out" 3 "did not take its head" "a commit pushed after #M took it"

echo "== the worktree guards"
fresh wt
work claude/t/w w.py; land w.py; git -C "$R" worktree add -q "$T/wt-w" claude/t/w
P="$T/wt-w"; G=$(git -C "$P" rev-parse --absolute-git-dir); mkdir -p "$G/claude"
st "pull(40, 'claude/t/w', '$(tip claude/t/w)')"
lock() { python3 -c 'import json,sys,time; print(json.dumps({"session": sys.argv[1], "seen": time.time() - float(sys.argv[2])}))' "$1" "$2" > "$G/claude/owner.json"; }
mine() { local out=$1; shift; CLAUDE_CODE_SESSION_ID=mine prrun "$out" close 40 --reason r "$@"; }
lock other 5
mine "$T/lock.out"; stays "$T/lock.out" 3 "another session holds its worktree" "a live foreign lock"
python3 -c 'import json,time; print(json.dumps({"session": "mine", "seen": time.time(), "handover": time.time()}))' > "$G/claude/owner.json"
mine "$T/hand.out"; stays "$T/hand.out" 3 "another session holds its worktree" "a worktree the caller handed to another run"
python3 -c 'import json,time; print(json.dumps({"session": "other", "seen": time.time() - 90000, "handover": time.time() - 60}))' > "$G/claude/owner.json"
mine "$T/hand2.out"; stays "$T/hand2.out" 3 "another session holds its worktree" "one handed over just now by a session long idle"
printf '{"session": ' > "$G/claude/owner.json"
mine "$T/torn.out"; stays "$T/torn.out" 2 "the session lock in" "a lock that does not read"
lock mine 5; printf 'draft\n' > "$P/draft.txt"
mine "$T/dirt.out"; stays "$T/dirt.out" 3 "holds 1 uncommitted path(s)" "dirt, under the caller's own lock"
rm "$P/draft.txt"; printf 'ahead\n' > "$P/ahead.py"; git -C "$P" add -A; git -C "$P" commit -qm ahead
mine "$T/ahead.out"; stays "$T/ahead.out" 3 "holds commits its head" "a local commit never pushed"
git -C "$P" reset -q --hard "$(tip claude/t/w)"; git -C "$P" commit -q --amend -m diverged
mine "$T/div.out"; stays "$T/div.out" 3 "holds commits its head" "a local branch that diverged"
git -C "$P" reset -q --hard "$(tip claude/t/w)"
mkdir "$G/rebase-merge"; printf 'refs/heads/claude/t/w\n' > "$G/rebase-merge/head-name"
mine "$T/reb.out"; stays "$T/reb.out" 3 "stands half done" "a rebase under way"
rm -r "$G/rebase-merge"
lock other 5; git -C "$P" bisect start -q > /dev/null 2>&1; git -C "$P" checkout -q --detach
check "$(cat "$G/BISECT_START")" "claude/t/w" "the bisect started from the branch"
mine "$T/bis.out"; stays "$T/bis.out" 3 "another session holds its worktree" "a live foreign lock in a bisect of the branch"
git -C "$P" bisect reset > /dev/null 2>&1; git -C "$P" checkout -q claude/t/w; lock mine 5
check "$([ -e "$G/BISECT_START" ] || echo gone)" "gone" "the bisect is over for the cases below"
st "s['env'] = {'stall': 'worktree'}"
mine "$T/list.out"; stays "$T/list.out" 2 "git worktree list did not read" "a worktree listing git does not give"

st "s['env'] = {}"
# a record git passes over with exit 0, under a live foreign lock
lock other 5; cp "$G/gitdir" "$T/gitdir"
for torn in empty gone folder; do
  case $torn in empty) : > "$G/gitdir" ;; gone) rm "$G/gitdir" ;; folder) rm -f "$G/gitdir"; mkdir "$G/gitdir" ;; esac
  mine "$T/rec.out"; stays "$T/rec.out" 2 "not now" "a worktree record that does not read ($torn)"
done
rmdir "$G/gitdir"; cp "$T/gitdir" "$G/gitdir"; rm "$G/claude/owner.json"; cp "$G/HEAD" "$T/HEAD"
for torn in empty gone; do
  case $torn in empty) : > "$G/HEAD" ;; gone) rm "$G/HEAD" ;; esac
  mine "$T/head.out"; stays "$T/head.out" 2 "not now" "a worktree HEAD that does not read ($torn)"
done
cp "$T/HEAD" "$G/HEAD"; lock mine 5
GIT_TRACE="$T/trace" mine "$T/rec.out" --dry-run
has "$T/trace" "fetch" "git's trace holds the fetch"
lacks "$T/trace" " --auto" "  and no maintenance behind it, which would delete such a record"
git -C "$P" checkout -q --detach
python3 -c 'import json,time; print(json.dumps({"session": "other", "branch": "claude/t/w", "seen": time.time() - 5}))' > "$G/claude/owner.json"
mine "$T/det.out"; stays "$T/det.out" 3 "another session holds its worktree" "a live foreign lock in a worktree that left the branch"
python3 -c 'import json,time; print(json.dumps({"session": "other", "branch": "", "seen": time.time() - 5}))' > "$G/claude/owner.json"
mine "$T/blank.out"; stays "$T/blank.out" 3 "another session holds its worktree" "  and once that session wrote there, which blanks the lock's branch"
rm "$G/claude/owner.json"; printf 'draft\n' > "$P/draft.txt"; git -C "$P" checkout -q --detach origin/main
mine "$T/nolock.out"; stays "$T/nolock.out" 3 "holds 1 uncommitted path(s)" "  dirt there with no lock, a second move later"
rm "$P/draft.txt"; git -C "$P" checkout -q --detach claude/t/w
python3 -c 'import json,time; print(json.dumps({"session": "other", "branch": "claude/t/w", "seen": time.time() - 5}))' > "$G/claude/owner.json"
sed -i.bak 's#claude/t/w#claude/t/other#' "$G/claude/owner.json"; rm -f "$G/claude/owner.json.bak"
CLAUDE_CODE_SESSION_ID=mine prrun "$T/det2.out" close 40 --reason r --dry-run; stays "$T/det2.out" 0 "would close" "a detached one of another branch holds nothing"
python3 -c 'import json,time; print(json.dumps({"session": "other", "branch": "claude/t/w", "seen": time.time() - 90000}))' > "$G/claude/owner.json"
printf 'late\n' > "$P/late.py"; git -C "$P" add -A; git -C "$P" commit -qm late
mine "$T/det3.out"; stays "$T/det3.out" 3 "off the branch, holds commits its head" "a commit made after the detach"
git -C "$P" checkout -q --detach origin/main
CLAUDE_CODE_SESSION_ID=mine prrun "$T/det4.out" close 40 --reason r --dry-run; stays "$T/det4.out" 0 "would close" "a detached one at the base holds nothing new"
mv "$P" "$P.gone"
CLAUDE_CODE_SESSION_ID=mine prrun "$T/det5.out" close 40 --reason r --dry-run; stays "$T/det5.out" 0 "would close" "  nor once its folder is gone"
mv "$P.gone" "$P"
git -C "$P" checkout -q claude/t/w

# a detached worktree whose moves name no branch: made detached, or its record expired
work claude/t/un un.py; land un.py; st "pull(47, 'claude/t/un', '$(tip claude/t/un)')"
U="$T/wt-un"; git -C "$R" worktree add -q --detach "$U" claude/t/un; UG=$(git -C "$U" rev-parse --absolute-git-dir)
printf 'draft\n' > "$U/draft.txt"
prrun "$T/un.out" close 47 --reason r; stays "$T/un.out" 3 "holds 1 uncommitted path(s)" "dirt in a worktree made detached at the head"
rm "$U/draft.txt"; mkdir -p "$UG/claude"
python3 -c 'import json,time; print(json.dumps({"session": "other", "branch": "", "seen": time.time() - 5}))' > "$UG/claude/owner.json"
mine47() { CLAUDE_CODE_SESSION_ID=mine prrun "$1" close 47 --reason r --dry-run; }
mine47 "$T/un2.out"; stays "$T/un2.out" 3 "another session holds its worktree" "  and a live foreign lock that names no branch"
rm "$UG/claude/owner.json"; printf 'late\n' > "$U/late.py"; git -C "$U" add -A; git -C "$U" commit -qm late
mine47 "$T/un3.out"; stays "$T/un3.out" 3 "off the branch, holds commits its head" "  and a commit made on top of the head"
git -C "$U" checkout -q --detach origin/main; printf 'draft\n' > "$U/draft.txt"
mine47 "$T/un4.out"; stays "$T/un4.out" 0 "would close" "  dirt in one that stands at the base is not the branch's"
rm "$U/draft.txt"; git -C "$U" checkout -q claude/t/un; git -C "$U" checkout -q --detach; git -C "$U" reflog expire --expire=now HEAD
check "$(git -C "$U" log -g --format=%gs HEAD | grep -c 'moving from')" "0" "the worktree's moves are expired"
printf 'draft\n' > "$U/draft.txt"
mine47 "$T/un5.out"; stays "$T/un5.out" 3 "holds 1 uncommitted path(s)" "  dirt there once its moves expired"
rm "$U/draft.txt"
minen() { CLAUDE_CODE_SESSION_ID=mine prrun "$1" close "$2" --reason r --dry-run; }

# one that went from another branch to origin's copy, which has moved on since, the local copy along with it
work claude/t/mv mv.py; land mv.py; M="$T/wt-mv"; git -C "$R" worktree add -q -b claude/t/mvside "$M" origin/main
git -C "$M" checkout -q --detach origin/claude/t/mv; MG=$(git -C "$M" rev-parse --absolute-git-dir); mkdir -p "$MG/claude"
git -C "$W" fetch -q origin; git -C "$W" checkout -q --detach origin/claude/t/mv; printf 'mv2.py\n' > "$W/mv2.py"
git -C "$W" add -A; git -C "$W" commit -qm mv2; git -C "$W" push -q origin HEAD:claude/t/mv; land mv2.py
git -C "$R" fetch -q origin; git -C "$R" update-ref refs/heads/claude/t/mv "$(tip claude/t/mv)"; st "pull(50, 'claude/t/mv', '$(tip claude/t/mv)')"
python3 -c 'import json,time; print(json.dumps({"session": "other", "branch": "", "seen": time.time() - 5}))' > "$MG/claude/owner.json"
minen "$T/mv.out" 50; stays "$T/mv.out" 3 "another session holds its worktree" "a live foreign lock at origin's copy, which moved on"
rm "$MG/claude/owner.json"; printf 'draft\n' > "$M/draft.txt"
minen "$T/mv2.out" 50; stays "$T/mv2.out" 3 "holds 1 uncommitted path(s)" "  and an untracked file there"
rm "$M/draft.txt"

# one made detached at origin's copy checked nothing out: a rebase or an amend takes it off the head
work claude/t/md md.py; land md.py; git -C "$R" fetch -q origin; st "pull(51, 'claude/t/md', '$(tip claude/t/md)')"
D="$T/wt-md"; git -C "$R" worktree add -q --detach "$D" origin/claude/t/md
printf 'late\n' > "$D/late.py"; git -C "$D" add -A; git -C "$D" commit -qm late; git -C "$D" rebase -q origin/main > /dev/null 2>&1
git -C "$D" merge-base --is-ancestor "$(tip claude/t/md)" HEAD; check "$?" "1" "the rebase dropped the landed head"
minen "$T/md.out" 51; stays "$T/md.out" 3 "off the branch, holds commits its head" "a worktree made detached, committed in and rebased"
work claude/t/ma ma.py; land ma.py; st "pull(52, 'claude/t/ma', '$(tip claude/t/ma)')"
E="$T/wt-ma"; git -C "$R" worktree add -q --detach "$E" origin/claude/t/ma
printf 'more\n' >> "$E/ma.py"; git -C "$E" add -A; git -C "$E" commit -q --amend -m amended
minen "$T/ma.out" 52; stays "$T/ma.out" 3 "off the branch, holds commits its head" "  and one that amended the head, clean"

# a commit on origin's copy, a look at main, and back by hash: no move names the branch any more
work claude/t/bk bk.py; land bk.py; st "pull(53, 'claude/t/bk', '$(tip claude/t/bk)')"
K="$T/wt-bk"; git -C "$R" worktree add -q -b claude/t/bkside "$K" origin/main; git -C "$K" checkout -q --detach origin/claude/t/bk
printf 'top\n' > "$K/top.py"; git -C "$K" add -A; git -C "$K" commit -qm top; at=$(git -C "$K" rev-parse HEAD)
git -C "$K" checkout -q --detach origin/main; git -C "$K" checkout -q --detach "$at"
minen "$T/bk.out" 53; stays "$T/bk.out" 3 "off the branch, holds commits its head" "a commit on the head, left and returned to by hash"

# a rebase takes HEAD off its branch with no "moving from"
work claude/t/rq rq.py; land rq.py; work claude/t/rside rside.py
git -C "$R" checkout -q claude/t/rside; printf 'other\n' > "$R/rq.py"; git -C "$R" add -A; git -C "$R" commit -qm side; git -C "$R" checkout -q --detach origin/main
Q="$T/wt-q"; git -C "$R" worktree add -q "$Q" claude/t/rq
st "pull(48, 'claude/t/rq', '$(tip claude/t/rq)')"
git -C "$Q" rebase --reapply-cherry-picks claude/t/rside > /dev/null 2>&1; git -C "$Q" rebase --quit
has <(git -C "$Q" log -g --format=%gs HEAD) "(start)" "the worktree's moves hold the rebase"
prrun "$T/quit.out" close 48 --reason r; stays "$T/quit.out" 3 "uncommitted path(s)" "a rebase of the branch that was quit, its conflict left"
git -C "$Q" reset -q --hard; git -C "$Q" checkout -q claude/t/rq; git -C "$Q" checkout -q -b claude/t/rtop
git -C "$Q" rebase --reapply-cherry-picks claude/t/rside > /dev/null 2>&1
check "$(cat "$(git -C "$Q" rev-parse --absolute-git-dir)/rebase-merge/head-name")" "refs/heads/claude/t/rtop" "another branch is being rebased there"
prrun "$T/top.out" close 48 --reason r --dry-run; stays "$T/top.out" 0 "would close" "  which holds nothing of the one it left before"
git -C "$Q" rebase --quit
prrun "$T/top2.out" close 48 --reason r --dry-run; stays "$T/top2.out" 3 "uncommitted path(s)" "  and quit at the same commit, whose it was is unknown"

# a rebase of a detached HEAD writes no "(finish)": it must not hide the branch that was left
work claude/t/dr dr.py; land dr.py; git -C "$R" fetch -q origin; st "pull(49, 'claude/t/dr', '$(tip claude/t/dr)')"
V="$T/wt-dr"; git -C "$R" worktree add -q "$V" claude/t/dr; git -C "$V" checkout -q --detach
close49() { prrun "$1" close 49 --reason r --dry-run; }
printf 'late\n' > "$V/late.py"; git -C "$V" add -A; git -C "$V" commit -qm late; git -C "$V" rebase -q origin/main > /dev/null 2>&1
has <(git -C "$V" log -g --format=%gs HEAD) "(start)" "the detached worktree was rebased"
lacks <(git -C "$V" log -g --format=%gs HEAD) "(finish)" "  and git wrote no end of it"
close49 "$T/dr.out"; stays "$T/dr.out" 3 "off the branch, holds commits its head" "a detached worktree rebased with a commit of its own"
git -C "$V" checkout -q claude/t/dr; git -C "$V" checkout -q --detach; git -C "$V" rebase -q origin/main > /dev/null 2>&1
land dr2.py; git -C "$R" fetch -q origin; git -C "$V" rebase -q origin/main > /dev/null 2>&1; printf 'draft\n' > "$V/draft.txt"
close49 "$T/dr2.out"; stays "$T/dr2.out" 3 "holds 1 uncommitted path(s)" "  and one rebased twice, with dirt"
rm "$V/draft.txt"

# one that came from another branch to origin's copy of this one
work claude/t/from from.py; git -C "$V" checkout -q claude/t/from; git -C "$V" checkout -q --detach origin/claude/t/dr
printf 'draft\n' > "$V/draft.txt"
close49 "$T/oc.out"; stays "$T/oc.out" 3 "holds 1 uncommitted path(s)" "dirt in a worktree that went from another branch to origin's copy"
git -C "$V" add -A; git -C "$V" commit -qm top
close49 "$T/oc2.out"; stays "$T/oc2.out" 3 "off the branch, holds commits its head" "  and a commit made on top of it"
git -C "$V" checkout -q claude/t/from; git -C "$V" checkout -q --detach; printf 'draft\n' > "$V/draft.txt"
close49 "$T/oc3.out"; stays "$T/oc3.out" 0 "would close" "  and back off the other branch, its dirt is that one's"
rm "$V/draft.txt"

# a folder inside the checkout, where git without its .git file climbs to the checkout around it
work claude/t/in in.py; land in.py; printf '/in/\n' >> "$R/.git/info/exclude"; git -C "$R" worktree add -q "$R/in" claude/t/in
st "pull(46, 'claude/t/in', '$(tip claude/t/in)')"
printf 'draft\n' > "$R/in/draft.txt"; mv "$R/in/.git" "$T/in.git"
prrun "$T/in.out" close 46 --reason r; stays "$T/in.out" 2 "the status of" "a worktree folder that lost its .git file"
mv "$T/in.git" "$R/in/.git"; rm "$R/in/draft.txt"
prrun "$T/in2.out" close 46 --reason r --dry-run; stays "$T/in2.out" 0 "would close" "  and whole again, clean"

echo "== waits: nothing is written, exit 2"
lock other 90000   # a lock idle past its life holds nobody out
st "s['env'] = {}"
for code in 0 401 403 429 502; do
  st "s['errors'] = [{'method': 'GET', 'match': 'pulls/40\$', 'code': $code}]"
  prrun "$T/e.out" close 40 --reason r; stays "$T/e.out" 2 "not now: [r#40 (pull request)](https://github.com/o/r/pull/40) could not be read (HTTP $code)" "a read answered $code"
done
st "s['errors'] = [{'method': 'POST', 'match': 'comments', 'code': 403}]"
prrun "$T/post403.out" close 40 --reason r; stays "$T/post403.out" 2 "could not be posted (HTTP 403)" "a comment refused"
st "s['errors'] = [{'method': 'PATCH', 'match': 'pulls', 'code': 502}]"
prrun "$T/patch.out" close 40 --reason r
has "$T/patch.out" "the comment is posted but the close failed (HTTP 502)" "a close that failed says the comment stands"
has "$T/patch.out" "EXIT 2" "  and exits 2"
st "s['comments']['40'].append('a bot between the tries')"
prrun "$T/patch2.out" close 40 --reason r
has "$T/patch2.out" "EXIT 2" "tried again: exits 2 again"; lacks "$T/patch2.out" "COMMENT" "  and does not post the comment twice"
st "s['errors'] = [{'method': 'PATCH', 'match': 'pulls', 'code': 0}]" "s['env'] = {'cut': True}"
prrun "$T/cutoff.out" close 40 --reason r
has "$T/cutoff.out" "the comment is posted but the close failed (HTTP 0)" "a line that drops at the close still says the comment stands"
st "s['env'] = {}"
st "s['errors'] = [{'method': 'PATCH', 'match': 'pulls', 'code': 0, 'applied': True}]" "s['was'] = s['pulls']['40']['state']"
prrun "$T/lost.out" close 40 --reason other
has "$T/lost.out" 'COMMENT 40 "other"' "another reason is posted"
has "$T/lost.out" "EXIT 0" "a close GitHub took without answering is a close"
st "s['errors'] = []" "s['later'] = {'40': {'head': {'ref': 'claude/t/w', 'sha': '$(printf '%040d' 1)', 'repo': {'full_name': 'o/r'}}}}"
prrun "$T/moved.out" close 40 --reason r; stays "$T/moved.out" 2 "it changed while it was judged" "a head that moved meanwhile"
st "s['on_list'] = s.pop('later')"
prrun "$T/listed.out" close 40 --reason new; stays "$T/listed.out" 2 "it changed while it was judged" "a head that moved while the comments were read"
A=$(tip claude/t/w); st "s.pop('on_list')" "s['push'] = ['$O', 'update-ref', 'refs/heads/claude/t/w', '$(tip main)']"
prrun "$T/pushed.out" close 40 --reason new; stays "$T/pushed.out" 2 "origin's claude/t/w stands at" "a push while they were read, which the API does not name"
git -C "$O" update-ref refs/heads/claude/t/w "$A"
st "s.pop('push')" "s['later'] = {'40': {'state': 'closed'}}"
prrun "$T/shut.out" close 40 --reason r; stays "$T/shut.out" 2 "it changed while it was judged" "closed by someone meanwhile"
st "s['later'] = {}" "s['env'] = {'stall': 'fetch'}"
prrun "$T/stall.out" close 40 --reason r; stays "$T/stall.out" 2 "stalled" "a fetch that stalls"
st "s['env'] = {'stall': 'ls-tree'}"
prrun "$T/tree.out" close 40 --reason r; stays "$T/tree.out" 2 "did not read" "a proof git did not answer is no refusal"
land after.py   # main moves on, so only the changed file still reads the same
for verb in diff ls-tree; do
  st "s['env'] = {'stall': '$verb', 'once': True}"
  prrun "$T/once.out" close 40 --reason r --dry-run
  stays "$T/once.out" 0 "would close (every changed file identical on main)" "one $verb that stalls once"
done
st "s['env'] = {'token': None}"
prrun "$T/tok.out" close 40 --reason r; stays "$T/tok.out" 2 "no GitHub token" "no token"
st "s['env'] = {'slug': None, 'forge': 'git'}"
prrun "$T/forge.out" close 40 --reason r; stays "$T/forge.out" 2 "origin is not on GitHub" "a forge that is not GitHub"
st "s['env'] = {'stall': 'ls-remote'}"
prrun "$T/lsr.out" close 40 --reason r; stays "$T/lsr.out" 2 "stalled" "origin's tip that does not read"
st "s['env'] = {}"
git -C "$W" fetch -q origin; git -C "$W" checkout -q -B claude/t/w origin/claude/t/w; printf 'more\n' > "$W/more.py"
git -C "$W" add -A; git -C "$W" commit -qm more; git -C "$W" push -q origin claude/t/w; git -C "$W" checkout -q main
prrun "$T/lag.out" close 40 --reason r; stays "$T/lag.out" 2 "origin's claude/t/w stands at" "a push GitHub's API does not name yet"
git -C "$O" update-ref refs/heads/claude/t/w "$(git -C "$P" rev-parse HEAD)"
prrun "$T/wt.out" close 40 --reason r
closed "$T/wt.out" 40 "an idle, clean worktree"
has "$T/wt.out" "a comment with this text stood there already" "  and a comment that stood there is said"
check "$(git -C "$P" symbolic-ref --short HEAD)" "claude/t/w" "its worktree stays, on its branch"
work claude/t/z z.py; land z.py; git -C "$R" branch -qD claude/t/z; git -C "$R" branch -q claude/t/z/sub "$(git -C "$R" commit-tree -m sub "HEAD^{tree}")"
st "pull(44, 'claude/t/z', '$(tip claude/t/z)')"
prrun "$T/below.out" close 44 --reason r
closed "$T/below.out" 44 "a local branch below its name is not it"

work claude/t/q q.py; land q.py; git -C "$W" push -q origin main:refs/heads/claude/t/under
st "pull(45, 'claude/t/q', '$(tip claude/t/q)', base='claude/t/under')"
prrun "$T/under.out" close 45 --reason r --dry-run
stays "$T/under.out" 0 "(every changed file identical on claude/t/under)" "a stacked one names its own base"

echo "== a verified landing closes what it says it supersedes, with no carry"
fresh car
work claude/t/old o.py; OLD=$(tip claude/t/old); work claude/t/live l.py; LIVE=$(tip claude/t/live)
took claude/t/land 50 claude/t/old
git -C "$R" checkout -q claude/t/land; L=$(tip claude/t/land)
st "pull(41, 'claude/t/old', '$OLD')" "pull(42, 'claude/t/live', '$LIVE')" "pull(43, 'claude/t/old', '$OLD', state='closed')" \
   "pull(50, 'claude/t/land', '$L', state='closed', merged_at='2026-01-01T00:00:00Z', body='Supersedes #41\r\nCloses #43\r\nCloses #77\r\nSupersedes #50\r\nCloses #' + '9' * 5000)" \
   "s['commits'] = {'50': ['land\n\nReplaces #42']}"
prrun "$T/car.out" carried --launched-via 50
closed "$T/car.out" 41 "the superseded one"
has "$T/car.out" "Supersedes: [r#41 (t41)](https://github.com/o/r/pull/41) — closed" "  its line"
has "$T/car.out" 'COMMENT 41 "Launched via #50, which merged and says it supersedes this one. This close deletes no branch."' "  its comment starts as the bug desk reads a closed fix (ops_land.py relink)"
has "$T/car.out" "Supersedes: [r#42 (t42)](https://github.com/o/r/pull/42) — refused: [r#50 (t50)](https://github.com/o/r/pull/50) says it supersedes it but did not take its head" "one whose head it did not take is refused"
lacks "$T/car.out" "PATCH 42" "  and stays open"
lacks "$T/car.out" "#43" "a closed one is passed over"
lacks "$T/car.out" "#77" "an issue's number is passed over"
check "$(tip claude/t/old)" "$OLD" "the superseded branch stays"
st "s['pulls']['41']['state'] = 'open'" "s['errors'] = [{'method': 'GET', 'match': 'commits', 'code': 502}]"
prrun "$T/body.out" carried --launched-via 50
has "$T/body.out" "the commit messages of [r#50 (this landing)](https://github.com/o/r/pull/50) did not read, its body alone was judged" "commit messages that did not read are said"
st "s['errors'] = []" "s['pulls']['41']['state'] = 'open'" "s['pulls']['50'].update(commits=300)" \
   "s['commits']['50'] = ['c'] * 280 + ['Supersedes #42']"
prrun "$T/cut.out" carried --launched-via 50
has "$T/cut.out" "GitHub lists 250 of the 300 commits of [r#50 (pull request)](https://github.com/o/r/pull/50)" "a commit list GitHub cut short is said"
closed "$T/cut.out" 41 "  and its body still judged"
prrun "$T/cut2.out" close 42 --reason r --superseded-by 50
stays "$T/cut2.out" 3 "so only its body can say it" "and pr close says why it did not find the line"
st "s['pulls']['50'].pop('commits')" "s['commits']['50'] = ['Replaces #42']" "s['pulls']['41']['state'] = 'open'" "s['pulls']['50']['merged_at'] = None"
prrun "$T/notm.out" carried --launched-via 50
has "$T/notm.out" "[r#50 (this landing)](https://github.com/o/r/pull/50) did not read as this branch's merged pull request" "a landing not verified closes nothing"
has "$T/notm.out" "EXIT 0" "  and fails nothing"
lacks "$T/notm.out" "PATCH" "  nothing closed"
# beside a carries record: the carried branch and the superseded one, each by its own proof
mkdir -p "$R/.git/claude"; printf 'merge %s claude/t/live\n' "$LIVE" > "$R/.git/claude/carries"
st "s['pulls']['50']['merged_at'] = '2026-01-01T00:00:00Z'"
prrun "$T/both.out" carried --launched-via 50
has "$T/both.out" "Carries: claude/t/live (merge, no PR)" "with a carry, its line stands"
closed "$T/both.out" 41 "  and the superseded one"
# one it carried and supersedes, not proved on main by its files: one verdict, not two
git -C "$O" update-ref refs/heads/claude/t/old "$OLD"
printf 'merge %s claude/t/old\n' "$OLD" > "$R/.git/claude/carries"
st "s['pulls']['41']['state'] = 'open'" "s['env'] = {'find': 41}"
prrun "$T/one.out" carried --launched-via 50
closed "$T/one.out" 41 "a carried one the landing supersedes"
has "$T/one.out" "(merge, [r#41 (t41)](https://github.com/o/r/pull/41)) — not proved on main; closed below, as superseded" "  its Carries: line says so"
lacks "$T/one.out" "left open" "  and not that it was left open"

echo
[ "$fails" = 0 ] && echo "pr-close: all passed" || echo "pr-close: $fails failed"
[ "$fails" = 0 ]
