#!/usr/bin/env bash
# Tests for `pr restack` and `pr carry`: a ready claude/* PR GitHub marks DIRTY only because main appended
# to a list file is rebased with list-merge and pushed; anything else is refused with a finding on the PR.
# Real rebases and pushes into a scratch bare origin, with the clone's merge.union.driver set by
# `list-merge install`; GitHub faked (the PR, its comments). No network.
#   bash modules/wharf/tests/test_restack.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_SESSION_ID
B="$(cd "$(dirname "$0")/.." && pwd)"
PR="$B/libexec/pr"; LM="$B/bin/list-merge"
T=$(mktemp -d); T=$(cd "$T" && pwd -P); trap 'rm -rf "$T"' EXIT
export REGATTA_CONFIG="$T/regatta-config"; unset REGATTA_HOME REGATTA_LEGACY
# git's identity in a file of the suite's own (a moved HOME or a bare runner has none; AGENTS.md's Traps)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1 PR_RESTACK_WAIT=0
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/        /' "$1" | head -20; fails=$((fails+1)); fi; }
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }
# A citation in a fixture is spelled through $C, so this file holds none the repo's own lint judges.
C="TODO.md"

# GitHub faked: the PRs from $T/pulls.json (number -> PR), comments kept in $T/comments.json, every POST printed
cat > "$T/run.py" <<'PY'
import importlib.machinery, importlib.util, json, os, re, sys
loader = importlib.machinery.SourceFileLoader("prmod", sys.argv[1])
spec = importlib.util.spec_from_loader("prmod", loader); pr = importlib.util.module_from_spec(spec); loader.exec_module(pr)
T = os.environ["T"]
pr.common.token = lambda: "tok"
pr.common.repo_slug = lambda url: "o/r"
pr.common.forge = lambda *a, **k: "github"   # the origin is a local bare repo; GitHub is what is faked here
def load(name, default):
    try:
        return json.load(open(os.path.join(T, name)))
    except (OSError, ValueError):
        return default
def api(method, path, body=None, tok=None, timeout=15):
    pulls, comments = load("pulls.json", {}), load("comments.json", {})
    if method == "GET" and any(f in path for f in load("fail.json", [])):   # a GitHub read that does not answer
        return 500, None
    if method == "GET" and re.fullmatch(r"/repos/o/r/branches/[^/]+", path):   # the branch's own read: hidden too
        return 404, None
    if method == "GET" and path == "/user":
        return 200, {"login": os.environ.get("PR_WHO") or "me"}
    m = re.match(r"/repos/o/r/commits/(\w+)/(check-runs|status)", path)
    if method == "GET" and m:
        checks = load("checks.json", {})   # sha -> check run status ("in_progress", "failure"), else all green
        st = checks.get(m.group(1))
        if m.group(2) == "status":   # statuses.json: sha -> [{"context", "state"}]
            return 200, {"statuses": load("statuses.json", {}).get(m.group(1), [])}
        if st == "none":   # a head GitHub never ran a workflow on (a PR that conflicts runs none)
            return 200, {"check_runs": []}
        if isinstance(st, dict):   # a finished run with its start and its Actions run: {"conclusion", "started", "run"}
            runs = [{"id": 1, "name": "check", "status": "completed", "conclusion": st["conclusion"], "started_at": st["started"],
                     "details_url": f"https://github.com/o/r/actions/runs/{st['run']}/job/1"}]
        elif st == "automerge-red":   # a red advisory run beside a green check: not a required one
            runs = [{"name": "automerge", "status": "completed", "conclusion": "failure"},
                    {"name": "check", "status": "completed", "conclusion": "success"}]
        elif st is None:
            runs = [{"name": "check", "status": "completed", "conclusion": "success"}]
        else:
            runs = [{"name": "check", "status": "in_progress" if st == "in_progress" else "completed",
                     "conclusion": None if st == "in_progress" else st}]
        name = re.search(r"check_name=([^&]+)", path)
        return 200, {"check_runs": [r for r in runs if not name or r["name"] == name.group(1)]}
    if method == "GET" and path.endswith("/protection/required_status_checks"):
        ctxs = load("contexts.json", None)   # else hidden from the token: ["check"]
        return (200, {"contexts": ctxs}) if ctxs else (404, None)
    if method == "GET" and path == "/repos/o/r/actions/jobs/1":
        unstarted = any(isinstance(v, dict) and v.get("unstarted") for v in load("checks.json", {}).values())
        return (200, {"id": 1, "status": "completed", "conclusion": "failure", "steps": [], "runner_name": None,
                      "runner_id": None}) if unstarted else (404, None)
    if method == "GET" and path == "/repos/o/r/check-runs/1/annotations":
        return 200, [{"message": "The job was not started because recent account payments have failed or your spending limit needs to be increased."}]
    m = re.match(r"/repos/o/r/actions/runs/(\d+)/rerun-failed-jobs$", path)
    if method == "POST" and m:
        if os.path.exists(os.path.join(T, "rerun-refused")):
            print("RERUN-REFUSED", m.group(1))
            return 403, {"message": "Resource not accessible by integration"}
        print("RERUN", m.group(1))
        if not os.path.exists(os.path.join(T, "rerun-stays")):   # GitHub reopens the run: its next attempt
            att = load("attempts.json", {})
            att[m.group(1)] = att.get(m.group(1), 1) + 1
            json.dump(att, open(os.path.join(T, "attempts.json"), "w"))
        return 201, {}
    m = re.match(r"/repos/o/r/actions/runs/(\d+)/jobs", path)
    if method == "GET" and m:
        if "page=1" in path or "page=" not in path:
            jobs = load("run-jobs.json", {}).get(m.group(1))
            if jobs is None:
                jobs = [{"name": "check", "run_attempt": 1}]
            return 200, {"jobs": jobs}
        return 200, {"jobs": []}
    m = re.match(r"/repos/o/r/actions/runs/(\d+)$", path)
    if method == "GET" and m:   # the run's creation, from checks.json's "created" of the run with that id
        runs = [v for v in list(load("checks.json", {}).values()) + list(load("status-runs.json", {}).values())
                if isinstance(v, dict) and str(v.get("run")) == m.group(1)]
        if not runs or not runs[0].get("created"):
            return 404, None
        return 200, {"id": int(m.group(1)), "created_at": runs[0]["created"], "status": runs[0].get("run_status", "completed"),
                     "conclusion": runs[0].get("run_conclusion", "failure"),
                     "run_attempt": load("attempts.json", {}).get(m.group(1), 1)}
    m = re.match(r"/repos/o/r/pulls/(\d+)$", path)
    if method == "GET" and m:
        return (200, pulls[m.group(1)]) if m.group(1) in pulls else (404, None)
    if method == "GET" and path.startswith("/repos/o/r/pulls?"):
        return 200, (list(pulls.values()) if path.endswith("page=1") else [])
    m = re.match(r"/repos/o/r/issues/(\d+)/comments", path)
    if m and method == "GET" and "page=" in path and not path.endswith("page=1"):
        return 200, []
    if m and method == "GET":
        return 200, [{"id": i + 1, "body": b} for i, b in enumerate(comments.get(m.group(1), []))]
    if m and method == "POST":
        lst = comments.setdefault(m.group(1), [])
        lst.append(body["body"])
        cid = len(lst)
        json.dump(comments, open(os.path.join(T, "comments.json"), "w"))
        text = body["body"].split("\n", 1)[1] if body["body"].startswith("<!--") else body["body"]
        print("COMMENT", m.group(1), text[:200].replace("\n", " "))
        return 201, {"id": cid}
    print("API?", method, path)
    return 404, None
pr.common.api = api
sys.argv = ["pr"] + sys.argv[2:]
try:
    pr.main()
except SystemExit as e:
    if e.code not in (None, 0) and not isinstance(e.code, int):
        print(e.code)
    print("EXIT", e.code if isinstance(e.code, int) else (0 if e.code is None else 1))
PY
export T
prrun() { out=$1; shift; (cd "$R" && python3 "$T/run.py" "$PR" "$@") > "$out" 2>&1; }

# pull <n> <ref> <sha> [draft] [state] [author] [label]: the PR GitHub shows
pull() {
  python3 - "$T/pulls.json" "$1" "$2" "$3" "${4:-false}" "${5:-dirty}" "${6:-me}" "${7:-}" <<'PY'
import json, sys
f, n, ref, sha, draft, state, author, label = sys.argv[1:]
try:
    d = json.load(open(f))
except (OSError, ValueError):
    d = {}
d[n] = {"number": int(n), "state": "open", "user": {"login": author}, "draft": draft == "true", "mergeable_state": state,
        "head": {"ref": ref, "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"},
        "labels": [{"name": label}] if label else []}
json.dump(d, open(f, "w"))
PY
}

# fresh <name>: a bare origin and its clone on main with the list files and a code file, driver installed
fresh() {
  O="$T/$1.git"; R="$T/$1"; W="$T/$1-other"
  git init -q --bare -b main "$O"; git clone -q "$O" "$R" 2>/dev/null
  mkdir -p "$R/modules/m"
  printf 'TODO.md merge=union\nCHANGELOG.md merge=union\n' > "$R/.gitattributes"
  printf '# TODO\n\n- [alpha] **Alpha** — a.\n' > "$R/TODO.md"
  printf '# Changelog\n\n## Unreleased\n\n- base line\n' > "$R/modules/m/CHANGELOG.md"
  printf 'x = 1\n' > "$R/code.py"
  printf 'r%s\n' 1 2 3 4 5 6 7 8 9 10 11 12 > "$R/README.md"
  git -C "$R" add -A; git -C "$R" commit -qm base; git -C "$R" push -q origin main
  "$LM" install "$R" --here > /dev/null   # this copy, the one pr's carry runs
  git clone -q "$O" "$W" 2>/dev/null
  rm -f "$T/pulls.json" "$T/comments.json" "$T/checks.json" "$T/contexts.json" "$T/statuses.json" "$T/status-runs.json" "$T/rerun-refused" \
    "$T/attempts.json" "$T/rerun-stays" "$T/fail.json"
}
# branch <ref>: start the PR's branch in R from main (pushed after its commits by `ship`)
branch() { git -C "$R" checkout -q -b "$1" origin/main; }
ship() { git -C "$R" push -q origin "$1"; git -C "$R" checkout -q --detach; }   # the worktree leaves the branch
# main_commit <msg>: commit what W holds onto main, as another landing would
main_commit() { git -C "$W" add -A; git -C "$W" commit -qm "$1"; git -C "$W" push -q origin main; }
tip() { git -C "$O" rev-parse "refs/heads/$1"; }

echo "== a DIRTY PR on a TODO.md append: restacked and pushed"
fresh a
git -C "$R" config merge.keel.driver 'custom-keel %O %A %B'
branch claude/t/a; printf '\n- [beta] **Beta** — the branch.\n' >> "$R/TODO.md"; printf 'x = 2\n' > "$R/code.py"
git -C "$R" commit -qam "Branch: beta"; ship claude/t/a
git -C "$W" pull -q; printf '\n- [delta] **Delta** — main.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
OLD=$(tip claude/t/a); pull 7 claude/t/a "$OLD"
prrun "$T/a.out" restack 7
has "$T/a.out" "EXIT 0" "exit 0"
check "$(git -C "$R" config --get merge.keel.driver)" 'custom-keel %O %A %B' "restacking checks only the union driver"
has "$T/a.out" "restacked — pushed ${OLD:0:8}" "says it pushed"
NEW=$(tip claude/t/a)
[ "$NEW" != "$OLD" ]; check "$?" 0 "origin's branch moved"
git -C "$O" merge-base --is-ancestor main "$NEW"; check "$?" 0 "  onto main's tip"
check "$(git -C "$O" show "$NEW:TODO.md" | grep -c '^- \[')" 3 "  TODO.md holds alpha, beta and delta"
check "$(git -C "$O" show "$NEW:code.py")" "x = 2" "  the branch's code kept"
has "$T/a.out" "COMMENT 7 **pr restack:** rebased" "a comment says so on the PR"
has "$T/comments.json" "<!-- pr-restack pushed=$NEW --> <!-- pr-restack from=$OLD -->" \
  "  with its receipt, new head from old, which the queue's landed road reads (head-moved-own-push)"
check "$(git -C "$R" rev-parse refs/heads/claude/t/a)" "$NEW" "the local branch (no worktree on it) follows"
check "$(git -C "$R" worktree list | wc -l | tr -d ' ')" 1 "the scratch worktree is gone"
prrun "$T/carry.out" carry "$OLD" "$NEW"
has "$T/carry.out" "CARRY the patch is ${OLD:0:8}'s, list files aside (TODO.md)" "pr carry: the restack's push carries the green"
has "$T/carry.out" "EXIT 0" "  exit 0"
git -C "$W" pull -q; printf 'x = 3\n' > "$W/code.py"; main_commit "Code: x"
git -C "$R" fetch -q origin
prrun "$T/carry2.out" carry "$OLD" "origin/main"
has "$T/carry2.out" "RUN code.py differs" "pr carry: a head whose code differs runs the whole line"
has "$T/carry2.out" "EXIT 1" "  exit 1"

echo "== DIRTY list conflicts recover independently of a proven never-started check"
fresh nostart
branch claude/t/nostart; printf '\n- [beta] **Beta** — the branch.\n' >> "$R/TODO.md"
git -C "$R" commit -qam "Branch: beta"; ship claude/t/nostart
git -C "$W" pull -q; printf '\n- [delta] **Delta** — main.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
OLD=$(tip claude/t/nostart); pull 7 claude/t/nostart "$OLD" false blocked
printf '{"%s": {"conclusion": "failure", "started": null, "created": "2999-01-01T00:00:00Z", "run": 88, "unstarted": true}}' "$OLD" > "$T/checks.json"
prrun "$T/nostart-blocked.out" restack 7
has "$T/nostart-blocked.out" 'never-started jobs go to `pr merge`' "no conflict: merge guidance, no CI repair"
check "$(tip claude/t/nostart)" "$OLD" "  the branch stays on its tip"
pull 7 claude/t/nostart "$OLD"
printf '["check", "linux"]' > "$T/contexts.json"
printf '{"%s": [{"context": "linux", "state": "pending"}]}' "$OLD" > "$T/statuses.json"
prrun "$T/nostart-pending.out" restack 7
has "$T/nostart-pending.out" 'a push would cancel it' "a running peer still prevents conflict recovery"
check "$(tip claude/t/nostart)" "$OLD" "  no push cancels that peer"
rm -f "$T/contexts.json" "$T/statuses.json"
prrun "$T/nostart-dirty.out" restack 7
has "$T/nostart-dirty.out" "EXIT 0" "only never-started failures: conflict recovery succeeds"
has "$T/nostart-dirty.out" "restacked — pushed ${OLD:0:8}" "  the independent conflict road pushes"
lacks "$T/nostart-dirty.out" "RERUN" "  no CI rerun is spent"
lacks "$T/comments.json" "pr-restack red=" "  no CI red-restack mark is spent"
NEW=$(tip claude/t/nostart)
check "$(git -C "$O" show "$NEW:TODO.md" | grep -c '^- \[')" 3 "  both list appends survive"
git -C "$O" merge-base --is-ancestor main "$NEW"; check "$?" 0 "  the pushed branch contains main"

echo "== a host whose git address names a confidential scope: the rebase commits as a stand-in (scope-host-names)"
fresh ah
branch claude/t/ah; printf '\n- [beta] **Beta** — the branch.\n' >> "$R/TODO.md"
git -C "$R" commit -qam "Branch: beta"; ship claude/t/ah
git -C "$W" pull -q; printf '\n- [delta] **Delta** — main.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
pull 7 claude/t/ah "$(tip claude/t/ah)"
printf '{"scopes": {"zeta": {"confidential": true, "repos": []}}}' > "$T/scoped.json"
CLAUDE_REPOS_JSON="$T/scoped.json" GIT_COMMITTER_EMAIL="t@"zeta-agent.tail.test prrun "$T/ah.out" restack 7
has "$T/ah.out" "EXIT 0" "restacked, exit 0"
check "$(git -C "$O" log -1 --format='%an %ae %cn %ce' claude/t/ah)" "t t@t node node@node" "  the committer stands in, the author stays"

echo "== a DIRTY PR whose push the guard refuses: one mark, its failure said, one more try, then tried already"
fresh ad
branch claude/t/ad; printf '\n- [beta] **Beta** — the branch.\n' >> "$R/TODO.md"; printf 'x = 2\n' > "$R/code.py"
git -C "$R" commit -qam "Branch: beta"; ship claude/t/ad
git -C "$W" pull -q; printf '\n- [delta] **Delta** — main.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
OLD=$(tip claude/t/ad); pull 7 claude/t/ad "$OLD"
GD="$R/.git"; printf '#!/bin/sh\necho "guard: refused" >&2\nexit 1\n' > "$GD/hooks/pre-push"; chmod +x "$GD/hooks/pre-push"
prrun "$T/ad1.out" restack 7
has "$T/ad1.out" "the push was refused" "a push the guard refuses: not pushed"
check "$(grep -c 'pushing as' "$T/ad1.out")" 1 "  one mark comment, before the push (the verdict road follows it)"
has "$T/ad1.out" "list-merge: TODO.md" "  the mark names what restack settled (the merge detail kept)"
has "$T/ad1.out" "the next pass tries it once more" "  the failed push is said on the PR"
check "$(tip claude/t/ad)" "$OLD" "  origin untouched"
prrun "$T/ad2.out" restack 7
check "$(grep -c 'pushing as' "$T/ad2.out")" 1 "the next pass: one more try after a failure it said"
has "$T/ad2.out" "its second try" "  the mark says it is the second"
has "$T/ad2.out" "no restack takes this tip again" "  and its failure closes the tip"
prrun "$T/ad3.out" restack 7
has "$T/ad3.out" "a restack of this tip was tried already" "the third pass: tried already"
lacks "$T/ad3.out" "COMMENT" "  no comment a tick"
rm -f "$GD/hooks/pre-push"

echo "== CI's carry: main changed the patch's own module meanwhile — the two never ran together, so the line runs"
# regatta#1319 (2026-12-11): main added a keel.sh case that the branch's keel change broke; the rebased head carried the
# old head's green, every line of the patch the same, and keel's suite never ran on the pair
fresh ap
mkdir -p "$R/modules/n"; printf 'a\n' > "$R/modules/m/code.sh"; printf 't\n' > "$R/modules/m/test.sh"; printf 'n\n' > "$R/modules/n/x.sh"
git -C "$R" add -A; git -C "$R" commit -qm modules; git -C "$R" push -q origin main; git -C "$W" pull -q
branch claude/t/ap; printf 'b\n' > "$R/modules/m/code.sh"; git -C "$R" commit -qam "m: code"; ship claude/t/ap
OLD=$(tip claude/t/ap)
printf 'n2\n' > "$W/modules/n/x.sh"; main_commit "n: x"
git -C "$R" fetch -q origin; git -C "$R" checkout -q -b ap1 "$OLD"; git -C "$R" rebase -q origin/main
NEW1=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q --detach
prrun "$T/ap1.out" carry "$OLD" "$NEW1"
has "$T/ap1.out" "CARRY the patch is ${OLD:0:8}'s" "pr carry: main changed another module meanwhile: carried"
printf 't2\n' > "$W/modules/m/test.sh"; main_commit "m: test"
git -C "$R" fetch -q origin; git -C "$R" checkout -q -b ap2 "$OLD"; git -C "$R" rebase -q origin/main
NEW2=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q --detach
prrun "$T/ap2.out" carry "$OLD" "$NEW2"
has "$T/ap2.out" "RUN main changed modules/m/test.sh since" "pr carry: main changed a file in the patch's module meanwhile: runs"
has "$T/ap2.out" "in modules/m/ beside the patch: the two never ran together" "  …and says why"
has "$T/ap2.out" "EXIT 1" "  exit 1"
# the verdict road's (finish-two-phase S3, R11): restack's own proof, never CI's, so restack's push is still the patch
prrun "$T/ap2r.out" carry "$OLD" "$NEW2" --restack
has "$T/ap2r.out" "CARRY the patch is ${OLD:0:8}'s" "pr carry --restack: a same-module main change is still restack's patch"
has "$T/ap2r.out" "EXIT 0" "  exit 0"
prrun "$T/ap2u.out" carry "$OLD" 0123456789abcdef0123456789abcdef01234567 --restack
has "$T/ap2u.out" "UNREAD " "pr carry --restack: a head git cannot read is unread, never a different patch"
has "$T/ap2u.out" "EXIT 2" "  exit 2"
# ci-churn S1: a round's question is only what its own change touched, main's commits aside (finish judges those)
prrun "$T/cp1.out" carry-paths "$OLD" "$NEW2"
check "$(grep -v '^EXIT' "$T/cp1.out")" "" "pr carry-paths: the same patch rebased over main's change to its module: no path"
has "$T/cp1.out" "EXIT 0" "  exit 0"
git -C "$R" checkout -q -b cp2 "$NEW2"; printf 'c\n' > "$R/modules/m/code.sh"; mkdir -p "$R/docs"; printf 'd\n' > "$R/docs/n.md"
printf -- '- a line\n' > "$R/TODO.md"; git -C "$R" add -A; git -C "$R" commit -qm "m: code again"
CP2=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q --detach
prrun "$T/cp2.out" carry-paths "$OLD" "$CP2"
check "$(grep -v '^EXIT' "$T/cp2.out" | tr '\n' ' ')" "TODO.md docs/n.md modules/m/code.sh " \
  "pr carry-paths: a round's own change, list files and docs included, one path a line"
prrun "$T/cp3.out" carry-paths 0000000000000000000000000000000000000001 "$CP2"
has "$T/cp3.out" "EXIT 1" "pr carry-paths: a head not here: exit 1, the round runs its scope"
# the lists aside on main's side: a release line in the module's CHANGELOG ran with nothing
printf '## Unreleased\n\n- m: a line\n' > "$W/modules/m/CHANGELOG.md"; main_commit "m: changelog"
git -C "$R" fetch -q origin; git -C "$R" checkout -q -b ap3 "$NEW2"; git -C "$R" rebase -q origin/main
NEW3=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q --detach
prrun "$T/ap3.out" carry "$NEW2" "$NEW3"
has "$T/ap3.out" "CARRY the patch is ${NEW2:0:8}'s" "pr carry: main changed only the module's CHANGELOG: carried"
# a module declaring the patch's module runs its code: helm's suite drives keel's
mkdir -p "$W/modules/h/.claude-plugin"; printf '{"name": "h", "dependencies": ["m"]}\n' > "$W/modules/h/.claude-plugin/plugin.json"
printf 'h\n' > "$W/modules/h/test.sh"; main_commit "h: a suite on m"
git -C "$R" fetch -q origin; git -C "$R" checkout -q -b ap4 "$NEW3"; git -C "$R" rebase -q origin/main
NEW4=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q --detach
prrun "$T/ap4.out" carry "$NEW3" "$NEW4"
has "$T/ap4.out" "in modules/h/, which declares the patch's m: the two never ran together" \
  "pr carry: main changed a module that declares the patch's: runs"
has "$T/ap4.out" "EXIT 1" "  exit 1"
# the CI runs beside every module
mkdir -p "$W/.github/workflows"; printf 'on: push\n' > "$W/.github/workflows/c.yml"; main_commit "CI: a workflow"
git -C "$R" fetch -q origin; git -C "$R" checkout -q -b ap5 "$NEW4"; git -C "$R" rebase -q origin/main
NEW5=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q --detach
prrun "$T/ap5.out" carry "$NEW4" "$NEW5"
has "$T/ap5.out" "RUN main changed .github/workflows/c.yml since" "pr carry: main changed the CI: runs"
# a doc no module names still carries; a script under docs/ a module's file names is read beside it
mkdir -p "$W/docs"; printf '# free\n' > "$W/docs/free.md"; main_commit "docs: free"
git -C "$R" fetch -q origin; git -C "$R" checkout -q -b ap7 "$NEW5"; git -C "$R" rebase -q origin/main
NEW7=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q --detach
prrun "$T/ap7.out" carry "$NEW5" "$NEW7"
has "$T/ap7.out" "CARRY the patch is ${NEW5:0:8}'s" "pr carry: main changed a doc no module names: carried"
printf 'python3 docs/run.py\n' > "$W/modules/n/x.sh"; printf 'print(1)\n' > "$W/docs/run.py"; main_commit "n: runs docs/run.py"
git -C "$R" fetch -q origin; git -C "$R" checkout -q -b ap8 "$NEW7"; git -C "$R" rebase -q origin/main
NEW8=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q --detach
prrun "$T/ap8.out" carry "$NEW7" "$NEW8"
has "$T/ap8.out" "RUN main changed docs/run.py since" "pr carry: main changed a script under docs/ a module names: runs"
has "$T/ap8.out" "a file a module names, read beside every module" "  …and says why"
# the lists aside on the patch's side: a branch that only adds a CHANGELOG line carries over main's code
branch claude/t/ap6; printf '\n- m: the branch\n' >> "$R/modules/m/CHANGELOG.md"; git -C "$R" commit -qam "m: changelog line"
ship claude/t/ap6; OLD6=$(tip claude/t/ap6)
git -C "$W" pull -q; printf 'c\n' > "$W/modules/m/code.sh"; main_commit "m: code again"
git -C "$R" fetch -q origin; git -C "$R" checkout -q -b ap6 "$OLD6"; git -C "$R" rebase -q origin/main
NEW6=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q --detach
prrun "$T/ap6.out" carry "$OLD6" "$NEW6"
has "$T/ap6.out" "CARRY the patch is ${OLD6:0:8}'s" "pr carry: a patch of the module's CHANGELOG alone: carried over main's code"

echo "== restack's own proof passes no apart: a DIRTY PR whose module main changed meanwhile is still restacked"
fresh ar
printf 'a\n' > "$R/modules/m/code.sh"; printf 't\n' > "$R/modules/m/test.sh"
git -C "$R" add -A; git -C "$R" commit -qm modules; git -C "$R" push -q origin main; git -C "$W" pull -q
branch claude/t/ar; printf '\n- [beta] **Beta** — the branch.\n' >> "$R/TODO.md"; printf 'b\n' > "$R/modules/m/code.sh"
git -C "$R" commit -qam "m: code, beta"; ship claude/t/ar
printf '\n- [delta] **Delta** — main.\n' >> "$W/TODO.md"; printf 't2\n' > "$W/modules/m/test.sh"; main_commit "m: test, delta"
OLD=$(tip claude/t/ar); pull 8 claude/t/ar "$OLD"
prrun "$T/ar.out" restack 8
has "$T/ar.out" "restacked — pushed ${OLD:0:8}" "restacked and pushed"
NEW=$(tip claude/t/ar)
prrun "$T/ar-carry.out" carry "$OLD" "$NEW"
has "$T/ar-carry.out" "RUN main changed modules/m/test.sh since" "  and CI's carry runs that push"

echo "== a DIRTY PR whose keel doc both sides edited apart: restacked, the doc text-merged"
fresh kd
printf 'docs/**/*.md merge=keel\n' >> "$R/.gitattributes"; mkdir -p "$R/docs"; printf '# Notes\n\nfirst\n\nmiddle\n\nlast\n' > "$R/docs/notes.md"
git -C "$R" add -A; git -C "$R" commit -qm "keel docs"; git -C "$R" push -q origin main
branch claude/t/kd; printf '\n- [beta] **Beta** — the branch.\n' >> "$R/TODO.md"
printf '# Notes\n\nwork first\n\nmiddle\n\nlast\n' > "$R/docs/notes.md"; git -C "$R" commit -qam "Branch: beta"; ship claude/t/kd
git -C "$W" pull -q; printf '\n- [delta] **Delta** — main.\n' >> "$W/TODO.md"
printf '# Notes\n\nfirst\n\nmiddle\n\nmain last\n' > "$W/docs/notes.md"; main_commit "TODO: delta"
OLD=$(tip claude/t/kd); pull 7 claude/t/kd "$OLD"
prrun "$T/kd.out" restack 7
has "$T/kd.out" "EXIT 0" "exit 0: merge=keel is no driven attribute"
check "$(git -C "$O" show "$(tip claude/t/kd):docs/notes.md" | grep -c -e 'work first' -e 'main last')" 2 "  the doc holds both sides"

echo "== a DIRTY PR whose ship step stamped the line beside a sibling's: keel's resolver settles it (ship-queue's fourth landing review)"
fresh ks
printf 'docs/**/*.md merge=keel\n' >> "$R/.gitattributes"; mkdir -p "$R/docs"
plan() {   # plan <S2 status> <S3 status> <done count>: a Course doc whose S2 and S3 sit on adjacent lines
  printf '# Fork — a ship (design, 2026-11-20)\n\nStatus: building — 0 of 0 decisions answered · action plan: %s of 4 steps done\n\n## Action plan — the steps\n\n' "$3"
  printf -- '- **S1 — the base** — t · session `sr-worker` | project `r` | — · after: — · lines: 300 · status: done 2026-11-20 claude/h/2026-11-20-fork-s1\n'
  printf -- '- **S2 — the left** — t · session `worker` | project `r` | — · after: S1 · lines: 300 · status: %s\n' "$1"
  printf -- '- **S3 — the right** — t · session `worker` | project `r` | — · after: S1 · lines: 300 · status: %s\n' "$2"
  printf -- '- **S4 — the join** — t · session `worker` | project `r` | — · after: S2, S3 · lines: 300 · status: not started\n'
}
plan "not started" "not started" 1 > "$R/docs/fork-2026-11-20.md"
git -C "$R" add -A; git -C "$R" commit -qm "a ship's doc"; git -C "$R" push -q origin main
branch claude/t/ks; plan "not started" "done 2026-11-21 claude/t/ks" 2 > "$R/docs/fork-2026-11-20.md"; printf 'x = 5\n' > "$R/code.py"
git -C "$R" commit -qam "S3"; ship claude/t/ks
git -C "$W" pull -q; plan "done 2026-11-21 claude/t/s2" "not started" 2 > "$W/docs/fork-2026-11-20.md"; main_commit "S2"
OLD=$(tip claude/t/ks); pull 7 claude/t/ks "$OLD"
prrun "$T/ks.out" restack 7
has "$T/ks.out" "EXIT 0" "exit 0"
has "$T/ks.out" "keel's resolver: docs/fork-2026-11-20.md" "  settled by keel's resolver, said"
NEW=$(tip claude/t/ks)
check "$([ "$NEW" != "$OLD" ] && echo moved || echo same)" moved "  pushed"
git -C "$O" show "$NEW:docs/fork-2026-11-20.md" > "$T/ks.doc"
has "$T/ks.doc" "status: done 2026-11-21 claude/t/s2" "  main's S2 stamp kept"
has "$T/ks.doc" "status: done 2026-11-21 claude/t/ks" "  the branch's S3 stamp kept"
has "$T/ks.doc" "action plan: 3 of 4 steps done" "  the Status line derived from the merged plan, never a side's 2"
prrun "$T/ks-carry.out" carry "$OLD" "$NEW"
has "$T/ks-carry.out" "RUN docs/fork-2026-11-20.md differs" "  pr carry (CI's) never carries it: the whole line runs on that push"
prrun "$T/ks-carry-r.out" carry "$OLD" "$NEW" --restack
has "$T/ks-carry-r.out" "CARRY the patch is ${OLD:0:8}'s" "  pr carry --restack reads keel's derived Status line aside, as restack's own proof"
has "$T/ks-carry-r.out" "EXIT 0" "  exit 0"
# the same doc where the branch also wrote another line main changed: keel cannot settle it, refused as before
fresh kx
printf 'docs/**/*.md merge=keel\n' >> "$R/.gitattributes"; mkdir -p "$R/docs"
plan "not started" "not started" 1 > "$R/docs/fork-2026-11-20.md"
git -C "$R" add -A; git -C "$R" commit -qm "a ship's doc"; git -C "$R" push -q origin main
branch claude/t/kx; plan "done 2026-11-21 claude/t/kx" "not started" 2 > "$R/docs/fork-2026-11-20.md"
git -C "$R" commit -qam "S2 here"; ship claude/t/kx
git -C "$W" pull -q; plan "blocked" "not started" 1 > "$W/docs/fork-2026-11-20.md"; main_commit "S2 there"
OLD=$(tip claude/t/kx); pull 7 claude/t/kx "$OLD"
prrun "$T/kx.out" restack 7
has "$T/kx.out" "conflicts under git's plain merge" "  one step both sides stamped differently: refused, never guessed"
check "$(tip claude/t/kx)" "$OLD" "  nothing pushed"

# a mode change keeps the blob id: the carry must still see it (the build review's probe)
printf '#!/bin/sh\n' > "$W/tool.sh"; chmod +x "$W/tool.sh"; main_commit "tool"
M1=$(git -C "$W" rev-parse HEAD); chmod -x "$W/tool.sh"; printf '\n- [eps] **Eps** — e.\n' >> "$W/TODO.md"
git -C "$W" add -A; git -C "$W" commit -qm "tool -x"; M2=$(git -C "$W" rev-parse HEAD); git -C "$W" push -q origin main
git -C "$R" fetch -q origin
prrun "$T/carry3.out" carry "$M1" "$M2" --base "$M1"
has "$T/carry3.out" "RUN tool.sh differs" "pr carry: a mode change with the same blob runs the whole line"
printf 'a\n' > "$W/run\"me.sh"; main_commit "quoted"; Q1=$(git -C "$W" rev-parse HEAD)
printf 'b\n' > "$W/run\"me.sh"; printf '\n- [zeta] **Zeta** — z.\n' >> "$W/TODO.md"; main_commit "quoted, changed"
Q2=$(git -C "$W" rev-parse HEAD); git -C "$R" fetch -q origin
prrun "$T/carry4.out" carry "$Q1" "$Q2" --base "$Q1"
has "$T/carry4.out" "RUN run\"me.sh differs" "pr carry: a change to a file whose name git quotes runs the whole line"

echo "== a PR holding a merge commit: refused (a rebase would drop the merge's own edit)"
fresh h
branch claude/t/h; printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"; git -C "$R" commit -qam "beta"
git -C "$W" pull -q; printf 'y = 1\n' > "$W/other.py"; main_commit "other"
git -C "$R" fetch -q origin; git -C "$R" merge -q --no-ff --no-commit origin/main > /dev/null 2>&1
printf 'x = 2  # fixed during the merge\n' > "$R/code.py"; git -C "$R" add -A; git -C "$R" commit -qm "Merge origin/main"
ship claude/t/h
git -C "$W" pull -q; printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
OLD=$(tip claude/t/h); pull 17 claude/t/h "$OLD"
prrun "$T/h.out" restack 17
has "$T/h.out" "holds 1 merge commit(s)" "a merge commit in the PR: refused"
has "$T/h.out" "EXIT 1" "  exit 1"
check "$(tip claude/t/h)" "$OLD" "  origin untouched"

echo "== a CHANGELOG release cut: the branch's line stays under Unreleased"
fresh b
branch claude/t/b
printf '# Changelog\n\n## Unreleased\n\n- branch line\n- base line\n' > "$R/modules/m/CHANGELOG.md"
git -C "$R" commit -qam "m: branch line"; ship claude/t/b
git -C "$W" pull -q; printf '# Changelog\n\n## 0.2.0\n\n- base line\n- main line\n' > "$W/modules/m/CHANGELOG.md"
main_commit "m: 0.2.0"
OLD=$(tip claude/t/b); pull 8 claude/t/b "$OLD"
prrun "$T/b.out" restack 8
has "$T/b.out" "EXIT 0" "exit 0, pushed"
NEW=$(tip claude/t/b)
git -C "$O" show "$NEW:modules/m/CHANGELOG.md" > "$T/b.md"
check "$(grep -m1 '^## ' "$T/b.md")" "## Unreleased" "Unreleased is the first heading again"
check "$(awk '/^## Unreleased/{u=1;next} /^## /{u=0} u && /^- /' "$T/b.md")" "- branch line" "  the branch's line under it"
check "$(awk '/^## 0.2.0/{u=1;next} /^## /{u=0} u && /^- /' "$T/b.md" | tr '\n' '|')" "- base line|- main line|" "  the release keeps main's lines"

echo "== a code conflict: refused, with a finding on the PR, once a tip"
fresh c
branch claude/t/c; printf 'x = 2\n' > "$R/code.py"; printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"
git -C "$R" commit -qam "Code: two"; ship claude/t/c
git -C "$W" pull -q; printf 'x = 9\n' > "$W/code.py"; printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "Code: nine"
OLD=$(tip claude/t/c); pull 9 claude/t/c "$OLD"
prrun "$T/c.out" restack 9
has "$T/c.out" "EXIT 1" "exit 1"
has "$T/c.out" "refused — a code conflict: code.py conflicts under git's plain merge" "names the code file"
has "$T/c.out" "COMMENT 9 **pr restack: not restacked.**" "the finding goes on the PR"
check "$(tip claude/t/c)" "$OLD" "origin's branch untouched"
prrun "$T/c2.out" restack 9
has "$T/c2.out" "EXIT 1" "the next pass refuses again"
lacks "$T/c2.out" "COMMENT" "  and says nothing more on the same tip"

echo "== after a restack, a later refusal on the new tip is still said; another login's PR and a running check: left"
fresh i
branch claude/t/i; printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"; printf 'x = 2\n' > "$R/code.py"
git -C "$R" commit -qam "beta"; ship claude/t/i
git -C "$W" pull -q; printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
OLD=$(tip claude/t/i); pull 18 claude/t/i "$OLD" false dirty someone-else
prrun "$T/i0.out" restack 18
has "$T/i0.out" "opened by someone-else, not this token's login" "another login's PR: left alone"
lacks "$T/i0.out" "COMMENT" "  nothing said on it"
check "$(tip claude/t/i)" "$OLD" "  its branch untouched"
printf '{"%s": "in_progress"}' "$OLD" > "$T/checks.json"; pull 18 claude/t/i "$OLD"
prrun "$T/i1.out" restack 18
has "$T/i1.out" "not now — the required check \`check\` is still running" "a head whose check runs: not now (a push would cancel it)"
has "$T/i1.out" "EXIT 2" "  exit 2"
check "$(tip claude/t/i)" "$OLD" "  origin untouched"
pull 18 claude/t/i "$OLD" false dirty me hold; rm -f "$T/checks.json"
prrun "$T/i1h.out" restack 18
has "$T/i1h.out" "labelled \`hold\`, it waits for the owner's tap: left alone" "a PR labelled hold: left alone (the finish review)"
lacks "$T/i1h.out" "COMMENT" "  nothing said on it"
check "$(tip claude/t/i)" "$OLD" "  its head untouched"
prrun "$T/i1ha.out" restack --all
lacks "$T/i1ha.out" "#18" "  --all passes it by unsaid"
check "$(tip claude/t/i)" "$OLD" "  still untouched"
pull 18 claude/t/i "$OLD" false dirty me lander-hold
prrun "$T/i1lh.out" restack 18
has "$T/i1lh.out" "labelled \`lander-hold\`, it waits for a lander road: left alone" "a DIRTY PR labelled lander-hold: spared (ci-linux-scope S5)"
lacks "$T/i1lh.out" "COMMENT" "  nothing said on it"
check "$(tip claude/t/i)" "$OLD" "  its head untouched"
prrun "$T/i1lha.out" restack --all
lacks "$T/i1lha.out" "#18" "  --all passes lander-hold by unsaid"
check "$(tip claude/t/i)" "$OLD" "  still untouched"
pull 18 claude/t/i "$OLD"
printf '{"%s": "failure"}' "$OLD" > "$T/checks.json"
prrun "$T/i1b.out" restack 18
has "$T/i1b.out" "red (check): when its run was made cannot be read, and no Actions run to rerun" "a red required check, no start, no run: left"
check "$(tip claude/t/i)" "$OLD" "  origin untouched"
printf '{"%s": "automerge-red"}' "$OLD" > "$T/checks.json"
prrun "$T/i2.out" restack 18
rm -f "$T/checks.json"
has "$T/i2.out" "restacked" "its required check green, a red automerge run beside it: restacked"
NEW=$(tip claude/t/i)
git -C "$W" pull -q; printf 'x = 7\n' > "$W/code.py"; main_commit "Code: seven"
git -C "$R" fetch -q origin; pull 18 claude/t/i "$NEW"
prrun "$T/i3.out" restack 18
has "$T/i3.out" "COMMENT 18 **pr restack: not restacked.**" "a later refusal on the restacked tip is said (the push's own comment is no finding)"

echo "== a head no workflow ever ran on (pushed into a conflict): restacked, not held for good"
fresh n
branch claude/t/n; printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"; git -C "$R" commit -qam "beta"; ship claude/t/n
git -C "$W" pull -q; printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
OLD=$(tip claude/t/n); pull 19 claude/t/n "$OLD"; printf '{"%s": "none"}' "$OLD" > "$T/checks.json"
prrun "$T/n.out" restack 19
has "$T/n.out" "restacked" "no check run and no status on the head: restacked"
[ "$(tip claude/t/n)" != "$OLD" ] && echo "  ok   pushed" || { echo "  FAIL pushed"; fails=$((fails+1)); }
rm -f "$T/checks.json"

echo "== not a claude/* branch, a draft, a clean PR: left alone"
fresh d
git -C "$R" checkout -q -b feature/x origin/main; printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"
git -C "$R" commit -qam "beta"; ship feature/x
git -C "$W" pull -q; printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
OLD=$(tip feature/x); pull 10 feature/x "$OLD"
prrun "$T/d.out" restack 10
has "$T/d.out" "EXIT 1" "a non-claude/* branch: exit 1"
has "$T/d.out" "is not a claude/* branch: left alone" "  says why"
lacks "$T/d.out" "COMMENT" "  says nothing on someone else's PR"
check "$(tip feature/x)" "$OLD" "  its branch untouched"
git -C "$O" branch -q claude/t/d "$OLD"
pull 11 claude/t/d "$OLD" true
prrun "$T/d2.out" restack 11
has "$T/d2.out" "a draft: \`/finish\` curates and readies it" "a draft is /finish's"
pull 12 claude/t/d "$OLD" false clean
prrun "$T/d3.out" restack 12
has "$T/d3.out" "nothing to do (GitHub says clean)" "a clean PR: nothing to do"
has "$T/d3.out" "EXIT 0" "  exit 0"

echo "== the lease, the local branch, a list conflict list-merge cannot settle, --dry-run, --all"
fresh e
branch claude/t/e; printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"; git -C "$R" commit -qam "beta"; ship claude/t/e
git -C "$W" pull -q; printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
OLD=$(tip claude/t/e)
pull 13 claude/t/e "$(git -C "$R" rev-parse origin/main)"   # GitHub's head is not origin's tip
prrun "$T/e.out" restack 13
has "$T/e.out" "EXIT 2" "a head origin no longer has: not now, exit 2"
lacks "$T/e.out" "COMMENT" "  nothing said"
pull 13 claude/t/e "$OLD"
prrun "$T/e1.out" restack 13 --dry-run
has "$T/e1.out" "would push ${OLD:0:8}" "--dry-run says what it would push"
check "$(tip claude/t/e)" "$OLD" "  and pushes nothing"
lacks "$T/e1.out" "COMMENT" "  nor comments"
git -C "$R" checkout -q claude/t/e; printf 'y = 1\n' > "$R/more.py"; git -C "$R" add -A; git -C "$R" commit -qm "more"
git -C "$R" checkout -q --detach
prrun "$T/e2.out" restack 13
has "$T/e2.out" "holds commits the PR's head lacks" "a local branch past the head: refused"
check "$(tip claude/t/e)" "$OLD" "  origin untouched"
git -C "$R" update-ref refs/heads/claude/t/e "$OLD"
# the same item edited on both sides: list-merge's conflict stops the rebase
branch claude/t/f
sed -i.bak 's/a\.$/a, the branch./' "$R/TODO.md" && rm -f "$R/TODO.md.bak"; git -C "$R" commit -qam "alpha, branch"; ship claude/t/f
git -C "$W" pull -q; sed -i.bak 's/a\.$/a, main./' "$W/TODO.md" && rm -f "$W/TODO.md.bak"; main_commit "alpha, main"
FOLD=$(tip claude/t/f); pull 14 claude/t/f "$FOLD"
prrun "$T/f.out" restack 14
has "$T/f.out" "the rebase onto origin/main stopped in TODO.md" "one item edited on both sides: the rebase stops, refused"
check "$(tip claude/t/f)" "$FOLD" "  origin untouched"
check "$(git -C "$R" worktree list | wc -l | tr -d ' ')" 1 "  the scratch worktree is gone after a stopped rebase"
pull 15 feature/z "$FOLD"
# another team's repo (`"merge": "theirs"`): its dirty, unlabelled PR waits for that team, never rewritten or commented on
printf '{"repos": {"g": {"github": "O/R", "merge": "theirs"}}}' > "$T/theirs.json"; printf '{torn' > "$T/theirs-torn.json"
SAID=$(cat "$T/comments.json" 2>/dev/null)
CLAUDE_REPOS_JSON="$T/theirs.json" prrun "$T/th.out" restack --all
lacks "$T/th.out" "#1" "another team's repo: --all passes its PRs by unsaid"
CLAUDE_REPOS_JSON="$T/theirs.json" prrun "$T/th1.out" restack 13
has "$T/th1.out" "#13: nothing to do (o/r is another team's repo)" "  and by number it is left alone"
CLAUDE_REPOS_JSON="$T/theirs-torn.json" prrun "$T/th2.out" restack 13
has "$T/th2.out" "#13: not now" "  a registry that does not parse: not now"
check "$(tip claude/t/e) $(cat "$T/comments.json" 2>/dev/null)" "$OLD $SAID" "  no push and no comment"
prrun "$T/all.out" restack --all
has "$T/all.out" "#13 claude/t/e: restacked" "--all restacks the dirty claude/* PR"
has "$T/all.out" "#14 claude/t/f: refused" "  and reports the one it refuses"
lacks "$T/all.out" "feature/z" "  and never looks at another branch's PR"

echo "== no list-merge driver in this clone: not judged"
fresh g
git -C "$R" config --unset merge.union.driver
branch claude/t/g; printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"; git -C "$R" commit -qam "beta"; ship claude/t/g
git -C "$W" pull -q; printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
OLD=$(tip claude/t/g); pull 16 claude/t/g "$OLD"
prrun "$T/g.out" restack 16
has "$T/g.out" "merge.union.driver or merge.traps.driver is not list-merge" "a clone without the driver: refused to judge"
has "$T/g.out" "EXIT 2" "  exit 2, nothing said"
check "$(tip claude/t/g)" "$OLD" "  origin untouched"

echo "== #434's shape: DIRTY on a CHANGELOG line, a README hunk each side git merges clean: restacked, carried"
fresh k
branch claude/t/k
printf '# Changelog\n\n## Unreleased\n\n- base line\n- branch line\n' > "$R/modules/m/CHANGELOG.md"
sed -i.bak 's/^r10$/r10, the branch/' "$R/README.md" && rm -f "$R/README.md.bak"
git -C "$R" commit -qam "m: branch line, README"; ship claude/t/k
git -C "$W" pull -q; printf '# Changelog\n\n## Unreleased\n\n- base line\n- main line\n' > "$W/modules/m/CHANGELOG.md"
sed -i.bak 's/^r2$/r2, main/' "$W/README.md" && rm -f "$W/README.md.bak"; main_commit "m: main line, README"
OLD=$(tip claude/t/k); pull 20 claude/t/k "$OLD"
prrun "$T/k.out" restack 20
has "$T/k.out" "EXIT 0" "exit 0"
has "$T/k.out" "restacked — pushed ${OLD:0:8}" "  pushed"
has "$T/k.out" "list-merge: modules/m/CHANGELOG.md; git's plain merge: README.md" "  says which merge took which path"
NEW=$(tip claude/t/k)
check "$(git -C "$O" show "$NEW:README.md" | sed -n '2p;10p' | tr '\n' '|')" "r2, main|r10, the branch|" "  README.md holds both hunks"
check "$(git -C "$O" show "$NEW:modules/m/CHANGELOG.md" | grep -c '^- ')" 3 "  CHANGELOG.md holds base, branch and main lines"
prrun "$T/k2.out" carry "$OLD" "$NEW"
has "$T/k2.out" "CARRY the patch is ${OLD:0:8}'s, list files aside (modules/m/CHANGELOG.md); README.md by its own lines" "pr carry: carried, README.md judged by its lines"

echo "== the same with README hunks that overlap: refused, with a finding"
fresh l
branch claude/t/l
printf '# Changelog\n\n## Unreleased\n\n- base line\n- branch line\n' > "$R/modules/m/CHANGELOG.md"
sed -i.bak 's/^r5$/r5, the branch/' "$R/README.md" && rm -f "$R/README.md.bak"
git -C "$R" commit -qam "m: branch line, README"; ship claude/t/l
git -C "$W" pull -q; printf '# Changelog\n\n## Unreleased\n\n- base line\n- main line\n' > "$W/modules/m/CHANGELOG.md"
sed -i.bak 's/^r5$/r5, main/' "$W/README.md" && rm -f "$W/README.md.bak"; main_commit "m: main line, README"
OLD=$(tip claude/t/l); pull 21 claude/t/l "$OLD"
prrun "$T/l.out" restack 21
has "$T/l.out" "EXIT 1" "exit 1"
has "$T/l.out" "refused — a code conflict: README.md conflicts under git's plain merge" "  names README.md"
lacks "$T/l.out" "CHANGELOG.md conflicts" "  not the list file"
has "$T/l.out" "COMMENT 21 **pr restack: not restacked.**" "  the finding goes on the PR"
check "$(tip claude/t/l)" "$OLD" "  origin untouched"
check "$(git -C "$R" worktree list | wc -l | tr -d ' ')" 1 "  the scratch worktree is gone"

echo "== a both-sides path under a merge driver GitHub never runs: refused before the rebase"
fresh q
printf 'TODO.md merge=union\nCHANGELOG.md merge=union\nREADME.md merge=union\n' > "$W/.gitattributes"; git -C "$W" pull -q; main_commit "attrs"
git -C "$R" fetch -q origin
branch claude/t/q; sed -i.bak 's/^r10$/r10, b/' "$R/README.md" && rm -f "$R/README.md.bak"
printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"; git -C "$R" commit -qam "b"; ship claude/t/q
git -C "$W" pull -q; sed -i.bak 's/^r2$/r2, m/' "$W/README.md" && rm -f "$W/README.md.bak"
printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "m"
OLD=$(tip claude/t/q); pull 22 claude/t/q "$OLD"
prrun "$T/q.out" restack 22
has "$T/q.out" "README.md (merge=union) changed on both sides, with a merge attribute git's plain merge does not have" "a union README: refused"
check "$(tip claude/t/q)" "$OLD" "  origin untouched"

echo "== the carry: a context-only shift in code carries; a changed line, a space, a moved line do not"
fresh s
printf 'def a():\n    pass\n\n\ndef b():\n    return 1\n' > "$W/lib.py"; git -C "$W" pull -q; main_commit "lib"
git -C "$R" fetch -q origin
branch claude/t/s; sed -i.bak 's/return 1/return 2/' "$R/lib.py" && rm -f "$R/lib.py.bak"
printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"; git -C "$R" commit -qam "lib: two"; ship claude/t/s
git -C "$W" pull -q; printf 'import os\n\n\n' | cat - "$W/lib.py" > "$W/lib.new" && mv "$W/lib.new" "$W/lib.py"
printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "lib: import"
OLD=$(tip claude/t/s); pull 23 claude/t/s "$OLD"
prrun "$T/s.out" restack 23
has "$T/s.out" "restacked — pushed ${OLD:0:8}" "a code hunk whose context main moved: restacked"
NEW=$(tip claude/t/s)
check "$(git -C "$O" show "$NEW:lib.py" | sed -n '1p;9p' | tr '\n' '|')" "import os|    return 2|" "  main's import and the branch's line"
prrun "$T/s1.out" carry "$OLD" "$NEW"
has "$T/s1.out" "CARRY" "  pr carry: carried"
has "$T/s1.out" "lib.py by its own lines" "  lib.py judged by its lines"
# the same commit replayed, its added line changed (an amend keeps author, date and message)
git -C "$R" checkout -q --detach "$NEW"; sed -i.bak 's/return 2/return 3/' "$R/lib.py" && rm -f "$R/lib.py.bak"
git -C "$R" commit -qa --amend --no-edit; A1=$(git -C "$R" rev-parse HEAD)
prrun "$T/s2.out" carry "$OLD" "$A1"
has "$T/s2.out" "RUN lib.py differs between the two patches (its added or removed lines)" "a non-list file whose added line changed: no carry"
git -C "$R" checkout -q --detach "$NEW"; sed -i.bak 's/return 2/return 2 /' "$R/lib.py" && rm -f "$R/lib.py.bak"
git -C "$R" commit -qa --amend --no-edit; A2=$(git -C "$R" rev-parse HEAD)
prrun "$T/s3.out" carry "$OLD" "$A2"
has "$T/s3.out" "RUN lib.py differs" "  a space added inside the line: no carry (never patch-id)"
git -C "$R" checkout -q --detach "$NEW"
python3 - "$R/lib.py" <<'PY'
import sys
p = sys.argv[1]; t = open(p).read()
t = t.replace("    return 2\n", "    return 1\n").replace("    pass\n", "    return 2\n")
open(p, "w").write(t)
PY
git -C "$R" commit -qam "lib: the line in a()"; A3=$(git -C "$R" rev-parse HEAD)
prrun "$T/s4.out" carry "$OLD" "$A3"
has "$T/s4.out" "RUN lib.py differs between the two patches" "  a later commit that moves the change: no carry"
git -C "$R" checkout -q --detach

echo "== the allowlist is a list file: DIRTY on it, restacked by the set merge, carried"
fresh u
mkdir -p "$W/.helloworld"; printf 'a.txt\nm.txt\n' > "$W/.helloworld/allowlist.txt"
printf 'TODO.md merge=union\nCHANGELOG.md merge=union\n.helloworld/allowlist.txt merge=union\n' > "$W/.gitattributes"
git -C "$W" pull -q; main_commit "allowlist"; git -C "$R" fetch -q origin
branch claude/t/u; printf 'a.txt\nb.txt\nm.txt\n' > "$R/.helloworld/allowlist.txt"
printf 'b\n' > "$R/b.txt"; git -C "$R" add -A; git -C "$R" commit -qm "b"; ship claude/t/u
git -C "$W" pull -q; printf 'a.txt\nc.txt\nm.txt\n' > "$W/.helloworld/allowlist.txt"
printf 'c\n' > "$W/c.txt"; main_commit "c"
OLD=$(tip claude/t/u); pull 24 claude/t/u "$OLD"
prrun "$T/u.out" restack 24
has "$T/u.out" "restacked — pushed ${OLD:0:8}" "DIRTY on the allowlist: restacked"
has "$T/u.out" "list-merge: .helloworld/allowlist.txt" "  as a list file"
NEW=$(tip claude/t/u)
check "$(git -C "$O" show "$NEW:.helloworld/allowlist.txt" | sort | tr '\n' ' ')" "a.txt b.txt c.txt m.txt " "  both new lines kept"
prrun "$T/u1.out" carry "$OLD" "$NEW"
has "$T/u1.out" ".helloworld/allowlist.txt by its own lines" "  pr carry: judged by its lines, carried"

echo "== traps-only conflicts restack by item; CI still runs"
for folder in .claude/rules docs/traps; do
  fresh "traps-${folder##*/}"
  p="$folder/traps-example.md"
  mkdir -p "$W/$folder"
  printf '# Traps\n\n- Base rule.\n' > "$W/$p"
  printf 'docs/**/*.md merge=keel\n.claude/rules/traps-*.md merge=traps\ndocs/traps/traps-*.md merge=traps\n' >> "$W/.gitattributes"
  main_commit "Traps base"; git -C "$R" fetch -q origin
  "$LM" install "$R" --here >/dev/null   # drop the old docs info/attributes rule main now overrides
  branch claude/t/traps
  printf '%s\n' '- Branch rule.' >> "$R/$p"
  git -C "$R" commit -qam "Branch rule"; ship claude/t/traps
  printf '%s\n' '- Main rule.' >> "$W/$p"; main_commit "Main rule"
  OLD=$(tip claude/t/traps); pull 70 claude/t/traps "$OLD"
  prrun "$T/traps.out" restack 70
  has "$T/traps.out" "restacked — pushed ${OLD:0:8}" "$folder: traps-only conflict restacked"
  NEW=$(tip claude/t/traps)
  check "$(git -C "$O" show "$NEW:$p" | grep -c '^- ')" 3 "  both added rules survive"
  prrun "$T/traps-carry.out" carry "$OLD" "$NEW"
  has "$T/traps-carry.out" "RUN $p differs" "  CI's plain-merge proof runs the check"
  prrun "$T/traps-proof.out" carry "$OLD" "$NEW" --restack
  has "$T/traps-proof.out" "$p by its own lines" "  restack's proof compares every changed line"
  git -C "$R" checkout -q --detach "$NEW"
  printf '\n- Another unapproved rule.\n' >> "$R/$p"
  git -C "$R" commit -qam "Changed patch"; ALTERED=$(git -C "$R" rev-parse HEAD)
  prrun "$T/traps-altered.out" carry "$OLD" "$ALTERED" --restack
  has "$T/traps-altered.out" "RUN $p differs" "  an extra rule fails restack's proof too"
done
fresh traps-two-edits
p=.claude/rules/traps-example.md
mkdir -p "$W/.claude/rules"
printf '# Traps\n\n- Base rule.\n' > "$W/$p"
printf '.claude/rules/traps-*.md merge=traps\n' >> "$W/.gitattributes"
main_commit "Traps base"; git -C "$R" fetch -q origin
branch claude/t/traps2
printf '# Traps\n\n- Base rule, as the branch says.\n' > "$R/$p"
git -C "$R" commit -qam "Branch edit"; ship claude/t/traps2
printf '# Traps\n\n- Base rule, never as the branch says.\n' > "$W/$p"; main_commit "Main edit"
OLD=$(tip claude/t/traps2); pull 71 claude/t/traps2 "$OLD"
prrun "$T/traps2.out" restack 71
has "$T/traps2.out" "stopped in $p" "two edits of one rule: the restack stops in the traps file"
check "$(tip claude/t/traps2)" "$OLD" "  and pushes nothing"

echo "== red on a base main has moved past: restacked to a new tip, never a rerun; then a rerun, once"
fresh v
branch claude/t/v; printf 'x = 2\n' > "$R/code.py"; git -C "$R" commit -qam "x"; ship claude/t/v
git -C "$W" pull -q; printf 'y = 1\n' > "$W/other.py"; main_commit "other: the fix"
OLD=$(tip claude/t/v); pull 25 claude/t/v "$OLD" false blocked
printf '{"%s": {"conclusion": "failure", "started": "2000-01-01T00:00:00Z", "created": "2000-01-01T00:00:00Z", "run": 77}}' "$OLD" > "$T/checks.json"
prrun "$T/v.out" restack 25
has "$T/v.out" "EXIT 0" "exit 0"
has "$T/v.out" "restacked — its required check (check) failed on a base main has since moved past" "  restacked"
lacks "$T/v.out" "RERUN" "  never a rerun"
NEW=$(tip claude/t/v)
[ "$NEW" != "$OLD" ]; check "$?" 0 "  a new tip"
git -C "$O" merge-base --is-ancestor main "$NEW"; check "$?" 0 "  onto main's tip"
has "$T/v.out" "COMMENT 25 **pr restack:** its required check (check) failed on a base main has since moved past" "  the PR is told (before the push)"
prrun "$T/v0.out" carry "$OLD" "$NEW"
has "$T/v0.out" "CARRY" "  (pr carry would carry, but check.yml carries only a green)"
# red again on the tip the red road made, main not moved since: its failed jobs rerun, once
git -C "$R" fetch -q origin; pull 25 claude/t/v "$NEW" false blocked
printf '{"%s": {"conclusion": "failure", "started": "2999-01-01T00:00:00Z", "created": "2999-01-01T00:00:00Z", "run": 78}}' "$NEW" > "$T/checks.json"
prrun "$T/v1.out" restack 25
has "$T/v1.out" "RERUN 78" "red after main last moved: its failed jobs rerun"
has "$T/v1.out" "rerun — the failed jobs of run 78 (check): its run was made after main last moved" "  says so"
check "$(tip claude/t/v)" "$NEW" "  the tip stays"
prrun "$T/v2.out" restack 25
lacks "$T/v2.out" "RERUN" "  once a run"
has "$T/v2.out" "after its rerun was asked: its own fix comes first" "  then the red is the PR's own"
# a red run someone else reran already (run_attempt 2, no mark): never rerun, and marked spent on the PR so
# autofinish's restack verdict stops counting it as a move
printf '{"%s": {"conclusion": "failure", "started": "2999-01-01T00:00:00Z", "created": "2999-01-01T00:00:00Z", "run": 80}}' "$NEW" > "$T/checks.json"
printf '{"80": 2}' > "$T/attempts.json"
prrun "$T/v2a.out" restack 25
lacks "$T/v2a.out" "RERUN 80" "a red run at run_attempt 2: never rerun"
has "$T/v2a.out" "run_attempt > 1" "  says why"
has "$T/comments.json" "<!-- pr-restack rerun=80 -->" "  marked spent with restack's own mark"
has "$T/v2a.out" "run 80 was rerun already (run_attempt > 1)" "  the PR is told no rerun is asked"
prrun "$T/v2b.out" restack 25
lacks "$T/v2b.out" "COMMENT" "  the next sweep posts nothing more"
rm -f "$T/attempts.json"
# main moves again: the tip the red road made is never red-restacked again
git -C "$W" pull -q; printf 'z = 1\n' > "$W/more.py"; main_commit "more"
printf '{"%s": {"conclusion": "failure", "started": "2000-01-01T00:00:00Z", "created": "2000-01-01T00:00:00Z", "run": 79}}' "$NEW" > "$T/checks.json"
prrun "$T/v3.out" restack 25
check "$(tip claude/t/v)" "$NEW" "a red-restacked tip, main moved again: not restacked again"
lacks "$T/v3.out" "RERUN" "  nor its stale run rerun (it would replay the merge main moved past)"
has "$T/v3.out" "on a tip a red restack made already: its own fix comes first" "  it says why"

echo "== red: a hand rerun after main's fix still tests the old merge: restacked by the run's creation, not the attempt's start"
fresh w
branch claude/t/w; printf 'x = 2\n' > "$R/code.py"; git -C "$R" commit -qam "x"; ship claude/t/w
git -C "$W" pull -q; printf 'y = 1\n' > "$W/other.py"; main_commit "other: the fix"
OLD=$(tip claude/t/w); pull 26 claude/t/w "$OLD" false blocked
printf '{"%s": {"conclusion": "failure", "started": "2999-01-01T00:00:00Z", "created": "2000-01-01T00:00:00Z", "run": 80}}' "$OLD" > "$T/checks.json"
prrun "$T/w.out" restack 26
has "$T/w.out" "restacked — its required check (check) failed on a base main has since moved past" "attempt started after, run made before main moved: restacked"
lacks "$T/w.out" "RERUN" "  never a rerun"
[ "$(tip claude/t/w)" != "$OLD" ] && echo "  ok   a new tip" || { echo "  FAIL a new tip"; fails=$((fails+1)); }
# a rerun GitHub refuses: said on the PR, never asked again, never read as done
NEW=$(tip claude/t/w); git -C "$R" fetch -q origin; pull 26 claude/t/w "$NEW" false blocked
printf '{"%s": {"conclusion": "failure", "started": "2999-01-01T00:00:00Z", "created": "2999-01-01T00:00:00Z", "run": 81}}' "$NEW" > "$T/checks.json"
touch "$T/rerun-refused"
prrun "$T/w1.out" restack 26
has "$T/w1.out" "the rerun of run 81 was refused (HTTP 403); said on the PR, not asked again" "a refused rerun: said"
has "$T/w1.out" "COMMENT 26 **pr restack:** GitHub refused the rerun of run 81" "  on the PR too"
has "$T/w1.out" "EXIT 1" "  exit 1"
prrun "$T/w2.out" restack 26
lacks "$T/w2.out" "RERUN" "  not asked again"
rm -f "$T/rerun-refused" "$T/checks.json"

echo "== red, no path changed on both sides, a pick that stops on code: refused as a conflict, never a KeyError (ship-queue's fifth landing review)"
fresh rk
branch claude/t/rk; printf 'x = 2\n' > "$R/code.py"; git -C "$R" commit -qam "x"
printf 'x = 1\n' > "$R/code.py"; printf 'g = 1\n' > "$R/g.py"; git -C "$R" add -A; git -C "$R" commit -qm "x back, g"; ship claude/t/rk
git -C "$W" pull -q; printf 'x = 3\n' > "$W/code.py"; main_commit "x three"
OLD=$(tip claude/t/rk); pull 32 claude/t/rk "$OLD" false blocked
printf '{"%s": {"conclusion": "failure", "started": "2000-01-01T00:00:00Z", "created": "2000-01-01T00:00:00Z", "run": 96}}' "$OLD" > "$T/checks.json"
prrun "$T/rk.out" restack 32
lacks "$T/rk.out" "Traceback" "  no traceback"
has "$T/rk.out" "conflicts under git's plain merge" "  the code conflict said, as main says it"
check "$(tip claude/t/rk)" "$OLD" "  nothing pushed"
rm -f "$T/checks.json"

echo "== red: a running required check, a cancelled run, an unreadable run, a push that fails: no push, no loop"
fresh rr
branch claude/t/rr; printf 'x = 2\n' > "$R/code.py"; git -C "$R" commit -qam "x"; ship claude/t/rr
git -C "$W" pull -q; printf 'y = 1\n' > "$W/other.py"; main_commit "other"
OLD=$(tip claude/t/rr); pull 30 claude/t/rr "$OLD" false blocked
printf '["check", "ci/circleci: check-linux"]' > "$T/contexts.json"
printf '{"%s": [{"context": "ci/circleci: check-linux", "state": "pending"}]}' "$OLD" > "$T/statuses.json"
printf '{"%s": {"conclusion": "failure", "started": "2000-01-01T00:00:00Z", "created": "2000-01-01T00:00:00Z", "run": 90}}' "$OLD" > "$T/checks.json"
prrun "$T/rr1.out" restack 30
has "$T/rr1.out" "nothing to do" "check red, check-linux still running: nothing yet (a push would cancel it)"
check "$(tip claude/t/rr)" "$OLD" "  origin untouched"
rm -f "$T/contexts.json" "$T/statuses.json"
printf '{"%s": {"conclusion": "cancelled", "started": "2000-01-01T00:00:00Z", "created": "2000-01-01T00:00:00Z", "run": 91}}' "$OLD" > "$T/checks.json"
prrun "$T/rr2.out" restack 30
lacks "$T/rr2.out" "RERUN" "a cancelled run: never rerun"
check "$(tip claude/t/rr)" "$OLD" "  nor restacked"
printf '{"%s": {"conclusion": "failure", "started": "2000-01-01T00:00:00Z", "run": 92}}' "$OLD" > "$T/checks.json"
prrun "$T/rr3.out" restack 30
has "$T/rr3.out" "not now — a red run's making could not be read" "a run whose making will not read: not now, never the attempt's start"
has "$T/rr3.out" "EXIT 2" "  exit 2"
printf '{"%s": {"conclusion": "failure", "started": "2000-01-01T00:00:00Z", "created": "2000-01-01T00:00:00Z", "run": 93}}' "$OLD" > "$T/checks.json"
GD="$R/.git"; printf '#!/bin/sh\necho "guard: refused" >&2\nexit 1\n' > "$GD/hooks/pre-push"; chmod +x "$GD/hooks/pre-push"
prrun "$T/rr4.out" restack 30
has "$T/rr4.out" "the push was refused" "a push the guard refuses: not pushed"
check "$(grep -c 'pushing as' "$T/rr4.out")" 1 "  one mark comment"
prrun "$T/rr5.out" restack 30
has "$T/rr5.out" "a red restack of this tip was tried already" "the next pass: tried already"
lacks "$T/rr5.out" "COMMENT" "  no comment a tick"
rm -f "$GD/hooks/pre-push" "$T/checks.json"

echo "== red on a head-tested status: judged by the fork; its rerun running: nothing; no driver needed"
fresh hs
branch claude/t/hs; printf 'x = 2\n' > "$R/code.py"; git -C "$R" commit -qam "x"; ship claude/t/hs
git -C "$W" pull -q; printf 'y = 1\n' > "$W/other.py"; main_commit "the Linux fix"
git -C "$R" config --unset merge.union.driver   # a red PR with no list file needs no driver
OLD=$(tip claude/t/hs); pull 31 claude/t/hs "$OLD" false blocked
printf '["check", "ci/circleci: check-linux"]' > "$T/contexts.json"
printf '{"%s": [{"context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://github.com/o/r/actions/runs/95"}]}' "$OLD" > "$T/statuses.json"
printf '{"x": {"run": 95, "created": "2999-01-01T00:00:00Z", "run_status": "in_progress"}}' > "$T/status-runs.json"
prrun "$T/hs1.out" restack 31
has "$T/hs1.out" "nothing to do" "check-linux red, its rerun running: nothing (a push would cancel it)"
check "$(tip claude/t/hs)" "$OLD" "  origin untouched"
printf '{"x": {"run": 95, "created": "2999-01-01T00:00:00Z"}}' > "$T/status-runs.json"
prrun "$T/hs2.out" restack 31
has "$T/hs2.out" "restacked — its required check (ci/circleci: check-linux) failed on a base main has since moved past" "a head-tested red on a head behind main, run made after main landed: restacked, never rerun"
lacks "$T/hs2.out" "RERUN" "  no rerun"
lacks "$T/hs2.out" "merge.union.driver" "  no driver asked for"
NEW=$(tip claude/t/hs); git -C "$R" fetch -q origin; pull 31 claude/t/hs "$NEW" false blocked
printf '{"%s": [{"context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://github.com/o/r/actions/runs/96"}]}' "$NEW" > "$T/statuses.json"
printf '{"x": {"run": 96, "created": "2000-01-01T00:00:00Z"}}' > "$T/status-runs.json"
prrun "$T/hs3.out" restack 31
has "$T/hs3.out" "RERUN 96" "the same red on main's tip: its failed jobs rerun"
has "$T/hs3.out" "its head is on main's tip" "  says why"
printf '{"%s": [{"context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://github.com/o/r/actions/runs/97"}]}' "$NEW" > "$T/statuses.json"
printf '{"x": {"run": 97, "created": "2000-01-01T00:00:00Z", "run_conclusion": "cancelled"}}' > "$T/status-runs.json"
prrun "$T/hs4.out" restack 31
lacks "$T/hs4.out" "RERUN" "a check-linux failure whose run was cancelled: never rerun (the landing review)"
check "$(tip claude/t/hs)" "$NEW" "  nor restacked"
rm -f "$T/contexts.json" "$T/statuses.json" "$T/status-runs.json"

echo "== rerun-red: a landing's held draft, red on its own tip: its failed jobs rerun once, shared with restack's marks"
# landing-ci-reds (2026-12-15): 69 unattended landings stopped at G1/G11 on a CI red the branch did not cause, and
# restack's rerun road never takes a draft or a `hold`-labelled PR, which a landing's is until its check passes
export PR_RERUN_POLL=0
fresh rd
branch claude/t/rd; printf 'x = 2\n' > "$R/code.py"; git -C "$R" commit -qam "x"; ship claude/t/rd
TIP=$(tip claude/t/rd); pull 40 claude/t/rd "$TIP" true blocked me hold
printf '["check", "ci/circleci: check-linux"]' > "$T/contexts.json"
printf '{"%s": [{"context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://github.com/o/r/actions/runs/101"}]}' "$TIP" > "$T/statuses.json"
printf '{"x": {"run": 101, "created": "2999-01-01T00:00:00Z"}}' > "$T/status-runs.json"
prrun "$T/rd1.out" rerun-red 40 --head "$TIP"
has "$T/rd1.out" "RERUN 101" "a held draft's check-linux red on its own tip: its failed jobs rerun"
has "$T/rd1.out" "rerun — the failed jobs of run 101 (ci/circleci: check-linux): its head is on main's tip" "  says what and why"
has "$T/rd1.out" "reopened: a check of ${TIP:0:12} reads the rerun's verdict" "  waited until GitHub shows the run reopened"
has "$T/rd1.out" "EXIT 0" "  exit 0: check again"
has "$T/comments.json" "<!-- pr-restack rerun=101 -->" "  restack's own mark on the PR"
check "$(tip claude/t/rd)" "$TIP" "  nothing pushed"
prrun "$T/rd2.out" rerun-red 40 --head "$TIP"
lacks "$T/rd2.out" "RERUN" "red again after the rerun: never a second"
has "$T/rd2.out" "after its rerun was asked: its own fix comes first" "  the red stands"
has "$T/rd2.out" "EXIT 1" "  exit 1"
pull 40 claude/t/rd "$TIP" false blocked
prrun "$T/rd3.out" restack 40
lacks "$T/rd3.out" "RERUN" "the PR readied later: restack never reruns the run the landing reran"
prrun "$T/rd4.out" rerun-red 40 --head 0123456789abcdef0123456789abcdef01234567
lacks "$T/rd4.out" "RERUN" "a PR whose head is not the landing's tip: nothing rerun"
has "$T/rd4.out" "its head is ${TIP:0:12}, not 0123456789ab" "  says which"
has "$T/rd4.out" "EXIT 1" "  exit 1"
printf '{"%s": [{"context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://github.com/o/r/actions/runs/102"}]}' "$TIP" > "$T/statuses.json"
printf '{"x": {"run": 102, "created": "2999-01-01T00:00:00Z"}}' > "$T/status-runs.json"
touch "$T/rerun-stays"
PR_RERUN_REOPEN=0 prrun "$T/rd5.out" rerun-red 40 --head "$TIP"
has "$T/rd5.out" "RERUN 102" "a rerun GitHub has not reopened yet: asked"
has "$T/rd5.out" "run 102 has not reopened after" "  but not read as reopened"
has "$T/rd5.out" "EXIT 2" "  exit 2: not now"
rm -f "$T/rerun-stays"
printf '{"x": {"run": 102, "created": "2999-01-01T00:00:00Z", "run_status": "in_progress"}}' > "$T/status-runs.json"
prrun "$T/rd6.out" rerun-red 40 --head "$TIP"
has "$T/rd6.out" "nothing to rerun — no required check reads red on ${TIP:0:12}, or one still runs" "its rerun running: nothing to rerun"
has "$T/rd6.out" "EXIT 0" "  exit 0: the check reads its verdict"
printf '{"%s": [{"context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://app.circleci.com/x"}]}' "$TIP" > "$T/statuses.json"
prrun "$T/rd7.out" rerun-red 40 --head "$TIP"
lacks "$T/rd7.out" "RERUN" "a red with no Actions run behind it (CircleCI's: credits): never rerun"
has "$T/rd7.out" "no Actions run to rerun" "  says so"
has "$T/rd7.out" "EXIT 1" "  exit 1"
# main moves past the head after its red run was made: rerunning would replay the old base
git -C "$W" pull -q; printf 'y = 1\n' > "$W/other.py"; main_commit "other"
printf '["check"]' > "$T/contexts.json"; rm -f "$T/statuses.json" "$T/status-runs.json"
printf '{"%s": {"conclusion": "failure", "started": "2000-01-01T00:00:00Z", "created": "2000-01-01T00:00:00Z", "run": 103}}' "$TIP" > "$T/checks.json"
prrun "$T/rd8.out" rerun-red 40 --head "$TIP"
lacks "$T/rd8.out" "RERUN" "a red run that saw a base main moved past: never rerun"
has "$T/rd8.out" "rebase, push and check the new tip" "  the landing rebases instead"
check "$(tip claude/t/rd)" "$TIP" "  and nothing is restacked here"
has "$T/rd8.out" "EXIT 3" "  exit 3: its own code, the rebase road"
rm -f "$T/checks.json"
prrun "$T/rd9.out" rerun-red 40 --head "$TIP"
has "$T/rd9.out" "nothing to rerun" "every required check green: nothing to rerun"
has "$T/rd9.out" "EXIT 0" "  exit 0"
prrun "$T/rd10.out" rerun-red 40 --head abc
has "$T/rd10.out" "--head takes the tip's full sha" "a short --head: refused"
# Attempt 1 was `check (round)`, attempt 2 is first `check` (start_whole): pr rerun-red allows one flake rerun, refuses attempt 3
printf '["check"]' > "$T/contexts.json"
printf '{"%s": {"conclusion": "failure", "started": "2999-01-01T00:00:00Z", "created": "2999-01-01T00:00:00Z", "run": 104}}' "$TIP" > "$T/checks.json"
printf '{"104": 2}' > "$T/attempts.json"
printf '{"104": [{"name": "check (round)", "run_attempt": 1}, {"name": "check", "run_attempt": 2}]}' > "$T/run-jobs.json"
prrun "$T/rd11.out" rerun-red 40 --head "$TIP"
has "$T/rd11.out" "RERUN 104" "first check at attempt 2 after check (round): rerun-red allows flake rerun"
has "$T/rd11.out" "EXIT 0" "  exit 0"
printf '{"%s": {"conclusion": "failure", "started": "2999-01-01T00:00:00Z", "created": "2999-01-01T00:00:00Z", "run": 105}}' "$TIP" > "$T/checks.json"
printf '{"105": 3}' > "$T/attempts.json"
printf '{"105": [{"name": "check (round)", "run_attempt": 1}, {"name": "check", "run_attempt": 2}, {"name": "check", "run_attempt": 3}]}' > "$T/run-jobs.json"
prrun "$T/rd12.out" rerun-red 40 --head "$TIP"
lacks "$T/rd12.out" "RERUN 105" "attempt 3 after first check at attempt 2: refused"
has "$T/rd12.out" "run_attempt > 2" "  says run_attempt > 2"
has "$T/rd12.out" "EXIT 1" "  exit 1"
rm -f "$T/contexts.json" "$T/checks.json" "$T/attempts.json" "$T/run-jobs.json"

echo "== rerun-red: an unread answer is not now, a run marked earlier is not waited on, a hidden protection is read"
fresh rf
mkdir -p "$W/.github"; printf '{"required_status_checks": {"checks": [{"context": "check"}, {"context": "ci/circleci: check-linux"}]}}' \
  > "$W/.github/main-protection.json"; main_commit "protection"; git -C "$R" fetch -q origin
branch claude/t/rf; printf 'x = 3\n' > "$R/code.py"; git -C "$R" commit -qam "x"; ship claude/t/rf
TIP=$(tip claude/t/rf); pull 41 claude/t/rf "$TIP" true blocked me hold
printf '{"%s": [{"context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://github.com/o/r/actions/runs/202"}]}' "$TIP" > "$T/statuses.json"
printf '{"%s": {"conclusion": "failure", "started": "2999-01-01T00:00:00Z", "created": "2999-01-01T00:00:00Z", "run": 201}, "x": {"run": 202, "created": "2999-01-01T00:00:00Z"}}' "$TIP" > "$T/checks.json"
printf '["check-runs"]' > "$T/fail.json"
prrun "$T/rf1.out" rerun-red 41 --head "$TIP"
lacks "$T/rf1.out" "RERUN" "the check list GitHub does not answer: nothing rerun"
has "$T/rf1.out" "not now — a required check or its run could not be read" "  never read as nothing red"
has "$T/rf1.out" "EXIT 2" "  exit 2"
printf '["/issues/41/comments"]' > "$T/fail.json"
prrun "$T/rf2.out" rerun-red 41 --head "$TIP"
lacks "$T/rf2.out" "RERUN" "the PR's comments GitHub does not answer: nothing rerun"
has "$T/rf2.out" "not now — the PR's comments could not be read" "  never read as asked already"
has "$T/rf2.out" "EXIT 2" "  exit 2"
rm -f "$T/fail.json"
printf '{"41": ["<!-- pr-restack rerun=201 -->"]}' > "$T/comments.json"
PR_RERUN_REOPEN=5 prrun "$T/rf3.out" rerun-red 41 --head "$TIP"
has "$T/rf3.out" "RERUN 202" "no protection the token can read: main-protection.json names check-linux, whose red is rerun"
lacks "$T/rf3.out" "RERUN 201" "  the run marked earlier: never a second"
has "$T/rf3.out" "**pr rerun-red:** the required check" "  the PR's comment names the verb that asked"
has "$T/rf3.out" "reopened: a check of ${TIP:0:12}" "  only the run it asked is waited on"
has "$T/rf3.out" "EXIT 0" "  exit 0"
rm -f "$T/checks.json" "$T/statuses.json"

echo "== rerun-red and restack on a machine-account host: owner_account admits the owner's PRs and keeps strangers out"
fresh ro
branch claude/t/ro; printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"; printf 'x = 4\n' > "$R/code.py"
git -C "$R" commit -qam "x"; ship claude/t/ro
TIP=$(tip claude/t/ro); pull 42 claude/t/ro "$TIP" true blocked acct-owner hold
printf '["check"]' > "$T/contexts.json"
printf '{"%s": {"conclusion": "failure", "started": "2999-01-01T00:00:00Z", "created": "2999-01-01T00:00:00Z", "run": 203}}' "$TIP" > "$T/checks.json"
printf '{"machine_account": "acct-bot"}\n' > "$T/ro-reg.json"
PR_WHO=acct-bot CLAUDE_REPOS_JSON="$T/ro-reg.json" prrun "$T/ro1.out" rerun-red 42 --head "$TIP"
lacks "$T/ro1.out" "RERUN" "machine host without owner_account: owner-opened PR refused"
has "$T/ro1.out" "opened by acct-owner, not this token's login, the machine account or the owner account: left alone" "  says why"
has "$T/ro1.out" "EXIT 1" "  exit 1"
printf '{"machine_account": "acct-bot", "owner_account": "acct-owner"}\n' > "$T/ro-reg.json"
PR_WHO=acct-bot CLAUDE_REPOS_JSON="$T/ro-reg.json" prrun "$T/ro2.out" rerun-red 42 --head "$TIP"
has "$T/ro2.out" "RERUN 203" "machine host with owner_account: owner-opened PR rerun"
has "$T/ro2.out" "EXIT 0" "  exit 0"
pull 43 claude/t/ro "$TIP" true blocked acct-stranger hold
PR_WHO=acct-bot CLAUDE_REPOS_JSON="$T/ro-reg.json" prrun "$T/ro3.out" rerun-red 43 --head "$TIP"
lacks "$T/ro3.out" "RERUN" "machine host with owner_account: stranger's PR still refused"
has "$T/ro3.out" "opened by acct-stranger, not this token's login" "  names the stranger"
has "$T/ro3.out" "EXIT 1" "  exit 1"
rm -f "$T/checks.json" "$T/contexts.json"
git -C "$W" pull -q; printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
pull 44 claude/t/ro "$TIP" false dirty acct-owner
PR_WHO=acct-bot CLAUDE_REPOS_JSON="$T/ro-reg.json" prrun "$T/ro4.out" restack 44
has "$T/ro4.out" "restacked — pushed ${TIP:0:8}" "machine host with owner_account: pr restack rebases owner-opened DIRTY PR"
has "$T/ro4.out" "EXIT 0" "  exit 0"
unset PR_RERUN_POLL

echo "== the carry refuses a hand-resolved conflict and a moved line whose lines are the same"
fresh x
printf 'A = 1\n' > "$W/k.py"; printf 'def a():\n    pass\n\n\ndef b():\n    pass\n' > "$W/v.py"
git -C "$W" pull -q; main_commit "k, v"; git -C "$R" fetch -q origin
branch claude/t/x; printf 'A = 1\nP = A + 1\n' > "$R/k.py"; git -C "$R" commit -qam "P"; ship claude/t/x
B1=$(tip claude/t/x)
git -C "$W" pull -q; printf 'B = 2\n' > "$W/k.py"; main_commit "k: no A"; git -C "$R" fetch -q origin
git -C "$R" checkout -q --detach origin/main; printf 'B = 2\nP = A + 1\n' > "$R/k.py"
GIT_AUTHOR_DATE="$(git -C "$R" log -1 --format=%ad --date=raw "$B1")" git -C "$R" commit -qam "P"; H1=$(git -C "$R" rev-parse HEAD)
prrun "$T/x1.out" carry "$B1" "$H1"
has "$T/x1.out" "RUN k.py differs between the two patches (not what a clean merge onto main's copy makes)" "a conflict resolved by hand, the PR's lines kept: no carry"
git -C "$R" checkout -q --detach "$B1"; printf 'def a():\n    pass\n    validate(x)\n\n\ndef b():\n    pass\n' > "$R/v.py"
git -C "$R" commit -qam "v"; B2=$(git -C "$R" rev-parse HEAD)
printf 'def a():\n    pass\n\n\ndef b():\n    pass\n    validate(x)\n' > "$R/v.py"; git -C "$R" commit -qa --amend --no-edit; H2=$(git -C "$R" rev-parse HEAD)
prrun "$T/x2.out" carry "$B2" "$H2" --base "$B1"
has "$T/x2.out" "RUN v.py differs between the two patches (not what a clean merge" "an amend that moves a line, the same lines: no carry"
git -C "$R" checkout -q --detach

echo "== the allowlist: a path both sides list, a path main took off; a union main adds after the fork is read"
fresh y
mkdir -p "$W/.helloworld"; printf 'a.txt\nz.txt\n' > "$W/.helloworld/allowlist.txt"
printf 'TODO.md merge=union\nCHANGELOG.md merge=union\n.helloworld/allowlist.txt merge=union\n' > "$W/.gitattributes"
git -C "$W" pull -q; main_commit "allowlist"; git -C "$R" fetch -q origin
branch claude/t/y; printf 'a.txt\nb.txt\nc.txt\ny.txt\nz.txt\n' > "$R/.helloworld/allowlist.txt"; git -C "$R" commit -qam "b c y"; ship claude/t/y
git -C "$W" pull -q; printf 'a.txt\nc.txt\nx.txt\nz.txt\n' > "$W/.helloworld/allowlist.txt"; main_commit "c x"
OLD=$(tip claude/t/y); pull 27 claude/t/y "$OLD"
prrun "$T/y.out" restack 27
has "$T/y.out" "refused — the rebased patch is not the PR's: .helloworld/allowlist.txt differs" "both sides list c.txt: the PR's own +c.txt is gone, so no push"
lacks "$T/y.out" "twice" "  never a doubled line"
check "$(tip claude/t/y)" "$OLD" "  origin untouched"
fresh y2   # the repo's own shape: no attribute on the allowlist, so a plain merge conflicts there
mkdir -p "$W/.helloworld"; printf 'a.txt\nx.txt\nz.txt\n' > "$W/.helloworld/allowlist.txt"
git -C "$W" pull -q; main_commit "allowlist"; git -C "$R" fetch -q origin
branch claude/t/y2; printf 'a.txt\nx.txt\ny.txt\nz.txt\n' > "$R/.helloworld/allowlist.txt"; git -C "$R" commit -qam "y"; ship claude/t/y2
git -C "$W" pull -q; printf 'a.txt\nz.txt\n' > "$W/.helloworld/allowlist.txt"; main_commit "x private again"
OLD=$(tip claude/t/y2); pull 29 claude/t/y2 "$OLD"
prrun "$T/y2.out" restack 29
has "$T/y2.out" "restacked" "main took x.txt off the list, the branch listed y.txt beside it: restacked"
check "$(git -C "$O" show "$(tip claude/t/y2):.helloworld/allowlist.txt" | tr '\n' ' ')" "a.txt y.txt z.txt " "  x.txt stays off (union would bring it back)"
git -C "$W" fetch -q origin; git -C "$W" checkout -q --detach "$OLD"; git -C "$W" rebase -q origin/main > /dev/null 2>&1; check "$?" 1 "  a plain rebase elsewhere conflicts there, never unions"
git -C "$W" rebase --abort 2>/dev/null; git -C "$W" checkout -q main
fresh z
branch claude/t/z; printf 'r%s\n' 1 1b 2 3 4 5 6 7 8 9 10 11 12 > "$R/README.md"
printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"; git -C "$R" commit -qam "b"; ship claude/t/z
git -C "$W" pull -q; printf 'TODO.md merge=union\nCHANGELOG.md merge=union\nREADME.md merge=union\n' > "$W/.gitattributes"
printf 'r%s\n' 1 1m 2 3 4 5 6 7 8 9 10 11 12 > "$W/README.md"; printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "m"
OLD=$(tip claude/t/z); pull 28 claude/t/z "$OLD"
prrun "$T/z.out" restack 28
has "$T/z.out" "README.md (merge=union) changed on both sides" "a union main added after the fork: read at main's tip, refused"
check "$(tip claude/t/z)" "$OLD" "  origin untouched"
rm -f "$T/checks.json"

echo "== the Linux carry's scope: a path whose lines differ is carried over only where no Linux suite reads it (ci-linux-scope S2)"
# The judge is this pr's own tree (its check_scope.py over its modules), as the base's worktree is in check-linux.yml.
LX="$(printf 'bash modules/regatta/tests/check.sh\nbash modules/wharf/tests/check.sh')"
fresh sc
branch claude/t/sc; mkdir -p "$R/modules/m/bin" "$R/docs/handoff"; printf 'x = 1\n' > "$R/modules/m/bin/tool"
printf '# brief\n' > "$R/docs/handoff/2026-11-11-sc.md"; git -C "$R" add -A; git -C "$R" commit -qm "tool, brief"; ship claude/t/sc
OLD=$(tip claude/t/sc)
# curated: the same code, the brief dropped (what /finish's curation makes)
git -C "$R" checkout -q --detach origin/main; mkdir -p "$R/modules/m/bin"; printf 'x = 1\n' > "$R/modules/m/bin/tool"
git -C "$R" add -A; git -C "$R" commit -qm "tool"; CUR=$(git -C "$R" rev-parse HEAD)
prrun "$T/sc1.out" carry "$OLD" "$CUR" --scope "$LX"
has "$T/sc1.out" "CARRY the patch is ${OLD:0:8}'s but for docs/handoff/2026-11-11-sc.md (check_scope.py: 2 of 2 Linux suites SKIP), list files aside (none)" "a brief-only re-push: carried, the brief named first"
has "$T/sc1.out" "EXIT 0" "  exit 0"
prrun "$T/sc2.out" carry "$OLD" "$CUR"
has "$T/sc2.out" "RUN docs/handoff/2026-11-11-sc.md differs between the two patches" "  the same push with no --scope (the Macs' carry): runs, unchanged"
prrun "$T/sc3.out" carry "$OLD" "$CUR" --scope ""
has "$T/sc3.out" "not scope-silent: no Linux command to judge the paths by" "  an empty list: runs"
# a code change beside the dropped brief
printf 'x = 2\n' > "$R/modules/m/bin/tool"; git -C "$R" commit -qam "tool 2"; C2=$(git -C "$R" rev-parse HEAD)
prrun "$T/sc4.out" carry "$OLD" "$C2" --scope "$LX"
has "$T/sc4.out" "RUN docs/handoff/2026-11-11-sc.md differs between the two patches (its added or removed lines) (and 1 more path(s)); not scope-silent: modules/m/bin/tool changed: a module or the marketplace runs" "a code change beside it: runs"
has "$T/sc4.out" "EXIT 1" "  exit 1"
# a skill's Markdown is read by suites: any modules/ path runs (share.sh scope's rule, which `plugin` leans on)
git -C "$R" checkout -q --detach "$CUR"; mkdir -p "$R/modules/wharf/skills/sc"; printf '# a skill\n' > "$R/modules/wharf/skills/sc/SKILL.md"
git -C "$R" add -A; git -C "$R" commit -qm "skill"; C3=$(git -C "$R" rev-parse HEAD)
prrun "$T/sc5.out" carry "$OLD" "$C3" --scope "$LX"
has "$T/sc5.out" "not scope-silent: modules/wharf/skills/sc/SKILL.md changed: a module or the marketplace runs" "a skills/ .md change: runs"
has "$T/sc5.out" "EXIT 1" "  exit 1"
# a workflow, which check_scope.py alone would read as reaching no suite (bar check.yml, check-linux.yml, types.yml and automerge.yml)
git -C "$R" checkout -q --detach "$CUR"; mkdir -p "$R/.github/workflows"; printf 'name: x\n' > "$R/.github/workflows/x.yml"
git -C "$R" add -A; git -C "$R" commit -qm "wf"; C4=$(git -C "$R" rev-parse HEAD)
prrun "$T/sc6.out" carry "$OLD" "$C4" --scope "$LX"
has "$T/sc6.out" "not scope-silent: .github/workflows/x.yml is under .github/, the CI that runs the Linux list" "a .github/workflows/ change: runs"
check "$(CHECK_CMDS="$LX" python3 "$B/../wharf-runs/bin/check_scope.py" "$B/../.." x .github/workflows/x.yml | grep -c '^SKIP')" "2" "  (check_scope.py alone SKIPs it: the rule is the carry's own, share.sh's)"
# the scope's own rule changed, though its lines differ only there
git -C "$R" checkout -q --detach "$CUR"; mkdir -p "$R/modules/wharf-runs/bin"; printf '# x\n' > "$R/modules/wharf-runs/bin/check_scope.py"
git -C "$R" add -A; git -C "$R" commit -qm "scope"; C5=$(git -C "$R" rev-parse HEAD)
prrun "$T/sc7.out" carry "$OLD" "$C5" --scope "$LX"
has "$T/sc7.out" "not scope-silent: modules/wharf-runs/bin/check_scope.py is the scope's own rule" "a check_scope.py change: runs"
# a second doc beside the dropped brief: both carried over, both named
git -C "$R" checkout -q --detach "$CUR"; mkdir -p "$R/docs"; printf 'a\n' > "$R/docs/note.md"
git -C "$R" add -A; git -C "$R" commit -qm "note"; C6=$(git -C "$R" rev-parse HEAD)
prrun "$T/sc8.out" carry "$OLD" "$C6" --scope "$LX"
has "$T/sc8.out" "but for docs/handoff/2026-11-11-sc.md, docs/note.md (check_scope.py: 2 of 2 Linux suites SKIP)" "two docs differ: carried, both named"
# a path check_scope.py itself runs the whole line for
git -C "$R" checkout -q --detach "$CUR"; printf 'a\n' > "$R/notes.txt"; git -C "$R" add -A; git -C "$R" commit -qm "notes"; C7=$(git -C "$R" rev-parse HEAD)
prrun "$T/sc9.out" carry "$OLD" "$C7" --scope "$LX"
has "$T/sc9.out" "not scope-silent: \`bash modules/regatta/tests/check.sh\` runs: notes.txt changed, outside modules/" "a root file: check_scope.py's RUN, the suite named"
# a script under docs/ that a suite runs (wharf-runs' test_build_review.sh runs one): named under modules/, never silent
git -C "$R" checkout -q --detach origin/main; mkdir -p "$R/modules/m/tests" "$R/docs/x"
printf 'python3 "$D/../../../docs/x/tool.py"\n' > "$R/modules/m/tests/t.sh"; printf 'v = 1\n' > "$R/docs/x/tool.py"
git -C "$R" add -A; git -C "$R" commit -qm "suite, script"; N1=$(git -C "$R" rev-parse HEAD)
printf 'v = 2\n' > "$R/docs/x/tool.py"; git -C "$R" commit -qam "script 2"; N2=$(git -C "$R" rev-parse HEAD)
prrun "$T/sc10.out" carry "$N1" "$N2" --scope "$LX"
has "$T/sc10.out" "not scope-silent: docs/x/tool.py is named by a file under modules/ (a suite may run it)" "a docs/ script a module's suite names: runs"
has "$T/sc10.out" "EXIT 1" "  exit 1"
# a runner login whose gitconfig numbers or colours grep's matches must not hide the name (round 2's verifier)
GIT_CONFIG_COUNT=3 GIT_CONFIG_KEY_0=grep.lineNumber GIT_CONFIG_VALUE_0=true GIT_CONFIG_KEY_1=grep.column \
  GIT_CONFIG_VALUE_1=true GIT_CONFIG_KEY_2=color.ui GIT_CONFIG_VALUE_2=always prrun "$T/sc11.out" carry "$N1" "$N2" --scope "$LX"
has "$T/sc11.out" "not scope-silent: docs/x/tool.py is named by a file under modules/ (a suite may run it)" "  …under grep.lineNumber, grep.column and color.ui=always too"
# nor a .gitattributes in the checkout (the PR's own, in CI) that marks modules/ binary
printf 'modules/** -diff\n' > "$R/.gitattributes"
prrun "$T/sc12.out" carry "$N1" "$N2" --scope "$LX"
has "$T/sc12.out" "not scope-silent: docs/x/tool.py is named by a file under modules/ (a suite may run it)" "  …nor a checkout's .gitattributes marking modules/ binary"
rm -f "$R/.gitattributes"
git -C "$R" checkout -q --detach

echo "== a local branch main rewrote (#392's shape): judged by content, not ancestry (tidy pass S5)"
fresh rw
branch claude/t/rw; mkdir -p "$R/docs/handoff"; printf '# brief\n' > "$R/docs/handoff/2026-11-19-s.md"
git -C "$R" add -A; git -C "$R" commit -qm "Seed: s"
printf 'x = 2\n' > "$R/code.py"; git -C "$R" commit -qam "work 1"
printf 'y = 1\n' > "$R/new.py"; printf '\000\001\002' > "$R/img.bin"; printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"
git -C "$R" add -A; git -C "$R" commit -qm "work 2"; PRE=$(git -C "$R" rev-parse HEAD); ship claude/t/rw
B0=$(git -C "$R" rev-parse origin/main)
# main moves, then /finish curates: one commit onto main's tip, the brief dropped, pushed over the old tip
git -C "$W" pull -q; printf 'r1 main\n' > "$W/README.md.new"; tail -n +2 "$W/README.md" >> "$W/README.md.new"
mv "$W/README.md.new" "$W/README.md"; main_commit "README"
git -C "$R" fetch -q origin; git -C "$R" checkout -q --detach origin/main
git -C "$R" checkout -q "$PRE" -- code.py new.py img.bin TODO.md; git -C "$R" commit -qm "Curated: s"
CUR=$(git -C "$R" rev-parse HEAD); git -C "$R" push -q -f origin "$CUR:refs/heads/claude/t/rw"; git -C "$R" checkout -q --detach
check "$(git -C "$R" rev-parse refs/heads/claude/t/rw)" "$PRE" "  (the local branch is still the pre-curation tip)"
git -C "$W" pull -q; printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
pull 21 claude/t/rw "$CUR"
prrun "$T/s1.out" restack 21 --dry-run
has "$T/s1.out" "would push ${CUR:0:8}" "its whole change is in the head, the brief aside: no refusal"
lacks "$T/s1.out" "holds commits" "  no stale-branch finding"
# variant <name> <commit message> <edit…>: the local branch is PRE plus one commit of that edit
variant() { git -C "$R" checkout -q --detach "$PRE"; (cd "$R" && eval "$2"); git -C "$R" add -A; git -C "$R" commit -qm "$1"
  git -C "$R" update-ref refs/heads/claude/t/rw "$(git -C "$R" rev-parse HEAD)"; git -C "$R" checkout -q --detach; }
variant more "printf 'z = 1\n' > more.py"
prrun "$T/s2.out" restack 21 --dry-run
has "$T/s2.out" "holds commits the PR's head lacks (more.py not as the head has it)" "a file the head lacks: refused, named"
variant ws "printf 'x = 2 \n' > code.py"
prrun "$T/s3.out" restack 21 --dry-run
has "$T/s3.out" "holds commits the PR's head lacks (code.py not as the head has it)" "a space changed inside a line: refused (whitespace counts)"
variant mode "chmod +x code.py"
prrun "$T/s4.out" restack 21 --dry-run
has "$T/s4.out" "(code.py not as the head has it)" "a mode change with the same text: refused"
variant bin "printf '\000\001\003' > img.bin"
prrun "$T/s5.out" restack 21 --dry-run
has "$T/s5.out" "(img.bin not as the head has it)" "a binary changed: refused, though its diff text says only 'differ'"
variant doc "mkdir -p docs && printf 'n\n' > docs/notes.md"
prrun "$T/s6.out" restack 21 --dry-run
has "$T/s6.out" "(docs/notes.md not as the head has it)" "a doc outside docs/handoff/ the head lacks: refused"
variant brief "printf '# brief, round 2\n' > docs/handoff/2026-11-19-s.md; printf 'r\n' > docs/handoff/2026-11-19-s.review"
prrun "$T/s7.out" restack 21 --dry-run
has "$T/s7.out" "would push ${CUR:0:8}" "briefs the branch created under docs/handoff/ (a .review too): no work"
# commits of its own that net to nothing, off the old main: nothing to lose
git -C "$R" checkout -q --detach "$B0"; printf 'q\n' > "$R/tmp.txt"; git -C "$R" add -A; git -C "$R" commit -qm tmp
git -C "$R" rm -q tmp.txt; git -C "$R" commit -qm "tmp gone"
git -C "$R" update-ref refs/heads/claude/t/rw "$(git -C "$R" rev-parse HEAD)"; git -C "$R" checkout -q --detach
prrun "$T/s8.out" restack 21 --dry-run
has "$T/s8.out" "would push ${CUR:0:8}" "commits that net to nothing: no refusal"
# a revert of the head's own change: past the head it is refused by ancestry, diverged by the path it touched
git -C "$R" checkout -q --detach "$CUR"; printf 'x = 1\n' > "$R/code.py"; git -C "$R" commit -qam "undo code"
git -C "$R" update-ref refs/heads/claude/t/rw "$(git -C "$R" rev-parse HEAD)"; git -C "$R" checkout -q --detach
prrun "$T/s10.out" restack 21 --dry-run
has "$T/s10.out" "holds commits the PR's head lacks (its commits past the head)" "a commit past the head that reverts its change: refused"
variant revert "printf 'x = 1\n' > code.py"
prrun "$T/s11.out" restack 21 --dry-run
has "$T/s11.out" "(code.py not as the head has it)" "a diverged branch that reverted a path the head changes: refused"
# lacked_by_head itself, on trees no filesystem need hold: a CR and a non-UTF-8 byte in names, a type change
cat > "$T/lacked.py" <<'PY'
import importlib.machinery, importlib.util, os, subprocess, sys
pr_path, repo = sys.argv[1], sys.argv[2]
loader = importlib.machinery.SourceFileLoader("prmod", pr_path)
spec = importlib.util.spec_from_loader("prmod", loader); pr = importlib.util.module_from_spec(spec); loader.exec_module(pr)
idx = os.path.join(repo, ".git", "lb-index")
def git(*a, inp=None, env=None):
    r = subprocess.run(["git", *a], cwd=repo, input=inp, capture_output=True, env={**os.environ, **(env or {})})
    assert r.returncode == 0, r.stderr
    return r.stdout.strip().decode()
def commit(files, parent, msg):
    if os.path.exists(idx):
        os.remove(idx)
    info = b"".join(b"%s %s\t%s\0" % (mode, git("hash-object", "-w", "--stdin", inp=data).encode(), name)
                    for name, (mode, data) in files.items())
    git("update-index", "-z", "--index-info", inp=info, env={"GIT_INDEX_FILE": idx})
    tree = git("write-tree", env={"GIT_INDEX_FILE": idx})
    ps = parent if isinstance(parent, tuple) else (parent,) if parent else ()
    return git("commit-tree", tree, *[a for x in ps for a in ("-p", x)], "-m", msg)
F, CR, L1 = b"100644", b"Icon\r", b"caf\xe9"
base = {b"base.txt": (F, b"a\n"), b"docs/handoff/old.md": (F, b"# old\n")}
B = commit(base, None, "base")
git("update-ref", "refs/heads/main", B)
head = {**base, b"base.txt": (F, b"b\n"), CR: (F, b"h\n"), L1: (F, b"h\n")}
H = commit(head, B, "head")
P = commit(head, B, "pre-curation")
cases = [
    ("the same content", P, []),
    ("a CR in a name, content differs", commit({**head, CR: (F, b"l\n")}, B, "l1"), ["Icon\r"]),
    ("a non-UTF-8 name, content differs", commit({**head, L1: (F, b"l\n")}, B, "l2"), [os.fsdecode(L1)]),
    ("a docs/handoff file main has, made a link", commit({**head, b"docs/handoff/old.md": (b"120000", b"x")}, B, "l3"),
     ["docs/handoff/old.md"]),
    ("a brief the branch created", commit({**head, b"docs/handoff/new.md": (F, b"# b\n")}, B, "l4"), []),
    ("a revert after the work", commit({**head, b"base.txt": (F, b"a\n")}, P, "revert"), ["base.txt"]),
]
bad = [f"{name}: {got!r} not {want!r}" for name, local, want in cases
       for got in [pr.lacked_by_head(repo, "main", local, H)] if got != want]
def judge(name, main, local, head, want):
    git("update-ref", "refs/heads/main", main)
    got = pr.lacked_by_head(repo, "main", local, head)
    if got != want:
        bad.append(f"{name}: {got!r} not {want!r}")
# the same edit in the second of two identical windows: the head's diff text, hunk headers dropped, reads the
# same, yet its content is not local's (the landing review's probe)
win = b"a\nb\nc\nX\nd\ne\nf\n"
WB = commit({b"f.txt": (F, win + b"s1\ns2\ns3\ns4\n" + win)}, None, "windows")
WH = commit({b"f.txt": (F, win.replace(b"X", b"Y") + b"s1\ns2\ns3\ns4\n" + win)}, WB, "head: first")
judge("an edit in another identical window", WB,
      commit({b"f.txt": (F, win + b"s1\ns2\ns3\ns4\n" + win.replace(b"X", b"Y"))}, WB, "local: second"), WH, ["f.txt"])
judge("the head's own edit, committed apart", WB,
      commit({b"f.txt": (F, win.replace(b"X", b"Y") + b"s1\ns2\ns3\ns4\n" + win)}, WB, "local: first"), WH, [])
# a change that came in by one merge's own edit and left by another's: the revert guard reads merges' own edits
MB = commit({b"p": (F, b"p0\n"), b"q": (F, b"q0\n")}, None, "mb")
MN = commit({b"p": (F, b"p0\n"), b"q": (F, b"q0\n"), b"m": (F, b"m1\n")}, MB, "main 1")
L0 = commit({b"p": (F, b"p0\n"), b"q": (F, b"q1\n")}, MB, "own work")
M1 = commit({b"p": (F, b"p1\n"), b"q": (F, b"q1\n"), b"m": (F, b"m1\n")}, (L0, MN), "merge main, p edited")
MH = commit({b"p": (F, b"p1\n"), b"q": (F, b"q1\n"), b"m": (F, b"m1\n")}, MN, "curated head")
MN2 = commit({b"p": (F, b"p0\n"), b"q": (F, b"q0\n"), b"m": (F, b"m1\n"), b"n": (F, b"n1\n")}, MN, "main 2")
M2 = commit({b"p": (F, b"p0\n"), b"q": (F, b"q1\n"), b"m": (F, b"m1\n"), b"n": (F, b"n1\n")}, (M1, MN2), "merge, p undone")
judge("a revert inside a merge of a change a merge brought", MN2, M2, MH, ["p"])
# local merged a main newer than the head's base, then set a path main changed back: the head (on the old base)
# holds that content, yet the restack's rebase onto main brings main's change in over it
NB = commit({b"p": (F, b"p0\n"), b"q": (F, b"q0\n")}, None, "nb")
NM = commit({b"p": (F, b"p1\n"), b"q": (F, b"q0\n")}, NB, "main: p")
NH = commit({b"p": (F, b"p0\n"), b"q": (F, b"q1\n")}, NB, "curated head on the old base")
NL = commit({b"p": (F, b"p0\n"), b"q": (F, b"q1\n")}, NB, "pre-curation")
NLM = commit({b"p": (F, b"p1\n"), b"q": (F, b"q1\n")}, (NL, NM), "merge main")
judge("a path main changed, set back after a newer main", NM,
      commit({b"p": (F, b"p0\n"), b"q": (F, b"q1\n")}, NLM, "p back"), NH, ["p"])
judge("  …and the same local with nothing set back", NM, NLM, NH, [])
print("; ".join(bad) or "all ok")
PY
git init -q "$T/lb"
check "$(python3 "$T/lacked.py" "$PR" "$T/lb" 2>&1)" "all ok" "lacked_by_head: a CR or non-UTF-8 name compared, a type change no brief, a revert lacking, an edit in another window, a revert inside a merge, a path set back after a newer main"
# the real run: pushed, and the local branch left where it was (S6's to move)
git -C "$R" update-ref refs/heads/claude/t/rw "$PRE"
git -C "$R" worktree add -q "$T/rw-wt" claude/t/rw   # the suite's last case: the trap clears it with $T
prrun "$T/s9.out" restack 21
has "$T/s9.out" "EXIT 0" "the pre-curation local branch: restacked, exit 0"
has "$T/s9.out" "is on its pre-curation tip ${PRE:0:8}, whose change the head holds" "  its worktree named on its pre-curation tip"
lacks "$T/s9.out" "reset --keep" "  no reset advice for a tip that holds commits"
check "$(git -C "$O" show "$(tip claude/t/rw):TODO.md" | grep -c -e Beta -e Delta)" 2 "  the pushed head holds both TODO lines"
check "$(git -C "$R" rev-parse refs/heads/claude/t/rw)" "$PRE" "  the local branch is untouched"

echo "== queue-root-cause S45: --skip, action-time tug claim / r5-21 queued fix, and unread queue store"
fresh tug
branch claude/t/tug; printf '\n- [beta] **Beta** — b.\n' >> "$R/TODO.md"; git -C "$R" commit -qam "TODO: beta"; ship claude/t/tug
git -C "$W" pull -q; printf '\n- [delta] **Delta** — d.\n' >> "$W/TODO.md"; main_commit "TODO: delta"
OLD=$(tip claude/t/tug); pull 55 claude/t/tug "$OLD"
prrun "$T/tug-skip.out" restack --all --skip 55
has "$T/tug-skip.out" "EXIT 0" "S45: pr restack --all --skip 55 exits 0 and skips PR #55"
lacks "$T/tug-skip.out" "restacked" "  nothing restacked under --all --skip"
check "$(tip claude/t/tug)" "$OLD" "  origin untouched"
prrun "$T/tug-skip-one.out" restack 55 --skip 55
has "$T/tug-skip-one.out" "nothing to do (claimed by the tug)" "S45: pr restack 55 --skip 55 says claimed by the tug"
check "$(tip claude/t/tug)" "$OLD" "  origin untouched"
# Real scratch queue store with active tug claim / r5-21 queued fix blocks prelisted `pr restack 55`
TQ="$T/tug-q.git"; git init -q --bare "$TQ"
TCFG="$T/tug-cfg"; mkdir -p "$TCFG/wharf-runs"
printf '%s\n' "$(cd "$B/../.." && pwd)" > "$TCFG/home"
printf '%s\n' "$TQ" > "$TCFG/wharf-runs/queue-repo"
printf 'off\n' > "$TCFG/wharf-runs/hosts-sample"
printf 'shop:canary\n' > "$TCFG/wharf-runs/tug-live"
TREG="$T/tug-repos.json"
python3 - "$TREG" "$R" "$B/../.." "$TQ" "$TCFG" "$OLD" <<'PY'
import json, os, sys
reg_p, repo, home, qurl, cfg, head = sys.argv[1:]
Path = __import__("pathlib").Path
Path(reg_p).write_text(json.dumps({"repos": {}, "scopes": {"shop": {"repos": [repo]}}}))
os.environ.update(REGATTA_CONFIG=cfg, CLAUDE_REPOS_JSON=reg_p, DISPATCH_HOST="laptop")
sys.path.insert(0, os.path.join(home, "modules/regatta/hooks"))
import common
q = common.load_source("dq_restack_s45", os.path.join(home, "modules/wharf-runs/bin/dispatch-queue"))
tp = q.tugpublish()
s = q.tug_store(json.loads(Path(reg_p).read_text()), "shop")[1]
now = q.now()
e = {"id": "t55", "job_id": "j-t55", "step": 2, "branch": "claude/t/tug", "repo": repo, "from": "laptop",
     "put_at": now, "lease_n": 1, "kind": "build", "tip": head, "actor": "person", "queued_since": now - 5,
     "state": "queued", "head": head, "pr": 55, "tug_receipt": {"key": "j-t55#2", "rev": 1}}
base = s.fetch()
entries = s.read(base)
entries["repo--t55"] = e
assert s.push(s.write(entries, "fixture"), base)[0] == "ok"
q.tug_change(s, lambda d: dict(tp.take_pass(d, "shop", "laptop", now, 600, "g1", True),
                               landings={"shop": {"j-t55#2": {"rev": 1, "fix": {"state": "queued", "at": now}, "ops": []}}}), "fixture")
PY
REGATTA_CONFIG="$TCFG" CLAUDE_REPOS_JSON="$TREG" DISPATCH_HOST=laptop prrun "$T/tug-r521.out" restack 55
has "$T/tug-r521.out" "nothing to do (claimed by the tug)" "S45 r5-21: prelisted pr restack 55 blocked by queued fix run in queue ref"
check "$(tip claude/t/tug)" "$OLD" "  origin untouched"
printf '%s\n' "$T/missing-queue.git" > "$TCFG/wharf-runs/queue-repo"
REGATTA_CONFIG="$TCFG" CLAUDE_REPOS_JSON="$TREG" DISPATCH_HOST=laptop prrun "$T/tug-unread.out" restack 55
has "$T/tug-unread.out" "EXIT 2" "S45: unreadable queue store on pr restack 55 exits 2 (not now)"
has "$T/tug-unread.out" "not now" "  says not now"
check "$(tip claude/t/tug)" "$OLD" "  origin untouched"
# S45 review item 8: PR gains lander-hold or moves head between initial gh_pull and _restack_guarded re-read -> zero mutations
cat > "$T/tug_recheck.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
from unittest.mock import patch
pr_path, repo, head = sys.argv[1:]
loader = importlib.machinery.SourceFileLoader("pr_recheck_s45", pr_path)
spec = importlib.util.spec_from_loader(loader.name, loader)
pr_mod = importlib.util.module_from_spec(spec)
loader.exec_module(pr_mod)
for label, second_patch, want_code in (
        ("lander-hold added", {"labels": [{"name": "lander-hold"}]}, 1),
        ("head moved", {"head": {"ref": "claude/t/tug", "sha": "f" * 40, "repo": {"full_name": "o/r"}}}, 0)):
    p1 = {"number": 55, "state": "open", "draft": False, "mergeable_state": "blocked",
          "user": {"login": "me"}, "head": {"ref": "claude/t/tug", "sha": head, "repo": {"full_name": "o/r"}},
          "base": {"ref": "main"}, "labels": []}
    p2 = dict(p1, **second_patch)
    pulls, posts = [p1, p2], []
    def fake_pull(slug, n, tok):
        return pulls.pop(0)
    def fake_api(method, path, body=None, tok=None):
        if method == "POST":
            posts.append((method, path))
        return 200, {}
    with patch.object(pr_mod, "gh_pull", side_effect=fake_pull), \
            patch.object(pr_mod, "own_logins", return_value={"me"}), \
            patch.object(pr_mod, "red_checks", return_value=[("check", "failure", "555", "actions")]), \
            patch.object(pr_mod, "_tug_guard", return_value=("taken", {"store": None})), \
            patch.object(pr_mod, "_tug_drop"), \
            patch.object(pr_mod.common, "api", side_effect=fake_api), \
            patch.object(pr_mod.common, "required_contexts", return_value=["check"]):
        code, line = pr_mod.restack_one("o/r", "tok", 55, "main", repo, dry=False)
    assert code == want_code and not posts and not pulls, (label, code, line, posts, len(pulls))
print("ok")
PY
check "$(python3 "$T/tug_recheck.py" "$PR" "$R" "$OLD" 2>&1)" "ok" \
  "S45: _restack_guarded re-reads live PR after CAS lease and aborts on lander-hold or moved head with zero posts"
# S45 landing review: the claim is asked again after the rebase, before the mark and the push
cat > "$T/tug_still.py" <<'PY'
import importlib.machinery, importlib.util, sys
from unittest.mock import patch
pr_path, repo, head = sys.argv[1:]
loader = importlib.machinery.SourceFileLoader("pr_still_s45", pr_path)
spec = importlib.util.spec_from_loader(loader.name, loader)
pr_mod = importlib.util.module_from_spec(spec)
loader.exec_module(pr_mod)
marks, asked, lease = [], [], {"store": "s"}
class TL:
    def peer_guard(self, *a, **k): return "taken", lease
    def peer_renew(self, common, primary, n, got, branch=None): asked.append((n, got is lease, branch)); return False
    def peer_drop(self, common, got): asked.append("dropped")
with patch.object(pr_mod, "_tugland", return_value=TL()), patch.object(pr_mod, "_restack_recheck", return_value=None):
    code, line = pr_mod._restack_guarded("o/r", "tok", repo, 55, "claude/t/tug", head, False, lambda still: pr_mod.restack_tree(
        repo, "claude/t/tug", head, "main", False, red=True, before_push=lambda *a: marks.append(a) or True, still=still)[:2])
assert code == 2 and "the queue did not keep it" in line and not marks, (code, line, marks)
assert asked == [(55, True, "claude/t/tug"), "dropped"], asked
# a guard that had nothing to claim is asked again before the push, and what it takes then is dropped after
for again, went in ((("held", {"why": "w"}), False), (("unread", {"why": "w"}), False), (("unmanaged", {}), True), (("taken", {"store": "s2"}), True)):
    answers, dropped = [("unmanaged", {}), again], []
    class TL2:
        def peer_guard(self, *a, **k): return answers.pop(0)
        def peer_drop(self, common, got): dropped.append(dict(got))
    with patch.object(pr_mod, "_tugland", return_value=TL2()), patch.object(pr_mod, "_restack_recheck", return_value=None):
        said = pr_mod._restack_guarded("o/r", "tok", repo, 55, "claude/t/tug", head, False, lambda still: (0, str(still())))
    assert said == (0, str(went)) and not answers and dropped == ([{"store": "s2"}] if again[0] == "taken" else []), (again, said, dropped)
from types import SimpleNamespace
with patch.object(pr_mod, "_TUGLAND", []), patch.object(pr_mod.common, "load_source", return_value=SimpleNamespace()):
    assert pr_mod._tug_guard(repo, 55, "restack") == ("unmanaged", {}), "an older tugland.py is as none"
print("ok")
PY
check "$(python3 "$T/tug_still.py" "$PR" "$R" "$OLD" 2>&1)" "ok" "S45: a claim lost during the rebase stops before the mark and the push"
check "$(tip claude/t/tug)" "$OLD" "  origin untouched"

# S46: restack_one takes contexts from caller; sweep's --all and bare restack_one keep common.required_contexts
cat > "$T/tug_contexts.py" <<'PY'
import importlib.machinery, importlib.util, sys
from unittest.mock import patch
pr_path, repo, head = sys.argv[1:]
loader = importlib.machinery.SourceFileLoader("pr_ctx_s46", pr_path)
spec = importlib.util.spec_from_loader(loader.name, loader)
pr_mod = importlib.util.module_from_spec(spec)
loader.exec_module(pr_mod)
p_red = {"number": 66, "state": "open", "draft": False, "mergeable_state": "blocked",
         "user": {"login": "me"}, "head": {"ref": "claude/t/tug", "sha": head, "repo": {"full_name": "o/r"}},
         "base": {"ref": "main"}, "labels": []}
linux = "ci/circleci: check-linux"
seen_ctxs = []
def fake_red(slug, sha, ctxs, tok, strict=False):
    seen_ctxs.append(list(ctxs))
    return [(linux, None, "777", True)] if linux in ctxs else []
# 1) Default restack_one (contexts=None) with hidden protection shrinks to ["check"] as today (sweep unchanged)
with patch.object(pr_mod, "gh_pull", return_value=p_red), \
        patch.object(pr_mod, "own_logins", return_value={"me"}), \
        patch.object(pr_mod.common, "required_contexts", return_value=[]), \
        patch.object(pr_mod, "red_checks", side_effect=fake_red):
    code, line = pr_mod.restack_one("o/r", "tok", 66, "main", repo, dry=True)
assert code == 0 and "nothing to do" in line and seen_ctxs == [["check"]], (code, line, seen_ctxs)
# 2) Caller passes landing_contexts (hidden protection -> branch_required has check-linux) -> reaches red_road
seen_ctxs.clear()
red_called = []
with patch.object(pr_mod, "gh_pull", return_value=p_red), \
        patch.object(pr_mod, "own_logins", return_value={"me"}), \
        patch.object(pr_mod.common, "required_contexts", return_value=[]), \
        patch.object(pr_mod, "branch_required", return_value=["check", linux]), \
        patch.object(pr_mod, "red_checks", side_effect=fake_red), \
        patch.object(pr_mod, "_restack_guarded", side_effect=lambda *a: a[-1](lambda: True)), \
        patch.object(pr_mod, "red_road", side_effect=lambda *a, **k: red_called.append(a[7]) or (0, "restacked")):
    ctxs = pr_mod.landing_contexts("o/r", "main", repo, "tok")
    code, line = pr_mod.restack_one("o/r", "tok", 66, "main", repo, dry=True, contexts=ctxs)
assert code == 0 and seen_ctxs == [["check", linux]] and len(red_called) == 1, (code, line, seen_ctxs, red_called)
# 3) checks_settled honors explicit contexts without calling common.required_contexts, and fails closed on []
req_called = []
with patch.object(pr_mod.common, "required_contexts", side_effect=lambda *a: req_called.append(1) or ["check"]), \
        patch.object(pr_mod, "unstarted_contexts", return_value={}), \
        patch.object(pr_mod, "api_pages", return_value=[{"context": linux, "state": "pending"}]), \
        patch.object(pr_mod.common, "check_state", return_value=("success", "")):
    wait = pr_mod.checks_settled("o/r", head, "main", "tok", contexts=["check", linux])
    empty_wait = pr_mod.checks_settled("o/r", head, "main", "tok", contexts=[])
assert wait and linux in wait and empty_wait and not req_called, (wait, empty_wait, req_called)
with patch.object(pr_mod, "gh_pull", return_value=p_red), \
        patch.object(pr_mod, "own_logins", return_value={"me"}):
    ec, el = pr_mod.restack_one("o/r", "tok", 66, "main", repo, dry=True, contexts=[])
assert ec == 2 and "no required contexts" in el, (ec, el)
# 3b) Iterator contexts on a DIRTY PR are materialized once and forwarded to checks_settled (never exhausted)
p_dirty = dict(p_red, mergeable_state="dirty")
settled_ctxs = []
with patch.object(pr_mod, "gh_pull", return_value=p_dirty), \
        patch.object(pr_mod, "own_logins", return_value={"me"}), \
        patch.object(pr_mod, "red_checks", return_value=[]), \
        patch.object(pr_mod, "checks_settled", side_effect=lambda *a, **k: settled_ctxs.append(k.get("contexts")) or "pending"):
    ic, il = pr_mod.restack_one("o/r", "tok", 66, "main", repo, dry=True, contexts=iter(["check"]))
assert ic == 2 and "pending" in il and settled_ctxs == [["check"]], (ic, il, settled_ctxs)
# 4) CLI restack rejects --all --landing-contexts, and passes landing_contexts on single <N>
import contextlib, io
try:
    pr_mod.restack(["restack", "--all", "--landing-contexts"], "o/r", "tok", "main")
    raise AssertionError("--all --landing-contexts must exit")
except SystemExit as ex:
    assert "single" in str(ex), str(ex)
got_cli = []
with contextlib.redirect_stdout(io.StringIO()), \
        patch.object(pr_mod, "live_contexts", return_value=["check", linux]) as lc_mock, \
        patch.object(pr_mod, "restack_one", side_effect=lambda *a, **k: got_cli.append(k.get("contexts")) or (0, "ok")):
    rc1 = pr_mod.restack(["restack", "66", "--landing-contexts", "--dry-run"], "o/r", "tok", "main")
    rc2 = pr_mod.restack(["restack", "66", "--dry-run"], "o/r", "tok", "main")
assert (rc1, rc2) == (0, 0) and got_cli == [["check", linux], None] and lc_mock.call_count == 1, (rc1, rc2, got_cli)
# 5) neither live protection read answers: not now, whatever the committed file says
got_cli.clear()
with contextlib.redirect_stdout(io.StringIO()) as unread_out, \
        patch.object(pr_mod.common, "api", return_value=(502, {})), \
        patch.object(pr_mod, "restack_one", side_effect=lambda *a, **k: got_cli.append(1) or (0, "ok")):
    rc3 = pr_mod.restack(["restack", "66", "--landing-contexts"], "o/r", "tok", "main")
assert rc3 == 2 and not got_cli and "not now" in unread_out.getvalue(), (rc3, got_cli, unread_out.getvalue())
print("ok")
PY
check "$(python3 "$T/tug_contexts.py" "$PR" "$R" "$OLD" 2>&1)" "ok" "S46: restack_one and checks_settled honor caller contexts; sweep default unchanged"

echo
[ "$fails" = 0 ] && echo "restack: all passed" || echo "restack: $fails failed"
[ "$fails" = 0 ]
