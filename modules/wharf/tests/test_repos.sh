#!/usr/bin/env bash
# Tests for the GitHub side of bin/repos and its helpers in hooks/common.py: --github's CI and
# automerge settings (common.ci_settings) with its --apply refusals, the merge wait bin/pr merge
# and sparks share (common.merge_pr_waiting), open_pr's `hold` on a non-draft fallback and
# ready_pr taking it off, and `repos --hooks` opening its PR as a draft. GitHub is a fake
# common.api and a fake `gh` on PATH: nothing here speaks to GitHub.
#   bash modules/wharf/tests/test_repos.sh
export REGATTA_CONFIG="${REGATTA_CONFIG:-$HOME/.config/regatta}"   # before any case moves HOME: the core and the private files are found there (regatta-modules B1)
set -u
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/: the tools under test (B6)
# github-repo's owner road is an attended one (D1-B): a dispatched run carries both markers, and a case meaning an
# unattended caller sets its own
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
# A scratch registry, never the real one (C3): its folder's name is the registry's home repo, as
# github-repo reads it from where the file really sits.
mkdir -p "$T/reg/overlay"
printf '{"machine_account": "m", "repos": {"overlay": {"github": "o/overlay"}}}\n' > "$T/reg/overlay/repos.json"
export CLAUDE_REPOS_JSON="$T/reg/overlay/repos.json"
# never the fleet's queue: `repos --branches` asks this empty stand-in for its parked branches
printf '#!/bin/sh\necho \047{"entries": [], "bad_stores": []}\047\n' > "$T/empty-dq"; chmod +x "$T/empty-dq"
export SYNC_DISPATCH_QUEUE="$T/empty-dq"
fails=0

# ---- the Python cases: one process, a fake GitHub per case ----------------------------------------
python3 - "$B" <<'EOF' || fails=$((fails+1))
import base64, contextlib, importlib.machinery, importlib.util, io, json, sys
from pathlib import Path
B = Path(sys.argv[1])
sys.path.insert(0, str(B.parent / "lib"))
import core_path
core_path.require()
import common

fails = 0
def check(cond, label):
    global fails
    print(("  ok   " if cond else "  FAIL ") + label)
    fails += not cond

SETTINGS = json.loads((B.parent / "templates" / "code" / ".github" / "repo-settings.json").read_text())
PROT = json.loads((B.parent / "templates" / "code" / ".github" / "main-protection.json").read_text())
CHECK = (B.parent / "templates" / "code" / ".github" / "workflows" / "check.yml").read_text()  # its job is `check`
FULL = {common.CHECK_YML: CHECK, common.AUTOMERGE_YML: "on: pull_request",
        common.REPO_SETTINGS: json.dumps(SETTINGS), common.MAIN_PROTECTION: json.dumps(PROT)}
def files(**over):
    """FULL with some files replaced; None removes one."""
    f = dict(FULL)
    for k, v in over.items():
        k = {"check": common.CHECK_YML, "prot": common.MAIN_PROTECTION, "am": common.AUTOMERGE_YML}[k]
        if v is None:
            f.pop(k)
        else:
            f[k] = v
    return f


class GitHub:
    """Just enough of the REST API: a repo, its main's protection, its labels, its files."""
    def __init__(self, repo=None, prot=None, labels=("hold",), files=None, refuse=None, admin=True, branch=True, ruleset=False):
        self.repo = dict({"default_branch": "main", "full_name": "o/r"}, **(repo or {}))
        self.admin, self.branch = admin, branch  # a non-admin token reads protection as 404 (logbook #6)
        self.ruleset = ruleset  # a repository ruleset on main: the branch reads protected, no classic protection
        self.prot, self.labels, self.files = prot, set(labels), dict(files or {})
        self.refuse = refuse or {}  # (method, path fragment) -> status
        self.truncated = False  # a trees read GitHub cut short
        self.calls, self.puts = [], []

    def writes(self):
        return [(m, p) for m, p in self.calls if m != "GET"]

    def api(self, method, path, body=None, tok=None, timeout=15):
        self.calls.append((method, path))
        for (m, frag), st in self.refuse.items():
            if m == method and frag in path:
                return st, {"message": "refused"}
        bare = path.split("?")[0]
        if bare == "/repos/o/r":
            if method == "PATCH":
                self.repo.update(body)
            return 200, dict(self.repo)
        if bare == "/repos/o/r/branches/main":
            # as GitHub answers any reader: `protection.enabled` is the classic protection alone
            return ((200, {"name": "main", "protected": bool(self.prot) or self.ruleset, "protection": {"enabled": bool(self.prot)}})
                    if self.branch else (404, {"message": "Branch not found"}))
        if bare.endswith("/branches/main/protection"):
            if not self.admin:
                return 404, {"message": "Not Found"}
            if method == "PUT":
                self.puts.append(body)
                rsc = body["required_status_checks"]  # null in the baseline: no check required
                self.prot = {"required_status_checks": {"contexts": rsc["contexts"]} if rsc else None}
                if body.get("required_pull_request_reviews"):  # as GitHub reads it back
                    self.prot.update(required_pull_request_reviews=body["required_pull_request_reviews"],
                                     allow_force_pushes={"enabled": body["allow_force_pushes"]},
                                     allow_deletions={"enabled": body["allow_deletions"]})
            return (200, self.prot) if self.prot else (404, {"message": "Branch not protected"})
        if bare.startswith("/repos/o/r/labels"):
            if method == "POST":
                self.labels.add(body["name"])
                return 201, body
            return (200, {}) if bare.rsplit("/", 1)[1] in self.labels else (404, None)
        if bare.startswith("/repos/o/r/git/trees/"):   # main's whole tree, recursive: the files and their folders
            return 200, {"tree": [{"path": k, "type": "blob"} for k in self.files], "truncated": self.truncated}
        if bare.startswith("/repos/o/r/contents/"):
            f = self.files.get(bare[len("/repos/o/r/contents/"):])
            return (200, {"encoding": "base64", "content": base64.b64encode(f.encode()).decode()}) if f is not None else (404, None)
        return 404, None


def run(gh, apply=False, knowledge=False, files=FULL):
    common.api = gh.api
    return common.ci_settings("o/r", files.get, tok="t", apply=apply, knowledge=knowledge, repo=dict(gh.repo))


ON = dict(SETTINGS)
OFF = dict(SETTINGS, allow_auto_merge=False)
GOOD = {"required_status_checks": {"contexts": ["check"]}}

print("ci_settings: read-only")
gh = GitHub(ON, GOOD)
bad, text = run(gh)
check((bad, text) == (0, "ci settings ok") and not gh.writes(), f"all three as the files say: ok, nothing written [{text}]")
gh = GitHub(OFF, None, labels=())
bad, text = run(gh)
check(bad == 4 and "DIFFER" in text and "main unprotected" in text and "no hold label" in text
      and "allow_auto_merge=False" in text and "HAZARD: main requires no check" in text and not gh.writes(),
      f"three off, and the no-check hazard: reported, nothing written [{text}]")
gh = GitHub(ON, None)
bad, text = run(gh)
check(text.startswith("ci settings HAZARD: main requires no check while automerge.yml is on main and allow_auto_merge is on")
      and not gh.writes(), f"auto-merge on while main is unprotected: its own HAZARD line, first (the home repo) [{text}]")
gh = GitHub(ON, {"required_status_checks": None})
bad, text = run(gh)
check("HAZARD" in text, f"  …and with protection that requires nothing [{text}]")
gh = GitHub(ON, {"required_status_checks": {"contexts": ["build"]}})
bad, text = run(gh)
check(bad == 1 and "main requires ['build']" in text, f"the wrong required context is off [{text}]")
gh = GitHub(ON, {"required_status_checks": {"checks": [{"context": "check", "app_id": 15368}]}})
check(run(gh) == (0, "ci settings ok"), "contexts read from `checks` too (GitHub's newer field)")
gh = GitHub(ON, GOOD, refuse={("GET", "/protection"): 403})
bad, text = run(gh)
check(bad == 1 and "protection unreadable (HTTP 403)" in text, f"a 403 is reported, not fatal [{text}]")
gh = GitHub(OFF)
check(run(gh, files={k: v for k, v in FULL.items() if k != common.AUTOMERGE_YML}) == (0, "")
      and not gh.calls, "no automerge.yml on main: nothing to say, no request")

print("ci_settings: --apply")
gh = GitHub(OFF, None, labels=())
bad, text = run(gh, apply=True)
order = [m for m, _ in gh.writes()]
check(bad == 0 and text.startswith("ci settings set:") and order == ["POST", "PUT", "PATCH"],
      f"label, then protection, then allow_auto_merge — each read back [{order}; {text}]")
check(gh.repo["allow_auto_merge"] is True and gh.prot and "hold" in gh.labels, "  and GitHub holds all three")
gh = GitHub(OFF, None, labels=())
bad, text = run(gh, apply=True, files={k: v for k, v in FULL.items() if k != common.CHECK_YML})
check(bad >= 1 and "no check.yml" in text and [m for m, _ in gh.writes()] == ["POST"],
      f"no check.yml: only the hold label, no protection, no allow_auto_merge [{text}]")
gh = GitHub(OFF, None, refuse={("PUT", "/protection"): 403})
bad, text = run(gh, apply=True)
check(bad == 3 and "protection (HTTP 403)" in text and "settings left off until protection holds" in text
      and "HAZARD" in text and ("PATCH", "/repos/o/r") not in gh.writes(), f"protection refused: allow_auto_merge stays off [{text}]")
gh = GitHub(ON, None, refuse={("PUT", "/protection"): 403})
bad, text = run(gh, apply=True)
check(gh.repo["allow_auto_merge"] is False and "allow_auto_merge turned off" in text
      and [m for m, _ in gh.writes()] == ["PUT", "PATCH"], f"  …and one already on is turned off, not left on [{text}]")
for label, over in (("unreadable", {"prot": None}), ("requiring no check", {"prot": json.dumps({"enforce_admins": False})}),
                    ("with empty contexts", {"prot": json.dumps(dict(PROT, required_status_checks={"strict": False, "contexts": []}))})):
    gh = GitHub(OFF, None)
    bad, text = run(gh, apply=True, files=files(**over))
    check(not gh.writes() and "protection and allow_auto_merge not applied" in text and gh.repo["allow_auto_merge"] is False,
          f"main-protection.json {label}: no PUT, no allow_auto_merge [{text}]")
gh = GitHub(ON, None)
bad, text = run(gh, apply=True, files=files(prot=None))
check(gh.repo["allow_auto_merge"] is False and [m for m, _ in gh.writes()] == ["PATCH"] and "HAZARD" in text,
      f"  …and with auto-merge already on and main unprotected: turned off [{text}]")

print("ci_settings: the required context must be a job in check.yml")
TIER0 = json.dumps(dict(PROT, required_status_checks={"strict": False, "contexts": ["tier0-offline"]}))
gh = GitHub(OFF, None)
bad, text = run(gh, apply=True, files=files(prot=TIER0))
check(not gh.writes() and "requires ['tier0-offline'], a name no job in check.yml has" in text,
      f"a context check.yml has no job for: refused, nothing written [{text}]")
NAMED = "name: ci\non: pull_request\njobs:\n  tier0:  # the offline lines\n    name: 'tier0-offline'\n    runs-on: ubuntu-latest\n    steps:\n      - name: not-a-job\n"
gh = GitHub(OFF, None)
bad, text = run(gh, apply=True, files=files(prot=TIER0, check=NAMED))
check(bad == 0 and [m for m, _ in gh.writes()] == ["PUT", "PATCH"], f"  a job's `name:` is a context [{text}]")
gh = GitHub(OFF, None)
run(gh, apply=True, files=files(prot=json.dumps(dict(PROT, required_status_checks={"contexts": ["tier0"]})), check=NAMED))
check(not gh.writes(), "  but not its key: GitHub reports a named job under its name only")
COMMENTED = "on: pull_request\njobs:\n  first:\n    runs-on: ubuntu-latest\n# a column-0 comment inside jobs:\n  later:\n    runs-on: ubuntu-latest\n"
gh = GitHub(OFF, None)
run(gh, apply=True, files=files(prot=json.dumps(dict(PROT, required_status_checks={"contexts": ["later"]})), check=COMMENTED))
check([m for m, _ in gh.writes()] == ["PUT", "PATCH"], "  a job after a column-0 comment is still a job")
gh = GitHub(OFF, None)
bad, text = run(gh, apply=True, files=files(prot=json.dumps(dict(PROT, required_status_checks={"contexts": ["not-a-job"]})), check=NAMED))
check(not gh.writes(), f"  a step's `name:` is not [{text}]")
gh = GitHub(OFF, None)
run(gh, apply=True, files=files(prot=json.dumps(dict(PROT, required_status_checks={"contexts": ["check (3.9)"]}))))
check([m for m, _ in gh.writes()] == ["PUT", "PATCH"], "  a matrix leg `check (3.9)` of job `check` is")
CL2 = json.dumps(dict(PROT, required_status_checks={"strict": False, "contexts": ["check", "ci/circleci: check-linux"]}))
CIRCLE = "version: 2.1\njobs:\n  suite:\n    machine: true\n  check-linux:\n    docker: []\nworkflows:\n  w:\n    jobs: []\n"
f = files(prot=CL2); f[common.CIRCLECI_CONFIG] = CIRCLE
gh = GitHub(OFF, None)
bad, text = run(gh, apply=True, files=f)
check(bad == 0 and [m for m, _ in gh.writes()] == ["PUT", "PATCH"],
      f"  `ci/circleci: <job>` for a job in .circleci/config.yml is a context (the CI split) [{text}]")
gh = GitHub(OFF, None)
bad, text = run(gh, apply=True, files=files(prot=CL2))
check(not gh.writes() and "a name no job in check.yml has" in text,
      f"  …and refused with no such CircleCI job: a required check nothing reports holds every PR [{text}]")
gh = GitHub({"allow_auto_merge": True}, None, labels=())
bad, text = run(gh, apply=True, knowledge=True)
check(bad == 1 and "knowledge repo" in text and "automerge.yml on main" in text and not gh.writes(),
      f"a knowledge repo with automerge: reported, nothing applied [{text}]")
gh = GitHub(OFF, None, labels=())
check(run(gh, apply=True, knowledge=True, files={common.CHECK_YML: "x"}) == (0, "") and not gh.writes(),
      "a knowledge repo with check.yml only: fine as it is (D2)")
gh = GitHub(OFF, None, files=FULL)
common.api = gh.api
read = common.contents_reader("o/r", "main", tok="t")
check(read(common.AUTOMERGE_YML) == "on: pull_request" and read(".github/none.yml") is None,
      "contents_reader: a file on GitHub's main, None when absent")

print("baseline_protection: every repo's main, CI or not")
def base(gh, **kw):
    common.api = gh.api
    return common.baseline_protection("o/r", "main", tok="t", **kw)
BASE_BODY = {"required_status_checks": None, "enforce_admins": False,
             "required_pull_request_reviews": {"required_approving_review_count": 0},
             "restrictions": None, "allow_force_pushes": False, "allow_deletions": False}
gh = GitHub(ON, None)
bad, text = base(gh)
check(bad == 1 and text == "main unprotected — repos --github --apply" and not gh.writes(),
      f"unprotected, no --apply: reported, nothing written [{text}]")
gh = GitHub(ON, None)
bad, text = base(gh, apply=True)
check((bad, text) == (0, "main protected (baseline: PR required, no force-push/deletion)")
      and gh.puts == [BASE_BODY] and [m for m, _ in gh.writes()] == ["PUT"],
      f"unprotected, --apply: the baseline PUT, read back [{text}]")
check(base(gh, apply=True) == (0, "") and len(gh.puts) == 1, "  …and a second run finds it protected: silent, no second PUT")
gh = GitHub(ON, {"required_status_checks": {"contexts": ["check"]}})
check(base(gh, apply=True) == (0, "") and not gh.writes(),
      "protection that exists (a required `check`): left untouched, nothing written, even with --apply")
gh = GitHub(ON, {"required_status_checks": None})
check(base(gh, apply=True) == (0, "") and not gh.writes(), "  …and protection that requires nothing is not the baseline's to loosen or tighten")
gh = GitHub(ON, None)
bad, text = base(gh, apply=True, knowledge=True)
check(bad == 0 and "knowledge repo, D2: not applied" in text and not gh.writes(),
      f"a knowledge repo: reported, never applied, not counted bad [{text}]")
gh = GitHub(ON, None)
bad, text = base(gh, apply=True, in_place=True)
check(bad == 0 and "writes main in place" in text and not gh.writes(),
      f"a repo that writes main in place: reported, never applied, not counted bad [{text}]")
gh = GitHub(ON, None)
bad, text = base(gh, apply=True, in_place=None)
check(bad == 1 and "in_place unknown: not applied" in text and not gh.writes(),
      f"in_place unknown (workflow.json unreadable): reported, never applied, counted bad [{text}]")
check(common.writes_main_in_place(lambda p: '{"in_place": ["memory/"]}' if p == ".claude/workflow.json" else None) is True
      and common.writes_main_in_place(lambda p: '{"checkpoint": true}') is False
      and common.writes_main_in_place(lambda p: None) is False
      and common.writes_main_in_place(lambda p: "not json") is None
      and common.writes_main_in_place(lambda p: "[1]") is None,
      "writes_main_in_place: true for in_place paths, false for none or no file, None for a file that does not parse")
for st, want in ((404, False), (502, None), (0, None), (403, None)):
    gh = GitHub(ON, None, refuse={("GET", "/contents/.claude/workflow.json"): st})
    common.api = gh.api
    got = common.writes_main_in_place(common.contents_reader("o/r", "main", tok="t"))
    check(got is want, f"  …through contents_reader, a read answering HTTP {st}: {want} [{got}]")
gh = GitHub(ON, None, files={".claude/workflow.json": '{"in_place": ["memory/"]}'})
common.api = gh.api
check(common.writes_main_in_place(common.contents_reader("o/r", "main", tok="t")) is True,
      "  …and an in_place workflow.json on GitHub's main reads True")
gh = GitHub(ON, None, refuse={("GET", "/protection"): 403})
bad, text = base(gh, apply=True)
check(bad == 1 and "HTTP 403" in text and not gh.writes(), f"a 403 on the read (Free private org repo): reported, not raised [{text}]")
gh = GitHub(ON, None, refuse={("PUT", "/protection"): 403})
bad, text = base(gh, apply=True)
check(bad == 1 and "NOT protected (HTTP 403" in text, f"a 403 on the PUT: reported as not protected [{text}]")
gh = GitHub(ON, None, refuse={("GET", "/protection"): 500})
bad, text = base(gh)
check(bad == 1 and "unreadable (HTTP 500)" in text and not gh.writes(), f"any other status: unreadable, not assumed unprotected [{text}]")
class Lying(GitHub):
    """A PUT that answers 200 and changes nothing: the read-back must catch it."""
    def api(self, method, path, body=None, tok=None, timeout=15):
        if method == "PUT":
            return 200, {}
        return GitHub.api(self, method, path, body, tok, timeout)
gh = Lying(ON, None)
bad, text = base(gh, apply=True)
check(bad == 1 and "NOT protected" in text and "still unprotected (HTTP 404)" in text, f"a PUT that did not take is caught by the read-back [{text}]")
gh = GitHub(ON, None, refuse={("GET", "/protection"): 403})
bad, text = base(gh, apply=True, knowledge=True)
check(bad == 0 and "protection unread (HTTP 403)" in text and "knowledge repo" in text and not gh.writes(),
      f"a knowledge repo whose protection read is refused (403): reported, not counted bad [{text}]")
gh = GitHub(ON, None, refuse={("GET", "/protection"): 502})
bad, text = base(gh, apply=True, in_place=True)
check(bad == 0 and "protection unread (HTTP 502)" in text and "writes main in place" in text and not gh.writes(),
      f"  …and an in_place repo whose read fails (502): the same [{text}]")
gh = GitHub(ON, {"required_status_checks": {"contexts": ["check"]}}, admin=False)
bad, text = base(gh, apply=True)
check(bad == 0 and "protected (its rules need an admin token" in text and not gh.writes(),
      f"a token without admin: a protected main reads 404, the branch says protected — no PUT, not bad [{text}]")
gh = GitHub(ON, None, admin=False)
bad, text = base(gh, apply=True)
check(bad == 1 and "NOT protected" in text, f"  …and a really unprotected main: the PUT a non-admin cannot make is reported [{text}]")
gh = GitHub(ON, None, branch=False)
bad, text = base(gh, apply=True)
check(bad == 1 and "not found on GitHub" in text and not gh.writes(), f"a branch GitHub does not have: said, no PUT [{text}]")
gh = GitHub(ON, None, ruleset=True)
bad, text = base(gh, apply=True)
check(bad == 0 and "protected by a ruleset" in text and not gh.writes(),
      f"a main a repository ruleset alone protects: protection reads 404, the branch says protected — no classic PUT on top [{text}]")
gh = GitHub(ON, {"required_status_checks": {"contexts": ["check"]}}, admin=False)
bad, text = base(gh, apply=True, knowledge=True)
check(bad == 0 and "protected (its rules need an admin token" in text and "unprotected" not in text and not gh.writes(),
      f"a knowledge repo whose protected main reads 404 to a non-admin: protected, not called unprotected [{text}]")
gh = GitHub(ON, None, branch=False)
bad, text = base(gh, apply=True, in_place=True)
check(bad == 0 and "not found on GitHub" in text and "writes main in place" in text and not gh.writes(),
      f"  …and an in_place repo whose main GitHub does not have: said so, not called unprotected [{text}]")
for conf, want in (('{"in_place": "memory/"}', None), ('{"in_place": ["/"]}', None), ('{"in_place": [""]}', None),
                   ('{"in_place": []}', False), ('{"a": 1}', False), ('{"in_place": ["memory/", 3]}', True)):
    got = common.writes_main_in_place(lambda p: conf)
    check(got is want, f"writes_main_in_place reads in_place as checkpoint does: {conf} -> {want} [{got}]")
# a scope's knowledge home (knowledge-home init): in_place memory/ and dreams/, both git-ignored on
# main, so nothing is committed there in place and its main gets the baseline like any other repo
KH_WF = '{"in_place": ["memory/", "dreams/"]}'
def wf_reader(ignore):
    return lambda p: KH_WF if p == ".claude/workflow.json" else ignore if p == ".gitignore" else None
for ignore, want, what in (("memory/\ndreams/\n", False, "every entry ignored (a knowledge home): False"),
                           ("memory/\n", True, "one entry tracked: True"),
                           ("/memory/\n/dreams/*\n", False, "anchored and glob forms: False"),
                           ("memory/\ndreams/\n!dreams/keep.md\n", True, "a negation rule: True, the tree unread"),
                           (None, True, "no .gitignore: True"),
                           ("x\n", True, "a pattern that matches one probe's name (`x`): True"),
                           ("?\n*.md\n", True, "patterns for some file names (`?`, `*.md`): True"),
                           ("*\n", False, "everything ignored: False")):
    got = common.writes_main_in_place(wf_reader(ignore))
    check(got is want, f"writes_main_in_place judges in_place against main's .gitignore — {what} [{got}]")
# a .gitignore with a negation rule is judged against main's tree (220labs' `!.env.example`, evolve-in-place-followups,
# 2026-11-29: every such home had read True, and --apply left its main unprotected)
def wf_tree(ignore, files):
    r = wf_reader(ignore)
    r.tree = lambda e: None if files is None else [f for f in files if f == e.strip("/") or f.startswith(e.strip("/") + "/")]
    return r
NEG = "memory/\ndreams/\n!.env.example\n"
for ignore, tracked, want, what in ((NEG, [".env.example", "README.md"], False, "a negation off the entries, nothing tracked under them: False"),
                                    (NEG, ["memory/x.md"], False, "a tracked file the ignore line still ignores: False"),
                                    ("memory/\ndreams/*\n!dreams/keep.md\n", ["dreams/keep.md"], True,
                                     "a tracked record a negation keeps un-ignored: True"),
                                    ("memory/\ndreams/*\n!dreams/keep.md\n", [], False, "the same rule, nothing tracked: False, as pr route"),
                                    (NEG, None, True, "a tree that does not read: True")):
    got = common.writes_main_in_place(wf_tree(ignore, tracked))
    check(got is want, f"writes_main_in_place, a negated .gitignore against the tree — {what} [{got}]")
def broken(e):
    raise OSError("no tree")
r = wf_reader(NEG); r.tree = broken
check(common.writes_main_in_place(r) is True, "  …a tree reader that raises: True, never a traceback")
gh = GitHub(ON, None, files={".claude/workflow.json": KH_WF, ".gitignore": NEG, ".env.example": "K=\n"})
common.api = gh.api
check(common.writes_main_in_place(common.contents_reader("o/r", "main", tok="t")) is False
      and sum("/git/trees/" in c[1] for c in gh.calls) == 1,
      "  …through contents_reader: GitHub's tree read once, the knowledge home's main reads False")
gh = GitHub(ON, None, files={".claude/workflow.json": KH_WF, ".gitignore": NEG})
gh.truncated = True
common.api = gh.api
check(common.writes_main_in_place(common.contents_reader("o/r", "main", tok="t")) is True,
      "  …a truncated tree listing: True, never applied on a guess")
gh = GitHub(ON, None, files={".claude/workflow.json": KH_WF, ".gitignore": "memory/\ndreams/\n"})
common.api = gh.api
check(common.writes_main_in_place(common.contents_reader("o/r", "main", tok="t")) is False,
      "  …through contents_reader: a knowledge home's ignored in_place reads False, so --apply protects its main")
gh = GitHub(ON, None, files={".claude/workflow.json": KH_WF}, refuse={("GET", "/contents/.gitignore"): 502})
common.api = gh.api
check(common.writes_main_in_place(common.contents_reader("o/r", "main", tok="t")) is None,
      "  …and a .gitignore that does not read (502): None, never applied")
# ci_settings first: a repo it protected reads back as protected, so the baseline leaves it be
gh = GitHub(OFF, None, labels=())
common.api = gh.api
cbad, _ = common.ci_settings("o/r", FULL.get, tok="t", apply=True, repo=dict(gh.repo))
bad, text = base(gh, apply=True)
check(cbad == 0 and (bad, text) == (0, "") and len(gh.puts) == 1 and gh.puts[0] != BASE_BODY,
      "after ci_settings --apply: main keeps the required `check`, the baseline adds nothing")
gh = GitHub(OFF, None, labels=())
common.api = gh.api
NOCHECK = {k: v for k, v in FULL.items() if k != common.CHECK_YML}
cbad, ctext = common.ci_settings("o/r", NOCHECK.get, tok="t", apply=True, repo=dict(gh.repo))
bad, text = base(gh, apply=True)
check(cbad >= 1 and "no check.yml" in ctext and bad == 0 and gh.puts == [BASE_BODY],
      f"ci_settings refused protection (no check.yml): the baseline still covers main [{text}]")

print("bin/repos --github")
loader = importlib.machinery.SourceFileLoader("repos_bin", str(B / "repos"))
spec = importlib.util.spec_from_loader("repos_bin", loader)
repos = importlib.util.module_from_spec(spec)
loader.exec_module(repos)
print("bin/repos: clone hosts inherited from scope berths")
from unittest.mock import patch
host_reg = {"repos": {"open": {}, "web": {"hosts": []}}, "scopes": {"open": {"repos": ["*"]}}}
with patch.object(common, "read_registry", return_value=(host_reg, False)), patch.object(common, "host_name", return_value="new-node"):
    check(repos.clones_here("open", {}), "a new host inherits an open scope with no berth list")
    check(not repos.clones_here("web", {"hosts": []}), "hosts: [] remains GitHub-only")
    host_reg["scopes"]["private"] = {"repos": ["open"], "confidential": True, "berths": ["laptop"]}
    check(not repos.clones_here("open", {}), "an open umbrella cannot hide a confidential scope")
    host_reg["scopes"]["private"]["berths"] = ["NEW-NODE"]
    check(repos.clones_here("open", {}), "inherited scope berths compare without case")
    host_reg["scopes"]["private"]["berths"] = ["laptop"]
    check(repos.clones_here("open", {"hosts": ["New-Node", "laptop"]}),
          "an explicit hosts list stands as written, wider than the scope's berths (main's rule)")
    check(not repos.clones_here("open", {"hosts": ["laptop"]}), "an explicit hosts list leaving the host out still narrows")
with patch.object(common, "read_registry", return_value=(None, True)):
    check(not repos.clones_here("open", {}), "an unread registry never widens the clone set")
gh = GitHub(dict(OFF, **common.MERGE_POLICY), None, labels=(), files=FULL)
common.api, common.token = gh.api, (lambda: "t")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    try:
        repos.github_settings({"r": {"github": "o/r"}, "k": {"github": "o/r", "knowledge": True}}, False)
        code = 0
    except SystemExit as e:
        code = e.code
lines = out.getvalue().splitlines()
check(code == 1 and len(lines) == 2 and "ok — rebase only, delete on merge · ci settings HAZARD" in lines[0] and "DIFFER" in lines[0]
      and "ci automerge.yml lacks lander-hold" in lines[0]
      and "knowledge repo" in lines[1] and "lacks lander-hold" not in lines[1] and not gh.writes(),
      f"one line per repo, policy then ci; exit 1; read-only {lines}")
check("main unprotected — repos --github --apply" in lines[0] and "main unprotected — knowledge repo" in lines[1],
      f"  …and the baseline's word on each: unprotected, the knowledge repo's not applicable {lines}")
gh = GitHub(dict(ON, **common.MERGE_POLICY), None, labels=(), files={})  # no CI at all: a repo with no workflows
common.api, common.token = gh.api, (lambda: "t")
def github(reg, apply):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            repos.github_settings(reg, apply)
            code = 0
        except SystemExit as e:
            code = e.code
    return code, out.getvalue().splitlines()
code, lines = github({"r": {"github": "o/r"}}, False)
check(code == 1 and "main unprotected — repos --github --apply" in lines[0] and not gh.writes(),
      f"a repo with no CI, main unprotected: reported, exit 1, nothing written {lines}")
code, lines = github({"r": {"github": "o/r"}}, True)
check(code == 0 and "main protected (baseline" in lines[0] and [m for m, _ in gh.writes()] == ["PUT"],
      f"  …--apply: the baseline set, exit 0 {lines}")
code, lines = github({"r": {"github": "o/r"}}, False)
check(code == 0 and "main protected" not in lines[0] and "unprotected" not in lines[0],
      f"  …and the next read finds it protected: quiet {lines}")
gh = GitHub(dict(ON, **common.MERGE_POLICY), None, labels=(), files={".claude/workflow.json": '{"in_place": ["memory/"]}'})
common.api = gh.api
code, lines = github({"r": {"github": "o/r"}}, True)
check(code == 0 and "writes main in place" in lines[0] and not gh.writes(),
      f"a repo whose workflow.json lists in_place, --apply: reported, nothing written, exit 0 {lines}")
gh = GitHub(dict(ON, **common.MERGE_POLICY), None, labels=(), refuse={("GET", "/contents/.claude/workflow.json"): 502})
common.api = gh.api
code, lines = github({"r": {"github": "o/r"}}, True)
check(code == 1 and "in_place unknown: not applied" in lines[0] and not gh.writes(),
      f"  …and one whose workflow.json read fails (HTTP 502), --apply: nothing written, exit 1 {lines}")
gh = GitHub(dict(ON, **common.MERGE_POLICY), None, labels=(), files={})
common.api = gh.api
code, lines = github({"r": {"github": "o/r", "workflow": {"checkpoint": True, "in_place": ["memory/"]}}}, True)
check(code == 0 and "writes main in place" in lines[0] and not gh.writes(),
      f"  …and one whose in_place is in the registry's workflow overlay (never on GitHub's main): the same {lines}")
gh = GitHub(dict(ON, **common.MERGE_POLICY), None, labels=(), files={})
common.api = gh.api
code, lines = github({"r": {"github": "o/r", "workflow": {"in_place": ["memory/"]}}}, False)
check(code == 1 and "writes main in place" not in lines[0] and "main unprotected — repos --github --apply" in lines[0],
      f"  …but an overlay without `checkpoint: true`, which sync.py never writes, exempts nothing {lines}")
gh = GitHub(dict(ON, **common.MERGE_POLICY), None, labels=(), files={".claude/workflow.json": '{"checkpoint": true}'})
common.api = gh.api
code, lines = github({"r": {"github": "o/r", "workflow": {"checkpoint": True, "in_place": ["memory/"]}}}, False)
check(code == 1 and "writes main in place" not in lines[0],
      f"  …nor one beside a workflow.json tracked on main, which sync.py leaves as it is {lines}")
gh = GitHub(dict(ON, **common.MERGE_POLICY), None, labels=(), files={})
common.api = gh.api
code, lines = github({"r": {"github": "o/r", "workflow": {"checkpoint": True, "in_place": "memory"}}}, True)
check(code == 1 and "repos.json's workflow overlay" in lines[0] and "workflow.json unreadable" not in lines[0]
      and not gh.writes(), f"  …and an applied overlay whose in_place does not read names repos.json, nothing written {lines}")
OV = {"r": {"github": "o/r", "workflow": {"checkpoint": True, "in_place": ["memory/"]}}}
gh = GitHub(dict(ON, **common.MERGE_POLICY), None, labels=(), files={},
            refuse={("GET", "/contents/.claude/no-workflow"): 502})
common.api = gh.api
code, lines = github(OV, True)
check(code == 1 and "repos.json's workflow overlay unreadable, in_place unknown: not applied" in lines[0]
      and not gh.writes(), f"  …an applied overlay whose next read fails (HTTP 502): in_place unknown, never applied {lines}")
check(sum(1 for m, p in gh.calls if p.split("?")[0].endswith("/contents/.claude/workflow.json")) == 1,
      f"  …workflow.json read once, its 404 the one the overlay rests on {gh.calls}")
gh = GitHub(dict(ON, **common.MERGE_POLICY), None, labels=(), files={".gitignore": "memory/\n"})
common.api = gh.api
code, lines = github(OV, True)
check(code == 0 and "main protected (baseline" in lines[0] and [m for m, _ in gh.writes()] == ["PUT"],
      f"  …an overlay whose entries main's .gitignore ignores: protected, as the tracked file's would be {lines}")
gh = GitHub(dict(ON, **common.MERGE_POLICY), None, labels=(), files={".claude/no-workflow": "\n"})
common.api = gh.api
code, lines = github(OV, True)
check(code == 0 and "main protected (baseline" in lines[0] and [m for m, _ in gh.writes()] == ["PUT"],
      f"  …an overlay beside a tracked .claude/no-workflow, which sync.py drops: protected {lines}")
gh = GitHub(dict(ON, **common.MERGE_POLICY), None, labels=(), files={})
common.api = gh.api
code, lines = github(OV, True)
check(code == 0 and "writes main in place (repos.json's workflow overlay in_place)" in lines[0] and not gh.writes(),
      f"  …and the exempt line names the overlay as its source {lines}")
gh = GitHub(dict(OFF, **common.MERGE_POLICY), None, labels=(), files=FULL)  # restore the case the next checks expect
common.api, common.token = gh.api, (lambda: "t")
with contextlib.redirect_stdout(io.StringIO()):
    try:
        repos.github_settings({"k": {"github": "o/r", "knowledge": True}}, True)
    except SystemExit:
        pass
check(not gh.writes(), "--apply on a knowledge repo writes nothing")
AM_TPL = (B.parent / "templates" / "code" / ".github" / "workflows" / "automerge.yml").read_text()
check(repos.reads_lander_hold is common.reads_lander_hold, "reads_lander_hold: repos loads common's one copy")
af_run = B.parent.parent / "wharf-runs" / "bin" / "autofinish-run"
if af_run.is_file():
    af_src = af_run.read_text()
    check('reads_lander_hold = getattr(common, "reads_lander_hold", None)' in af_src
          and "def reads_lander_hold" not in af_src
          and "re.compile" not in "\n".join(l for l in af_src.splitlines() if "AUTOMERGE_" in l),
          "autofinish-run loads common's reads_lander_hold (no second copy)")
for label, am_text, want_bad in (
    ("both reads present", AM_TPL, False),
    ("empty workflow", "", True),
    ("missing payload read", AM_TPL.replace(" || contains(github.event.pull_request.labels.*.name, 'lander-hold')", ""), True),
    ("missing live re-read", AM_TPL.replace("grep -qxE 'hold|lander-hold'", "grep -qx hold"), True),
):
    gh = GitHub(dict(ON, **common.MERGE_POLICY), GOOD, labels=("hold",), files=files(am=am_text))
    common.api, common.token = gh.api, (lambda: "t")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            repos.github_settings({"r": {"github": "o/r"}}, False)
            code = 0
        except SystemExit as e:
            code = e.code
    line = out.getvalue().strip()
    check((code == (1 if want_bad else 0)) and (("ci automerge.yml lacks lander-hold" in line) == want_bad),
          f"repos --github ({label}): exit {code} [{line}]")
old_git = repos.git
def local_ci_git(repo, *args):
    if args[0] == "rev-parse":
        return type("Result", (), {"returncode": 0})()
    path = args[1].split(":", 1)[1]
    return type("Result", (), {"returncode": 0, "stdout": "name: check" if path == common.CHECK_YML else ""})()
repos.git = local_ci_git
check(repos.ci_state(Path("unused"), {}) == "ci automerge.yml lacks lander-hold",
      "plain repos: an empty automerge.yml fails both reads")
# An older core has no reader (installed plugins, unpinned): the one check is said to be unmade, never a crash
real_reader, repos.reads_lander_hold = repos.reads_lander_hold, None
check(repos.ci_state(Path("unused"), {}) == "ci ok (lander-hold not checked — an older regatta core lacks it)",
      "plain repos, an older core: says the lander-hold check was not made")
def github_line(api):
    common.api, common.token = api, (lambda: "t")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            repos.github_settings({"r": {"github": "o/r"}}, False)
            code = 0
        except SystemExit as e:
            code = e.code
    return code, out.getvalue().strip()
gh = GitHub(dict(ON, **common.MERGE_POLICY), GOOD, labels=("hold",), files=files(am=AM_TPL))
code, line = github_line(gh.api)
check(code == 1 and "lander-hold not checked — an older regatta core lacks it" in line,
      f"repos --github, an older core: says so and is no pass [{line}]")
repos.reads_lander_hold = real_reader
# A read GitHub did not answer is never a repo with nothing to repair; an absent file is
for status, want in ((503, True), (403, True), (404, False)):
    gh = GitHub(dict(ON, **common.MERGE_POLICY), GOOD, labels=("hold",), files=files(am=""))
    def unread(method, path, *a, _gh=gh, _st=status, **k):
        if "/contents/" in path and "automerge.yml" in path:
            return _st, {"message": "fixture"}
        return _gh.api(method, path, *a, **k)
    code, line = github_line(unread)
    check((f"ci automerge.yml unread (HTTP {status})" in line) == want and (code == 1 or not want)
          and "lacks lander-hold" not in line, f"repos --github, automerge.yml answers {status}: exit {code} [{line}]")
gh = GitHub(dict(ON, **common.MERGE_POLICY), GOOD, labels=("hold",), files=files(am=""))
def latin(method, path, *a, **k):
    if "/contents/" in path and "automerge.yml" in path:
        return 200, {"encoding": "base64", "content": base64.b64encode(b"# caf\xe9\n").decode()}
    return gh.api(method, path, *a, **k)
code, line = github_line(latin)
check("ci automerge.yml unread (content did not decode)" in line and code == 1,
      f"repos --github, an automerge.yml that does not decode: says why [{line}]")
repos.git = old_git

print("bin/repos: the machine account (2026-10-07)")
M = repos.machine_account()
check(bool(M), f"repos.json names it [{M}]")
class Access:
    """GitHub's collaborator and invitation endpoints, for one repo o/x and the account M."""
    def __init__(self, perm="none", invited=False, me=None, invites=(), list_status=200, patch_status=204):
        self.perm, self.invited, self.me, self.invites = perm, invited, me, list(invites)
        self.list_status, self.patch_status = list_status, patch_status
        self.calls = []
    def api(self, method, path, body=None, tok=None, timeout=15):
        self.calls.append((method, path))
        if path.endswith(f"/collaborators/{M}/permission"):
            return 200, {"permission": self.perm}
        if path == "/repos/o/x/invitations":
            return 200, [{"invitee": {"login": M}}] if self.invited else []
        if method == "PUT" and path == f"/repos/o/x/collaborators/{M}":
            return 201, {"id": 1}
        if path == "/user":
            return 200, {"login": self.me}
        if path == "/user/repository_invitations":
            return (self.list_status, self.invites) if self.list_status == 200 else (self.list_status, {"message": "rate limited"})
        if method == "PATCH" and path.startswith("/user/repository_invitations/"):
            return self.patch_status, None
        return 404, None
def writes(acc):
    return [c for c in acc.calls if c[0] != "GET"]
common.api = Access(perm="write").api
check(repos.collaborator("o/x", "t", False) == (0, ""), "push already: silent")
common.api = Access(invited=True).api
r, note = repos.collaborator("o/x", "t", False)
check(r == 0 and "invited, not yet accepted" in note and "repos --accept" in note,
      f"invited: said, not a failure, names automatic repos --accept [{note}]")
acc = Access(); common.api = acc.api
r, note = repos.collaborator("o/x", "t", False)
check(r == 1 and "has no push" in note and not writes(acc), "neither: a failure, nothing written")
class Expired(Access):
    def api(self, method, path, body=None, tok=None, timeout=15):
        if path == "/repos/o/x/invitations":
            return 200, [{"invitee": {"login": M}, "expired": True}]
        return Access.api(self, method, path, body, tok, timeout)
acc = Expired(); common.api = acc.api
r, note = repos.collaborator("o/x", "t", True)
check(r == 0 and ("PUT", f"/repos/o/x/collaborators/{M}") in acc.calls, f"an expired invitation counts as none: --apply invites anew [{note}]")
acc = Access(); common.api = acc.api
r, note = repos.collaborator("o/x", "t", False, knowledge=True)
check(r == 1 and "invite by hand" in note, f"a knowledge repo's report says what --apply will say [{note}]")
acc = Access(); common.api = acc.api
r, note = repos.collaborator("o/x", "t", True)
check(r == 0 and ("PUT", f"/repos/o/x/collaborators/{M}") in acc.calls, f"--apply invites it [{note}]")
acc = Access(); common.api = acc.api
r, note = repos.collaborator("o/x", "t", True, knowledge=True)
check(r == 1 and "invite by hand" in note and not writes(acc), "--apply on a knowledge repo: reported, not invited (D2)")
def accept(acc, reg, tok="t"):
    common.api, common.token = acc.api, (lambda: tok)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        repos.accept_invitations(reg)
    return out.getvalue()
REG = {"x": {"github": "o/x"}, "y": {"github": "o/y"}}
INV = [{"id": 1, "repository": {"full_name": "o/x"}, "inviter": {"login": "o"}},
       {"id": 2, "repository": {"full_name": "o/y"}, "inviter": {"login": "someone"}},
       {"id": 3, "repository": {"full_name": "o/z"}, "inviter": {"login": "o"}}]
acc = Access(me="sam", invites=INV); out = accept(acc, REG)
check(not out and not writes(acc), "a token that is not the machine account: accepts nothing")
acc = Access(me=M, invites=INV); out = accept(acc, REG, tok=None)
check(not out and not acc.calls, "no token: no request at all")
acc = Access(me=M, invites=INV); out = accept(acc, REG)
check(writes(acc) == [("PATCH", "/user/repository_invitations/1")] and "x: " in out,
      f"the machine account: only a listed repo's invitation from its owner [{out.strip()}]")
acc = Access(me=M, list_status=403); out = accept(acc, REG)
check("unreadable (HTTP 403)" in out and not writes(acc),
      f"an error body is said, not iterated (it crashed --clone before) [{out.strip()}]")

print("bin/repos --accept: runs accept_invitations alone (invite-accept-auto)")
def run_accept_cli(acc, reg, tok="t"):
    common.api, common.token = acc.api, (lambda: tok)
    orig_load, orig_clone, orig_trust, orig_status, orig_argv = (
        repos.load, repos.clone, repos.trust_and_host, repos.status, sys.argv)
    touched = []
    repos.load = lambda: reg
    repos.clone = lambda *a, **k: touched.append("clone")
    repos.trust_and_host = lambda *a, **k: touched.append("trust")
    repos.status = lambda *a, **k: touched.append("status") or ""
    sys.argv = ["repos", "--accept"]
    out = io.StringIO()
    code = 0
    try:
        with contextlib.redirect_stdout(out):
            repos.main()
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
    finally:
        repos.load, repos.clone, repos.trust_and_host, repos.status, sys.argv = (
            orig_load, orig_clone, orig_trust, orig_status, orig_argv)
    return code, out.getvalue(), touched
INV_FULL = INV + [{"id": 4, "repository": {"full_name": "o/y"}, "inviter": {"login": "o"}, "expired": True}]
acc = Access(me=M, invites=INV_FULL)
code, out, touched = run_accept_cli(acc, REG)
check(code == 0 and writes(acc) == [("PATCH", "/user/repository_invitations/1")] and "x: " in out and not touched,
      f"--accept: accepts owner invite for listed repo alone, leaves other inviter/unlisted/expired, no clone/trust/status [{code} {out.strip()}]")
acc = Access(me=M.upper(), invites=[{"id": 9, "repository": {"full_name": "O/X"}, "inviter": {"login": "O"}}])
code, out, touched = run_accept_cli(acc, REG)
check(code == 0 and writes(acc) == [("PATCH", "/user/repository_invitations/9")] and "x: " in out and not touched,
      f"--accept: case-insensitive GitHub login and slug match [{code} {out.strip()}]")
acc = Access(me="sam", invites=INV_FULL)
code, out, touched = run_accept_cli(acc, REG)
check(code == 0 and not out and not writes(acc) and not touched,
      "--accept: non-machine token is quiet, writes nothing, exits 0")
acc = Access(me=M, invites=[])
code, out, touched = run_accept_cli(acc, REG)
check(code == 0 and not out and not writes(acc) and not touched,
      "--accept: nothing pending is quiet, exits 0")
acc = Access(me=M, list_status=403)
code, out, touched = run_accept_cli(acc, REG)
check(code == 1 and "unreadable (HTTP 403)" in out and not writes(acc) and not touched,
      f"--accept: unreadable invitations exits 1 [{code} {out.strip()}]")
acc = Access(me=M, invites=INV, patch_status=500)
code, out, touched = run_accept_cli(acc, REG)
check(code == 1 and "NOT accepted (HTTP 500)" in out and not touched,
      f"--accept: failed PATCH exits 1 [{code} {out.strip()}]")

print("merge_pr_waiting")
class PR:
    """merge answers in order (True merged, False 405, MOVED: the head moved since the caller read it); then
    the PR's state per poll; `runs`: the check-runs answer per read. Each PUT's body is kept in `puts`."""
    def __init__(self, merges, polls, runs=(), am_runs=None):
        self.merges, self.polls, self.runs, self.slept, self.n = list(merges), list(polls), list(runs), [], 0
        self.am_runs, self.am_gets = am_runs, 0
        self.puts, self.head_now = [], None
        self.repo, self.repo_gets = (200, {}), 0   # GET /repos/o/r: the merge settings ({} reads as rebase)
        self.graphql, self.gql_posts = (200, {}), 0   # POST /graphql: where REST leaves a field out
    def api(self, method, path, body=None, tok=None, timeout=15):
        if method == "GET" and path == "/repos/o/r":
            self.repo_gets += 1
            return self.repo
        if method == "GET" and "/actions/workflows/automerge.yml/runs" in path:
            self.am_gets += 1
            if self.am_runs is None:
                return 200, {"workflow_runs": []}
            return self.am_runs if isinstance(self.am_runs, tuple) else (200, {"workflow_runs": self.am_runs})
        if method == "POST" and path == "/graphql":
            self.gql_posts += 1
            self.gql_vars = (body or {}).get("variables")
            q = (body or {}).get("query") or ""
            data = ((self.graphql[1] or {}).get("data") or {}) if isinstance(self.graphql[1], dict) else {}
            repo = data.get("repository") if isinstance(data, dict) else None
            if isinstance(repo, dict) and any(f not in q for f in repo):   # a stub answers only the fields asked
                return 200, {"errors": [{"message": "the query never selected " + ", ".join(f for f in repo if f not in q)}]}
            return self.graphql
        if method == "PUT":
            self.n += 1
            self.puts.append(dict(body or {}))
            ok = self.merges.pop(0) if self.merges else False
            if ok == BUSY:
                # a 409 that is not the head's (a merge already under way): the PR's head is still the one named
                self.head_now = (body or {}).get("sha")
                return 409, {"message": "Base branch was modified. Review and try the merge again."}
            if ok == MOVED:
                self.head_now = "fedcba9876"
                # GitHub's answer: with `sha` and another head, 409 and nothing merged; without it, the new head merges
                return (409, {"message": "Head branch was modified. Review and try the merge again."}) \
                    if (body or {}).get("sha") else (200, {"message": "merged"})
            return (200, {"message": "merged"}) if ok else (405, {"message": "required check is expected"})
        if "/check-runs" in path:
            return 200, {"check_runs": self.runs.pop(0) if len(self.runs) > 1 else (self.runs[0] if self.runs else [])}
        cur = self.polls.pop(0) if len(self.polls) > 1 else self.polls[0]
        if cur == NOREAD:
            return 0, None   # a read that failed: a timeout, a 5xx
        return 200, (dict(cur, head={"sha": self.head_now}) if self.head_now else cur)
MOVED, BUSY, NOREAD = "moved", "busy", "noread"
def wait(p, **kw):
    common.api = p.api
    return common.merge_pr_waiting("o/r", 7, tok="t", sleep=p.slept.append, **kw)
ARMED, BARE, MERGED = {"state": "open", "auto_merge": {"merge_method": "rebase"}}, {"state": "open"}, \
    {"state": "closed", "merged_at": "2026-10-06T10:00:00Z", "auto_merge": None}
p = PR([True], [BARE])
check(wait(p) == (True, "merged") and not p.slept, "merged at once: no wait")
p = PR([False], [ARMED, ARMED, MERGED])
ok, msg = wait(p)
check(ok and "by automerge" in msg and "required check is expected" in msg and p.slept == [10, 10] and p.n == 1,
      f"armed, then merged two polls on: launched [{msg}]")
p = PR([False, True], [BARE])
check(wait(p) == (True, "merged") and p.slept == [5] and p.n == 2, "not armed: one retry 5 s on, which merges (sparks')")
p = PR([False, False], [BARE])
ok, msg = wait(p)
check(not ok and msg == "required check is expected" and p.slept == [5],
      "no automerge, refused twice: ends after the one retry, the first refusal's message")
p = PR([False, False], [BARE, BARE, BARE, ARMED, MERGED])
ok, _ = wait(p, automerge=True)
check(ok and p.slept == [5, 10, 10, 10], f"automerge: waits for the arming, then the merge [{p.slept}]")
p = PR([False, False], [BARE])
ok, _ = wait(p, automerge=True)
check(not ok and sum(p.slept) == common.AUTOMERGE_GRACE + 5, f"automerge that never arms: gives up after the grace [{sum(p.slept)} s]")
p = PR([False], [ARMED, ARMED, BARE])
ok, _ = wait(p, automerge=True)
check(not ok and p.slept == [10, 10, 5], f"armed, then disarmed (a hold): stops waiting [{p.slept}]")
p = PR([False], [ARMED])
ok, _ = wait(p)
check(not ok and sum(p.slept) == common.AUTOMERGE_WAIT, f"armed forever: stops at the wait [{sum(p.slept)} s]")

for label, state in (("a conflict (mergeable False)", {"mergeable": False}),
                     ("a conflict (mergeable_state dirty)", {"mergeable": None, "mergeable_state": "dirty"}),
                     ("a draft", {"draft": True}), ("a `hold`", {"labels": [{"name": "hold"}]})):
    p = PR([False], [dict(BARE, **state)])
    ok, _ = wait(p, automerge=True)
    check(not ok and p.slept == [] and p.n == 1, f"not armed and {label}: ends at once, no retry, no grace [{p.slept}]")

print("merge_pr_waiting: the required check first (an admin token is not refused)")
OK_RUN, PENDING, FAILED = [{"status": "completed", "conclusion": "success"}], [{"status": "in_progress", "conclusion": None}], \
    [{"status": "completed", "conclusion": "failure"}]
SKIPPED = [{"status": "completed", "conclusion": "skipped"}]
p = PR([True], [BARE], [OK_RUN])
check(wait(p, head="abc12345", contexts=["check"]) == (True, "merged") and not p.slept and p.n == 1, "the check passed: merged at once")
p = PR([True], [BARE], [PENDING, PENDING, OK_RUN])
ok, _ = wait(p, head="abc12345", contexts=["check"])
check(ok and p.slept == [10, 10] and p.n == 1, f"the check running: polled until it passes, then merged [{p.slept}]")
p = PR([True], [BARE], [FAILED])
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(not ok and "ended failure on abc12345" in msg and p.n == 0, f"the check failed: refused, nothing PUT [{msg}]")
p = PR([True], [ARMED], [PENDING])
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(not ok and "still running" in msg and "(armed)" in msg and p.n == 0 and sum(p.slept) == common.AUTOMERGE_WAIT,
      f"still running at the wait: refused, says automerge lands it [{msg}]")
p = PR([True], [ARMED, MERGED], [PENDING])
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(ok and "by automerge" in msg and p.n == 0, f"automerge merged it while the check was polled [{msg}]")
p = PR([True], [BARE], [SKIPPED + OK_RUN])
check(wait(p, head="abc12345", contexts=["check"])[0] and p.n == 1, "a draft's skipped run answers nothing; the run behind it does")
p = PR([True], [BARE], [SKIPPED])
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(not ok and "has not been reported" in msg and "still running" not in msg and p.n == 0,
      "only a skipped run: pending and unreported, never running or a pass")
p = PR([True], [BARE], [FAILED])
check(wait(p, head="abc12345", contexts=[]) == (True, "merged") and p.n == 1, "no required context: merged as before")
check(common.check_state("o/r", "abc12345", ["check"]) == ("failure", "the required check `check` ended failure on abc12345"),
      "check_state reads the newest non-skipped run")

print("merge_pr_waiting: pending wording matches automerge.yml's state (logbook #1588)")
p = PR([True], [ARMED], [PENDING], am_runs=[{"id": 1, "status": "completed", "conclusion": "failure"}])
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
check(not ok and "automerge (armed) lands it when the check passes" in msg and p.am_gets == 0,
      f"PR already armed: says armed without asking workflow runs [{msg}]")
p = PR([True], [BARE], [PENDING], am_runs=[
    {"id": 2, "head_sha": "abc12345", "status": "completed", "conclusion": "skipped", "created_at": "2026-12-19T10:01:00Z"},
    {"id": 1, "head_sha": "abc12345", "status": "queued", "conclusion": None, "created_at": "2026-12-19T10:00:00Z"},
])
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
check(not ok and "automerge.yml is queued and should arm or merge it when the check passes; if it does not, run `pr merge` again" in msg
      and "not armed" not in msg and p.am_gets == 1,
      f"automerge.yml queued (ignoring skipped run): says workflow is queued and should land it [{msg}]")
p = PR([True], [BARE], [PENDING], am_runs=[
    {"id": 1, "head_sha": "abc12345", "status": "completed", "conclusion": "failure", "created_at": "2026-12-19T10:00:00Z"},
    {"id": 2, "head_sha": "abc12345", "status": "in_progress", "conclusion": None, "created_at": "2026-12-19T10:01:00Z"},
])
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
check(not ok and "automerge.yml is in_progress and should arm or merge it when the check passes" in msg and "not armed" not in msg,
      f"automerge.yml in_progress newer than failure: says workflow is in_progress [{msg}]")
p = PR([True], [BARE], [PENDING], am_runs=[
    {"id": 1, "head_sha": "abc12345", "status": "completed", "conclusion": "failure", "created_at": "2026-12-19T10:00:00Z"},
])
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
check(not ok and "automerge is not armed (automerge.yml's run concluded failure)" in msg and "lands it when" not in msg
      and "ended " not in msg,
      f"automerge.yml failed: says not armed and how it concluded, never promises landing, no 'ended ' [{msg}]")
p = PR([True], [BARE, ARMED], [PENDING], am_runs=[
    {"id": 1, "head_sha": "abc12345", "status": "completed", "conclusion": "success", "created_at": "2026-12-19T10:00:00Z"},
])
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
check(not ok and "automerge (armed) lands it when the check passes" in msg and "not armed" not in msg,
      f"automerge.yml succeeded after the last PR read: the PR read again says armed [{msg}]")
p = PR([True], [BARE], [PENDING], am_runs=[
    {"id": 1, "head_sha": "abc12345", "status": "completed", "conclusion": "success", "created_at": "2026-12-19T10:00:00Z"},
])
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
check(not ok and "concluded success but auto-merge does not read as armed" in msg and "lands it when" not in msg,
      f"automerge.yml succeeded and the PR still reads unarmed: says so, never 'not armed' as a failure [{msg}]")
p = PR([True], [BARE, dict(BARE, merged_at="2026-12-19T10:02:00Z")], [PENDING], am_runs=[
    {"id": 1, "head_sha": "abc12345", "status": "completed", "conclusion": "success", "created_at": "2026-12-19T10:00:00Z"},
])
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
check(not ok and "reads merged since" in msg and "armed" not in msg,
      f"automerge.yml merged it after the last PR read: says merged since [{msg}]")
p = PR([True], [BARE, NOREAD], [PENDING], am_runs=[
    {"id": 1, "head_sha": "abc12345", "status": "completed", "conclusion": "success", "created_at": "2026-12-19T10:00:00Z"},
])
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
check(not ok and "auto-merge state unread" in msg and "armed" not in msg and "lands it when" not in msg,
      f"automerge.yml succeeded and the PR's second read failed: unread, never 'does not read as armed' [{msg}]")
for label, state in (("mergeable False", {"mergeable": False}), ("mergeable_state dirty", {"mergeable_state": "dirty"})):
    p = PR([True], [dict(BARE, **state)], [PENDING], am_runs=[{"id": 1, "head_sha": "abc12345", "status": "queued"}])
    ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
    check(not ok and "will not land it (the PR conflicts with its base)" in msg and "should arm" not in msg
          and p.am_gets == 0,
          f"a conflicting PR ({label}) with automerge.yml queued: says it will not land, never asks the runs [{msg}]")
p = PR([True], [BARE], [PENDING], am_runs=[
    {"id": 1, "head_sha": "abc12345", "status": "completed", "conclusion": "skipped", "created_at": "2026-12-19T10:00:00Z"},
])
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
check(not ok and "automerge is not armed (no automerge.yml run at this head)" in msg and "lands it when" not in msg,
      f"only skipped automerge.yml run: says no run at this head [{msg}]")
for label, pr_state, want in (
    ("draft", {"draft": True}, "PR is a draft"),
    ("hold", {"labels": [{"name": "hold"}]}, "PR carries `hold`"),
    ("lander-hold", {"labels": [{"name": "lander-hold"}]}, "PR carries `lander-hold`"),
):
    p = PR([True], [dict(BARE, **pr_state)], [PENDING], am_runs=[{"id": 1, "status": "queued"}])
    ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
    check(not ok and want in msg and "will not land it" in msg and p.am_gets == 0,
          f"{label} PR: says {want} and will not land, without asking workflow runs [{msg}]")
p = PR([True], [BARE], [PENDING], am_runs=(502, None))
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
check(not ok and "automerge.yml state unread" in msg and "lands it when" not in msg,
      f"workflow runs API failed: says state unread, never promises landing [{msg}]")
p = PR([True], [BARE], [PENDING], am_runs=[{"id": 1, "status": "queued"}])
ok, msg = wait(p, automerge=False, head="abc12345", contexts=["check"], wait=0)
check(not ok and "auto-merge is not armed" in msg and "lands it when" not in msg and p.am_gets == 0,
      f"no automerge.yml on base: says auto-merge is not armed, never queries runs or promises landing [{msg}]")
p = PR([True], [dict(BARE, head={"ref": "claude/h/mine"})], [PENDING], am_runs=[
    {"id": 2, "head_sha": "abc12345", "head_branch": "claude/h/other", "status": "queued", "created_at": "2026-12-19T10:02:00Z"},
    {"id": 3, "head_sha": "abc12345", "head_branch": "claude/h/mine", "pull_requests": [{"number": 99}], "status": "queued", "created_at": "2026-12-19T10:03:00Z"},
    {"id": 1, "head_sha": "abc12345", "head_branch": "claude/h/mine", "pull_requests": [{"number": 7}], "status": "completed", "conclusion": "failure", "created_at": "2026-12-19T10:00:00Z"},
])
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
check(not ok and "automerge.yml's run concluded failure" in msg,
      f"other branch/PR queued runs ignored: reports this PR's own run [{msg}]")
for label, runs in (
    ("queued run", [{"id": 1, "head_sha": "abc12345", "status": "queued", "created_at": "2026-12-19T10:00:00Z"}]),
    ("completed success run", [{"id": 1, "head_sha": "abc12345", "status": "completed", "conclusion": "success", "created_at": "2026-12-19T10:00:00Z"}]),
    ("no runs", []),
):
    p = PR([True], [NOREAD], [PENDING], am_runs=runs)
    ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"], wait=0)
    check(not ok and "auto-merge state unread" in msg and "not armed" not in msg
          and "arm or merge" not in msg and "lands it when" not in msg and p.am_gets == 0,
          f"unread PR with automerge.yml ({label}): says auto-merge state unread without querying runs [{msg}]")

print("merge_pr_waiting: the merge names the head the check judged (queue-no-eat R11, S9)")
p = PR([True], [BARE], [OK_RUN])
ok, _ = wait(p, head="abc12345", contexts=["check"])
check(ok and p.puts == [{"merge_method": "rebase", "sha": "abc12345"}], f"the PUT passes the checked head as sha [{p.puts}]")
p = PR([MOVED], [BARE], [OK_RUN])
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(not ok and msg.startswith(common.HEAD_MOVED) and "merge abc12345" in msg and "HTTP 409" in msg and "nothing merged" in msg,
      f"the head moved between the check and the merge: refused with the 409 line [{msg}]")
check(p.n == 1 and p.slept == [], f"  at once: no retry, no wait [{p.n} PUT, slept {p.slept}]")
p = PR([BUSY], [MERGED], [OK_RUN])
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(ok and "read back after HTTP 409" in msg and p.n == 1,
      f"a 409 while the PR merged at the checked head (automerge's own merge): merged, never HEAD_MOVED [{msg}]")
p = PR([BUSY, True], [BARE], [OK_RUN])
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(ok and p.n == 2 and p.slept == [5] and all(b.get("sha") == "abc12345" for b in p.puts),
      f"a 409 whose head is unmoved: an ordinary refusal, read back and retried once at the same head [{msg} {p.puts}]")
p = PR([MOVED], [ARMED, MERGED], [OK_RUN])
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"])
check(not ok and msg.startswith(common.HEAD_MOVED) and p.n == 1 and p.slept == [],
      "  an armed automerge that would land the newer head is not counted as this landing's merge")
p = PR([False, MOVED], [BARE])
ok, msg = wait(p, head="abc12345")
check(not ok and msg.startswith(common.HEAD_MOVED) and p.n == 2 and p.slept == [5]
      and all(b.get("sha") == "abc12345" for b in p.puts),
      f"  the one retry names the head too, and its 409 stops the wait [{p.puts}]")
p = PR([MOVED], [BARE])
check(wait(p) == (True, "merged") and p.puts == [{"merge_method": "rebase"}],
      "no head given (the old call): no sha, and GitHub merges whatever head it has — why bin/pr passes one")
common.api = PR([MOVED], [BARE]).api
ok, msg = common.merge_pr("o/r", 7, tok="t", sha="abc1234567")
check(not ok and msg.startswith(common.HEAD_MOVED + ": GitHub refused to merge abc12345, the head is now fedcba98 (HTTP 409: Head branch was modified"),
      f"merge_pr's own 409 line [{msg}]")
print("merge_pr: the method is the repo's own (pr-merge-commit, 2026-11-27): rebase, else merge commits, never squash")
def settings(rebase, merge, squash):
    return 200, {"allow_rebase_merge": rebase, "allow_merge_commit": merge, "allow_squash_merge": squash}
p = PR([True], [BARE], [OK_RUN]); p.repo = settings(True, False, False)
ok, _ = wait(p, head="abc12345", contexts=["check"])
check(ok and p.puts == [{"merge_method": "rebase", "sha": "abc12345"}] and p.repo_gets == 1,
      f"rebase allowed: the call is unchanged [{p.puts}]")
p = PR([True], [BARE], [OK_RUN]); p.repo = settings(True, True, True)
ok, _ = wait(p, head="abc12345", contexts=["check"])
check(ok and p.puts[0]["merge_method"] == "rebase", "  every method allowed: still rebase")
p = PR([True], [BARE], [OK_RUN]); p.repo = settings(False, True, False)
ok, _ = wait(p, head="abc12345", contexts=["check"])
check(ok and p.puts == [{"merge_method": "merge", "sha": "abc12345"}],
      f"rebase off, merge commits on: a merge commit, the checked head named [{p.puts}]")
p = PR([True], [BARE], [OK_RUN]); p.repo = settings(False, True, True)
ok, _ = wait(p, head="abc12345", contexts=["check"])
check(ok and p.puts[0]["merge_method"] == "merge", "  squash allowed too: still a merge commit, never squash")
p = PR([False, True], [BARE]); p.repo = settings(False, True, False)
ok, _ = wait(p)
check(ok and [b["merge_method"] for b in p.puts] == ["merge", "merge"] and p.repo_gets == 1,
      f"  the one retry merges the same way, the settings read once [{p.puts}, {p.repo_gets} reads]")
p = PR([True], [BARE], [PENDING]); p.repo = settings(False, False, True)
ok, msg = wait(p, automerge=True, head="abc12345", contexts=["check"])
check(not ok and p.n == 0 and p.slept == [] and "o/r allows squash only" in msg
      and "never squashes" in msg and "settings left as they are" in msg,
      f"rebase and merge commits off, not armed: refused at once, naming what the repo allows, nothing PUT [{msg}]")
p = PR([True], [BARE], [OK_RUN]); p.repo = settings(False, False, True)
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(not ok and p.n == 0 and p.slept == [] and "squash only" in msg, f"  the check passed, not armed: the same refusal [{msg}]")
p = PR([True], [ARMED, ARMED, MERGED], [PENDING]); p.repo = settings(False, False, True)
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(ok and p.n == 0 and p.slept == [10, 10] and "by automerge" in msg,
      f"  the owner's auto-merge armed while the check runs: waited for, merged, nothing PUT [{msg}]")
p = PR([True], [ARMED], [PENDING]); p.repo = settings(False, False, True)
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(not ok and p.n == 0 and "still running" in msg and "(armed)" in msg and sum(p.slept) == common.AUTOMERGE_WAIT,
      f"  armed past the wait: the still-running line, armed, which is true here [{msg}]")
p = PR([True], [ARMED, MERGED]); p.repo = settings(False, False, True)
ok, msg = wait(p)
check(ok and p.n == 0 and p.slept == [10] and msg.startswith("merged by its auto-merge") and "squash only" in msg,
      f"  no check to wait on, armed: polled until its auto-merge lands it [{msg}]")
p = PR([True], [ARMED]); p.repo = settings(False, False, True)
ok, msg = wait(p)
check(not ok and p.n == 0 and sum(p.slept) == common.AUTOMERGE_WAIT and "squash only" in msg,
      f"  armed forever: refused at the wait, nothing PUT [{msg}]")
n = common.AUTOMERGE_WAIT // 10
p = PR([True], [ARMED] * n + [ARMED, MERGED], [PENDING] * n + [OK_RUN]); p.repo = settings(False, False, True)
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(ok and p.n == 0 and msg.startswith("merged by its auto-merge") and sum(p.slept) == common.AUTOMERGE_WAIT + 10,
      f"  the check passes on the wait's last poll, armed: the refused road's own budget waits for the merge [{msg}]")
p = PR([True], [ARMED, NOREAD, ARMED, MERGED], [PENDING]); p.repo = settings(False, False, True)
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(ok and p.n == 0 and "by automerge" in msg, f"  a failed read while the check runs is no 'not armed': polled again [{msg}]")
p = PR([True], [NOREAD], [PENDING]); p.repo = settings(False, False, True)
ok, msg = wait(p, head="abc12345", contexts=["check"])
check(not ok and p.n == 0 and "squash only" in msg and "still running" not in msg,
      f"  every read failed while the check ran: the refusal, never a line promising automerge [{msg}]")
p = PR([True], [NOREAD, ARMED, MERGED]); p.repo = settings(False, False, True)
ok, msg = wait(p)
check(ok and p.n == 0 and msg.startswith("merged by its auto-merge"), f"  a failed read with no check: polled again [{msg}]")
p = PR([True], [BARE]); p.repo = settings(False, False, False)
ok, msg = wait(p)
check(not ok and p.n == 0 and "o/r allows no merge method" in msg, f"  none allowed: says so [{msg}]")
p = PR([True], [BARE]); p.repo = (200, {"allow_rebase_merge": False})
ok, msg = wait(p)
check(not ok and p.n == 0 and "o/r has rebase off, merge commits and squash unreadable" in msg and "allows no" not in msg,
      f"  rebase known off, the rest unreadable: refused, never a blind merge [{msg}]")
for label, answer in (("a 404", (404, {"message": "Not Found"})), ("no answer", (0, None)),
                      ("a token the fields are hidden from", (200, {"name": "r"}))):
    p = PR([True], [BARE]); p.repo = answer
    ok, _ = wait(p)
    check(ok and p.puts == [{"merge_method": "rebase"}], f"  settings unreadable ({label}): rebase, the old call [{p.puts}]")
def gql(rebase, merge, squash):
    return 200, {"data": {"repository": {"rebaseMergeAllowed": rebase, "mergeCommitAllowed": merge, "squashMergeAllowed": squash}}}
p = PR([True], [BARE], [OK_RUN]); p.repo = settings(True, False, False)
ok, _ = wait(p, head="abc12345", contexts=["check"])
check(ok and p.gql_posts == 0, "REST answers every field: no GraphQL call")
p = PR([True], [BARE]); p.repo = (200, {"name": "r"}); p.graphql = gql(False, True, False)
ok, _ = wait(p)
check(ok and p.puts == [{"merge_method": "merge"}] and p.gql_posts == 1 and p.gql_vars == {"o": "o", "n": "r"},
      f"REST hides the fields (a push-only token): GraphQL's say merge commits only, so a merge commit [{p.puts}]")
p = PR([True], [BARE]); p.repo = (200, {"allow_rebase_merge": False}); p.graphql = gql(True, True, False)
ok, _ = wait(p)
check(ok and p.puts == [{"merge_method": "merge"}], f"  a field REST gives wins over GraphQL's; the rest fill in [{p.puts}]")
p = PR([True], [BARE]); p.repo = (200, {"name": "r"}); p.graphql = gql(False, False, True)
ok, msg = wait(p)
check(not ok and p.n == 0 and "o/r allows squash only" in msg, f"  GraphQL's squash only: refused, never squashed [{msg}]")
for label, answer in (("an error", (200, {"errors": [{"message": "x"}]})), ("no answer", (0, None)),
                      ("a null repository", (200, {"data": {"repository": None}}))):
    p = PR([True], [BARE]); p.repo = (200, {"name": "r"}); p.graphql = answer
    ok, _ = wait(p)
    check(ok and p.puts == [{"merge_method": "rebase"}], f"  GraphQL unreadable too ({label}): rebase, the old call [{p.puts}]")
p = PR([True], [MERGED]); p.repo = settings(False, False, True)
ok, msg = wait(p)
check(ok and p.n == 0 and msg.startswith("merged (read back); o/r allows squash only"),
      f"a repo allowing neither, the PR merged meanwhile by its owner: read back as merged, nothing PUT [{msg}]")
p = PR([True], [BARE]); p.repo = settings(False, True, False); common.api = p.api
check(common.merge_pr("o/r", 7, tok="t")[0] and p.puts == [{"merge_method": "merge"}] and p.repo_gets == 1,
      f"merge_pr alone reads the settings too [{p.puts}]")
p = PR([True], [BARE]); p.repo = settings(False, True, False); common.api = p.api
check(common.merge_pr("o/r", 7, tok="t", method="rebase")[0] and p.puts == [{"merge_method": "rebase"}] and p.repo_gets == 0,
      "  and a method given is sent as it is, nothing read")
p = PR([True], [BARE]); p.repo = settings(False, False, True); common.api = p.api
ok, msg = common.merge_pr("o/r", 7, tok="t")
check(not ok and p.n == 0 and "squash only" in msg, f"  a repo allowing neither: refused, nothing PUT [{msg}]")
class Statuses:
    """No check runs; the combined status lists `statuses`; every path asked is kept."""
    def __init__(self, statuses): self.statuses, self.paths = statuses, []
    def api(self, method, path, body=None, tok=None, timeout=15):
        self.paths.append(path)
        if "/check-runs" in path:
            return 200, {"check_runs": []}
        if path.endswith("/status?per_page=100") or "/status?" in path:
            return 200, {"statuses": self.statuses}
        return 404, None
CL = "ci/circleci: check-linux"
s = Statuses([{"context": CL, "state": "success"}]); common.api = s.api
check(common.check_state("o/r", "abc12345", [CL]) == ("success", ""),
      "a commit status (CircleCI's) passes a required context that has no check run")
check(any("check_name=ci%2Fcircleci%3A%20check-linux" in p for p in s.paths) and not any(" " in p for p in s.paths),
      f"the context is URL-encoded: its space made the request invalid, read as pending forever [{s.paths[0]}]")
s = Statuses([{"context": CL, "state": "failure"}]); common.api = s.api
check(common.check_state("o/r", "abc12345", [CL])[0] == "failure", "…a failed status refuses")
s = Statuses([{"context": CL, "state": "pending"}, {"context": "other", "state": "success"}]); common.api = s.api
check(common.check_state("o/r", "abc12345", [CL])[0] == "pending", "…a pending one waits; another context's success answers nothing")
s = Statuses([]); common.api = s.api
check(common.check_state("o/r", "abc12345", [CL])[0] == "pending", "…and nothing reported yet is pending")
class Prot:
    def __init__(self, st, body): self.st, self.body = st, body
    def api(self, method, path, body=None, tok=None, timeout=15): return self.st, self.body
common.api = Prot(200, {"contexts": ["check", 3]}).api
check(common.required_contexts("o/r", "main") == ["check"], "required_contexts: the protection's string contexts")
common.api = Prot(404, {"message": "Branch not protected"}).api
check(common.required_contexts("o/r", "main") == [], "…none when the branch is not protected")

print("open_pr / ready_pr")
class Pulls:
    def __init__(self, draft_status, delete_status=200):
        self.draft_status, self.calls, self.bodies, self.edits = draft_status, [], [], []
        self.delete_status = delete_status
    def api(self, method, path, body=None, tok=None, timeout=15):
        self.calls.append((method, path))
        if path.endswith("/pulls") and method == "POST":
            self.bodies.append(body)
            if body["draft"] and self.draft_status != 201:
                return self.draft_status, {"message": "Draft pull requests are not supported"}
            return 201, {"number": 5, "draft": body["draft"], "body": body["body"], "base": {"repo": {"full_name": "o/r"}}}
        if path == "/repos/o/r/labels" and method == "POST":
            return 422, {"message": "Validation Failed", "errors": [{"code": "already_exists"}]}
        if path.endswith("/labels") and method == "POST":
            return 200, [{"name": "hold"}]
        if method == "DELETE" and path == "/repos/o/r/issues/5/labels/hold":
            return self.delete_status, None
        if method == "PATCH":
            self.edits.append(body)
            return 200, {"number": 5, "body": body["body"]}
        return 200, {"data": {"markPullRequestReadyForReview": {"pullRequest": {"isDraft": False}}}}
g = Pulls(422); common.api = g.api
pr = common.open_pr("o/r", "claude/x", "main", "WIP: x", "body", tok="t")
writes = [(m, p) for m, p in g.calls if m != "GET"]
check(pr and pr.get("_held") and ("POST", "/repos/o/r/issues/5/labels") in g.calls
      and common.HOLD_NOTE in g.bodies[-1]["body"], "draft refused (422): opened ready, labelled hold, said so in the body")
check(writes.index(("POST", "/repos/o/r/labels")) < len(writes) - 2 and writes[-2] == ("POST", "/repos/o/r/pulls"),
      "  the label made first (an existing one's 422 ignored), then the PR, then the label on it")
check(common.ready_pr(pr, tok="t") and ("DELETE", "/repos/o/r/issues/5/labels/hold") in g.calls,
      "ready_pr takes open_pr's hold off")
check(len(g.edits) == 1 and common.HOLD_NOTE not in g.edits[0]["body"] and g.edits[0]["body"] == "body"
      and common.HOLD_NOTE not in pr["body"] and not pr["_held"], "  and strips HOLD_NOTE: the mark is spent")
n = len(g.calls)
check(common.ready_pr(pr, tok="t") and not any(m == "DELETE" for m, _ in g.calls[n:]),
      "  a second ready (the owner labelled it `hold` since) takes nothing off")
for status in (200, 404, 403):
    g = Pulls(201, delete_status=status); common.api = g.api
    pr = {"number": 5, "draft": False, "body": "body\n\n" + common.CI_HOLD_NOTE,
          "base": {"repo": {"full_name": "o/r"}}}
    check(common.ready_pr(pr, tok="t") and ("DELETE", "/repos/o/r/issues/5/labels/hold") in g.calls,
          f"ready_pr releases build CI's hold on an already-ready PR (DELETE {status})")
    check((common.CI_HOLD_NOTE in pr["body"]) == (status == 403),
          "  the ownership note is spent on success/absent label, retained on refusal")
    n = len(g.calls)
    common.ready_pr(pr, tok="t")
    check(any(m == "DELETE" for m, _ in g.calls[n:]) == (status == 403),
          "  the next ready retries a refused release, but leaves a later manual hold alone")
g = Pulls(201); common.api = g.api
pr = common.open_pr("o/r", "claude/x", "main", "WIP: x", "body", tok="t")
check(pr["draft"] and not pr.get("_held") and not any("labels" in p for _, p in g.calls), "a draft: no label")
pr = {"number": 9, "draft": False, "body": "the owner's hold, not ours", "base": {"repo": {"full_name": "o/r"}}}
check(common.ready_pr(pr, tok="t") and common.ready_pr(pr, tok="t") and not any(m in ("DELETE", "PATCH") for m, _ in g.calls),
      "a hold open_pr did not add stays, across two readies")
sys.exit(1 if fails else 0)
EOF

# ---- repos --hooks: hook_branch's PR is a draft ---------------------------------------------------
echo "repos --hooks"
git init -q --bare "$T/origin.git"
git init -q -b main "$T/r"
mkdir -p "$T/r/scripts/git-hooks" "$T/bin"
printf '#!/bin/sh\nexit 0\n' > "$T/r/scripts/git-hooks/pre-push"; chmod +x "$T/r/scripts/git-hooks/pre-push"
git -C "$T/r" add -A && git -C "$T/r" -c user.name=t -c user.email=t@t commit -q -m init
git -C "$T/r" remote add origin "$T/origin.git"
git -C "$T/r" push -q origin main
printf '#!/bin/sh\necho "$@" >> "%s/gh.args"\necho https://github.com/o/r/pull/3\n' "$T" > "$T/bin/gh"; chmod +x "$T/bin/gh"
out=$(cd "$T" && PATH="$T/bin:$PATH" GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t \
  python3 -c "
import importlib.machinery, importlib.util, sys
from pathlib import Path
l = importlib.machinery.SourceFileLoader('r', '$B/repos'); s = importlib.util.spec_from_loader('r', l)
m = importlib.util.module_from_spec(s); l.exec_module(m)
repo = Path('$T/r')
print(m.hook_branch(repo, repo / 'scripts/git-hooks/pre-push', m.TEMPLATES / 'pre-push'))")
if grep -q -- "pr create --draft" "$T/gh.args" 2>/dev/null; then echo "  ok   the PR is opened as a draft [$out]"
else echo "  FAIL hook_branch did not open a draft: [$(cat "$T/gh.args" 2>/dev/null)] [$out]"; fails=$((fails+1)); fi

# ---- github-repo: an adopted origin is read back before anything is registered (review, 2026-10-14) ----
echo "github-repo: the adopted path"
mkdir -p "$T/home/projects"
git init -q -b main "$T/home/projects/adopt"
git -C "$T/home/projects/adopt" -c user.name=t -c user.email=t@t commit -q --allow-empty -m init
git -C "$T/home/projects/adopt" remote add origin https://github.com/o/adopt.git
HOME="$T/home" python3 - "$B" "$T/home/projects/adopt" <<'EOF' || fails=$((fails+1))
import importlib.machinery, importlib.util, io, contextlib, subprocess, sys
B, repo = sys.argv[1], sys.argv[2]
l = importlib.machinery.SourceFileLoader("gr", f"{B}/github-repo"); s = importlib.util.spec_from_loader("gr", l)
gr = importlib.util.module_from_spec(s); l.exec_module(gr)
from pathlib import Path
gr.PROJECTS = Path(repo).resolve().parent   # mktemp's /var is /private/var once resolved
fails = 0
def check(ok, label):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {label}"); fails += not ok
def run(repo_status, main_there, invite_status=201):
    calls, registered = [], []
    def api(method, path, body=None, tok=None, timeout=15):
        calls.append((method, path))
        if path == "/user": return 200, {"login": "o"}
        if path == "/repos/o/adopt": return repo_status, ({"owner": {"login": "o"}} if repo_status == 200 else {})
        if method == "PUT": return invite_status, None
        return 404, None
    real = gr.git
    gr.git = lambda r, *a, env=None: (subprocess.CompletedProcess(a, 0, "abc\trefs/heads/main\n" if main_there else "", "")
                                      if a[:1] == ("ls-remote",) else real(r, *a, env=env))
    gr.common.api, gr.common.token, gr.machine = api, (lambda: "t"), "m"
    gr.register = lambda *a, **k: registered.append(a)
    sys.argv = ["github-repo", repo]
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            gr.main(); code = 0
        except SystemExit as e:
            code = e.code
    gr.git = real
    return str(code), registered, calls
code, reg, _ = run(404, True)
check("does not read back" in code and not reg, f"an origin GitHub does not know: refused, not registered [{code}]")
code, reg, calls = run(200, False)
check("has no main" in code and not reg and not [c for c in calls if c[0] == "PUT"], f"no main on GitHub: refused before inviting [{code}]")
code, reg, _ = run(200, True, invite_status=403)
check("not registered" in code and not reg, f"an invitation that fails: not registered [{code}]")
code, reg, _ = run(200, True)
check(reg and reg[0][1] == "o/adopt", "read back, with main, invited: registered")
inv_out = io.StringIO()
with contextlib.redirect_stdout(inv_out):
    gr.common.api, gr.machine = (lambda m, p, b=None, tok=None, timeout=15: (201, None)), "m"
    gr.invite("o/adopt", "t")
inv_text = inv_out.getvalue()
check("accepted automatically" in inv_text and "sync.py" in inv_text and "node-up" in inv_text and "repos --accept" in inv_text,
      f"invite() says acceptance is automatic with its roads [{inv_text.strip()}]")
doc = gr.__doc__ or ""
check("accepted automatically" in doc and "sync.py" in doc and "node-up" in doc and "repos --accept" in doc,
      "github-repo header says acceptance is automatic with its roads")
sys.exit(1 if fails else 0)
EOF

# ---- github-repo --owner: an org repo is created in the org, laptop-only, machine not invited (2026-10-18) ----
echo "github-repo: --owner ORG"
git init -q -b main "$T/home/projects/orgrepo"
git -C "$T/home/projects/orgrepo" -c user.name=t -c user.email=t@t commit -q --allow-empty -m init
HOME="$T/home" python3 - "$B" "$T/home/projects/orgrepo" <<'EOF' || fails=$((fails+1))
import importlib.machinery, importlib.util, io, contextlib, sys
B, repo = sys.argv[1], sys.argv[2]
l = importlib.machinery.SourceFileLoader("gr", f"{B}/github-repo"); s = importlib.util.spec_from_loader("gr", l)
gr = importlib.util.module_from_spec(s); l.exec_module(gr)
from pathlib import Path
gr.PROJECTS = Path(repo).resolve().parent
calls = []
def api(method, path, body=None, tok=None, timeout=15):
    calls.append((method, path))
    return (200, {"login": "o"}) if path == "/user" else (404, None)
gr.common.api, gr.common.token, gr.machine = api, (lambda: "t"), "m"
import os
for k in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED"):
    os.environ.pop(k, None)   # the owner's org road is an attended one (D1-B): a dispatched suite run carries both
sys.argv = ["github-repo", repo, "--owner", "Org", "--dry-run"]
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    try:
        gr.main(); code = 0
    except SystemExit as e:
        code = e.code
said = out.getvalue()
ok = (code == 0 and "create private Org/orgrepo" in said and "invite" not in said
      and f"hosts: {gr.common.LAPTOP})" in said and ("GET", "/repos/Org/orgrepo") in calls)
print(f"  {'ok  ' if ok else 'FAIL'} dry run names the org, laptop-only, no invitation [{code}] {said.strip()}")
fails = 0 if ok else 1
ok = "protect main (baseline: PR required, no force-push/deletion) if the org's plan allows it" in said
print(f"  {'ok  ' if ok else 'FAIL'} …and promises the baseline only as the org's plan allows [{said.strip()}]")
fails += not ok
import subprocess
Path(repo, ".claude").mkdir()
Path(repo, ".claude", "workflow.json").write_text('{"in_place": ["memory/"]}')
subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "wf"], check=True)
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    try:
        gr.main()
    except SystemExit:
        pass
said = out.getvalue()
ok = ("leave main unprotected (its workflow.json lists in_place)," in said and "protect main (baseline" not in said
      and "unprotected (its workflow.json lists in_place) if the org" not in said)
print(f"  {'ok  ' if ok else 'FAIL'} …and a main whose workflow.json lists in_place: the dry run says it stays unprotected, no org note on it [{said.strip()}]")
fails += not ok
Path(repo, ".claude", "workflow.json").unlink()
Path(repo, ".gitignore").write_bytes(b"caf\xe9/\n")
Path(repo, ".claude", "workflow.json").write_text('{"in_place": ["memory/"]}')
subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "latin1"], check=True)
read = gr.main_reader(repo)
got = (read(".gitignore"), read.status, gr.common.writes_main_in_place(gr.main_reader(repo)), read("nothing/here"), read.status)
ok = got == (None, 500, None, None, 404)
print(f"  {'ok  ' if ok else 'FAIL'} main_reader: a .gitignore that is not UTF-8 reads None with status 500, so in_place is unknown, never a traceback [{got}]")
fails += not ok
# a negated .gitignore, judged against main's tree by main_reader's `tree` (evolve-in-place-followups, 2026-11-29)
Path(repo, ".gitignore").write_text("memory/\ndreams/*\n!dreams/keep.md\n")
Path(repo, ".claude", "workflow.json").write_text('{"in_place": ["memory/", "dreams/"]}')
subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "negated"], check=True)
before = gr.common.writes_main_in_place(gr.main_reader(repo))
Path(repo, "dreams").mkdir()
Path(repo, "dreams", "keep.md").write_text("kept\n")
subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "kept"], check=True)
got = (before, gr.main_reader(repo).tree("dreams/"), gr.common.writes_main_in_place(gr.main_reader(repo)))
ok = got == (False, ["dreams/keep.md"], True)
print(f"  {'ok  ' if ok else 'FAIL'} main_reader's tree: a negated .gitignore with nothing tracked reads False, a tracked un-ignored record True [{got}]")
fails += not ok
for bad, text, want in ((1, "main protection refused (HTTP 403: Upgrade)", False), (1, "main not found on GitHub (HTTP 404)", False),
                        (1, "main unprotected — repos --github --apply", True), (0, "main protected", False),
                        (1, "main unprotected — workflow.json unreadable, in_place unknown: not applied", False)):
    ok = gr.retry_helps(bad, text) is want
    print(f"  {'ok  ' if ok else 'FAIL'} retry_helps({bad}, {text!r}) is {want}")
    fails += not ok
# D1-B condition: machine_account may create a new repo and grant owner admin + ownership transfer
calls.clear()
def m_api(method, path, body=None, tok=None):
    calls.append((method, path, body))
    if path == "/user":
        return 200, {"login": "m"}
    if method == "GET" and path == "/repos/m/orgrepo":
        return 404, None
    if method == "PUT" and path == "/repos/m/orgrepo/collaborators/o":
        return 201, {}
    if method == "POST" and path == "/repos/m/orgrepo/transfer":
        return 202, {}
    return 404, None
gr.common.api = m_api
gr.common.voice_token = lambda: "m-tok"
sys.argv = ["github-repo", repo, "--dry-run"]
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    try:
        gr.main()
    except SystemExit:
        pass
said = out.getvalue()
ok = ("create private m/orgrepo" in said and "invite o as admin and transfer ownership to o" in said)
print(f"  {'ok  ' if ok else 'FAIL'} machine_account dry-run creates under m and promises owner admin + transfer [{said.strip()}]")
fails += not ok
calls.clear()
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    ok_grant = gr.grant_owner("m/orgrepo", "o", "m-tok")
ok = (ok_grant and ("PUT", "/repos/m/orgrepo/collaborators/o", {"permission": "admin"}) in calls
      and ("POST", "/repos/m/orgrepo/transfer", {"new_owner": "o"}) in calls)
print(f"  {'ok  ' if ok else 'FAIL'} grant_owner invites owner as admin and initiates ownership transfer [{calls}]")
fails += not ok
# a name the owner has already takes no transfer: nothing is created
gr.common.api = lambda method, path, body=None, tok=None: (200, {}) if path == "/repos/o/orgrepo" else m_api(method, path, body, tok)
calls.clear()
sys.argv = ["github-repo", repo]
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    try:
        gr.main()
    except SystemExit as ex:
        out.write(str(ex))
ok = "o/orgrepo exists already" in out.getvalue() and not any(c[0] != "GET" for c in calls)
print(f"  {'ok  ' if ok else 'FAIL'} a name the owner has already is refused before anything is created [{out.getvalue().strip()}]")
fails += not ok
# git signs in as the machine account through a helper that holds no token, and with no other login's helper
with gr._git_auth("m-tok") as (gargs, genv):
    said = [subprocess.run([genv["GIT_ASKPASS"], q], capture_output=True, text=True, env=genv).stdout.strip()
            for q in ("Username for 'https://github.com': ", "Password for 'https://github.com': ")]
    ok = (said == ["x-access-token", "m-tok"] and gargs[:2] == ("-c", "credential.helper=")
          and "m-tok" not in Path(genv["GIT_ASKPASS"]).read_text())
    # the login's git config and .netrc stay out, and no hook of the repo or the login sees the token
    import tempfile
    box = Path(tempfile.mkdtemp(dir=Path(repo).parent.parent))
    (box / "gitconfig").write_text('[url "ssh://example.invalid/"]\n\tinsteadOf = https://github.com/\n'
                                   '[safe]\n\tdirectory = ~\n\tdirectory = /b\n[http]\n\tproxy = http://proxy.invalid\n'
                                   '[http "https://github.com/"]\n\tsslCAPath = /ca\n\textraHeader = no\n')
    # the host's own git config stays out too: GitHub's runners trust every folder there (`safe.directory = *`)
    held_config = {k: os.environ.get(k) for k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")}
    os.environ.update(GIT_CONFIG_GLOBAL=str(box / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")
    gr.git(box, "init", "-q", "--bare", "far")
    gr.git(box, "clone", "-q", repo, "near")
    (box / "near/.git/hooks").mkdir(exist_ok=True)
    (box / "near/.git/hooks/pre-push").write_text(f"#!/bin/sh\nenv > {box}/seen\n")
    (box / "near/.git/hooks/pre-push").chmod(0o755)
    asked = [gr.git(box / "near", *a, "ls-remote", "--get-url", "https://github.com/m/x.git", env=e).stdout.strip()
             for a, e in (((), {}), (gargs, genv))]
    sent = gr.git(box / "near", *gargs, "push", "-q", str(box / "far"), "main", env=genv)
    quiet = sent.returncode == 0 and not (box / "seen").exists()
    gr.git(box / "near", "push", "-q", str(box / "far"), "main:other")
    with gr._git_auth("m-tok") as (gargs, genv):   # and what the host needs for any push goes along
        host = [gr.git(box / "near", *gargs, "config", "--get-all", k, env=genv).stdout.split() for k in ("safe.directory", "http.proxy", "http.https://github.com/.sslCAPath", "http.https://github.com/.extraHeader")]
    quiet = quiet and host == [[os.environ["HOME"], "/b"], ["http://proxy.invalid"], ["/ca"], []]
    with open(box / "gitconfig", "a") as f:   # a folder git cannot expand stops that reading alone
        f.write("[safe]\n\tdirectory = ~no-such-login-here/x\n")
    with gr._git_auth("m-tok") as (gargs, genv):
        host.append(sorted(v for k, v in genv.items() if k.startswith("GIT_CONFIG_VALUE_") and v in ("/ca", "http://proxy.invalid")))
    quiet = quiet and host[-1] == ["/ca", "http://proxy.invalid"]
    alone = (asked == ["ssh://example.invalid/m/x.git", "https://github.com/m/x.git"] and quiet and (box / "seen").exists()
             and not (Path(genv["HOME"]) / ".netrc").exists() and genv["HOME"] != os.environ.get("HOME"))
    for k, v in held_config.items():
        os.environ.pop(k) if v is None else os.environ.update({k: v})
print(f"  {'ok  ' if alone else 'FAIL'} the machine's push meets no rewrite, no .netrc and no hook of the login's {asked} {host} {sent.stderr}")
fails += not alone
ok = ok and not Path(genv["GIT_ASKPASS"]).exists()
print(f"  {'ok  ' if ok else 'FAIL'} the machine's push signs in by an askpass that is gone afterwards {said}")
fails += not ok
# the transfer decides, whatever the invitation answered: it gives the owner everything that would
for invited, moved in ((201, 422), (422, 202)):
    gr.common.api = lambda method, path, body=None, tok=None: (invited if method == "PUT" else moved, {"message": "refused"})
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        granted = gr.grant_owner("m/orgrepo", "o", "m-tok")
    ok = granted is (moved == 202) and ("NOT invited" in out.getvalue()) is (invited == 422) \
        and ("--name NEW" in out.getvalue()) is (moved == 422)
    print(f"  {'ok  ' if ok else 'FAIL'} grant_owner: the invitation {invited}, the transfer {moved} [{granted}]")
    fails += not ok
# Adopting an existing machine-owned repo prefers voice_token() on the owner's laptop
def adopt_api(method, path, body=None, tok=None):
    if path == "/user":
        return 200, {"login": "m" if tok == "m-tok" else "o"}
    if method == "GET" and path == "/repos/m/orgrepo":
        return 200, {"full_name": "m/orgrepo", "owner": {"login": "m"}}
    return 404, None
gr.common.api = adopt_api
gr.common.token = lambda: "o-tok"
gr.common.voice_token = lambda: "m-tok"
orig_git = gr.git
def fake_git(r, *a, **kw):
    if "ls-remote" in a:
        return subprocess.CompletedProcess(a, 0, "abc123\trefs/heads/main\n", "")
    if a[:3] == ("remote", "get-url", "origin"):
        return subprocess.CompletedProcess(a, 0, "https://github.com/m/orgrepo.git\n", "")
    return orig_git(r, *a, **kw)
gr.git = fake_git
gr.PROJECTS = Path(repo).resolve().parent
sys.argv = ["github-repo", repo, "--dry-run"]
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    try:
        gr.main()
    except SystemExit as ex:
        out.write(str(ex))
gr.git = orig_git
said = out.getvalue()
ok = "invite o as admin and transfer ownership to o" in said and "nothing to do" not in said
print(f"  {'ok  ' if ok else 'FAIL'} adopting existing machine_account repo uses voice_token [{said.strip()}]")
fails += not ok

# once the transfer to the owner started, the registry names the repo where it will live: o/orgrepo, not m/orgrepo
registered = []
orig_grant, orig_register = gr.grant_owner, gr.register
gr.grant_owner = lambda *a: True
gr.register = lambda *a, **k: registered.append(a)
gr.git = fake_git
sys.argv = ["github-repo", repo]
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    try:
        gr.main()
    except SystemExit as ex:
        out.write(str(ex))
gr.git, gr.grant_owner, gr.register = orig_git, orig_grant, orig_register
ok = bool(registered) and registered[0][1] == "o/orgrepo"
print(f"  {'ok  ' if ok else 'FAIL'} a machine repo whose transfer started is registered at the owner's slug [{registered} {out.getvalue().strip()}]")
fails += not ok

# D1-B: the owner's road is the owner's alone: an unattended run never takes it, and --as-owner or --owner ORG is
# refused, not quietly done as the machine
import os
def said_for(argv, env=None, tok_login="o"):
    gr.common.api = lambda method, path, body=None, tok=None, timeout=15: (
        (200, {"login": tok_login}) if path == "/user" else (404, None))
    gr.common.token = lambda: "t"
    gr.common.voice_token = lambda: None
    for k in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED"):
        os.environ.pop(k, None)
    for k, v in (env or {}).items():
        os.environ[k] = v
    sys.argv = ["github-repo"] + argv
    o = io.StringIO()
    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(o):
        try:
            gr.main()
        except SystemExit as ex:
            o.write(str(ex))
    for k in env or {}:
        os.environ.pop(k, None)
    return o.getvalue()
for argv, env, login, want, label in (
        ([repo, "--as-owner", "--dry-run"], {"CLAUDE_UNATTENDED": "1"}, "o", "an unattended run creates as", "unattended --as-owner"),
        ([repo, "--dry-run"], {"REGATTA_UNATTENDED": "vendor-build"}, "o", "an unattended run creates as", "unattended, the owner's token"),
        ([repo, "--as-owner", "--dry-run"], None, "m", "--as-owner", "--as-owner with the machine's token"),
        ([repo, "--owner", "Org", "--dry-run"], None, "m", "--owner Org", "--owner ORG with the machine's token")):
    got = said_for(argv, env, login)
    ok = want in got and ("creates as" in got or "is m, not o " in got)
    print(f"  {'ok  ' if ok else 'FAIL'} {label}: refused [{got.strip()[:160]}]")
    fails += not ok

# the whole road on a stand-in GitHub and git: what each run writes there, and what it says
import json, tempfile
def road(argv=(), origin="", at=None, seen=None, main="", push=0, slow=False, login="m", env=None, listed="", under="orgrepo", inside=True, stuck=False, early=False, m="m", default="main"):
    """(what it said, the writes to GitHub, git's calls, register()'s). AT: the slug GitHub gives for ORIGIN's, None for
    a 404; SEEN: {token: status} for o/orgrepo; LISTED: the slug the registry (a copy) has for the
    repo, at the key UNDER; EARLY: a claude/* branch is on GitHub before main, DEFAULT the branch GitHub then answers with; M: the registry's machine_account; INSIDE: it lies in the projects folder; STUCK: git cannot write its config."""
    writes, gits, reg, state = [], [], [], {"origin": origin, "main": main}
    def api(method, path, body=None, tok=None, timeout=15):
        if method != "GET":
            writes.append((method, path))
            return {"POST /user/repos": (201, {}), "PATCH /repos/m/orgrepo": (200, {**gr.MERGE_POLICY, "full_name": "m/orgrepo", "default_branch": default,
                    "clone_url": "https://github.com/m/orgrepo.git"})}.get(f"{method} {path}", (202, {}) if path.endswith("/transfer") else (201, {}))
        if path == "/user":
            return (200, {"login": login}) if login != "dead" else (401, None)
        if path == "/repos/o/orgrepo" and not at:
            return (seen or {}).get(tok, 404), None
        if at and path == f"/repos/{common_slug(state['origin'])}":
            return 200, {"full_name": at, "owner": {"login": at.split("/")[0]}, "size": 0, "clone_url": f"https://github.com/{at}.git"}
        return 200 if early and path.endswith("/commits?per_page=1") else 404, None
    def fake(r, *a, env=None, timeout=120):
        gits.append((a, dict(env or {})))
        done = lambda out="", rc=0, err="": subprocess.CompletedProcess(a, rc, out, err)
        if "push" in a:
            state["main"] = "" if push else orig_git(r, "rev-parse", "main").stdout.strip()
            return done(rc=push, err="hook said no")
        if "ls-remote" in a:
            if slow:
                raise subprocess.TimeoutExpired("git", 120)
            return done(f"{state['main']}\trefs/heads/main\n" if state["main"] else "")
        if a[0] == "remote" and a[1] in ("add", "set-url"):
            if stuck:
                return done(rc=255, err="could not lock config file")
            state["origin"] = state["origin"] or a[-1] if a[1] == "add" else a[-1]
            return done()
        if a[:3] == ("remote", "get-url", "origin"):
            return done(state["origin"] + "\n", 0 if state["origin"] else 2)
        return orig_git(r, *a)
    common_slug = gr.common.repo_slug
    keep = {k: getattr(gr, k) for k in ("git", "register", "REGISTRY", "PROJECTS", "machine")}
    gr.machine = m
    held = {k: getattr(gr.common, k) for k in ("api", "token", "voice_token", "ci_settings", "baseline_protection")}
    gr.git, gr.register = fake, lambda *a, **k: reg.append(a)
    gr.common.api, gr.common.token = api, lambda: "o-tok" if login == "o" or seen else "m-tok"
    gr.common.voice_token = lambda: "m-tok" if login in ("m", "dead") else None
    gr.common.ci_settings = lambda *a, **k: (0, "")
    gr.common.baseline_protection = lambda *a, **k: (1, "main protection refused (HTTP 403: Upgrade)")
    os.environ.update(env or {})
    sys.argv = ["github-repo", repo, *argv]
    d = json.loads(gr.REGISTRY.read_text())
    if listed:
        d["repos"][under] = {"github": listed}
    d["repos"]["odd"] = "no entry"   # one entry that is no object stops no other repo
    gr.PROJECTS = gr.PROJECTS if inside else Path(repo) / "elsewhere"
    gr.REGISTRY = Path(tempfile.mkdtemp(dir=Path(repo).parent.parent)) / "repos.json"
    gr.REGISTRY.write_text(json.dumps(d))
    o = io.StringIO()
    try:
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(o):
            gr.main()
    except SystemExit as ex:
        o.write(str(ex))
    finally:
        for k in env or {}:
            os.environ.pop(k, None)
        for k, v in keep.items():
            setattr(gr, k, v)
        for k, v in held.items():
            setattr(gr.common, k, v)
    return o.getvalue(), writes, gits, reg
def check(ok, label, got):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {label} [{str(got)[:300]}]")
    fails += not ok
M, GRANT = "https://github.com/m/orgrepo.git", [("PUT", "/repos/m/orgrepo/collaborators/o"), ("POST", "/repos/m/orgrepo/transfer")]
said, writes, gits, reg = road()
pushed = [(a, e) for a, e in gits if "push" in a]
check(writes == [("POST", "/user/repos"), ("PATCH", "/repos/m/orgrepo")] + GRANT and reg and reg[0][1] == "o/orgrepo"
      and pushed[0][0][:2] == ("-c", "credential.helper=") and "GIT_ASKPASS" in pushed[0][1],
      "the machine creates, pushes as itself, grants, and registers the owner's name", (said, writes, reg))
check("within one day" in said and "once o accepts the transfer," in said, "  it says the day's limit, and the retry the owner's plan may allow", said)
said, writes, *_ = road(seen={"o-tok": 200})
check("exists already" in said and not writes, "a private repo of the owner's that only their login sees: nothing is created", said)
said, writes, *_ = road(seen={"m-tok": 0, "o-tok": 404})
check("GitHub did not say" in said and not writes, "no answer about that name: nothing is created", said)
said, writes, _, reg = road(slow=True)
check("main is pushed" in said and "push failed" not in said and not reg, "a read back that times out is no failed push", said)
said, writes, _, reg = road(push=1, slow=True)
check("hook said no" in said and not reg, "a failed push says its own reason", said)
said, writes, gits, reg = road(origin=M, at="m/orgrepo")
check(any("push" in a for a, _ in gits) and writes[-2:] == GRANT and reg[0][1] == "o/orgrepo",
      "after a failed first push a second run pushes and goes on", (said, writes))
HERE = orig_git(repo, "rev-parse", "main").stdout.strip()
said, writes, _, reg = road(origin=M, at="m/orgrepo", early=True)
check(("PATCH", "/repos/m/orgrepo") == writes[-3] and writes[-2:] == GRANT and reg, "  with a claude/* branch there already, which is no main", (said, writes))
for there in ("", HERE):   # main pushed by this run, or by one cut before it said so
    said, writes, _, reg = road(origin=M, at="m/orgrepo", early=True, main=there, default="claude/x")
    check("did not make it the default branch" in said and "protection" not in said and not set(GRANT) & set(writes) and not reg,
          "  no setting goes onto that branch while it is the default", (said, writes))
said, writes, *_ = road(early=True, seen={}, origin="", at=None)
check(writes[:1] == [("POST", "/user/repos")], "  and a new name is made as before", said)
said, writes, *_ = road(m="o", login="o")
check(("POST", "/repos/o/orgrepo/transfer") not in writes and "transfer" not in said, "one account as owner and machine: nothing to transfer", (said, writes))
for text, lfs in ("# *.bin filter=lfs\n", False), ("*.bin filter=lfs diff=lfs merge=lfs -text\n", True), ("", True):
    Path(repo, ".gitattributes").write_text(text)   # the last: LFS left main's tip, not its history
    orig_git(repo, "add", ".gitattributes")
    orig_git(repo, "-c", "user.name=t", "-c", "user.email=t" + "@t", "commit", "-qm", "attributes")
    said, writes, *_ = road()
    check(("Git LFS" in said and "--as-owner" in said and "remote remove" not in said and not writes) if lfs else GRANT[-1] in writes,
          f"LFS files are refused before anything is created, a comment is none ({text!r})", said)
said, writes, *_ = road(origin=M, at="m/orgrepo")
check("Git LFS" in said and "`git remote remove origin` here" in said and not writes, "  after a first run the way out names origin", said)
orig_git(repo, "reset", "-q", "--hard", "HEAD~3")
who = ("-c", "user.name=t", "-c", "user.email=t" + "@t")
side = orig_git(repo, *who, "commit-tree", "HEAD^{tree}", "-m", "side").stdout.strip()
Path(repo, ".gitattributes").write_text("*.bin filter=lfs diff=lfs merge=lfs -text\n")
orig_git(repo, "add", ".gitattributes")
tree = orig_git(repo, "write-tree").stdout.strip()
orig_git(repo, "reset", "-q", "--hard", orig_git(repo, *who, "commit-tree", tree, "-p", "HEAD", "-p", side, "-m", "merge").stdout.strip())
said, writes, *_ = road()
check("Git LFS" in said and not writes, "  nor is one written while merging missed", said)
orig_git(repo, "reset", "-q", "--hard", "HEAD^1")
said, writes, _, reg = road(origin=M, at="m/orgrepo", main="a", listed="o/orgrepo")
check(writes == GRANT and not reg, "a transfer that lapsed starts again, the repo already registered", (said, writes))
for listed in ("o/orgrepo", ""):
    said, writes, gits, reg = road(origin=M, at="o/orgrepo", main="a", listed=listed)
    moved = [a for a, _ in gits if a[:2] == ("remote", "set-url")]
    check(moved == [("remote", "set-url", "origin", "https://github.com/o/orgrepo.git")] and not writes and bool(reg) is not bool(listed),
          f"an accepted transfer: origin follows it (registered: {listed})", (said, moved, reg))
said, writes, *_ = road(origin=M, at="m/orgrepo", main="a", listed="m/orgrepo")
check("not o's, nothing to do" in said and not writes, "a repo the registry leaves to the machine account is not given away", said)
said, writes, *_ = road(origin=M, at="m/orgrepo", main="a", listed="M/orgrepo", inside=False)
check("not o's, nothing to do" in said and not writes, "  nor from a checkout that is not at its key", said)
SET = [("PATCH", "/repos/m/orgrepo")] + GRANT
guard = Path(repo) / ".git/hooks/pre-push"
guard.unlink(missing_ok=True)
said, writes, _, reg = road(origin=M, at="m/orgrepo", main="a")
check(not guard.exists() and "is not this clone's" in said and "protection" not in said and writes == GRANT and reg,
      "GitHub's main is another than this clone's: no setting is judged by the wrong files, and what is owed is said", said)
road(origin=M, at="m/orgrepo", main=HERE, listed="o/orgrepo")
check(not guard.exists(), "a repo registered already keeps the settings it has", "")
said, writes, _, reg = road(origin=M, at="m/orgrepo", main=HERE, listed="O/orgrepo", under="elsewhere/orgrepo")
check(not guard.exists() and writes == GRANT and not reg, "  from another checkout of it too, which is not registered beside it", (said, reg))
said, writes, *_ = road(["--dry-run"], origin=M, at="m/orgrepo", main=HERE)
check("main unprotected (its workflow.json lists in_place), install pre-push, invite o" in said and not writes and not guard.exists(), "  its dry run names them all", said)
guard.parent.rename(guard.parent.with_name("hooks-away"))
said, writes, _, reg = road(origin=M, at="m/orgrepo", main=HERE)
check(guard.exists() and writes == SET and reg, "no hooks folder: it is made, and the grant goes on", said)
guard.unlink(); guard.parent.rmdir(); guard.parent.write_text("")
said, writes, _, reg = road(origin=M, at="m/orgrepo", main=HERE)
check("guard not installed" in said and writes == SET and reg, "a guard that cannot be written is said, and the grant goes on", said)
guard.parent.unlink(); guard.parent.with_name("hooks-away").rename(guard.parent)
said, writes, _, reg = road(origin=M, at="m/orgrepo", main=HERE)
check(guard.exists() and "main protection refused" in said and writes == SET and reg, "a run cut after its push: the next one sets the settings and the guard", said)
said, writes, *_ = road(origin=M, at="m/orgrepo", main="a", inside=False)
check(said.rstrip().endswith("not registered in repos.json") and writes == GRANT, "outside the projects folder a second run ends well", said)
said, _, gits, _ = road(origin=M, at="o/orgrepo", main="a", inside=False)
check(said.rstrip().endswith("not registered in repos.json") and "nothing to do" not in said, "  and once it is accepted", said)
said, _, _, reg = road(origin=M, at="o/renamed", main="a")
check(reg and reg[0][1] == "o/renamed", "accepted and renamed: registered at its present name", (said, reg))
said, _, _, reg = road(origin=M, at="o/orgrepo", main="a", stuck=True)
check("origin did not follow: could not lock" in said and not reg, "origin that cannot be set is said", said)
said, writes, *_ = road(origin=M, at="m/orgrepo", main="a", slow=True)
check("does not answer — run this again" in said and not writes, "an origin that does not answer the second run", said)
said, writes, *_ = road(login="dead")
check("did not answer (HTTP 401)" in said and "--as-owner" in said and not writes, "a dead machine login is named, with the way round it", said)
said, writes, *_ = road(origin=M, at="m/orgrepo", main="a", login="dead")
check("did not answer (HTTP 401)" in said and "--as-owner" not in said and not writes, "  which is none for a repo it made", said)
said, writes, *_ = road(origin=M, at="m/orgrepo", main="a", login="o")
check("holds no login of it" in said and not writes, "the machine's repo on a host with the owner's login alone: says who accepts", said)
said, writes, *_ = road(origin="https://github.com/o/orgrepo.git", at="o/orgrepo", main="a")
check("Run on the laptop" in said and "nothing to do" not in said and not writes, "the owner's repo with the machine's token: the laptop's line", said)
said, *_ = road(origin="https://github.com/someone/else.git", env={"CLAUDE_HOOK_NO_GITHUB": "1"})
check("already has an origin (someone/else) — not o's" in said, "a stranger's origin is refused first", said)
said, *_ = road(["--as-owner"], login="third")
check(said.rstrip().endswith("--as-owner"), "the laptop's line keeps --as-owner", said)
sys.exit(1 if fails else 0)
EOF

# ---- github-repo register(): the line goes inside `repos`, beside its siblings, and into its scope (2026-11-30); hosts by
# the scope: none in an open one (it inherits, scope-hosts-readers), its siblings' or berths in a confidential one ----
# The old regex appended to whichever block ended the file (`windows` since 2026-11-18). A fixture shaped
# as the real registry: repos not last, a hand-aligned multi-line scope list, a glob in a confidential scope,
# a twin; then, where this Mac has the overlay's registry, a copy of it (never the file itself).
echo "github-repo: register() places the line"
REAL_REG="$REGATTA_CONFIG/wharf/repos.json"
python3 - "$B" "$T" "$REAL_REG" <<'EOF' || fails=$((fails+1))
import importlib.machinery, importlib.util, io, contextlib, json, os, sys
from pathlib import Path
B, T, real = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
l = importlib.machinery.SourceFileLoader("gr", f"{B}/github-repo"); s = importlib.util.spec_from_loader("gr", l)
gr = importlib.util.module_from_spec(s); l.exec_module(gr)
fails = 0
def check(ok, label):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {label}"); fails += not ok
FIX = """{
  "machine_account": "m",
  "repos": {
    "overlay":          {"github": "o/overlay", "hosts": ["ha", "hb"]},
    "studio/films/one": {"github": "o/one", "hosts": ["ha", "hb", "node-1"]},
    "studio/films/two": {"github": "o/two", "hosts": ["ha", "hb", "node-1"]},
    "studio/site":      {"github": "o/site", "hosts": ["ha"]},
    "solo":             {"github": "o/solo", "hosts": ["ha", "hb", "node-1"]},
    "pubtwin":          {"github": "lab/pubtwin", "hosts": ["ha"], "twin_of": "solo"},
    "lab/a":            {"github": "Lab/a", "hosts": ["ha", "hc"]}
  },
  "_scopes": "a scope groups repos",
  "scopes": {
    "base": {"file": "b", "repos": ["overlay", "solo", "pubtwin", "*tool*"]},
    "studio": {
      "file": "s",
      "repos": ["studio/site",
                "studio/films/one", "studio/films/two"]
    },
    "qz-sealed": {"file": "q", "repos": ["lab/*"], "confidential": true},
    "qz-fresh": {"file": "f", "repos": ["acme/*"], "confidential": true, "berths": ["ha"]}
  },
  "_windows": "per-repo workspaces",
  "windows": {
    "w/w.code-workspace": {"folders": ["solo", "overlay"]}
  }
}
"""
# knowledge-commit's stand-in refuses as its gate does (AGENTS.md: a stub checks what the real tool
# validates; modules/atlas/bin/knowledge-commit's repos.json exemption): a change launches by itself only
# when nothing outside `repos` changed, no old entry changed, each added entry holds github and hosts
# alone, its hosts are ones the old registry names, and its owner is the anchor row's (the registry's
# own repo, the name github-repo passes). KC_FAIL stands for a refusal no review settles.
stub = T / "kc-stub"
stub.write_text("""#!/usr/bin/env python3
import json, os, shutil, sys
a = sys.argv[1:]
if a[1] == "--open":
    os.makedirs(os.environ["KC_DIR"], exist_ok=True)  # an existing worktree is reused, as --open does
    if not os.path.exists(os.path.join(os.environ["KC_DIR"], "repos.json")):
        shutil.copy(os.environ["KC_SRC"], os.path.join(os.environ["KC_DIR"], "repos.json"))
    print(os.environ["KC_DIR"])
elif a[1] == "--in":
    if os.environ.get("KC_FAIL") == "75":
        print(a[0] + ": PENDING — no CI verdict yet: run the same line again", file=sys.stderr); sys.exit(75)
    if os.environ.get("KC_FAIL"):
        print(a[0] + ": NOT launched — claude/x does not rebase cleanly on main; resolve in " + a[2], file=sys.stderr)
        sys.exit(1)
    old, new = json.load(open(os.environ["KC_SRC"])), json.load(open(os.path.join(a[2], "repos.json")))
    added = set(new["repos"]) - set(old["repos"])
    known = {h for v in old["repos"].values() if isinstance(v.get("hosts"), list) for h in v["hosts"]}
    anchor = str((old["repos"].get(a[0]) or {}).get("github", "")).split("/")[0]
    ok = ({k: v for k, v in old.items() if k != "repos"} == {k: v for k, v in new.items() if k != "repos"}
          and added and all(new["repos"].get(k) == v for k, v in old["repos"].items())
          and all(set(new["repos"][k]) <= {"github", "hosts"} for k in added)
          and all(set(new["repos"][k].get("hosts", [])) <= known for k in added)
          and bool(anchor) and all(new["repos"][k]["github"].split("/")[0] == anchor for k in added))
    if not ok:
        print(a[0] + ": NOT launched — unreviewed: repos.json", file=sys.stderr)
        print("  " + a[0] + " --in " + a[2] + " --review <report> -m ...", file=sys.stderr)
        sys.exit(1)
    open(os.environ["KC_LOG"], "a").write(a[4] + "\\n")
    print("launched")
""")
stub.chmod(0o755)
gr.common.tool = lambda name: str(stub)
gr.REGISTRY_REPO = "overlay"  # the anchor row: the registry's own checkout, owner o
gr.HOSTS = ["ha", "hb"]       # wharf/hosts as a fixture host set, so a launch the real gate allows is one here too
def reg(n, key, src_text, hosts=None, slug=None):
    d = T / f"kc-{n}"
    (T / f"src-{n}.json").write_text(src_text)
    gr.REGISTRY = T / f"src-{n}.json"  # the live registry the worktree was opened from
    os.environ.update(KC_DIR=str(d), KC_SRC=str(T / f"src-{n}.json"), KC_LOG=str(T / f"kc-{n}.log"))
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        gr.register(key, slug or f"o/{key.split('/')[-1]}", key.split("/")[-1], hosts)
    new = (d / "repos.json").read_text()
    log = (T / f"kc-{n}.log").read_text() if (T / f"kc-{n}.log").exists() else ""
    return new, out.getvalue(), log
def changed(a, b):  # a line that only gained its trailing comma (the block's old last entry) is no change
    old_lines = {x.rstrip(",") for x in a.splitlines()}
    return [x for x in b.splitlines() if x.rstrip(",") not in old_lines]
old = json.loads(FIX)
new, said, log = reg(1, "studio/films/three", FIX)
d = json.loads(new)
inside = new.index('"studio/films/three": {') < new.index('"_scopes"') and new.index('"studio/films/three": {') > new.index('"repos": {')
check(inside and d["windows"] == old["windows"] and new[new.index('"_windows"'):] == FIX[FIX.index('"_windows"'):],
      "a sibling's key: the line inside the repos block, the windows block untouched")
check(d["repos"]["studio/films/three"] == {"github": "o/three"} and "inherited from its scope" in said,
      f"…with no hosts: an open scope's repo inherits its berths or the fleet [{d['repos']['studio/films/three']}]")
check(new.index('"studio/films/three": {') > new.index('"studio/films/two":') and new.index('"studio/films/three": {') < new.index('"studio/site":'),
      "…right after its nearest sibling")
check(d["scopes"]["studio"]["repos"] == ["studio/site", "studio/films/one", "studio/films/two", "studio/films/three"]
      and d["scopes"]["base"] == old["scopes"]["base"], f"…and added to its scope's list [{d['scopes']['studio']['repos']}]")
check(len(changed(FIX, new)) == 2, f"…two lines changed, every other byte kept [{changed(FIX, new)}]")
check(not log and "NOT launched" in said and "reviewed change" in said and "--review <report>" in said,
      f"…and growing a scope's list waits for knowledge-commit's review, its refusal printed whole [{said.strip()}]")
new, said, log = reg(2, "lab/b", FIX)
d = json.loads(new)
check(d["repos"]["lab/b"]["hosts"] == ["ha", "hc"] and d["scopes"] == old["scopes"] and "lab/b" in log,
      f"a key a scope's glob takes: its siblings' hosts, the scope list left as it is [{d['repos']['lab/b']}]")
new, said, log = reg(3, "fresh", FIX)
d = json.loads(new)
check(d["repos"]["fresh"]["hosts"] == gr.HOSTS and d["scopes"] == old["scopes"] and d["windows"] == old["windows"] and "fresh" in log,
      f"a top-level key: wharf/hosts, never the open fleet (its scope may be confidential), no scope written, launched [{d['repos']['fresh']}]")
check("is in no scope" in said and "by hand" in said and "none in an open scope" in said and "scopes check" in said,
      f"…and one line names the hand step [{said.strip()}]")
new, said, log = reg(8, "acme/first", FIX)
check(json.loads(new)["repos"]["acme/first"]["hosts"] == ["ha"], f"a confidential scope's first repo: its berths, never the open set [{said.strip()}]")
new, said, log = reg(9, "lab/tool-x", FIX)
check(json.loads(new)["repos"]["lab/tool-x"]["hosts"] == ["ha", "hc"] and "scope qz-sealed" in said,
      f"an open glob and a confidential one both take the key: the confidential scope places it [{said.strip()}]")
shared = FIX.replace('"studio/films/one": {"github": "o/one", "hosts": ["ha", "hb", "node-1"]},\n    "studio/films/two":',
                     '"studio/films/one": {"github": "o/one", "hosts": ["ha", "hb", "node-1"]}, "studio/films/two":')
new, said, log = reg(10, "studio/films/nine", shared)
check(shared != FIX and new == shared and "shares its line" in said and not log,
      f"a sibling sharing its line with another entry: nothing written (no key copied twice), the hand step said [{said.strip()}]")
new, said, log = reg(4, "studio/films/four", FIX, hosts=["ha"])
check(json.loads(new)["repos"]["studio/films/four"]["hosts"] == ["ha"], "hosts handed in (an org repo's laptop) win over the siblings'")
new, said, log = reg(4, "studio/films/four", FIX, hosts=["ha"])
check("written in" in said and "--in" in said and "whether a review is needed" in said and "--review" not in said
      and "by hand" not in said and not log,
      f"a re-run over a written line hands knowledge-commit the judgement, never 'by hand' nor a --review it may refuse [{said.strip()}]")
os.environ["KC_FAIL"] = "1"
new, said, log = reg(11, "lab/c", FIX)
check("NOT launched" in said and "rebase cleanly" in said and not log, f"a repos-only line whose launch failed: its refusal printed [{said.strip()}]")
new, said, log = reg(11, "lab/c", FIX)
os.environ["KC_FAIL"] = "75"
_, waits, log75 = reg(12, "lab/c", FIX)
check("NOT launched" not in waits and "waiting on its pull request's CI" in waits and " overlay --in " in waits
      and " -m 'repos.json: " in waits and not log75, f"CI's verdict owed (exit 75): no failure, and the line to run again is printed [{waits.strip()}]")
del os.environ["KC_FAIL"]
check("written in" in said and "whether a review is needed" in said and "--review" not in said and not log,
      f"…and its re-run points at a plain --in, never a review it does not need [{said.strip()}]")
w = gr.placement({"repos": {"x/a": {"github": "o/a", "hosts": ["ha", "sv"]}},
                  "scopes": {"open1": {"repos": "y/*"}, "sec": {"repos": ["x/a"], "confidential": True}}}, "x/new")
check(not (w["scope"] == "open1" and w["listed"]), f"an open scope whose repos is no list takes nothing (the core's scope_members) [{w}]")
d4 = T / "kc-4o"; gr.REGISTRY = T / "src-4.json"; os.environ.update(KC_DIR=str(d4), KC_SRC=str(T / "src-4.json"), KC_LOG=str(T / "kc-4o.log"))
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    gr.register("studio/films/org", "Org/org", "org", ["ha"], infer=False)
d = json.loads((d4 / "repos.json").read_text())
check(d["scopes"] == old["scopes"] and "is in no scope" in out.getvalue() and "its hosts as given" in out.getvalue()
      and "widen" not in out.getvalue(),
      f"an org repo is never placed by its folder's neighbours: no scope written, the hand step keeps its hosts [{out.getvalue().strip()}]")
torn = FIX.replace('"repos": ["lab/*"], "confidential": true', '"repos": "lab/*", "confidential": true')
d4 = T / "kc-4t"; (T / "src-4t.json").write_text(torn); gr.REGISTRY = T / "src-4t.json"
os.environ.update(KC_DIR=str(d4), KC_SRC=str(T / "src-4t.json"), KC_LOG=str(T / "kc-4t.log"))
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    gr.register("studio/films/orgt", "Org/orgt", "orgt", ["ha"], infer=False)
check(torn != FIX and "reads as torn" in out.getvalue() and "an org repo is placed" not in out.getvalue(),
      f"an org repo on a torn registry: the hand step names the tear first [{out.getvalue().strip()}]")
broken = FIX.replace('"repos": {\n    "overlay"', '"repoz": {\n    "overlay"')
new, said, log = reg(5, "studio/films/five", broken)
check(new == broken and "by hand" in said and not log, f"a file with no repos block: nothing written, the hand step said [{said.strip()}]")
new, said, log = reg(6, "overlay", FIX, slug="x/elsewhere")
check(new == FIX and "already lists" in said and not log, f"a key already listed: nothing written [{said.strip()}]")
def place(scopes, repos, key):
    return gr.placement({"repos": repos, "scopes": scopes}, key)
R = {"t/pub/b": {"github": "o/b", "hosts": ["ha", "hb", "n1"]}, "t/sec/a": {"github": "o/a", "hosts": ["ha"]}}
w = place({"open": {"repos": ["t/pub/b"]}, "sec": {"repos": "t/sec/a", "confidential": True}}, R, "t/sec/new")
check(w["scope"] is None and w["hosts"] == gr.HOSTS, f"a registry the core reads as torn (a confidential scope's repos no list): no scope, wharf/hosts [{w}]")
w = place({"open": {"repos": ["t/pub/b"]}, "sec": {"repos": [f"{gr.common.PROJECTS}/t/sec/*"], "confidential": True, "berths": ["ha"]}},
          R, "t/sec/new")
check(w["scope"] == "sec" and w["listed"], f"a scope that takes the key by an absolute glob places it (the core's entry_takes) [{w}]")
w = place({"all": {"repos": ["*"]}, "sec": {"repos": ["t/sec/*"], "confidential": True}},
          {**R, "t/sec/z": {"github": "o/z", "hosts": ["ha"]}}, "t/sec/new")
check(w["scope"] == "sec" and w["hosts"] == ["ha"], f"an umbrella scope listed first hides no confidential sibling [{w}]")
w = place({"open": {"repos": ["c/other/x"]}}, {"c/acme/app1": {"github": "o/app1", "hosts": ["ha"]},
                                               "c/other/x": {"github": "o/x", "hosts": ["ha", "hb", "n1"]}}, "c/acme/app2")
check(w["scope"] is None and w["hosts"] == gr.HOSTS, f"a nearest neighbour in no scope: no scope inferred from a farther one [{w}]")
w = place({"sec": {"repos": ["t/pub/*"], "confidential": True}}, {"t/pub/b": {"github": "o/b", "hosts": ["ha", None]}}, "t/pub/new")
check(w["hosts"] == gr.HOSTS, f"a sibling's hosts list holding a non-string never sets the hosts [{w}]")
w = place({"sec": {"repos": ["t/*"], "confidential": True, "berths": ["n1"]}},
          {"t/a": {"github": "o/a"}, "t/b": {"github": "o/b"}, "t/c": {"github": "o/c", "hosts": ["n1", "mac1"]}}, "t/new")
check(w["hosts"] == ["n1"] and "berths" in w["how"],
      f"a confidential scope whose siblings mostly inherit: its berths, never one sibling's wider list [{w}]")
w = place({"sec": {"repos": ["t/*"], "confidential": True, "berths": ["n1"]}},
          {"t/a": {"github": "o/a"}, "t/c": {"github": "o/c", "hosts": ["n1", "mac1"]}, "t/d": {"github": "o/d", "hosts": ["n1", "mac1"]}}, "t/new")
check(w["hosts"] == ["n1", "mac1"], f"…and the explicit list where most siblings carry it [{w}]")
w = place({"sec": {"repos": ["t/*"], "confidential": True, "berths": ["", "n1"]}}, {"t/a": {"github": "o/a"}}, "t/new")
check(w["hosts"] == ["n1"], f"a berths list's empty name is never written as a host [{w}]")
w = place({"sec": {"repos": ["t/*"], "confidential": True, "berths": []}}, {"t/a": {"github": "o/a"}}, "t/new")
check(w["hosts"] == [], f"a confidential scope's empty berths narrow to no host, never widen to wharf/hosts [{w}]")
w = gr.placement({"repos": {"t/a": {"github": "o/a"}}, "scopes": ["oops"]}, "t/new")
check(w["scope"] is None and w["how"].endswith("(registry torn)"), f"a scopes block that is no object reads as torn, as the core reads it [{w}]")
w = place({"open": {"repos": ["t/pub/*"]}}, {"t/pub/b": {"github": "o/b", "hosts": ["ha", "hb"]}}, "t/pub/new")
check(w["scope"] == "open" and w["hosts"] is None and w["siblings"] == ["t/pub/b"],
      f"an open scope's siblings place the line but never set its hosts [{w}]")
w = place({"open": {"repos": ["t/pub/*"]}}, {"t/pub/b": {"github": "o/b"}}, "t/pub/new")
check(w["siblings"] == ["t/pub/b"], f"a sibling with no hosts (inheriting) still places the line [{w}]")
dup = FIX.replace('"_windows": "per-repo workspaces",', '"_windows": "per-repo workspaces", "_windows": "again",')
try:
    gr.add_entry(dup, "studio/films/d", {"github": "o/d", "hosts": ["ha"]}, gr.placement(json.loads(dup), "studio/films/d")); msg = ""
except ValueError as e:
    msg = str(e)
check("already holds" in msg, f"a registry already holding a key twice is named so, not blamed on the edit [{msg}]")
crlf = FIX.replace("\n", "\r\n")
out = gr.add_entry(crlf, "studio/films/c", {"github": "o/c", "hosts": ["ha"]}, gr.placement(json.loads(crlf), "studio/films/c"))
check("\n" not in out.replace("\r\n", ""), "a CRLF registry gets CRLF lines")
w = gr.placement(json.loads(FIX), "studio/films/x")
check(gr.dry_place(json.loads(FIX), "studio/films/x", None) == "(hosts: inherited from its scope), scope studio (added to its list: a reviewed change)",
      f"the dry run says the same placement [{gr.dry_place(json.loads(FIX), 'studio/films/x', None)}]")
# Today's registry, where this Mac has it: a new repo beside the deepest member an open scope names outright.
if real.is_file():
    text = real.read_text()
    data = json.loads(text)
    of = {k: n for n, sc in data["scopes"].items() if sc.get("confidential") is not True
          for k in sc.get("repos") or [] if k in data["repos"] and "/" in k and not data["repos"][k].get("twin_of")}
    if of:
        sib = max(of, key=lambda k: (k.count("/"), k))
        key = sib.rsplit("/", 1)[0] + "/github-repo-probe"
        w = gr.placement(data, key)
        # judged only where the folder is plain: every repo beside the sibling a real member of its scope alone,
        # and no scope's glob taking the probe key itself (a twin or an unscoped neighbour there changes the pick)
        tk = lambda k: [n for n, sc in data["scopes"].items() if isinstance(sc, dict) and isinstance(sc.get("repos"), list)
                        and any(gr.common.entry_takes(m, k) for m in sc["repos"] if isinstance(m, str))]
        folder = [k for k in data["repos"] if "/" in k and k.rsplit("/", 1)[0] == sib.rsplit("/", 1)[0]]
        plain = not tk(key) and all(not data["repos"][k].get("twin_of") and tk(k) == [of[sib]] for k in folder)
    if of and not plain:
        print(f"  skip this Mac's registry: {sib}'s folder holds a twin, an unscoped repo or a second scope")
    elif of:
        new, said, log = reg(7, key, text)
        d = json.loads(new)
        repos_span = {k: (v, e) for k, _, v, e in gr._members(new, gr._ws(new, 0))}["repos"]
        check(repos_span[0] < new.index(json.dumps(key) + ": {") < repos_span[1] and d.get("windows") == data.get("windows")
              and "hosts" not in d["repos"][key] and w["hosts"] is None and w["how"].startswith("inherited") and w["scope"] == of[sib]
              and key in gr.common.scope_members(d["scopes"][of[sib]], d["repos"])
              and len(changed(text, new)) == (1 if w["listed"] else 2),
              f"a copy of this Mac's registry: inside repos, windows untouched, no hosts (inherited), in its scope "
              f"({'by its glob' if w['listed'] else 'its list extended'}) [{changed(text, new)}]")
    else:
        print("  skip this Mac's registry has no nested open-scope repo")
else:
    print("  skip no registry at the overlay's path (CI): the fixture above stands for it")
sys.exit(1 if fails else 0)
EOF

# ---- github-repo: a new repo an open scope takes carries no `hosts` (scope-hosts-readers, the finish loop's (d)); placement() decides ----
echo "github-repo: the clone hosts a new registry line carries"
HOME="$T/home" python3 - "$B" <<'EOF' || fails=$((fails+1))
import importlib.machinery, importlib.util, sys
B = sys.argv[1]
l = importlib.machinery.SourceFileLoader("gr", f"{B}/github-repo"); s = importlib.util.spec_from_loader("gr", l)
gr = importlib.util.module_from_spec(s); l.exec_module(gr)
gr.HOSTS = ["laptop", "studio"]
doc = {"repos": {}, "scopes": {"open": {"repos": ["*"]}, "kit": {"repos": ["kit-*"], "berths": ["studio"]},
                               "sec": {"repos": ["acme-*"], "confidential": True, "berths": ["laptop"]}}}
fails = 0
for key, d, org, want, label in (
        ("new", doc, None, None, "an open umbrella takes it: no hosts, its scope's berths or the fleet inherited"),
        ("kit-two", doc, None, None, "an open scope with berths takes it: no hosts, those berths inherited"),
        ("acme-two", doc, None, ["laptop"], "a confidential scope takes it, an open umbrella beside: its berths written"),
        ("new", {"repos": {}, "scopes": {}}, None, ["laptop", "studio"], "no scope takes it: wharf/hosts written (it would clone nowhere)"),
        ("new", {"repos": {}, "scopes": {"sec": {"repos": 5, "confidential": True}}}, None, ["laptop", "studio"],
         "a registry that will not read as one: wharf/hosts written")):
    got = gr.placement(d, key)["hosts"]  # an org repo's [laptop] is main()'s, handed to register()
    ok = got == want
    print(f"  {'ok  ' if ok else 'FAIL'} placement's hosts: {label} [{got}]")
    fails += not ok
ok = gr.hosts_said(None) == "hosts: inherited from its scope" and gr.hosts_said(["a", "b"]) == "hosts: a, b"
print(f"  {'ok  ' if ok else 'FAIL'} hosts_said names the inherited case")
sys.exit(1 if fails + (not ok) else 0)
EOF

echo "github-repo --automerge-lander-hold (lander-hold-reads)"
HOME="$T/home" CLAUDE_HOOK_NO_GITHUB=1 python3 - "$B" "$T" <<'EOF' || fails=$((fails+1))
import importlib.machinery, importlib.util, io, contextlib, json, os, subprocess, sys, time
from pathlib import Path

B, T = Path(sys.argv[1]), Path(sys.argv[2])
l = importlib.machinery.SourceFileLoader("gr", str(B / "github-repo"))
s = importlib.util.spec_from_loader("gr", l)
gr = importlib.util.module_from_spec(s)
l.exec_module(gr)
common = gr.common

gr.PROJECTS = common.PROJECTS = T / "am-projects"

fails = 0
def check(ok, label):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {label}")
    fails += not ok

def mkrepo(name, am_text, origin=None):
    r = T / "am-repos" / name
    (r / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
    (r / ".github" / "workflows" / "automerge.yml").write_text(am_text)
    subprocess.run(["git", "-C", str(r), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init"], check=True)
    if origin:
        subprocess.run(["git", "-C", str(r), "remote", "add", "origin", origin], check=True)
    return r

def run_cli(*args):
    sys.argv = ["github-repo", "--automerge-lander-hold", *args]
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            gr.main()
            code = 0
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
    return code, out.getvalue().strip()

def branch_am(repo):
    bs = subprocess.run(["git", "-C", str(repo), "for-each-ref", "--format=%(refname:short)", "refs/heads/claude/"],
                        capture_output=True, text=True, check=True).stdout.split()
    if len(bs) != 1:
        return None, bs
    txt = subprocess.run(["git", "-C", str(repo), "show", f"{bs[0]}:{common.AUTOMERGE_YML}"],
                         capture_output=True, text=True, check=True).stdout
    return txt, bs

GH_TPL = (B.parent / "templates" / "code" / ".github" / "workflows" / "automerge.yml").read_text()
# Older gh copy: payload reads hold only, no live re-read at all, plus a repo-specific comment
GH_OLD = (
    "# Custom repo comment: deploys static site after merge.\n"
    + GH_TPL
    .replace(
        "# Labelling `hold` takes auto-merge off again; removing it puts it back. `lander-hold` is read\n"
        "# where `hold` is: the lander's own brake while a road's session pushes onto a ready PR (wharf-runs'\n"
        "# autofinish-run, stuck-ships S5); the lander never touches `hold`, the owner's.\n",
        "# Labelling `hold` takes auto-merge off again; removing it puts it back.\n",
    )
    .replace(" || contains(github.event.pull_request.labels.*.name, 'lander-hold')", "")
    .replace(
        "            # `hold` read live, not from this run's payload: a `labeled` run whose payload still says draft\n"
        "            # lands in the draft group and skips, so it no longer cancels this run (2026-10-27)\n"
        "            if gh pr view \"$PR\" --json labels -q '.labels[].name' | grep -qxE 'hold|lander-hold'; then\n"
        "              echo \"not armed: $PR carries hold or lander-hold (read live)\"; exit 0\n"
        "            fi\n",
        "",
    )
)
# Newer gh copy before lander-hold: has `grep -qx hold` live re-read
GH_HOLD_LIVE = (
    GH_TPL
    .replace(" || contains(github.event.pull_request.labels.*.name, 'lander-hold')", "")
    .replace("grep -qxE 'hold|lander-hold'", "grep -qx hold")
    .replace("carries hold or lander-hold (read live)", "carries hold (read live)")
)

# The self-hosted curl shape, cut to what the verb reads: a published suite may not read this repo's own workflow,
# which the public twin does not carry (test_ci_provider.sh's guard says why); where it is here, it is judged too, below
CURL_TPL = """name: automerge
# Labelling `hold` takes auto-merge off again; removing it puts it back. `lander-hold` is read
# where `hold` is: the lander's own brake while a road's session pushes onto a ready PR (wharf-runs'
# autofinish-run, stuck-ships S5); the lander never touches `hold`, the owner's.
jobs:
  automerge:
    steps:
      - name: arm or disarm auto-merge
        env:
          NUMBER: ${{ github.event.pull_request.number }}
          HOLD: ${{ contains(github.event.pull_request.labels.*.name, 'hold') || contains(github.event.pull_request.labels.*.name, 'lander-hold') }}
          REPO: ${{ github.repository }}
        run: |
          api() { curl -sS "$@"; }
          mutate() { api -X POST https://api.github.com/graphql -d "$1"; }
          put_merge() { api -o "$RUNNER_TEMP/merge.json" -w '%{http_code}' -X PUT \\
                          "https://api.github.com/repos/$REPO/pulls/$NUMBER/merge" -d "{}"; }
          if [ "$HOLD" = true ]; then
            err=$(mutate 'disablePullRequestAutoMerge(input: {})')
          else
            merge_at_head() {
              case "$(put_merge)" in
                200) echo "merged: #$NUMBER"; exit 0 ;;
                *) return 1 ;;
              esac
            }
            # read live
            if api "https://api.github.com/repos/$REPO/issues/$NUMBER/labels" \\
                 | jq -e 'any(.[]?; .name? == "hold" or .name? == "lander-hold")' >/dev/null 2>&1; then
              echo "not armed: #$NUMBER carries hold or lander-hold (read live)"; exit 0
            fi
            merge_at_head || true
            err=$(mutate 'enablePullRequestAutoMerge(input: {})' sha)
            merge_at_head || true
          fi
"""
def before_lander_hold(text):
    return (
        text.replace(
            "# Labelling `hold` takes auto-merge off again; removing it puts it back. `lander-hold` is read\n"
            "# where `hold` is: the lander's own brake while a road's session pushes onto a ready PR (wharf-runs'\n"
            "# autofinish-run, stuck-ships S5); the lander never touches `hold`, the owner's.\n",
            "# Labelling `hold` takes auto-merge off again; removing it puts it back.\n",
        )
        .replace(" || contains(github.event.pull_request.labels.*.name, 'lander-hold')", "")
        .replace('.name? == "hold" or .name? == "lander-hold"', '.name? == "hold"')
        .replace("carries hold or lander-hold (read live)", "carries hold (read live)")
    )
CURL_OLD_LIVE = "# Repo-specific note: self-hosted runner pool.\n" + before_lander_hold(CURL_TPL)
own_am = B.parent.parent.parent / ".github" / "workflows" / "automerge.yml"
if own_am.is_file():
    own = own_am.read_text()
    check(before_lander_hold(own) != own and gr.patch_automerge_lander_hold(before_lander_hold(own)) == (own, "curl"),
          "this repo's own workflow, lander-hold taken out: the patch puts back the same file")

reg_file = T / "am-repos.json"
reg_file.write_text(json.dumps({
    "repos": {"gh-old": {"github": "o/gh-old"}, "gh-live": {"github": "o/gh-live"},
              "curl-live": {"github": "o/curl-live"}, "unknown": {"github": "o/unknown"},
              "sec": {"github": "o/sec"}},
    "scopes": {"all": {"repos": ["*"]}, "vault": {"repos": ["sec", "conf-*"], "confidential": True}},
}))
os.environ["CLAUDE_REPOS_JSON"] = str(reg_file)

r_gh_old = mkrepo("gh-old", GH_OLD)
code, said = run_cli(str(r_gh_old))
patched, bs = branch_am(r_gh_old)
check(code == 0 and patched is not None and common.reads_lander_hold(patched)
      and "# Custom repo comment: deploys static site after merge." in patched
      and "grep -qxE 'hold|lander-hold'" in patched and "api.github.com" not in patched,
      f"gh shape (older template, no live re-read): adds payload + live re-read on {bs}, keeps comments [{said}]")
pre_r11_am = (
    "jobs:\n  automerge:\n    steps:\n      - name: arm or disarm auto-merge\n"
    "        env:\n"
    "          PR: ${{ github.event.pull_request.html_url }}\n"
    "          HOLD: ${{ contains(github.event.pull_request.labels.*.name, 'hold') }}\n"
    "        run: |\n"
    "          # a /finish that merged first leaves nothing to arm: that is a launch, not a failure\n"
    "          gh pr merge --auto --rebase \"$PR\" || gh pr view \"$PR\" --json state -q .state | grep -qx MERGED\n"
)
pre_r11_patched, pre_r11_shape = gr.patch_automerge_lander_hold(pre_r11_am)
check(pre_r11_shape == "gh" and pre_r11_patched is not None and common.reads_lander_hold(pre_r11_patched)
      and "# a /finish that merged first" in pre_r11_patched,
      "gh shape (pre-R11 bare gh pr merge --auto --rebase): adds payload + live re-read and keeps arming comment")

r_gh_live = mkrepo("gh-live", GH_HOLD_LIVE)
code, said = run_cli(str(r_gh_live))
patched, bs = branch_am(r_gh_live)
check(code == 0 and patched == GH_TPL and common.reads_lander_hold(patched),
      f"gh shape (with existing hold live re-read): extends both reads to match template [{said}]")
code, said = run_cli(str(r_gh_live))
check(code == 0 and "already on branch" in said, f"a repeated repair reuses its current-main branch [{said}]")
code, said = run_cli(str(r_gh_live), "--dry-run")
check(code == 0 and "already on branch" in said, f"...and a dry run says so too [{said}]")
real = gr.git
real(r_gh_live, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "main moves on")
code, said = run_cli(str(r_gh_live), "--dry-run")
check(code == 1 and "already exists; finish or remove it first" in said,
      f"main moved on: the dry run refuses the standing worktree as the real run does [{said}]")
dry_repo = mkrepo("gh-dry", GH_OLD)
code, said = run_cli(str(dry_repo), "--dry-run")
_, bs = branch_am(dry_repo)
check(code == 0 and "would patch" in said and not bs and not (dry_repo / ".claude").exists(),
      f"dry run leaves no branch or worktree [{said}]")

r_curl = mkrepo("curl-live", CURL_OLD_LIVE)
code, said = run_cli(str(r_curl))
patched, bs = branch_am(r_curl)
check(code == 0 and patched is not None and common.reads_lander_hold(patched)
      and "# Repo-specific note: self-hosted runner pool." in patched
      and '.name? == "hold" or .name? == "lander-hold"' in patched and "gh pr merge" not in patched,
      f"curl shape: extends payload + jq live re-read on {bs}, keeps repo comments [{said}]")
curl_no_live = CURL_OLD_LIVE.replace(
    '            if api "https://api.github.com/repos/$REPO/issues/$NUMBER/labels" \\\n'
    '                 | jq -e \'any(.[]?; .name? == "hold")\' >/dev/null 2>&1; then\n'
    '              echo "not armed: #$NUMBER carries hold (read live)"; exit 0\n'
    '            fi\n', "")
check("issues/$NUMBER/labels" not in curl_no_live, "curl fixture has no live read")
curl_added, shape = gr.patch_automerge_lander_hold(curl_no_live)
check(shape == "curl" and curl_added is not None and common.reads_lander_hold(curl_added)
      and curl_added.index("issues/$NUMBER/labels") < curl_added.index("            merge_at_head || true"),
      "curl without a live read: inserts it before the first merge attempt")

# A shape whose live read would be dead, or that merges past it, is refused, never called repaired.
def refused(label, text, why_has, base):
    got, why = gr.patch_automerge_lander_hold(text)
    check(text != base and got is None and why_has in why, f"{label}: refused [{why}]")
STEP = "      - run: |\n          "
refused("gh, its PR variable under another name", GH_OLD.replace("PR:", "URL:").replace('"$PR"', '"$URL"'), "needs PR", GH_OLD)
refused("gh, an arming line that names another variable", GH_OLD.replace('"$SHA" "$PR"', '"$SHA" "$URL"'), "live-read shape", GH_OLD)
refused("curl, no NUMBER", curl_no_live.replace("NUMBER:", "NUM:"), "needs NUMBER", curl_no_live)
refused("curl, no api()", curl_no_live.replace("api() {", "call() {"), "needs api()", curl_no_live)
refused("curl, its merge helper under another name", curl_no_live.replace("merge_at_head", "try_merge"), "through REST", curl_no_live)
refused("curl, a merge before the live read", CURL_OLD_LIVE.replace("            # read live\n", "            merge_at_head || true\n"),
        "before the live read", CURL_OLD_LIVE)
refused("gh, a second step merging through REST", GH_OLD + STEP + 'gh api -X PUT "repos/$REPO/pulls/$NUMBER/merge"\n', "through REST", GH_OLD)
refused("gh, a second merge split over two lines", GH_OLD + STEP + 'gh \\\n            pr merge --auto "$PR"\n', "multiple arming steps", GH_OLD)
refused("gh, a second merge after an echo", GH_OLD + STEP + 'echo go && gh pr merge --auto "$PR"\n', "multiple arming steps", GH_OLD)
for call in ("repos/$REPO/pulls/${{ github.event.pull_request.number }}/merge", 'repos/$REPO/pulls/"$NUMBER"/merge'):
    refused(f"gh, REST spelled {call}", GH_OLD + STEP + f"gh api -X PUT {call}\n", "through REST", GH_OLD)
refused("gh, REST in the arming step itself", GH_OLD.replace("            n=0\n", "            n=0\n            gh api -X PUT "
        "repos/$REPO/pulls/${{ github.event.pull_request.number }}/merge\n"), "through REST", GH_OLD)
refused("gh, github-script's merge", GH_OLD + "      - uses: actions/github-script@v7\n        with:\n"
        "          script: await github.rest.pulls.merge({})\n", "through REST", GH_OLD)
refused("gh, an action that enables automerge", GH_OLD + "      - uses: peter-evans/enable-pull-request-automerge@v3\n",
        "a step beside", GH_OLD)
refused("gh, a second job", GH_OLD + "  other:\n    runs-on: ubuntu-latest\n", "not one job", GH_OLD)
refused("gh, a folded run block", GH_OLD.replace("        run: |\n", "        run: >-\n"), "no literal run block", GH_OLD)
refused("curl, a second job", curl_no_live + "  other:\n    runs-on: ubuntu-latest\n", "not one job", curl_no_live)
# A runner's own home or git config is the one step a real copy has before the arming one; with an env it is another
STEPS = "    steps:\n"
for run in gr.PRELUDE_RUNS:
    pre = GH_OLD.replace(STEPS, STEPS + "      - name: a home of its own\n        run: " + run + "\n")
    got, why = gr.patch_automerge_lander_hold(pre)
    check(pre != GH_OLD and why == "gh" and common.reads_lander_hold(got), f"a first step of only `{run[:24]}…`: patched [{why}]")
refused("curl, NUMBER only in another step's env", curl_no_live.replace("          NUMBER: ${{ github.event.pull_request.number }}\n", "")
        .replace(STEPS, STEPS + "      - name: log\n        env:\n          NUMBER: 7\n        run: " + gr.PRELUDE_RUNS[0] + "\n"),
        "a step beside", curl_no_live)
# A guard continued into the arming call would guard the inserted read instead
GH_ARM = '            if ! gh pr merge --auto --rebase'
for guard in ('[ "$HOLD" = true ] || \\', '[ "$n" -gt 0 ] && \\', '[ "$n" -gt 0 ] &&', "true |",
              '[ "$n" -gt 0 ] && # only then', '[ "$HOLD" = true ] || # not held', "true | # piped",
              '[ "$n" -gt 0 ] &&# only then', "true |&", "if", "!"):
    refused(f"gh, `{guard}` above the arming call", GH_OLD.replace(GH_ARM, "            " + guard + "\n" + GH_ARM), "may continue into it", GH_OLD)
    refused(f"curl, `{guard}` above the merge", curl_no_live.replace("            merge_at_head || true\n            err",
            "            " + guard + "\n            merge_at_head || true\n            err"), "may continue into it", curl_no_live)
for flag in ('--repo "$REPO" "$PR"', '-R "$REPO" "$PR"', '"$PR" --repo "$REPO"'):
    refused(f"gh, arming with {flag}", GH_OLD.replace('--match-head-commit "$SHA" "$PR"', flag), "names its repo", GH_OLD)
READ = GH_HOLD_LIVE[GH_HOLD_LIVE.index('            if gh pr view "$PR" --json labels'):]
READ = READ[:READ.index("            fi\n") + len("            fi\n")]
got, why = gr.patch_automerge_lander_hold(GH_HOLD_LIVE.replace(READ, READ + READ))
check(why == "gh" and got.count("grep -qxE 'hold|lander-hold'") == 2 and "grep -qx hold" not in got, "two live reads: both extended")
reordered = GH_TPL.replace('gh pr merge --disable-auto "$PR"', 'gh pr merge "$PR" --disable-auto')
check(reordered != GH_TPL and gr.patch_automerge_lander_hold(reordered) == (reordered, "gh"),
      "a disarm line with its flag last is no second arming call")

# A whole-file regex match must never conceal an unpatched second arming step.
for name, first, second in (
    ("two-gh-old", GH_OLD, GH_OLD),
    ("two-gh-live", GH_HOLD_LIVE, GH_HOLD_LIVE),
    ("two-curl-live", CURL_OLD_LIVE, CURL_OLD_LIVE),
    ("two-gh-mixed", GH_TPL, GH_HOLD_LIVE),
):
    two_steps = first + second.split("    steps:\n", 1)[1]
    patched, why = gr.patch_automerge_lander_hold(two_steps)
    check(patched is None and "multiple arming steps" in why,
          f"{name}: patch refuses two arming steps")
    r_two = mkrepo(name, two_steps)
    code, said = run_cli(str(r_two))
    _, bs = branch_am(r_two)
    check(code == 1 and "multiple arming steps" in said and not bs
          and not (r_two / ".claude").exists()
          and (r_two / common.AUTOMERGE_YML).read_text() == two_steps,
          f"{name}: command refuses without creating a branch or changing the workflow [{said}]")

# Only one HOLD definition: duplicate detection must come from the commands, not the env count.
for name, first in (("two-gh-reordered", GH_HOLD_LIVE), ("two-gh-reordered-mixed", GH_TPL)):
    second = GH_HOLD_LIVE.split("    steps:\n", 1)[1].replace("--auto --rebase", "--rebase --auto")
    second = "\n".join(line for line in second.splitlines() if not line.lstrip().startswith("HOLD:")) + "\n"
    two_steps = first + second
    check(two_steps.count("HOLD:") == 1 and "gh pr merge --rebase --auto" in two_steps,
          f"{name}: fixture has one HOLD and a reordered second arming call")
    patched, why = gr.patch_automerge_lander_hold(two_steps)
    check(patched is None and "multiple arming steps" in why,
          f"{name}: patch refuses reordered flags")
    r_two = mkrepo(name, two_steps)
    code, said = run_cli(str(r_two))
    _, bs = branch_am(r_two)
    check(code == 1 and "multiple arming steps" in said and not bs
          and not (r_two / ".claude").exists()
          and (r_two / common.AUTOMERGE_YML).read_text() == two_steps,
          f"{name}: command refuses before creating a branch or changing the workflow [{said}]")

# gh's own flags before `pr`, or odd spacing, hide no second arming call either.
for call in ('gh pr merge "$PR" --rebase --auto', "gh -R o/r pr merge --auto --rebase", 'gh --repo "$R" pr merge --auto', "gh pr  merge --auto"):
    second = GH_HOLD_LIVE.split("    steps:\n", 1)[1].replace("gh pr merge --auto --rebase", call)
    second = "\n".join(line for line in second.splitlines() if not line.lstrip().startswith("HOLD:")) + "\n"
    patched, why = gr.patch_automerge_lander_hold(GH_HOLD_LIVE + second)
    check(call in second and patched is None and "multiple arming steps" in why, f"a second `{call}`: refused")

# A refresh failure never builds from stale tracking refs; a missing origin file never borrows local main.
remote_repo = mkrepo("gh-remote", GH_OLD, "https://github.com/o/gh-remote.git")
gr.git(remote_repo, "update-ref", "refs/remotes/origin/main", "HEAD")
real_git = gr.git
calls = []
def remote_git(repo, *args, **kwargs):
    calls.append(args)
    if args[0] == "fetch":
        return subprocess.CompletedProcess(args, 1, "", "fixture offline")
    if args[0] == "push":
        raise AssertionError("a repair must leave publication to review and landing")
    return real_git(repo, *args, **kwargs)
gr.git = remote_git
no_github = os.environ.pop("CLAUDE_HOOK_NO_GITHUB")
code, said = run_cli(str(remote_repo))
_, bs = branch_am(remote_repo)
check(code == 1 and "could not refresh origin/main" in said and not bs,
      f"failed refresh refuses stale origin/main [{said}]")
def refreshed_git(repo, *args, **kwargs):
    if args[0] == "fetch":
        return subprocess.CompletedProcess(args, 0, "", "")
    return remote_git(repo, *args, **kwargs)
gr.git = refreshed_git
code, said = run_cli(str(remote_repo))
check(code == 0 and "committed on" in said and "review and land" in said
      and not any(c[0] == "push" for c in calls),
      f"successful refresh leaves a local committed branch for landing [{said}]")
os.environ["CLAUDE_HOOK_NO_GITHUB"] = no_github
gr.git = real_git

# A successful main fetch need not update origin/main when the configured mapping excludes it.
# Simulate that fetch without network: FETCH_HEAD always moves, only an explicit destination moves the ref.
unmapped_repo = mkrepo("gh-unmapped-main", GH_TPL, "https://github.com/o/unmapped.git")
stale_tip = real_git(unmapped_repo, "rev-parse", "HEAD").stdout.strip()
real_git(unmapped_repo, "update-ref", "refs/remotes/origin/main", stale_tip)
real_git(unmapped_repo, "config", "remote.origin.fetch", "+refs/heads/release:refs/remotes/origin/release")
(unmapped_repo / common.AUTOMERGE_YML).write_text(GH_OLD)
real_git(unmapped_repo, "add", common.AUTOMERGE_YML)
updated = real_git(unmapped_repo, "-c", "user.name=t", "-c", "user.email=t@t",
                   "commit", "-qm", "new main needs hold repair")
main_tip = real_git(unmapped_repo, "rev-parse", "HEAD").stdout.strip()
check(updated.returncode == 0 and main_tip != stale_tip
      and real_git(unmapped_repo, "config", "--get-all", "remote.origin.fetch").stdout.strip()
      == "+refs/heads/release:refs/remotes/origin/release",
      "unmapped fixture: newer main needs repair while configured fetch excludes main")
fetch_calls = []
def unmapped_git(repo, *args, **kwargs):
    if args[0] == "fetch":
        assert repo == unmapped_repo.resolve()   # github-repo resolves its target; a Mac's temp root is a link
        fetch_calls.append(args)
        (unmapped_repo / ".git" / "FETCH_HEAD").write_text(main_tip + "\t\tbranch main\n")
        if args[-1] == "+refs/heads/main:refs/remotes/origin/main":
            real_git(repo, "update-ref", "refs/remotes/origin/main", main_tip)
        return subprocess.CompletedProcess(args, 0, "", "")
    return real_git(repo, *args, **kwargs)
gr.git = unmapped_git
no_github = os.environ.pop("CLAUDE_HOOK_NO_GITHUB")
try:
    code, said = run_cli(str(unmapped_repo))
finally:
    gr.git = real_git
    os.environ["CLAUDE_HOOK_NO_GITHUB"] = no_github
patched, bs = branch_am(unmapped_repo)
check(fetch_calls == [("fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main")],
      "unmapped main fetch explicitly updates origin/main")
check(code == 0 and "committed on" in said and patched is not None and common.reads_lander_hold(patched)
      and real_git(unmapped_repo, "rev-parse", "refs/remotes/origin/main").stdout.strip() == main_tip
      and real_git(unmapped_repo, "merge-base", "--is-ancestor", main_tip, bs[0]).returncode == 0,
      f"unmapped main fetch repairs the refreshed main instead of accepting the stale workflow [{said}]")

missing_repo = mkrepo("gh-origin-missing", GH_OLD, "https://github.com/o/missing.git")
gr.git(missing_repo, "update-ref", "refs/remotes/origin/main", "HEAD")
gr.git(missing_repo, "rm", common.AUTOMERGE_YML)
removed = gr.git(missing_repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "remove remote workflow")
check(removed.returncode == 0, "missing-origin-workflow fixture commits its removal")
gr.git(missing_repo, "update-ref", "refs/remotes/origin/main", "HEAD")
gr.git(missing_repo, "reset", "--hard", "HEAD^")
gr.git = lambda repo, *a, **k: subprocess.CompletedProcess(a, 0, "", "") if a[0] == "fetch" else real_git(repo, *a, **k)
no_github = os.environ.pop("CLAUDE_HOOK_NO_GITHUB")
try:
    code, said = run_cli(str(missing_repo))
finally:
    gr.git = real_git
    os.environ["CLAUDE_HOOK_NO_GITHUB"] = no_github
_, bs = branch_am(missing_repo)
check(code == 1 and "no regular" in said and "origin/main" in said and not bs,
      f"missing workflow on origin/main never falls back to local main [{said}]")

# With no origin remote, a leftover tracking ref is not the base: local main is authoritative.
local_repo = mkrepo("gh-local-main", GH_TPL)
gr.git(local_repo, "update-ref", "refs/remotes/origin/main", "HEAD")
(local_repo / common.AUTOMERGE_YML).write_text(GH_OLD)
gr.git(local_repo, "add", common.AUTOMERGE_YML)
local_commit = gr.git(local_repo, "-c", "user.name=t", "-c", "user.email=t@t",
                      "commit", "-qm", "local main workflow")
check(local_commit.returncode == 0, "local-main fixture commits its workflow")
local_tip = gr.git(local_repo, "rev-parse", "HEAD").stdout.strip()
code, said = run_cli(str(local_repo))
patched, bs = branch_am(local_repo)
check(code == 0 and "committed on" in said and patched is not None
      and common.reads_lander_hold(patched)
      and gr.git(local_repo, "merge-base", "--is-ancestor", local_tip, bs[0]).returncode == 0,
      f"no origin remote: repair uses local main despite a stale tracking ref [{said}]")

r_unk = mkrepo("unknown", "name: automerge\non: pull_request\njobs:\n  automerge:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo custom\n")
code, said = run_cli(str(r_unk))
_, bs = branch_am(r_unk)
check(code == 1 and "refused" in said and "unrecognised" in said and not bs
      and not (r_unk / ".claude" / "worktrees" / "automerge-lander-hold").exists(),
      f"unknown shape: refused, no branch or worktree made [{said}]")

# Re-read with the two regexes before committing: if a regex fails on the result, nothing is committed
r_reread = mkrepo("gh-reread", GH_OLD)
orig_live_re = gr.AUTOMERGE_LIVE_READS
gr.AUTOMERGE_LIVE_READS = gr.re.compile(r"never-matches-anything-at-all")
code, said = run_cli(str(r_reread))
gr.AUTOMERGE_LIVE_READS = orig_live_re
_, bs = branch_am(r_reread)
check(code == 1 and "failed lander-hold regex re-read" in said and not bs,
      f"regex re-read before commit: refused when either regex fails [{said}]")

# Confidential repo: refused (both direct member and glob member behind an umbrella `*` scope, plus torn registry)
renamed = mkrepo("work", GH_OLD, "https://github.com/o/conf-film.git")
code, said = run_cli(str(renamed), "--dry-run")
check(code == 1 and "confidential" in said,
      f"a scope's glob takes origin's repo name, whatever the clone's folder is called [{said}]")
cap_reg = json.loads(reg_file.read_text())
cap_reg["scopes"]["vault"]["repos"] = ["Conf-*", "Exact-Film"]
(T / "am-cap.json").write_text(json.dumps(cap_reg))
os.environ["CLAUDE_REPOS_JSON"] = str(T / "am-cap.json")
for folder, name in (("work2", "Conf-Film"), ("work3", "Exact-Film"), ("work4", "conf-film"), ("work5", "exact-film")):
    code, said = run_cli(str(mkrepo(folder, GH_OLD, f"https://github.com/o/{name}.git")), "--dry-run")
    check(code == 1 and "confidential" in said, f"...a scope entry with capitals takes {name} too [{said}]")
os.environ["CLAUDE_REPOS_JSON"] = str(reg_file)
for cname in ("sec", "conf-film"):
    r_conf = mkrepo(cname, GH_OLD)
    code, said = run_cli(str(r_conf))
    _, bs = branch_am(r_conf)
    check(code == 1 and "confidential scope" in said and "vault" not in said and not bs,
          f"confidential repo ({cname}, behind umbrella `*`): refused without naming scope, no branch [{said}]")

# Symlink under PROJECTS to a checkout outside PROJECTS whose symlink name matches a confidential glob
outside_repo = mkrepo("outside-checkout", GH_OLD)
link_repo = gr.PROJECTS / "conf-client"
link_repo.parent.mkdir(parents=True, exist_ok=True)
if link_repo.exists() or link_repo.is_symlink():
    link_repo.unlink()
link_repo.symlink_to(outside_repo)
code, said = run_cli(str(link_repo))
_, bs = branch_am(outside_repo)
check(code == 1 and "confidential scope" in said and "vault" not in said and not bs,
      f"symlinked confidential repo under PROJECTS: refused before resolve strips symlink [{said}]")

# Failed git commit cleans up temporary worktree and local topic branch so retry succeeds
r_hook = mkrepo("gh-hook", GH_OLD)
hook_p = r_hook / ".git" / "hooks" / "pre-commit"
hook_p.write_text("#!/bin/sh\nexit 1\n")
hook_p.chmod(0o755)
code1, said1 = run_cli(str(r_hook))
_, bs1 = branch_am(r_hook)
wt_left = (r_hook / ".claude" / "worktrees" / "automerge-lander-hold").exists()
hook_p.unlink()
code2, said2 = run_cli(str(r_hook))
patched2, bs2 = branch_am(r_hook)
check(code1 == 1 and "commit failed" in said1 and not bs1 and not wt_left
      and code2 == 0 and patched2 is not None and common.reads_lander_hold(patched2),
      f"commit failure cleans up worktree and branch so retry succeeds [{said1} -> {said2}]")

# A failed worktree add takes back the branch git made first, and says why even when git says nothing
r_add = mkrepo("gh-add", GH_OLD)
hook_p = r_add / ".git" / "hooks" / "post-checkout"
hook_p.write_text("#!/bin/sh\nexit 1\n")
hook_p.chmod(0o755)
code1, said1 = run_cli(str(r_add))
_, bs1 = branch_am(r_add)
wt_left = (r_add / ".claude" / "worktrees" / "automerge-lander-hold").exists()
hook_p.unlink()
code2, said2 = run_cli(str(r_add))
check(code1 == 1 and "worktree add failed: git exited" in said1 and not bs1 and not wt_left and code2 == 0,
      f"a failed worktree add leaves nothing, so the retry succeeds [{said1} -> {said2}]")

# An add cut off while git's child is still writing files: branch and worktree both go, and the retry succeeds
r_cut = mkrepo("gh-cut", GH_OLD)
for i in range(300):
    (r_cut / f"f{i}.txt").write_text(f"{i}\n")
real_git(r_cut, "add", "-A")
real_git(r_cut, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "many files")
(r_cut / ".git" / "info" / "attributes").write_text("*.txt filter=slow\n")
real_git(r_cut, "config", "filter.slow.smudge", "sleep 0.02; cat")
cut_seen = []
def cut_git(repo, *args, **kwargs):
    r = real_git(repo, *args, **kwargs)
    if args[:2] == ("worktree", "list"):
        cut_seen.append((r.stdout, len(list((r_cut / ".claude" / "worktrees" / "automerge-lander-hold").glob("*.txt")))))
    return r
gr.git, gr.GIT_SECONDS = cut_git, 3
code1, said1 = run_cli(str(r_cut))
gr.git, gr.GIT_SECONDS = real_git, 120
bs1, wt_left = branch_am(r_cut)[1], (r_cut / ".claude" / "worktrees" / "automerge-lander-hold").exists()
real_git(r_cut, "config", "--unset", "filter.slow.smudge")
code2, said2 = run_cli(str(r_cut))
check(code1 == 1 and "TimeoutExpired" in said1 and len(cut_seen) == 2 and "locked" in cut_seen[1][0]   # [0]: the check before
      and cut_seen[1][1] < 300 and not bs1 and not wt_left and code2 == 0,
      f"a worktree add cut off midway leaves nothing, so the retry succeeds [{said1} -> {said2}]")

# The clean-up's own listing or removal running past git's time limit: the folder that stays is named
for verb, how in (("list", "timed out"), ("remove", "timed out"), ("list", "failed")):
    r_mute = mkrepo(f"gh-mute-{verb}-{how[0]}", GH_OLD)
    calls = []
    hook_m = r_mute / ".git" / "hooks" / "pre-commit"
    hook_m.write_text("#!/bin/sh\nexit 1\n")
    hook_m.chmod(0o755)
    def mute_git(repo, *args, **kwargs):
        if args[:2] == ("worktree", verb):
            calls.append(args)
            if verb == "remove" or len(calls) > 1:   # the first listing is the check before the branch
                if how == "failed":
                    return subprocess.CompletedProcess(args, 128, "", "fatal")
                raise subprocess.TimeoutExpired(["git", *args], 120)
        return real_git(repo, *args, **kwargs)
    gr.git = mute_git
    try:
        code, said = run_cli(str(r_mute))
    finally:
        gr.git = real_git
    stays = (r_mute / ".claude" / "worktrees" / "automerge-lander-hold").exists()
    check(code == 1 and "commit failed" in said and stays and "could not be taken back" in said,
          f"a clean-up whose worktree {verb} {how} names the folder that stays [{said}]")

# The worktrees folder a link: git lists the real path, and a failed commit still takes its own back
r_link = mkrepo("gh-link", GH_OLD)
(T / "am-elsewhere").mkdir()
(r_link / ".claude").mkdir()
(r_link / ".claude" / "worktrees").symlink_to(T / "am-elsewhere")
hook_l = r_link / ".git" / "hooks" / "pre-commit"
hook_l.write_text("#!/bin/sh\nexit 1\n")
hook_l.chmod(0o755)
code, said = run_cli(str(r_link))
check(code == 1 and "commit failed" in said and not branch_am(r_link)[1] and not list((T / "am-elsewhere").iterdir()),
      f"a linked worktrees folder: the failed repair leaves nothing there [{said}]")

# GIT_DIR in the caller's environment (a hook's) names no other repo
r_env, r_other = mkrepo("gh-env", GH_OLD), mkrepo("gh-other", GH_OLD)
other_was = real_git(r_other, "for-each-ref").stdout
os.environ["GIT_DIR"] = str(r_other / ".git")
try:
    code, said = run_cli(str(r_env))
finally:
    del os.environ["GIT_DIR"]
check(code == 0 and branch_am(r_env)[0] is not None and real_git(r_other, "for-each-ref").stdout == other_was,
      f"GIT_DIR set to another repo: the repair is in the one named [{said}]")

# Two live reads, the first of `hold` alone: both regexes pass, yet a merge stands before the read that counts
HOLD_READ = CURL_TPL[CURL_TPL.index('            if api "https://api.github.com/repos/$REPO/issues/$NUMBER/labels"'):]
HOLD_READ = HOLD_READ[:HOLD_READ.index("            fi\n") + len("            fi\n")]
two_reads = CURL_TPL.replace(HOLD_READ, HOLD_READ.replace(' or .name? == "lander-hold"', "")).replace(
    "            merge_at_head || true\n            err=", "            merge_at_head || true\n" + HOLD_READ + "            err=")
r_reads = mkrepo("curl-two-reads", two_reads)
code, said = run_cli(str(r_reads))
patched, bs = branch_am(r_reads)
check(two_reads.count("/labels") == 2 and common.reads_lander_hold(two_reads) and code == 0 and "committed on" in said
      and patched is not None and patched.count('.name? == "hold" or .name? == "lander-hold"') == 2,
      f"a first live read of hold alone is repaired, not called done [{said}]")

# A worktree another call put at the path since the check, and an older registration whose folder is gone, both stay
def standing(name, before_add):
    r = mkrepo(name, GH_OLD)
    at = r.resolve() / ".claude" / "worktrees" / "automerge-lander-hold"
    def put():
        real_git(r, "worktree", "add", "-q", "-b", "claude/other/x", str(at), "main")
        (at / "theirs.txt").write_text("kept\n")
    real_group = gr.git_group
    def add_git(repo, *args, **k):
        put()
        return real_group(repo, *args, **k)
    if before_add:
        gr.git_group = add_git
    else:
        put()
        at.rename(r / "moved-away")
    try:
        code, said = run_cli(str(r))
    finally:
        gr.git_group = real_group
    listed = f"worktree {at}\n" in real_git(r, "worktree", "list", "--porcelain").stdout
    mine = [b for b in branch_am(r)[1] if b != "claude/other/x"]
    why = "worktree add failed" if before_add else "whose folder is gone"
    return code == 1 and why in said and listed and not mine, (at / "theirs.txt").is_file(), said
ok, kept, said = standing("gh-taken", True)
check(ok and kept, f"a worktree another call made meanwhile stays, its untracked file too [{said}]")
ok, _, said = standing("gh-gone", False)
check(ok, f"an older registration whose folder is gone stays registered [{said}]")
code, said = run_cli(str(T / "am-repos" / "gh-gone"), "--dry-run")
check(code == 1 and "whose folder is gone" in said, f"...and a dry run answers as the real one [{said}]")

# One bad repo is a refusal of its own: the batch goes on, and a call timed out midway leaves nothing
r_slow, r_next = mkrepo("gh-slow", GH_OLD), mkrepo("gh-next", GH_OLD)
hook_s = r_slow / ".git" / "hooks" / "pre-commit"   # git's child goes on writing in the folder unless it ends too
hook_s.write_text("#!/bin/sh\ni=0\nwhile [ $i -lt 400 ]; do i=$((i+1)); echo x > w$i; sleep 0.02; done\n")
hook_s.chmod(0o755)
slow_group = gr.git_group
def slow_git(repo, *args, **k):   # the short limit is the slow repo's commit's alone
    gr.GIT_SECONDS = 2 if "commit" in args and r_slow.name in str(repo) else 120
    return slow_group(repo, *args, **k)
gr.git_group = slow_git
try:
    code, said = run_cli(str(r_slow), str(r_next))
finally:
    gr.git_group, gr.GIT_SECONDS = slow_group, 120
check(code == 1 and "gh-slow: refused — TimeoutExpired" in said and "gh-next: committed on" in said
      and not branch_am(r_slow)[1] and not (r_slow / ".claude" / "worktrees" / "automerge-lander-hold").exists(),
      f"a git call timed out: that repo refused and cleaned up, the next one done [{said}]")
r_latin = mkrepo("gh-latin", GH_OLD)
(r_latin / common.AUTOMERGE_YML).write_bytes(b"# caf\xe9\n" + GH_OLD.encode())
real_git(r_latin, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "latin-1")
code, said = run_cli(str(r_latin), str(r_next))
check(code == 1 and "gh-latin: refused — UnicodeDecodeError" in said and "gh-next: already on branch" in said,
      f"a workflow that is not UTF-8: refused, the next repo still tried [{said}]")

# Neither does a path that will not resolve (RuntimeError; a link loop need not raise from Python 3.13 on)
loop = T / "am-repos" / "gh-loop"
loop.symlink_to(loop)
code, said = run_cli("~qz-no-such-user/x", str(loop), str(r_next))
check(code == 1 and "x: refused — RuntimeError" in said and "gh-loop" in said and "gh-next: already on branch" in said,
      f"an unknown home and a link loop: each refused, the next repo still tried [{said}]")

# Another call's repair, made between this one's check and its own branch, is left alone
r_race = mkrepo("gh-race", GH_OLD)
inner = []
def race_git(repo, *args, **kwargs):
    if args[:2] == ("branch", "--no-track") and not inner:
        inner.append(None)
        inner[0] = gr.automerge_lander_hold(str(r_race))
    return real_git(repo, *args, **kwargs)
gr.git = race_git
code, said = run_cli(str(r_race))
gr.git = real_git
patched, bs = branch_am(r_race)
check(inner[0][0] and code == 1 and "branch failed" in said and patched is not None and common.reads_lander_hold(patched)
      and (r_race / ".claude" / "worktrees" / "automerge-lander-hold").is_dir(),
      f"a repair another call finished meanwhile stays [{said}]")

# CRLF: a repair would rewrite every line
r_crlf = mkrepo("gh-crlf", GH_OLD)
(r_crlf / common.AUTOMERGE_YML).write_bytes(GH_OLD.replace("\n", "\r\n").encode())
real_git(r_crlf, "-c", "core.autocrlf=false", "add", "-A")
real_git(r_crlf, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "crlf")
code, said = run_cli(str(r_crlf))
check(code == 1 and "CRLF" in said and not branch_am(r_crlf)[1], f"a CRLF workflow: refused [{said}]")

# GitHub switched off: a real run cannot refresh origin/main, so it refuses; a dry run reads what is here
r_off = mkrepo("gh-off", GH_OLD, "https://github.com/o/gh-off.git")
real_git(r_off, "update-ref", "refs/remotes/origin/main", "HEAD")
code, said = run_cli(str(r_off))
check(code == 1 and "CLAUDE_HOOK_NO_GITHUB" in said and not branch_am(r_off)[1], f"no GitHub: a real run refuses [{said}]")
code, said = run_cli(str(r_off), "--dry-run")
check(code == 0 and "would patch" in said, f"no GitHub: a dry run still reads [{said}]")

# An origin no slug reads from, on a path the registry does not know, could be a confidential repo: closed
for url in ("github-work:o/sec.git", "ssh://ssh.github.com:443/o/sec.git"):
    r_alias = mkrepo("gh-alias-" + str(len(url)), GH_OLD, url)
    code, said = run_cli(str(r_alias), "--dry-run")
    check(code == 1 and "fails closed" in said, f"an origin that names no slug: refused [{said}]")

# ...nor does an open registry key it is cloned under vouch for it, where that entry is on GitHub
r_named = mkrepo("gh-live", GH_OLD, "github-work:o/sec.git")
code, said = run_cli(str(r_named), "--dry-run")
check(code == 1 and "fails closed" in said, f"an origin that names no slug, in a folder named as an open repo: refused [{said}]")

# get-url answers with the login's rewrites applied, which can hide the name: the configured address still names it
r_rewrite = mkrepo("curl-live", GH_OLD, "https://github.com/o/conf-film.git")
def rewritten_git(repo, *args, **kwargs):
    if args[:2] == ("remote", "get-url"):
        return subprocess.CompletedProcess(args, 0, "git@github-work:o/conf-film.git\n", "")
    return real_git(repo, *args, **kwargs)
gr.git = rewritten_git
code, said = run_cli(str(r_rewrite), "--dry-run")
gr.git = real_git
check(code == 1 and "confidential scope" in said, f"a rewritten origin is judged by the address configured [{said}]")

# HOLD reading `hold` alone is repaired, whatever else in the payload names lander-hold
lone_lines = before_lander_hold(GH_TPL).splitlines()
hold_line = next(ln for ln in GH_TPL.splitlines() if ln.lstrip().startswith("HOLD:"))
lone_hold = next(ln for ln in lone_lines if ln.lstrip().startswith("HOLD:"))
beside = lone_hold.replace("HOLD:", "NAMED:", 1).replace("'hold'", "'lander-hold'")
hold_if = GH_TPL.replace(hold_line, beside + "\n" + lone_hold, 1)
r_if = mkrepo("gh-hold-if", hold_if)
code, said = run_cli(str(r_if))
patched, _ = branch_am(r_if)
check(lone_hold != hold_line and common.reads_lander_hold(hold_if) and code == 0 and "committed on" in said
      and patched is not None and hold_line in patched,
      f"lander-hold read beside HOLD, not in it: repaired, not called done [{said}]")
# ...and where HOLD's own spelling is unknown, a variable whose name only ends in HOLD never stands in for it
odd = lone_hold.replace("'hold')", "'hold') && 'true' || 'false'")
r_odd = mkrepo("gh-hold-odd", hold_if.replace(lone_hold, odd).replace("NAMED:", "LANDER_HOLD:"))
code, said = run_cli(str(r_odd))
check(odd != lone_hold and code == 1 and "unrecognised HOLD" in said,
      f"an unknown HOLD spelling beside LANDER_HOLD: refused [{said}]")

# A hook that prints a byte that is no UTF-8 undoes no commit, and another branch's such workflow blocks no repair
r_byte = mkrepo("gh-byte", GH_OLD)
real_git(r_byte, "checkout", "-q", "-b", "claude/x/y")
(r_byte / common.AUTOMERGE_YML).write_bytes(b"# caf\xe9\n" + GH_OLD.encode())
real_git(r_byte, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "latin-1")
real_git(r_byte, "checkout", "-q", "main")
hook_b = r_byte / ".git" / "hooks" / "pre-commit"
hook_b.write_text("#!/bin/sh\nprintf 'caf\\351\\n' >&2\n")
hook_b.chmod(0o755)
code, said = run_cli(str(r_byte))
check(code == 0 and "committed on" in said and len(branch_am(r_byte)[1]) == 2,
      f"a hook's and another branch's bytes that are no UTF-8: the repair stands [{said}]")

# A confidential repo whose GitHub remote is not called origin, and one whose folder only shares an entry's name
r_up = mkrepo("gh-up", GH_OLD)
real_git(r_up, "remote", "add", "upstream", "https://github.com/o/conf-film.git")
code, said = run_cli(str(r_up), "--dry-run")
check(code == 1 and "confidential scope" in said, f"a remote of another name names a confidential repo: refused [{said}]")
# ...and a second remote that reads vouches for no origin that names nothing
r_two = mkrepo("gh-two-remotes", GH_OLD, "github-work:o/conf-film.git")
real_git(r_two, "remote", "add", "upstream", "https://github.com/public/template.git")
code, said = run_cli(str(r_two), "--dry-run")
check(code == 1 and "fails closed" in said, f"an alias origin beside a public upstream: refused [{said}]")
bare_reg = json.loads(reg_file.read_text())
bare_reg["repos"]["qz-local"] = {}
(T / "am-bare.json").write_text(json.dumps(bare_reg))
os.environ["CLAUDE_REPOS_JSON"] = str(T / "am-bare.json")
r_bare = mkrepo("elsewhere/qz-local", GH_OLD, "github-work:o/conf-film.git")
code, said = run_cli(str(r_bare), "--dry-run")
os.environ["CLAUDE_REPOS_JSON"] = str(reg_file)
check(code == 1 and "fails closed" in said, f"a folder that only shares an entry's name vouches for nothing [{said}]")

# A target given as `.` is still named
was_cwd = os.getcwd()
os.chdir(r_up)
try:
    code, said = run_cli(".", "--dry-run")
finally:
    os.chdir(was_cwd)
check(code == 1 and "gh-up: repo is in a confidential scope" in said, f"a refusal of `.` names the repo [{said}]")

# A hook's daemon in a session of its own holds git's pipes: the time limit still ends the call
r_daemon = mkrepo("gh-daemon", GH_OLD)
(T / "am-daemon.py").write_text("import subprocess\nsubprocess.Popen(['sleep', '40'], start_new_session=True)\n")
hook_d = r_daemon / ".git" / "hooks" / "pre-commit"
hook_d.write_text(f"#!/bin/sh\nexec '{sys.executable}' '{T / 'am-daemon.py'}'\n")
hook_d.chmod(0o755)
real_group = gr.git_group
def daemon_git(repo, *args, **k):   # the short limit is the commit's alone
    gr.GIT_SECONDS = 2 if "commit" in args else 120
    return real_group(repo, *args, **k)
gr.git_group, t0 = daemon_git, time.monotonic()
try:
    code, said = run_cli(str(r_daemon))
finally:
    gr.git_group, gr.GIT_SECONDS = real_group, 120
took = time.monotonic() - t0
check(code == 1 and "TimeoutExpired" in said and not branch_am(r_daemon)[1] and took < 30,
      f"a daemon holding the pipes: the call ends at its limit and is taken back [{took:.0f} s: {said}]")

# GIT_DIR names no other repo to the create road's reads of main either
r_tpl = mkrepo("gh-reader", GH_TPL)
os.environ["GIT_DIR"] = str(r_named / ".git")
try:
    read_am = gr.main_reader(r_tpl)(common.AUTOMERGE_YML)
finally:
    del os.environ["GIT_DIR"]
check(read_am == GH_TPL, "GIT_DIR set to another repo: main_reader reads the one it was given")

# The create road needs the registry this file loaded with: without it, the message and no traceback
was_reg, was_argv, gr.REGISTRY = gr.REGISTRY, sys.argv, None
sys.argv = ["github-repo", str(r_daemon), "--dry-run"]
try:
    gr.main()
    said = "no exit"
except SystemExit as e:
    said = str(e)
finally:
    gr.REGISTRY, sys.argv = was_reg, was_argv
check("no registry" in said, f"the create road without a registry says so [{said}]")

# A linked worktree's repair goes under the main checkout, as the docstring says
r_main = mkrepo("gh-linked", GH_OLD)
linked = r_main / ".claude" / "worktrees" / "x"
real_git(r_main, "worktree", "add", "-q", "--detach", str(linked))
code, said = run_cli(str(linked))
check(code == 0 and (r_main / ".claude" / "worktrees" / "automerge-lander-hold").is_dir() and not (linked / ".claude").exists(),
      f"run on a linked worktree: the repair is under the main checkout [{said}]")

# A guarded repo by group/child key, by slug in a clone of another name, and with a guard list that does not read
guard_file = T / "am-guard.json"
guard_file.write_text(json.dumps({"repos": {"clients/qz-hidden": {"github": "o/qz-hidden"}},
                                  "guarded": ["clients/qz-hidden", "o/qz-slug"]}))
os.environ["CLAUDE_REPOS_JSON"] = str(guard_file)
r_child = mkrepo("clients/qz-hidden", GH_OLD)
r_slug = mkrepo("gh-other-name", GH_OLD, "https://github.com/o/qz-slug.git")
r_open = mkrepo("gh-unguarded", GH_OLD)
for label, r in (("a group/child key", r_child), ("a slug, cloned under another name", r_slug)):
    code, said = run_cli(str(r), "--dry-run")
    check(code == 1 and "guarded repo" in said, f"guarded by {label}: refused [{said}]")
code, said = run_cli(str(r_open), "--dry-run")
check(code == 0 and "would patch" in said, f"the same registry's open repo: patched [{said}]")
real_guard = common._read_guarded_config
common._read_guarded_config = lambda: ([], True)
code, said = run_cli(str(r_open), "--dry-run")
common._read_guarded_config = real_guard
check(code == 1 and "guarded repo" in said, f"a guard list that does not read: refused [{said}]")
real_action = common.repo_action_guard
del common.repo_action_guard
code, said = run_cli(str(r_open), "--dry-run")
common.repo_action_guard = real_action
check(code == 1 and "core predates repo_action_guard" in said, f"a core without the action guard: refused in words [{said}]")
real_reader, gr.reads_lander_hold = gr.reads_lander_hold, None
code, said = run_cli(str(r_open), "--dry-run")
gr.reads_lander_hold = real_reader
check(code == 1 and "an older regatta core lacks it" in said, f"an older core without the reader: refused, no crash [{said}]")

# A host named after a confidential scope (scope-host-names): the repair's branch and commit carry a stand-in
scoped = json.loads(guard_file.read_text())
guard_file.write_text(json.dumps(dict(scoped, scopes={"zeta": {"confidential": True, "repos": []}})))
real_host, common._host = common._host, "zeta-agent"
far = "t@" + "zeta-agent.tail.test"   # built, never one address: the publish gate reads this file
def repaired(name):
    """(exit, what it said, the branch, its commit raw) of a repair in a repo whose own address names the host."""
    r = mkrepo(name, GH_OLD)
    for k, v in (("user.name", "t"), ("user.email", far)):
        real_git(r, "config", k, v)
    code, said = run_cli(str(r))
    bs = branch_am(r)[1]
    return code, said, bs, real_git(r, "cat-file", "commit", bs[0]).stdout if bs else ""
code, said, bs, raw = repaired("gh-host-word")
check(code == 0 and len(bs) == 1 and bs[0].split("/")[1] == "node-" + common.own_mark("zeta-agent")
      and "author node <node@node>" in raw and "committer node <node@node>" in raw and "zeta" not in bs[0] + raw,
      f"a host named after a confidential scope: a marked stand-in in the branch, none of its name in the commit [{said}]")
real_names = common.outbound_names
common.outbound_names = lambda repo, own=False: (None, {}, "the scope registry cannot be read")
code, said, bs, _ = repaired("gh-host-torn")
check(code == 1 and "no branch can be named: the scope registry cannot be read" in said and not bs,
      f"no host word can be told: refused, no branch [{said}]")
del common.outbound_names
try:
    code, said, bs, raw = repaired("gh-host-old-core")
finally:
    common.outbound_names, common._host = real_names, real_host
    guard_file.write_text(json.dumps(scoped))
check(code == 0 and bs[0].startswith("claude/zeta-agent/") and far in raw,
      f"a core from before the rule: the host's own name and git's own identity, no crash [{said}]")

torn_file = T / "am-torn.json"
torn_file.write_text('{"repos": {"gh-old": {}}, "scopes": <<<<<<< HEAD\n')
os.environ["CLAUDE_REPOS_JSON"] = str(torn_file)
r_torn = mkrepo("torn-repo", GH_OLD)
code, said = run_cli(str(r_torn))
_, bs = branch_am(r_torn)
check(code == 1 and "fails closed" in said and not bs,
      f"torn scope registry: fails closed, no branch [{said}]")
sys.exit(1 if fails else 0)
EOF


echo "repos --branches: the fence (knowledge-layers S4, names-open S1)"
# Confidential scope `node` (repos: sec, node-knowledge, clients/alpha, guarded child clients/hidden)
# and open scope `pub` (repo open), each with an idle claude/* branch, under a scratch HOME; no origin.
(
  export HOME="$T/fh" REGATTA_CONFIG="$T/fh-cfg" PJ="$T/fh/projects" CLAUDE_HOOK_NO_GITHUB=1 CLAUDE_REPOS_JSON="$T/fence.json"
  mkdir -p "$T/fh-cfg/regatta"
  printf '{"repos": {"sec": {}, "node-knowledge": {}, "clients/alpha": {}, "clients/hidden": {}, "open": {}},\n "guarded": ["clients/hidden"],\n "scopes": {"node": {"file": "n", "repos": ["sec", "node-knowledge", "clients/alpha", "clients/hidden"], "confidential": true},\n  "pub": {"file": "p", "repos": ["open"]}}}\n' > "$CLAUDE_REPOS_JSON"
  for r in sec node-knowledge clients/alpha clients/hidden open; do
    slug="${r//\//-}"
    g() { GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$PJ/$r" -c user.name=t -c user.email=t@t "$@"; }
    mkdir -p "$PJ/$r"; git -C "$PJ/$r" init -q -b main; g commit -q --allow-empty -m init
    g checkout -q -b "claude/h/2026-01-01-${slug}-PLUMTOPIC"; echo x > "$PJ/$r/f-${slug}.txt"; g add -A; g commit -q -m "$slug work"; g checkout -q main
  done
  # Add content artifacts to sec (seed task quote, worktree, autofinished log) to prove they stay withheld
  gsec() { GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$PJ/sec" -c user.name=t -c user.email=t@t "$@"; }
  gsec checkout -q -b "claude/h/2026-01-01-sec-SEEDQUOTE"
  mkdir -p "$PJ/sec/docs/handoff"
  printf '# Seed\nTask: secret quote never shown\n' > "$PJ/sec/docs/handoff/2026-01-01-sec-SEEDQUOTE.md"
  gsec add -A; gsec commit -q -m "Seed: sec-SEEDQUOTE"; gsec checkout -q main
  gsec worktree add -q "$PJ/sec/.claude/worktrees/sec-wt" "claude/h/2026-01-01-sec-PLUMTOPIC"
  mkdir -p "$PJ/sec/.git/claude"
  af_ts=$(python3 -c 'import datetime; print((datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))')
  printf '%s launched claude/h/2026-01-01-sec-PLUMTOPIC #99\n' "$af_ts" > "$PJ/sec/.git/claude/autofinished"
  f=0
  ck() { if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; f=1; fi; }
  out=$("$B/repos" --branches)
  ck "$(echo "$out" | grep -c "^sec — a confidential scope's repo, 2 idle claude/\* branches")" "1" \
    "no --scope: permitted confidential repo is named with its counts"
  ck "$(echo "$out" | grep -c "claude/h/2026-01-01-sec-PLUMTOPIC (")" "1" \
    "  and lists its full idle branch with age"
  ck "$(echo "$out" | grep -c "^node-knowledge — a confidential scope's repo, 1 idle") $(echo "$out" | grep -c "node-knowledge-PLUMTOPIC")" "1 1" \
    "  label-bearing confidential repo name and branch show (D1-A)"
  ck "$(echo "$out" | grep -c "^clients/alpha — a confidential scope's repo, 1 idle") $(echo "$out" | grep -c "clients-alpha-PLUMTOPIC")" "1 1" \
    "  allowed sibling beside guarded child shows"
  ck "$(echo "$out" | grep -c "^clients/hidden — a confidential scope's repo, 1 idle claude/\* branches") $(echo "$out" | grep -c 'claude/h/2026-01-01-clients-hidden-PLUMTOPIC (')" "1 1" \
    "  guard-listed child key prints its full name and branch (names-open S19)"
  out_sec=$("$B/repos" --branches "$PJ/sec")
  ck "$(echo "$out_sec" | grep -c 'secret quote\|sec-wt\|autofinished\|#99\|1 file\|SEEDQUOTE\.md')" "0" \
    "  withholds task quotes, worktree paths, autofinish lines, PRs, file counts and descendant paths"
  ck "$(echo "$out" | grep -c 'open-PLUMTOPIC')" "1" "  the open repo's branch listed as before"
  out=$("$B/repos" --branches --scope node)
  ck "$(echo "$out" | grep -c 'sec-PLUMTOPIC') $(echo "$out" | grep -c 'open-PLUMTOPIC\|confidential') $(echo "$out" | grep -c 'autofinished') $(echo "$out" | grep -c '#99')" "2 0 1 1" \
    "--scope node: its own branches and autofinished #99 shown, nothing else"
  out=$("$B/repos" --branches --scope pub "$PJ/sec" "$PJ/open")
  ck "$(echo "$out" | grep -c 'open-PLUMTOPIC') $(echo "$out" | grep -c 'sec\|confidential')" "1 0" "--scope pub, checkouts named: the confidential one left out, not even counted"
  out=$("$B/repos" --branches --classify "$PJ/sec")
  ck "$(echo "$out" | grep -c '^sec — ') $(echo "$out" | grep -c 'sec-PLUMTOPIC') $(echo "$out" | grep -c 'C[1-6]\|secret quote\|sec-wt\|autofinished')" "1 1 0" \
    "--classify: permitted confidential checkout shows name and branches, withholds C1-C6 and contents"
  # guarded-draw: a parked branch is listed whatever its tip's age (the survey skips one under a day old)
  git -C "$PJ/open" checkout -q -b claude/h/2026-01-02-open-YOUNGPARK
  git -C "$PJ/open" -c user.name=t -c user.email=t@t commit -q --allow-empty -m "the park's own commit"; git -C "$PJ/open" checkout -q main
  cat > "$T/parked-dq" <<'DQ'
#!/usr/bin/env python3
import json, sys, time
assert sys.argv[1:] == ["list", "--all", "--json"], sys.argv
t = int(time.time())
def e(repo, topic, state="parked", **park):
    return {"repo": repo, "branch": "claude/h/2026-01-02-" + topic, "state": state, "job_id": "j", "park": park or None}
print(json.dumps({"bad_stores": [], "entries": [
    e("open", "open-YOUNGPARK", reason="open for the owner:\n docs/x.md D1", code="ask", at=t - 7200),
    e("open", "open-NOREASON"), e("open", "open-QUEUED", state="queued"), e("elsewhere", "OTHERREPO", reason="not here", at=t),
    e("sec", "sec-HELD", reason="its secret quote", code="ask", at=t), e("clients/hidden", "hidden-HELD", reason="its secret quote", at=t)]}))
DQ
  chmod +x "$T/parked-dq"
  out=$("$B/repos" --branches)
  ck "$(echo "$out" | grep -c 'YOUNGPARK')" "0" "a branch under a day old, no park: left out by the survey, as before"
  out=$(SYNC_DISPATCH_QUEUE="$T/parked-dq" "$B/repos" --branches)
  want="  parked (2) — dispatch's queue holds the job until its wake or a person's word:
    claude/h/2026-01-02-open-NOREASON — no reason recorded
    claude/h/2026-01-02-open-YOUNGPARK — open for the owner: docs/x.md D1 (2 h)"
  ck "$(echo "$out" | grep -A2 "^  parked (")" "$want" \
    "a parked branch is listed with its park reason, its young tip or an absent ref no bar"
  ck "$(echo "$out" | grep -c 'open-QUEUED\|OTHERREPO')" "0" "  a queued entry and another repo's are no parked branch of this one"
  ck "$(echo "$out" | grep -A1 '^  fenced, parked (1):' | grep -c 'claude/h/2026-01-02-sec-HELD') $(echo "$out" | grep -c 'claude/h/2026-01-02-hidden-HELD') $(echo "$out" | grep -c 'secret quote')" "1 1 0" \
    "  confidential and guard-listed repos list full parked branches, park reasons withheld"
  git -C "$PJ/open" worktree add -q --detach "$T/open-wt" main
  ck "$(SYNC_DISPATCH_QUEUE="$T/parked-dq" "$B/repos" --branches "$T/open-wt" | grep -c 'open-YOUNGPARK — ')" "1" \
    "  a worktree's report asks for its main checkout's jobs"
  cat > "$T/spawn-dq" <<'DQ'
#!/usr/bin/env python3
import json
def e(topic, qid, **k):
    return dict({"repo": "open", "branch": "claude/h/2026-01-02-" + topic, "state": "parked", "qid": qid + ":open--x",
                 "park": {"reason": "why " + topic}}, **k)
print(json.dumps({"entries": [e("PLAIN", "fleet"), e("LOCALSTORE", "local=other"), e("SHAREDSTORE", "scope=ab12"),
                              e("CONFINED", "fleet", confined=True), e("SPAWNED", "fleet", spawn=True)]}))
DQ
  chmod +x "$T/spawn-dq"
  ck "$(SYNC_DISPATCH_QUEUE="$T/spawn-dq" "$B/repos" --branches "$PJ/open" | grep -A2 '^  parked (5)' | tail -2)" \
    "    claude/h/2026-01-02-PLAIN — why PLAIN
    4 asked from a confidential scope: counted, not listed" "  a job a confidential scope asked for in an open repo is counted, its topic and reason withheld"
  ck "$(SYNC_DISPATCH_QUEUE="$T/spawn-dq" "$B/repos" --branches "$PJ/open" | grep -c 'LOCALSTORE\|SHAREDSTORE\|CONFINED\|SPAWNED')" "0" "    none of them named"
  cat > "$T/scope-asked.py" <<'PY'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("repos_cli", sys.argv[1]); s = importlib.util.spec_from_loader("repos_cli", l)
m = importlib.util.module_from_spec(s); l.exec_module(m)
own = "scope=" + m.common.scope_marker("my scope")[len(m.common.SCOPE_MARK):]
print(*[m.scope_asked({"qid": q + ":r--x"}, "my scope") for q in ("fleet", "local=my_scope", own, "local=other", "scope=ab12")])
PY
  ck "$(python3 "$T/scope-asked.py" "$B/repos" 2>&1)" "False False False True True" "    a scope's own report lists its own store's jobs, never another scope's"
  cat > "$T/torn-dq" <<'DQ'
#!/usr/bin/env python3
print('{"entries": [], "bad_stores": [], "unreadable": true, "why": ["local=clients: /x/queue-local/clients/hidden--SECRETTOPIC.json does not parse"]}')
DQ
  chmod +x "$T/torn-dq"
  out=$(SYNC_DISPATCH_QUEUE="$T/torn-dq" "$B/repos" --branches)
  ck "$(echo "$out" | grep -c '^parked branches may be missing above: ') $(echo "$out" | grep -c 'SECRETTOPIC\|local=\|queue-local')" "1 0" \
    "  a store that does not read is said with no word of its own: it names what the report withholds"
  printf '#!/bin/sh\nexit 4\n' > "$T/dead-dq"; chmod +x "$T/dead-dq"
  out=$(SYNC_DISPATCH_QUEUE="$T/dead-dq" "$B/repos" --branches "$PJ/open"); rc=$?
  ck "$rc $(echo "$out" | grep -c '^parked branches may be missing above: ') $(echo "$out" | grep -c 'open-PLUMTOPIC')" "0 1 1" \
    "  a queue that gives no answer is said, the survey still printed"
  # Dangling regatta/guarded link does not hide display names or branches (names-open S19)
  ln -s "$T/no-such-guard" "$T/fh-cfg/regatta/guarded"
  out=$("$B/repos" --branches)
  ck "$(echo "$out" | grep -c "^sec — a confidential scope's repo, ") $(echo "$out" | grep -c "^clients/hidden — a confidential scope's repo, ") $(echo "$out" | grep -c 'sec-PLUMTOPIC') $(echo "$out" | grep -c 'secret quote\|sec-wt')" "1 1 1 0" \
    "dangling regatta/guarded link: names and branches stay shown while contents stay fenced"
  rm -f "$T/fh-cfg/regatta/guarded"
  # Torn registry keeps contents fenced and still prints idle branches even without a repo label
  printf '{torn' > "$T/torn-fence.json"
  out=$(CLAUDE_REPOS_JSON="$T/torn-fence.json" "$B/repos" --branches "$PJ/sec")
  ck "$(echo "$out" | grep -c "^a repo — not judged, the registry does not read, 2 idle") $(echo "$out" | grep -c 'claude/h/2026-01-01-sec-PLUMTOPIC (') $(echo "$out" | grep -c '^sec — \|1 file\|secret quote')" "1 1 0" \
    "torn registry: anonymous repo header, idle branches still listed, contents withheld"
  # One malformed scope (valid JSON the core reads as torn): every clone still reported fenced, with known repo labels and branches
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); next(s for s in d["scopes"].values() if s.get("confidential"))["repos"]="sec"; json.dump(d, open(sys.argv[2],"w"))' "$T/fence.json" "$T/bad-scope.json"
  out=$(CLAUDE_REPOS_JSON="$T/bad-scope.json" "$B/repos" --branches); rc=$?
  ck "$(printf '%s\n' "$out" | grep -c '^open — not judged, the registry does not read, ') $(printf '%s\n' "$out" | grep -c "a confidential scope's repo")" "1 0" \
    "a malformed scope: no repo is called a confidential scope's, since nothing judged it"
  ck "$rc $(printf '%s\n' "$out" | grep -c " — not judged, the registry does not read, ") $(printf '%s\n' "$out" | grep -c 'sec-PLUMTOPIC') $(printf '%s\n' "$out" | grep -c 'secret quote')" "0 $("$B/repos" --branches | grep -c 'idle claude/\* branches\|^open$') 1 0" \
    "a malformed scope, no paths: every clone fenced with known repo names and branches, contents withheld"
  # `..` after a link: the link is followed first, as the kernel does
  mkdir -p "$T/lnk/out/dir" "$T/lnk/in"; ln -s "$T/lnk/out/dir" "$T/lnk/in/link"
  git init -q -b main "$T/lnk/in/x"; mkdir "$T/lnk/out/x"
  out=$(cd "$T/lnk/in" && "$B/repos" --branches link/../x)
  ck "$(printf '%s\n' "$out" | grep -c 'not a git checkout')" "1" "--branches link/../x: the link's own sibling, never the folder the text folds to"
  # The same spelling leading to a confidential repo is fenced as that repo, never printed in full
  ln -s "$PJ/open" "$T/lnk/in/lk"
  out=$(cd "$T/lnk/in" && "$B/repos" --branches lk/../sec)
  ck "$(printf '%s\n' "$out" | grep -c '^sec — a confidential') $(printf '%s\n' "$out" | grep -c 'sec-wt\|secret quote')" "1 0" \
    "--branches lk/../sec: a confidential repo behind a link stays fenced"
  # A removed cwd is no matter to absolute paths
  out=$(mkdir "$T/gone-cwd" && cd "$T/gone-cwd" && rmdir "$T/gone-cwd" && "$B/repos" --branches "$PJ/open" 2>&1); rc=$?
  ck "$rc $(printf '%s\n' "$out" | grep -c '^open$')" "0 1" "--branches from a removed folder, an absolute path: reported"
  # A registry that lost its repos: refused with no paths, never an empty report
  printf '{"scopes": {}}' > "$T/no-repos.json"
  out=$(CLAUDE_REPOS_JSON="$T/no-repos.json" "$B/repos" --branches 2>&1); rc=$?
  ck "$rc $(printf '%s\n' "$out" | grep -c 'has no repos$')" "1 1" "a registry with no repos, no paths: exits 1"
  printf '{"scopes": {"n": {"file": "f", "repos": ["sec"], "confidential": true}}}' > "$T/no-repos.json"
  out=$(CLAUDE_REPOS_JSON="$T/no-repos.json" "$B/repos" --branches "$PJ/sec" 2>&1); rc=$?
  ck "$rc $(printf '%s\n' "$out" | grep -c 'has no repos$') $(printf '%s\n' "$out" | grep -c 'PLUMTOPIC')" "1 1 0" \
    "a registry with no repos, a path given: exits 1, the confidential repo never printed"
  # An unregistered clone below a confidential repo's worktree folder is not that repo: no repo label, branches still listed
  LIB="$PJ/sec/.claude/worktrees/t9/lib"; mkdir -p "$LIB"; git -C "$LIB" init -q -b main
  lg() { GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$LIB" -c user.name=t -c user.email=t@t "$@"; }
  lg commit -q --allow-empty -m init; lg checkout -q -b "claude/h/2026-01-01-libtopic"; lg commit -q --allow-empty -m work; lg checkout -q main
  out=$("$B/repos" --branches "$LIB")
  ck "$(printf '%s\n' "$out" | grep -c "^a confidential scope's repo, 1 idle") $(printf '%s\n' "$out" | grep -c 'claude/h/2026-01-01-libtopic (') $(printf '%s\n' "$out" | grep -c '^sec\|t9')" "1 1 0" \
    "an unregistered clone below a worktree folder: no repo label, idle branch still listed"
  # Missing configured CLAUDE_REPOS_JSON keeps contents fenced on explicit paths and exits 1 without paths or with --scope
  out=$(CLAUDE_REPOS_JSON="$T/missing-fence.json" "$B/repos" --branches "$PJ/sec")
  ck "$(echo "$out" | grep -c "^a repo — not judged, the registry does not read, 2 idle") $(echo "$out" | grep -c 'claude/h/2026-01-01-sec-PLUMTOPIC (') $(echo "$out" | grep -c '^sec — \|1 file\|secret quote')" "1 1 0" \
    "missing CLAUDE_REPOS_JSON with explicit path: anonymous repo header, idle branches still listed, contents withheld"
  got=""
  for reg in missing-fence torn-fence bad-scope; do
    CLAUDE_REPOS_JSON="$T/$reg.json" "$B/repos" --branches "$PJ/open" > "$T/unread.out" 2> "$T/unread.err"; rc=$?
    got="$got$rc$(grep -c " — not judged, the registry does not read, " "$T/unread.out")$(grep -c "^repos: the registry .*$reg.json cannot be read" "$T/unread.err") "
  done
  ck "$got" "111 111 010 " "an unread registry with a path: fenced output, then exit 1 naming the registry; one malformed scope exits 0"
  out=$(CLAUDE_REPOS_JSON="$T/torn-fence.json" "$B/repos" --branches "$PJ/no-such-clone" 2>/dev/null)
  ck "$(printf '%s\n' "$out" | grep -c '^a repo (not judged): not a git checkout$') $(printf '%s\n' "$out" | grep -c "a confidential scope's repo")" "1 0" \
    "an unread registry: a missing checkout is not judged, never called a confidential scope's"
  CLAUDE_REPOS_JSON="$T/missing-fence.json" "$B/repos" --branches > "$T/miss.out" 2> "$T/miss.err"
  ck "$? $(grep -c 'cannot be read — No such file or directory' "$T/miss.err")" "1 1" \
    "missing CLAUDE_REPOS_JSON without paths: exits 1 with unreadable registry message"
  CLAUDE_REPOS_JSON="$T/missing-fence.json" "$B/repos" --branches --scope node > /dev/null 2> "$T/miss-sc.err"
  ck "$? $(grep -c 'cannot be read — No such file or directory, so no scope can be' "$T/miss-sc.err")" "1 1" \
    "missing CLAUDE_REPOS_JSON with --scope: exits 1 with unreadable registry message"
  # Non-checkout confidential descendant path stays anonymous
  mkdir -p "$PJ/sec/docs/secret-sub"
  out=$("$B/repos" --branches "$PJ/sec/docs/secret-sub")
  ck "$(echo "$out" | grep -c "^a confidential scope's repo: not a git checkout$") $(echo "$out" | grep -c 'secret-sub')" "1 0" \
    "non-checkout confidential descendant: anonymous not-a-git-checkout line"
  # Guarded symlink to external confidential repo checked before resolving symlinks, and external worktree hides worktree dir name
  EXT_G="$T/ext/open-looking"; EXT_S="$T/opt/client/extsec"
  for ep in "$EXT_G" "$EXT_S"; do
    mkdir -p "$ep"; git -C "$ep" init -q -b main
    GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$ep" -c user.name=t -c user.email=t@t commit -q --allow-empty -m init
    GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$ep" -c user.name=t -c user.email=t@t checkout -q -b "claude/h/2026-01-01-ext-topic"
    echo x > "$ep/f.txt"
    GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$ep" -c user.name=t -c user.email=t@t add -A
    GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$ep" -c user.name=t -c user.email=t@t commit -q -m work
    GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$ep" -c user.name=t -c user.email=t@t checkout -q main
  done
  WT_SUB=".claude/worktrees/secret-wt"
  git -C "$EXT_S" worktree add -q "$EXT_S/$WT_SUB" "claude/h/2026-01-01-ext-topic"
  ln -s "$EXT_G" "$T/ext-guard"
  printf 'ext-guard\n' > "$T/fh-cfg/regatta/guarded"
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"][sys.argv[2]]={}; d["repos"][sys.argv[3]]={}; d["scopes"]["node"]["repos"]+=[sys.argv[2],sys.argv[3]]; json.dump(d, open(sys.argv[1],"w"))' "$CLAUDE_REPOS_JSON" "$EXT_G" "$EXT_S"
  out=$("$B/repos" --branches "$T/ext-guard")
  ck "$(echo "$out" | grep -c "^open-looking — a confidential scope's repo, 1 idle") $(echo "$out" | grep -c 'claude/h/2026-01-01-ext-topic (')" "1 1" \
    "guarded symlink to confidential repo: names resolved registered repo and full branch"
  out=$("$B/repos" --branches "$EXT_S/$WT_SUB")
  ck "$(echo "$out" | grep -c "^extsec — a confidential scope's repo, 1 idle") $(echo "$out" | grep -c 'secret-wt')" "1 0" \
    "external confidential checkout passed via worktree: names repo, never worktree folder"
  # External confidential checkout registered under a symlinked parent (macOS /var -> /private/var shape)
  ln -s "$T/opt/client" "$T/sym-client"
  EXT_SYM="$T/sym-client/extsec"
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"].pop(sys.argv[2], None); d["repos"][sys.argv[3]]={}; d["scopes"]["node"]["repos"]=[sys.argv[3] if r==sys.argv[2] else r for r in d["scopes"]["node"]["repos"]]; json.dump(d, open(sys.argv[1],"w"))' "$CLAUDE_REPOS_JSON" "$EXT_S" "$EXT_SYM"
  out=$("$B/repos" --branches "$EXT_SYM/$WT_SUB")
  ck "$(echo "$out" | grep -c "^extsec — a confidential scope's repo, 1 idle") $(echo "$out" | grep -c 'secret-wt')" "1 0" \
    "external confidential checkout under symlinked parent: names repo via realpath match, never worktree folder"
  rm -f "$T/sym-client"
  # Direct fenced_line(Path('.')) from cwd inside guarded repo names repo and branch
  out_dot=$(cd "$PJ/clients/hidden" && python3 -c 'import importlib.machinery, importlib.util, pathlib, sys; spec=importlib.util.spec_from_loader("r", importlib.machinery.SourceFileLoader("r", sys.argv[1])); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); print(m.fenced_line(pathlib.Path(".")))' "$B/repos")
  ck "$(echo "$out_dot" | grep -c "^clients/hidden — a confidential scope's repo, 1 idle") $(echo "$out_dot" | grep -c 'claude/h/2026-01-01-clients-hidden-PLUMTOPIC (')" "1 1" \
    "fenced_line(Path('.')) inside guarded repo prints repo key and full branch"
  # A relative path is the cwd's: resolved from cwd to its registered key
  mkdir -p "$PJ/team/clients/hidden"; git -C "$PJ/team/clients/hidden" init -q -b main
  git -C "$PJ/team/clients/hidden" -c user.name=t -c user.email=t@t commit -q --allow-empty -m init
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["team/clients/hidden"]={}; json.dump(d, open(sys.argv[1],"w"))' "$CLAUDE_REPOS_JSON"
  out_rel=$(cd "$PJ/team" && python3 -c 'import importlib.machinery, importlib.util, pathlib, sys; spec=importlib.util.spec_from_loader("r", importlib.machinery.SourceFileLoader("r", sys.argv[1])); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); print(m.fenced_line(pathlib.Path("clients/hidden")))' "$B/repos")
  ck "$(echo "$out_rel" | grep -c "^team/clients/hidden — a confidential scope's repo")" "1" \
    "fenced_line(relative path) resolves from cwd, never as a key under the projects folder"
  # A fenced repo's groups never read as survey groups: aurora's quiet-week regex stays quiet on them
  out_q=$(python3 -c 'import importlib.machinery, importlib.util, pathlib, sys, types; spec=importlib.util.spec_from_loader("r", importlib.machinery.SourceFileLoader("r", sys.argv[1])); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); b=types.SimpleNamespace(name="claude/h/2026-01-01-x", when=0); m.branches.survey=lambda *a, **k: ([b], [b], [b]); print(m.fenced_line(pathlib.Path(sys.argv[2]), now=86400))' "$B/repos" "$PJ/sec")
  ck "$(printf '%s\n' "$out_q" | grep -c '^  fenced, probably launched (1):') $(printf '%s\n' "$out_q" | grep -cE '^    C[3-6] |^  probably launched \(')" "1 0" \
    "fenced_line's groups never match aurora weekly-run's quiet-week test"
  ck "$(printf '%s\n' "$out_q" | grep -c '^    claude/h/2026-01-01-x ') $(printf '%s\n' "$out_q" | grep -c 'claude/…/')" "3 0" \
    "fenced_line prints full branch names without host masking (names-open S19)"
  # No registry at all: an explicit path is refused as on main, never reported in full
  out_nr=$(CLAUDE_REPOS_JSON= "$B/repos" --branches "$PJ/sec" 2>&1); rc_nr=$?
  ck "$rc_nr $(printf '%s\n' "$out_nr" | grep -c '^repos: no registry') $(printf '%s\n' "$out_nr" | grep -c 'PLUMTOPIC')" "1 1 0" \
    "--branches <path> with no registry: refused, nothing reported"
  # A sibling worktree is named by its repo's key, never its own folder; an unregistered nested checkout has no repo label
  # yet still lists its idle branches, and a sibling worktree of a guard-listed repo is named by its main checkout's key
  git -C "$PJ/sec" worktree add -q --detach "$PJ/sec-scratch-wt" main
  mkdir -p "$PJ/sec/vendor/client-lib"; git -C "$PJ/sec/vendor/client-lib" init -q -b main
  gnest() { GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$PJ/sec/vendor/client-lib" -c user.name=t -c user.email=t@t "$@"; }
  gnest commit -q --allow-empty -m init
  gnest checkout -q -b "claude/h/2026-01-01-nested-topic"; echo x > "$PJ/sec/vendor/client-lib/f.txt"; gnest add -A; gnest commit -q -m work; gnest checkout -q main
  out_wt=$("$B/repos" --branches "$PJ/sec-scratch-wt" "$PJ/sec/vendor/client-lib")
  ck "$(printf '%s\n' "$out_wt" | grep -c "^sec — a confidential scope's repo, 2 idle") $(printf '%s\n' "$out_wt" | grep -c "^a confidential scope's repo, 1 idle") $(printf '%s\n' "$out_wt" | grep -c 'claude/h/2026-01-01-nested-topic (') $(printf '%s\n' "$out_wt" | grep -c "scratch-wt\|vendor\|client-lib")" "1 1 1 0" \
    "fenced: sibling worktree named by repo key; unregistered nested checkout omits repo label and lists idle branch"
  git -C "$PJ/clients/hidden" worktree add -q --detach "$PJ/open-wt" main
  out_gwt=$("$B/repos" --branches "$PJ/open-wt")
  ck "$(printf '%s\n' "$out_gwt" | grep -c "^clients/hidden — a confidential scope's repo, 1 idle") $(printf '%s\n' "$out_gwt" | grep -c 'claude/h/2026-01-01-clients-hidden-PLUMTOPIC (') $(printf '%s\n' "$out_gwt" | grep -c 'open-wt')" "1 1 0" \
    "fenced: sibling worktree of a guard-listed repo is named by its main checkout's key, never its worktree folder"
  # A registered sibling worktree whose main checkout is unregistered has no repo label for its main, yet still lists branches
  mkdir -p "$PJ/cfg-guard-main"; git -C "$PJ/cfg-guard-main" init -q -b main
  gcfg() { GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$PJ/cfg-guard-main" -c user.name=t -c user.email=t@t "$@"; }
  gcfg commit -q --allow-empty -m init
  gcfg checkout -q -b "claude/h/2026-01-01-cfg-guarded-topic"; echo x > "$PJ/cfg-guard-main/f.txt"; gcfg add -A; gcfg commit -q -m work; gcfg checkout -q main
  git -C "$PJ/cfg-guard-main" worktree add -q --detach "$PJ/open-looking-wt" main
  printf 'ext-guard\ncfg-guard-main\n' > "$T/fh-cfg/regatta/guarded"
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["open-looking-wt"]={}; d["scopes"]["node"]["repos"].append("open-looking-wt"); json.dump(d, open(sys.argv[1],"w"))' "$CLAUDE_REPOS_JSON"
  out_cwt=$("$B/repos" --branches "$PJ/open-looking-wt")
  ck "$(printf '%s\n' "$out_cwt" | grep -c "^a confidential scope's repo, 1 idle") $(printf '%s\n' "$out_cwt" | grep -c 'claude/h/2026-01-01-cfg-guarded-topic (') $(printf '%s\n' "$out_cwt" | grep -c 'open-looking-wt\|cfg-guard-main')" "1 1 0" \
    "fenced: sibling worktree whose main checkout is unregistered omits repo label and still lists idle branch"
  git -C "$PJ/cfg-guard-main" worktree remove --force "$PJ/open-looking-wt"; rm -rf "$PJ/cfg-guard-main"
  git -C "$PJ/clients/hidden" worktree remove --force "$PJ/open-wt"
  git -C "$PJ/sec" worktree remove --force "$PJ/sec-scratch-wt"; rm -rf "$PJ/sec/vendor"
  rm -f "$T/fh-cfg/regatta/guarded"
  # Direct Python callers: branch_report loads one registry snapshot when reg=None, honours passed reg without re-reading disk,
  # and fenced_line reads read_registry() once when reg_repos=None
  cat > "$T/direct_py.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, json, pathlib, sys
spec = importlib.util.spec_from_loader("r", importlib.machinery.SourceFileLoader("r", sys.argv[1]))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
sec = pathlib.Path(sys.argv[2])
reg = json.loads(pathlib.Path(sys.argv[3]).read_text())

# 1. branch_report(reg=None) reads one snapshot and names confidential repo and branches
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    m.branch_report([sec], fetch=False, fence=m.common.gather_fence())
out1 = buf.getvalue()

# 2. branch_report(reg=reg_with_guard) honours passed reg without re-reading disk, naming guard-listed repo identically
reg_g = dict(reg, guarded=list(reg.get("guarded") or []) + ["sec"])
reads2 = []
orig_read = m.common.read_registry
def count_read(*a, **k):
    reads2.append(1)
    return orig_read(*a, **k)
m.common.read_registry = count_read
try:
    buf2 = io.StringIO()
    with contextlib.redirect_stdout(buf2):
        m.branch_report([sec], fetch=False, fence=m.common.gather_fence(reg=reg_g), reg=reg_g)
    out2 = buf2.getvalue()
finally:
    m.common.read_registry = orig_read

# 3. fenced_line(sec) with default reg_repos=None performs one read_registry() call
snap0 = {"repos": {"open": {}}, "guarded": [], "scopes": reg["scopes"]}
snap1 = {"repos": {"open": {}, "sec": {}}, "guarded": ["sec"], "scopes": reg["scopes"]}
reads3 = []
def swap_read(*a, **k):
    reads3.append(1)
    return (snap0 if len(reads3) == 1 else snap1, False)
m.common.read_registry = swap_read
try:
    out3 = m.fenced_line(sec)
finally:
    m.common.read_registry = orig_read

# 4. branch_report(reg=…) whose registry has no `repos` mapping (absent or null) never falls back to a
#    disk read in fenced_line, omits repo label and still lists idle branches
reads4 = []
def count_read4(*a, **k):
    reads4.append(1)
    return orig_read(*a, **k)
m.common.read_registry = count_read4
out4 = []
try:
    for reg_nr in ({k: v for k, v in reg_g.items() if k != "repos"}, dict(reg_g, repos=None)):
        buf4 = io.StringIO()
        with contextlib.redirect_stdout(buf4):
            m.branch_report([sec], fetch=False, fence=m.common.gather_fence(reg=reg_g), reg=reg_nr)
        out4.append(buf4.getvalue())
finally:
    m.common.read_registry = orig_read
ok4 = len(reads4) == 0 and all(o.startswith("a confidential scope's repo, ") and "sec-PLUMTOPIC" in o for o in out4)

ok1 = out1.startswith("sec — a confidential scope's repo, ") and "sec-PLUMTOPIC" in out1
ok2 = len(reads2) == 0 and out2 == out1
ok3 = len(reads3) == 1 and out3.startswith("a confidential scope's repo, ") and "sec-PLUMTOPIC" in out3
print(ok1, ok2, ok3, ok4, len(reads2), len(reads3), len(reads4))
PY
  out_py=$(python3 "$T/direct_py.py" "$B/repos" "$PJ/sec" "$CLAUDE_REPOS_JSON")
  ck "$out_py" "True True True True 0 1 0" \
    "direct branch_report/fenced_line callers keep one snapshot and honour passed reg, a repos-less one included"
  "$B/repos" --branches --scope nope > /dev/null 2> "$T/fence.err"
  ck "$? $(cat "$T/fence.err")" "1 repos: no scope 'nope' in the registry" "an unknown scope: refused, one line"
  exit $f
) || fails=$((fails+1))

echo "repos --branches --classify: drop-eligible vs set-aside — archive would refuse (drop-set-aside)"
# A fixture repo with one archivable idle branch (carried by a sibling branch on disk) and one
# non-archivable idle branch (real work nowhere on main or another branch), plus a diverged local+origin
# branch whose local commit is carried but whose origin commit is not.
(
  export HOME="$T/ch" REGATTA_CONFIG="$T/ch-cfg" PJ="$T/ch/projects" CLAUDE_HOOK_NO_GITHUB=1 CLAUDE_REPOS_JSON="$T/classify.json"
  printf '{"repos": {"demo": {}}, "scopes": {"pub": {"file": "p", "repos": ["demo"]}}}\n' > "$CLAUDE_REPOS_JSON"
  R="$PJ/demo"; O="$T/ch-origin.git"
  git init -q --bare "$O"; mkdir -p "$R"; git -C "$R" init -q -b main; git -C "$R" remote add origin "$O"
  g() { local d="$1"; shift; GIT_COMMITTER_DATE="$d" GIT_AUTHOR_DATE="$d" git -C "$R" -c user.name=t -c user.email=t@t "$@"; }
  old="2026-01-01T00:00:00"; now="2026-11-10T00:00:00"
  printf 'line one\nline two\n' > "$R/shared.txt"
  printf 'A complete proposal\nAlready published in another document\n' > "$R/launched.md"
  g "$old" add -A; g "$old" commit -q -m init; g "$old" push -q origin main
  # 1. archivable C3: its added line is carried by a live sibling claude/* branch
  g "$old" checkout -q -b claude/h/2026-01-01-archivable main
  printf 'line one\nline two\ncarried line from archivable\n' > "$R/shared.txt"; g "$old" commit -qa -m "archivable work"
  g "$now" checkout -q -b claude/h/2026-11-10-carrier main
  printf 'line one\nline two\ncarried line from archivable\ncarried line from diverged\ncarrier extra line\n' > "$R/shared.txt"; g "$now" commit -qa -m "carrier work"
  # 2. non-archivable C6: real work nowhere on main or another branch
  g "$old" checkout -q -b claude/h/2026-01-01-unprovable main
  printf 'only on unprovable\n' > "$R/unprovable.txt"; g "$old" add -A; g "$old" commit -q -m "unprovable work"
  # 3. diverged local+origin: local tip is carried by carrier, origin tip has 1 extra uncarried line -> archive would refuse
  g "$old" checkout -q -b claude/h/2026-01-01-diverged main
  printf 'line one\nline two\ncarried line from diverged\nonly on origin diverged\n' > "$R/shared.txt"; g "$old" commit -qa -m "origin diverged"
  g "$old" push -q origin claude/h/2026-01-01-diverged
  g "$old" reset -q --hard main
  printf 'line one\nline two\ncarried line from diverged\n' > "$R/shared.txt"; g "$old" commit -qa -m "local carried"
  g "$old" checkout -q -b claude/h/2026-01-01-doc-moved main
  cp "$R/launched.md" "$R/moved.md"; g "$old" add -A; g "$old" commit -q -m "doc moved elsewhere"
  g "$old" checkout -q main
  git -C "$R" reflog expire --expire=all --all
  f=0
  ck() { if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; f=1; fi; }
  out=$("$B/repos" --branches --classify "$R")
  ck "$(echo "$out" | grep 'claude/h/2026-01-01-archivable' | grep -c 'archive would take it (not on main yet, but carried by claude/h/2026-11-10-carrier')" "1" \
    "archivable C3 branch: classify line says archive would take it"
  ck "$(echo "$out" | grep 'claude/h/2026-01-01-unprovable' | grep -c 'set aside — archive would refuse$')" "1" \
    "non-archivable C6 branch: classify line ends set aside — archive would refuse"
  ck "$(echo "$out" | grep 'claude/h/2026-01-01-diverged' | grep -c 'set aside — archive would refuse$')" "1" \
    "local tip carried, origin tip diverged: carried_hint checks every tip and refuses"
  ck "$(echo "$out" | grep 'C5 doc launched elsewhere.*claude/h/2026-01-01-doc-moved' | grep -c 'set aside — archive would refuse$')" "1" \
    "C5: a doc's lines elsewhere on main do not prove its changed path archivable"
  closed=$(python3 - "$B/../hooks" "$R" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import branches
repo = sys.argv[2]
b = branches.collect(repo)["claude/h/2026-01-01-unprovable"]
case, facts = branches.classify(repo, b, branches.target(repo, "main"), closed={b.name: (4, "2026-01-02")})
print(case, facts["archivable"], branches.classify_line(b, case, facts).endswith("set aside — archive would refuse"))
PY
)
  ck "$closed" "C4 False True" "C4: a closed PR cannot make an unproved branch drop-eligible"
  # verify survey+classify reuse: prove/probably are not re-run inside classify once survey probed the branch,
  # and carried() is called once per tip, never twice on the same tip
  counts=$(python3 - "$B/../hooks" "$R" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import branches
repo = sys.argv[2]
calls = {"prove": 0, "probably": 0, "carried": []}
orig_prove, orig_prob, orig_carried = branches.prove, branches.probably, branches.carried
def wrap_prove(*a, **kw): calls["prove"] += 1; return orig_prove(*a, **kw)
def wrap_prob(*a, **kw): calls["probably"] += 1; return orig_prob(*a, **kw)
def wrap_carried(r, name, tip, tgt, *a, **kw): calls["carried"].append((name, tip)); return orig_carried(r, name, tip, tgt, *a, **kw)
branches.prove, branches.probably, branches.carried = wrap_prove, wrap_prob, wrap_carried
_, maybe, pending = branches.survey(repo, prs={}, reaping=True)
n_prove, n_prob = calls["prove"], calls["probably"]
tgt = branches.target(repo, branches.main_branch(repo))
for b in maybe + pending:
    if not b.empty:
        branches.classify(repo, b, tgt)
dups = len(calls["carried"]) - len(set(calls["carried"]))
print(f"{calls['prove'] - n_prove} {calls['probably'] - n_prob} {dups}")
PY
)
  ck "$counts" "0 0 0" "classify reuses survey's prove/probably and runs carried() at most once per (branch, tip)"
  WT="$T/classify-wt"
  g "$old" worktree add -q "$WT" claude/h/2026-01-01-archivable
  # Direct classification and survey-backed classification must both account for a linked worktree.
  guards=$(python3 - "$B/../hooks" "$R" "$WT" <<'PY'
import json, os, pathlib, shutil, sys, time
from unittest import mock
sys.path.insert(0, sys.argv[1])
import branches
repo, wt = sys.argv[2], pathlib.Path(sys.argv[3])
name = "claude/h/2026-01-01-archivable"
tgt = branches.target(repo, "main")
def archivable():
    return branches.classify(repo, branches.collect(repo)[name], tgt)[1]["archivable"]
def surveyed_archivable():
    _, maybe, pending = branches.survey(repo, prs={}, reaping=True)
    b = next(b for b in maybe + pending if b.name == name)
    return branches.classify(repo, b, tgt)[1]["archivable"]
clean = archivable()
(wt / "untracked.txt").write_text("uncommitted work\n")
dirty = archivable()
_, maybe, pending = branches.survey(repo, prs={}, reaping=True)
b = next(b for b in maybe + pending if b.name == name)
survey_dirty = branches.classify(repo, b, tgt)[1]["archivable"]
(wt / "untracked.txt").unlink()
gitdir = next(g for p, n, g in branches.worktrees(repo) if n == name)
(gitdir / "locked").write_text("")
assert branches.uncommitted(wt) == 0
print("git-lock", archivable(), surveyed_archivable())
(gitdir / "locked").unlink()
saved = wt.with_name("classify-wt-saved")
wt.rename(saved)
(gitdir / "modules").mkdir()
assert branches.uncommitted(wt) == 0
print("missing", archivable(), surveyed_archivable())
orig_reg = (gitdir / "gitdir").read_text()
(gitdir / "gitdir").write_text(os.path.relpath(wt / ".git", gitdir) + "\n")
print("missing-relative", archivable(), surveyed_archivable())
(gitdir / "gitdir").write_text(orig_reg)
(gitdir / "locked").write_text("")
print("missing-locked", archivable(), surveyed_archivable())
(gitdir / "locked").unlink()
print("missing-unregistered", branches.removable_worktree(wt, gitdir / "unregistered"))
original_lstat = pathlib.Path.lstat
def refused(path, *args, **kwargs):
    if path == wt:
        raise PermissionError("fixture denied")
    return original_lstat(path, *args, **kwargs)
with mock.patch.object(pathlib.Path, "lstat", refused):
    print("missing-error", branches.removable_worktree(wt, gitdir))
(gitdir / "modules").rmdir()
wt.mkdir()
print("missing-dotgit", archivable(), surveyed_archivable())
wt.rmdir()
saved.rename(wt)
env = dict(os.environ, GIT_AUTHOR_DATE="2026-01-01T00:00:00", GIT_COMMITTER_DATE="2026-01-01T00:00:00")
def checked(path, *args):
    r = branches.git(path, "-c", "user.name=t", "-c", "user.email=t@t", *args, env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()
sub = wt.parent / "classify-sub"
sub.mkdir()
checked(sub, "init", "-q", "-b", "main")
checked(sub, "commit", "-q", "--allow-empty", "-m", "submodule")
sha = checked(sub, "rev-parse", "HEAD")
(wt / "sub").mkdir()
checked(wt, "update-index", "--add", "--cacheinfo", "160000," + sha + ",sub")
checked(wt, "commit", "-qm", "uninitialized submodule")
assert branches.uncommitted(wt) == 0
print("uninitialized", archivable(), surveyed_archivable())
shutil.copytree(sub, wt / "sub", dirs_exist_ok=True)
assert branches.uncommitted(wt) == 0
print("populated", archivable(), surveyed_archivable())
(wt / "sub/.git").rename(wt.parent / "sub-git-saved")
(gitdir / "modules").mkdir()
assert branches.uncommitted(wt) == 0
print("module-storage", archivable(), surveyed_archivable())
(gitdir / "modules").rmdir()
(gitdir / "claude").mkdir(exist_ok=True)
(gitdir / "claude/owner.json").write_text(json.dumps({"seen": time.time()}))
live = archivable()
print(clean, dirty, survey_dirty, live)
PY
)
  # git reads a relative worktree gitdir from 2.48; older git lists it unresolved, and its own
  # `worktree remove` refuses it, so archive_proof refuses it too (drop-set-aside's landing review)
  rel_exp="False False"
  if python3 -c 'import re,subprocess,sys; v=tuple(int(x) for x in re.findall(r"\d+", subprocess.run(["git","--version"],capture_output=True,text=True).stdout)[:2]); sys.exit(0 if v>=(2,48) else 1)'; then
    rel_exp="True True"
  fi
  ck "$guards" "git-lock False False
missing True True
missing-relative $rel_exp
missing-locked False False
missing-unregistered False
missing-error False
missing-dotgit False False
uninitialized True True
populated False False
module-storage False False
True False False False" "archive eligibility checks clean, dirty, session-held, Git-locked and submodule worktrees through direct and survey paths"
  exit $f
) || fails=$((fails+1))

echo "repos --branches --classify: noop, a probably-launched branch whose merge into main is empty (landing-rest)"
# absorbed: /finish curated it into one commit on main, then main edited another line of the file; no patch-id matches,
# the file differs, so it is probably launched and no C1, and a plain merge of it into main changes nothing: noop, and
# --reap archives it. Four controls stay out of noop: second (the second of two identical stanzas: its merge still
# changes main), ws (R8, whitespace only: cherry calls it launched, the plain merge conflicts), carried (an absorbed
# branch a carries pointer names: classify keeps it from C1/C2, and so from noop) and union (a TODO.md item the branch
# dropped and main reworded, `merge=union`: the built-in union driver would settle the conflict as main's text).
(
  export HOME="$T/nh" CLAUDE_HOOK_NO_GITHUB=1 CLAUDE_REPOS_JSON="$T/noop.json"
  # newer git's auto maintenance empties the 2020-dated reflogs the idle clock reads (the overlay's hook suite does the same)
  export GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=maintenance.auto GIT_CONFIG_VALUE_0=false GIT_CONFIG_KEY_1=gc.auto GIT_CONFIG_VALUE_1=0
  L="$T/nh/projects/noop"; mkdir -p "$L"; printf '{"repos": {"noop": {}}}\n' > "$CLAUDE_REPOS_JSON"
  f=0
  ck() { if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; f=1; fi; }
  old() { GIT_COMMITTER_DATE='2020-01-01T00:00:00Z' GIT_AUTHOR_DATE='2020-01-01T00:00:00Z' git -C "$L" -c user.name=t -c user.email=t@t "$@"; }
  edit() { python3 -c "import sys;p,a,b=sys.argv[1:4];t=open(p).read();i=t.rfind(a) if len(sys.argv)>4 else t.find(a);open(p,'w').write(t[:i]+b+t[i+len(a):])" "$@"; }
  git -C "$L" init -q -b main; seq 1 20 > "$L/ctx.txt"; seq 1 20 > "$L/cc.txt"; printf 'key:\n  a: 1\n' > "$L/ws.yaml"
  blk='- alias: x\n  trigger: state\n  entity: light.x\n  to: "on"\n  for: 30\n  mode: single\n  action: notify\n  msg: same\n'
  printf '%b%b' "$blk" "$blk" > "$L/rep.yaml"
  printf 'TODO.md merge=union\nCHANGELOG.md merge=union\n' > "$L/.gitattributes"; printf 'h\n\n\n\n- [b] drop the cache\n\n\n\nm\n\n\n\n\n\n\nz\n' > "$L/TODO.md"
  printf '# c\n\n## Unreleased\n\n## 0.1.0\n\n- one\n- two\n- three\n- four\n- five\n- six\n' > "$L/CHANGELOG.md"
  old add -A && old commit -qm base
  A=claude/h/2020-01-01-absorbed S=claude/h/2020-01-01-second W=claude/h/2020-01-01-ws C=claude/h/2020-01-01-carried U=claude/h/2020-01-01-union
  for x in "$A ctx.txt" "$C cc.txt"; do
    set -- $x
    old switch -qc "$1" main && edit "$L/$2" $'\n5\n' $'\nfive\n' && old commit -qam five && edit "$L/$2" $'\n10\n' $'\nten\n' && old commit -qam ten
    old switch -q main && edit "$L/$2" $'\n5\n' $'\nfive\n' && edit "$L/$2" $'\n10\n' $'\nten\n' && old commit -qam "$2: curated"
    edit "$L/$2" $'\n18\n' $'\neighteen\n' && old commit -qam "main: $2 eighteen"
  done
  # the absorbed branch's CHANGELOG line, taken by main, which then edits that file elsewhere: a plain text merge is
  # clean, so still noop (a union driver of `false` failed every both-sides CHANGELOG, the landing's review)
  old switch -q "$A" && edit "$L/CHANGELOG.md" $'## Unreleased\n' $'## Unreleased\n\n- absorbed\n' && old commit -qam "A: log"
  old switch -q main && edit "$L/CHANGELOG.md" $'## Unreleased\n' $'## Unreleased\n\n- absorbed\n' && old commit -qam "main: A's log"
  edit "$L/CHANGELOG.md" '- six' '- six, reworded' && old commit -qam "main: log elsewhere"
  old switch -qc "$S" main && edit "$L/rep.yaml" 'for: 30' 'for: 99' last && old commit -qam "second stanza" && old switch -q main
  edit "$L/rep.yaml" 'for: 30' 'for: 99' && old commit -qam "main: first stanza"
  old switch -qc "$W" main && printf 'key:\n      a: 1\n' > "$L/ws.yaml" && old commit -qam "ws: 6" && old switch -q main
  printf 'key:\n    a: 1\n' > "$L/ws.yaml" && old commit -qam "main: ws 4"
  old switch -qc "$U" main && edit "$L/TODO.md" $'- [b] drop the cache\n' '' && old commit -qam "drop b" && old switch -q main
  edit "$L/TODO.md" 'drop the cache' 'drop the cache, and the index' && old commit -qam "main: reword b"
  mkdir -p "$L/.git/claude"; echo "claude/h/2020-01-01-carrier merge $(git -C "$L" rev-parse "$C") $C" > "$L/.git/claude/carried"
  out=$("$B/repos" --branches --classify "$L")
  ck "$(echo "$out" | grep -c "^    noop · $A · probably launched: merging it changes nothing on main, idle [0-9]* d — archived at the weekly reap (--reap)$")" "1" \
    "--classify: the curated branch main edited since is noop, to be archived at the reap"
  ck "$(echo "$out" | grep -c "^    C3 carried · $S · ")" "1" "  the second stanza stays C3: its merge still changes main"
  ck "$(echo "$out" | grep -c "^    C3 carried · $W · ")" "1" "  R8's whitespace-only branch stays C3: its plain merge conflicts"
  ck "$(echo "$out" | grep -c "^    C3 carried · $C · ")" "1" "  a branch a carries pointer names stays C3, never noop"
  ck "$(echo "$out" | grep -c "^    [A-Z][0-9] [a-z, ]* · $U · ")" "1" "  a union TODO.md item dropped and reworded on main: a C-case, never noop (its plain merge conflicts)"
  ck "$(echo "$out" | grep -c "^    noop ")" "1" "  one noop line in all"
  # --reap writes: a registry that is torn, missing or without repos stops it before the branch the next case reaps
  printf '{torn' > "$T/reap-torn.json"; printf '{"scopes": {}}' > "$T/reap-norepos.json"
  got=""
  for reg in reap-torn reap-missing reap-norepos; do
    CLAUDE_REPOS_JSON="$T/$reg.json" "$B/repos" --branches --classify --reap "$L" > /dev/null 2> "$T/reap.err"; rc=$?
    got="$got$rc$(grep -c "^repos: the registry .*$reg.json" "$T/reap.err")$(git -C "$L" for-each-ref "refs/heads/$A" | grep -c .) "
  done
  ck "$got" "111 111 111 " "--reap with an unread registry: exits 1 naming it, the branch kept"
  out=$("$B/repos" --branches --classify --reap "$L")
  ck "$(echo "$out" | grep -c "^    noop · $A · .* — archived: ")" "1" "--reap: noop archived through archive()"
  ck "$(git -C "$L" show-ref -q --verify "refs/heads/$A"; echo $?) $(git -C "$L" show-ref -q --verify "refs/archive/$A"; echo $?)" "1 0" \
    "  the branch gone, its tip kept under refs/archive/"
  ck "$(for b in "$S" "$W" "$C" "$U"; do git -C "$L" show-ref -q --verify "refs/heads/$b"; printf '%s' $?; done)" "0000" "  the four controls kept"
  ck "$(grep -c " refs/archive/$A probably launched: merging it changes nothing on main$" "$L/.git/claude/archived")" "1" "  with its reason in the archived record"
  # a guard that holds it at the reap is said on the plain classify line too, never a promise: a copy on origin
  # and GitHub not asked (strict open_prs: None), so reap_guard holds it
  git init -q --bare "$T/nh/origin.git" && git -C "$L" remote add origin "$T/nh/origin.git"
  old branch -q "$A" "refs/archive/$A" && old push -q origin "$A"
  out=$("$B/repos" --branches --classify "$L")
  ck "$(echo "$out" | grep -c "^    noop · $A · .* — held at the reap: GitHub did not answer whether it has a PR$")" "1" \
    "  a noop a reap guard holds: the plain line names the guard, never a promise"
  out=$("$B/repos" --branches --classify --reap "$L")
  ck "$(echo "$out" | grep -c "^    noop · $A · .* — not archived: GitHub did not answer whether it has a PR$") $(git -C "$L" show-ref -q --verify "refs/heads/$A"; echo $?)" "1 0" \
    "  and the reap keeps it"
  exit $f
) || fails=$((fails+1))

# ---- the pre-push template: its verdicts, under every sh it meets, and no heredoc (node-road) ----
# macOS's /bin/sh (bash 3.2) writes a heredoc to a temp file; in a sandboxed session none can be made, and
# the old `done <<EOF` loop never ran, so the guard passed every push. The template reads its refs from a pipe.
(
  f=0
  ck() { if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; f=$((f+1)); fi; }
  H="$B/../templates/code/git-hooks/pre-push"
  z=0000000000000000000000000000000000000000; a=1111111111111111111111111111111111111111
  ck "$(grep -c '<<' "$H")" "0" "pre-push: no heredoc (a temp file a sandbox cannot make)"
  for SH in /bin/sh bash "bash --posix" dash "busybox sh"; do
    command -v "${SH%% *}" > /dev/null || continue
    run() { printf "$1" | env -u GIT_PUSH_OK -u VSCODE_GIT_COMMAND ${2:+VSCODE_GIT_COMMAND=$2} $SH "$H" 2>"$T/pp.err"; echo $?; }
    ck "$(run "refs/heads/claude/x $a refs/heads/claude/x $z\n")" "0" "$SH: a claude/* branch passes"
    ck "$(run '')" "0" "$SH: nothing pushed passes"
    ck "$(run "refs/heads/claude/x $a refs/heads/main $z\nrefs/heads/y $z refs/heads/y $a\n")" "1" "$SH: main and a deletion refused"
    ck "$(sed -n '/^Not allowed here:/,/^Allowed/p' "$T/pp.err" | sed -n '2,3p' | tr '\n' '|')" "  refs/heads/main|  refs/heads/y (deletion)|" "$SH:   each named"
    ck "$(run "refs/heads/claude/x $a refs/heads/main $z\n" push)" "1" "$SH: Sync landing a claude/* branch on main refused"
    ck "$(grep -c '^  refs/heads/claude/x -> refs/heads/main$' "$T/pp.err")" "1" "$SH:   naming the ref"
    ck "$(run "refs/heads/claude/x $a refs/heads/claude/x $z\n" push)" "0" "$SH: Sync of a claude/* branch onto itself passes"
    ck "$(run "refs/build-review/claude/x $a refs/build-review/claude/x $z\n")" "0" "$SH: a claude/* branch's round ref passes (build-review)"
    ck "$(run "refs/build-review/main $a refs/build-review/main $z\n")" "1" "$SH: main's round ref refused"
    ck "$(run "refs/build-review/claude/x $z refs/build-review/claude/x $a\n")" "1" "$SH: a round ref's deletion refused"
    # a prepared build's saved intent (overhead-s7 D2-C): a claude/* branch's only, a forced replace passes, no deletion
    ck "$(run "$a $a refs/build-intent/claude/x $z\n")" "0" "$SH: a claude/* branch's intent ref passes (landing preparation)"
    ck "$(run "$a $a refs/build-intent/claude/x $a\n")" "0" "$SH:   ...and its replacement"
    ck "$(run "$a $a refs/build-intent/main $z\n")" "1" "$SH: main's intent ref refused"
    ck "$(run "$a $a refs/build-intent/$a $z\n")" "1" "$SH: a source pin's name (no claude/*) refused"
    ck "$(run "$z $z refs/build-intent/claude/x $a\n")" "1" "$SH: an intent ref's deletion refused"
    # kept ship picks (ship-steps S2, D1-A): create/update only, within this exact namespace
    p=refs/ship-picks/docs-sample-md
    ck "$(run "$a $a $p $z\n")" "0" "$SH: a new ship-picks ref passes"
    ck "$(run "$a $a $p 2222222222222222222222222222222222222222\n")" "0" "$SH: a ship-picks ref's replacement passes"
    ck "$(run "(delete) $z $p $a\n")" "1" "$SH: a ship-picks ref's deletion refused"
    ck "$(sed -n '/^Not allowed here:/,/^Allowed/p' "$T/pp.err" | sed -n 2p)" "  $p (deletion)" "$SH:   naming the deleted ref"
    ck "$(grep -c '^Allowed: .*refs/ship-picks/\*\*.*never a deletion\.' "$T/pp.err")" "1" "$SH:   allowed message names ship-picks and keeps the deletion rule"
    ck "$(run "$a $a refs/ship-picks-other/docs-sample-md $z\n")" "1" "$SH: a sibling ship-picks namespace refused"
    ck "$(run "$a $a refs/ship-pick/docs-sample-md $z\n")" "1" "$SH: the singular ship-pick namespace refused"
    ck "$(run "$a $a refs/ship-picks $z\n")" "1" "$SH: the bare ship-picks ref refused"
    ck "$(run "$a $a $p $z\n$a $a refs/heads/main $z\n")" "1" "$SH: ship-picks and main in one push refused"
    ck "$(run "$a $a $p $z\n(delete) $z refs/heads/claude/x $a\n")" "1" "$SH: ship-picks and a branch deletion in one push refused"
    # keel lookout's take (lookout-realtime S7): a claude/* branch's take created, never moved, never deleted
    ck "$(run "$a $a refs/lookout/claude/h/x/hd/answer/$a/1 $z\n")" "0" "$SH: a new take passes (keel lookout, S7)"
    ck "$(run "$a $a refs/lookout/claude/h/x/hd/answer/$a/1 $a\n")" "1" "$SH: an existing take is never moved"
    ck "$(sed -n '/^Not allowed here:/,/^Allowed/p' "$T/pp.err" | sed -n 2p)" "  refs/lookout/claude/h/x/hd/answer/$a/1 (a take is never moved)" "$SH:   saying so"
    ck "$(run "$z $z refs/lookout/claude/h/x/hd/answer/$a/1 $a\n")" "1" "$SH: a take's deletion refused"
    ck "$(run "$a $a refs/lookout/main/hd/answer/$a/1 $z\n")" "1" "$SH: a take outside claude/* refused"
    ck "$(run "refs/heads/claude/x $a refs/heads/claude/x $z\n$a $a refs/lookout/claude/x/hd/save/sp/1/acted $z\n")" "0" "$SH: a branch and a new acted ref in one push pass"
    # the side refs checkpoint.py's mid-turn push writes (run-push-midturn, D1-B): the one namespace beside claude/**
    ck "$(run "$a $a refs/wip/claude/x $z\n")" "0" "$SH: a push to refs/wip/claude/** passes (a sha or HEAD as the source, a first push)"
    ck "$(run "refs/heads/claude/x $a refs/wip/claude/x $a\n")" "0" "$SH:   ...and an update of it"
    ck "$(run "$a $a refs/wip/other/x $z\nrefs/wip/claude/y $z refs/wip/claude/y $a\n")" "1" "$SH: another wip name and a deletion of a side ref refused"
    ck "$(sed -n '/^Not allowed here:/,/^Allowed/p' "$T/pp.err" | sed -n '2,3p' | tr '\n' '|')" "  refs/wip/other/x|  refs/wip/claude/y (deletion)|" "$SH:   each named"
    ck "$(run "$a $a refs/tags/claude/x $z\n")" "1" "$SH: a tag under the same name refused"
    ck "$(run "refs/wip/claude/x $a refs/wip/claude/x $z\n" push)" "0" "$SH: Sync of such a ref onto itself passes (it matches no claude/* branch)"
  done
  # the knowledge repos' variant takes the same side refs
  K="$B/../templates/code/git-hooks/pre-push-knowledge"
  krun() { printf "$1" | env -u GIT_PUSH_OK -u VSCODE_GIT_COMMAND sh "$K" 2>"$T/ppk.err"; echo $?; }
  ck "$(krun "$a $a refs/wip/claude/x $z\n")" "0" "knowledge: a push to refs/wip/claude/** passes"
  ck "$(krun "$a $a refs/wip/other/x $z\n")" "1" "knowledge: another wip name refused"
  ck "$(krun "refs/wip/claude/x $z refs/wip/claude/x $a\n")" "1" "knowledge: a deletion of a side ref refused"
  ck "$(krun "$a $a refs/lookout/claude/x/hd/answer/$a/1 $z\n")" "0" "knowledge: a new take passes (keel lookout, S7)"
  ck "$(krun "$a $a refs/lookout/claude/x/hd/answer/$a/1 $a\n")" "1" "knowledge: an existing take is never moved"
  ck "$(krun "$z $z refs/lookout/claude/x/hd/answer/$a/1 $a\n")" "1" "knowledge: a take's deletion refused"
  ck "$(krun "$a $a refs/lookout/other/x/1 $z\n")" "1" "knowledge: a take outside claude/* refused"
  # Build records and kept picks have the code hook's create/update rules, never deletion.
  # Keep the knowledge hook's existing fast-forward-only main road covered with real commits.
  git init -q -b main "$T/ppk"
  kgit() { git -C "$T/ppk" -c user.name=t -c user.email=t@t "$@"; }
  kgit commit -q --allow-empty -m base
  base=$(kgit rev-parse HEAD)
  kgit commit -q --allow-empty -m next
  tip=$(kgit rev-parse HEAD)
  for SH in /bin/sh bash "bash --posix" dash "busybox sh"; do
    command -v "${SH%% *}" > /dev/null || continue
    krun() { (cd "$T/ppk" && printf "$1" | env -u GIT_PUSH_OK -u VSCODE_GIT_COMMAND $SH "$K" 2>"$T/ppk.err"); echo $?; }
    for p in refs/build-review/claude/x refs/build-intent/claude/x refs/ship-picks/docs-sample-md; do
      ck "$(krun "$a $a $p $z\n")" "0" "$SH knowledge: $p creation passes"
      ck "$(krun "$a $a $p $tip\n")" "0" "$SH knowledge: $p replacement passes"
      ck "$(krun "(delete) $z $p $a\n")" "1" "$SH knowledge: $p deletion refused"
      ck "$(grep -c "^  $p (deletion)$" "$T/ppk.err")" "1" "$SH knowledge: deleted ref named"
      ck "$(grep -c 'allowed refs are .*refs/build-review/claude/\*\*, refs/build-intent/claude/\*\*, refs/ship-picks/\*\*.*never a deletion' "$T/ppk.err")" "1" "$SH knowledge: message names the side refs and deletion rule"
    done
    for p in refs/build-review/main refs/build-review/other/x refs/build-review/claude \
             refs/build-intent/main refs/build-intent/other/x refs/build-intent/claude \
             refs/ship-picks-other/x refs/ship-pick/x refs/ship-picks refs/tags/claude/x refs/heads/other; do
      ck "$(krun "$a $a $p $z\n")" "1" "$SH knowledge: $p refused"
    done
    ck "$(krun "$tip $tip refs/heads/main $base\n")" "0" "$SH knowledge: fast-forward main still passes"
    ck "$(krun "$base $base refs/heads/main $tip\n")" "1" "$SH knowledge: non-fast-forward main refused"
    ck "$(krun "(delete) $z refs/heads/main $tip\n")" "1" "$SH knowledge: main deletion refused"
    ck "$(krun "$a $a refs/build-review/claude/x $z\n$base $base refs/heads/main $tip\n")" "1" "$SH knowledge: side ref with main rewrite refused"
    ck "$(krun "$a $a refs/build-review/claude/x $z\n(delete) $z refs/heads/claude/x $tip\n")" "1" "$SH knowledge: side ref with branch deletion refused"
    ck "$(krun "$a $a refs/heads/claude/x $z\n$a $a refs/build-review/claude/x $z\n")" "0" "$SH knowledge: branch and round ref pass together"
    ck "$(krun "$a $a refs/lookout/claude/x/1 $z\n")" "0" "$SH knowledge: lookout creation passes"
    ck "$(krun "$a $a refs/lookout/claude/x/1 $tip\n")" "1" "$SH knowledge: lookout replacement refused"
  done
  # the road the change exists for: a loop that never reaches its sentinel (here: an echo that prints nothing) refuses
  out=$(printf "refs/heads/claude/x $a refs/heads/claude/x $z\n" | env -u GIT_PUSH_OK -u VSCODE_GIT_COMMAND sh -c 'echo() { :; }; . "$0"' "$H" 2>&1); rc=$?
  ck "$rc" "1" "a loop that does not finish refuses the push (fails closed)"
  ck "$(printf '%s\n' "$out" | grep -c '^  (the refs to push could not be read: refused)$')" "1" "  saying the refs could not be read"
  exit $f
) || fails=$((fails+1))

echo "repos --branches: launched-but-not-finished counts only the branch's own open items (branches-straight)"
(
  export HOME="$T/oi" REGATTA_CONFIG="$T/oi-cfg" CLAUDE_HOOK_NO_GITHUB=1 CLAUDE_REPOS_JSON="$T/oi.json"
  R="$T/oi/projects/demo"
  mkdir -p "$R/docs"
  printf '{"repos": {"demo": {}}, "scopes": {"pub": {"file": "p", "repos": ["demo"]}}}\n' > "$CLAUDE_REPOS_JSON"
  git -C "$R" init -q -b main
  g() { GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$R" -c user.name=t -c user.email=t@t "$@"; }
  cat > "$R/TODO.md" <<'EOF'
# TODO — what a fresh session must pick up

- [old-one] **Existing item one** — pre-existing on main
- [old-two] **Existing item two** — pre-existing on main
  - old sub-bullet
- [old-three] **Existing item three** — pre-existing on main, mentions existing
EOF
  cat > "$R/docs/existing.md" <<'EOF'
# Existing doc

## Open items
- pre-existing doc item

## Decisions
- **D1 — Pre-existing question**
  - A — yes
  - B — no
  ➤ Answer:
EOF
  printf 'print("base")\n' > "$R/src.py"
  g add -A && g commit -q -m base

  # A: never touches TODO.md or docs/existing.md, topic matches pre-existing TODO item
  g checkout -q -b claude/h/2026-01-01-existing main
  printf 'print("a")\n' > "$R/src.py"
  g commit -qa -m "branch A code only"
  g checkout -q main
  g merge -q --no-ff claude/h/2026-01-01-existing -m "main: launch A" >/dev/null

  # B: touches TODO.md (deletes old-one, updates old-two sub-bullet) and adds a non-open section to docs/existing.md
  g checkout -q -b claude/h/2026-01-01-closed-existing main
  python3 - "$R/TODO.md" "$R/docs/existing.md" <<'PY'
import sys
p_todo, p_doc = sys.argv[1:3]
t = open(p_todo).read()
t = t.replace("- [old-one] **Existing item one** — pre-existing on main\n", "")
t = t.replace("  - old sub-bullet\n", "  - updated sub-bullet\n")
open(p_todo, "w").write(t)
d = open(p_doc).read() + "\n## Notes\n- settled note\n"
open(p_doc, "w").write(d)
PY
  g commit -qa -m "branch B closes old-one, updates note"
  g checkout -q main
  g merge -q --no-ff claude/h/2026-01-01-closed-existing -m "main: launch B" >/dev/null

  # C: adds its own open item (with a sub-bullet) to TODO.md, left open on main
  g checkout -q -b claude/h/2026-01-01-added-todo main
  printf -- '- [branch-todo] **Branch C follow-up** — added by C\n  - detail bullet\n' >> "$R/TODO.md"
  g commit -qa -m "branch C adds branch-todo"
  g checkout -q main
  g merge -q --no-ff claude/h/2026-01-01-added-todo -m "main: launch C" >/dev/null

  # D: adds an item to TODO.md, launched on main, then resolved on main afterward
  g checkout -q -b claude/h/2026-01-01-added-then-done main
  printf -- '- [done-later] **Branch D follow-up** — resolved later\n' >> "$R/TODO.md"
  g commit -qa -m "branch D adds done-later"
  g checkout -q main
  g merge -q --no-ff claude/h/2026-01-01-added-then-done -m "main: launch D" >/dev/null
  python3 -c "import sys; p=sys.argv[1]; t=open(p).read(); open(p,'w').write(t.replace('- [done-later] **Branch D follow-up** — resolved later\n',''))" "$R/TODO.md"
  g commit -qa -m "main: resolve done-later"

  # E: creates docs/prop.md with two open D-items, squash-launched onto main; main answers D1, leaves D2 open
  g checkout -q -b claude/h/2026-01-01-added-doc main
  cat > "$R/docs/prop.md" <<'EOF'
# Prop

- **D1 — First**
  - A — yes
  ➤ Answer:

- **D2 — Second**
  - A — yes
  ➤ Answer:
EOF
  g add docs/prop.md && g commit -qa -m "branch E adds prop"
  g checkout -q main
  g merge -q --squash claude/h/2026-01-01-added-doc >/dev/null
  g commit -q -m "main: launch E"
  python3 - "$R/docs/prop.md" <<'PY'
import sys
p = sys.argv[1]
t = open(p).read().replace("- **D1 — First**\n  - A — yes\n  ➤ Answer:\n",
                           "- **D1 — First**\n  - A — yes\n  ➤ Answer:\n  A\n\n  > **Done.** Applied.\n")
open(p, "w").write(t)
PY
  g commit -qa -m "main: answer D1 in prop"

  # F: adds an open item to docs/existing.md; main rewords it after the launch, still open
  g checkout -q -b claude/h/2026-01-01-reworded main
  python3 -c "import sys; p=sys.argv[1]; t=open(p).read(); open(p,'w').write(t.replace('- pre-existing doc item\n','- pre-existing doc item\n- build the importer\n'))" "$R/docs/existing.md"
  g commit -qa -m "branch F adds an item"
  g checkout -q main
  g merge -q --no-ff claude/h/2026-01-01-reworded -m "main: launch F" >/dev/null
  python3 -c "import sys; p=sys.argv[1]; t=open(p).read(); open(p,'w').write(t.replace('- build the importer\n','- build the importer (owner: x)\n'))" "$R/docs/existing.md"
  g commit -qa -m "main: reword F's item"

  # G: settles an old ask under ## Asks and adds a new one under the same heading
  cat > "$R/docs/asks.md" <<'EOF'
# Asks

## Asks
- Use X?
  ➤ Answer:
EOF
  g add docs/asks.md && g commit -q -m "main: an old ask"
  g checkout -q -b claude/h/2026-01-01-new-ask main
  printf '  > **Done.** applied\n- Use Y?\n  ➤ Answer:\n' >> "$R/docs/asks.md"
  g commit -qa -m "branch G settles X, asks Y"
  g checkout -q main
  g merge -q --no-ff claude/h/2026-01-01-new-ask -m "main: launch G" >/dev/null

  # H: edits 12 docs that sort before TODO.md and adds its own TODO item
  g checkout -q -b claude/h/2026-01-01-many-docs main
  mkdir -p "$R/.claude/agents"
  for i in 01 02 03 04 05 06 07 08 09 10 11 12; do printf '# agent %s\n' "$i" > "$R/.claude/agents/a$i.md"; done
  printf -- '- [many-docs] **Branch H follow-up** — added by H\n' >> "$R/TODO.md"
  g add -A && g commit -qm "branch H"
  g checkout -q main
  g merge -q --no-ff claude/h/2026-01-01-many-docs -m "main: launch H" >/dev/null

  f=0
  ck() { if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; f=1; fi; }
  out=$("$B/repos" --branches "$R")
  line_of() { printf '%s\n' "$out" | grep -F "    $1 "; }
  ck "$(line_of claude/h/2026-01-01-existing | grep -c 'open items:')" "0" \
    "branch A (untouched TODO.md matching topic): not flagged"
  ck "$(line_of claude/h/2026-01-01-closed-existing | grep -c 'open items:')" "0" \
    "branch B (closed TODO item & edited doc with pre-existing open items): not flagged"
  ck "$(line_of claude/h/2026-01-01-closed-existing | grep -c 'no open-item markers in 2 changed docs')" "1" \
    "  reads no open-item markers in 2 changed docs"
  ck "$(line_of claude/h/2026-01-01-added-todo | grep -c 'open items: TODO.md (1)$')" "1" \
    "branch C (added TODO item with sub-bullet still open): flagged TODO.md (1)"
  ck "$(line_of claude/h/2026-01-01-added-then-done | grep -c 'open items:')" "0" \
    "branch D (added TODO item later resolved on main): not flagged"
  ck "$(line_of claude/h/2026-01-01-added-doc | grep -c 'open items: docs/prop.md (1)$')" "1" \
    "branch E (added 2 D-items, 1 answered on main): flagged docs/prop.md (1)"
  ck "$(line_of claude/h/2026-01-01-reworded | grep -c 'open items: docs/existing.md (1)$')" "1" \
    "branch F (added an item main reworded, still open): flagged docs/existing.md (1)"
  ck "$(line_of claude/h/2026-01-01-new-ask | grep -c 'open items: docs/asks.md (1)$')" "1" \
    "branch G (settled an old ask, added a new one under the same heading): flagged docs/asks.md (1)"
  ck "$(line_of claude/h/2026-01-01-many-docs | grep -c 'open items: TODO.md (1) · 12 of 13 changed docs read\|open items: TODO.md (1)')" "1" \
    "branch H (12 docs before TODO.md, its own TODO item): TODO.md read first, flagged"
  note=$(python3 - "$B/../hooks" "$R" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import branches
done, maybe, pending = branches.survey(sys.argv[2], prs={})
user, model = branches.session_note(sys.argv[2], done, maybe, pending)
print(model)
PY
)
  ck "$(printf '%s\n' "$note" | grep -o 'launched but open items [0-9]*: [^;]*' | tr ',' '\n' | sed 's/.*claude/claude/' | sort | tr '\n' ' ')" \
    "claude/h/2026-01-01-added-todo claude/h/2026-01-01-many-docs claude/h/2026-01-01-new-ask claude/h/2026-01-01-reworded " \
    "session_note flags only the launched branches with their own open items (C, F, G, H)"
  cls=$("$B/repos" --branches --classify "$R")
  ck "$(printf '%s\n' "$cls" | grep -c '^  launched (7)')" "1" \
    "--branches --classify still prints launched group and classified section for branches.md"
  ck "$(printf '%s\n' "$cls" | grep -c '^  probably launched (1)')" "1" \
    "  probably launched group intact (E)"
  ck "$(printf '%s\n' "$cls" | grep -c '^  classified (1 idle, not launched):')" "1" \
    "  with classified section intact"
  ck "$(python3 - "$B/../hooks" "$R" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import branches
target = "claude/h/2026-01-01-added-todo"
full_d, _, _ = branches.survey(sys.argv[2], prs={})
sub_d, sub_m, sub_p = branches.survey(sys.argv[2], prs={}, only=lambda n: n == target)
full_one = [b for b in full_d if b.name == target][0]
print(len(sub_d), len(sub_m), len(sub_p), sub_d[0].name == target,
      sub_d[0].proof == full_one.proof, sub_d[0].evidence == full_one.evidence)
PY
)" "1 0 0 True True True" "branches.survey(only=): surveys only matching branches with the same proof and evidence"
  exit $f
) || fails=$((fails+1))

echo "repos --fetch: fetches repos concurrently with a bound (branches-straight)"
(
  export HOME="$T/ff" REGATTA_CONFIG="$T/ff-cfg" CLAUDE_HOOK_NO_GITHUB=1 CLAUDE_REPOS_JSON="$T/ff.json"
  mkdir -p "$T/ff/projects" "$T/ff-bin" "$T/ff-state"
  REAL_GIT=$(command -v git)
  cat > "$T/ff-bin/git" <<SH
#!/bin/sh
case " \$* " in
  *" fetch "*) exec python3 "$T/ff-bin/fetch_stub.py" "\$@" ;;
  *) exec "$REAL_GIT" "\$@" ;;
esac
SH
  cat > "$T/ff-bin/fetch_stub.py" <<PY
import fcntl, json, os, sys, time
STATE = "$T/ff-state/stats.json"
repo = ""
if "-C" in sys.argv:
    i = sys.argv.index("-C")
    if i + 1 < len(sys.argv):
        repo = os.path.basename(sys.argv[i + 1])
with open(STATE, "a+") as f:
    fcntl.flock(f, fcntl.LOCK_EX)
    f.seek(0)
    raw = f.read().strip()
    d = json.loads(raw) if raw else {"cur": 0, "max": 0, "repos": []}
    d["cur"] += 1
    d["max"] = max(d["max"], d["cur"])
    d["repos"].append(repo)
    f.seek(0); f.truncate(); f.write(json.dumps(d))
time.sleep(1.0)
with open(STATE, "a+") as f:
    fcntl.flock(f, fcntl.LOCK_EX)
    f.seek(0)
    d = json.loads(f.read())
    d["cur"] -= 1
    f.seek(0); f.truncate(); f.write(json.dumps(d))
sys.exit(1 if repo == "sec" else 0)  # the confidential repo's fetch fails: its failure line must name no repo
PY
  chmod +x "$T/ff-bin/git"
  python3 - "$T/ff/projects" "$CLAUDE_REPOS_JSON" <<'PY'
import json, pathlib, subprocess, sys
pj, reg = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
repos = {}
for i in range(1, 13):
    name = f"r{i:02d}"
    r = pj / name
    r.mkdir(parents=True)
    subprocess.run(["git", "-C", str(r), "init", "-q", "-b", "main"], check=True)
    subprocess.run(["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init"], check=True)
    subprocess.run(["git", "-C", str(r), "remote", "add", "origin", f"https://github.com/o/{name}.git"], check=True)
    repos[name] = {}
repos["sec"] = {}
sec = pj / "sec"
sec.mkdir(parents=True)
subprocess.run(["git", "-C", str(sec), "init", "-q", "-b", "main"], check=True)
subprocess.run(["git", "-C", str(sec), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init"], check=True)
subprocess.run(["git", "-C", str(sec), "remote", "add", "origin", "https://github.com/o/sec.git"], check=True)
reg.write_text(json.dumps({
    "repos": repos,
    "scopes": {"pub": {"file": "p", "repos": list(k for k in repos if k != "sec")},
               "priv": {"file": "s", "repos": ["sec"], "confidential": True}},
}))
PY
  res=$(PATH="$T/ff-bin:$PATH" python3 - "$B/repos" "$T/ff-state/stats.json" <<'PY'
import json, os, pathlib, subprocess, sys, time
repos_bin, stats_path = sys.argv[1], pathlib.Path(sys.argv[2])
fails = 0
def ck(ok, msg):
    global fails
    print(("  ok   " if ok else "  FAIL ") + msg)
    fails += not ok

import re
def took(line):  # the fetch's own time, as repos prints it: no second run to subtract, so load cannot skew it
    m = re.search(r" in ([0-9.]+) s", line)
    return float(m.group(1)) if m else 99.0

# Twelve 1-second fetches: one at a time takes 12 s; 8 at a time, two waves.
stats_path.unlink(missing_ok=True)
r = subprocess.run([repos_bin, "--branches", "--fetch", "--scope", "pub"], capture_output=True, text=True, check=True)
st1 = json.loads(stats_path.read_text())
head = r.stdout.splitlines()[0]
ck(sorted(st1["repos"]) == [f"r{i:02d}" for i in range(1, 13)] and "sec" not in st1["repos"],
   f"--branches --fetch --scope pub fetches the 12 scoped repos and skips confidential outside scope ({len(st1['repos'])})")
ck(head.startswith("fetched 12 of 12 clone(s) in ") and head.endswith("up to 8 at a time"),
   f"--branches --fetch prints its time first ({head})")
ck(2 <= st1["max"] <= 8 and took(head) < 10,
   f"--branches --fetch runs concurrently with bound <= 8 (max {st1['max']}, {took(head):.1f} s vs 12 s one at a time)")

stats_path.unlink(missing_ok=True)
r = subprocess.run([repos_bin, "--branches", "--fetch"], capture_output=True, text=True, check=True)
st1 = json.loads(stats_path.read_text())
ck("sec" in st1["repos"] and r.stdout.startswith("fetched 12 of 13 clone(s) in ") and ", 1 failed," in r.stdout.splitlines()[0],
   f"unscoped, the confidential repo is fetched too and its failure counted ({r.stdout.splitlines()[0]})")
ck("repos: sec: fetch failed" in r.stderr and "sec — a confidential scope's repo" in r.stdout,
   "  non-guarded confidential repo names itself in fetch failure and fenced summary (names-open S1)")

# Guard-listed confidential repo prints its real fetch label and summary identically to unlisted (names-open S19)
reg_file = pathlib.Path(os.environ["CLAUDE_REPOS_JSON"])
reg_orig = reg_file.read_text()
reg_guarded = json.loads(reg_orig)
reg_guarded["guarded"] = ["sec"]
reg_file.write_text(json.dumps(reg_guarded))
try:
    r_g = subprocess.run([repos_bin, "--branches", "--fetch"], capture_output=True, text=True, check=True)
    ck("repos: sec: fetch failed" in r_g.stderr and "sec — a confidential scope's repo" in r_g.stdout,
       "  guard-listed confidential repo names itself in fetch failure and fenced summary (names-open S19)")
finally:
    reg_file.write_text(reg_orig)

stats_path.unlink(missing_ok=True)
r2 = subprocess.run([repos_bin, "--fetch"], capture_output=True, text=True, check=True)
st2 = json.loads(stats_path.read_text())
head2 = r2.stdout.splitlines()[0]
ck(len(st2["repos"]) == 13 and 2 <= st2["max"] <= 8 and took(head2) < 10 and "(fetched 12 of 13 clone(s) in " in head2,
   f"--fetch fetches all 13 repos concurrently with bound <= 8 (max {st2['max']}, {head2})")
sys.exit(1 if fails else 0)
PY
)
  rc=$?
  printf '%s\n' "$res"
  exit $rc
) || fails=$((fails+1))

echo "repos --branches: a branch's own asks and items, keyed so another's never hides or stands for them (branches-straight review)"
python3 - "$B/../hooks" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import branches as b
D1o = "## Decisions\n- **D1 — x**\n  - A — yes\n  ➤ Answer:\n"
D1a = "## Decisions\n- **D1 — x**\n  - A — yes\n  ➤ Answer: A\n  > **Done.** A\n"
cases = [
 ("D1 answered, plain ask added after", D1o, D1a + "- Should we also z?\n  ➤ Answer:\n", D1a + "- Should we also z?\n  ➤ Answer:\n", 1),
 ("P1 answered, P3 added", "## P — proposed\n\n**P1** — one\n➤ Answer:\n\n**P2** — two\n➤ Answer:\n",
  "## P — proposed\n\n**P1** — one\n➤ Answer:\n> **Done.** x\n\n**P2** — two\n➤ Answer:\n\n**P3** — three\n➤ Answer:\n",
  "## P — proposed\n\n**P1** — one\n➤ Answer:\n> **Done.** x\n\n**P2** — two\n➤ Answer:\n\n**P3** — three\n➤ Answer:\n", 1),
 ("Round1 D1 answered, Round2 D1 added", "## Round 1\n- **D1 — a**\n  ➤ Answer:\n",
  "## Round 1\n- **D1 — a**\n  ➤ Answer: A\n  > **Done.** a\n## Round 2\n- **D1 — b**\n  ➤ Answer:\n",
  "## Round 1\n- **D1 — a**\n  ➤ Answer: A\n  > **Done.** a\n## Round 2\n- **D1 — b**\n  ➤ Answer:\n", 1),
 ("Round2 D1 answered on main, Round1 D1 still open", "## Round 1\n- **D1 — a**\n  ➤ Answer:\n",
  "## Round 1\n- **D1 — a**\n  ➤ Answer:\n## Round 2\n- **D1 — b**\n  ➤ Answer:\n",
  "## Round 1\n- **D1 — a**\n  ➤ Answer:\n## Round 2\n- **D1 — b**\n  ➤ Answer: A\n  > **Done.** b\n", 0),
 ("plain ask reworded on main", "## Questions\n", "## Questions\n- Use Y?\n  ➤ Answer:\n", "## Questions\n- Use Y (or Z)?\n  ➤ Answer:\n", 1),
 ("plain ask answered on main", "## Questions\n", "## Questions\n- Use Y?\n  ➤ Answer:\n", "## Questions\n- Use Y?\n  ➤ Answer: yes\n  > **Done.** y\n", 0),
 ("short checkbox closed, unrelated added", "", "- [ ] S1\n", "- [ ] S12 another branch's step\n", 0),
 ("item reworded on main", "## Open items\n", "## Open items\n- build the importer\n", "## Open items\n- build the importer (owner: x)\n", 1),
]
bad = 0
for name, base, tip, tgt, want in cases:
    got = b.own_open(base, tip, tgt)
    print(("  ok   " if got == want else "  FAIL ") + f"own_open: {name}: {got} (want {want})")
    bad += got != want
sys.exit(bad)
PY
[ $? -eq 0 ] || fails=$((fails+1))

echo "repos --branches: an ask's key is its own lead — past its options, Recommended and replies, wrapped lines joined (branches-straight review)"
python3 - "$B/../hooks" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import branches as b

def d29(n, answered=False):
    return (f"- **D{n} Title {n}**\n  Reversible: yes\n  ➤ Recommended: A\n  ➤ Answer:\n"
            + ("  > **Done.** A\n" if answered else "") + "\n")
H13 = "## 13. Decisions\n\n"
def p(n, answered=False):
    return (f"**P{n}** — item {n}\n\n- A — yes\n- B — no\n\n➤ Recommended: A\n\n➤ Answer:\n"
            + ("> **Done.** A\n" if answered else "") + "\n")
HP = "## P — proposed\n\n"
def bold_d(n, answered=False):
    return (f"- **D{n} — thing {n}**\n  **As written:**\n  - A — yes\n  ➤ Recommended: A\n  ➤ Answer:\n"
            + ("  > **Done.** A\n" if answered else "") + "\n")
cases = [
 ("house-shape D29 answered, D33 added (D_ITEM_RE misses it)", H13 + d29(29), H13 + d29(29, True) + d29(33), H13 + d29(29, True) + d29(33), 1),
 ("house-shape: both branch asks answered on main, a later one open", H13, H13 + d29(29) + d29(32), H13 + d29(29, True) + d29(32, True) + d29(34), 0),
 ("P-asks with options and Recommended: P1 answered, P3 added", HP + p(1) + p(2), HP + p(1, True) + p(2) + p(3), HP + p(1, True) + p(2) + p(3), 1),
 ("list-marker answer `- ➤ Answer:`: X answered, Z added", "## Questions\n\nUse X?\n- ➤ Answer:\n",
  "## Questions\n\nUse X?\n- ➤ Answer:\n> **Done.** x\n\nUse Z?\n- ➤ Answer:\n", "## Questions\n\nUse X?\n- ➤ Answer:\n> **Done.** x\n\nUse Z?\n- ➤ Answer:\n", 1),
 ("quote answer `> ➤ Answer:`: X answered, Z added", "## Questions\n\nUse X?\n> ➤ Answer:\n",
  "## Questions\n\nUse X?\n> ➤ Answer:\n> **Done.** x\n\nUse Z?\n> ➤ Answer:\n", "## Questions\n\nUse X?\n> ➤ Answer:\n> **Done.** x\n\nUse Z?\n> ➤ Answer:\n", 1),
 ("main renames the heading over the branch's open D1", "## Decisions\n", "## Decisions\n- **D1 — x**\n  ➤ Answer:\n", "## Decisions (round 1)\n- **D1 — x**\n  ➤ Answer:\n", 1),
 ("wrapped ask rewrapped on main", "## Q\n", "## Q\n- Should the cache move to the node, or stay on the\n  laptop?\n  ➤ Answer:\n",
  "## Q\n- Should the cache move to the node, or stay on\n  the laptop for now?\n  ➤ Answer:\n", 1),
 ("indented bold line inside D-items: D1 answered, D2 added", "## Decisions\n\n" + bold_d(1),
  "## Decisions\n\n" + bold_d(1, True) + bold_d(2), "## Decisions\n\n" + bold_d(1, True) + bold_d(2), 1),
 ("D1 settled inline, a plain ask added after it", "## Decisions\n- **D1 — x**\n  ➤ Answer:\n",
  "## Decisions\n- **D1 — x** settled: A\n- Should we also z?\n  ➤ Answer:\n", "## Decisions\n- **D1 — x** settled: A\n- Should we also z?\n  ➤ Answer:\n", 1),
 ("an arrow in a code span: first answered, second added", "## Q\nUse `➤` here? ➤ Answer:\n",
  "## Q\nUse `➤` here? ➤ Answer:\n> **Done.** y\nUse `➤` there? ➤ Answer:\n", "## Q\nUse `➤` here? ➤ Answer:\n> **Done.** y\nUse `➤` there? ➤ Answer:\n", 1),
 ("one-word checkbox annotated on main", "", "- [ ] S3\n", "- [ ] S3 (blocked on S2)\n", 1),
 ("the branch's ask answered on main, a sibling's similar one open", "## Q\n", "## Q\n- Should the cache move to the node?\n  ➤ Answer:\n",
  "## Q\n- Should the cache move to the node?\n  ➤ Answer: yes\n  > **Done.** moved\n- Should the cache move to the yard?\n  ➤ Answer:\n", 0),
]
bad = 0
for name, base, tip, tgt, want in cases:
    got = b.own_open(base, tip, tgt)
    print(("  ok   " if got == want else "  FAIL ") + f"own_open: {name}: {got} (want {want})")
    bad += got != want
sys.exit(bad)
PY
[ $? -eq 0 ] || fails=$((fails+1))

echo "repos --branches: a D-item's ask keyed by its number past tables and labels, quoted asks, two-way pairing, a deadline (branches-straight review)"
python3 - "$B/../hooks" <<'PY'
import sys, time
sys.path.insert(0, sys.argv[1])
import branches as b

def arch(n, title, answered=False):
    return (f"- **D{n} — {title}** (one line of context).\n  - A — first\n  - B — second\n\n"
            "  | | Gets | Costs or risks | Outcome when |\n  | --- | --- | --- | --- |\n"
            "  | A | the gate | nothing shows | after S1 |\n  | B | sessions | a key | at the landing |\n\n"
            "  Reversible: yes\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n"
            + ("  B\n\n  > **Applied.** done\n" if answered else "") + "\n")
def emb(n, answered=False):
    return (f"- **D{n} — memory clean-up**\n\n  **From the dream's section \"Memory clean-up\", as written:**\n\n"
            "  > Per project, one line each.\n  >\n  > - regatta · **merge** a + b\n\n"
            "  - A — apply as written\n  - B — not now\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n"
            + ("  A\n\n  > **Applied.** done\n" if answered else "") + "\n")
D = "## Decisions\n\n"
def fenced(word, answered=False):
    return (f"Run {word}?\n\n```bash\n# the probe\nrun {word}\n```\n\n➤ Answer:\n" + ("> **Done.** ran\n" if answered else "") + "\n")
Q = "## Q\n\n"
cases = [
 ("architect.md shape, main renames the section over the branch's open D3", D, D + arch(3, "use x"), "## Decisions (round 1)\n\n" + arch(3, "use x"), 1),
 ("architect.md shape, identical tables: D1 answered, D2 added", D + arch(1, "one"), D + arch(1, "one", True) + arch(2, "two"), D + arch(1, "one", True) + arch(2, "two"), 1),
 ("embark label shape: D1 answered, D2 added", D + emb(1), D + emb(1, True) + emb(2), D + emb(1, True) + emb(2), 1),
 ("a fenced `# comment` inside each ask: old answered, new added", Q + fenced("x"), Q + fenced("x", True) + fenced("y"), Q + fenced("x", True) + fenced("y"), 1),
 ("main drops the branch's checkbox annotation", "", "- [ ] S3 (blocked on S2)\n", "- [ ] S3\n", 1),
 ("main drops the branch's ask annotation", Q, Q + "- Use Y (or Z)?\n  ➤ Answer:\n", Q + "- Use Y?\n  ➤ Answer:\n", 1),
 ("S1 never pairs S12 either way", "", "- [ ] S1\n", "- [ ] S12 another branch's step\n", 0),
 ("an ask in a blockquote: old answered, new added", Q + "> Use X?\n> ➤ Answer:\n",
  Q + "> Use X?\n> ➤ Answer:\n> > **Done.** x\n\n> Use Z?\n> ➤ Answer:\n", Q + "> Use X?\n> ➤ Answer:\n> > **Done.** x\n\n> Use Z?\n> ➤ Answer:\n", 1),
 ("main renumbers the section over the branch's open plain ask", "## 3. Q\n", "## 3. Q\n- Use Y?\n  ➤ Answer:\n", "## 4. Q\n- Use Y?\n  ➤ Answer:\n", 1),
 ("main renames the section over the branch's open ask, wording kept", "## Q\n", "## Q\n- Should the cache move to the node?\n  ➤ Answer:\n",
  "## Questions (round 1)\n- Should the cache move to the node?\n  ➤ Answer:\n", 1),
 ("a plain ask after an answered D-item keeps its own key", D + "- **D1 — x**\n  ➤ Answer:\n\n- Should we also z?\n  ➤ Answer:\n",
  D + "- **D1 — x**\n  ➤ Answer:\n  > **Done.** A\n\n- Should we also z?\n  ➤ Answer:\n\n- Should we also w?\n  ➤ Answer:\n",
  D + "- **D1 — x**\n  ➤ Answer:\n  > **Done.** A\n\n- Should we also z?\n  ➤ Answer:\n\n- Should we also w?\n  ➤ Answer:\n", 1),
]
bad = 0
for name, base, tip, tgt, want in cases:
    got = b.own_open(base, tip, tgt)
    print(("  ok   " if got == want else "  FAIL ") + f"own_open: {name}: {got} (want {want})")
    bad += got != want
# the pairing stops at the caller's deadline: 300 lost against 300 unrelated new items
lost = "## Open items\n" + "".join(f"- item number {i} about the {i * 7919 % 1000} widget\n" for i in range(300))
fresh = "## Open items\n" + "".join(f"- quite different thing {i} for {i * 104729 % 997} gadgets\n" for i in range(300))
calls = []
def late():
    calls.append(1)
    return len(calls) > 2  # the caller's time runs out during the pairing
t0 = time.time()
got = b.own_open("## Open items\n", lost, fresh, late=late)
took = time.time() - t0
ok = got is None and len(calls) == 3 and took < 10
print(("  ok   " if ok else "  FAIL ") + f"own_open: 300 against 300 unrelated stops at its deadline: {got} after {len(calls)} asks")
bad += not ok
sys.exit(bad)
PY
[ $? -eq 0 ] || fails=$((fails+1))

echo "repos --branches: an ask takes a D-number only from the D-item that holds it; a heading over an ask is its wording (branches-straight review)"
python3 - "$B/../hooks" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import branches as b

H = "## Decisions\n\n"
d1 = "- **D1 — Use X?** Context.\n  - A — yes\n  - B — no\n  ➤ Recommended: A\n  ➤ Answer:\n"
d2 = "\n- **D2 — Move Y too?** This follows from\n  D1-A of docs/x.md, which moved X.\n  - A — yes\n  - B — no\n  ➤ Recommended: A\n  ➤ Answer:\n"
w_tip = H + d1 + "  > **Done.** A\n" + d2
W = "## Where things stand\n\n- D1 — A, as recommended\n"
w_ask = W + "\nThe cache is stale on the node. Fix it now?\n\n➤ Answer:\n"
w_rec = W + "\nThe cache is stale on the node. Fix it now?\n\n➤ Recommended: yes\n\n➤ Answer:\n"
w_rev = W + "\nThe cache is stale on the node. Fix it now?\n\nReversible: yes\n➤ Recommended: yes\n\n➤ Answer:\n"
inl = "## Q\n\n**D1 — Use X?** ➤ Answer:\n"
w_opt = W + "\nThe cache is stale on the node. Fix it now?\n\n- A — yes\n- B — no\n\n➤ Recommended: A\n\n➤ Answer:\n"
w_tab = W + "\nThe cache is stale on the node. Fix it now?\n\n| | A | B |\n|---|---|---|\n| cost | low | high |\n\n➤ Answer:\n"
house = "## Q\n\n**D1 — Use X?**\n\nThe cache is stale on the node, so X would help.\n\nReversible: yes\n➤ Recommended: A\n\n➤ Answer:\n"
lazy = "## Q\n\n- **D1 — Use X for the\ncache on the node?**\n\nThe cache is stale on the node, so X would help.\n\n➤ Recommended: A\n\n➤ Answer:\n"
hd = "## Q\n\n### D1 — use x\n\n- A — yes\n- B — no\n\n➤ Recommended: A\n\n➤ Answer:\n"
of = "## Q\n\n### Open feedback\n\n➤ Answer:\n"
cases = [
 ("a wrapped `D1-A of …` line keys no ask as D1", H + d1, w_tip, w_tip, 1),
 ("main rewraps a D-item's context over a `D1-A` reference", H + d1, w_tip, w_tip.replace("This follows from\n  D1-A", "This follows\n  from D1-A"), 1),
 ("a plain ask under a decisions-taken list, main adds D2", W, w_ask, w_ask.replace("- D1 — A, as recommended\n", "- D1 — A, as recommended\n- D2 — B\n"), 1),
 ("a plain ask under a decisions-taken list, main strikes D1", W, w_ask, w_ask.replace("- D1 — A, as recommended", "- ~~D1 — A, as recommended~~"), 1),
 ("a plain ask with its own Recommended under a decisions-taken list, main adds D2", W, w_rec, w_rec.replace("- D1 — A, as recommended\n", "- D1 — A, as recommended\n- D2 — B\n"), 1),
 ("a plain ask with its own Recommended under a decisions-taken list, main strikes D1", W, w_rec, w_rec.replace("- D1 — A, as recommended", "- ~~D1 — A, as recommended~~"), 1),
 ("a plain ask with Reversible and Recommended under a decisions-taken list, main adds D2", W, w_rev, w_rev.replace("- D1 — A, as recommended\n", "- D1 — A, as recommended\n- D2 — B\n"), 1),
 ("a plain ask with its own options under a decisions-taken list, main adds D2", W, w_opt, w_opt.replace("- D1 — A, as recommended\n", "- D1 — A, as recommended\n- D2 — B\n"), 1),
 ("a plain ask with its own options under a decisions-taken list, main strikes D1", W, w_opt, w_opt.replace("- D1 — A, as recommended", "- ~~D1 — A, as recommended~~"), 1),
 ("a plain ask with its own table under a decisions-taken list, main adds D2", W, w_tab, w_tab.replace("- D1 — A, as recommended\n", "- D1 — A, as recommended\n- D2 — B\n"), 1),
 ("a bold D-item over a context paragraph and its Recommended, main edits the context", "## Q\n", house, house.replace("so X would help", "so X would help a lot"), 1),
 ("a D-item whose title wraps at column 0, main edits the context", "## Q\n", lazy, lazy.replace("so X would help", "so X would help a lot"), 1),
 ("a D-item with its own answer on its line hands no number down", inl,
  "## Q\n\n**D1 — Use X?** ➤ Answer: yes\n> **Done.** yes\n\nShould Y move too?\n\n➤ Answer:\n",
  "## Q\n\n**D1 — Use X?** ➤ Answer: yes\n> **Done.** yes\n\nShould Y move too?\n\n➤ Answer:\n", 1),
 ("a `### D1` heading over its ask, retitled on main", "## Q\n", hd, hd.replace("use x", "use x for the cache"), 1),
 ("a heading with no words below it, retitled on main", "## Q\n", of, of.replace("Open feedback", "Open feedback (round 2)"), 1),
]
bad = 0
for name, base, tip, tgt, want in cases:
    got = b.own_open(base, tip, tgt)
    print(("  ok   " if got == want else "  FAIL ") + f"own_open: {name}: {got} (want {want})")
    bad += got != want
sys.exit(bad)
PY
[ $? -eq 0 ] || fails=$((fails+1))

echo "repos --fetch: a clone with no origin is skipped, a broken one counted as failed (branches-straight review)"
(
  export HOME="$T/fb" REGATTA_CONFIG="$T/fb-cfg"
  mkdir -p "$T/fb/none" "$T/fb/broken"
  printf 'gitdir: %s\n' "$T/fb/gone" > "$T/fb/broken/.git"  # a worktree link to a missing git dir: never an empty .git, which git walks past
  git -C "$T/fb/none" init -q -b main
  res=$(python3 - "$B/repos" "$T/fb/none" "$T/fb/broken" 2>&1 <<'PY'
import importlib.machinery, importlib.util, sys
spec = importlib.util.spec_from_loader("repos", importlib.machinery.SourceFileLoader("repos", sys.argv[1]))
repos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repos)
print(repos.fetch_all([sys.argv[2], sys.argv[3]]))
PY
)
  f=0
  printf '%s\n' "$res" | grep -q "^fetched 1 of 2 clone(s) in .*, 1 failed, up to 8 at a time$" && echo "  ok   no origin counts as fetched, a broken checkout as failed" || { echo "  FAIL counts: $res"; f=1; }
  printf '%s\n' "$res" | grep -q "^repos: broken: not a readable checkout$" && echo "  ok     the broken one named, by its own words" || { echo "  FAIL named: $res"; f=1; }
  exit $f
) || fails=$((fails+1))

echo "repos --branches --classify --timing: per-stage and per-repo timings on stderr, fenced names withheld"
(
  export HOME="$T/tm" REGATTA_CONFIG="$T/tm-cfg" CLAUDE_HOOK_NO_GITHUB=1 CLAUDE_REPOS_JSON="$T/tm.json"
  mkdir -p "$T/tm/projects/pub" "$T/tm/projects/qz-sealed" "$T/tm-cfg/regatta"
  for r in pub qz-sealed; do
    p="$T/tm/projects/$r"
    git -C "$p" init -q -b main
    git -C "$p" -c user.name=t -c user.email=t@t commit -q --allow-empty -m init
    git -C "$p" checkout -q -b "claude/h/2020-01-01-$r-work"
    echo x > "$p/f.txt"; git -C "$p" add f.txt
    GIT_COMMITTER_DATE="2020-01-01T00:00:00Z" GIT_AUTHOR_DATE="2020-01-01T00:00:00Z" \
      git -C "$p" -c user.name=t -c user.email=t@t commit -q -m work
    git -C "$p" checkout -q main
  done
  cat > "$CLAUDE_REPOS_JSON" <<'J'
{"repos": {"pub": {}, "qz-sealed": {}},
 "scopes": {"open": {"repos": ["pub"]}, "secret": {"repos": ["qz-sealed"], "confidential": true}}}
J
  plain=$("$B/repos" --branches --classify "$T/tm/projects/pub" "$T/tm/projects/qz-sealed" 2>"$T/tm-plain.err")
  timed=$("$B/repos" --branches --classify --timing "$T/tm/projects/pub" "$T/tm/projects/qz-sealed" 2>"$T/tm-timed.err")
  f=0
  [ "$plain" = "$timed" ] && echo "  ok   stdout unchanged by --timing" || { echo "  FAIL stdout changed"; f=1; }
  grep -q '^timing: queue ' "$T/tm-timed.err" && grep -q '^timing: repo pub total=.*open_prs=.*survey=.*closed_prs=.*classify=.*reap=' "$T/tm-timed.err" \
    && grep -q "^timing: repo a confidential scope's repo total=.*classify=.*fenced_line=" "$T/tm-timed.err" \
    && grep -q '^timing: total .* across 2 repo(s); slowest: ' "$T/tm-timed.err" \
    && echo "  ok   stderr logs queue, per-repo stages (with fenced_line) and total" || { echo "  FAIL timing stderr: $(cat "$T/tm-timed.err")"; f=1; }
  ! grep -q 'qz-sealed' "$T/tm-timed.err" && echo "  ok   confidential repo and branch names withheld from timing" \
    || { echo "  FAIL leaked confidential name: $(cat "$T/tm-timed.err")"; f=1; }
  # Delayed SYNC_DISPATCH_QUEUE stand-in: queue latency must be attributed to `timing: queue`, not the first repo,
  # and the queue stand-in must be called once with a valid JSON dict so parsed entries are exercised cleanly.
  cat > "$T/tm-dq" <<'SH'
#!/bin/sh
echo x >> "${TM_DQ_CALLS:?}"
sleep 0.8
printf '{"entries": [], "bad_stores": []}\n'
SH
  chmod +x "$T/tm-dq"
  for pair in "pub qz-sealed" "qz-sealed pub"; do
    set -- $pair
    : > "$T/tm-q-$1.calls"
    TM_DQ_CALLS="$T/tm-q-$1.calls" SYNC_DISPATCH_QUEUE="$T/tm-dq" \
      "$B/repos" --branches --classify --timing "$T/tm/projects/$1" "$T/tm/projects/$2" \
      >"$T/tm-q-$1.out" 2>"$T/tm-q-$1.err"
    calls=$(wc -l < "$T/tm-q-$1.calls" | tr -d ' ')
    ! grep -q 'parked branches may be missing above:' "$T/tm-q-$1.out" \
      && echo "  ok   delayed queue parsed cleanly without parked-branches warning ($1 first)" \
      || { echo "  FAIL unexpected warning ($1 first): $(cat "$T/tm-q-$1.out")"; f=1; }
    [ "$calls" = 1 ] && echo "  ok   queue stand-in invoked exactly once ($1 first)" \
      || { echo "  FAIL queue stand-in invoked $calls times ($1 first)"; f=1; }
    q_ok=$(python3 -c '
import re, sys
t = open(sys.argv[1]).read()
mq = re.search(r"^timing: queue ([0-9.]+)s$", t, re.M)
mg = re.search(r"^timing: repo pub .*groups=([0-9.]+)s", t, re.M)
mf = re.search(r"^timing: repo a confidential scope.s repo .*fenced_line=([0-9.]+)s", t, re.M)
q_val = float(mq.group(1)) if mq else -1.0
g_val = float(mg.group(1)) if mg else 0.0
ok = (mq is not None and mf is not None and q_val >= 0.6 and g_val < q_val)
print("ok" if ok else t)
' "$T/tm-q-$1.err")
    [ "$q_ok" = ok ] && echo "  ok   delayed queue attributed to timing: queue ($1 first)" \
      || { echo "  FAIL delayed queue ($1 first): $q_ok"; f=1; }
  done
  exit $f
) || fails=$((fails+1))

[ "$fails" -eq 0 ] && echo "test_repos: all passed" || { echo "test_repos: $fails failed"; exit 1; }
