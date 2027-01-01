#!/usr/bin/env bash
# Tests for bin/pr's stray check: ready and merge refuse a PR that changes a path the branch's
# `<branch>-raw` never changed. The fixture replays ec782b3 (2026-10-11): main gains docs after
# the branch forks, /finish rebuilds with `reset --soft origin/main`, and the commit deletes them.
# A throwaway repo and origin; GitHub faked; no network.   bash modules/wharf/tests/test_pr.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED   # an unattended /finish runs this check too; the cases set it themselves
unset CLAUDE_CODE_SESSION_ID   # a held launch's /finish too: pr merge refuses its session (the cases that need one set it)
B="$(cd "$(dirname "$0")/../libexec" && pwd)"   # pr sits outside bin/, reached as `regatta pr` (C1)
T=$(mktemp -d); T=$(cd "$T" && pwd -P); trap 'rm -rf "$T"' EXIT
# A mismatched run record searches transcripts next; never search the caller's real config.
export CLAUDE_CONFIG_DIR="$T/claude-config"
# the caller's config dir when it names one, else an empty scratch one: the core is the one beside this module
export REGATTA_CONFIG="${REGATTA_CONFIG:-$T/regatta-config}"; unset REGATTA_HOME REGATTA_LEGACY
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
O="$T/origin.git"; R="$T/repo"; W="$T/other"
git init -q --bare -b main "$O"
git clone -q "$O" "$R" 2>/dev/null
g() { git -C "$R" "$@"; }
mkdir -p "$R/docs" "$R/lessons"
echo base > "$R/docs/base.md"; printf 'one\n' > "$R/lessons/claude-code.md"; printf 'a\n\n\n\nz\n' > "$R/log.md"
# the plan the step cases' briefs name (queue-issues S8): S1 to S9 the branch marks done (below), so each case that expects no `Closes` tests its own
# rule, and S12 done on main already
{ printf '# A plan\n\n## Action plan\n\n'
  for n in 1 2 3 4 5 6 7 8 9; do printf -- '- **S%s — a step** — it · session `worker` | project `r` | — · after: — · status: wip\n' "$n"; done
  printf -- '- **S10 — a step** — it · session `worker` | project `r` | — · after: — · status: not started\n'
  printf -- '- **S11 — a step** — it · session `worker` | project `r` | — · after: — · status: superseded\n'
  printf -- '- **S13 — a step** — it · session `worker` | project `r` | — · after: — · status: wip\n'
  printf -- '- **S13 — a step** — it · session `worker` | project `r` | — · after: — · status: not started\n'
  printf -- '- **S12 — a step** — it · session `worker` | project `r` | — · after: — · status: done 2026-11-13\n'; } > "$R/docs/plan-2026-11-14.md"
cp "$R/docs/plan-2026-11-14.md" "$R/docs/a@b%c.md"
g add -A; g commit -qm base; g push -q origin main
# the branch: one doc of its own, and the top of a file it shares with main
g checkout -q -b claude/t/topic
for f in 'plan-2026-11-14.md' 'a@b%c.md'; do
  sed 's/status: wip/status: done 2026-11-14/' "$R/docs/$f" > "$T/plan-done"; cp "$T/plan-done" "$R/docs/$f"
done
echo mine > "$R/docs/mine.md"; printf 'a mine\n\n\n\nz\n' > "$R/log.md"; g add -A; g commit -qm "Docs: mine"
# meanwhile another session merges two docs, a lessons section and the foot of log.md (#276)
git clone -q "$O" "$W" 2>/dev/null
echo theirs > "$W/docs/theirs-a.md"; echo theirs > "$W/docs/theirs-b.md"; printf 'one\ntwo\n' > "$W/lessons/claude-code.md"
printf 'a\n\n\n\nz theirs\n' > "$W/log.md"
git -C "$W" add -A; git -C "$W" commit -qm "Docs: theirs"; git -C "$W" push -q origin main
g fetch -q origin

run() {  # run bin/pr in the repo with GitHub faked; $1 = output file, the rest = argv
  out=$1; shift
  (cd "$R" && python3 - "$B/pr" "$@" <<'PY') > "$out" 2>&1
import importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("prmod", sys.argv[1])
spec = importlib.util.spec_from_loader("prmod", loader); pr = importlib.util.module_from_spec(spec); loader.exec_module(pr)
pr.common.token = lambda: "tok"
pr.common.forge = lambda *a, **k: os.environ.get("PR_FORGE") or "github"   # the origin is a local bare repo; GitHub is what is faked here
pr.common.repo_slug = lambda url: None if os.environ.get("PR_FORGE") else "o/r"
pull = {"number": 7, "title": "WIP: x", "body": "", "draft": True, "labels": [], "html_url": "u7", "base": {"repo": {"full_name": "o/r"}},
        "head": {"sha": os.environ.get("PR_HEAD") or pr.git("rev-parse", "HEAD")}}
if os.environ.get("PR_BOARD_READY"):   # a PR `pr ready` readied: its curated title, no tool's hold note (a board land's)
    pull.update(title="Docs: board", body="Report.", draft=False)
if os.environ.get("PR_CI_HOLD"):
    pull.update(body="<!-- wharf-runs check --ci -->\n\n" + pr.common.CI_HOLD_NOTE, draft=False)
if os.environ.get("PR_OWNER_HOLD"):
    # MARK records CI provenance, not ownership of an already-present hold.
    pull.update(body="Owner hold.\n\n<!-- wharf-runs check --ci -->", draft=False)
if os.environ.get("PR_CURATED"):
    # a PR `pr ready` launched: ready, its hold spent, the curated report as its body
    pull.update(body="Report.\n\n---\nFrom `h`, curated by `/finish`.", draft=False)
if os.environ.get("PR_KEEL_NO"):   # a PR a keel-held launch readied (helm-board-ux S5): its body carries the keel's no
    pull.update(body="Report.\n\n" + pr.common.KEEL_NO_NOTE, draft=False)
if os.environ.get("PR_LABELED"):
    pull["labels"] = [{"name": "hold"}]
if os.environ.get("PR_LANDER"):   # stuck-ships S5: the lander's own hold on a ready PR a road pushes onto
    pull.update(labels=pull.get("labels", []) + [{"name": "lander-hold"}], draft=False)
if os.environ.get("PR_ASKED"):   # ci-linux-scope S5: ci-asked label already on the PR
    pull.update(labels=pull.get("labels", []) + [{"name": "ci-asked"}])
if os.environ.get("PR_ASK_PIN"):   # ci-ask-pin: pinned head SHA in the PR body
    pull["body"] = (pull.get("body") or "") + ("\n\n" if pull.get("body") else "") + "<!-- ci-asked: " + os.environ["PR_ASK_PIN"] + " -->" + os.environ.get("PR_BODY_END", "")
if os.environ.get("PR_NONE"):
    pull = None
# autofinish-run (pr ready's `lander readied`): a stand-in that records its argv, or none at all
_tool = pr.common.tool
pr.common.tool = lambda name, *a, **k: (os.environ.get("PR_AFR") or None) if name == "autofinish-run" else _tool(name, *a, **k)
pr.common.find_pr = lambda slug, name, tok=None: (dict(pull) if pull else None)
if os.environ.get("PR_LANDED"):   # GitHub's merged pull request from this branch (common.landed_pr), none open
    pr.common.landed_pr = lambda slug, name, tok=None, base=None, timeout=5: (
        print("LANDED ASKED", slug, name, base) or {"number": 9, "html_url": "u9", "merged_at": "t"})
pr.common.edit_pr = lambda slug, n, tok=None, **f: (print("EDITED") or ("body" in f and print("BODY", f["body"].replace("\n", "|"))) or dict(pull, **f))
if not (os.environ.get("PR_CI_HOLD") or os.environ.get("PR_OWNER_HOLD")):
    pr.common.ready_pr = lambda p, tok=None: print("READIED") or True
if os.environ.get("PR_MERGE_HTTP0"):   # the merge PUT got no answer in time (common.api's status 0)
    pr.common.merge_pr_waiting = lambda slug, n, tok=None, automerge=False, **kw: (print("MERGE TRIED") or (False, "HTTP 0"))
elif "PR_MERGE_REFUSED" in os.environ:   # GitHub refused the merge PUT in its own words (issue [merge-pending-check])
    pr.common.merge_pr_waiting = lambda slug, n, tok=None, automerge=False, **kw: (
        print("MERGE TRIED") or (False, os.environ["PR_MERGE_REFUSED"]))
elif not (os.environ.get("PR_MOVED") or os.environ.get("PR_CHECK_WAIT")):
    pr.common.merge_pr_waiting = lambda slug, n, tok=None, automerge=False, **kw: (print("MERGE CALLED") or (True, "ok"))
if os.environ.get("PR_CHECK_WAIT"):
    _wait = pr.common.merge_pr_waiting
    pr.common.merge_pr_waiting = lambda *a, **k: _wait(*a, **k, wait=0)
pr.common.required_contexts = lambda slug, base, tok=None: []
if os.environ.get("PR_BOARD_CHECK"):   # a required check not green on the head: pending, failed, or a job GitHub never started
    _st = os.environ["PR_BOARD_CHECK"]
    pr.common.required_contexts = lambda slug, base, tok=None: ["check"]
    pr.common.check_state = lambda slug, sha, ctx, tok=None: (
        ("pending", "the required check `check` is still running") if _st == "pending" else ("failure", "the required check `check` ended failure"))
    pr.never_started = lambda slug, sha, ctx, tok: {"check": "never started"} if _st == "never" else None
CARRY = sys.argv[2] == "carried"  # `pr carried`: say which PR number the flag gave; every other verb carries nothing
pr.carried = lambda *a, **k: ["CARRIED %s" % k.get("launched_via")] if CARRY else []
pr.common.api = lambda m, path, *a, **k: (print("API", m, path) or (
    (502, None) if ((os.environ.get("PR_LANDER_STUCK") and m == "DELETE" and path.endswith("/lander-hold"))
                    or (os.environ.get("PR_ASK_DELETE_FAIL") and m == "DELETE" and path.endswith("/ci-asked")))
    else (200, {})))
if "PR_SHIPS" in os.environ:
    # queue-issues S8: the ships repo key (an empty PR_SHIPS: none, whatever the caller's config dir holds), and a search
    # that finds the step's issue by the quoted key it was asked for; PR_STEP_MARK=off answers an issue without the
    # writer's marker, `down` no answer
    import re as _re, urllib.parse as _up
    _cl = pr.common.config_lines
    pr.common.config_lines = lambda name: ([os.environ["PR_SHIPS"]] if os.environ["PR_SHIPS"] else []) \
        if name == "helm/ships-repo" else _cl(name)
    _api0 = pr.common.api
    def _api_search(m, path, *a, **k):
        if path.startswith("/search/issues"):
            q = _up.parse_qs(_up.urlsplit(path).query)["q"][0]
            print("SEARCH", q)
            if os.environ.get("PR_STEP_MARK") == "down":
                return 0, None
            key = _re.search(r'"([^"]+)"', q).group(1)
            mark = "" if os.environ.get("PR_STEP_MARK") == "off" else "<!-- helm-issues step %s -->" % key.replace("%", "%25").replace("@", "%40")
            return 200, {"items": [{"number": 41, "body": "Key: `%s`\n%s" % (key, mark)}]}
        if m == "GET" and _re.fullmatch(r"/repos/[^/]+/[^/]+", path):   # the landing repo's own visibility
            seen = os.environ.get("PR_VISIBLE", "private")
            return (200, {"private": seen == "private"}) if seen != "unread" else (502, None)
        return _api0(m, path, *a, **k)
    pr.common.api = _api_search
    if os.environ.get("PR_NO_TOP"):   # git does not say where the checkout is
        _out = pr.branches.out
        pr.branches.out = lambda *a, **k: "" if "--show-toplevel" in a else _out(*a, **k)
    if os.environ.get("PR_OLD_PEER"):   # a wharf-runs from before the names landing_steps reads
        import types as _types
        _load = pr.common.load_source
        pr.common.load_source = lambda name, path: _types.SimpleNamespace() if name == "landing_steps_ready" else _load(name, path)
if os.environ.get("PR_BOARD_CHECKS"):   # per-context check-runs/status answers for real common.check_state + commit_status
    import json as _json, urllib.parse as _up
    _mc = _json.loads(os.environ["PR_BOARD_CHECKS"])
    pr.common.required_contexts = lambda slug, base, tok=None: list(_mc.keys())
    pr.never_started = lambda slug, sha, ctx, tok: None
    _bapi = pr.common.api
    def _board_api(m, path, *a, **k):
        if m == "GET" and path == "/repos/o/r/pulls/7":
            return 200, dict(pull)
        if m == "GET" and "/actions/workflows/automerge.yml/runs" in path and os.environ.get("PR_AM_RUNS"):
            return 200, {"workflow_runs": _json.loads(os.environ["PR_AM_RUNS"])}
        if m == "GET" and "/check-runs?check_name=" in path:
            name = _up.unquote(path.split("check_name=", 1)[1].split("&", 1)[0])
            st = _mc.get(name, "absent")
            if name == pr.LINUX_CONTEXT or st == "absent":
                return 200, {"check_runs": []}
            if st == "pending":
                return 200, {"check_runs": [{"status": "in_progress"}]}
            return 200, {"check_runs": [{"status": "completed", "conclusion": st}]}
        if m == "GET" and "/status?per_page=" in path:
            return 200, {"statuses": [{"context": c, "state": s} for c, s in _mc.items()
                                      if c == pr.LINUX_CONTEXT and s != "absent"]}
        return _bapi(m, path, *a, **k)
    pr.common.api = _board_api
if os.environ.get("PR_MOVED"):
    # the real merge wait against GitHub's answer to a merge PUT once the PR's head moved past the one named:
    # 409 and nothing merged with `sha`, the new head merged without it (queue-no-eat R11, S9)
    _api = pr.common.api
    def api(m, path, body=None, *a, **k):
        if m == "PUT" and path.endswith("/merge"):
            print("PUT", path, sorted((body or {}).items()))
            if (body or {}).get("sha") and body["sha"] != os.environ["PR_MOVED"]:
                return 409, {"message": "Head branch was modified. Review and try the merge again."}
            return 200, {"message": "Pull Request successfully merged"}
        if m == "GET" and path == "/repos/o/r/pulls/7":
            print("API", m, path)
            return 200, {"state": "open", "head": {"sha": os.environ["PR_MOVED"]}}
        return _api(m, path, body, *a, **k)
    pr.common.api = api
# the mode unreadable at the re-check (follow-ups' landing review, item 5): a helmlib whose reader raises,
# or none found — landing_mode imports it from sys.modules first, and finds it through common.tool
if os.environ.get("PR_HELM") == "raise":
    import types
    stub = types.ModuleType("helmlib")
    stub.branch_mode = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("torn"))
    sys.modules["helmlib"] = stub
elif os.environ.get("PR_HELM") == "absent":
    real_tool = pr.common.tool
    pr.common.tool = lambda name, *a, **k: None if name == "helmlib.py" else real_tool(name, *a, **k)
if sys.argv[2] == "FAILGIT":  # every git call fails: the check must refuse, never pass
    import subprocess
    real = subprocess.run
    pr.subprocess.run = lambda a, **k: real(["false"], **k) if a[0] == "git" and "diff" in a else real(a, **k)
    sys.argv[2] = "STRAYS"
if sys.argv[2] == "STRAYS":
    print("STRAYS", pr.strays("origin/main", "claude/t/topic"))
    sys.exit(0)
if sys.argv[2] == "STEPS":   # the landing's steps against the base given, whatever origin/main holds
    import landing_steps
    print("STEPS", landing_steps.landing_steps(sys.argv[3]))
    sys.exit(0)
sys.argv = ["pr"] + sys.argv[2:]
try:
    pr.main()
except SystemExit as e:
    print("EXIT", e.code if isinstance(e.code, int) else 1, e.code if not isinstance(e.code, int) else "")
PY
}

# no -raw (knowledge-commit, a branch /finish never curated): nothing to judge by
run "$T/none.out" STRAYS
has "$T/none.out" "STRAYS None" "no -raw: the check stands aside"

# the incident: back up to -raw, then reset --soft origin/main and commit -raw's tree
g branch -f claude/t/topic-raw HEAD
g reset -q --soft origin/main; g commit -qm "Docs: mine, curated"
check "$(g diff claude/t/topic-raw HEAD | wc -l | tr -d ' ')" 0 "step 9's proof is empty, as it was for ec782b3"
run "$T/bad.out" STRAYS
has "$T/bad.out" "'D docs/theirs-a.md'" "the stale rebuild: main's new doc reads as deleted"
has "$T/bad.out" "'D docs/theirs-b.md'" "  both of them"
has "$T/bad.out" "'M lessons/claude-code.md'" "  and main's edit to a file only main touched reads as undone"
has "$T/bad.out" "\"M log.md (main's edit undone)\"" "  and main's edit inside a file the branch also changed"
lacks "$T/bad.out" "docs/mine.md" "  the branch's own doc is not a stray"
run "$T/verb.out" strays
has "$T/verb.out" "pr: NOT clean — this PR changes 4 path(s)" "pr strays (step 9, before the push) refuses it, offline"
run "$T/fail.out" FAILGIT
has "$T/fail.out" "pr: could not judge the PR against -raw" "a git call that fails refuses — never reads as no strays"
run "$T/ready.out" ready --title t --body-file /dev/null
has "$T/ready.out" "pr: NOT readied — this PR changes 4 path(s) that claude/t/topic-raw" "pr ready refuses it"
lacks "$T/ready.out" "EDITED" "  before the PR is touched"
lacks "$T/ready.out" "READIED" "  and it stays a draft"
run "$T/merge.out" merge
has "$T/merge.out" "pr: NOT merged — " "pr merge refuses it too"
lacks "$T/merge.out" "MERGE CALLED" "  before asking GitHub to merge"
has "$T/ready.out" "git reset -q --hard claude/t/topic-raw" "  and says to rebuild from -raw, not to back the bad tree up again"
run "$T/ok.out" ready --title t --body-file /dev/null --drops-ok
has "$T/ok.out" "READIED" "--drops-ok: a PR that means it goes through"
CLAUDE_UNATTENDED=1 run "$T/un.out" ready --title t --body-file /dev/null --drops-ok
has "$T/un.out" "--drops-ok is refused unattended" "  but never in an unattended run"
lacks "$T/un.out" "READIED" "  which stays a draft"

# the step-8 way: reset to the merge-base with main, commit, rebase on origin/main
g reset -q --hard claude/t/topic-raw
g reset -q --soft "$(g merge-base main HEAD)"; g commit -qm "Docs: mine, curated"
run "$T/step9.out" strays
has "$T/step9.out" "strays: none" "step 9, before the rebase: main's newer copies are not missing yet, so nothing stray"
g rebase -q origin/main
check "$(g show HEAD:log.md | tr '\n' '|')" "a mine||||z theirs|" "  the rebase keeps both edits to the shared file"
run "$T/good.out" STRAYS
has "$T/good.out" "STRAYS []" "rebuilt from the merge-base and rebased: no strays"
run "$T/good-ready.out" ready --title t --body-file /dev/null
has "$T/good-ready.out" "READIED" "  and pr ready readies it"
lacks "$T/good-ready.out" "Closes" "  a landing whose brief names no step gets no Closes line (queue-issues S8)"
mkdir -p "$R/.git/claude"; printf 'Task: build it\nSteps: S3, S4 of `docs/plan-2026-11-14.md`\n' > "$R/.git/claude/landing-brief.md"
PR_SHIPS=o/logbook run "$T/step-ready.out" ready --title t --body-file /dev/null
has "$T/step-ready.out" 'SEARCH repo:o/logbook is:issue label:step in:body "' "a step's landing searches the ships repo for its step's issue"
has "$T/step-ready.out" 'docs/plan-2026-11-14.md#S4"' "  one search per step the brief's Steps: line names"
has "$T/step-ready.out" "Closes o/logbook#41|" "  and its body closes the step's issue (the keyword before the hold lifts)"
has "$T/step-ready.out" "READIED" "  then readies it"
printf 'x\n\nCloses o/logbook#411\n' > "$T/body41"
PR_SHIPS=o/logbook run "$T/step-41.out" ready --title t --body-file "$T/body41"
has "$T/step-41.out" "Closes o/logbook#41|" "  a body holding #411 still gets #41 (whole lines, not a substring)"
PR_SHIPS=o/logbook PR_STEP_MARK=off run "$T/step-nomark.out" ready --title t --body-file /dev/null
lacks "$T/step-nomark.out" "Closes" "  a search hit without the writer's marker closes nothing"
PR_SHIPS=o/logbook PR_STEP_MARK=down run "$T/step-down.out" ready --title t --body-file /dev/null
check "$(grep -c '^SEARCH' "$T/step-down.out")" 1 "  a search GitHub does not answer is the last one"
has "$T/step-down.out" "READIED" "    and the landing never waits on it"
PR_SHIPS= run "$T/step-noships.out" ready --title t --body-file /dev/null
lacks "$T/step-noships.out" "/search/issues" "  no helm/ships-repo: no search"
for v in public unread; do
  PR_SHIPS=o/logbook PR_VISIBLE=$v run "$T/step-$v.out" ready --title t --body-file /dev/null
  lacks "$T/step-$v.out" "o/logbook" "  a landing repo that reads $v never names the ships repo, nor searches it"
  has "$T/step-$v.out" "READIED" "    and is readied all the same"
done
PR_SHIPS=o/logbook PR_NO_TOP=1 run "$T/step-notop.out" ready --title t --body-file /dev/null
lacks "$T/step-notop.out" "o/logbook" "  nor does a checkout git does not place, which no scope or guard was asked of"
printf 'Steps: S1 of docs/a@b%%c.md\n' > "$T/at.md"; cp "$R/.git/claude/landing-brief.md" "$T/kept.md"; cp "$T/at.md" "$R/.git/claude/landing-brief.md"
PR_SHIPS=o/logbook run "$T/step-at.out" ready --title t --body-file /dev/null
has "$T/step-at.out" "Closes o/logbook#41|" "  a doc's odd characters are encoded in the marker as the writer encodes them"
cp "$T/kept.md" "$R/.git/claude/landing-brief.md"
# a preparation's receipt (wharf-runs' landingready): the earlier briefs it carries count; another branch's counts for nothing
RJ="$R/.git/claude/landing-ready.json"
printf '{"branch":"claude/t/topic","brief_path":"docs/handoff/2026-11-14-topic.md","intent":"Steps: S3 of docs/plan-2026-11-14.md\\n","carried":[["docs/handoff/2026-11-13-topic.md","Steps: S6 of docs/plan-2026-11-14.md\\n"]],"older":[["docs/handoff/2026-11-12-topic.agents.json","Steps: S8 of docs/plan-2026-11-14.md"]]}\n' > "$RJ"
PR_SHIPS=o/logbook run "$T/step-carried.out" ready --title t --body-file /dev/null
has "$T/step-carried.out" 'docs/plan-2026-11-14.md#S3"' "a prepared landing searches for its own brief's step"
has "$T/step-carried.out" 'docs/plan-2026-11-14.md#S6"' "  and for the step of a brief its receipt carries"
lacks "$T/step-carried.out" '#S8"' "  a carried sidecar is no brief"
printf '{"branch":"claude/t/another"}\n' > "$RJ"
PR_SHIPS=o/logbook run "$T/step-otherwt.out" ready --title t --body-file /dev/null
lacks "$T/step-otherwt.out" "Closes" "  a saved brief whose receipt is another branch's closes nothing"
for v in '{"branch":"claude/t/topic","brief":null,"intent":null}' '{"branch":'; do
  printf '%s\n' "$v" > "$RJ"
  PR_SHIPS=o/logbook run "$T/step-nointent.out" ready --title t --body-file /dev/null
  lacks "$T/step-nointent.out" "Closes" "  nor does an earlier branch's saved brief under a receipt that holds none: $v"
done
rm -f "$R/.git/claude/landing-brief.md" "$RJ"
# a build prepared in another worktree or on another host leaves no receipt here: its brief is only in the intent that
# preparation published, live (intent.json) or retired by its loop's end (carried.json), as this clone holds the refs
intent() {  # intent REF FILE JSON: a one-file commit at REF, as landingready publishes one
  g update-ref "$1" "$(g commit-tree "$(printf '100644 blob %s\t%s\n' "$(printf '%s\n' "$3" | g hash-object -w --stdin)" "$2" | g mktree)" -m intent)"
}
SEEN=refs/build-intent-origin/claude/t/topic; OWN=refs/build-intent/claude/t/topic
live() { printf '{"bundle":{},"receipt":{%s,"brief_path":"docs/handoff/2026-11-14-topic.md","intent":"Steps: %s of docs/plan-2026-11-14.md\\n"}}' "$1" "$2"; }
ended() { printf '{"branch":"claude/t/topic","carried":[["docs/handoff/2026-11-13-topic.md","Steps: %s of docs/plan-2026-11-14.md\\n"]]}' "$1"; }
PR_SHIPS=o/logbook run "$T/step-noref.out" ready --title t --body-file /dev/null
lacks "$T/step-noref.out" "SEARCH" "no receipt and no published intent here: no step is asked for"
intent "$SEEN" intent.json "$(live '"branch":"claude/t/topic"' S3)"
PR_SHIPS=o/logbook run "$T/step-pub.out" ready --title t --body-file /dev/null
has "$T/step-pub.out" 'docs/plan-2026-11-14.md#S3"' "a landing with no receipt reads its brief from the published intent this clone holds"
has "$T/step-pub.out" "Closes o/logbook#41|" "  and closes that step's issue"
intent "$OWN" carried.json "$(ended S6)"
printf '{"branch":"claude/t/another"}\n' > "$RJ"
PR_SHIPS=o/logbook run "$T/step-pub2.out" ready --title t --body-file /dev/null
has "$T/step-pub2.out" 'docs/plan-2026-11-14.md#S6"' "  one its loop's end retired counts, beside another branch's receipt"
has "$T/step-pub2.out" 'docs/plan-2026-11-14.md#S3"' "    and origin's copy beside this clone's own"
printf '{"branch":"claude/t/topic","brief_path":"docs/handoff/2026-11-14-topic.md","intent":"Steps: S4 of docs/plan-2026-11-14.md\\n"}\n' > "$RJ"
PR_SHIPS=o/logbook run "$T/step-own.out" ready --title t --body-file /dev/null
has "$T/step-own.out" 'docs/plan-2026-11-14.md#S4"' "  this branch's own receipt here is the evidence"
lacks "$T/step-own.out" '#S3"' "    and the published intent is not read beside it"
rm -f "$RJ"
KEYED=$(python3 -c 'import hashlib; print(hashlib.sha256(b"claude/t/topic").hexdigest())')
intent "$SEEN" intent.json "$(live "\"branch_key\":\"$KEYED\"" S5)"; intent "$OWN" intent.json '{"receipt":'
PR_SHIPS=o/logbook run "$T/step-key.out" ready --title t --body-file /dev/null
has "$T/step-key.out" 'docs/plan-2026-11-14.md#S5"' "  a payload that names its branch by key reads, beside a ref that does not"
intent "$SEEN" intent.json "$(live '"branch":"claude/t/another"' S3)"
PR_SHIPS=o/logbook run "$T/step-pubother.out" ready --title t --body-file /dev/null
lacks "$T/step-pubother.out" "SEARCH" "  and one that names another branch counts for nothing"
has "$T/step-pubother.out" "READIED" "    while the landing goes on"
g update-ref -d "$SEEN"; g update-ref -d "$OWN"
printf '{"branch":"claude/t/topic","brief_path":"docs/handoff/2026-11-13-topic.md","intent":"Steps: S3 of docs/plan-2026-11-14.md\\n"}\n' > "$RJ"
head1=$(g rev-parse HEAD); mkdir -p "$R/docs/handoff"
printf 'Steps: S4 of ./docs/plan-2026-11-14.md\n' > "$R/docs/handoff/2026-11-14-topic.md"; g add docs/handoff; g commit -qm "Seed: the next step"
PR_SHIPS=o/logbook run "$T/step-both.out" ready --title t --body-file /dev/null --drops-ok
has "$T/step-both.out" 'docs/plan-2026-11-14.md#S3"' "a branch prepared once and built on names the prepared step"
has "$T/step-both.out" ':docs/plan-2026-11-14.md#S4"' "  and the step of its newer brief, which ran no preparation, under its path's plain spelling"
mv "$RJ" "$T/receipt.json"; PR_SHIPS=o/logbook PR_OLD_PEER=1 run "$T/step-oldpeer.out" ready --title t --body-file /dev/null --drops-ok
has "$T/step-oldpeer.out" 'docs/plan-2026-11-14.md#S4"' "  which an older wharf-runs beside this wharf does not drop"
mv "$T/receipt.json" "$RJ"
printf 'Steps: S5, S10, S11, S12, S13 of docs/record/plan-2026-11-14.md\nSteps: S1 of docs/gone.md\n' > "$R/docs/handoff/2026-11-13-topic.md"; g add docs/handoff; g commit -qm "Seed: again"
PR_SHIPS=o/logbook run "$T/step-path.out" ready --title t --body-file /dev/null --drops-ok
has "$T/step-path.out" 'docs/plan-2026-11-14.md#S5"' "  a brief seeded again on the saved one's path names its step"
has "$T/step-path.out" 'docs/plan-2026-11-14.md#S3"' "    beside the saved one's"
lacks "$T/step-path.out" '#S10"' "    but not the step its doc has not started: seeded, never built"
lacks "$T/step-path.out" '#S12"' "    nor one main's doc marks done already: an earlier landing's, which a person may have opened again"
lacks "$T/step-path.out" '#S13"' "    nor one whose last line in the plan reads undone"
lacks "$T/step-path.out" 'docs/record/' "    and an archived doc's path gives its step the one key"
lacks "$T/step-path.out" '#S11"' "    nor the superseded one: its close is as not planned"
lacks "$T/step-path.out" 'docs/gone.md' "    nor one whose doc is not on the branch"
g rm -q docs/handoff/2026-11-13-topic.md docs/handoff/2026-11-14-topic.md; g commit -qm "wrap-up of both"
PR_SHIPS=o/logbook run "$T/step-hid.out" ready --title t --body-file /dev/null --drops-ok
has "$T/step-hid.out" 'docs/plan-2026-11-14.md#S5"' "  once /finish removed it, the saved one on its path does not hide it"
lacks "$T/step-hid.out" '#S10"' "    and its step never built is still left out"
rm -f "$RJ"
PR_SHIPS=o/logbook run "$T/step-two.out" ready --title t --body-file /dev/null --drops-ok
has "$T/step-two.out" 'docs/plan-2026-11-14.md#S5"' "two briefs /finish removed in one commit both count: the older's step"
has "$T/step-two.out" 'docs/plan-2026-11-14.md#S4"' "  and the newer's"
lacks "$T/step-two.out" '#S3"' "  with no receipt, nothing of the saved one's"
(R="$R/docs"; PR_SHIPS=o/logbook run "$T/step-sub.out" ready --title t --body-file /dev/null --drops-ok)
has "$T/step-sub.out" 'docs/plan-2026-11-14.md#S4"' "  asked from a subfolder too"
printf 'Task: the same step of the same plan, in the same words\nSteps: S7 of docs/plan-2026-11-14.md\n' > "$T/s7.md"
mkdir -p "$R/docs/handoff"; cp "$T/s7.md" "$R/docs/handoff/2026-11-15-topic.md"; g add docs/handoff; g commit -qm "Seed: S7"
g mv docs/handoff/2026-11-15-topic.md docs/handoff/2026-11-16-topic.md
sed 's/S7/S8/' "$T/s7.md" > "$R/docs/handoff/2026-11-16-topic.md"; g add docs/handoff
g commit -qm "Seed: S8 in its place"
check "$(g show --format= --name-status HEAD | cut -c1)" R "  (git reads the fixture's swap of two briefs as a rename)"
PR_SHIPS=o/logbook run "$T/step-swap.out" ready --title t --body-file /dev/null --drops-ok
has "$T/step-swap.out" 'docs/plan-2026-11-14.md#S8"' "a brief swapped for the next one's in one commit: the new one's step"
has "$T/step-swap.out" 'docs/plan-2026-11-14.md#S7"' "  the replaced one's"
has "$T/step-swap.out" 'docs/plan-2026-11-14.md#S4"' "  and those an earlier commit removed"
g reset -q --hard "$head1"
# the landing review's cases: a brief main holds already, one with a stray byte, a plan archived since, a worktree
# outside the checkout
mkdir -p "$R/docs/handoff" "$R/docs/record"
printf 'Steps: S3 of docs/plan-2026-11-14.md\n' > "$R/docs/handoff/2026-11-14-topic.md"; g checkout -q origin/main -- docs/plan-2026-11-14.md; g add docs; g commit -qm "main's: an earlier part's brief"
g checkout -q HEAD~1 -- docs/plan-2026-11-14.md
printf 'Steps: S4 of docs/plan-2026-11-14.md\n' > "$R/docs/handoff/2026-11-14-topic.md"; g add docs; g commit -qm "Seed: S4 on its path"
run "$T/step-onmain.out" STEPS HEAD~1
has "$T/step-onmain.out" "docs/plan-2026-11-14.md#S4']" "a brief main holds and the branch changed names its step"
g reset -q --hard "$head1"; mkdir -p "$R/docs/handoff" "$R/docs/record"
printf 'Task: caf\351\nSteps: S5 of docs/plan-2026-11-14.md\nSteps: S6 of docs/old-2026-11-01.md\n' > "$R/docs/handoff/2026-11-14-topic.md"
{ cat "$R/docs/plan-2026-11-14.md"; printf '\nCaf\351\n'; } > "$R/docs/record/old-2026-11-01.md"
g add docs; g commit -qm "Seed: S5, S6"
PR_SHIPS=o/logbook run "$T/step-byte.out" ready --title t --body-file /dev/null --drops-ok
has "$T/step-byte.out" 'docs/plan-2026-11-14.md#S5"' "a brief holding a byte that is not UTF-8 still names its step"
has "$T/step-byte.out" 'docs/old-2026-11-01.md#S6"' "  and a plan archived under docs/record/ is read, under the key its brief gave"
g checkout -q --detach; g worktree add -q "$T/outside" claude/t/topic
(R="$T/outside"; PR_SHIPS=o/logbook run "$T/step-out.out" ready --title t --body-file /dev/null --drops-ok)
has "$T/step-out.out" "\"$R:docs/plan-2026-11-14.md#S5\"" "  a worktree outside the checkout asks for its checkout's step key"
git -C "$T/outside" checkout -q --detach; g checkout -q claude/t/topic
g reset -q --hard "$head1"
# the brief /finish's step 5 removed: its -raw backup added it and took it out again, so the curated PR adds none
raw0=$(g rev-parse claude/t/topic-raw); head0=$(g rev-parse HEAD)
g checkout -q -B scratch-brief claude/t/topic-raw; mkdir -p "$R/docs/handoff"
printf 'Task: build it\nSteps: S5 of docs/plan-2026-11-14.md\n' > "$R/docs/handoff/2026-11-14-topic.md"
printf 'Steps: S9 of docs/plan-2026-11-14.md\n' > "$R/docs/handoff/2026-11-14-other.md"
printf 'Steps: S2 of docs/plan-2026-11-14.md\n' > "$R/docs/handoff/2026-11-15-long-topic.md"
g add docs/handoff; g commit -qm "seed"; g rm -q docs/handoff/2026-11-14-topic.md docs/handoff/2026-11-14-other.md; g commit -qm "wrap-up"
g rm -q docs/handoff/2026-11-15-long-topic.md; g commit -qm "wrap-up, later"   # the newest deletion the glob matches
g branch -f claude/t/topic-raw HEAD; g checkout -q claude/t/topic; check "$(g rev-parse HEAD)" "$head0" "  (the fixture's PR head is unchanged)"
PR_SHIPS=o/logbook run "$T/step-raw.out" ready --title t --body-file /dev/null --drops-ok
has "$T/step-raw.out" 'docs/plan-2026-11-14.md#S5"' "a landing whose brief /finish removed reads it from its -raw backup"
lacks "$T/step-raw.out" '#S9"' "  only the brief of its own topic"
lacks "$T/step-raw.out" '#S2"' "  not a longer topic that ends in it"
has "$T/step-raw.out" "Closes o/logbook#41|" "  and closes that step's issue"
# …and a next step's seed the PR still adds is no landing of that step
printf 'Steps: S7 of docs/plan-2026-11-14.md\n' > "$T/next.md"; mkdir -p "$R/docs/handoff"; cp "$T/next.md" "$R/docs/handoff/2026-11-15-next.md"
g add docs/handoff; g commit -qm "Seed: next"
PR_SHIPS=o/logbook run "$T/step-next.out" ready --title t --body-file /dev/null --drops-ok
lacks "$T/step-next.out" '#S7"' "another topic's brief the PR adds names no step of this landing"
has "$T/step-next.out" 'docs/plan-2026-11-14.md#S5"' "  its own removed brief still does"
g reset -q --hard "$head0"
g branch -f claude/t/topic-raw "$raw0"; g branch -q -D scratch-brief
# S8: the ready action freezes the checked head in its owning finish's protected state.
GD=$(g rev-parse --absolute-git-dir); mkdir -p "$GD/claude"
printf '{"session":"ready-fixture","ended":null}\n' > "$GD/claude/autofinish.json"
CLAUDE_CODE_SESSION_ID=ready-fixture run "$T/ready-head.out" ready --title t --body-file /dev/null
has "$T/ready-head.out" "READIED" "a finish with an owned state is readied"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["ready_head"],d["ready_pr"],d["ready_branch"])' "$GD/claude/autofinish.json")" \
  "$(g rev-parse HEAD) 7 claude/t/topic" "ready records the PR and exact head in the owning session's state"
# head-moved-own-push: a landing that fixes itself and readies again keeps both heads, the last as ready_head
FIRST=$(g rev-parse HEAD); g commit -q --allow-empty -m "Docs: mine, a fix"
CLAUDE_CODE_SESSION_ID=ready-fixture run "$T/ready-again.out" ready --title t --body-file /dev/null
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["ready_head"]," ".join(d["ready_heads"]))' "$GD/claude/autofinish.json")" \
  "$(g rev-parse HEAD) $FIRST $(g rev-parse HEAD)" "  a second ready keeps the first head beside the new one"
CLAUDE_CODE_SESSION_ID=ready-fixture run "$T/ready-same.out" ready --title t --body-file /dev/null
check "$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["ready_heads"]))' "$GD/claude/autofinish.json")" \
  "2" "  readying the same head again adds nothing"
g reset -q --hard "$FIRST"
# ci-push-head-owned: pr ready serializes on autofinish.json.rw.lock and preserves check --ci's ci_pushed_heads
printf '{"session":"ready-fixture","ended":null}\n' > "$GD/claude/autofinish.json"
cat > "$T/hold_rw.py" <<'PY'
import fcntl, json, sys, time
from pathlib import Path
lk = open(sys.argv[1], "a")
fcntl.flock(lk.fileno(), fcntl.LOCK_EX)
Path(sys.argv[2]).write_text("1")
deadline = time.monotonic() + 20
while not Path(sys.argv[3]).exists() and time.monotonic() < deadline:
    time.sleep(0.02)
p = Path(sys.argv[4])
d = json.loads(p.read_text())
d["ci_pushed_branch"] = "claude/t/topic"
d["ci_pushed_heads"] = ["c" * 40]
p.write_text(json.dumps(d) + "\n")
lk.close()
PY
rm -f "$T/rw.held" "$T/rw.go"
python3 "$T/hold_rw.py" "$GD/claude/autofinish.json.rw.lock" "$T/rw.held" "$T/rw.go" "$GD/claude/autofinish.json" &
RW_PID=$!
python3 -c 'import sys, time; from pathlib import Path
d = time.monotonic() + 10
while not Path(sys.argv[1]).exists() and time.monotonic() < d: time.sleep(0.02)
assert Path(sys.argv[1]).exists()' "$T/rw.held"
(PYTHONUNBUFFERED=1 CLAUDE_CODE_SESSION_ID=ready-fixture run "$T/ready-rw.out" ready --title t --body-file /dev/null) &
RD_PID=$!
# judged while the lock is held: EDITED is printed just before the receipt, READIED just after it
python3 -c 'import sys, time; from pathlib import Path
d = time.monotonic() + 8
while "EDITED" not in (Path(sys.argv[1]).read_text() if Path(sys.argv[1]).exists() else "") and time.monotonic() < d: time.sleep(0.02)
time.sleep(0.5)' "$T/ready-rw.out"
has "$T/ready-rw.out" "EDITED" "pr ready reached its receipt while autofinish.json.rw.lock was held"
lacks "$T/ready-rw.out" "READIED" "  and waits there"
lacks "$GD/claude/autofinish.json" "ready_head" "  with nothing written"
: > "$T/rw.go"
wait "$RW_PID" "$RD_PID"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("ready_head"), d.get("ci_pushed_branch"), " ".join(d.get("ci_pushed_heads") or []))' "$GD/claude/autofinish.json")" \
  "$FIRST claude/t/topic cccccccccccccccccccccccccccccccccccccccc" "ready waits on autofinish.json.rw.lock and keeps check --ci push receipts"
PR_HEAD=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa CLAUDE_CODE_SESSION_ID=ready-fixture run "$T/ready-moved.out" ready --title t --body-file /dev/null
has "$T/ready-moved.out" "PR head is not this finish's checked HEAD" "a moved PR head refuses before readiness"
lacks "$T/ready-moved.out" "READIED" "  the mismatched PR is never readied"
rm -f "$GD/claude/autofinish.json" "$GD/claude/autofinish.json.rw.lock"
PR_CI_HOLD=1 run "$T/ci-ready.out" ready --title t --body-file /dev/null
has "$T/ci-ready.out" "API DELETE /repos/o/r/issues/7/labels/hold" "curation carries CI hold ownership across the body edit and releases it"
PR_CI_HOLD=1 run "$T/ci-held.out" ready --hold --title t --body-file /dev/null
has "$T/ci-held.out" "API POST /repos/o/r/issues/7/labels" "an explicit landing hold replaces CI's hold"
lacks "$T/ci-held.out" "API DELETE" "  ready leaves the explicit hold in place"
PR_OWNER_HOLD=1 run "$T/owner-held.out" ready --title t --body-file /dev/null
lacks "$T/owner-held.out" "API DELETE" "an owner's hold stays even when CI's provenance marker is present"
has "$T/owner-held.out" "EDITED" "  the final report can still replace the body"
# stuck-ships S5: pr ready takes the lander's own hold off for any reason, then clears its record; never the owner's
# python, as pr runs the real one (sys.executable); validate the exact lander readied argv (AGENTS.md's peer-stub trap)
cat > "$T/afr" <<PY
import os, sys
a = sys.argv[1:]
if len(a) != 4 or a[:3] != ["lander", "readied", "--worktree"] or not os.path.isdir(a[3]):
    sys.exit("bad autofinish-run argv: %r" % (a,))
open("$T/afr.log", "a").write(" ".join(a) + "\n")
PY
PR_LANDER=1 PR_AFR="$T/afr" run "$T/lander-ready.out" ready --title t --body-file /dev/null
has "$T/lander-ready.out" "API DELETE /repos/o/r/issues/7/labels/lander-hold" "pr ready takes a lander-hold off the PR it readies"
has "$T/afr.log" "lander readied --worktree $R" "  then autofinish-run's lander readied clears this Mac's record of it"
PR_LANDER=1 PR_LABELED=1 PR_AFR="$T/afr" run "$T/lander-owner.out" ready --title t --body-file /dev/null
has "$T/lander-owner.out" "API DELETE /repos/o/r/issues/7/labels/lander-hold" "a lander-hold beside the owner's hold comes off"
lacks "$T/lander-owner.out" "API DELETE /repos/o/r/issues/7/labels/hold " "  the owner's hold stays"
check "$(grep -c 'labels/hold$' "$T/lander-owner.out")" "0" "  no DELETE of hold at all"
PR_LANDER=1 run "$T/lander-held.out" ready --hold --title t --body-file /dev/null
has "$T/lander-held.out" "API POST /repos/o/r/issues/7/labels" "/finish --hold on a lander-hold PR labels it hold"
has "$T/lander-held.out" "API DELETE /repos/o/r/issues/7/labels/lander-hold" "  and the lander's hold comes off"
PR_LABELED=1 run "$T/lander-later.out" ready --title t --body-file /dev/null
check "$(grep -c 'API DELETE' "$T/lander-later.out")" "0" "  a later ready leaves that hold on (no one-shot mark)"
PR_LANDER=1 PR_LANDER_STUCK=1 run "$T/lander-stuck.out" ready --title t --body-file /dev/null
check "$(grep -c 'API DELETE /repos/o/r/issues/7/labels/lander-hold' "$T/lander-stuck.out")" "2" "a lander-hold GitHub will not take off: asked twice"
has "$T/lander-stuck.out" "still carries \`lander-hold\` — run \`pr ready\` again" "  then pr ready fails, naming the label (round 3)"
lacks "$T/lander-stuck.out" "EXIT 0" "  never an exit 0 the finish reads as launched"
run "$T/lander-none.out" ready --title t --body-file /dev/null
lacks "$T/lander-none.out" "lander-hold" "a PR with no lander-hold: nothing taken off"
# pr hold: /finish 11.2's hold before it pushes onto a launched PR, through the token (no gh unattended)
PR_CURATED=1 run "$T/hold.out" hold
has "$T/hold.out" "BODY Report." "pr hold on a launched PR keeps its body"
has "$T/hold.out" "<!-- wharf-runs check --ci -->" "  adds build CI's marker"
has "$T/hold.out" "Build CI labelled this pull request" "  and the ownership note pr ready spends"
has "$T/hold.out" "API POST /repos/o/r/issues/7/labels" "  and labels it hold"
PR_CURATED=1 PR_LABELED=1 run "$T/hold-owner.out" hold
has "$T/hold-owner.out" "already held by its owner" "pr hold leaves an owner's unmarked hold alone"
lacks "$T/hold-owner.out" "EDITED" "  claims nothing in the body"
lacks "$T/hold-owner.out" "API POST" "  and adds no label"
PR_CI_HOLD=1 PR_LABELED=1 run "$T/hold-again.out" hold
lacks "$T/hold-again.out" "EDITED" "pr hold on its own hold writes no second note"
has "$T/hold-again.out" "held for build CI" "  and says it is held"
run "$T/hold-opt.out" hold --x
has "$T/hold-opt.out" "pr hold: no options" "pr hold takes no options"
# pr ask-ci and pr ready's ci-asked removal order (ci-linux-scope S5 / ci-solid S13 / ci-ask-pin)
ASK_HEAD=$(g rev-parse HEAD)
PR_OWNER_HOLD=1 PR_LABELED=1 run "$T/ask-ci.out" ask-ci
has "$T/ask-ci.out" "BODY Owner hold.||<!-- wharf-runs check --ci -->||<!-- ci-asked: $ASK_HEAD -->" "pr ask-ci pins HEAD in the PR body while keeping owner text"
lacks "$T/ask-ci.out" "CI_HOLD_NOTE" "  leaving an owner's unmarked hold unclaimed"
lacks "$T/ask-ci.out" "build CI added" "  never adding a tool hold note"
has "$T/ask-ci.out" "API POST /repos/o/r/labels" "pr ask-ci ensures the ci-asked label exists"
has "$T/ask-ci.out" "API POST /repos/o/r/issues/7/labels" "  and labels the PR ci-asked through the token"
has "$T/ask-ci.out" "labelled \`ci-asked\` for ${ASK_HEAD:0:12}" "  reporting the pinned head"
lacks "$T/ask-ci.out" "labels/ci-round" "  and a plain ask (a round's) leaves ci-round as it is"
PR_OWNER_HOLD=1 PR_LABELED=1 run "$T/ask-full.out" ask-ci --full
has "$T/ask-full.out" "API DELETE /repos/o/r/issues/7/labels/ci-round" "pr ask-ci --full (/finish's) takes ci-round off (ci-churn S1)"
d="$(grep -n 'labels/ci-round' "$T/ask-full.out" | head -1 | cut -d: -f1)"; a="$(grep -n 'issues/7/labels$' "$T/ask-full.out" | head -1 | cut -d: -f1)"
if [ -n "$d" ] && [ -n "$a" ] && [ "$d" -lt "$a" ]; then echo "  ok   before it adds ci-asked, so the landing's push runs the full road"
else echo "  FAIL before it adds ci-asked (ci-round at ${d:-none}, ci-asked at ${a:-none})"; fails=$((fails+1)); fi
# already ci-asked for an older head, with HEAD already on origin: repins body and bounces ci-asked
OLD_PIN=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
PR_OWNER_HOLD=1 PR_LABELED=1 PR_ASKED=1 PR_ASK_PIN=$OLD_PIN PR_HEAD=$ASK_HEAD run "$T/ask-ci-bounce.out" ask-ci
has "$T/ask-ci-bounce.out" "<!-- ci-asked: $ASK_HEAD -->" "pr ask-ci replaces a stale ask pin with HEAD"
lacks "$T/ask-ci-bounce.out" "$OLD_PIN" "  removing the old pin"
has "$T/ask-ci-bounce.out" "API DELETE /repos/o/r/issues/7/labels/ci-asked" "  bouncing ci-asked when HEAD is already on origin"
check "$(python3 -c 'import sys; t=open(sys.argv[1]).read(); print(t.index("DELETE /repos/o/r/issues/7/labels/ci-asked") < t.index("EDITED") < t.index("POST /repos/o/r/issues/7/labels"))' "$T/ask-ci-bounce.out")" \
  "True" "  taking ci-asked off before writing the pin, and re-POSTing it after"
PR_OWNER_HOLD=1 PR_LABELED=1 PR_ASKED=1 PR_ASK_PIN=$OLD_PIN PR_HEAD=$ASK_HEAD PR_ASK_DELETE_FAIL=1 run "$T/ask-ci-bounce-fail.out" ask-ci
has "$T/ask-ci-bounce-fail.out" "could not be labelled \`ci-asked\` (HTTP 502)" "pr ask-ci fails cleanly when bouncing DELETE fails"
lacks "$T/ask-ci-bounce-fail.out" "API POST /repos/o/r/issues/7/labels" "  without falsely re-POSTing after a failed bounce"
lacks "$T/ask-ci-bounce-fail.out" "EDITED" "  and leaves the old pin, so the next ask bounces again (never HEAD's pin under a label that fired nothing)"
# already ci-asked and already pinned to HEAD on origin: leaves in-flight run undisturbed (no bounce, no edit)
PR_OWNER_HOLD=1 PR_LABELED=1 PR_ASKED=1 PR_ASK_PIN=$ASK_HEAD PR_HEAD=$ASK_HEAD run "$T/ask-ci-same.out" ask-ci
lacks "$T/ask-ci-same.out" "EDITED" "pr ask-ci when already pinned to HEAD does not rewrite the body"
lacks "$T/ask-ci-same.out" "API DELETE /repos/o/r/issues/7/labels/ci-asked" "  and never bounces ci-asked (keeps in-flight run)"
PR_OWNER_HOLD=1 PR_LABELED=1 PR_ASKED=1 PR_ASK_PIN=$ASK_HEAD PR_BODY_END=$'\r\n' PR_HEAD=$ASK_HEAD run "$T/ask-ci-same-crlf.out" ask-ci
lacks "$T/ask-ci-same-crlf.out" "EDITED" "  and a trailing CRLF on an already-pinned body still avoids rewriting it"
lacks "$T/ask-ci-same-crlf.out" "API DELETE /repos/o/r/issues/7/labels/ci-asked" "  without bouncing ci-asked"
# already ci-asked for an older head, with a new HEAD not yet pushed: repins body without bouncing
PR_OWNER_HOLD=1 PR_LABELED=1 PR_ASKED=1 PR_ASK_PIN=$OLD_PIN PR_HEAD=$OLD_PIN run "$T/ask-ci-nobounce.out" ask-ci
has "$T/ask-ci-nobounce.out" "<!-- ci-asked: $ASK_HEAD -->" "pr ask-ci before a push repins to HEAD"
lacks "$T/ask-ci-nobounce.out" "API DELETE /repos/o/r/issues/7/labels/ci-asked" "  without bouncing ci-asked when a push follows"
PR_NONE=1 run "$T/ask-none.out" ask-ci
has "$T/ask-none.out" "no open pull request for claude/t/topic — nothing to ask" "pr ask-ci with no open PR is a quiet no-op"
lacks "$T/ask-none.out" "EXIT" "  exiting 0"
run "$T/ask-opt.out" ask-ci --x
has "$T/ask-opt.out" "pr ask-ci: the one option is --full" "pr ask-ci refuses unknown options"
printf 'Curated report.\n\n<!-- ci-asked: %s -->\n' "$ASK_HEAD" > "$T/ready-pin-body.md"
PR_CI_HOLD=1 PR_LABELED=1 PR_ASKED=1 run "$T/ready-ask.out" ready --title t --body-file "$T/ready-pin-body.md"
lacks "$T/ready-ask.out" "<!-- ci-asked:" "pr ready strips any ci-asked pin from the curated body"
has "$T/ready-ask.out" "API DELETE /repos/o/r/issues/7/labels/ci-asked" "pr ready removes ci-asked"
has "$T/ready-ask.out" "API DELETE /repos/o/r/issues/7/labels/hold" "  and releases build CI's hold"
check "$(python3 -c 'import sys; t=open(sys.argv[1]).read(); print(t.index("labels/ci-asked") < t.index("labels/hold"))' "$T/ready-ask.out")" \
  "True" "  removing ci-asked BEFORE hold (automerge.yml concurrency safety)"
PR_LANDER=1 PR_ASKED=1 run "$T/ready-ask-lander.out" ready --title t --body-file /dev/null
check "$(python3 -c 'import sys; t=open(sys.argv[1]).read(); print(t.index("labels/ci-asked") < t.index("labels/lander-hold"))' "$T/ready-ask-lander.out")" \
  "True" "  and removing ci-asked BEFORE lander-hold"
CR="$(cd "$(dirname "$0")/../.." && pwd)/wharf-runs/bin/check_ci.py"
if [ -f "$CR" ]; then
  check "$(python3 - "$B/pr" "$CR" <<'PY2'
import re, sys
mark = lambda f, n: re.search(n + r' = "([^"]+)"', open(f).read()).group(1)
print(mark(sys.argv[1], "CI_MARK") == mark(sys.argv[2], "MARK"), mark(sys.argv[1], "CI_ASKED_PIN") == mark(sys.argv[2], "CI_ASKED_PIN"))
PY2
)" "True True" "pr's CI_MARK and CI_ASKED_PIN match check_ci.py"
fi
PR_HEAD=$(g rev-parse HEAD) run "$T/good-merge.out" merge
has "$T/good-merge.out" "MERGE CALLED" "  and pr merge merges it"
has "$T/good-merge.out" "merged [r#7 (WIP: x)](u7): ok" "  and says so in the link form keel's Stop hook asks of a PR (2026-11-12)"
# a pending required check in GitHub's own words (no contexts to wait on: a rule only the branch API shows) is the wait
# "still running" is, never "merge refused", which /finish reads as a failed check (issue [merge-pending-check])
for w in 'Required status check "check" is in progress.' 'Required status check "check" is expected.'; do
  PR_HEAD=$(g rev-parse HEAD) PR_MERGE_REFUSED="$w" run "$T/pending-merge.out" merge
  has "$T/pending-merge.out" "pr: NOT merged — $w" "GitHub's pending words ($w): NOT merged, a wait"
  lacks "$T/pending-merge.out" "merge refused" "  never a refusal"
done
PR_HEAD=$(g rev-parse HEAD) PR_MERGE_REFUSED='At least 1 approving review is required.' run "$T/review-merge.out" merge
has "$T/review-merge.out" "pr: merge refused — At least 1 approving review is required." "any other refusal: still merge refused"
PR_HEAD=$(g rev-parse HEAD) PR_MERGE_REFUSED='' run "$T/empty-merge.out" merge
has "$T/empty-merge.out" "pr: merge refused — GitHub gave no reason" "an empty refusal says so, never an empty reason"
# Exercise the real check reader and merge wait: an unposted required context has no job to wait for.
for state in pending absent; do
  PR_CHECK_WAIT=1 PR_BOARD_CHECKS="{\"ci/circleci: check-linux\":\"$state\"}" run "$T/check-$state.out" merge
  has "$T/check-$state.out" "pr: NOT merged — " "a $state required status refuses the merge"
  has "$T/check-$state.out" 'ci/circleci: check-linux' "  the protected context keeps its name"
  lacks "$T/check-$state.out" "API PUT" "  no unchecked merge is attempted"
done
has "$T/check-pending.out" "is still running" "a posted pending status is running"
has "$T/check-absent.out" "has not been reported" "an absent status is unreported"
has "$T/check-absent.out" "check-linux (GitHub Actions" "  the share is named for its Actions road"
has "$T/check-absent.out" 'check <worktree> --ci --ci-full' "  ask for the missing required check in full mode"
lacks "$T/check-absent.out" "still running" "  never claims a missing check is running"
lacks "$T/check-absent.out" "lands it when" "  never promises automerge without a reported check"
PR_CHECK_WAIT=1 PR_LABELED=1 PR_BOARD_CHECKS='{"ci/circleci: check-linux":"absent"}' run "$T/check-held.out" merge
has "$T/check-held.out" "the Linux share skipped a held PR" "a held PR without ci-asked explains the skip"
has "$T/check-held.out" 'check <worktree> --ci --ci-full' "  naming the full CI asker"
PR_CHECK_WAIT=1 PR_LABELED=1 PR_ASKED=1 PR_BOARD_CHECKS='{"ci/circleci: check-linux":"absent"}' run "$T/check-asked.out" merge
lacks "$T/check-asked.out" "skipped a held PR" "a held PR already asked for CI is not called skipped"
has "$T/check-asked.out" "has not been reported" "  it still reports the missing status"
if [ -f "$CR" ]; then
  python3 - "$CR" "$R" "$T/check-absent.out" "$T/check-held.out" "$T/check-asked.out" > "$T/check-recovery.out" 2>&1 <<'PY'
import importlib.util, os, re, shlex, sys
from pathlib import Path
from unittest.mock import patch
spec = importlib.util.spec_from_file_location("check_ci", sys.argv[1])
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
for path in sys.argv[3:]:
    command = re.search(r"run `(check [^`]+)`", Path(path).read_text()).group(1)
    args = shlex.split(command)
    with patch.dict(os.environ, {"CHECK_CI_FULL": "1" if "--ci-full" in args else ""}):
        ci = m.CI(Path(sys.argv[2]), Path(path).parent, 1, False)
    assert not ci.round, (command, "recovery outside finish must ask for full CI")
    calls = []
    ci.gh = lambda *a, **k: calls.append(a)
    pull = {"number": 7, "labels": [{"name": m.CI_ROUND}, {"name": "hold"}]}
    ci.round_label(pull)
    assert ("pr", "edit", "7", "--remove-label", m.CI_ROUND) in calls, calls
    rows = [{"name": m.ROUND_CTX, "bucket": "pass"}]
    assert ci.judged_names([m.LINUX_CTX], rows) == [m.LINUX_CTX], command
print("full recovery requests the protected Linux context")
PY
  check "$?" 0 "the suggested recovery selects full CI and removes a previous round label"
  has "$T/check-recovery.out" "full recovery requests the protected Linux context" "  a round green cannot replace the required check"
fi
PR_HEAD=0123456789abcdef run "$T/stale-head.out" merge
has "$T/stale-head.out" "pr: NOT merged — the PR's head 01234567 is not this HEAD" "pr merge refuses when GitHub's head is not the HEAD it judged"
lacks "$T/stale-head.out" "MERGE CALLED" "  before asking GitHub to merge"
# R11 (queue-no-eat S9): the PR's head matched HEAD when pr read it, then moved before the PUT (a host back after losing
# its claim pushed its own head): the PUT names the checked head, GitHub answers 409, and the landing stops on its own line
PR_HEAD=$(g rev-parse HEAD) PR_MOVED=fedcba9876543210fedcba9876543210fedcba98 run "$T/moved.out" merge
has "$T/moved.out" "PUT /repos/o/r/pulls/7/merge [('merge_method', 'rebase'), ('sha', '$(g rev-parse HEAD)')]" \
  "pr merge's PUT names the head the check judged"
has "$T/moved.out" "pr: NOT merged — the PR's head moved after the check: GitHub refused to merge $(g rev-parse --short=8 HEAD), the head is now fedcba98 (HTTP 409:" \
  "a head moved between the check and the merge: refused, on the 409's own line"
has "$T/moved.out" "Fetch and read the PR's new head before any landing." "  saying what to do next"
has "$T/moved.out" "EXIT 1" "  and pr exits non-zero"
check "$(grep -c '^PUT ' "$T/moved.out")" 1 "  one PUT: a 409 is never retried"
check "$(grep -c '^API GET /repos/o/r/pulls/7$' "$T/moved.out")" 1 "  one read of the PR's head, never a wait for an automerge"
lacks "$T/moved.out" "merged [" "  and nothing reads as merged"
PR_HEAD=$(g rev-parse HEAD) PR_MOVED=$(g rev-parse HEAD) run "$T/same.out" merge
has "$T/same.out" "merged [r#7 (WIP: x)](u7): Pull Request successfully merged" "  the head unmoved: the same PUT merges"

echo "pr merge's rollback line fits the merge's shape: a range after a rebase, -m 1 after a merge commit (pr-merge-commit)"
RB="$T/rollback"; git init -q -b main "$RB"; rb() { git -C "$RB" "$@"; }
echo a > "$RB/a"; rb add -A; rb commit -qm base; RB0=$(rb rev-parse HEAD)
rb checkout -q -b topic; echo b > "$RB/b"; rb add -A; rb commit -qm b; echo c > "$RB/c"; rb add -A; rb commit -qm c
RBT=$(rb rev-parse HEAD)
rb checkout -q main; rb merge -q --no-ff --no-edit topic; RBM=$(rb rev-parse HEAD)
rb checkout -q -b linear "$RB0"; echo d > "$RB/d"; rb add -A; rb commit -qm d; echo e > "$RB/e"; rb add -A; rb commit -qm e; RBL=$(rb rev-parse HEAD)
# the race: another PR's merge lands on main after `before` was read, then this PR's merge on top of it
rb checkout -q -b side "$RB0"; echo f > "$RB/f"; rb add -A; rb commit -qm f
rb checkout -q -b race "$RB0"; rb merge -q --no-ff --no-edit side; RBS=$(rb rev-parse HEAD)
rb merge -q --no-ff --no-edit topic; RBR=$(rb rev-parse HEAD)
(cd "$RB" && python3 - "$B/pr" "$RB0" "$RBM" "$RBL" "$RBR" "$RBT" <<'PY') > "$T/rollback.out" 2>&1
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("prmod", sys.argv[1])
spec = importlib.util.spec_from_loader("prmod", loader); pr = importlib.util.module_from_spec(spec); loader.exec_module(pr)
before, merged, linear, race, head = sys.argv[2:7]
print("MERGE", pr.rollback_line("/p", "main", before, merged, head))
print("MERGENOHEAD", pr.rollback_line("/p", "main", before, merged))
print("LINEAR", pr.rollback_line("/p", "main", before, linear, linear))
print("RACE", pr.rollback_line("/p", "main", before, race, head))
print("RACENOHEAD", pr.rollback_line("/p", "main", before, race))
print("RACEOTHER", pr.rollback_line("/p", "main", before, race, before))
print("SAME", pr.rollback_line("/p", "main", before, before, head))
print("NONE", pr.rollback_line("/p", "main", "", merged, head))
PY
has "$T/rollback.out" "MERGE rollback: cd /p && git revert --no-edit -m 1 $RBM && GIT_PUSH_OK=1 git push origin main" \
  "a merge commit of the PR's head: one revert of the merge, -m 1"
has "$T/rollback.out" "MERGENOHEAD rollback: cd /p && git revert --no-edit -m 1 $RBM &&" "  no head given: the one merge right on \`before\`"
has "$T/rollback.out" "LINEAR rollback: cd /p && git revert --no-edit $RB0..$RBL && GIT_PUSH_OK=1 git push origin main" \
  "a rebase merge: the range, as before"
has "$T/rollback.out" "RACE rollback: cd /p && git revert --no-edit -m 1 $RBR && GIT_PUSH_OK=1 git push origin main" \
  "another PR's merge landed first: this PR's merge alone, never a range over both"
lacks "$T/rollback.out" "$RB0..$RBR" "  no range holding merges is ever printed"
has "$T/rollback.out" "RACENOHEAD rollback: none — origin/main gained 2 merge commit(s)" "  with no head to name it by: no command, says why"
has "$T/rollback.out" "RACEOTHER rollback: none — origin/main gained 2 merge commit(s)" "  nor when no merge in the window is the head's"
# a rebase landing beside another PR's merge commit (a repo allowing both): no -m advice, the PR has no merge
rb checkout -q -b rebased "$RB0"; rb merge -q --no-ff --no-edit side; RBX=$(rb rev-parse HEAD)
echo g > "$RB/g"; rb add -A; rb commit -qm g; RBG=$(rb rev-parse HEAD)
(cd "$RB" && python3 - "$B/pr" "$RB0" "$RBG" "$RBT" <<'PY') > "$T/rollback2.out" 2>&1
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("prmod", sys.argv[1])
spec = importlib.util.spec_from_loader("prmod", loader); pr = importlib.util.module_from_spec(spec); loader.exec_module(pr)
print("REBASED", pr.rollback_line("/p", "main", sys.argv[2], sys.argv[3], sys.argv[4]))
PY
has "$T/rollback2.out" "REBASED rollback: none — origin/main gained 1 merge commit(s)" "a rebase landing beside another PR's merge: no command"
has "$T/rollback2.out" "this PR was rebase-merged: revert its own commits" "  worded for a rebase landing"
has "$T/rollback2.out" "skipping the other landing's merge commit(s) $(git -C "$RB" rev-parse --short=8 "$RBX")" "  naming the merge to skip"
lacks "$T/rollback2.out" "-m 1" "  and never the -m advice, as this PR has no merge"
has "$T/rollback.out" "SAME None" "the base unmoved: no rollback line"
has "$T/rollback.out" "NONE None" "  nor without a \`before\`"
check "$(git -C "$RB" checkout -q race && git -C "$RB" revert --no-edit -m 1 "$RBR" >/dev/null 2>&1 && ls "$RB" | tr '\n' ' ')" "a f " \
  "  and the -m 1 revert, run in the race, takes this PR's files off and keeps the other PR's"

echo "a sweep's unattended /finish may not launch a gate its own run added (autofinish-widen item 3, 2026-10-10 note)"
echo '{"checkpoint": true, "autofinish": "all"}' > "$T/wf.json"; mkdir -p "$W/.claude"; cp "$T/wf.json" "$W/.claude/workflow.json"
git -C "$W" add -A; git -C "$W" commit -qm "workflow"; git -C "$W" push -q origin main; g fetch -q origin
core() { python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import branches, common; print($1)" "$B/../hooks"; }   # branches finds the core (C2)
ST="$(g rev-parse --absolute-git-dir)/claude/$(core common.AUTOFINISH_RUN)"
mkdir -p "$(dirname "$ST")"
state() { printf '{"by": "%s", "session": "%s", "ended": null}\n' "$1" "$2" > "$ST"; }
sw() { AUTOFINISH_LAUNCHER=repo CLAUDE_CODE_SESSION_ID=5e55-run "$@"; }
AF=$(core 'common.tool("autofinish") or ""')   # wharf-runs' (G1): the gate is its list
if [ -z "$AF" ]; then
  echo "  skip the gate cases: autofinish (wharf-runs) is not installed — a sweep record fails closed instead"
  state sweep 5e55-run
  sw run "$T/sw-noaf.out" ready --title t --body-file /dev/null
  has "$T/sw-noaf.out" "pr: NOT readied — this /finish was started by the autofinish sweep, and its config could not be read (autofinish (wharf-runs) is not installed)" "no autofinish to read the gates: refused"
  lacks "$T/sw-noaf.out" "READIED" "  and it stays a draft"
else
  state sweep 5e55-run
  sw run "$T/sw-clean.out" ready --title t --body-file /dev/null
  has "$T/sw-clean.out" "READIED" "a sweep run whose curated diff touches no gate: readied"
  state brief 5e55-run
  sw run "$T/sw-bclean.out" ready --title t --body-file /dev/null
  has "$T/sw-bclean.out" "READIED" "a brief run (the yes at the brief, autofinish-exclude S7) with nothing held: readied"
  state sweep 5e55-run
  echo "  a mode launch is judged again by the held slice under the mode now (landing review 1)"
  mkdir -p "$T/mplans/ms"
  mplan() { printf '{"id": "ms", "tasks": {"t": {"branch": "%s", "mode": "%s"}}}\n' "$(g symbolic-ref --short HEAD)" "$1" > "$T/mplans/ms/plan.json"; }
  mplan yolo; state yolo 5e55-run
  PLANS_DIR="$T/mplans" sw run "$T/sw-myolo.out" ready --title t --body-file /dev/null
  has "$T/sw-myolo.out" "READIED" "a yolo launch, still yolo, no gate in the diff: readied"
  mplan default
  PLANS_DIR="$T/mplans" sw run "$T/sw-mlow.out" ready --title t --body-file /dev/null
  has "$T/sw-mlow.out" "is held (held: mode default" "  the ship lowered to default since the start: held"
  lacks "$T/sw-mlow.out" "READIED" "    and it stays a draft"
  mplan dnd; state dnd 5e55-run
  PLANS_DIR="$T/mplans" sw run "$T/sw-mdnd.out" ready --title t --body-file /dev/null
  has "$T/sw-mdnd.out" "READIED" "  a dnd launch with no held changes is readied without a contract field"
  # follow-ups item 4: with no mode now, the re-check reads the mode landing() judged the start by, never a bare by: yolo
  mkdir -p "$T/noplans"
  state yolo 5e55-run
  PLANS_DIR="$T/noplans" sw run "$T/sw-bare.out" ready --title t --body-file /dev/null
  has "$T/sw-bare.out" "is held (held: mode default" "a mode-less by: yolo run with no eff_mode (landing() gave it no standing yes): held"
  printf '{"by": "yolo", "session": "5e55-run", "ended": null, "eff_mode": "yolo"}\n' > "$ST"
  PLANS_DIR="$T/noplans" sw run "$T/sw-e12.out" ready --title t --body-file /dev/null
  has "$T/sw-e12.out" "READIED" "  …with eff_mode yolo (E12's standing yes, judged at the start): readied"
  printf '{"by": "yolo", "session": "5e55-run", "ended": null, "eff_mode": "yolo"}\n' > "$ST"; mplan default
  PLANS_DIR="$T/mplans" sw run "$T/sw-e12low.out" ready --title t --body-file /dev/null
  has "$T/sw-e12low.out" "is held (held: mode default" "  …but a mode set since is the mode now: held"
  # a ship launch (the keel's yes): a mode-less ship reads `default` from branch_mode, so the re-check takes
  # landing()'s eff_mode, not the plain fallback (the follow-ups landing review)
  printf '{"by": "ship", "session": "5e55-run", "ended": null, "eff_mode": "yolo"}\n' > "$ST"; mplan default
  PLANS_DIR="$T/mplans" sw run "$T/sw-ship.out" ready --title t --body-file /dev/null
  has "$T/sw-ship.out" "READIED" "a ship launch on a ship with no landing mode, judged yolo at the start: readied"
  printf '{"by": "ship", "session": "5e55-run", "ended": null, "eff_mode": "yolo"}\n' > "$ST"; mplan ask
  PLANS_DIR="$T/mplans" sw run "$T/sw-shipask.out" ready --title t --body-file /dev/null
  has "$T/sw-shipask.out" "is held (held: mode ask" "  …but a ship set to ask since: held"
  # item 5: a mode that cannot be read now holds, whatever the start judged (the eff_mode yolo below would ready it)
  printf '{"by": "yolo", "session": "5e55-run", "ended": null, "eff_mode": "yolo"}\n' > "$ST"; mplan yolo
  PR_HELM=raise PLANS_DIR="$T/mplans" sw run "$T/sw-torn.out" ready --title t --body-file /dev/null
  has "$T/sw-torn.out" "is held (held: the mode is unreadable now (the mode is unreadable (RuntimeError))" \
    "a yolo launch whose mode reader raises at the re-check: held (follow-ups' landing review, item 5)"
  lacks "$T/sw-torn.out" "READIED" "  and it stays a draft"
  PR_HELM=absent PLANS_DIR="$T/mplans" sw run "$T/sw-nohelm.out" ready --title t --body-file /dev/null
  has "$T/sw-nohelm.out" "is held (held: the mode is unreadable now (helm is not installed here)" "  helm absent at the re-check: held"
  PLANS_DIR="$T/mplans" sw run "$T/sw-readable.out" ready --title t --body-file /dev/null
  has "$T/sw-readable.out" "READIED" "  the same record with the mode readable: readied"
  # item 8: a hold names the mode landing() read at the start beside the mode now
  printf '{"by": "dnd", "session": "5e55-run", "ended": null, "eff_mode": "dnd", "land_mode": "dnd"}\n' > "$ST"; mplan default
  PLANS_DIR="$T/mplans" sw run "$T/sw-landmode.out" ready --title t --body-file /dev/null
  has "$T/sw-landmode.out" "held: mode default — a taken answer never lands there (yolo-veto D1); mode dnd at the start" \
    "a dnd launch lowered since: the hold names the start's mode (follow-ups' landing review, item 8)"
  # item 4: a held launch's own session may not merge, whatever its permissions say; the owner's terminal may
  printf '{"by": "dnd", "session": "5e55-run", "ended": null, "eff_mode": "dnd", "hold": "mode ask — nothing lands by itself"}\n' > "$ST"; mplan yolo
  PR_HEAD=$(g rev-parse HEAD) PLANS_DIR="$T/mplans" sw run "$T/sw-held.out" merge
  has "$T/sw-held.out" "pr: NOT merged — this launch is held at a ready PR (mode ask — nothing lands by itself)" \
    "a held launch's session runs pr merge: refused (follow-ups' landing review, item 4)"
  has "$T/sw-held.out" "API POST /repos/o/r/issues/7/labels" "  and the ready PR is labelled hold"
  lacks "$T/sw-held.out" "MERGE CALLED" "  before asking GitHub to merge"
  printf '{"by": "ship", "session": "5e55-run", "ended": null, "eff_mode": "yolo", "keel_hold": true}\n' > "$ST"
  PR_HEAD=$(g rev-parse HEAD) PLANS_DIR="$T/mplans" sw run "$T/sw-keelheld.out" merge
  has "$T/sw-keelheld.out" "pr: NOT merged — this launch is held at a ready PR (the keel holds it (--hold))" "  a keel_hold alone holds it too"
  PLANS_DIR="$T/mplans" sw run "$T/sw-heldready.out" ready --title t --body-file /dev/null
  has "$T/sw-heldready.out" "API POST /repos/o/r/issues/7/labels" \
    "  its pr ready without --hold labels the PR hold before it leaves draft (second landing review)"
  has "$T/sw-heldready.out" "readied with the \`hold\` label" "    and says so"
  has "$T/sw-heldready.out" "regatta: the keel said merge: no; a board land never merges this PR" \
    "    and marks the PR's body with the keel's no, which a board land reads on any host (S5)"
  PR_HEAD=$(g rev-parse HEAD) PLANS_DIR="$T/mplans" AUTOFINISH_LAUNCHER=repo CLAUDE_CODE_SESSION_ID= run "$T/sw-tap.out" merge
  lacks "$T/sw-tap.out" "held at a ready PR" "  the owner's pr merge from a terminal (no session id) is not that run"
  state sweep 5e55-run
  mkdir -p "$R/hooks"; echo x > "$R/hooks/x.py"; g add -A; g commit -qm "Fix: a hook, in step 1"; g branch -f claude/t/topic-raw HEAD
  # the owner, 2026-12-05: no road holds a gated path for a typed /finish (autofinish's GATES comment)
  sw run "$T/sw-ready.out" ready --title t --body-file /dev/null
  has "$T/sw-ready.out" "READIED" "the run's own hook edit: pr ready readies it (no gated-path hold since 2026-12-05)"
  PR_HEAD=$(g rev-parse HEAD) sw run "$T/sw-merge.out" merge
  lacks "$T/sw-merge.out" "NOT merged" "  and pr merge does not refuse it"
  # the passkey pin holds on every unattended road, a run's own edit after its start included (the landing review's round 1)
  echo "config_table() { echo 'regatta/board-keys cred.spki'; }" > "$R/bootstrap.sh"; g add -A; g commit -qm "Fix: pin a key"; g branch -f claude/t/topic-raw HEAD
  for by in sweep tidy chain; do
    state "$by" 5e55-run
    sw run "$T/sw-pin-$by.out" ready --title t --body-file /dev/null
    has "$T/sw-pin-$by.out" "is held (held: the passkey pin (bootstrap.sh's regatta/board-keys)" "  a $by run's own board-keys line: held at pr ready"
  done
  state typed 5e55-run
  sw run "$T/sw-pin-typed.out" ready --title t --body-file /dev/null
  has "$T/sw-pin-typed.out" "is held (held: the passkey pin" "  an unattended typed start too (a record without attended: true)"
  g reset -q --hard HEAD~1; g branch -f claude/t/topic-raw HEAD
  # a deployed dnd branch the sweep started by rule L: its mode's slice at the re-judge (the landing review's round 2)
  mkdir -p "$R/.helloworld"; echo words > "$R/pubnew.md"; printf 'pubnew.md\n' > "$R/.helloworld/allowlist.txt"
  g add -A; g commit -qm "Fix: list a new file"; g branch -f claude/t/topic-raw HEAD
  printf '{"by": "sweep", "rule": "L", "session": "5e55-run", "ended": null}\n' > "$ST"; mplan dnd
  PLANS_DIR="$T/mplans" sw run "$T/sw-l-pub.out" ready --title t --body-file /dev/null
  has "$T/sw-l-pub.out" "is held (held: a public publish (pubnew.md" "a rule-L sweep start of a dnd branch that lists a new file: held at pr ready"
  mplan default
  PLANS_DIR="$T/mplans" sw run "$T/sw-l-default.out" ready --title t --body-file /dev/null
  has "$T/sw-l-default.out" "READIED" "  the same in mode default: rule L's plain road, readied"
  g reset -q --hard HEAD~1; g branch -f claude/t/topic-raw HEAD
  state tidy 5e55-run
  sw run "$T/sw-tidy.out" ready --title t --body-file /dev/null
  has "$T/sw-tidy.out" "READIED" "a tidy-pass landing of a hook edit readies too"
  state brief 5e55-run
  sw run "$T/sw-brief.out" ready --title t --body-file /dev/null
  has "$T/sw-brief.out" "READIED" "a brief run's hook edit: brief_held holds no path"
  state yolo 5e55-run
  sw run "$T/sw-yolo.out" ready --title t --body-file /dev/null
  lacks "$T/sw-yolo.out" "hooks/x.py" "a sweep-started yolo retry is never held for the hook path"
  state dnd 5e55-run
  sw run "$T/sw-dnd.out" ready --title t --body-file /dev/null
  lacks "$T/sw-dnd.out" "hooks/x.py" "nor a dnd launch"
  state typed 5e55-run
  sw run "$T/sw-typed.out" ready --title t --body-file /dev/null
  has "$T/sw-typed.out" "READIED" "a /finish the owner typed launches it as before"
  # task-shape S2 (D1-C): a hand-over is judged by autofinish's handed_held, whose slice is empty
  mplan default
  for by in handed lander yard; do
    state "$by" 5e55-run
    PLANS_DIR="$T/mplans" sw run "$T/sw-$by-gate.out" ready --title t --body-file /dev/null
    has "$T/sw-$by-gate.out" "READIED" "a $by run's hook edit in the launcher's repo: readied (handed_held holds no gate)"
  done
  printf '{"by": "handed", "session": "5e55-run", "ended": null, "hold": "the launcher'"'"'s own gate (hooks/x.py)"}\n' > "$ST"
  sw run "$T/sw-handed-startheld.out" ready --title t --body-file /dev/null
  has "$T/sw-handed-startheld.out" "READIED" "  a start handed_held held already: readied, not left a draft (the landing review)"
  has "$T/sw-handed-startheld.out" "API POST /repos/o/r/issues/7/labels" "    with the hold label"
  PR_HEAD=$(g rev-parse HEAD) sw run "$T/sw-handed-startheldm.out" merge
  has "$T/sw-handed-startheldm.out" "pr: NOT merged — this launch is held at a ready PR (the launcher's own gate" "    and its merge refused by held_launch"
  lacks "$T/sw-handed-startheldm.out" "MERGE CALLED" "    before asking GitHub"
  state handed 5e55-run
  hw() { AUTOFINISH_LAUNCHER=elsewhere CLAUDE_CODE_SESSION_ID=5e55-run PLANS_DIR="$T/mplans" "$@"; }
  mplan default
  hw run "$T/sw-handed.out" ready --title t --body-file /dev/null
  has "$T/sw-handed.out" "READIED" "  outside the launcher's repo the same hook edit readies (D1-C: no slice)"
  mplan ask
  hw run "$T/sw-handed-ask.out" ready --title t --body-file /dev/null
  has "$T/sw-handed-ask.out" "is held (held: mode ask — nothing lands by itself)" "  a mode lowered to ask since the start: held (handed is no person)"
  state yard 5e55-run
  hw run "$T/sw-yard-ask.out" ready --title t --body-file /dev/null
  has "$T/sw-yard-ask.out" "is held (held: mode ask — nothing lands by itself)" "  the yard too: a mode lowered to ask holds it (no person's yes)"
  printf '{"by": "handed", "session": "5e55-run", "ended": null, "hold": "mode ask — nothing lands by itself"}\n' > "$ST"
  hw run "$T/sw-handed-held.out" ready --title t --body-file /dev/null
  has "$T/sw-handed-held.out" "READIED" "  a start held under ask already: readied, not left a draft"
  has "$T/sw-handed-held.out" "API POST /repos/o/r/issues/7/labels" "    with the hold label"
  PR_HEAD=$(g rev-parse HEAD) hw run "$T/sw-handed-heldm.out" merge
  has "$T/sw-handed-heldm.out" "pr: NOT merged — this launch is held at a ready PR (mode ask" "    and its merge refused by held_launch"
  lacks "$T/sw-handed-heldm.out" "MERGE CALLED" "    before asking GitHub"
  AUTOFINISH_LAUNCHER=elsewhere CLAUDE_CODE_SESSION_ID= PLANS_DIR="$T/mplans" run "$T/sw-handed-noid.out" ready --title t --body-file /dev/null
  has "$T/sw-handed-noid.out" "is held (held: mode ask — nothing lands by itself)" "    with no session id held_launch says nothing, so the mode is re-read: held"
  state handed 5e55-run
  mplan default
  PR_HELM=raise hw run "$T/sw-handed-torn.out" ready --title t --body-file /dev/null
  has "$T/sw-handed-torn.out" "is held (held: the mode is unreadable now" "  a mode that cannot be read now: held"
  mplan default
  printf '{"by": "handed", "rule": "M", "session": "5e55-run", "ended": null}\n' > "$ST"
  hw run "$T/sw-handed-m.out" ready --title t --body-file /dev/null
  has "$T/sw-handed-m.out" "is held (held: mode default — a taken answer never lands there" "  a handed run with rule M is re-judged as a mode launch, by the mode now"
  printf '{"by": "lander", "land_by": "dnd", "eff_mode": "dnd", "session": "5e55-run", "ended": null}\n' > "$ST"
  hw run "$T/sw-lander-flag.out" ready --title t --body-file /dev/null
  has "$T/sw-lander-flag.out" "is held (held: mode default — a taken answer never lands there" "  a lander run carrying --dnd is re-judged as a mode launch, by the mode now"
  rm -f "$T/mplans/ms/plan.json"
  state sweep 01d-run
  sw run "$T/sw-old.out" ready --title t --body-file /dev/null
  has "$T/sw-old.out" "READIED" "an earlier sweep run's record does not bind this session"
  # the binding cases below need a hold: a sweep's rule M re-judged under mode default (no plan) is one
  printf '{"by": "sweep", "rule": "M", "session": "5e55-run", "ended": null}\n' > "$ST"
  AUTOFINISH_LAUNCHER=repo CLAUDE_CODE_SESSION_ID= run "$T/sw-noid.out" ready --title t --body-file /dev/null
  has "$T/sw-noid.out" "pr: NOT readied — this /finish was started by the autofinish sweep" "no session id to compare: judged, fail closed"
  echo "  a sibling repo /finish launches: the run's record is in the worktree its transcript started in"
  mkdir -p "$T/runwt" "$T/cfg/projects/x"; git -C "$T/runwt" init -q
  mkdir -p "$(git -C "$T/runwt" rev-parse --absolute-git-dir)/claude"
  mv "$ST" "$(git -C "$T/runwt" rev-parse --absolute-git-dir)/claude/"
  printf '{"type":"x"}\n{"cwd": "%s"}\n' "$T/runwt" > "$T/cfg/projects/x/5e55-run.jsonl"
  CLAUDE_CONFIG_DIR="$T/cfg" sw run "$T/sw-sib.out" ready --title t --body-file /dev/null
  has "$T/sw-sib.out" "pr: NOT readied — this /finish was started by the autofinish sweep" "  pr ready in the sibling finds the run's record and holds"
  CLAUDE_CONFIG_DIR="$T/cfg" AUTOFINISH_LAUNCHER=repo CLAUDE_CODE_SESSION_ID=0ther run "$T/sw-sib2.out" ready --title t --body-file /dev/null
  has "$T/sw-sib2.out" "READIED" "  another session's transcript binds nothing"
fi
rm -f "$ST"

echo "pr carried --launched-via N (rename S4, M6): the old spelling --landed-via is an alias until S8"
run "$T/cv-new.out" carried --launched-via 42
has "$T/cv-new.out" "CARRIED 42" "--launched-via N names the merged PR"
run "$T/cv-old.out" carried --landed-via '#42'
has "$T/cv-old.out" "CARRIED 42" "  --landed-via #N, the old spelling, still does (a /finish older than S4 says it)"
run "$T/cv-bad.out" carried --landed-via x
has "$T/cv-bad.out" "pr: --landed-via needs a PR number, got x" "  and its refusal names the flag it was given"
run "$T/cv-none.out" carried
has "$T/cv-none.out" "CARRIED None" "  no flag: nothing merged to check against"
echo "pr_link: the form keel's Stop hook asks of every PR a reply names (pr-lint-templates, 2026-11-12)"
cat > "$T/prlink.py" <<'PY'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("prl", sys.argv[1]); s = importlib.util.spec_from_loader("prl", l)
m = importlib.util.module_from_spec(s); l.exec_module(m)
print(m.pr_link("o/house", {"number": 42, "title": "WIP: a [b] (c)", "html_url": "https://github.com/o/house/pull/42"}))
print(m.pr_link("o/house", {"number": 9, "title": ""}))
PY
check "$(python3 "$T/prlink.py" "$B/pr")" "[house#42 (WIP: a b c)](https://github.com/o/house/pull/42)
[house#9 (no title)](https://github.com/o/house/pull/9)" "  a title's brackets and parens are dropped, a missing title or URL is filled"
echo "pr route: the vault's road only for an in_place path git tracks (knowledge-home-pr-shape, 2026-10-31)"
KO="$T/kh.git"; KR="$T/kh"; git init -q --bare -b main "$KO"; git clone -q "$KO" "$KR" 2>/dev/null
kg() { git -C "$KR" "$@"; }
route() { (cd "$KR" && python3 "$B/pr" route) 2>&1; }
echo d > "$KR/README.md"; kg add -A; kg commit -qm base; kg push -q origin main
check "$(route)" "route: pr — no in_place on origin/main" "no workflow.json: a plain PR repo"
# the shape knowledge-home init writes: memory/ and dreams/ in place, both git-ignored
mkdir -p "$KR/.claude" "$KR/memory/app"; echo n > "$KR/memory/app/note.md"
printf '{"checkpoint": true, "main": "main", "autofinish": "all", "in_place": ["memory/", "dreams/"]}\n' > "$KR/.claude/workflow.json"
printf 'memory/\ndreams/\n' > "$KR/.gitignore"
kg add -A; kg commit -qm home; kg push -q origin main
check "$(route)" "route: pr — in_place memory/, dreams/ git-ignored or tracked nowhere on origin/main (local state)" "in_place paths all git-ignored: a plain PR repo"
# scope-pass's records PR lands a dream through plumbing, past .gitignore: the base still ignores dreams/
mkdir -p "$KR/dreams"; echo d > "$KR/dreams/2026-11-23.md"; kg add -f dreams/2026-11-23.md; kg commit -qm dream; kg push -q origin main
check "$(route | cut -d' ' -f2)" "pr" "  a landed dream under an ignored dreams/ keeps it a plain PR repo"
mkdir -p "$KR/dreams"; echo d > "$KR/dreams/caf$(printf '\303\251').md"; kg add -f dreams; kg commit -qm 'a hand-named dream'; kg push -q origin main
kg config core.quotePath false
check "$(route | cut -d' ' -f2)" "pr" "  a non-ASCII dream with this clone's core.quotePath off: still ignored (names compared raw, -z)"
kg config --unset core.quotePath
echo 'memory/' >> "$KR/.git/info/exclude"; printf 'dreams/\n' > "$KR/.gitignore"; kg add -f memory/app/note.md; kg commit -qam half; kg push -q origin main
check "$(route)" "route: vault — origin/main tracks in_place memory/" "  this clone's info/exclude is not the base's .gitignore"
mkdir -p "$T/kh-tpl/info"; printf 'memory/\n' > "$T/kh-tpl/info/exclude"
out=$(cd "$KR" && GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=init.templateDir GIT_CONFIG_VALUE_0="$T/kh-tpl" python3 "$B/pr" route 2>&1)
check "$out" "route: vault — origin/main tracks in_place memory/" "  nor is an init template's info/exclude"
: > "$KR/.git/info/exclude"; printf 'memory/\ndreams/\n' > "$KR/.gitignore"; kg rm -rq --cached memory; kg commit -qam back; kg push -q origin main
kg checkout -q -b claude/t/kh
printf '{"in_place": ["README.md"]}\n' > "$KR/.claude/workflow.json"; kg commit -qam reroute
check "$(route | cut -d' ' -f2)" "pr" "  the branch's own workflow.json never reroutes it: the base's is read"
kg checkout -q main
# the vault's shape: memory/ tracked on main
: > "$KR/.gitignore"; kg add -A; kg commit -qm tracked; kg push -q origin main
check "$(route)" "route: vault — origin/main tracks in_place memory/, dreams/" "a tracked in_place path: the vault's road"
mkdir -p "$KR/docs"; check "$(cd "$KR/docs" && python3 "$B/pr" route 2>&1 | cut -d' ' -f2)" "vault" "  run from a subfolder: the same"
kg worktree add -q -b claude/t/kh2 "$T/kh-wt" main 2>/dev/null
printf '{"main": "nope", "in_place": ["memory/"]}\n' > "$T/kh-wt/.claude/workflow.json"
check "$(cd "$T/kh-wt" && python3 "$B/pr" route 2>&1 | cut -d' ' -f2)" "vault" "  a worktree's own main key never moves the base"
cp "$KR/.claude/workflow.json" "$T/kh-wf"; printf '{"main": "nope"}\n' > "$KR/.claude/workflow.json"
check "$(route)" "route: vault — the base nope does not resolve" "  a base that does not resolve: the vault's road"
cp "$T/kh-wf" "$KR/.claude/workflow.json"
printf '{"in_place": ["log.md"]}\n' > "$KR/.claude/workflow.json"; echo l > "$KR/log.md"; kg add -A; kg commit -qm log; kg push -q origin main
check "$(route)" "route: vault — origin/main tracks in_place log.md" "  a tracked in-place file counts too"
printf '{"in_place": "memory/"}\n' > "$KR/.claude/workflow.json"; kg commit -qam bad; kg push -q origin main
check "$(route | cut -d' ' -f2)" "vault" "  in_place not a list: the vault's road, which refuses what it cannot read"
printf '{"in_place": [' > "$KR/.claude/workflow.json"; kg commit -qam torn; kg push -q origin main
check "$(route | cut -d' ' -f2)" "vault" "  a torn workflow.json: the same"
printf '{"in_place": ["memory/", 1]}\n' > "$KR/.claude/workflow.json"; kg commit -qam num; kg push -q origin main
check "$(route | cut -d' ' -f2)" "vault" "  an entry that is not a path: the same"
printf '{"in_place": ["memory/"]}\n' > "$KR/.claude/workflow.json"; printf 'memory/*\n!memory/README.md\n' > "$KR/.gitignore"
echo r > "$KR/memory/README.md"; kg add -A; kg add -f memory/README.md; kg commit -qm neg; kg push -q origin main
check "$(route | cut -d' ' -f2)" "vault" "  a tracked file a negation rule keeps un-ignored: the vault's road"
printf '{"in_place": ["memory/"]}\n\377\n' > "$KR/.claude/workflow.json"; kg commit -qam bytes; kg push -q origin main
out=$(route); check "$(echo "$out" | cut -d' ' -f2)|$(echo "$out" | grep -c Traceback)" "vault|0" "  a base that is not UTF-8: the vault's road, no traceback"
# a base whose objects do not read (a partial clone, its remote gone): the vault's road, never "tracked nowhere"
KU="$T/kh-unread"; git init -q -b main "$KU"; mkdir -p "$KU/.claude" "$KU/memory"
printf '{"in_place": ["memory/"]}\n' > "$KU/.claude/workflow.json"; echo n > "$KU/memory/note.md"
git -C "$KU" add -A; git -C "$KU" commit -qm base
obj() { o=$(git -C "$KU" rev-parse "$1"); echo "$KU/.git/objects/${o:0:2}/${o:2}"; }
check "$(cd "$KU" && python3 "$B/pr" route 2>&1)" "route: vault — main tracks in_place memory/" "  (a local base that reads: the vault's road)"
mv "$(obj main:memory)" "$T/kh-tree"
check "$(cd "$KU" && python3 "$B/pr" route 2>&1)" "route: vault — main's memory/ does not read" "  an in_place tree that does not read: the vault's road"
mv "$T/kh-tree" "$(obj main:memory)"; mv "$(obj main:.claude/workflow.json)" "$T/kh-blob"
check "$(cd "$KU" && python3 "$B/pr" route 2>&1)" "route: vault — main:.claude/workflow.json does not read" "  a workflow.json blob that does not read: the same"

echo "pr merge --board (helm-board-ux S5): the re-judge of a board land the owner signed with a passkey"
BF="$(cd "$B/../.." && pwd)/wharf-runs/tests/board_fixture.py"
if [ ! -f "$BF" ]; then
  echo "  skip the board land's re-judge: wharf-runs is not beside wharf here"
else
  BRD="$T/brepo"; git clone -q "$O" "$BRD" 2>/dev/null
  git -C "$BRD" checkout -q -b claude/t/board; echo b > "$BRD/board.md"; git -C "$BRD" add board.md; git -C "$BRD" commit -qm "Docs: board"
  BHEAD=$(git -C "$BRD" rev-parse HEAD); BCFG="$T/board/config"; mkdir -p "$T/board"
  cat > "$T/board/make.py" <<'PY'
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import board_fixture as bf, boardsign as bs
S, cfg, head, gd = Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
owner, other = bf.Key(S, "owner"), bf.Key(S, "other")
ov = bf.overlay(S / "overlay", [owner.word]); bf.config(cfg, ov, [owner.word])
F = {"repo": "o/r", "branch": "claude/t/board", "pr": 7, "head": head}
now = int(time.time())
cases = {"good": bf.signed(F, "land-2001", now, owner), "old": bf.signed(F, "land-2002", now - 900, owner),
         "token": dict(bf.signed(F, "land-2003", now, owner), assertion=None), "other": bf.signed(F, "land-2004", now, other),
         "twin": bf.signed(dict(F, repo="x/r"), "land-2005", now, owner), "nostart": bf.signed(F, "land-2006", now, owner),
         "room": dict(bf.signed(F, "land-2007", now, owner), road="room"), "keelno": bf.signed(F, "land-2008", now, owner),
         "ci-pending": bf.signed(F, "land-2009", now, owner), "ci-failure": bf.signed(F, "land-2010", now, owner),
         "ci-never": bf.signed(F, "land-2011", now, owner)}
for name, signed in cases.items():
    (S / (name + ".json")).write_text(json.dumps(signed))
    if name != "nostart":
        bs.note(gd, signed["yes"]["id"], "started", pr=7, head=head)
(S / "alone").mkdir(exist_ok=True)
bf.overlay(S / "alone" / "overlay", [])
bf.config(S / "alone" / "config", S / "alone" / "overlay", [owner.word])
PY
  python3 "$T/board/make.py" "$BF" "$T/board" "$BCFG" "$BHEAD" "$BRD/.git" || { echo "  FAIL the board fixture"; fails=$((fails+1)); }
  R0=$R; R=$BRD
  brun() { local out=$1 cfg=$2 head=$3; shift 3; REGATTA_CONFIG="$cfg" PR_HEAD="$head" PR_BOARD_READY="${PR_BOARD_READY-1}" run "$out" merge --board "$@"; }
  brun "$T/b-good.out" "$BCFG" "$BHEAD" "$T/board/good.json"
  has "$T/b-good.out" "MERGE CALLED" "a land the owner signed, its start judged: merged"
  has "$T/b-good.out" "the owner's passkey, board land land-200" "  said as the owner's passkey's"
  check "$(grep -c '"state": "landed"' "$BRD/.git/claude/board-lands")" 1 "  the ledger holds the landing"
  brun "$T/b-again.out" "$BCFG" "$BHEAD" "$T/board/good.json"
  has "$T/b-again.out" "landed already" "an id landed before: refused"
  brun "$T/b-old.out" "$BCFG" "$BHEAD" "$T/board/old.json"
  has "$T/b-old.out" "MERGE CALLED" "older than five minutes: past the start's bound, inside the re-judge's window (boardsign's REJUDGE_AGE)"
  for c in "token:no passkey signature:the token road alone" "other:not pinned:another key's" "twin:signed for another land:a same-named repo's" \
           "nostart:no board start judged:a land no start judged" "room:a room event never lands:a room event"; do
    IFS=: read -r name want label <<< "$c"
    brun "$T/b-$name.out" "$BCFG" "$BHEAD" "$T/board/$name.json"
    has "$T/b-$name.out" "$want" "$label: refused at the re-judge"
    lacks "$T/b-$name.out" "MERGE CALLED" "  and never merged"
  done
  brun "$T/b-moved.out" "$BCFG" 0123456789abcdef0123456789abcdef01234567 "$T/board/nostart.json"
  has "$T/b-moved.out" "signed for another land" "a head moved since the touch: refused"
  CLAUDE_UNATTENDED=1 brun "$T/b-unatt.out" "$BCFG" "$BHEAD" "$T/board/old.json"
  has "$T/b-unatt.out" "an unattended caller never merges one" "an unattended caller: refused (its REGATTA_CONFIG could be a trust root of its own)"
  lacks "$T/b-unatt.out" "MERGE CALLED" "  and never merged"
  PR_KEEL_NO=1 brun "$T/b-keelno.out" "$BCFG" "$BHEAD" "$T/board/keelno.json"
  has "$T/b-keelno.out" "the keel said merge: no" "a PR whose body carries the keel's no: refused at the re-judge"
  lacks "$T/b-keelno.out" "MERGE CALLED" "  and never merged"
  PR_KEEL_NO=1 run "$T/keel-carry.out" ready --title t --body-file /dev/null
  check "$(grep '^BODY' "$T/keel-carry.out" | grep -c 'the keel said merge: no')" 1 "a later pr ready carries the keel's no on the body, never strips it"
  brun "$T/b-alone.out" "$T/board/alone/config" "$BHEAD" "$T/board/nostart.json"
  has "$T/b-alone.out" "config dir alone" "a key in the config dir alone: refused"
  PR_BOARD_READY= brun "$T/b-wip.out" "$BCFG" "$BHEAD" "$T/board/old.json"
  has "$T/b-wip.out" "not readied yet" "a PR no pr ready curated (WIP: title): refused at the re-judge"
  lacks "$T/b-wip.out" "MERGE CALLED" "  and never merged"
  PR_CI_HOLD=1 PR_BOARD_READY= brun "$T/b-cihold.out" "$BCFG" "$BHEAD" "$T/board/old.json"
  has "$T/b-cihold.out" "not readied yet" "a PR build CI holds by its note: refused at the re-judge"
  PR_MERGE_HTTP0=1 brun "$T/b-http0.out" "$BCFG" "$BHEAD" "$T/board/keelno.json"
  has "$T/b-http0.out" "pr: merge unclear" "GitHub did not answer the merge: unclear, never NOT merged"
  lacks "$T/b-http0.out" "pr: NOT merged" "  no refusal headline"
  for c in "pending:press land again once it passes:a required check still running" \
           "failure:a rerun of that check or a new head:a required check that failed" \
           "never:hosted CI never started:a required check GitHub never started (land it by /finish)"; do
    IFS=: read -r st want label <<< "$c"
    PR_BOARD_CHECK=$st brun "$T/b-ci-$st.out" "$BCFG" "$BHEAD" "$T/board/ci-$st.json"
    has "$T/b-ci-$st.out" "$want" "$label: refused at the re-judge, in its own words"
    lacks "$T/b-ci-$st.out" "MERGE CALLED" "  and never merged"
  done
  # ci-solid S13's build review: a held head asks ci-asked only when check-linux is required, pending, and unposted,
  # and a later failure takes precedence over an earlier pending context
  PR_LABELED=1 PR_BOARD_CHECKS='{"check":"pending","ci/circleci: check-linux":"absent"}' brun "$T/b-ci-held.out" "$BCFG" "$BHEAD" "$T/board/ci-pending.json"
  has "$T/b-ci-held.out" "API POST /repos/o/r/issues/7/labels" "held unasked head with check pending and check-linux absent: ci-asked through the token"
  has "$T/b-ci-held.out" "ci/circleci: check-linux" "  naming check-linux in the refusal"
  has "$T/b-ci-held.out" "asks it now: press land again once it passes" "  said so"
  lacks "$T/b-ci-held.out" "MERGE CALLED" "  and never merged"
  PR_LABELED=1 PR_ASKED=1 PR_BOARD_CHECKS='{"check":"pending","ci/circleci: check-linux":"absent"}' brun "$T/b-ci-asked.out" "$BCFG" "$BHEAD" "$T/board/ci-pending.json"
  lacks "$T/b-ci-asked.out" "API POST /repos/o/r/issues/7/labels" "  already asked: not asked again"
  has "$T/b-ci-asked.out" "press land again once it passes" "  the plain refusal"
  PR_LABELED=1 PR_ASKED=1 PR_ASK_PIN=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb PR_BOARD_CHECKS='{"check":"pending","ci/circleci: check-linux":"absent"}' brun "$T/b-ci-stale-pin.out" "$BCFG" "$BHEAD" "$T/board/ci-pending.json"
  has "$T/b-ci-stale-pin.out" "<!-- ci-asked: $BHEAD -->" "  stale pin for an older head: repins to this head"
  has "$T/b-ci-stale-pin.out" "API DELETE /repos/o/r/issues/7/labels/ci-asked" "  bounces ci-asked through the token"
  has "$T/b-ci-stale-pin.out" "API POST /repos/o/r/issues/7/labels" "  re-adding ci-asked for this head"
  has "$T/b-ci-stale-pin.out" "asks it now: press land again once it passes" "  telling the owner it asked now"
  PR_LABELED=1 PR_BOARD_CHECKS='{"check":"pending","ci/circleci: check-linux":"failure"}' brun "$T/b-ci-fail.out" "$BCFG" "$BHEAD" "$T/board/ci-pending.json"
  lacks "$T/b-ci-fail.out" "API POST /repos/o/r/issues/7/labels" "  check pending beside check-linux failure: never asks ci-asked"
  has "$T/b-ci-fail.out" "a rerun of that check or a new head" "  entering the failure refusal branch"
  has "$T/b-ci-fail.out" "ci/circleci: check-linux" "  naming the failed context"
  lacks "$T/b-ci-fail.out" "MERGE CALLED" "  and never merged"
  PR_LABELED=1 PR_BOARD_CHECKS='{"check":"pending","ci/circleci: check-linux":"success"}' brun "$T/b-ci-lgreen.out" "$BCFG" "$BHEAD" "$T/board/ci-pending.json"
  lacks "$T/b-ci-lgreen.out" "API POST /repos/o/r/issues/7/labels" "  check pending beside check-linux green: never asks ci-asked"
  has "$T/b-ci-lgreen.out" "press land again once it passes" "  the plain pending refusal"
  lacks "$T/b-ci-lgreen.out" "asks it now" "  not claiming it asked"
  PR_LABELED=1 PR_BOARD_CHECKS='{"check":"pending"}' brun "$T/b-ci-only.out" "$BCFG" "$BHEAD" "$T/board/ci-pending.json"
  lacks "$T/b-ci-only.out" "API POST /repos/o/r/issues/7/labels" "  check-only repo (no check-linux required): never asks ci-asked"
  has "$T/b-ci-only.out" "press land again once it passes" "  the plain pending refusal"
  PR_LABELED=1 PR_BOARD_CHECKS='{"check":"success","ci/circleci: check-linux":"pending"}' brun "$T/b-ci-lpending.out" "$BCFG" "$BHEAD" "$T/board/ci-pending.json"
  lacks "$T/b-ci-lpending.out" "API POST /repos/o/r/issues/7/labels" "  check-linux already pending (status posted): never asks ci-asked"
  has "$T/b-ci-lpending.out" "press land again once it passes" "  the plain pending refusal"
  PR_FORGE=git brun "$T/b-forge.out" "$BCFG" "$BHEAD" "$T/board/old.json"
  has "$T/b-forge.out" "a board land needs GitHub" "--board off GitHub: refused, never a plain local merge"
  R=$R0
fi

echo "pr merge --verdict --head (finish-two-phase S3): re-judge an ended finish run's rights and hold"
VGD=$(g rev-parse --absolute-git-dir); mkdir -p "$VGD/claude"
VHEAD=$(g rev-parse HEAD)
# ended held launch: ordinary pr merge ignores ended state, --verdict keeps the hold and refuses
printf '{"session": "vs-1", "ended": "2026-12-06T00:00:00Z", "by": "handed", "hold": "mode ask"}\n' > "$VGD/claude/autofinish.json"
CLAUDE_CODE_SESSION_ID=vs-1 PR_CURATED=1 PR_HEAD="$VHEAD" run "$T/v-held.out" merge --verdict --head "$VHEAD"
has "$T/v-held.out" "pr: NOT merged — this launch is held at a ready PR (mode ask)" "merge --verdict refuses an ended held launch"
lacks "$T/v-held.out" "MERGE CALLED" "  before asking GitHub to merge"
# missing or mismatched session id refuses fail-closed
CLAUDE_CODE_SESSION_ID=other PR_CURATED=1 PR_HEAD="$VHEAD" run "$T/v-mismatch.out" merge --verdict --head "$VHEAD"
has "$T/v-mismatch.out" "--verdict requires this worktree's matching autofinish run record" "merge --verdict refuses a mismatched session"
lacks "$T/v-mismatch.out" "MERGE CALLED" "  before asking GitHub to merge"
# draft PR and mismatched --head refuse BEFORE refuse_sweep_gate (no hold label posted on GitHub)
CLAUDE_CODE_SESSION_ID=vs-1 PR_HEAD="$VHEAD" run "$T/v-draft-held.out" merge --verdict --head "$VHEAD"
has "$T/v-draft-held.out" "is a draft" "merge --verdict on draft refuses before sweep gate"
lacks "$T/v-draft-held.out" "API POST /repos/o/r/issues/7/labels" "  without posting hold label on GitHub"
CLAUDE_CODE_SESSION_ID=vs-1 PR_CURATED=1 PR_HEAD="$VHEAD" run "$T/v-head-held.out" merge --verdict --head 0123456789abcdef0123456789abcdef01234567
has "$T/v-head-held.out" "expected head 01234567" "merge --verdict with mismatched --head refuses before sweep gate"
lacks "$T/v-head-held.out" "API POST /repos/o/r/issues/7/labels" "  without posting hold label on GitHub"
# off GitHub (forge=git): --verdict and --head are refused, never delegated to without_github
PR_FORGE=git CLAUDE_CODE_SESSION_ID=vs-1 run "$T/v-forge.out" merge --verdict --head "$VHEAD"
has "$T/v-forge.out" "--verdict/--head needs GitHub" "merge --verdict/--head off GitHub: refused, never local fast-forward"
lacks "$T/v-forge.out" "MERGE CALLED" "  and never merged"
PR_FORGE=git run "$T/v-forge-head.out" merge --head "$VHEAD"
has "$T/v-forge-head.out" "--verdict/--head needs GitHub" "merge --head off GitHub: refused"
# draft PR and labelled hold PR refused under --verdict
printf '{"session": "vs-2", "ended": "2026-12-06T00:00:00Z", "by": "typed", "attended": true}\n' > "$VGD/claude/autofinish.json"
CLAUDE_CODE_SESSION_ID=vs-2 PR_HEAD="$VHEAD" run "$T/v-draft.out" merge --verdict --head "$VHEAD"
has "$T/v-draft.out" "is a draft" "merge --verdict refuses a draft PR"
lacks "$T/v-draft.out" "MERGE CALLED" "  before asking GitHub to merge"
CLAUDE_CODE_SESSION_ID=vs-2 PR_CURATED=1 PR_LABELED=1 PR_HEAD="$VHEAD" run "$T/v-lbl.out" merge --verdict --head "$VHEAD"
has "$T/v-lbl.out" "carries \`hold\`" "merge --verdict refuses a PR carrying hold"
lacks "$T/v-lbl.out" "MERGE CALLED" "  before asking GitHub to merge"
# ended unheld launch with matching session and head merges; wrong --head refuses
CLAUDE_CODE_SESSION_ID=vs-2 PR_CURATED=1 PR_HEAD="$VHEAD" run "$T/v-wronghead.out" merge --verdict --head 0123456789abcdef0123456789abcdef01234567
has "$T/v-wronghead.out" "expected head 01234567" "merge --verdict --head refuses a mismatched head"
lacks "$T/v-wronghead.out" "MERGE CALLED" "  before asking GitHub to merge"
CLAUDE_CODE_SESSION_ID=vs-2 PR_CURATED=1 PR_HEAD="$VHEAD" run "$T/v-ok.out" merge --verdict --head "$VHEAD"
has "$T/v-ok.out" "MERGE CALLED" "merge --verdict merges an ended unheld launch at the matching head"
rm -f "$VGD/claude/autofinish.json"

# covers-lines-dropped: pr ready writes the bugs a fix names into the body `ops land` reads at merge, from the commits
# (the ref form -raw keeps, the key form a curated commit keeps) resolved by the seed brief; each bug's newest word,
# in the exact shape the desk reads. Its own repo, so the stray fixture above stays as it is.
R_KEEP=$R; R="$T/covers"; O2="$T/covers.git"; export BUILD_REVIEW_LOG="$T/build-review.jsonl"
git init -q --bare -b main "$O2"; git clone -q "$O2" "$R" 2>/dev/null
echo base > "$R/base.md"; g add -A; g commit -qm base; g push -q origin main
CB=claude/t/2026-12-18-bl-bug-5-fix
SEEDED="Seeded-By: covers/abcd1234 on t"   # the starter's trailer (pickup's cmd_seed): only such a Seed: add is the seed
g checkout -q -b "$CB"; mkdir -p "$R/docs/handoff"
printf '%s\n' "Task: Fix o/log#5" "Issue: o/log#5 [lead-key]" "Rider: o/log#6 [rider-a]" "Rider: o/log#7 [rider-b]" \
  "Rider: o/log#8 [rider-c]" "Rider: o/log#9 [rider-d]" > "$R/docs/handoff/2026-12-18-bl-bug-5-fix.md"
g add -A; g commit -qm "Seed: bl-bug-5-fix" -m "$SEEDED"
echo fix > "$R/fix.md"; g add -A
g commit -qm "x: the fix" -m "$(printf 'Covers: o/log#6 [rider-a]\nCovers: o/log#8 [rider-c]\nLeft: o/log#9 [rider-d] — another defect')"
# a review round on a later day: its brief carries no Rider: line, and takes back rider-c
printf '%s\n' "# round" "## Fix round 2026-12-19" > "$R/docs/handoff/2026-12-19-bl-bug-5-fix.md"
echo round >> "$R/fix.md"; g add -A; g commit -qm "x: round" -m "Left: o/log#8 [rider-c] — the round found it still broken"
g branch -f "$CB-raw" HEAD
g reset -q --soft origin/main; g rm -rq --cached docs/handoff; rm -r "$R/docs/handoff"
g commit -qm "x: the fix, curated" -m "$(printf 'Covers: issue [rider-a]\nDuplicate: issue [rider-b] of issue [lead-key]')"
printf 'Report.\n' > "$T/covers-report.md"
printf 'Report.\n\nCovers: o/log#6 — the parser'"'"'s off-by-one\n' > "$T/prose-report.md"
run "$T/cov.out" ready --title t --body-file "$T/covers-report.md"
has "$T/cov.out" "|Covers: o/log#6 [rider-a]|" "pr ready writes a rider the build fixed into the body, in the ref form ops land reads"
check "$(grep '^BODY' "$T/cov.out" | grep -o 'Covers: o/log#6 \[' | wc -l | tr -d ' ')" 1 "  once, though -raw and the curated commit both name it"
has "$T/cov.out" "|Duplicate: o/log#7 [rider-b] of o/log#5|" "  a curated key-form Duplicate, its of-target resolved by the brief"
has "$T/cov.out" "|Left: o/log#8 [rider-c] — the round found it still broken|" "  a later Left: takes back an earlier Covers:"
lacks "$T/cov.out" "Covers: o/log#8" "  and the earlier Covers: is gone from the body"
has "$T/cov.out" "|Left: o/log#9 [rider-d] — another defect|" "  the Left line -raw keeps"
lacks "$T/cov.out" "Closes" "  no GitHub closing keyword: the desk closes on its proof"
printf 'Report.\n\nCovers: o/log#6 [rider-a]\n\n<!-- ci-asked: %s -->\n' "$ASK_HEAD" > "$T/covers-pin-report.md"
run "$T/cov-pin.out" ready --title t --body-file "$T/covers-pin-report.md"
lacks "$T/cov-pin.out" "<!-- ci-asked:" "pr ready on a fix branch strips the ci-asked pin before with_claims"
has "$T/cov-pin.out" "|Covers: o/log#6 [rider-a]|" "  while keeping its resolved Covers claim"
has "$T/cov-pin.out" "|Duplicate: o/log#7 [rider-b] of o/log#5|" "  and its Duplicate claim"
has "$T/cov-pin.out" "|Left: o/log#8 [rider-c] — the round found it still broken|" "  and its Left claim"
printf 'Report.\n\nLeft: o/log#6 [rider-a] — not this one\nCovers: o/log#6 [rider-a]\n' > "$T/two-report.md"
run "$T/two.out" ready --title t --body-file "$T/two-report.md"
check "$(grep '^BODY' "$T/two.out" | grep -o 'o/log#6 \[rider-a\]' | wc -l | tr -d ' ')" 1 "a report naming one bug twice: one line for it on the body"
has "$T/two.out" "|Left: o/log#6 [rider-a] — not this one|" "  its first, the report's newest word"
run "$T/log.out" ready --title t
lacks "$T/log.out" "Covers: o/log#8" "with no --body-file the commit log is the body, and git's newest-first order still decides"
# a second landing: -raw re-pointed at the curated history, no brief on any ref, the newest word an unresolved Left
SB=claude/t/2026-12-18-bl-bug-11-again
g checkout -q -b "$SB" origin/main; echo a > "$R/a.md"; g add -A
g commit -qm "x: first curation" -m "Covers: o/log#12 [rider-z]"
echo b >> "$R/a.md"; g add -A; g commit -qm "x: round, curated" -m "Left: issue [rider-z] — still broken"
g branch -f "$SB-raw" HEAD
printf 'Report.\n' > "$T/plain-report.md"; run "$T/again.out" ready --title t --body-file "$T/plain-report.md"
lacks "$T/again.out" "Covers: o/log#12" "an older Covers: is not written when the newest word for its key is a Left: no brief resolves"
has "$T/again.out" "|Left: o/log#12 [rider-z] — still broken|" "  the older line's own ref and key resolve that Left: instead"
NB=claude/t/2026-12-18-bl-bug-13-nokey
g checkout -q -b "$NB" origin/main; echo n > "$R/n.md"; g add -A
g commit -qm "x: build" -m "Covers: o/log#14"; echo m >> "$R/n.md"; g add -A
g commit -qm "x: curated" -m "Left: issue [no-such] — regressed"
run "$T/nokey.out" ready --title t --body-file "$T/plain-report.md"
has "$T/nokey.out" "no seed brief line names issue key(s) no-such — written in key form" "a key no source maps is said"
# claim-lines-edges: the brief on no ref (a second curation, another landing host): the exact key-form line is written as
# it stands, above the older line, for ops land to resolve through the lead's riders marker (it reads first-line-wins)
has "$T/nokey.out" "|Left: issue [no-such] — regressed|Covers: o/log#14|" \
  "  the unresolved key-form newest word written as it stands, before the older keyless line (ops land decides)"
CC=claude/t/2026-12-18-bl-bug-21-cured
g checkout -q -b "$CC" origin/main; echo c > "$R/c.md"; g add -A
g commit -qm "x: curated once" -m "$(printf 'Covers: issue [rider-q]\nDuplicate: issue [rider-r] of issue [lead-q]')"
g branch -f "$CC-raw" HEAD
run "$T/cured.out" ready --title t --body-file "$T/plain-report.md"
has "$T/cured.out" "|Covers: issue [rider-q]|Duplicate: issue [rider-r] of issue [lead-q]|" \
  "a second curation with no brief on any ref: the key-form claims reach the body as they stand"
lacks "$T/cured.out" "no claim line is written" "  nothing is withheld"
# round 6: a bracketed key in a Left line's free text decides its rider, so its older keyless Covers stays off
FB=claude/t/2026-12-18-bl-bug-23-free
g checkout -q -b "$FB" origin/main; mkdir -p "$R/docs/handoff"
printf '%s\n' "Issue: o/log#23 [free-lead]" "Rider: o/log#6 [rider-a]" "Rider: o/log#8 [rider-c]" \
  > "$R/docs/handoff/2026-12-18-bl-bug-23-free.md"
g add -A; g commit -qm "Seed: bl-bug-23-free" -m "$SEEDED"; echo e > "$R/e.md"; g add -A; g commit -qm "x: build" -m "Covers: o/log#6"
echo e2 >> "$R/e.md"; g add -A; g commit -qm "x: round" -m "Left: o/log#8, [rider-a] — both still broken"
run "$T/free.out" ready --title t --body-file "$T/plain-report.md"
lacks "$T/free.out" "Covers: o/log#6" "a key in a Left line's free text decides its rider: the older keyless Covers is not written"
has "$T/free.out" "|Left: o/log#8, [rider-a] — both still broken|" "  the Left line itself is written"
lacks "$T/free.out" "Lead:" "  a bl-bug fix writes no Lead line: the desk follows it by its topic"
# round 6: only the list after the keyword decides; a key in a Left line's why names no bug of its own
git -C "$R" checkout -q "$CB"
printf 'Report.\n\nLeft: issue [rider-c] — same root cause as issue [rider-a]\nCovers: issue [rider-a]\n' > "$T/why-report.md"
run "$T/why.out" ready --title t --body-file "$T/why-report.md"
has "$T/why.out" "|Covers: o/log#6 [rider-a]|" "a key inside a Left line's why decides nothing: its own Covers is written"
has "$T/why.out" "|Left: o/log#8 [rider-c] — same root cause as issue [rider-a]|" "  the Left line resolved by the brief"
# round 6: one malformed line naming an unknown key withholds only the claims of bugs it could be (no key known)
SK=claude/t/2026-12-18-bl-bug-25-stray
g checkout -q -b "$SK" origin/main; mkdir -p "$R/docs/handoff"
printf '%s\n' "Issue: o/log#25 [stray-lead]" "Rider: o/log#6 [rider-a]" > "$R/docs/handoff/2026-12-18-bl-bug-25-stray.md"
g add -A; g commit -qm "Seed: bl-bug-25-stray" -m "$SEEDED"; echo s > "$R/s.md"; g add -A
g commit -qm "x: build" -m "$(printf 'Covers: o/log#6 [rider-a]\nCovers: o/log#30')"
echo s2 >> "$R/s.md"; g add -A; g commit -qm "x: round" -m "Covers: issue [stray] — half done"
run "$T/stray.out" ready --title t --body-file "$T/plain-report.md"
has "$T/stray.out" "|Covers: o/log#6 [rider-a]|" "a malformed line's unknown key leaves a rider with a known key written"
lacks "$T/stray.out" "Covers: o/log#30" "  and withholds the keyless claim it could be (fails closed)"
has "$T/stray.out" "no claim of a bug whose key is unknown is written" "  and says so"
printf 'Report.\n\nCovers: o/log#6 [rider-a] (half: Linux still fails)\n' > "$T/half-report.md"
git -C "$R" checkout -q "$CB"
run "$T/half.out" ready --title t --body-file "$T/half-report.md"
lacks "$T/half.out" "|Covers: o/log#6 [rider-a]|" "a qualified newest claim decides its bug: the older clean Covers is not written"
printf 'Report.\n\nLeft: o/log#8 [rider-c], o/log#7 — both out of scope\n' > "$T/both-report.md"
run "$T/both.out" ready --title t --body-file "$T/both-report.md"
lacks "$T/both.out" "|Duplicate: o/log#7" "a Left naming two bugs takes back both: the older Duplicate of the second is not written"
KB=claude/t/2026-12-18-bl-bug-17-keyless
g checkout -q -b "$KB" origin/main; mkdir -p "$R/docs/handoff"
printf '%s\n' "Issue: o/log#17 [kl-lead]" "Rider: o/log#6 [rider-a]" "Rider: o/log#9" > "$R/docs/handoff/2026-12-18-bl-bug-17-keyless.md"
g add -A; g commit -qm "Seed: bl-bug-17-keyless" -m "$SEEDED"; echo k > "$R/k.md"; g add -A
g commit -qm "x: build" -m "$(printf 'Covers: o/log#6 [rider-a]\nCovers: o/log#9')"
echo l >> "$R/k.md"; g add -A; g commit -qm "x: round, reverts the #9 part"
g branch -f "$KB-raw" HEAD; g reset -q --soft origin/main; g rm -rq --cached docs/handoff; rm -r "$R/docs/handoff"
g commit -qm "x: curated" -m "Covers: issue [rider-a]"
run "$T/keyless.out" ready --title t --body-file "$T/plain-report.md"
has "$T/keyless.out" "|Covers: o/log#6 [rider-a]|" "a curated fix: the claim its commit restates is written"
lacks "$T/keyless.out" "Covers: o/log#9" "  a Covers only -raw names is not: a keyless rider a round took back stays open"
QB=claude/t/2026-12-18-bl-bug-15-qual
g checkout -q -b "$QB" origin/main; echo q > "$R/q.md"; g add -A; g commit -qm "x: build" -m "Covers: o/log#16"
echo r >> "$R/q.md"; g add -A; g commit -qm "x: curated" -m "Covers: issue [nobody] — half fixed"
run "$T/qual.out" ready --title t --body-file "$T/plain-report.md"
lacks "$T/qual.out" "Covers: o/log#16" "a qualified key-form newest word whose key no source maps: no claim written (fails closed)"
HB=claude/t/2026-12-18-plain
g checkout -q -b "$HB" origin/main; echo f > "$R/f.md"; g add -A; g commit -qm "x: plain"
run "$T/plain.out" ready --title t --body-file "$T/prose-report.md"
has "$T/plain.out" "|Covers: o/log#6 — the parser's off-by-one|" "a branch with no claims: the report's prose line that starts Covers: stays as prose"
lacks "$T/plain.out" "no seed brief" "  and nothing is said"
printf 'Report.\n\nLeft: issue [deny-check] — needs the owner\n' > "$T/plainkey-report.md"
run "$T/plainkey.out" ready --title t --body-file "$T/plainkey-report.md"
has "$T/plainkey.out" "|Left: issue [deny-check] — needs the owner|" "a branch that is no fix keeps a key-form line of its report as written"
lacks "$T/plainkey.out" "no seed brief" "  and says nothing"
# issue-loop S27: the desk reads an ordinary branch's body too, and the commit log a ready with no report takes is oldest first
g checkout -q -b claude/t/2026-12-18-tookback origin/main
echo a > "$R/tb.md"; g add -A; g commit -qm "x: one" -m "$(printf 'Covers: issue [k30]\nCovers: issue [k31]')"
echo b >> "$R/tb.md"; g add -A; g commit -qm "x: two" -m "Left: issue [k30] — not fixed after all"
run "$T/tookback.out" ready
has "$T/tookback.out" "|Left: issue [k30] — not fixed after all|" "a ready with no report, any branch: each bug's newest word"
has "$T/tookback.out" "|Covers: issue [k31]|" "  a claim nothing took back stands"
lacks "$T/tookback.out" "Covers: issue [k30]" "  and one a later commit took back does not"
lacks "$T/tookback.out" "no seed brief" "  and nothing is said"
g checkout -q -b claude/t/2026-12-18-quoted origin/main
echo a > "$R/tb.md"; g add -A; g commit -qm "x: one" -m "$(printf 'The line reads:\n\n```\nCovers: issue [k40]\n```\n\nCovers: issue [k41]')"
echo b >> "$R/tb.md"; g add -A; g commit -qm "x: two" -m "$(printf 'Covers: issue [k42]\n\n~~~text\nCovers: issue [k43]')"
run "$T/quoted.out" ready
has "$T/quoted.out" '|```|Covers: issue [k40]|```|' "a claim quoted in a commit's fenced block stays the quote it is"
has "$T/quoted.out" '|~~~text|Covers: issue [k43]|~~~||Covers: issue [k42]|Covers: issue [k41]|' \
  "  and the branch's own claims stand outside any block, one left open closed first and hiding no other commit's"
g checkout -q -b claude/t/2026-12-18-keyless origin/main
echo a > "$R/tb.md"; g add -A; g commit -qm "x: one" -m "$(printf 'Covers: o/log#30\nCovers: issue [k31] — half fixed')"
run "$T/keyless.out" ready
has "$T/keyless.out" "||Covers: o/log#30|Covers: issue [k31] — half fixed|" \
  "a branch that is no fix: a malformed line of an unknown key drops no other bug's claim, the desk reading both"
g checkout -q -b claude/t/2026-12-18-mixed origin/main
echo a > "$R/tb.md"; g add -A; g commit -qm "x: one" -m "$(printf 'Covers: issue [k33]\nCovers: issue [k34] — half fixed\n\n```\nnever closed')"
echo b >> "$R/tb.md"; g add -A; g commit -qm "x: two" -m "Left: issue [k32], o/log#33 — later"
echo c >> "$R/tb.md"; g add -A; g commit -qm "x: three" -m "$(printf 'Covers: issue [k32]\nCovers: issue [k34]')"
run "$T/mixed.out" ready
has "$T/mixed.out" "||Covers: issue [k32]|Covers: issue [k34]|Left: issue [k32], o/log#33 — later|Covers: issue [k33]|" \
  "  newest first and as written, a line kept while it names one bug no newer line spells: the desk may know o/log#33 as k33"
lacks "$T/mixed.out" "half fixed" "  a newer exact line replaces an older qualified one, wherever that stood"
g branch -f claude/t/2026-12-18-rawonly-raw claude/t/2026-12-18-mixed; g checkout -q -b claude/t/2026-12-18-rawonly origin/main
echo a > "$R/tb.md"; g add -A; g commit -qm "x: curated" -m "Covers: issue [k31]"
run "$T/rawonly.out" ready
has "$T/rawonly.out" "||Covers: issue [k31]|" "  what curation dropped from the commits is no claim"
lacks "$T/rawonly.out" "Left:" "  a Left: of the backup's included, which a later one there may have taken back"
# a branch holding nothing origin's base lacks (logbook #1588: its PR's automerge merged it between two knowledge-commit
# runs, and the rerun's rebase dropped every commit): one line and a non-zero exit, never the title read's IndexError
EB=claude/t/2026-12-18-merged
g checkout -q -b "$EB" origin/main
PR_NONE=1 PR_LANDED=1 run "$T/empty-merged.out" ready
has "$T/empty-merged.out" "EXIT 3" "pr ready on a branch already on origin/main whose PR merged: exit 3"
has "$T/empty-merged.out" "pr: $EB holds nothing origin/main lacks — already merged as #9 (u9)" "  one line naming the merged PR"
has "$T/empty-merged.out" "LANDED ASKED o/r $EB main" "  asked of GitHub for this branch into its base"
lacks "$T/empty-merged.out" "Traceback" "  no traceback"
lacks "$T/empty-merged.out" "READIED" "  and nothing readied"
PR_NONE=1 run "$T/empty-none.out" ready --title t
has "$T/empty-none.out" "EXIT 1 pr: $EB holds nothing origin/main lacks — nothing to ready, and GitHub names no merged pull request from it" \
  "  none merged: exit 1, saying so"
lacks "$T/empty-none.out" "Traceback" "  no traceback"
lacks "$T/plainkey.out" "Lead:" "  a branch with no seed brief writes no Lead line"
# hand-seed-close: a fix seeded by hand (no bl-bug- topic) names its own bug on one `Lead:` line, for ops land to close
# on its proof; only the seed's own brief, only its one bug, never another issue URL
hand() {  # $1 topic, the rest the brief's lines: a seeded branch with a build commit
  local b="claude/t/2026-12-18-$1"; shift
  g checkout -q -b "$b" origin/main; mkdir -p "$R/docs/handoff"
  printf '%s\n' "$@" > "$R/docs/handoff/2026-12-18-${b##*-12-18-}.md"; g add -A; g commit -qm "Seed: x" -m "$SEEDED"
  echo h >> "$R/h-${b##*-12-18-}.md"; g add -A; g commit -qm "x: build"
}
hand hand-task "Task: Fix issue [hk-task], https://github.com/o/log/issues/40 — see also https://github.com/o/log/issues/41" "Tier: worker"
printf 'Report.\n\nLead: o/log#99 [forged]\n' > "$T/lead-report.md"
run "$T/htask.out" ready --title t --body-file "$T/lead-report.md"
has "$T/htask.out" "|Lead: o/log#40 [hk-task]|" "a hand seed's Task line in the issue [<key>], <url> shape: its bug on one Lead line"
lacks "$T/htask.out" "o/log#41" "  never another URL the Task line holds"
lacks "$T/htask.out" "forged" "  and no Lead line of the report's own stands"
lacks "$T/htask.out" "Closes" "  no GitHub closing keyword"
hand hand-issue "Task: Fix the parser" "Issue: o/log#42 [hk-issue]"
g branch -f "$(g symbolic-ref --short HEAD)-raw" HEAD; g reset -q --soft origin/main; g rm -rq --cached docs/handoff; rm -r "$R/docs/handoff"
g commit -qm "x: curated"
run "$T/hissue.out" ready --title t --body-file "$T/plain-report.md"
has "$T/hissue.out" "|Lead: o/log#42 [hk-issue]|" "a curated hand seed: its Issue: line read from -raw's seed add"
hand hand-two "Task: Fix issue [hk-a], https://github.com/o/log/issues/43" "Issue: o/log#44 [hk-b]"
run "$T/htwo.out" ready --title t --body-file "$T/plain-report.md"
lacks "$T/htwo.out" "Lead:" "a brief naming two bugs: no Lead line (fails closed)"
hand hand-bad "Issue: o/log#45" "Task: Fix issue [hk-c], https://github.com/o/log/issues/45"
run "$T/hbad.out" ready --title t --body-file "$T/plain-report.md"
lacks "$T/hbad.out" "Lead:" "an Issue: line with no key: no Lead line (the desk checks the key)"
NX=claude/t/2026-12-18-hand-next
g checkout -q -b "$NX" origin/main; mkdir -p "$R/docs/handoff"
printf '%s\n' "Issue: o/log#47 [hk-next]" > "$R/docs/handoff/2026-12-18-hand-next.md"; g add -A
g commit -qm "Seed: the next stage of hand-next (pickup next)"; echo n >> "$R/nx.md"; g add -A; g commit -qm "x: build"
run "$T/hnext.out" ready --title t --body-file "$T/plain-report.md"
lacks "$T/hnext.out" "Lead:" "a Seed: add with no Seeded-By: trailer (pickup next's) is no seed: no Lead line"
hand hand-url "Task: Fix https://github.com/o/log/issues/46"
run "$T/hurl.out" ready --title t --body-file "$T/plain-report.md"
lacks "$T/hurl.out" "Lead:" "a bare issue URL on the Task line: no Lead line"
# round desk1: a hand fix that says it left its own bug (a partial fix, a first stage) gets no Lead line
hand hand-left "Issue: o/log#48 [hk-left]"
printf 'Report.\n\nLeft: o/log#48 [hk-left] — the Linux half is still open\n' > "$T/hleft-report.md"
run "$T/hleft.out" ready --title t --body-file "$T/hleft-report.md"
lacks "$T/hleft.out" "Lead:" "a hand seed whose report leaves its own bug by ref: no Lead line (it stays open)"
has "$T/hleft.out" "names this branch's own bug" "  and it says so"
hand hand-leftkey "Issue: o/log#49 [hk-lk]"
echo k >> "$R/lk.md"; g add -A; g commit -qm "x: first stage" -m "Left: issue [hk-lk] — the second stage is its own"
run "$T/hleftkey.out" ready --title t --body-file "$T/plain-report.md"
lacks "$T/hleftkey.out" "Lead:" "  a commit's key-form Left of it: no Lead line"
hand hand-leftother "Issue: o/log#50 [hk-lo]"
printf 'Report.\n\nLeft: o/log#51 [hk-other] — same cause as o/log#50 [hk-lo]\n' > "$T/hlo-report.md"
run "$T/hlo.out" ready --title t --body-file "$T/hlo-report.md"
has "$T/hlo.out" "|Lead: o/log#50 [hk-lo]|" "  a Left of another bug whose why names it: its Lead line stands"
# review round desk2: the newest word on the own bug decides (report first, then commits newest first, then -raw)
hand hand-later "Issue: o/log#52 [hk-later]"
echo a >> "$R/later.md"; g add -A; g commit -qm "x: round 1" -m "Left: issue [hk-later] — the Linux half is open"
echo b >> "$R/later.md"; g add -A; g commit -qm "x: round 2" -m "Covers: issue [hk-later]"
run "$T/hlater.out" ready --title t --body-file "$T/plain-report.md"
has "$T/hlater.out" "|Lead: o/log#52 [hk-later]|" "  a round-2 Covers over round 1's Left of its own bug: the Lead line is written"
hand hand-raw "Issue: o/log#53 [hk-raw]"
echo a >> "$R/raw.md"; g add -A; g commit -qm "x: round 1" -m "Left: o/log#53 [hk-raw] — first stage"
echo b >> "$R/raw.md"; g add -A; g commit -qm "x: round 2" -m "Covers: o/log#53 [hk-raw]"
g branch -f "$(g symbolic-ref --short HEAD)-raw" HEAD; g reset -q --soft origin/main; g rm -rq --cached docs/handoff; rm -r "$R/docs/handoff"
g commit -qm "x: curated"
run "$T/hraw.out" ready --title t --body-file "$T/plain-report.md"
has "$T/hraw.out" "|Lead: o/log#53 [hk-raw]|" "  curated, the -raw history newest first: the newer Covers decides"
hand hand-newleft "Issue: o/log#54 [hk-nl]"
echo a >> "$R/nl.md"; g add -A; g commit -qm "x: round 1" -m "Covers: issue [hk-nl]"
echo b >> "$R/nl.md"; g add -A; g commit -qm "x: round 2" -m "Left: issue [hk-nl] — a second cause"
run "$T/hnl.out" ready --title t --body-file "$T/plain-report.md"
lacks "$T/hnl.out" "Lead:" "  a newer Left over an older Covers of it: no Lead line"
printf 'Report.\n\nCovers: o/log#54 [hk-nl]\n' > "$T/hnl-report.md"
run "$T/hnlr.out" ready --title t --body-file "$T/hnl-report.md"
has "$T/hnlr.out" "|Lead: o/log#54 [hk-nl]|" "  the report's Covers is newer than every commit: the Lead line is written"
# pr merge on a repo carrying automerge.yml while a required check still runs (logbook #1588):
# wording follows automerge.yml's run state rather than saying "automerge (not armed) lands it"
g checkout -q main
mkdir -p "$R/.github/workflows"
printf 'name: automerge\n' > "$R/.github/workflows/automerge.yml"
g add .github/workflows/automerge.yml && g commit -qm "add automerge.yml"
g push -q origin main && g fetch -q origin main
AM_BR=claude/t/2026-12-19-am-msg
g checkout -q -b "$AM_BR" origin/main
echo a > "$R/am.md" && g add am.md && g commit -qm "Docs: am"
PR_BOARD_READY=1 PR_CHECK_WAIT=1 PR_BOARD_CHECKS='{"check":"pending"}' \
  PR_AM_RUNS='[{"id":1,"status":"queued","created_at":"2026-12-19T10:00:00Z"}]' \
  run "$T/am-queued.out" merge
has "$T/am-queued.out" "pr: NOT merged — " "pr merge with automerge.yml queued: NOT merged"
has "$T/am-queued.out" "automerge.yml is queued and should arm or merge it when the check passes; if it does not, run \`pr merge\` again" \
  "  says automerge.yml is queued and should arm or merge it, and what to do if it does not"
lacks "$T/am-queued.out" "not armed" "  never says not armed while automerge.yml is queued"
lacks "$T/am-queued.out" "no automerge.yml on the base" "  does not claim automerge.yml is absent"
PR_BOARD_READY=1 PR_CHECK_WAIT=1 PR_BOARD_CHECKS='{"check":"pending"}' \
  PR_AM_RUNS='[{"id":1,"status":"completed","conclusion":"failure","created_at":"2026-12-19T10:00:00Z"}]' \
  run "$T/am-failed.out" merge
has "$T/am-failed.out" "automerge is not armed (automerge.yml's run concluded failure)" \
  "pr merge with automerge.yml failed: says not armed and how its run concluded"
lacks "$T/am-failed.out" "ended " "  no \"ended \" in the automerge part: pr's deferred road reads it as a required check's failure"
lacks "$T/am-failed.out" "lands it when" "  never promises automerge will land it"
R=$R_KEEP

# evolve-pr-rerun-owner: on a machine-account host (/user is machine_account), own_logins admits an owner-opened PR
# only when repos.json explicitly sets owner_account (never inferred from slug); strangers stay refused.
OR="$T/owner-repo"; OO="$T/owner-origin.git"
git init -q --bare -b main "$OO"; git clone -q "$OO" "$OR" 2>/dev/null
echo base > "$OR/a.txt"; git -C "$OR" add -A; git -C "$OR" commit -qm base; git -C "$OR" push -q origin main
git -C "$OR" checkout -q -b claude/t/owner-pr
echo change > "$OR/a.txt"; git -C "$OR" commit -qam change; git -C "$OR" push -q origin claude/t/owner-pr
OTIP=$(git -C "$OR" rev-parse HEAD)
cat > "$T/owner_cases.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
pr_path, repo, tip, reg_file = sys.argv[1:5]
os.environ["CLAUDE_REPOS_JSON"] = reg_file
os.environ["PR_RERUN_POLL"] = "0"
loader = importlib.machinery.SourceFileLoader("pr_owner", pr_path)
spec = importlib.util.spec_from_loader("pr_owner", loader)
pr = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(pr)

reruns = []
comments = {}
attempts = {}
pulls = {}

def set_reg(obj):
    with open(reg_file, "w", encoding="utf-8") as fh:
        if isinstance(obj, str):
            fh.write(obj)
        else:
            json.dump(obj, fh)

def mk_pull(num, author, draft=True, state="blocked"):
    pulls[num] = {
        "number": num,
        "state": "open",
        "user": {"login": author} if author is not None else None,
        "draft": draft,
        "mergeable_state": state,
        "head": {"ref": "claude/t/owner-pr", "sha": tip, "repo": {"full_name": "acct-owner/r"}},
        "base": {"ref": "main"},
        "labels": [{"name": "hold"}] if draft else [],
    }

run_for_pr = {51: "301", 52: "302", 53: "303"}
active_pr = [51]

def fake_api(method, path, body=None, tok=None, timeout=15):
    if method == "GET" and path == "/user":
        return 200, {"login": "acct-bot"}
    if method == "GET" and path.startswith("/repos/acct-owner/r/pulls/"):
        n = int(path.rsplit("/", 1)[1])
        active_pr[0] = n
        return (200, pulls[n]) if n in pulls else (404, None)
    if method == "GET" and path.endswith("/protection/required_status_checks"):
        return 200, {"contexts": ["check"]}
    if method == "GET" and "/check-runs?" in path:
        rid = run_for_pr[active_pr[0]]
        return 200, {"check_runs": [{
            "name": "check",
            "status": "completed",
            "conclusion": "failure",
            "started_at": "2999-01-01T00:00:00Z",
            "details_url": f"https://github.com/acct-owner/r/actions/runs/{rid}/job/1",
        }]}
    if method == "GET" and "/actions/runs/" in path:
        rid = path.rsplit("/", 1)[1]
        return 200, {
            "id": int(rid),
            "created_at": "2999-01-01T00:00:00Z",
            "status": "completed",
            "conclusion": "failure",
            "run_attempt": attempts.get(rid, 1),
        }
    if method == "POST" and path.endswith("/rerun-failed-jobs"):
        rid = path.split("/actions/runs/", 1)[1].split("/", 1)[0]
        reruns.append(rid)
        attempts[rid] = attempts.get(rid, 1) + 1
        return 201, {}
    if "/issues/" in path and "/comments" in path:
        n = int(path.split("/issues/", 1)[1].split("/", 1)[0])
        if method == "GET":
            if "page=" in path and not path.endswith("page=1"):
                return 200, []
            return 200, [{"id": i + 1, "body": b} for i, b in enumerate(comments.get(n, []))]
        if method == "POST":
            lst = comments.setdefault(n, [])
            lst.append((body or {}).get("body", ""))
            return 201, {"id": len(lst)}
    return 404, None

pr.common.api = fake_api

# 1. Without owner_account: never inferred from acct-owner/r; owner-opened PR refused in rerun_red_one and restack_one
set_reg({"machine_account": "acct-bot", "repos": {}})
assert pr.own_logins("t") == {"acct-bot"}, pr.own_logins("t")
mk_pull(51, "acct-owner", draft=True, state="blocked")
rc1, ln1 = pr.rerun_red_one("acct-owner/r", "t", 51, "main", repo, head=tip)
assert rc1 == 1 and "opened by acct-owner, not this token's login, the machine account or the owner account: left alone" in ln1, (rc1, ln1)
mk_pull(52, "acct-owner", draft=False, state="blocked")
rc2, ln2 = pr.restack_one("acct-owner/r", "t", 52, "main", repo)
assert rc2 == 1 and "opened by acct-owner, not this token's login, the machine account or the owner account: left alone" in ln2, (rc2, ln2)
assert reruns == [], reruns

# 2. Blank, non-string, multi-word or torn owner_account values stay closed
for bad in ({"machine_account": "acct-bot", "owner_account": ""},
            {"machine_account": "acct-bot", "owner_account": "  @  "},
            {"machine_account": "acct-bot", "owner_account": "acct-owner extra"},
            {"machine_account": "acct-bot", "owner_account": ["acct-owner"]},
            {"machine_account": "acct-bot", "owner_account": None},
            "{torn json"):
    set_reg(bad)
    assert pr.own_logins("t") == {"acct-bot"}, (bad, pr.own_logins("t"))

# 3. With owner_account set: owner-opened PR allowed (case-insensitively, @ trimmed) in rerun_red_one and restack_one
set_reg({"machine_account": "acct-bot", "owner_account": " @acct-owner ", "repos": {}})
assert pr.own_logins("t") == {"acct-bot", "acct-owner"}, pr.own_logins("t")
mk_pull(51, "Acct-Owner", draft=True, state="blocked")
rc3, ln3 = pr.rerun_red_one("acct-owner/r", "t", 51, "main", repo, head=tip)
assert rc3 == 0 and "rerun — the failed jobs of run 301" in ln3, (rc3, ln3)
mk_pull(52, "acct-owner", draft=False, state="blocked")
rc4, ln4 = pr.restack_one("acct-owner/r", "t", 52, "main", repo)
assert rc4 == 0 and "rerun — the failed jobs of run 302" in ln4, (rc4, ln4)
assert reruns == ["301", "302"], reruns

# 4. Outside collaborator / stranger (and missing user) refused even with owner_account set
mk_pull(53, "acct-stranger", draft=True, state="blocked")
rc5, ln5 = pr.rerun_red_one("acct-owner/r", "t", 53, "main", repo, head=tip)
assert rc5 == 1 and "opened by acct-stranger, not this token's login, the machine account or the owner account: left alone" in ln5, (rc5, ln5)
mk_pull(53, "acct-stranger", draft=False, state="blocked")
rc6, ln6 = pr.restack_one("acct-owner/r", "t", 53, "main", repo)
assert rc6 == 1 and "opened by acct-stranger, not this token's login, the machine account or the owner account: left alone" in ln6, (rc6, ln6)
mk_pull(53, None, draft=True, state="blocked")
rc7, ln7 = pr.rerun_red_one("acct-owner/r", "t", 53, "main", repo, head=tip)
assert rc7 == 1 and "opened by an unknown login" in ln7, (rc7, ln7)
assert reruns == ["301", "302"], reruns
print("owner_account ok")
PY
check "$(python3 "$T/owner_cases.py" "$B/pr" "$OR" "$OTIP" "$T/owner-repos.json" 2>&1)" "owner_account ok" \
  "machine-account token: owner PR refused without owner_account, allowed with it, stranger refused"

# ev26-guest-merge: `"merge": "theirs"` in repos.json refuses pr merge (all forms, zero API writes),
# refuses unparseable registry naming the file, keeps pr ready --hold label-free, and refuses plan/CI/local-path diffs.
cat > "$T/guest_merge_cases.py" <<'PY'
import importlib.machinery, importlib.util, json, os, subprocess, sys
from pathlib import Path

pr_path, tmp = sys.argv[1], Path(sys.argv[2])
_spec = importlib.util.spec_from_loader("pr_guest_mod", importlib.machinery.SourceFileLoader("pr_guest_mod", pr_path))
pr = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(pr)
reg = tmp / "guest-repos.json"
bare = tmp / "guest-origin.git"
repo = tmp / "guest-repo"
env = {**os.environ, "GIT_CONFIG_GLOBAL": str(tmp / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
(tmp / "gitconfig").write_text("[user]\nname = test\nemail = t@t\n[init]\ndefaultBranch = main\n")
def g(*a, cwd=None):
    r = subprocess.run(["git", "-C", str(cwd or repo), *a], capture_output=True, text=True, env=env, check=True)
    return r.stdout.strip()
g("init", "-q", "--bare", str(bare), cwd=tmp)
g("clone", "-q", str(bare), str(repo), cwd=tmp)
g("checkout", "-q", "-b", "main")
(repo / "app.py").write_text("1\n")
g("add", "app.py"); g("commit", "-q", "-m", "Init")
g("push", "-q", "origin", "main")
g("config", "remote.origin.url", "https://github.com/other-team/guest-repo.git")
g("checkout", "-q", "-b", "claude/box/2026-12-27-guest")
(repo / "app.py").write_text("2\n")
g("add", "app.py"); g("commit", "-q", "-m", "Feat: change")
tip = g("rev-parse", "HEAD")

os.environ["CLAUDE_REPOS_JSON"] = str(reg)
reg.write_text(json.dumps({"repos": {"guest": {"github": "Other-Team/Guest-Repo", "merge": "theirs"}}}))

calls = []
def spy_api(method, path, body=None, tok=None):
    calls.append((method, path, body))
    if method == "GET" and "/pulls?" in path:
        return 200, [{"number": 9, "title": "WIP: x", "body": "", "draft": True, "node_id": "PR_9",
                      "html_url": "https://github.com/other-team/guest-repo/pull/9",
                      "head": {"sha": tip}, "base": {"repo": {"full_name": "other-team/guest-repo"}}, "labels": []}]
    if method == "PATCH" and path.endswith("/pulls/9"):
        return 200, {"number": 9, "title": (body or {}).get("title", ""), "body": (body or {}).get("body", ""),
                     "draft": True, "node_id": "PR_9", "html_url": "https://github.com/other-team/guest-repo/pull/9",
                     "head": {"sha": tip}, "base": {"repo": {"full_name": "other-team/guest-repo"}}, "labels": []}
    if method == "POST" and path == "/graphql":
        return 200, {"data": {"markPullRequestReadyForReview": {"pullRequest": {"isDraft": False}}}}
    return 200, {}

pr.common.api = spy_api
pr.common.token = lambda: "stub-tok"
pr.git = lambda *a: "" if a[:1] == ("fetch",) else subprocess.run(
    ["git", "-C", str(repo), *a], capture_output=True, text=True, env=env).stdout.strip()
old_cwd = os.getcwd()
os.chdir(repo)
try:
    for argv in (["pr", "merge"], ["pr", "merge", "--verdict"], ["pr", "merge", "--head", tip],
                 ["pr", "merge", "--board", str(tmp / "s.json")]):
        calls.clear(); sys.argv = argv
        try:
            pr.main(); raise AssertionError(f"{argv} did not exit")
        except SystemExit as e:
            msg = str(e.code)
            want = "pr: NOT merged — other-team/guest-repo is another team's repo: the PR stays open and merging is theirs"
            assert msg == want, (argv, msg)
            assert calls == [], (argv, calls)

    # Unparseable registry refuses pr merge and names the file
    reg.write_text("{torn")
    calls.clear(); sys.argv = ["pr", "merge"]
    try:
        pr.main(); raise AssertionError("torn registry did not exit")
    except SystemExit as e:
        assert str(reg) in str(e.code) and "NOT merged" in str(e.code), e.code
        assert calls == [], calls

    # Restore valid registry: pr ready --hold must not create or add a `hold` label
    reg.write_text(json.dumps({"repos": {"guest": {"github": "Other-Team/Guest-Repo", "merge": "theirs"}}}))
    # origin's address in each spelling git and gh take, and a rewrite of the login's
    for url in ("https://GitHub.com/other-team/guest-repo.git", "ssh://" + "git@" + "ssh.github.com:443/other-team/guest-repo.git",
                "git@" + "github.com:/other-team/guest-repo.git", "gh-alias:other-team/guest-repo.git"):
        g("config", "remote.origin.url", url); g("config", "url.https://github.com/.insteadOf", "gh-alias:")
        assert pr.common.merge_theirs(repo=".") == ("other-team/guest-repo", None), url
    g("config", "remote.origin.url", "https://github.com/other-team/guest-repo.git")
    # another string is no restriction (a later value's), a value that is no string holds its own entry alone
    for value, want in (("hold", None), (True, "other-team/guest-repo"), (None, None)):
        reg.write_text(json.dumps({"repos": {"guest": {"github": "Other-Team/Guest-Repo", "merge": value}, "x": 1}}))
        assert pr.common.merge_theirs("other-team/guest-repo", "a/b") == (want, None), value
    reg.write_text(json.dumps({"repos": {"guest": {"github": "Other-Team/Guest-Repo", "merge": "theirs"}}}))
    # common.merge_pr and common.merge_pr_waiting refuse before any API call (e.g. sparks road)
    calls.clear()
    ok1, msg1 = pr.common.merge_pr("other-team/guest-repo", 9, tok="stub-tok")
    ok2, msg2 = pr.common.merge_pr_waiting("other-team/guest-repo", 9, tok="stub-tok", wait=0)
    assert not ok1 and "merging is theirs" in msg1 and not ok2 and "merging is theirs" in msg2 and calls == [], (ok1, msg1, ok2, msg2, calls)
    # pr ready --hold does not create/add a hold label
    calls.clear(); sys.argv = ["pr", "ready", "--hold"]
    pr.main()
    assert not any(m == "POST" and "/labels" in p for m, p, _ in calls), calls
    # pr ready --hold on a PR carrying CI_HOLD_NOTE still removes the pre-existing tool-owned hold label
    orig_spy = spy_api
    def ci_held_api(method, path, body=None, tok=None):
        st, res = orig_spy(method, path, body, tok)
        if method == "GET" and "/pulls?" in path and isinstance(res, list) and res:
            res[0]["body"] = pr.common.CI_HOLD_NOTE
        return st, res
    pr.common.api = ci_held_api
    calls.clear(); sys.argv = ["pr", "ready", "--hold"]
    pr.main()
    assert any(m == "DELETE" and "/labels/hold" in p for m, p, _ in calls), calls
    assert not any(m == "POST" and "/labels" in p for m, p, _ in calls), calls
    pr.common.api = spy_api
    # Renamed guest repo: local origin old-owner/guest-repo redirecting to canonical base.repo.full_name other-team/guest-repo
    g("config", "remote.origin.url", "https://github.com/old-owner/guest-repo.git")
    for argv in (["pr", "merge"], ["pr", "merge", "--verdict"], ["pr", "merge", "--head", tip]):
        calls.clear(); sys.argv = argv
        try:
            pr.main(); raise AssertionError(f"renamed {argv} did not exit")
        except SystemExit as e:
            assert "other-team/guest-repo is another team's repo" in str(e.code), (argv, e.code)
            assert not any(m == "PUT" for m, _, _ in calls), (argv, calls)
    calls.clear(); sys.argv = ["pr", "ready", "--hold"]
    pr.main()
    assert not any(m == "POST" and "/labels" in p for m, p, _ in calls), calls
    # and with no pull request yet, the name GitHub gives the one it opens keeps `hold` off it
    def opened(method, path, body=None, tok=None):
        st, res = spy_api(method, path, body, tok)
        if path.endswith("/pulls") and method == "POST":
            return 201, {"number": 11, "body": "", "draft": True, "node_id": "PR_11", "html_url": "https://github.com/x/y/pull/11",
                         "head": {"sha": tip}, "base": {"repo": {"full_name": "other-team/guest-repo"}}, "labels": []}
        return (200, []) if method == "GET" and "/pulls?" in path else (st, res)
    pr.common.api = opened
    calls.clear(); sys.argv = ["pr", "ready", "--hold"]
    pr.main()
    assert any(m == "POST" and p.endswith("/pulls") for m, p, _ in calls), calls
    assert not any(m == "POST" and "/labels" in p for m, p, _ in calls), calls
    # GitHub refuses the draft: the checkpoint's own PR is not opened ready there, `pr ready`'s is; ours keeps its fallback
    def no_draft(method, path, body=None, tok=None):
        st, res = opened(method, path, body, tok)
        return (422, None) if method == "POST" and path.endswith("/pulls") and body["draft"] else (st, res)
    pr.common.api = no_draft
    asked = lambda: [(b or {}).get("draft") for m, p, b in calls if m == "POST" and p.endswith("/pulls")]
    calls.clear()
    assert pr.common.open_pr("other-team/guest-repo", "claude/x", "main", "WIP: x", "b") is None and asked() == [True], calls
    assert not any("/labels" in p for _, p, _ in calls), calls
    calls.clear()
    assert pr.common.open_pr("our-org/ordinary", "claude/x", "main", "WIP: x", "b") and asked() == [True, False], calls
    assert any(p == "/repos/our-org/ordinary/issues/11/labels" for _, p, _ in calls), calls
    g("config", "remote.origin.url", "https://github.com/other-team/guest-repo.git")
    calls.clear(); sys.argv = ["pr", "ready"]
    pr.main()
    assert asked() == [True, False] and not any("/labels" in p for _, p, _ in calls), calls
    g("config", "remote.origin.url", "https://github.com/old-owner/guest-repo.git")
    pr.common.api = opened
    def refused(*said, writes=False):
        calls.clear(); sys.argv = ["pr", "ready"]
        try:
            pr.main(); raise AssertionError(f"{said} was not refused")
        except SystemExit as e:
            assert all(x in str(e.code) for x in ("NOT readied", *said)), (said, e.code)
            assert not any("graphql" in p for _, p, _ in calls) and (writes or all(m == "GET" for m, _, _ in calls)), (said, calls)
    # its files are read again once the new name is known: the PR it opened stays a draft
    (repo / ".github/ci").mkdir(parents=True); (repo / ".github/ci/line").write_text("pytest\n")
    g("add", "."); g("commit", "-q", "-m", "Add ci line")
    refused(".github/ci/line", writes=True)
    pr.common.api = spy_api
    g("config", "remote.origin.url", "https://github.com/other-team/guest-repo.git")
    # the PR's head on GitHub is what is handed over, so it must be the HEAD that was read
    g("rm", "-q", ".github/ci/line"); g("commit", "-q", "-m", "Drop it")
    refused("push first")
    pr.common.api = opened   # the PR this call opens is held to it too, and stays a draft
    refused("push first", writes=True)
    pr.common.api = spy_api
    # and our automerge workflow on their base would merge what this readies
    g("reset", "-q", "--hard", tip); g("checkout", "-q", "main")
    (repo / ".github/workflows").mkdir(parents=True); (repo / pr.common.AUTOMERGE_YML).write_text("on: push\n")
    g("add", "."); g("commit", "-q", "-m", "Automerge"); g("update-ref", "refs/remotes/origin/main", "main")
    g("checkout", "-q", "-")
    refused(pr.common.AUTOMERGE_YML)
    g("update-ref", "refs/remotes/origin/main", "main~1")

    # pr ready refuses .github/ci/line, docs/blueprints/, docs/handoff/, and local projects paths
    local_line = "/" + "Users/qxci/projects/demo/file.py\n"
    for rel, content in ((".github/ci/line", "pytest\n"), ("docs/blueprints/p.md", "# P\n"),
                         ("docs/handoff/b.md", "# B\n"), ("notes.txt", local_line)):
        g("reset", "-q", "--hard", tip)
        p = repo / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content)
        g("add", rel); g("commit", "-q", "-m", f"Add {rel}")
        calls.clear(); sys.argv = ["pr", "ready"]
        try:
            pr.main(); raise AssertionError(f"{rel} was not refused")
        except SystemExit as e:
            assert rel in str(e.code) and "NOT readied" in str(e.code), (rel, e.code)
            assert not any(m != "GET" for m, _, _ in calls), (rel, calls)

    # Without the key (ordinary repo), .github/ci/line passes pr ready
    reg.write_text(json.dumps({"repos": {"guest": {"github": "Other-Team/Guest-Repo"}}}))
    g("reset", "-q", "--hard", tip)
    p = repo / ".github/ci/line"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text("pytest\n")
    g("add", ".github/ci/line"); g("commit", "-q", "-m", "Add ci line")
    calls.clear(); sys.argv = ["pr", "ready"]
    pr.main()
finally:
    os.chdir(old_cwd)
print("guest_merge ok")
PY
check "$(python3 "$T/guest_merge_cases.py" "$B/pr" "$T" 2>&1 | tail -1)" "guest_merge ok" \
  "merge: theirs refuses pr merge (all forms, torn registry), keeps pr ready --hold label-free, refuses plan/CI/local-path diffs"

[ $fails -eq 0 ] && echo "test_pr: all passed" || { echo "test_pr: $fails failed"; exit 1; }
