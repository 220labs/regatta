#!/usr/bin/env bash
# Tests for `pr rerun <N> [--dry-run]` (pr-rerun-close S1): Actions and CircleCI reruns,
# check-linux trigger handling, shared atomic claim race, strict exit-code separation
# (0 pass/rerun/dry-run, 2 wait/usage/auth/forge/pending/stall/API error, 3 standing refusal).
# Synthetic bare git repo, faked GitHub API and fake ci-circleci stub. No network.
#   bash modules/wharf/tests/test_pr_rerun.sh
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
export REGATTA_CONFIG="$T/regatta-config"; unset REGATTA_HOME REGATTA_LEGACY
export PR_RERUN_POST_CLAIM_RETRY=0
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

# Fake ci-circleci script that validates exact CLI arguments and logs each call
cat > "$T/fake-ci-circleci" <<'PY'
#!/usr/bin/env python3
import os, re, sys
T = os.environ["T"]
args = sys.argv[1:]
# Expected shape: <repo> rerun <job_digits> --branch <branch> --slug <slug>
if (len(args) != 7 or args[1] != "rerun" or not args[2].isdigit()
        or args[3] != "--branch" or not args[4]
        or args[5] != "--slug" or not re.fullmatch(r"(?:circleci|gh)/[^/\s]+/[^/\s]+", args[6])):
    print("fake-ci-circleci: bad args: " + " ".join(args), file=sys.stderr)
    sys.exit(2)
with open(os.path.join(T, "cci.log"), "a") as fh:
    fh.write(f"CCI {args[2]} branch={args[4]} slug={args[6]}\n")
print(f"CCI-RERUN {args[2]} {args[4]} {args[6]}")
slow = os.path.join(T, "cci-slow")
if os.path.exists(slow):
    if open(slow).read().strip() == "started":
        print("workflow check wf1 rerun from failed: wf2 (pipeline 7)")
    sys.stdout.flush()
    import time
    time.sleep(30)
if os.path.exists(os.path.join(T, "cci-refuse")):
    print(f"ci-circleci: workflow already rerun at {args[0]}/.env", file=sys.stderr)
    sys.exit(2)
sys.exit(0)
PY
chmod +x "$T/fake-ci-circleci"

# Runner script that loads libexec/pr and patches common + pr_rerun.CI_CIRCLECI
cat > "$T/run.py" <<'PY'
import importlib.machinery, importlib.util, json, os, pathlib, re, subprocess, sys
loader = importlib.machinery.SourceFileLoader("prmod", sys.argv[1])
spec = importlib.util.spec_from_loader("prmod", loader)
pr = importlib.util.module_from_spec(spec)
loader.exec_module(pr)
import pr_rerun

T = os.environ["T"]
pr_rerun.CI_CIRCLECI = pathlib.Path(T) / "fake-ci-circleci"

def load(name, default):
    try:
        return json.load(open(os.path.join(T, name)))
    except (OSError, ValueError):
        return default

def save(name, obj):
    json.dump(obj, open(os.path.join(T, name), "w"))

cfg = load("env.json", {})
pr.common.token = lambda: cfg.get("token", "tok")
pr.common.repo_slug = lambda url: cfg.get("slug", "o/r")
pr.common.forge = lambda *a, **k: cfg.get("forge", "github")
if "cci_tok" in cfg:
    if cfg["cci_tok"]:
        os.environ["CIRCLECI_TOKEN"] = cfg["cci_tok"]
    else:
        os.environ.pop("CIRCLECI_TOKEN", None)
else:
    os.environ["CIRCLECI_TOKEN"] = "t"

if cfg.get("cci_timeout"):
    pr_rerun.CCI_TIMEOUT_S = cfg["cci_timeout"]

if cfg.get("git_stall"):
    def stall(*a, **k):
        raise subprocess.TimeoutExpired(cmd="git", timeout=30)
    pr_rerun.subprocess.run = stall

def api(method, path, body=None, tok=None, timeout=15):
    state = load("state.json", {})
    # Configurable per-endpoint HTTP errors: {"match": "substring", "method": "GET"|"POST"|None, "code": 502}
    for err in state.get("errors", []):
        if (err.get("method") in (None, method)) and err["match"] in path:
            return err["code"], err.get("body")
    if method == "GET" and path.endswith("/protection/required_status_checks"):
        ctxs = state.get("contexts")
        if ctxs is None:
            return 404, None
        return 200, {"contexts": ctxs}
    if method == "GET" and re.fullmatch(r"/repos/o/r/branches/[^/]+", path):
        return 404, None
    if method == "GET" and path == "/repos/o/r/actions/variables/CI_LINUX_TARGET":
        v = state.get("ci_linux_target")
        if v is None:
            return 404, None
        return 200, {"name": "CI_LINUX_TARGET", "value": v}
    m = re.match(r"/repos/o/r/pulls/(\d+)$", path)
    if method == "GET" and m:
        seq = state.get("pulls_seq", {}).get(m.group(1))
        if seq:
            idx = state.get("pulls_idx", {}).get(m.group(1), 0)
            p = seq[min(idx, len(seq) - 1)]
            state.setdefault("pulls_idx", {})[m.group(1)] = idx + 1
            save("state.json", state)
            return 200, p
        p = state.get("pulls", {}).get(m.group(1))
        return (200, p) if p is not None else (404, None)
    m = re.match(r"/repos/o/r/commits/(\w+)/check-runs", path)
    if method == "GET" and m:
        if "page=1" in path or "page=" not in path:
            rows = state.get("check_runs", {}).get(m.group(1), [])
            if "filter=all" not in path:
                # Mirror GitHub's default filter=latest: only the newest check run per name
                latest = {}
                for row in rows:
                    nm = row.get("name")
                    prev = latest.get(nm)
                    if prev is None or (row.get("started_at") or "", row.get("id", 0)) >= (prev.get("started_at") or "", prev.get("id", 0)):
                        latest[nm] = row
                rows = list(latest.values())
            return 200, {"check_runs": rows}
        return 200, {"check_runs": []}
    m = re.match(r"/repos/o/r/commits/(\w+)/status", path)
    if method == "GET" and m:
        if "page=1" in path or "page=" not in path:
            return 200, {"statuses": state.get("statuses", {}).get(m.group(1), [])}
        return 200, {"statuses": []}
    m = re.match(r"/repos/o/r/actions/runs/(\d+)/jobs", path)
    if method == "GET" and m:
        if "page=1" in path or "page=" not in path:
            jobs = state.get("run_jobs", {}).get(m.group(1))
            if jobs is None:
                jobs = [{"name": "check", "run_attempt": 1}]
            return 200, {"jobs": jobs}
        return 200, {"jobs": []}
    m = re.match(r"/repos/o/r/actions/runs/(\d+)$", path)
    if method == "GET" and m:
        seq = state.get("runs_seq", {}).get(m.group(1))
        if seq:
            idx = state.get("runs_idx", {}).get(m.group(1), 0)
            entry = seq[min(idx, len(seq) - 1)]
            state.setdefault("runs_idx", {})[m.group(1)] = idx + 1
            save("state.json", state)
            return entry["code"], entry.get("body")
        r = state.get("runs", {}).get(m.group(1))
        return (200, r) if r is not None else (404, None)
    m = re.match(r"/repos/o/r/actions/runs/(\d+)/rerun-failed-jobs$", path)
    if method == "POST" and m:
        code = state.get("rerun_post_code", 201)
        if code not in (200, 201, 204):
            print("RERUN-REFUSED", m.group(1), code)
            return code, {"message": "refused"}
        print("RERUN-ACTIONS", m.group(1))
        if m.group(1) in state.get("runs", {}):
            state["runs"][m.group(1)]["run_attempt"] = state["runs"][m.group(1)].get("run_attempt", 1) + 1
            save("state.json", state)
        return code, {}
    m = re.match(r"/repos/o/r/issues/(\d+)/comments", path)
    if m and method == "GET":
        if state.get("comments_fail_left", 0) > 0:
            state["comments_fail_left"] -= 1
            save("state.json", state)
            return 502, None
        if "page=" in path and "page=1" not in path:
            return 200, []
        return 200, state.get("comments", {}).get(m.group(1), [])
    if m and method == "POST":
        lst = state.setdefault("comments", {}).setdefault(m.group(1), [])
        # Optional competing-claim injector: another caller gets a lower id before ours
        rival = state.pop("inject_rival", None)
        if rival and rival.get("pr") == m.group(1):
            lst.append({"id": rival["id"], "body": rival["body"]})
        next_id = max((c["id"] for c in lst), default=0) + 1
        if state.get("claim_id_override"):
            next_id = state.pop("claim_id_override")
        lst.append({"id": next_id, "body": body["body"]})
        if state.get("comments_fail_after_post"):
            state["comments_fail_left"] = state.pop("comments_fail_after_post")
        save("state.json", state)
        text = body["body"].split("\n", 1)[1] if body["body"].startswith("<!--") else body["body"]
        print("COMMENT", m.group(1), next_id, text[:180].replace("\n", " "))
        return 201, {"id": next_id}
    print("UNHANDLED-API", method, path)
    return 404, None

pr.common.api = api
sys.argv = ["pr"] + sys.argv[2:]
try:
    pr.main()
    print("EXIT 0")
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    if e.code not in (None, 0) and not isinstance(e.code, int):
        print(e.code)
    print("EXIT", code)
PY
export T
prrun() { out=$1; shift; (cd "$R" && python3 "$T/run.py" "$PR" "$@") > "$out" 2>&1; }

fresh() {
  O="$T/$1.git"; R="$T/$1"; W="$T/$1-other"
  git init -q --bare -b main "$O"
  git clone -q "$O" "$R" 2>/dev/null
  printf 'x = 1\n' > "$R/code.py"
  git -C "$R" add -A; git -C "$R" commit -qm base; git -C "$R" push -q origin main
  git clone -q "$O" "$W" 2>/dev/null
  rm -f "$T/state.json" "$T/env.json" "$T/cci.log" "$T/cci-refuse" "$T/cci-slow"
}
branch() { git -C "$R" checkout -q -b "$1" origin/main; }
ship() { git -C "$R" push -q origin "$1"; git -C "$R" checkout -q --detach; }
main_commit() { git -C "$W" add -A; git -C "$W" commit -qm "$1"; git -C "$W" push -q origin main; }
tip() { git -C "$O" rev-parse "refs/heads/$1"; }

set_state() {
  python3 - "$T/state.json" "$1" <<'PY'
import json, sys
open(sys.argv[1], "w").write(sys.argv[2])
PY
}
set_env() {
  python3 - "$T/env.json" "$1" <<'PY'
import json, sys
open(sys.argv[1], "w").write(sys.argv[2])
PY
}

echo "== 1. Actions rerun (failure & timed_out), tracking ref untouched, dry-run, second rerun & run_attempt > 1"
fresh a1
branch claude/t/a1; printf 'x = 2\n' > "$R/code.py"; git -C "$R" commit -qam "a1"; ship claude/t/a1
S1=$(tip claude/t/a1)
# Push a second commit from W onto claude/t/a1 so R's tracking ref refs/remotes/origin/claude/t/a1 lags S2
git -C "$W" fetch -q origin; git -C "$W" checkout -q -b claude/t/a1 origin/claude/t/a1
printf 'x = 3\n' > "$W/code.py"; git -C "$W" commit -qam "a1-remote"; git -C "$W" push -q origin claude/t/a1
S2=$(tip claude/t/a1)
git -C "$W" checkout -q main
# Record R's remote tracking ref before pr rerun (must NOT move thanks to --no-tags --refmap=)
BEFORE_TRACK=$(git -C "$R" rev-parse refs/remotes/origin/claude/t/a1)
check "$BEFORE_TRACK" "$S1" "setup: tracking ref starts at S1"
set_state "$(python3 - "$S2" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"10": {"number": 10, "state": "open", "draft": False, "head": {"ref": "claude/t/a1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "timed_out", "started_at": "2999-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/501/job/9"}]},
    "runs": {"501": {"id": 501, "status": "completed", "conclusion": "timed_out", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 1}},
}))
PY
)"
prrun "$T/a1-dry.out" rerun 10 --dry-run
has "$T/a1-dry.out" "EXIT 0" "dry-run exits 0"
has "$T/a1-dry.out" "would rerun run 501" "dry-run previews Actions rerun"
lacks "$T/a1-dry.out" "RERUN-ACTIONS" "dry-run posts no rerun"
lacks "$T/a1-dry.out" "COMMENT" "dry-run posts no comment"
check "$(git -C "$R" rev-parse refs/remotes/origin/claude/t/a1)" "$S1" "fetch --no-tags --refmap= leaves tracking ref untouched"

prrun "$T/a1-go.out" rerun 10
has "$T/a1-go.out" "EXIT 0" "Actions timed_out rerun exits 0"
has "$T/a1-go.out" "RERUN-ACTIONS 501" "Actions rerun-failed-jobs called"
has "$T/a1-go.out" "COMMENT 10 1 **pr rerun:**" "claim comment posted"
has "$T/state.json" "<!-- pr-restack rerun=501 -->" "shared RESTACK_RERUN marker persisted"

# Second rerun on same run (marker present): exit 3
prrun "$T/a1-dup.out" rerun 10
has "$T/a1-dup.out" "EXIT 3" "second rerun (marker present) exits 3"
lacks "$T/a1-dup.out" "RERUN-ACTIONS" "second rerun does not call provider"

# No marker, but run_attempt > 1 (e.g. hand rerun in UI): exit 3
set_state "$(python3 - "$S2" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"10": {"number": 10, "state": "open", "draft": False, "head": {"ref": "claude/t/a1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2999-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/502/job/9"}]},
    "runs": {"502": {"id": 502, "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 2}},
}))
PY
)"
prrun "$T/a1-att2.out" rerun 10
has "$T/a1-att2.out" "EXIT 3" "run_attempt > 1 exits 3"
has "$T/a1-att2.out" "run_attempt > 1" "names run_attempt > 1"
lacks "$T/a1-att2.out" "RERUN-ACTIONS" "run_attempt > 1 does not call provider"

# Attempt 1 was `check (round)` and attempt 2 is the first `check` (start_whole): flake rerun allowed once, attempt 3 refused
set_state "$(python3 - "$S2" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"10": {"number": 10, "state": "open", "draft": False, "head": {"ref": "claude/t/a1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2999-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/503/job/9"}]},
    "runs": {"503": {"id": 503, "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 2}},
    "run_jobs": {"503": [{"name": "check (round)", "run_attempt": 1}, {"name": "check", "run_attempt": 2}]},
}))
PY
)"
prrun "$T/a1-round-att2.out" rerun 10
has "$T/a1-round-att2.out" "EXIT 0" "first check at attempt 2 after check (round): rerun allowed"
has "$T/a1-round-att2.out" "RERUN-ACTIONS 503" "  calls rerun-failed-jobs"

set_state "$(python3 - "$S2" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"10": {"number": 10, "state": "open", "draft": False, "head": {"ref": "claude/t/a1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2999-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/504/job/9"}]},
    "runs": {"504": {"id": 504, "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 3}},
    "run_jobs": {"504": [{"name": "check (round)", "run_attempt": 1}, {"name": "check", "run_attempt": 2}, {"name": "check", "run_attempt": 3}]},
}))
PY
)"
prrun "$T/a1-round-att3.out" rerun 10
has "$T/a1-round-att3.out" "EXIT 3" "attempt 3 after first check at attempt 2: refused"
has "$T/a1-round-att3.out" "run_attempt > 2" "  names run_attempt > 2"
lacks "$T/a1-round-att3.out" "RERUN-ACTIONS" "  does not call provider"

echo "== 2. All checks passing -> exit 0; pending check -> exit 2"
set_state "$(python3 - "$S2" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"10": {"number": 10, "state": "open", "draft": False, "head": {"ref": "claude/t/a1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "success"}]},
}))
PY
)"
prrun "$T/pass.out" rerun 10
has "$T/pass.out" "EXIT 0" "all checks passing exits 0"
has "$T/pass.out" "all required checks passing" "reports all passing"

set_state "$(python3 - "$S2" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"10": {"number": 10, "state": "open", "draft": False, "head": {"ref": "claude/t/a1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "in_progress", "conclusion": None}]},
}))
PY
)"
prrun "$T/pend.out" rerun 10
has "$T/pend.out" "EXIT 2" "pending check exits 2"

echo "== 3. CircleCI reruns: explicit circleci/ URL, .circleci/project-slug, and CI_LINUX_TARGET"
fresh c1
mkdir -p "$W/.circleci"; printf '# slug comment\ncircleci/FILEORG/FILEPROJ\n' > "$W/.circleci/project-slug"
main_commit "add circleci slug"; git -C "$R" fetch -q origin
branch claude/t/c1; printf 'c = 1\n' > "$R/code.py"; git -C "$R" commit -qam "c1"; ship claude/t/c1
CS=$(tip claude/t/c1)

# 3a: explicit circleci/ URL wins even when CI_LINUX_TARGET differs
set_state "$(python3 - "$CS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["ci/circleci: check-linux"],
    "ci_linux_target": "circleci/OTHERORG/OTHERPROJ",
    "pulls": {"20": {"number": 20, "state": "open", "draft": False, "head": {"ref": "claude/t/c1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "statuses": {sha: [{"id": 1, "context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://app.circleci.com/pipelines/circleci/URLORG/URLPROJ/15/workflows/wf1/jobs/88"}]},
}))
PY
)"
prrun "$T/c1-url.out" rerun 20
has "$T/c1-url.out" "EXIT 0" "CircleCI explicit URL rerun exits 0"
has "$T/cci.log" "CCI 88 branch=claude/t/c1 slug=circleci/URLORG/URLPROJ" "explicit circleci/ URL slug used"
has "$T/state.json" "<!-- pr-restack rerun=circleci:circleci/URLORG/URLPROJ:88 -->" "CircleCI claim marker written"

# 3b: gh/ URL with CI_LINUX_TARGET set -> the URL's own project (job numbers are per project)
set_state "$(python3 - "$CS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["ci/circleci: check-linux"],
    "ci_linux_target": "circleci/VARORG/VARPROJ",
    "pulls": {"20": {"number": 20, "state": "open", "draft": False, "head": {"ref": "claude/t/c1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "statuses": {sha: [{"id": 2, "context": "ci/circleci: check-linux", "state": "error", "target_url": "https://circleci.com/gh/o/r/89?utm_campaign=vcs"}]},
}))
PY
)"
prrun "$T/c1-var.out" rerun 20
has "$T/c1-var.out" "EXIT 0" "CircleCI gh/ URL rerun exits 0"
has "$T/cci.log" "CCI 89 branch=claude/t/c1 slug=gh/o/r" "gh/ URL's own project wins over CI_LINUX_TARGET"
lacks "$T/cci.log" "slug=circleci/VARORG/VARPROJ" "  never the variable's other project"

# 3c: gh/ URL with CI_LINUX_TARGET unset -> the URL's own project, over .circleci/project-slug
set_state "$(python3 - "$CS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["ci/circleci: check-linux"],
    "pulls": {"20": {"number": 20, "state": "open", "draft": False, "head": {"ref": "claude/t/c1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "statuses": {sha: [{"id": 3, "context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://circleci.com/gh/o/r/90"}]},
}))
PY
)"
prrun "$T/c1-file.out" rerun 20
has "$T/c1-file.out" "EXIT 0" "CircleCI gh/ URL rerun exits 0 with a project-slug file"
has "$T/cci.log" "CCI 90 branch=claude/t/c1 slug=gh/o/r" "gh/ URL's own project wins over .circleci/project-slug"

# 3d: CircleCI provider refusal after marker -> exit 3 + refusal comment
touch "$T/cci-refuse"
set_state "$(python3 - "$CS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["ci/circleci: check-linux"],
    "pulls": {"20": {"number": 20, "state": "open", "draft": False, "head": {"ref": "claude/t/c1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "statuses": {sha: [{"id": 4, "context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://circleci.com/gh/o/r/91"}]},
}))
PY
)"
prrun "$T/c1-ref.out" rerun 20
has "$T/c1-ref.out" "EXIT 3" "CircleCI refusal after marker exits 3"
has "$T/c1-ref.out" "CircleCI refused the rerun of job 91" "CircleCI refusal reported and commented"
lacks "$T/state.json" "$R/.env" "local checkout path redacted from PR comment"
rm -f "$T/cci-refuse"

# 3d': ci-circleci times out — after printing its rerun line: started (exit 0); before it: result unknown, never "refused"
set_env '{"cci_timeout": 2}'
for mode in started silent; do
  printf '%s' "$mode" > "$T/cci-slow"
  job=93; [ "$mode" = silent ] && job=94
  set_state "$(python3 - "$CS" "$job" <<'PY'
import json, sys
sha, job = sys.argv[1], sys.argv[2]
print(json.dumps({
    "contexts": ["ci/circleci: check-linux"],
    "pulls": {"20": {"number": 20, "state": "open", "draft": False, "head": {"ref": "claude/t/c1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "statuses": {sha: [{"id": 7, "context": "ci/circleci: check-linux", "state": "failure", "target_url": f"https://circleci.com/gh/o/r/{job}"}]},
}))
PY
)"
  prrun "$T/c1-slow-$mode.out" rerun 20
done
has "$T/c1-slow-started.out" "EXIT 0" "a ci-circleci timeout after its rerun line: the rerun started (exit 0)"
has "$T/c1-slow-silent.out" "EXIT 3" "a ci-circleci timeout before its rerun line: exit 3"
has "$T/c1-slow-silent.out" "result unknown (it may have started)" "  says the result is unknown"
lacks "$T/c1-slow-silent.out" "CircleCI refused" "  never reported as refused"
rm -f "$T/cci-slow"; set_env '{}'

# 3e: Missing CIRCLECI_TOKEN (no env, no .env) -> exit 2 before claim, no marker posted
set_env '{"cci_tok": ""}'
set_state "$(python3 - "$CS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["ci/circleci: check-linux"],
    "pulls": {"20": {"number": 20, "state": "open", "draft": False, "head": {"ref": "claude/t/c1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "statuses": {sha: [{"id": 5, "context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://circleci.com/gh/o/r/92"}]},
}))
PY
)"
prrun "$T/c1-notok.out" rerun 20
has "$T/c1-notok.out" "EXIT 2" "missing CIRCLECI_TOKEN exits 2 before claim"
lacks "$T/c1-notok.out" "COMMENT" "missing CIRCLECI_TOKEN posts no claim comment"
lacks "$T/cci.log" "CCI 92 " "missing CIRCLECI_TOKEN does not invoke ci-circleci"
set_env '{}'

# 3f: CircleCI pipeline-only, workflow-only, and embedded-query URLs -> unrerunnable (exit 3)
for bad_url in \
  "https://app.circleci.com/pipelines/circleci/URLORG/URLPROJ/15" \
  "https://app.circleci.com/pipelines/circleci/URLORG/URLPROJ/15/workflows/wf1" \
  "https://app.circleci.com/pipelines/gh/o/r/15" \
  "https://app.circleci.com/pipelines/gh/o/r/15/workflows/wf1" \
  "https://evil.example/?ref=https://app.circleci.com/jobs/circleci/ORG/PROJ/15"; do
  set_state "$(python3 - "$CS" "$bad_url" <<'PY'
import json, sys
sha, url = sys.argv[1], sys.argv[2]
print(json.dumps({
    "contexts": ["ci/circleci: check-linux"],
    "pulls": {"20": {"number": 20, "state": "open", "draft": False, "head": {"ref": "claude/t/c1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "statuses": {sha: [{"id": 6, "context": "ci/circleci: check-linux", "state": "failure", "target_url": url}]},
}))
PY
)"
  prrun "$T/c1-badurl.out" rerun 20
  has "$T/c1-badurl.out" "EXIT 3" "non-job CircleCI URL rejected as unrerunnable: $bad_url"
done

echo "== 4. ci/circleci: check-linux trigger handling (fresh success pending, stale success refused, failed trigger rerun)"
FRESH_TS=$(python3 -c 'import datetime; print((datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=300)).strftime("%Y-%m-%dT%H:%M:%SZ"))')
STALE_TS=$(python3 -c 'import datetime; print((datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=7200)).strftime("%Y-%m-%dT%H:%M:%SZ"))')

# 4a: fresh trigger success within 3600 s (even with a newer skipped trigger from label event) -> pending (exit 2)
set_state "$(python3 - "$CS" "$FRESH_TS" <<'PY'
import json, sys
sha, ts = sys.argv[1], sys.argv[2]
print(json.dumps({
    "contexts": ["check", "ci/circleci: check-linux"],
    "pulls": {"21": {"number": 21, "state": "open", "draft": False, "head": {"ref": "claude/t/c1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [
        {"id": 1, "name": "check", "status": "completed", "conclusion": "success"},
        {"id": 2, "name": "trigger", "status": "completed", "conclusion": "success", "started_at": ts, "completed_at": ts},
        {"id": 3, "name": "trigger", "status": "completed", "conclusion": "skipped", "started_at": "2999-01-01T00:00:00Z"},
    ]},
}))
PY
)"
prrun "$T/tr-fresh.out" rerun 21
has "$T/tr-fresh.out" "EXIT 2" "fresh trigger success within 3600 s reads pending (exit 2)"

# 4b: stale trigger success > 3600 s with no status -> unrerunnable (exit 3)
set_state "$(python3 - "$CS" "$STALE_TS" <<'PY'
import json, sys
sha, ts = sys.argv[1], sys.argv[2]
print(json.dumps({
    "contexts": ["check", "ci/circleci: check-linux"],
    "pulls": {"21": {"number": 21, "state": "open", "draft": False, "head": {"ref": "claude/t/c1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [
        {"id": 1, "name": "check", "status": "completed", "conclusion": "success"},
        {"id": 2, "name": "trigger", "status": "completed", "conclusion": "success", "started_at": ts, "completed_at": ts},
    ]},
}))
PY
)"
prrun "$T/tr-old.out" rerun 21
has "$T/tr-old.out" "EXIT 3" "trigger success older than 3600 s with no status exits 3"

# 4b': trigger success whose completed_at and started_at cannot be read -> a wait (exit 2), never a refusal
set_state "$(python3 - "$CS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check", "ci/circleci: check-linux"],
    "pulls": {"21": {"number": 21, "state": "open", "draft": False, "head": {"ref": "claude/t/c1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [
        {"id": 1, "name": "check", "status": "completed", "conclusion": "success"},
        {"id": 2, "name": "trigger", "status": "completed", "conclusion": "success", "started_at": None, "completed_at": "garbled"},
    ]},
}))
PY
)"
prrun "$T/tr-notime.out" rerun 21
has "$T/tr-notime.out" "EXIT 2" "trigger success with unreadable times reads as a wait (exit 2)"
lacks "$T/tr-notime.out" "more than 3600 s" "  never the stale-success refusal"

# 4c: failed trigger run -> reruns trigger's Actions run (ignoring newer skipped label trigger)
set_state "$(python3 - "$CS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check", "ci/circleci: check-linux"],
    "pulls": {"21": {"number": 21, "state": "open", "draft": False, "head": {"ref": "claude/t/c1", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [
        {"id": 1, "name": "check", "status": "completed", "conclusion": "success"},
        {"id": 2, "name": "trigger", "status": "completed", "conclusion": "failure", "started_at": "2999-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/601/job/1"},
        {"id": 3, "name": "trigger", "status": "completed", "conclusion": "skipped", "started_at": "2999-01-02T00:00:00Z"},
    ]},
    "runs": {"601": {"id": 601, "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 1}},
}))
PY
)"
prrun "$T/tr-fail.out" rerun 21
has "$T/tr-fail.out" "EXIT 0" "failed trigger run reruns (exit 0)"
has "$T/tr-fail.out" "RERUN-ACTIONS 601" "trigger's Actions run 601 rerun"

echo "== 5. Stale-vs-base refusal -> exit 3 pointing to pr restack"
fresh st
branch claude/t/st; printf 's = 1\n' > "$R/code.py"; git -C "$R" commit -qam "st"; ship claude/t/st
STS=$(tip claude/t/st)
git -C "$W" pull -q; printf 'm = 1\n' > "$W/main_only.py"; main_commit "main moved"
set_state "$(python3 - "$STS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"30": {"number": 30, "state": "open", "draft": False, "head": {"ref": "claude/t/st", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2000-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/701/job/1"}]},
    "runs": {"701": {"id": 701, "status": "completed", "conclusion": "failure", "created_at": "2000-01-01T00:00:00Z", "run_attempt": 1}},
}))
PY
)"
prrun "$T/st1.out" rerun 30
has "$T/st1.out" "EXIT 3" "stale merge-ref run exits 3"
has "$T/st1.out" "pr restack 30" "stale refusal points to pr restack <N>"
lacks "$T/st1.out" "RERUN-ACTIONS" "stale run is never rerun"

# Head-tested status behind main also reads stale
set_state "$(python3 - "$STS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["ci/circleci: check-linux"],
    "pulls": {"30": {"number": 30, "state": "open", "draft": False, "head": {"ref": "claude/t/st", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "statuses": {sha: [{"id": 1, "context": "ci/circleci: check-linux", "state": "failure", "target_url": "https://github.com/o/r/actions/runs/702"}]},
    "runs": {"702": {"id": 702, "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 1}},
}))
PY
)"
prrun "$T/st2.out" rerun 30
has "$T/st2.out" "EXIT 3" "head-tested status behind main exits 3"
has "$T/st2.out" "pr restack 30" "points to pr restack <N>"

echo "== 6. Cancelled, unrerunnable, and non-open/fork/draft refusals (all exit 3)"
fresh rf
branch claude/t/rf; printf 'r = 1\n' > "$R/code.py"; git -C "$R" commit -qam "rf"; ship claude/t/rf
RFS=$(tip claude/t/rf)

# cancelled check run
set_state "$(python3 - "$RFS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"40": {"number": 40, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "cancelled", "details_url": "https://github.com/o/r/actions/runs/801/job/1"}]},
}))
PY
)"
prrun "$T/rf-can.out" rerun 40
has "$T/rf-can.out" "EXIT 3" "cancelled check run exits 3"

# unrerunnable external status (neither Actions nor CircleCI)
set_state "$(python3 - "$RFS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["ext/lint"],
    "pulls": {"40": {"number": 40, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "statuses": {sha: [{"id": 1, "context": "ext/lint", "state": "failure", "target_url": "https://example.invalid/build/9"}]},
}))
PY
)"
prrun "$T/rf-unr.out" rerun 40
has "$T/rf-unr.out" "EXIT 3" "unrerunnable check exits 3"

# draft, closed, fork PRs
for kind in draft closed fork; do
  set_state "$(python3 - "$RFS" "$kind" <<'PY'
import json, sys
sha, k = sys.argv[1], sys.argv[2]
pr = {"number": 40, "state": "closed" if k == "closed" else "open", "draft": k == "draft",
      "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "other/r" if k == "fork" else "o/r"}},
      "base": {"ref": "main"}}
print(json.dumps({"contexts": ["check"], "pulls": {"40": pr}}))
PY
)"
  prrun "$T/rf-$kind.out" rerun 40
  has "$T/rf-$kind.out" "EXIT 3" "$kind PR exits 3"
done

echo "== 7. Competing-claim race & Actions provider refusal after marker"
# Competing-claim race: rival comment id 5 lands before our comment id 6 -> we do NOT rerun, exit 3
set_state "$(python3 - "$RFS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"41": {"number": 41, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2999-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/810/job/1"}]},
    "runs": {"810": {"id": 810, "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 1}},
    "inject_rival": {"pr": "41", "id": 5, "body": "<!-- pr-restack rerun=810 -->\n**pr restack:** rival"},
}))
PY
)"
prrun "$T/race.out" rerun 41
has "$T/race.out" "EXIT 3" "competing-claim loss exits 3"
has "$T/race.out" "already claimed" "reports claim lost"
lacks "$T/race.out" "RERUN-ACTIONS" "loser never calls rerun-failed-jobs"

# Actions provider refusal after winning claim marker -> exit 3 + refusal comment
set_state "$(python3 - "$RFS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"42": {"number": 42, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2999-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/811/job/1"}]},
    "runs": {"811": {"id": 811, "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 1}},
    "rerun_post_code": 403,
}))
PY
)"
prrun "$T/prov-ref.out" rerun 42
has "$T/prov-ref.out" "EXIT 3" "provider refusal after claim exits 3"
has "$T/prov-ref.out" "RERUN-REFUSED 811 403" "attempted provider call"
has "$T/prov-ref.out" "GitHub refused the rerun of run 811 (HTTP 403)" "refusal comment posted on PR"

# Post-claim GET /actions/runs/815 returning 502 -> clarifying comment posted, exit 3
set_state "$(python3 - "$RFS" <<'PY'
import json, sys
sha = sys.argv[1]
ok_run = {"id": 815, "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 1}
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"44": {"number": 44, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2999-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/815/job/1"}]},
    "runs_seq": {"815": [{"code": 200, "body": ok_run}, {"code": 502, "body": None}]},
}))
PY
)"
prrun "$T/post-502.out" rerun 44
has "$T/post-502.out" "EXIT 3" "post-claim run read 502 exits 3"
has "$T/post-502.out" "could not verify run 815 after claiming" "clarifying comment posted after post-claim 502"
lacks "$T/post-502.out" "RERUN-ACTIONS" "no rerun called when post-claim read failed"

# Post-claim read 502, then a 200 with an unreadable run_attempt -> the reason is the run_attempt, not the stale 502
set_state "$(python3 - "$RFS" <<'PY'
import json, sys
sha = sys.argv[1]
ok_run = {"id": 816, "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 1}
bad_run = dict(ok_run, run_attempt="bad")
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"46": {"number": 46, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2999-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/816/job/1"}]},
    "runs_seq": {"816": [{"code": 200, "body": ok_run}, {"code": 502, "body": None}, {"code": 200, "body": bad_run}]},
}))
PY
)"
prrun "$T/post-502-bad.out" rerun 46
has "$T/post-502-bad.out" "EXIT 3" "post-claim 502 then unreadable run_attempt exits 3"
has "$T/post-502-bad.out" "has unreadable run_attempt" "  names the unreadable run_attempt"
lacks "$T/post-502-bad.out" "HTTP 502" "  does not report the stale 502"
lacks "$T/post-502-bad.out" "RERUN-ACTIONS" "  no rerun called"

# Claim read-back fails after the mark posted: once -> retried, rerun (0); every time -> said on the PR, refused (3)
for nfail in 1 3; do
  rid=$((830 + nfail))
  set_state "$(python3 - "$RFS" "$rid" "$nfail" <<'PY'
import json, sys
sha, rid, fails = sys.argv[1], sys.argv[2], int(sys.argv[3])
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"47": {"number": 47, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2999-01-01T00:00:00Z", "details_url": f"https://github.com/o/r/actions/runs/{rid}/job/1"}]},
    "runs": {rid: {"id": int(rid), "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 1}},
    "comments_fail_after_post": fails,
}))
PY
)"
  prrun "$T/claim-rb-$nfail.out" rerun 47
done
has "$T/claim-rb-1.out" "EXIT 0" "claim read-back failing once: retried, the rerun asked"
has "$T/claim-rb-1.out" "RERUN-ACTIONS 831" "  rerun-failed-jobs called"
has "$T/claim-rb-3.out" "EXIT 3" "claim read-back failing every time: exit 3, never a wait the mark would turn into 'asked already'"
has "$T/claim-rb-3.out" "could not verify the claim on run 833" "  says so"
has "$T/claim-rb-3.out" "the rerun claim on 833 could not be verified" "  on the PR too"
lacks "$T/claim-rb-3.out" "RERUN-ACTIONS" "  no rerun asked"

echo "== 7b. Protection read fail-closed: HTTP 403 on /branches/main, corrupt/symlink protection file, no working-tree fallback"
set_state "$(python3 - "$RFS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "pulls": {"45": {"number": 45, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "errors": [{"match": "/branches/main", "method": "GET", "code": 403}],
}))
PY
)"
prrun "$T/prot-403.out" rerun 45
has "$T/prot-403.out" "EXIT 2" "HTTP 403 on /branches/main exits 2 instead of shrinking to [check]"

# Corrupt .github/main-protection.json on origin/main -> exit 2 (never shrinks to [check])
mkdir -p "$W/.github"; printf '{bad json' > "$W/.github/main-protection.json"
main_commit "corrupt protection"
set_state "$(python3 - "$RFS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "pulls": {"45": {"number": 45, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
}))
PY
)"
prrun "$T/prot-bad.out" rerun 45
has "$T/prot-bad.out" "EXIT 2" "corrupt origin/main:.github/main-protection.json exits 2"

# Non-UTF-8 .github/main-protection.json on origin/main -> exit 2 (no uncaught UnicodeDecodeError)
python3 -c 'import sys; open(sys.argv[1], "wb").write(b"\xff\xfe")' "$W/.github/main-protection.json"
main_commit "binary protection"
prrun "$T/prot-bin.out" rerun 45
has "$T/prot-bin.out" "EXIT 2" "non-UTF-8 main-protection.json exits 2 without traceback"
lacks "$T/prot-bin.out" "Traceback" "  no traceback on non-UTF-8 file"

# Symlink .github/main-protection.json on origin/main -> exit 2
rm -f "$W/.github/main-protection.json"; ln -s ../code.py "$W/.github/main-protection.json"
main_commit "symlink protection"
prrun "$T/prot-sym.out" rerun 45
has "$T/prot-sym.out" "EXIT 2" "symlink main-protection.json exits 2"

# Malformed shapes in .github/main-protection.json on origin/main -> exit 2, no traceback, never a shrunk list
# (deep nesting, non-list contexts/checks, a string contexts, a checks list with non-object entries)
rm -f "$W/.github/main-protection.json"
i=0
for body in DEEP '{"required_status_checks": {"contexts": 123}}' '{"required_status_checks": {"checks": 123}}' \
    '{"required_status_checks": {"contexts": "check"}}' \
    '{"required_status_checks": {"checks": ["check", "ci/circleci: check-linux"]}}' \
    '{"required_status_checks": {"contexts": ["check", ""]}}' '{"required_status_checks": {"checks": [{"context": 5}]}}'; do
  i=$((i+1))
  if [ "$body" = DEEP ]; then
    python3 -c 'import sys; open(sys.argv[1], "w").write("[" * 100000 + "]" * 100000)' "$W/.github/main-protection.json"
  else
    printf '%s' "$body" > "$W/.github/main-protection.json"
  fi
  main_commit "malformed protection $i"
  set_state "$(python3 - "$RFS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "pulls": {"45": {"number": 45, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "success"},
                         {"id": 2, "name": "ci/circleci: check-linux", "status": "completed", "conclusion": "failure"}]},
}))
PY
)"
  prrun "$T/prot-shape-$i.out" rerun 45
  has "$T/prot-shape-$i.out" "EXIT 2" "malformed main-protection.json shape $i exits 2"
  lacks "$T/prot-shape-$i.out" "Traceback" "  shape $i: no traceback"
  lacks "$T/prot-shape-$i.out" "all required checks passing" "  shape $i: never reads as passing"
done

# Remove .github/main-protection.json from origin/main, plant dirty local file -> working tree ignored
git -C "$W" rm -q .github/main-protection.json; main_commit "remove protection"
mkdir -p "$R/.github"; printf '{"required_status_checks": {"contexts": ["dirty-only"]}}' > "$R/.github/main-protection.json"
set_state "$(python3 - "$RFS" <<'PY'
import json, sys
sha = sys.argv[1]
print(json.dumps({
    "pulls": {"45": {"number": 45, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "success"}]},
}))
PY
)"
prrun "$T/prot-wt.out" rerun 45
has "$T/prot-wt.out" "EXIT 0" "dirty local working-tree main-protection.json is ignored"
rm -rf "$R/.github"

echo "== 8. Mid-run PR head change before claim -> exit 2"
set_state "$(python3 - "$RFS" <<'PY'
import json, sys
sha = sys.argv[1]
p1 = {"number": 43, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}
p2 = {"number": 43, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": "0" * 40, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}
print(json.dumps({
    "contexts": ["check"],
    "pulls_seq": {"43": [p1, p2]},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2999-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/812/job/1"}]},
    "runs": {"812": {"id": 812, "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 1}},
}))
PY
)"
prrun "$T/midrun.out" rerun 43
has "$T/midrun.out" "EXIT 2" "mid-run PR head change exits 2"
lacks "$T/midrun.out" "COMMENT" "no claim posted after head moved"
lacks "$T/midrun.out" "RERUN-ACTIONS" "no rerun called after head moved"

echo "== 9. Pre-marker HTTP 0/401/403/404/429/502 waits (read and marker POST) -> all exit 2"
for code in 0 401 403 404 429 502; do
  set_state "$(python3 - "$code" <<'PY'
import json, sys
print(json.dumps({"errors": [{"match": "/pulls/50", "method": "GET", "code": int(sys.argv[1])}]}))
PY
)"
  prrun "$T/http-r-$code.out" rerun 50
  has "$T/http-r-$code.out" "EXIT 2" "pre-marker GET HTTP $code exits 2"
done

for code in 0 401 403 404 429 502; do
  set_state "$(python3 - "$RFS" "$code" <<'PY'
import json, sys
sha, code = sys.argv[1], int(sys.argv[2])
print(json.dumps({
    "contexts": ["check"],
    "pulls": {"51": {"number": 51, "state": "open", "draft": False, "head": {"ref": "claude/t/rf", "sha": sha, "repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}},
    "check_runs": {sha: [{"id": 1, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2999-01-01T00:00:00Z", "details_url": "https://github.com/o/r/actions/runs/820/job/1"}]},
    "runs": {"820": {"id": 820, "status": "completed", "conclusion": "failure", "created_at": "2999-01-01T00:00:00Z", "run_attempt": 1}},
    "errors": [{"match": "/issues/51/comments", "method": "POST", "code": code}],
}))
PY
)"
  prrun "$T/http-w-$code.out" rerun 51
  has "$T/http-w-$code.out" "EXIT 2" "pre-marker comment POST HTTP $code exits 2"
  lacks "$T/http-w-$code.out" "RERUN-ACTIONS" "  no rerun after failed marker POST HTTP $code"
done

echo "== 10. Missing token, non-GitHub forge, usage errors, and GitStall -> all exit 2"
set_env '{"token": ""}'
prrun "$T/notok.out" rerun 10
has "$T/notok.out" "EXIT 2" "missing token exits 2"

set_env '{"slug": "", "forge": "none"}'
prrun "$T/nogh.out" rerun 10
has "$T/nogh.out" "EXIT 2" "non-GitHub forge exits 2"

set_env '{}'
prrun "$T/u1.out" rerun
has "$T/u1.out" "EXIT 2" "usage: missing PR number exits 2"
prrun "$T/u2.out" rerun abc
has "$T/u2.out" "EXIT 2" "usage: non-numeric PR exits 2"
prrun "$T/u2b.out" rerun ²
has "$T/u2b.out" "EXIT 2" "usage: a Unicode digit int() refuses exits 2"
lacks "$T/u2b.out" "Traceback" "  no traceback"
prrun "$T/u3.out" rerun 10 --bogus
has "$T/u3.out" "EXIT 2" "usage: unknown option exits 2"

set_env '{"git_stall": true}'
prrun "$T/stall.out" rerun 10
has "$T/stall.out" "EXIT 2" "GitStall exits 2"

echo
[ "$fails" = 0 ] && echo "pr-rerun: all passed" || echo "pr-rerun: $fails failed"
[ "$fails" = 0 ]
