#!/usr/bin/env bash
# The core's check: where the core, a peer and the private config are found (C2, C3), the private
# values with and without their keys (neutral stand-ins only), the regatta
# CLI, the weekly jobs' host rule (common.weekly_host) and its check row, the gate's table order, its module rows and
# its write through a config symlink, jev's key files, and the shim `regatta shim` makes, under every
# way a caller loads a file (the design's P5), and the transcript reader's last main-chain call.
# Scratch paths only (a copy of the module where a test writes); nothing under ~/.config or ~/.claude is written,
# and the two reads, the autofinish_exclude case's and overlay_refs', are the caller's config dir's `regatta/overlay` marker.
#   bash modules/regatta/tests/check.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/lib/suite.sh"
[ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "regatta's check" "$0" ${1+"$@"} || exit 2
M="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$M/../.." && pwd)"
# the caller's config dir, read before the scratch one replaces it: the autofinish_exclude case names the overlay by it
REAL_RC="${REGATTA_CONFIG:-}" REAL_HOME="$HOME"
T=$(mktemp -d); OC1=; OC2=; trap 'rm -rf "$T" ${OC1:+"$OC1"} ${OC2:+"$OC2"}' EXIT
# the quality gate's binaries (ruff, shellcheck) where sync.py fetched them, read before the config dir moves
QTOOLS="${QUALITY_TOOLS:-${REGATTA_CONFIG:-$HOME/.config/regatta}/tools}"
# a leading ~ (a settings.json or launchd env passes it unexpanded) against the caller's HOME, before HOME moves
case $QTOOLS in "~"|"~"/*) QTOOLS="$REAL_HOME${QTOOLS#\~}" ;; esac
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(GATE_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(AUTOFINISH_CALLER_UNATTENDED\)=.*/\1/p'); do unset "$v"; done
unset GATE_TABLE JEV_ENV_FILE JEV_LOG TYPESAFE_API_KEY TYPESAFE_BASE_URL COST_RATIO SECRETS_DIR SECRETS_REPOS SECRETS_PROJECTS SECRETS_HOST GIT_SSH_COMMAND GIT_SSH
# The interpreter itself, for the two cases that must not start any other process: python3 may be a
# shim script (pyenv's is bash), and bash started in a removed cwd prints "shell-init: error retrieving
# current directory" and, under an unavailable LC_ALL, "setlocale: LC_ALL: cannot change locale" on
# Linux, into the output the case compares (CircleCI's Ubuntu VM, 2026-10-26). Resolved before HOME moves,
# which a shim reads its versions from.
PYBIN="$(python3 -c 'import sys; print(sys.executable)')"
export HOME="$T/home" REGATTA_CONFIG="$T/config"; mkdir -p "$HOME" "$(cfg_own)"
fails=0
py() { python3 -I -c "import sys; sys.path.insert(0, '$M/hooks'); import common; $1"; }
RG="$M/bin/regatta"

python3 - "$M/hooks" "$T/owner-head" <<'PY'
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import common
state = Path(sys.argv[2])
common.write_owner(state, "sess-a", "claude/test-a")
assert common.save_owner_head(state, "sess-a", "claude/test-a", "a" * 40)
assert common.read_owner_head(state, "sess-a", "claude/test-a") == "a" * 40
assert common.read_owner_head(state, "sess-b", "claude/test-a") is None
assert common.read_owner_head(state, "sess-a", "claude/test-b") is None
assert not common.save_owner_head(state, "sess-b", "claude/test-a", "b" * 40)
assert not common.save_owner_head(state, "sess-a", "claude/test-b", "b" * 40)
assert not common.save_owner_head(state, "sess-a", "claude/test-a", "not a commit")
assert common.read_owner_head(state, "sess-a", "claude/test-a") == "a" * 40
(state / common.OWNER_FILE).unlink()
assert not common.save_owner_head(state, "sess-a", "claude/test-a", "b" * 40)
common.write_owner(state, "sess-b", "claude/test-a")
assert common.save_owner_head(state, "sess-b", "claude/test-a", "b" * 40)
assert common.read_owner_head(state, "sess-a", "claude/test-a") is None
for bad in ("{torn", "[]", '{"session":"sess-b","branch":"claude/test-a","head":"bad"}'):
    (state / common.OWNER_HEAD_FILE).write_text(bad)
    assert common.read_owner_head(state, "sess-b", "claude/test-a") is None
with patch.object(Path, "write_text", side_effect=OSError("unwritable")):
    assert not common.save_owner_head(state, "sess-b", "claude/test-a", "b" * 40)
(state / common.OWNER_HEAD_FILE).unlink()
assert common.read_owner_head(state, "sess-b", "claude/test-a") is None
PY
check "$?" 0 "owned HEAD snapshots bind session and branch; missing, torn, foreign and unwritable proof stays unknown"

echo "discovery"
check "$(py 'print(common.regatta_root())')" "$ROOT" "the root is the checkout above the core"
check "$(py 'print(common.CONFIG)')" "$T/config" "REGATTA_CONFIG names the config dir"
check "$(py 'print(common.repos_json())')" "None" "no registry anywhere: repos_json() is None"
check "$(py 'print(common.cloned_repos())')" "[]" "  and cloned_repos() is empty, not an error"
mkdir -p "$T/config/wharf" "$T/home/projects/a/.git"; printf '{"repos": {"a": {}, "b": {}}, "guarded": ["a", 3]}\n' > "$T/reg.json"
ln -s "$T/reg.json" "$T/config/wharf/repos.json"
check "$(py 'print(common.repos_json())')" "$T/config/wharf/repos.json" "the config dir's registry"
check "$(py 'print([p.name for p in common.cloned_repos()])')" "['a']" "  cloned_repos() reads it, no argument"
check "$(py 'print(common.guarded_repos())')" "('a',)" "  guarded_repos() takes its strings"
check "$(CLAUDE_REPOS_JSON=/x py 'print(common.repos_json(), common.REPOS_JSON)')" "/x /x" "CLAUDE_REPOS_JSON wins"

echo "scopes: the confidential flag and the login (knowledge-layers S1)"
HD="$HOME"; PJ="$HD/projects"; mkdir -p "$PJ/k/memory" "$PJ/z-1" "$HD/.claude" "$HD/.claude-w"
git init -q "$PJ/k"; git -C "$PJ/k" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$PJ/k" worktree add -q "$PJ/k-tree" -b w
printf '{"accounts": [{"label": "w", "provider": "claude", "home": "~/.claude-w"}, {"label": "gone", "home": "~/.acct-gone"}]}\n' > "$T/acc.json"
printf '{"repos": {"k": {}, "z-1": {}, "o": {}},\n "scopes": {"node": {"file": "n", "repos": ["k", "z-*"], "confidential": true, "login": "w"},\n  "half": {"file": "h", "repos": ["o"], "confidential": "yes"}}}\n' > "$T/sc.json"
SP() { CLAUDE_REPOS_JSON="$T/sc.json" ACCOUNTS_FILE="$T/acc.json" py "$1"; }
check "$(SP 'print(sorted(common.confidential_scopes()))')" "['node']" "confidential_scopes(): only a real true counts"
check "$(SP 'print(common.scope_members(common.scope_registry()[1]["node"], common.scope_registry()[0]))')" "['k', 'z-1']" \
  "  scope_members(): the named keys, then a glob's"
check "$(SP 'print(common.scope_of_key("z-1"), common.scope_of_key("o"), common.scope_of_key("nope"))')" "node half None" "  scope_of_key()"
check "$(SP 'print(common.scope_login("node"), common.scope_login("half"), common.scope_login("nope"))')" "w None None" "  scope_login()"
check "$(SP 'print(common.scope_marker("node"))')" "confidential:$(printf node | shasum -a 256 | cut -c1-8)" "  scope_marker(): the first 8 hex of the name's sha256, no name (S5)"
check "$(SP 'm = common.scope_marker; print(common.scope_of_marker(m("node")), common.scope_of_marker(m("half")), common.scope_of_marker("node"), common.scope_of_marker(None))')" \
  "node None None None" "  scope_of_marker(): a confidential scope by this registry; an open one, a bare name, none: None"
mk="confidential:$(printf node | shasum -a 256 | cut -c1-8)"
check "$(CLAUDE_REPOS_JSON="$T/sc.json" "$RG" scope-of "$mk"; echo " $?")" "node
 0" "  regatta scope-of <marker>: the scope's name by this registry, exit 0 (seed-from-scope)"
check "$(CLAUDE_REPOS_JSON="$T/sc.json" "$RG" scope-of "$mk/0bench00 on studio")" "node" "    a whole Seeded-By value reads as its marker"
CLAUDE_REPOS_JSON="$T/sc.json" "$RG" scope-of "confidential:$(printf half | shasum -a 256 | cut -c1-8)" 2>/dev/null; check "$?" 1 "    an open scope's marker: exit 1, no name"
CLAUDE_REPOS_JSON="$T/sc.json" "$RG" scope-of node 2>/dev/null; check "$?" 2 "    a bare name is no marker: exit 2"
head -c 30 "$T/sc.json" > "$T/sc-torn.json"; CLAUDE_REPOS_JSON="$T/sc-torn.json" "$RG" scope-of "$mk" 2>/dev/null; check "$?" 2 "    a torn registry: exit 2, never a guess"
check "$(SP 'print([str(p.relative_to(common.PROJECTS)) for p in common.confidential_roots()])')" "['k', 'z-1']" "  confidential_roots(): each repo's checkout"
check "$(SP 'print([p.name for p in common.login_dirs()])')" "['.claude', '.claude-w']" "  login_dirs(): ~/.claude and each row's dir that exists"
out=$(SP 'print("\n".join(str(p) for p in common.scope_paths("node")))')
WT="$(cd "$PJ/k-tree" && pwd -P)"   # git names it by its real path
check "$(printf '%s\n' "$out" | grep -c .)" 11 "  scope_paths(): 2 checkouts + 1 worktree, 2 transcript dirs, a slug folder per login (2) per tree (3)"
printf '%s\n' "$out" | grep -qx "$WT"; check $? 0 "    the worktree, from git worktree list"
printf '%s\n' "$out" | grep -qx "$PJ/k"; check $? 0 "    the checkout by its projects path, once (its real path is no second entry)"
printf '%s\n' "$out" | grep -qx "$PJ/transcripts/z-1"; check $? 0 "    the transcripts folder by the repo's name"
printf '%s\n' "$out" | grep -qx "$HD/.claude-w/projects/$(printf '%s' "$WT" | sed 's/[^A-Za-z0-9]/-/g')"; check $? 0 "    a login's slug folder for the worktree (its transcripts and memory)"
check "$(SP 'print(common.scope_paths("nope"), common.confidential_scopes(path="/no/such"))')" "[] {}" "  an unknown scope, an unreadable registry: empty, no error"
# a git that gives no answer (out of time, or a repo it refuses) is not "no worktrees": they left every fence
mkdir -p "$T/badgit"
NG() { printf '#!/bin/sh\n%s\n' "$1" > "$T/badgit/git"; chmod +x "$T/badgit/git"; PATH="$T/badgit:$PATH" SP 'import subprocess as s; run = s.run
s.run = lambda *a, **k: run(*a, **dict(k, timeout=0.5))   # the 10 s, shortened
m, tree = common.scope_match("node"), "'"$WT"'"
print(tree in map(str, common.scope_paths("node")), m(tree + "/x"), common.gather_fence()(tree + "/x"), m(str(common.PROJECTS / "o")))'; }
check "$(NG 'exec sleep 3') / $(NG 'exit 128')" "True True fenced False / True True fenced False" \
  "  a git that never answers, or refuses the repo: the worktree is still the scope's, and still fenced"
# a worktree whose path is not UTF-8 (cr-s4-redo S1): git prints its raw bytes. APFS refuses such a name, so git's own
# record of the tree says it and no folder is made
git init -q "$PJ/odd"; git -C "$PJ/odd" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$PJ/odd" worktree add -q "$PJ/odd-tree" -b w; printf '%s/odd-\377/.git\n' "$PJ" > "$PJ/odd/.git/worktrees/odd-tree/gitdir"
printf '{"repos": {"odd": {}}, "scopes": {"far": {"file": "f", "repos": ["odd"], "confidential": true}}}\n' > "$T/oddtree.json"
OT() { CLAUDE_REPOS_JSON="$T/oddtree.json" ACCOUNTS_FILE="$T/acc.json" py "$1" 2>&1 | tail -1; }
check "$(OT 'print([ascii(p.name) for p in common.scope_paths("far") if p.name.startswith("odd-") and p.parent == common.PROJECTS])')" \
  "[\"'odd-\\\\udcff'\"]" "  a worktree path that is not UTF-8 is read as it stands, never a traceback"
check "$(OT 'm = common.scope_match("far"); print(m(str(common.PROJECTS / "odd-\udcff" / "x")), m(str(common.PROJECTS / "k")))')" \
  "True False" "    and scope_match() still takes a path inside it, and no other repo's"
git -C "$PJ/odd" worktree add -q "$PJ/far-"$'\342\200\250'"line" -b line
check "$(OT 'print([ascii(p.name) for p in common.scope_paths("far") if p.name.startswith("far-") and p.parent.name == "projects"])')" \
  "[\"'far-\\\\u2028line'\"]" "  a worktree path that holds a U+2028 is read whole"
head -c 40 "$T/sc.json" > "$T/torn.json"; printf '{"repos": {"a": {}}, "scopes": {"x": {"repos": 5}, "y": 3}}\n' > "$T/odd.json"
check "$(SP 'print(common.registry_unreadable(), common.registry_unreadable(path="/no/such"), common.registry_unreadable(path="'"$T/torn.json"'"))')" \
  "False False True" "  registry_unreadable(): a torn file is, a good one or none is not (the fence fails closed on it)"
ln -s "$T/moved.json" "$T/dangling.json"
check "$(SP 'print(common.registry_unreadable(path="'"$T/dangling.json"'"))')" "True" "  a registry link whose target moved is unreadable too"
mkdir -p "$T/dcfg/wharf"; ln -s "$T/moved.json" "$T/dcfg/wharf/repos.json"
check "$(REGATTA_CONFIG="$T/dcfg" py 'print(common.registry_unreadable())')" "True" "  the config's own repos.json link, dangling: unreadable, not absent"
check "$(SP 'print(common.scope_of_key("a", path="'"$T/odd.json"'"), common.scope_paths("x", path="'"$T/odd.json"'"))')" "None []" \
  "  a malformed scope: no member, no error"
# S6's fifth landing review: a confidential scope whose `repos` is no list read as no members, which is open, in
# every fence that asks registry_unreadable() (gather_fence, sheep_gate, account pick): torn in read_registry now
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": "k", "confidential": true}}}\n' > "$T/strrepos.json"
check "$(SP 'print(common.registry_unreadable(path="'"$T/strrepos.json"'"), common.read_registry(path="'"$T/strrepos.json"'")[0], common.registry_unreadable(path="'"$T/odd.json"'"))')" \
  "True None False" "  a confidential scope whose repos is a string: unreadable, as torn (an open scope's odd value is not)"
check "$(SP 'import json
try: print(common.scope_of_repo("k", reg=json.load(open("'"$T/strrepos.json"'"))))
except TypeError as e: print("raises", e)')" "raises scope 'node': \`repos\` is str, not a list" \
  "  scope_of_repo() raises on a string, as on 5: never a character-by-character read that finds no member"
check "$(SP 'print(common.scope_of_repo("k", reg={"scopes": {"odd": {"repos": "k"}, "node": {"repos": ["k"]}}})[0])')" "node" \
  "  an open scope's string is no member, never a raise (berth, usage-report, ops walk every scope; the sixth landing review)"
mkdir -p "$T/nogit"
cat > "$T/scope-sheep.py" <<'PY'
import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, sys.argv[1])
import common

scratch, projects = Path(sys.argv[2]), common.PROJECTS
registry = scratch / "sheep.json"
os.environ["CLAUDE_REPOS_JSON"] = str(registry)
block = {"publish": "pages", "team": "t-work"}
scope = {"repos": ["k", "z-*"], "confidential": True, "sheep": block}
base = {"repos": {"k": {}}, "scopes": {"umbrella": {"repos": ["*"]}, "work": scope}}
fails = 0

def check(cond, label):
    global fails
    print(("  ok   " if cond else "  FAIL ") + "scope_sheep: " + label)
    fails += not cond

registry.write_text(json.dumps(base))
for path in (projects / "k", projects / "k-tree"):
    check(common.scope_sheep(path) == block, "checkout or linked worktree: " + str(path))
here = os.getcwd()
(scratch / "elsewhere").mkdir(exist_ok=True)
(scratch / "elsewhere/k").write_text("an unrelated file named k")
try:
    os.chdir(projects)
    check(common.scope_sheep("k") == block, "a relative spelling is read from the cwd: k in projects")
    os.chdir(scratch / "elsewhere")
    check(common.scope_sheep("k") is None, "a relative spelling is no registry key: a file k elsewhere is fenced")
    os.chdir(projects / "k")
    check(common.scope_sheep("memory/../memory/doc.md") is None, "a `..` spelling of a file not there yet: None (missing)")
finally:
    os.chdir(here)
doc = projects / "k/memory/doc.md"
doc.write_text("a doc")
check(common.scope_sheep(doc) == block, "a file resolves through its git checkout")
check(common.scope_sheep(projects / "k/memory/../memory/doc.md") == block, "  a `..` spelling is the file realpath opens: k's Team")
check(common.scope_sheep(projects / "k/.claude/worktrees/topic") is None,
      "a worktree spelling that does not exist: None (the file the OS opens is judged)")
subprocess.run(["git", "init", "-q", str(projects / "z-unlisted")], check=True)
check(common.scope_sheep(projects / "z-unlisted") is None,
      "a confidential glob over a folder the registry does not name grants nothing (docs/sheep-scope-rule-2026-11-07.md)")
check(common.scope_sheep(projects / "z-unlisted", reg=dict(base, repos={"k": {}, "z-unlisted": {}})) == block,
      "  registered, the glob takes its key; an open umbrella hides no confidential scope")
check(common.scope_sheep(scratch / "elsewhere/k") is None,
      "a matching folder name alone grants nothing (an existing file k outside git)")
for value in (None, "", "unknown"):
    check(common.scope_sheep(value) is None, "no path or no matching scope: " + repr(value))
for value in (None, {}, [], "pages", {"publish": "pages"}, {"team": "t-work"},
              {"publish": "unknown", "team": "t-work"}, {"publish": [], "team": "t-work"},
              {"publish": "pages", "team": ""}, {"publish": "pages", "team": " "},
              {"publish": "pages", "team": 7}, {"publish": "pages", "team": "--other"}):
    reg = copy.deepcopy(base)
    reg["scopes"]["work"]["sheep"] = value
    check(common.scope_sheep(projects / "k", reg=reg) is None, "invalid block: " + repr(value))
reg = copy.deepcopy(base)
del reg["scopes"]["work"]["sheep"]
check(common.scope_sheep(projects / "k", reg=reg) is None, "absent block stays fenced")
for flag in (False, "true", None):
    reg = copy.deepcopy(base)
    reg["scopes"]["work"]["confidential"] = flag
    check(common.scope_sheep(projects / "k", reg=reg) is None, "only a real confidential true grants")
reg = copy.deepcopy(base)
reg["scopes"]["work"]["sheep"] = {"publish": "all", "team": "t-next"}
check(common.scope_sheep(projects / "k", reg=reg) == reg["scopes"]["work"]["sheep"],
      "all and another Team read as written")
for entries in (["*"], [str(projects / "k")]):
    reg = copy.deepcopy(base)
    reg["scopes"]["second"] = {"repos": entries, "confidential": True}
    check(common.scope_sheep(projects / "k", reg=reg) is None,
          "two confidential takers, one without a block: fenced")
    reg["scopes"]["second"]["sheep"] = block
    reg["scopes"] = dict(reversed(list(reg["scopes"].items())))
    check(common.scope_sheep(projects / "k", reg=reg) is None,
          "two takers with the same block, reversed order: still fenced")
alias = scratch / "sheep-alias"
alias.symlink_to(projects / "k", target_is_directory=True)
for entry in (str(projects / "k"), str(alias), str(projects / "z-*")):
    reg = {"repos": {"z-unlisted": {}}, "scopes": {"work": dict(scope, repos=[entry])}}
    target = projects / ("z-unlisted" if entry.endswith("z-*") else "k")
    check(common.scope_sheep(target, reg=reg) == block, "absolute entry or glob: " + entry)
check(common.scope_sheep(projects / "z-unlisted", reg={"scopes": {"work": dict(scope, repos=[str(projects / "z-*")])}}) is None,
      "  an absolute glob over an unregistered folder: None")
# A checkout linked into projects keeps its registry key, even though Git names its
# physical path. Neither spelling may hide another confidential taker.
physical = scratch / "physical"
subprocess.run(["git", "init", "-q", str(physical)], check=True)
(physical / "docs").mkdir()
(physical / "docs/memo.md").write_text("a doc")
linked = projects / "linked"
linked.symlink_to(physical, target_is_directory=True)
linked_scope = dict(scope, repos=["linked"])
reg = {"scopes": {"work": linked_scope}}
for target in (linked, linked / "docs", linked / "docs/memo.md"):
    check(common.scope_sheep(target, reg=reg) == block,
          "a symlinked checkout's key survives Git resolution: " + str(target))
    for entries in (["*"], [str(physical)]):
        reg = {"scopes": {"work": dict(linked_scope), "other": {
            "repos": entries, "confidential": True,
            "sheep": {"publish": "pages", "team": "t-other"}}}}
        reg["scopes"]["work"].pop("sheep")
        check(common.scope_sheep(target, reg=reg) is None,
              "a symlink's unconfigured scope fences a second Team: " + str(entries))
        reg["scopes"] = dict(reversed(list(reg["scopes"].items())))
        check(common.scope_sheep(target, reg=reg) is None,
              "the two symlink takers stay fenced in reversed order")
    reg = {"scopes": {"work": linked_scope}}
# `linked` is registered: a glob takes configured keys only, so `link*` meets the checkout through it
for work_entries in (["linked"], ["link*"]):
    for entries in (["*"], [str(physical)]):
        reg = {"repos": {"linked": {}}, "scopes": {"work": {"repos": work_entries, "confidential": True}, "other": {
            "repos": entries, "confidential": True,
            "sheep": {"publish": "pages", "team": "t-other"}}}}
        for resolved_target in (physical, physical / "docs", physical / "docs/memo.md"):
            check(common.scope_sheep(resolved_target, reg=reg) is None,
                  "resolved spelling of a symlinked checkout still meets %s: %s" % (work_entries, resolved_target.name))
            rev = dict(reg, scopes=dict(reversed(list(reg["scopes"].items()))))
            check(common.scope_sheep(resolved_target, reg=rev) is None,
                  "  and stays fenced in reversed order: %s" % resolved_target.name)
# A file link is judged by the file it resolves to (keel publishes that file): a doc in k linking
# to confidential b's doc is b's file, b's Team when b has one, else None; never k's.
other = projects / "b"
subprocess.run(["git", "init", "-q", str(other)], check=True)
(other / "docs").mkdir()
(other / "docs/own.md").write_text("b's doc")
link = projects / "k/memory/from-b.md"
link.symlink_to(other / "docs/own.md")
b_block = {"publish": "pages", "team": "t-b"}
for b_scope in ({"repos": ["b"], "confidential": True, "sheep": b_block},
                {"repos": ["b"], "confidential": True}):
    want = b_scope.get("sheep")
    reg = {"scopes": {"work": dict(scope), "bee": dict(b_scope)}}
    check(common.scope_sheep(link, reg=reg) == want,
          "a file link from k into b is b's file, never k's Team: " + str(sorted(b_scope)))
    reg["scopes"] = dict(reversed(list(reg["scopes"].items())))
    check(common.scope_sheep(link, reg=reg) == want, "  and in reversed order")
reg = {"scopes": {"bee": {"repos": ["b"], "confidential": True, "sheep": b_block}}}
check(common.scope_sheep(other / "docs/own.md", reg=reg) == b_block, "the link's target alone keeps its Team")
# Every folder above a spelling is keyed too: a plain folder, a clone nested in b's folder and
# b's submodule each meet b's scope, so a link to them from k is two takers, fenced.
gitc = ["git", "-c", "user.name=t", "-c", "user.email=t", "-c", "protocol.file.allow=always"]
(projects / "z-secret/docs").mkdir(parents=True)
(projects / "z-secret/docs/m.md").write_text("a plain doc")
nested = other / "nested"
subprocess.run(["git", "init", "-q", str(nested)], check=True)
(nested / "n.md").write_text("nested")
lib = scratch / "lib-src"
subprocess.run(["git", "init", "-q", str(lib)], check=True)
(lib / "docs").mkdir()
(lib / "docs/libdoc.md").write_text("lib")
subprocess.run(gitc + ["-C", str(lib), "add", "-A"], check=True)
subprocess.run(gitc + ["-C", str(lib), "commit", "-qm", "lib"], check=True)
subprocess.run(gitc + ["-C", str(other), "submodule", "-q", "add", str(lib), "vendor/lib"],
               check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
both = {"scopes": {"work": dict(scope), "bee": {"repos": ["b", "z-secret"], "confidential": True,
                                                 "sheep": b_block}}}
check(common.scope_sheep(projects / "z-secret/docs/m.md", reg=both) is None,
      "a plain folder listed by one scope and globbed by another: fenced")
for name, target in (("a nested clone", nested / "n.md"),
                     ("a submodule", other / "vendor/lib/docs/libdoc.md")):
    via = projects / ("k/memory/to-" + name.split()[-1] + ".md")
    via.symlink_to(target)
    check(common.scope_sheep(via, reg=both) is None, "a file link into " + name + " of b: fenced")
# An ancestor key fences, never grants: content no scope takes by its own key reads None,
# though its folder sits inside b (a submodule, a nested clone, a clone in b's worktree).
reg = {"scopes": {"bee": {"repos": ["b"], "confidential": True, "sheep": b_block},
                  "cee": {"repos": ["c"], "confidential": True}}}
check(common.scope_sheep(other / "vendor/lib/docs/libdoc.md", reg=reg) is None,
      "a submodule inside b is not b's: fenced")
check(common.scope_sheep(nested / "n.md", reg=reg) is None, "a clone nested in b's folder: fenced")
check(common.scope_sheep(other / "docs/own.md", reg=reg) == b_block, "b's own doc keeps b's Team")
wt_clone = projects.joinpath("k", ".claude", "worktrees", "t", "ref", "c")
subprocess.run(["git", "init", "-q", str(wt_clone)], check=True)
(wt_clone / "s.md").write_text("c's text")
check(common.scope_sheep(wt_clone / "s.md", reg=base) is None,
      "a clone made inside k's worktree is not k: fenced")
abs_wt_clone = physical.joinpath(".claude", "worktrees", "t", "ref", "c")
subprocess.run(["git", "init", "-q", str(abs_wt_clone)], check=True)
(abs_wt_clone / "s.md").write_text("c's text")
check(common.scope_sheep(abs_wt_clone / "s.md",
                         reg={"scopes": {"work": dict(scope, repos=[str(physical)])}}) is None,
      "a clone made inside an absolute-entry repo's worktree is not that repo: fenced")
dir_link = projects / "k/memory/to-b-docs"
dir_link.symlink_to(other / "docs", target_is_directory=True)
check(common.scope_sheep(dir_link / "own.md", reg=both) == b_block,
      "a folder link from k into a subfolder of b is b's file: b's Team, never k's")
here = os.getcwd()
os.chdir(projects / "z-secret/docs")
try:
    check(common.scope_sheep("m.md", reg=both) is None,
          "a relative spelling walks its folders too: fenced as the absolute one is")
finally:
    os.chdir(here)
open_o = projects / "o"
subprocess.run(gitc + ["init", "-q", str(open_o)], check=True)
(open_o / "doc.md").write_text("o's text")
subprocess.run(gitc + ["-C", str(open_o), "add", "-A"], check=True)
subprocess.run(gitc + ["-C", str(open_o), "commit", "-qm", "o"], check=True)
o_wt = projects.joinpath("k", ".claude", "worktrees", "ow")
subprocess.run(gitc + ["-C", str(open_o), "worktree", "add", "-q", str(o_wt)], check=True,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
check(common.scope_sheep(o_wt / "doc.md", reg=base) is None,
      "another repo's worktree placed in k's worktrees is not k: fenced")
o_kx = projects / "kx"
subprocess.run(gitc + ["-C", str(open_o), "worktree", "add", "-q", str(o_kx)], check=True,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
check(common.scope_sheep(o_kx / "doc.md", reg={"scopes": {"work": dict(scope, repos=["k", "k*"])}}) is None,
      "an open repo's worktree at a folder a glob takes is not that key's repo: fenced")
glob_clone = projects.joinpath("z-unlisted", "ref", "c")
subprocess.run(["git", "init", "-q", str(glob_clone)], check=True)
(glob_clone / "c.md").write_text("c's text")
check(common.scope_sheep(glob_clone / "c.md", reg=base) is None,
      "a clone nested in a glob member's checkout is not that member: fenced")
subprocess.run(gitc + ["init", "-q", str(projects / "transcripts")], check=True)
(projects / "transcripts/k").mkdir(parents=True, exist_ok=True)
(projects / "transcripts/k/x.md").write_text("x")
(projects / "transcripts/other").mkdir(parents=True, exist_ok=True)
(projects / "transcripts/other/x.md").write_text("x")
tee_block = {"publish": "pages", "team": "t-tee"}
tee = {"repos": {"k": {}}, "scopes": {
    "tee": {"repos": ["t*"], "confidential": True, "sheep": tee_block},
    "work": {"repos": ["k"], "confidential": True}}}
check(common.scope_sheep(projects / "transcripts/other/x.md", reg=tee) is None,
      "transcripts stays fenced though a confidential glob takes it")
subprocess.run(gitc + ["init", "-q", str(projects / "tax-archive")], check=True)
(projects / "tax-archive/y.md").write_text("y")
check(common.scope_sheep(projects / "tax-archive/y.md", reg=tee) is None,
      "  (unregistered, tee's glob takes no folder: None)")
tee_tax = dict(tee, repos={"k": {}, "tax-archive": {}})
check(common.scope_sheep(projects / "tax-archive/y.md", reg=tee_tax) == tee_block,
      "  (control: registered and unguarded, tee's glob grants it)")
check(common.scope_sheep(projects / "tax-archive/y.md", reg=dict(tee_tax, guarded=["tax-archive"])) is None,
      "a guarded repo stays fenced though a confidential glob takes it")
check(common.scope_sheep(projects / "tax-archive/y.md", reg=dict(tee_tax, guarded=["Tax-Archive"])) is None,
      "  the guarded name is matched case-folded")
# A clone nested in a plain guarded folder, and a guarded repo linked into PROJECTS judged by its
# resolved spelling (what keel passes), stay fenced too (the landing review's round 2).
(projects / "films").mkdir(exist_ok=True)
subprocess.run(gitc + ["init", "-q", str(projects / "films/reel")], check=True)
(projects / "films/reel/r.md").write_text("r")
fee_block = {"publish": "pages", "team": "t-fee"}
fee = {"repos": {"films/reel": {}}, "scopes": {"fee": {"repos": ["films/*"], "confidential": True, "sheep": fee_block}}}
check(common.scope_sheep(projects / "films/reel/r.md", reg=fee) == fee_block,
      "  (control: an unguarded group's registered clone keeps its Team)")
check(common.scope_sheep(projects / "films/reel/r.md", reg=dict(fee, repos={})) is None,
      "  (unregistered, the group's glob takes nothing)")
check(common.scope_sheep(projects / "films/reel/r.md", reg=dict(fee, guarded=["films"])) is None,
      "a clone nested in a plain guarded folder stays fenced")
vault_real = scratch / "vault-real"
subprocess.run(gitc + ["init", "-q", str(vault_real)], check=True)
(vault_real / "d.md").write_text("d")
(projects / "_vlt").symlink_to(vault_real)
vee_block = {"publish": "pages", "team": "t-vee"}
vee = {"scopes": {"vee": {"repos": [str(vault_real)], "confidential": True, "sheep": vee_block}}}
check(common.scope_sheep(vault_real / "d.md", reg=vee) == vee_block,
      "  (control: unguarded, the resolved spelling keeps its Team)")
check(common.scope_sheep(vault_real / "d.md", reg=dict(vee, guarded=["_vlt"])) is None,
      "a guarded repo linked into PROJECTS stays fenced by its resolved spelling")
real_config_read = common.config_read
with patch.object(common, "config_read",
                  lambda n: (None, "unreadable") if n == "regatta/guarded" else real_config_read(n)):
    check(common.scope_sheep(projects / "films/reel/r.md", reg=fee) is None,
          "a regatta/guarded that does not read fences everything")
    with patch.object(common, "config_read",
                      lambda n: (None, None) if n == "regatta/guarded" else real_config_read(n)), \
         patch.object(common, "overlay_installed", return_value=True):
        check(common.scope_sheep(projects / "films/reel/r.md", reg=fee) is None,
              "  and so does one gone on an overlay host (sheep_gate's PRIVATE_UNREAD)")
# round 3: an NFC guarded name nested below PROJECTS, a guarded link judged by its resolved spelling
# when written in another case, and a second hard link to a guarded file
import unicodedata
cafe = unicodedata.normalize("NFC", "caf\u00e9")
grp_reel = projects / "grp" / cafe / "reel"
grp_reel.mkdir(parents=True)
subprocess.run(gitc + ["init", "-q", str(grp_reel)], check=True)
(grp_reel / "r.md").write_text("r")
gee_block = {"publish": "pages", "team": "t-gee"}
gee = {"repos": {"grp/%s/reel" % cafe: {}}, "scopes": {"gee": {"repos": ["grp/*/*"], "confidential": True, "sheep": gee_block}}}
check(common.scope_sheep(grp_reel / "r.md", reg=gee) == gee_block, "  (control: an unguarded registered nested clone keeps its Team)")
check(common.scope_sheep(grp_reel / "r.md", reg=dict(gee, guarded=[cafe])) is None,
      "an NFC guarded name nested below PROJECTS fences it")
store = scratch / "elsewhere/store"
subprocess.run(gitc + ["init", "-q", str(store)], check=True)
(store / "x.md").write_text("x")
(projects / "Vault").symlink_to(store)
see_block = {"publish": "pages", "team": "t-see"}
see = {"scopes": {"see": {"repos": [str(store)], "confidential": True, "sheep": see_block}}}
check(common.scope_sheep(store / "x.md", reg=see) == see_block, "  (control: unguarded, the store keeps its Team)")
check(common.scope_sheep(store / "x.md", reg=dict(see, guarded=["Vault"])) is None,
      "a guarded link written in capitals fences its resolved spelling")
subprocess.run(gitc + ["init", "-q", str(projects / "conf")], check=True)
(projects / "_hv").mkdir()
(projects / "_hv/secret.md").write_text("s")
os.link(projects / "_hv/secret.md", projects / "conf/linked.md")
(projects / "conf/own.md").write_text("o")
cee_block = {"publish": "pages", "team": "t-cee"}
cee = {"scopes": {"cee": {"repos": ["conf"], "confidential": True, "sheep": cee_block}}}
check(common.scope_sheep(projects / "conf/own.md", reg=cee) == cee_block, "  (control: conf's own doc keeps its Team)")
check(common.scope_sheep(projects / "conf/linked.md", reg=cee) is None, "a second hard link is fenced")
check(common.scope_sheep(projects / "transcripts/k/x.md", reg=tee) is None,
      "a folder the fence gives to a second scope (k's transcripts) is two takers: fenced")
check(common.scope_sheep(projects / "transcripts/K/x.md", reg=dict(tee, repos={"k": {}, "transcripts": {}})) is None,
      "  a case-swapped transcript spelling, transcripts registered: fenced (APFS; on a case-sensitive disk the path is missing)")
# the finish review (2026-11-09): each fence below had no case that failed when it was removed
check(common.scope_sheep(projects / "transcripts/other/x.md", reg={"repos": {"transcripts": {}}, "scopes": {
    "tee": {"repos": ["t*"], "confidential": True, "sheep": tee_block}}}) is None,
      "transcripts registered and taken by one confidential glob alone: fenced (always guarded)")
nfd_dir = projects / ("transcripts/cafe" + "\u0301")
nfd_dir.mkdir(exist_ok=True)
(nfd_dir / "x.md").write_text("x")
nfc_reg = {"scopes": {
    "tee": {"repos": ["t*"], "confidential": True, "sheep": tee_block},
    "acc": {"repos": ["transcripts/caf\u00e9"], "confidential": True}}}
check(common.scope_sheep(nfd_dir / "x.md", reg=nfc_reg) is None,
      "  an NFD path against an NFC confidential key under transcripts: fenced")
(scratch / "nogit").mkdir(exist_ok=True)
(scratch / "nogit/doc.md").write_text("outside git")   # it exists, so the GIT_DIR case below reaches git
# The landing review's round 3 and Argon's round 4: a link key grants only a named link to a checkout outside projects;
# GIT_* and a hand-made or stale unpruned .git grant nothing; k's worktree nested in its worktree is k's.
def _git(*a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def _repo(p):
    p.mkdir(parents=True, exist_ok=True); _git("init", "-q", str(p)); _git("-C", str(p), "commit", "-q", "--allow-empty", "-m", "i")
    return p
ob = _repo(projects / "ob"); (ob / "o.md").write_text("open")
hold = projects / "z-hold"; hold.mkdir()
(hold / "ln").symlink_to(ob, target_is_directory=True)
check(common.scope_sheep(hold / "ln/o.md", reg=base) is None,
      "a link to an open repo inside a folder a confidential glob takes: fenced (its link key is no grant)")
check(common.scope_sheep(ob / "o.md", reg=base) is None, "  the open repo's doc by its own path: fenced")
far = _repo(scratch / "far-repo"); (far / "f.md").write_text("far")
(hold / "far").symlink_to(far, target_is_directory=True)
check(common.scope_sheep(hold / "far/f.md", reg=base) is None,
      "a link to a repo outside projects inside a glob's folder: fenced")
(projects / "z-ali").symlink_to(ob, target_is_directory=True)
check(common.scope_sheep(projects / "z-ali/o.md", reg={"scopes": {"work": dict(scope, repos=["k", "z-ali"])}}) == block,
      "a projects/key link a confidential scope names, to an unregistered repo in projects: the scope's Team (its key)")
check(common.scope_sheep(projects / "z-ali/o.md", reg={"repos": {"ob": {}}, "scopes": {"work": dict(scope, repos=["k", "z-ali"])}}) is None,
      "  with the repo registered by its own key too, the keys disagree: fenced")
check(common.scope_sheep(ob / "o.md", reg={"scopes": {"work": dict(scope, repos=["k", "z-ali"]),
                                                       "other": {"repos": ["o*"], "confidential": True}}}) is None,
      "  and another confidential glob that takes the checkout's own key fences it (the review's fence 6b)")
check(common.scope_sheep(projects / "z-ali/o.md", reg={"scopes": {"work": dict(scope, repos=["k", "z-ali"]),
                                                                 "other": {"repos": ["z-al*/*"], "confidential": True}}}) is None,
      "  and so does one that takes the given spelling (6b)")
check(common.scope_sheep(ob / "o.md", reg={"scopes": {"work": dict(scope, repos=["k", "z-ali"]),
                                                       "other": {"repos": ["o?"], "confidential": True}}}) is None,
      "  a glob that takes the checkout's own key and not the file's spelling fences it too (6b, the own half)")
check(common.scope_sheep(ob / "o.md", reg={"scopes": {
    "work": {"repos": ["z-ali"], "confidential": True},
    "other": {"repos": ["ob"], "confidential": True, "sheep": {"publish": "pages", "team": "t-other"}}}}) is None,
      "  and a confidential projects/key link to that repo fences a second scope on its own path")
vrepo = _repo(scratch / "vrepo")
(projects / "gl").symlink_to(vrepo, target_is_directory=True)
_git("-C", str(vrepo), "worktree", "add", "-q", "-b", "vwt-br", str(scratch / "vwt"))
(scratch / "vwt/v.md").write_text("v")
v_block = {"publish": "pages", "team": "t-v"}
v_reg = {"scopes": {"v": {"repos": [str(vrepo)], "confidential": True, "sheep": v_block}}}
check(common.scope_sheep(scratch / "vwt/v.md", reg=v_reg) == v_block,
      "  (control: a worktree outside projects of a repo a scope lists by path keeps its Team)")
check(common.scope_sheep(scratch / "vwt/v.md", reg=dict(v_reg, guarded=["gl"])) is None,
      "a guarded repo's worktree outside its guarded folder: fenced by its checkout")
phys = _repo(scratch / "phys-repo"); (phys / "m.md").write_text("m")
(projects / "lk").symlink_to(phys, target_is_directory=True)
check(common.scope_sheep(projects / "lk/m.md", reg={"scopes": {"work": dict(scope, repos=["lk"])}}) == block,
      "  a projects/key link a scope names, to a checkout outside projects: its Team")
b_ext = scratch / "b-ext"
# b has no commit yet (an unborn HEAD): before git 2.42 `worktree add -b` there fails, so the branch starts
# at an empty-tree commit of its own and b's HEAD and index stay as the cases above left them
_empty = subprocess.run(["git", "-C", str(other), "hash-object", "-t", "tree", "/dev/null"],
                        check=True, capture_output=True, text=True).stdout.strip()
_root = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(other), "commit-tree",
                        _empty, "-m", "b-ext"], check=True, capture_output=True, text=True).stdout.strip()
_git("-C", str(other), "worktree", "add", "-q", "-b", "b-ext-br", str(b_ext), _root)
in_b_slug = _repo(Path.home().joinpath(".claude", "projects", common.project_slug(b_ext.resolve()), "sub"))
(in_b_slug / "s.md").write_text("s")
multi = {"repos": {"k": {}, "b": {}}, "scopes": {
    "work": dict(scope), "bee": {"repos": ["b"], "confidential": True}}}
slug_reg = {"repos": {"b": {}}, "scopes": {
    "work": {"repos": [str(in_b_slug)], "confidential": True, "sheep": block},
    "bee": {"repos": ["b"], "confidential": True}}}
os.environ["GIT_DIR"] = str(projects / "k/.git/worktrees/k-tree")   # as git exports it to a hook in k-tree
try:
    check(common.scope_sheep(scratch / "nogit/doc.md", reg=base) is None,
          "a caller's GIT_DIR (a hook in k's worktree) grants nothing outside git")
    check(common.scope_sheep(projects / "k/memory/doc.md", reg=base) == block,
          "  and changes no answer: k's own doc keeps its Team")
    check(common.scope_sheep(projects / "k/memory/doc.md", reg=multi) == block,
          "  nor poisons scope_paths on a multi-scope registry: k keeps its Team")
    os.environ["GIT_DIR"] = str(open_o / ".git/worktrees/ow")
    check(common.scope_sheep(in_b_slug / "s.md", reg=slug_reg) == block,
          "  a repo a scope lists by its own path keeps that Team, though it sits in b's slug folder (configuration: scopes check)")
finally:
    del os.environ["GIT_DIR"]
for name, make in (("link", lambda d: (d / ".git").symlink_to(projects / "k/.git", target_is_directory=True)),
                   ("gitdir file", lambda d: (d / ".git").write_text("gitdir: %s\n" % (projects / "k/.git")))):
    d = scratch / ("open-" + name.replace(" ", "-")); d.mkdir(); make(d); (d / "o.md").write_text("o")
    check(common.scope_sheep(d / "o.md", reg=base) is None,
          "a .git %s to k's .git in an open folder, no worktree git lists: fenced" % name)
nested = projects.joinpath("k-tree", ".claude", "worktrees", "n")
_git("-C", str(projects / "k-tree"), "worktree", "add", "-q", "-b", "n-nested", str(nested)); (nested / "n.md").write_text("n")
check(common.scope_sheep(nested / "n.md", reg=base) == block, "k's worktree nested in k's worktree: k's Team")
stale_wt = scratch / "stale-wt"
_git("-C", str(projects / "k"), "worktree", "add", "-q", "-b", "stale-br", str(stale_wt))
shutil.rmtree(stale_wt)
_repo(stale_wt)
kw_in_stale = stale_wt / "sub/kw"
_git("-C", str(projects / "k"), "worktree", "add", "-q", "-b", "kw-stale-br", str(kw_in_stale))
(kw_in_stale / "doc.md").write_text("d")
check(common.scope_sheep(kw_in_stale / "doc.md", reg=base) == block,
      "k's worktree below an unpruned stale worktree path is still k's: k's Team (git lists it)")
(stale_wt / "s.md").write_text("s")
check(common.scope_sheep(stale_wt / "s.md", reg=base) is None,
      "  the other repo now at the stale path is no k: fenced")
saved_home, saved_cwd = os.environ.get("HOME"), os.getcwd()
(projects / "rel-h").symlink_to(projects, target_is_directory=True)
gone_cwd = scratch / "gone-cwd"; gone_cwd.mkdir()
tl = "~"
try:
    os.chdir(projects)
    for bad_h in ("rel-h", "", str(projects)):
        os.environ["HOME"] = bad_h
        check(common.scope_sheep(tl + "/k/memory/doc.md", reg=base) is None,
              "a tilde spelling is never expanded (HOME %r, where it would name k): None" % bad_h)
    os.environ["HOME"] = saved_home
    os.chdir(gone_cwd); gone_cwd.rmdir()
    check(common.scope_sheep(projects / "k/memory/doc.md", reg=base) == block,
          "an absolute path still resolves its Team when the caller's cwd is gone")
finally:
    os.environ["HOME"] = saved_home
    os.chdir(saved_cwd)
    (projects / "rel-h").unlink()
check(common.scope_sheep_problem(None) is None and common.scope_sheep_problem("sheep") is None,
      "scope_sheep_problem never raises on a non-dict scope")
for bad_reg in ({"repos": [], "scopes": base["scopes"]}, {"repos": {}, "scopes": []}):
    check(common.scope_sheep(projects / "k", reg=bad_reg) is None,
          "malformed snapshot container is fenced")
locked = projects / "k/locked"
locked.mkdir()
(locked / "x.md").write_text("x")
locked.chmod(0)
try:
    check(os.geteuid() == 0 or common.scope_sheep(locked / "x.md", reg=base) is None,
          "a path under an unreadable folder: None, never a raise")
finally:
    locked.chmod(0o755)
# Globs judge configured keys only, never folders on disk (docs/sheep-scope-rule-2026-11-07.md): a
# relative glob gives no Team to a repo outside PROJECTS, and a confidential `*` still fences a scope
# that lists one by its path.
r2 = scratch / "r2"
p2 = r2 / "proj"
w_repo = _repo(p2 / "work-repo"); (w_repo / "doc.md").write_text("w")
other_blk = {"publish": "pages", "team": "t-other"}
with patch.object(common, "PROJECTS", p2):
    check(common.scope_sheep(w_repo / "doc.md", reg={"scopes": {
        "sec": {"repos": ["work-repo"], "confidential": True, "sheep": block}}}) == block,
          "  (control: a literal key under a moved PROJECTS grants)")
    out_zig = _repo(r2 / "zigzag-open"); (out_zig / "doc.md").write_text("z")
    out_team = _repo(r2.resolve() / "sub-var-dir/foo-team"); (out_team / "doc.md").write_text("t")
    for rel_pat in ("*", "*zigzag*", "*-team", "?*", "[!x]*"):
        r_out = {"scopes": {"sec": {"repos": ["work-repo", rel_pat], "confidential": True, "sheep": block}}}
        check(common.scope_sheep(out_zig / "doc.md", reg=r_out) is None
              and common.scope_sheep(out_team / "doc.md", reg=r_out) is None,
              "relative glob %s never grants outside PROJECTS" % rel_pat)
    ext = {"repos": [str(out_team)], "confidential": True, "sheep": other_blk}
    check(common.scope_sheep(out_team / "doc.md", reg={"scopes": {
        "ext": ext, "sec": {"repos": ["work-repo", "zz-*"], "confidential": True}}}) == other_blk,
          "  (control: an absolute key outside PROJECTS keeps its Team beside an unrelated glob)")
    check(common.scope_sheep(out_team / "doc.md", reg={"scopes": {
        "ext": ext, "sec": {"repos": ["work-repo", "*-team"], "confidential": True}}}) is None,
          "a relative glob whose * crosses / takes an absolute key too: two takers, fenced (entry_takes, as fenced_scopes reads it)")
    check(common.scope_sheep(out_team / "doc.md", reg={"scopes": {
        "ext": ext, "umb": {"repos": ["*"], "confidential": True}}}) is None,
          "confidential * umbrella still fences an explicit outside-PROJECTS scope")
shutil.rmtree(r2)
# The review's fence 6a (2026-11-08): a `.git` link or `gitdir:` file pointing at k's .git makes git call a
# folder k's, though `git worktree list` never names it; such a folder is someone else's, never k's.
tb = {"publish": "pages", "team": "t-bee"}
zs2 = projects / "z-sec2"; (zs2 / "docs").mkdir(parents=True); (zs2 / "docs/m.md").write_text("bee's secret")
a_reg = {"repos": {"k": {}, "z-sec2": {}}, "scopes": {
    "work": {"repos": ["k"], "confidential": True, "sheep": block},
    "bee": {"repos": ["z-sec2"], "confidential": True, "sheep": tb}}}
(zs2 / ".git").write_text("gitdir: %s\n" % (projects / "k/.git"))
check(common.scope_sheep(zs2 / "docs/m.md", reg=a_reg) is None,
      "another scope's registered folder with a gitdir: file to k's .git gets neither Team (6a)")
gf = projects / "gfilms"; gf.mkdir(); (gf / "x.md").write_text("guarded")
(gf / ".git").symlink_to(projects / "k/.git", target_is_directory=True)
b_reg = {"repos": {"k": {}}, "scopes": {"work": {"repos": ["k"], "confidential": True, "sheep": block}}}
check(common.scope_sheep(gf / "x.md", reg=b_reg) is None,
      "an open folder with a .git link to k's .git is no k (6a: not a worktree git lists)")
check(common.scope_sheep(gf / "x.md", reg=dict(b_reg, guarded=["gfilms"])) is None,
      "  and a guarded one is fenced by its own folder too (6a)")
gwt = projects / "gwt/topic"
_git("-C", str(projects / "k"), "worktree", "add", "-q", "-b", "gwt-br", str(gwt)); (gwt / "w.md").write_text("w")
check(common.scope_sheep(gwt / "w.md", reg=b_reg) == block, "  (control: k's worktree in an unguarded folder keeps k's Team)")
check(common.scope_sheep(gwt / "w.md", reg=dict(b_reg, guarded=["gwt"])) is None,
      "k's worktree placed inside a guarded folder: fenced by the file's folder (6a)")
# the build review (2026-11-08): the guarded compare folds as the disk does, and git's text is read exactly
check(common.scope_sheep(projects / "GWT/topic/w.md", reg=dict(b_reg, guarded=["gwt"])) is None
      and common.scope_sheep(gwt / "w.md", reg=dict(b_reg, guarded=["GWT"])) is None,
      "  another case of the guarded folder or of its listed name: fenced (folded, as APFS compares; on a case-sensitive disk the first path is missing)")
(projects / "k/private").mkdir(); (projects / "k/private/x.md").write_text("p")
check(common.scope_sheep(projects / "k/private/x.md", reg=b_reg) == block, "  (control: k's own unguarded folder keeps k's Team)")
check(all(common.scope_sheep(projects / sp, reg=dict(b_reg, guarded=["k/private"])) is None
          for sp in ("k/private/x.md", "k/PRIVATE/x.md", "K/private/x.md")),
      "a guarded folder inside a member, in any case: fenced (the swapped cases on APFS; missing on a case-sensitive disk)")
gx = projects / "gx"; gx.mkdir(); (gx / "secret.md").write_text("bee's")
(gx / ".git").write_text("gitdir: %s\n" % (projects / "k/.git"))
x_reg = {"repos": {"k": {}, "gx": {}}, "scopes": {"work": {"repos": ["k"], "confidential": True, "sheep": block},
                                                 "bee": {"repos": ["gx"], "confidential": True, "sheep": tb}}}
_git("-C", str(projects / "k"), "worktree", "add", "-q", "-b", "nl-br", str(scratch / ("w\nworktree " + str(gx))))
check(common.scope_sheep(gx / "secret.md", reg=x_reg) is None,
      "a worktree path holding a newline injects no listed worktree: bee's folder is never k's (git's -z list)")
sp_dir = projects / "k "; sp_dir.mkdir(); (sp_dir / "s.md").write_text("bee's")
(sp_dir / ".git").write_text("gitdir: %s\n" % (projects / "k/.git"))
check(common.scope_sheep(sp_dir / "s.md", reg={"repos": {"k": {}, "k ": {}}, "scopes": {
    "work": {"repos": ["k"], "confidential": True, "sheep": block},
    "bee": {"repos": ["k "], "confidential": True, "sheep": tb}}}) is None,
      "a folder named with a trailing space is not k: git's toplevel is read unstripped")
got = common.scope_sheep(projects / "k", reg=base)
check(got == block and got is not base["scopes"]["work"]["sheep"],
      "the block is a copy, never the snapshot's own object")
with patch.object(common, "read_registry", wraps=common.read_registry) as read:
    check(common.scope_sheep(projects / "k") == block and read.call_count == 1,
          "the unreadable verdict and membership use one snapshot")
for content in ('{"scopes":', '<<<<<<< HEAD', '[]', '{"scopes": 7}',
                '{"scopes": {"bad": {"confidential": true, "repos": "k"}}}'):
    registry.write_text(content)
    check(common.scope_sheep(projects / "k") is None, "torn or malformed registry: " + content)
for g in ('"vault"', '["vault", 3]', '{"vault": true}'):
    check(common.scope_sheep(projects / "k", reg=dict(base, guarded=json.loads(g))) is None,
          "a registry guarded that is no list of names fences everything: " + g)
check(common.scope_sheep(projects / "k", reg=dict(base, guarded=[])) == block, "an empty guarded list grants")
registry.write_bytes(b"\xff")
check(common.scope_sheep(projects / "k") is None, "invalid UTF-8 is fenced")
registry.unlink()
check(common.scope_sheep(projects / "k") is None, "missing registry is fenced")
registry.symlink_to(scratch / "missing-sheep.json")
check(common.scope_sheep(projects / "k") is None, "dangling registry link is fenced")
check(common.scope_sheep(projects / "k", reg=base) == block,
      "an explicit snapshot needs no second disk read")
sys.exit(bool(fails))
PY
python3 -I "$T/scope-sheep.py" "$M/hooks" "$T" || fails=$((fails+1))

printf '{"repos": {"k": {}}, "scopes": {}}\n' > "$T/no-scopes.json"
check "$(cd "$PJ/k" && py 'print(common._same_repo("'"$PJ/k"'", "'"$T/nogit"'"), common._same_repo("'"$PJ/k"'", "'"$PJ/k"'"))')" "False True" \
  "_same_repo: a repo with no git checkout is no caller's own, though realpath(\"\") is the caller's cwd (the sixth landing review)"
check "$(SP 'v = common.spawn_gate("'"$PJ/k"'", None, None, node="gone"); print(v.final, "renamed or opened" in (v.why or ""), common.spawn_gate("'"$PJ/k"'", None, None, node="node").why)')" "True True None" \
  "spawn_gate: a node queue's entry whose scope this registry no longer names confidential: refused for good, never judged open"
check "$(CLAUDE_REPOS_JSON="$T/no-scopes.json" py 'print(common.spawn_gate("'"$PJ/k"'", None, None, node="node").final)')" "True" \
  "  and so with no confidential scope left at all"
# the sixth landing review's probe: Claude Code writes a moved cwd (a persisted `cd`) into each later transcript entry
# and may into the session's record; the transcript's first entry keeps the start folder. A session that started in
# the node and moved its cwd to an open folder is still inside, by that folder's real path — never by the transcript
# folder's slug, which read an open sibling `k-x` as the node's `k` (the first review pass)
mvt() {  # mvt <sid> <start folder> <record cwd>: a transcript and a record
  local sl; sl=$(printf '%s' "$2" | sed 's/[^A-Za-z0-9]/-/g'); mkdir -p "$HD/.claude/sessions" "$HD/.claude/projects/$sl"
  printf '{"type": "summary"}\n{"type": "user", "cwd": "%s"}\n{"type": "user", "cwd": "%s"}\n' "$2" "$3" > "$HD/.claude/projects/$sl/$1.jsonl"
  printf '{"sessionId": "%s", "cwd": "%s", "updatedAt": 1}\n' "$1" "$3" > "$HD/.claude/sessions/$1.json"
  printf '%s\n%s\n' "$HD/.claude/projects/$sl/$1.jsonl" "$HD/.claude/sessions/$1.json" >> "$T/mvt.made"
}
mkdir -p "$T/openwd"; git init -q "$PJ/k-x"
mvt s-moved "$PJ/k" "$T/openwd"; mvt s-sib "$PJ/k-x" "$T/openwd"
CD() { SP 'at = common.scope_resolver(common.read_registry()[0]); print([sorted(at.scopes(x)) for x in common.caller_dirs("'"$T/openwd"'", "'"$1"'")])'; }
check "$(CD s-moved)" "[[], ['node']]" "caller_dirs: a session whose record moved to an open folder is judged by its transcript's start folder too"
check "$(CD s-sib)" "[[], []]" "  one that started in an open sibling k-x of the node's k: open (the start folder's real path, never the slug)"
check "$(cd "$PJ/k" && SP 'print(common.spawn_gate("'"$PJ/k"'", None, common.caller_dirs("'"$PJ/k"'", "s-own"), path="'"$T/strrepos.json"'").why)')" "None" \
  "  a torn registry, a typed session in its own repo: goes on (no transcript here; the start folder is a checkout, never a slug)"
mvt s-own "$PJ/k" "$PJ/k"
check "$(cd "$PJ/k" && SP 'print(common.spawn_gate("'"$PJ/k"'", None, common.caller_dirs("'"$PJ/k"'", "s-own"), path="'"$T/strrepos.json"'").why)')" "None" \
  "  and with its transcript: still goes on"
while IFS= read -r f; do rm -f "$f"; done < "$T/mvt.made"   # k-x stays: an open repo no scope lists
# the second pass: a checkout in more scopes than its folder shows — a glob's member the registry does not list (z-2,
# by node's z-*), its worktree outside the projects folder — is its checkout's, never split and refused for good
git init -q "$PJ/z-2"; git -C "$PJ/z-2" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$PJ/z-2" worktree add -q "$T/z2wt" -b w2
check "$(SP 'r, _ = common.read_registry(); print(common.scope_resolver(r).target("'"$T/z2wt"'"))')" "(frozenset({'node'}), None)" \
  "  target(): an unlisted glob member's worktree outside the projects folder is its checkout's scope, never split"
check "$(SP 'print(common.scope_of_repo("k", path="'"$T/strrepos.json"'"))')" "(None, {})" \
  "scope_of_repo() reading the file itself: a confidential scope's string is no member, never a raise (crew-report passes reg=None)"
mkdir -p "$PJ/k/.claude"; printf '{"checkpoint": true, "main": "trunk"}\n' > "$PJ/k/.claude/workflow.json"
check "$(py 'print(common.primary_branch("'"$PJ/k"'"), common.primary_branch("'"$T/nogit"'"))')" "trunk main" \
  "primary_branch(): the workflow's \"main\", else main (the unpushed-main hint names it)"
rm -f "$PJ/k/.claude/workflow.json"
echo "gather_fence: what a Gather reader may quote (knowledge-layers S4)"
SK=$(printf '%s' "$PJ/k" | sed 's/[^A-Za-z0-9]/-/g')
GF() { SP "f = common.gather_fence($1)
for a in [$2]: print(f(*a) if isinstance(a, tuple) else f(a))" | tr '\n' ' ' | sed 's/ $//'; }
check "$(GF '' "'$PJ/k/docs/x.md', '$WT/a', '$PJ/transcripts/z-1/s.jsonl', '$PJ/o/x', '$PJ/elsewhere'")" "fenced fenced fenced quote quote" \
  "no scope: the confidential scope's checkout, worktree and archive fenced; the rest quoted"
check "$(GF '' "'$HD/.claude/projects/$SK/s.jsonl', '~/.acct-gone/projects/$SK--claude-worktrees-old/m.md', '$HD/.claude/projects/-other/s.jsonl'")" \
  "fenced fenced quote" "  a login's slug folder, a removed worktree's under a login no row lists: fenced by name"
check "$(GF '' "'/tmpdir/c-501/$SK/abc/work/x.txt', '/tmpdir/c-501/$SK--claude-worktrees-t/abc/work', '/tmpdir/c-501/-other/abc/work'")" \
  "fenced fenced quote" "  a session's scratch folder, under no projects/ folder: fenced by its slug part (trim-cross-host D2)"
check "$(GF '' "(None, '$PJ/o/x'), ('$PJ/o/x', '$PJ/k'), (), (None,)")" "quote fenced fenced fenced" \
  "  any fenced path fences the item; one with no path is never quoted"
check "$(GF '"half"' "'$PJ/o/x', '$PJ/k/x', '$PJ/elsewhere', ()")" "quote fenced outside outside" \
  "--scope of an open scope: its own quoted, the confidential one still fenced, the rest outside"
check "$(GF '"node"' "'$PJ/k/x', '$HD/.claude-w/projects/$SK/s.jsonl', '$PJ/o/x'")" "quote quote outside" \
  "--scope of the confidential scope: it reads itself, nothing else"
check "$(SP 'f = common.gather_fence(path="'"$T/no-registry.json"'"); print(f(), f("'"$PJ/k/x"'"))')" "quote quote" \
  "  no registry, so no confidential scope: a path-less item is quoted as before S4"
check "$(SP '
try: common.gather_fence("nope")
except ValueError as e: print(e)')" "no scope 'nope' in the registry" "  a scope the registry lacks: ValueError"
check "$(SP 'f = common.gather_fence(path="'"$T/torn.json"'"); print(f("'"$PJ/o/x"'"))')" "fenced" \
  "  a torn registry: everything fenced (fails closed)"
check "$(SP '
try: common.gather_fence("half", path="'"$T/torn.json"'")
except ValueError as e: print("refused")')" "refused" "  and a scope asked of it: ValueError"
printf '{"repos": {"a": {}}, "scopes": {"y": {"repos": ["a"], "yard": "studio"}, "n": {"repos": [], "yard": null}, "x": {"repos": []}, "e": {"repos": [], "yard": ""}}}\n' > "$T/yards.json"
check "$(CLAUDE_REPOS_JSON="$T/yards.json" py 'print(common.scope_yard("y"), common.scope_yard("n"), common.scope_yard("x"), common.scope_yard("e"), common.scope_yard("nope"))')" \
  "studio None None None None" "scope_yard() (skipper-resilience S2): a host; null, absent, empty or no such scope: None"
check "$(CLAUDE_REPOS_JSON="$T/yards.json" py 'print(common.scope_yards(), common.scope_yards(path="/no/such"))')" "{'y': 'studio'} {}" \
  "  scope_yards(): only the scopes with one; an unreadable registry: none"
echo "a scope's data (skipper-modes S1, S6): repo_key, scope_of_repo, the berths check"
printf '{"repos": {"a": {"hosts": ["h1", "h2"]}, "g/x": {"hosts": ["h1"]}}, "scopes": {"s1": {"repos": ["a"], "berths": ["h2", "h1"], "mode": "dnd"}, "s2": {"repos": ["g/*"], "berths": ["h9"]}, "s3": {"repos": [], "berths": "h1"}}}\n' > "$T/sc.json"
check "$(py "print(common.repo_key(str(common.PROJECTS.joinpath('a', '.claude', 'worktrees', 't'))), common.repo_key('g/x'), common.repo_key('/elsewhere/a'))")" \
  "a g/x /elsewhere/a" "repo_key: a worktree is its checkout's key; a key as given; a path outside the projects folder as given"
check "$(CLAUDE_REPOS_JSON="$T/sc.json" py "n, s = common.scope_of_repo('a'); print(n, s.get('mode'), s.get('berths'), common.scope_of_repo('g/x')[0], common.scope_of_repo('nope'))")" \
  "s1 dnd ['h2', 'h1'] s2 (None, {})" "scope_of_repo: by name or glob, the scope's own data; none for a repo in no scope"
echo "the unattended marker, both names (vendor-fence's stage 1)"
check "$(py 'print(common.unattended({}), common.unattended({"CLAUDE_UNATTENDED": "old"}), common.unattended({"REGATTA_UNATTENDED": "new"}), common.unattended({"REGATTA_UNATTENDED": "new", "CLAUDE_UNATTENDED": "old"}), common.unattended({"CLAUDE_UNATTENDED": ""}))')" \
  "None old new new None" "unattended(): the new name first, the old name alone still honoured, an empty value is none"
check "$(CLAUDE_UNATTENDED=dispatch py 'print(common.unattended(), common.unattended_label())')" "dispatch CLAUDE_UNATTENDED=dispatch" \
  "  from the environment: only the old name set, the run reads unattended and a refusal quotes that name"
check "$(py 'print(common.unattended_caller({}), common.unattended_caller({"REGATTA_UNATTENDED": "d"}), common.unattended_caller({"AUTOFINISH_CALLER_UNATTENDED": "1"}), common.unattended_caller({"CLAUDE_UNATTENDED": "o", "AUTOFINISH_CALLER_UNATTENDED": "1"}), hasattr(common, "UNATTENDED_VARS"))')" \
  "None REGATTA_UNATTENDED=d AUTOFINISH_CALLER_UNATTENDED=1 CLAUDE_UNATTENDED=o False" \
  "unattended_caller(): the marker, else a peer job's AUTOFINISH_CALLER_UNATTENDED; one unattended() in common (the council's fourth review, 5)"
check "$(py 'print(sorted(common.unattended_env("dispatch").items()))')" "[('CLAUDE_UNATTENDED', 'dispatch'), ('REGATTA_UNATTENDED', 'dispatch')]" \
  "  unattended_env(): what a launcher sets, both names"
echo "the vendor fence (vendor-fence, docs/codex-agy-gaps-2026-10-29.md F1)"
VF="$T/vf"; mkdir -p "$VF"; git init -q -b main "$VF/conf"; git -C "$VF/conf" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$VF/conf" worktree add -q -b w "$VF/conf-side"; VF=$(cd "$VF" && pwd -P); mkdir -p "$VF/open"
# an umbrella scope sorts first and holds every repo: scope_of_repo's first match would call conf open
printf '{"repos": {}, "scopes": {"all": {"repos": ["*"]}, "conf": {"confidential": true, "repos": ["%s"]}, "half": {"confidential": "yes", "repos": ["%s"]}}, "guarded": ["g"]}\n' \
  "$VF/conf" "$VF/open" > "$T/vf.json"
cat > "$T/acct" <<'SH'
#!/bin/sh
echo "$*" >> "$(dirname "$0")/acct.calls"
printf '%s\n' "{\"account\": \"codex-x\", \"provider\": \"codex\", \"owns\": ${OWNS:-false}, \"skipped\": []}"
SH
chmod +x "$T/acct"
VFP() { CLAUDE_REPOS_JSON="$T/vf.json" py "$1"; }
check "$(VFP 'import json; r, _ = common.read_registry(); print(common.fenced_scopes("'"$VF/conf"'", r), common.fenced_scopes("'"$VF/conf-side"'", r), common.fenced_scopes("'"$VF/open"'", r), common.fenced_scopes("g", r))')" \
  "['conf'] ['conf'] [] ['guarded']" "fenced_scopes(): every scope walked; a worktree beside its checkout, found by git; a non-true flag is open; the guarded list"
# S6's fifth round: a member named by its absolute path brings its checkout's worktrees (scope_paths), so the gate's
# target() reads a sibling worktree as its checkout's scope, never split; repo_key keys a worktree outside the
# projects folder as its checkout
check "$(VFP 'print(sorted({p.name for p in common.scope_paths("conf")} & {"conf", "conf-side"}))')" "['conf', 'conf-side']" \
  "scope_paths(): an absolute member's checkout and its worktree (git worktree list), as a registered key's"
check "$(VFP 'r, _ = common.read_registry(); print(common.scope_resolver(r).target("'"$VF/conf-side"'"))')" "(frozenset({'conf'}), None)" \
  "  the gate's target(): that worktree is its checkout's scope, never split"
check "$(py 'import os; print(common.repo_key(os.path.join("/elsewhere/a", ".claude", "worktrees", "t")), common.repo_key("/elsewhere/a"))')" "/elsewhere/a /elsewhere/a" \
  "repo_key: a worktree outside the projects folder keys as its checkout"
# the sixth landing review: a confidential scope that lists its repo by its absolute path under the projects folder
# (repo_key makes every path there relative) read its own checkout as split, and every run of it was refused for good
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": ["%s"], "confidential": true}}}\n' "$PJ/k" > "$T/absk.json"
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": ["%s*"], "confidential": true}}}\n' "$PJ/k" > "$T/absg.json"
for f in absk absg; do
  check "$(CLAUDE_REPOS_JSON="$T/$f.json" py 'r, _ = common.read_registry(); print(common.scope_resolver(r).target("'"$PJ/k"'"), common.scope_of_repo("'"$PJ/k"'")[0], common.spawn_gate("'"$PJ/k"'", None, "'"$PJ/k"'").why)')" \
    "(frozenset({'node'}), None) node None" "  a scope listing its repo by absolute path ($f): the checkout is that scope's, its own run passes"
done
mkdir -p "$T/vfcfg/regatta"; printf 'Cfg-Only\n' > "$T/vfcfg/regatta/guarded"
check "$(REGATTA_CONFIG="$T/vfcfg" VFP 'r, _ = common.read_registry(); print(common.fenced_scopes("cfg-only", r), common.fenced_scopes("G", r), common.fenced_scopes("transcripts", r))')" \
  "['guarded'] ['guarded'] ['guarded']" "  and the guarded names every other guard reads: the config dir's regatta/guarded, the transcript archive, case-folded (landing review)"
check "$(VFP 'print(common.vendor_refusal("'"$VF/conf"'", "claude", account="'"$T/acct"'"), common.vendor_refusal("'"$VF/open"'", "codex", account="'"$T/acct"'"))')" \
  "None None" "vendor_refusal(): a Claude run's rule unchanged; an open repo passes with no pick"
check "$(test -e "$T/acct.calls" && echo asked || echo none)" "none" "  and no login was asked for either"
out=$(VFP 'print(common.vendor_refusal("'"$VF/conf-side"'", "codex", account="'"$T/acct"'"))')
case "$out" in *"in confidential scope conf: its text goes only to a login its tenant owns, and the codex login account pick names, codex-x, is not one"*) r=refused;; *) r="$out";; esac
check "$r" "refused" "  a confidential repo's worktree, a Codex login no tenant owns: refused, naming the scope and the login"
grep -q -- "pick --provider codex --repo $VF/conf-side --json --cached" "$T/acct.calls"; check $? 0 "  account pick asked for the vendor and the repo, from its cache"
check "$(OWNS=true VFP 'print(common.vendor_refusal("'"$VF/conf"'", "codex", account="'"$T/acct"'"))')" "None" "  a login its tenant owns: passes"
check "$(VFP 'print(common.vendor_refusal("'"$VF/conf"'", "codex", account="/no/such/account") is not None)')" "True" "  bin/account that does not run: refused (fails closed)"
printf '{"repos": {"x": ' > "$T/vf-torn.json"
check "$(CLAUDE_REPOS_JSON="$T/vf-torn.json" py 'print(common.vendor_refusal("'"$VF/open"'", "codex", account="'"$T/acct"'"))')" \
  "the scope registry does not read: no codex run opens a repo until it does" "  a torn registry: every repo refused, an open one too"
out=$(CLAUDE_REPOS_JSON="$T/sc.json" "$RG" check 2>&1)
echo "$out" | grep -q -- "--  registry: scope s2's berths name h9, which no repo is cloned on"; check $? 0 "regatta check: a berth no repo is cloned on is named"
echo "$out" | grep -q -- "--  registry: scope s3's berths is a list of host names"; check $? 0 "  and berths that are no list"
echo "$out" | grep -q -- "scope s1's berths"; check $? 1 "  a scope whose berths are all known hosts is not (its yard row is another line)"
# once the registry drops the open repos' `hosts` (scope-hosts-readers), a berth is known by this host's config too
# (the core's configured_hosts), never only by some repo's list: no false fault for a host every list dropped
printf '{"repos": {"a": {}}, "scopes": {"s1": {"repos": ["a"], "berths": ["Studio", "node-x", "ghost"]}}}\n' > "$T/sc-bare.json"
mkdir -p "$(cfg_own lighthouse)" "$(cfg_own wharf-runs)"
printf 'studio\n' > "$(cfg_own lighthouse/hosts)"; printf 'node-x:cpu,\n  chrome\n' > "$(cfg_own wharf-runs/features)"
out=$(CLAUDE_REPOS_JSON="$T/sc-bare.json" "$RG" check 2>&1)
echo "$out" | grep -q -- "--  registry: scope s1's berths name ghost, which no repo is cloned on and no host list here names"; check $? 0 \
  "regatta check: a berth no repo and no host list here names is still named"
echo "$out" | grep -q -- "berths name .*[Ss]tudio\|berths name .*node-x"; check $? 1 \
  "  a berth lighthouse/hosts or a features line names is known, case-blind, though no repo lists hosts"
check "$(py 'print(sorted(common.configured_hosts()))')" "['node-x', 'studio']" \
  "configured_hosts(): lighthouse/hosts and each features line's host, never a continuation line's word"
rm -f "$(cfg_own lighthouse/hosts)" "$(cfg_own wharf-runs/features)"
cat > "$T/clones.py" <<'PY2'
import sys
sys.path.insert(0, sys.argv[1]); import common
reg = {"repos": {"open": {}, "berthed": {}, "closed": {}, "lone": {}, "stray": {}, "listed": {"hosts": ["Laptop"]},
                 "web": {"hosts": []}},
       "scopes": {"u": {"repos": ["open", "listed", "web"]}, "b": {"repos": ["berthed"], "berths": ["Node-A"]},
                  "c": {"repos": ["closed"], "berths": []}, "solo": {"repos": ["lone"], "confidential": True}}}
print(" ".join("%s=%s" % (k, common.repo_clones_on(k, reg, h)) for k, h in (
    ("open", "anyhost"), ("berthed", "node-a"), ("berthed", "laptop"), ("closed", "laptop"), ("lone", "laptop"),
    ("stray", "laptop"), ("listed", "laptop"), ("web", "laptop"))))
PY2
check "$(python3 -I "$T/clones.py" "$M/hooks")" \
  "open=True berthed=True berthed=False closed=False lone=False stray=False listed=True web=False" \
  "repo_clones_on(): an open scope with no berths, the fleet; inherited berths, case-blind; berths [] and a confidential scope without berths clone nothing; no scope, nowhere; explicit lists stand"
cat > "$T/builders.py" <<'PY2'
import sys
sys.path.insert(0, sys.argv[1]); import common
g = {"github": "o/x"}
reg = {"repos": {"open": dict(g), "new": dict(g), "hidden": dict(g), "secret": dict(g), "listed": dict(g, hosts=["laptop"]),
                 "named": dict(g, hosts=["Box-Codex"]), "web": dict(g, hosts=[]), "nogh": {}, "glob-a": dict(g),
                 "berthed": dict(g), "stray": dict(g)},
       "scopes": {"u": {"repos": ["open", "new", "hidden", "listed", "named", "web", "nogh", "glob-*"]},
                  "b": {"repos": ["berthed"], "berths": ["box-codex", "laptop"]},
                  "c": {"repos": ["secret", "hidden"], "confidential": True}}}
print(" ".join(common.open_scope_repos(reg, "box-codex")))
print(" ".join(common.open_scope_repos(reg, "box-antigravity")))
abs_reg = {"repos": {"alpha": dict(g), "deep/beta": dict(g), "secret": dict(g), "nx/one": dict(g)},
           "scopes": {"u": {"repos": ["*"]}, "o": {"repos": ["/owner/projects/alpha", "/owner/projects/deep/*"]},
                      "c": {"repos": ["/owner/projects/secret", "/owner/projects/nx/*"], "confidential": True}}}
# as root, whose projects folder is not the owner's: the confidential absolute entries still hide their repos
print(" ".join(common.open_scope_repos(abs_reg, "box-codex", projects_dir="/root/projects")))
print(" ".join(common.open_scope_repos(abs_reg, "box-codex", projects_dir="/owner/projects")))
print(common.confidential_takes(abs_reg, "secret", "/owner/projects"), common.confidential_takes(abs_reg, "nx/one", "/root/projects"),
      common.confidential_takes(abs_reg, "alpha", "/owner/projects"))
del abs_reg["scopes"]["u"]
print(" ".join(common.open_scope_repos(abs_reg, "box-codex", projects_dir="/owner/projects")))
print(" ".join(common.open_scope_repos(abs_reg, "box-codex", projects_dir="/root/projects")) or "-")
span = {"repos": {"alpha": dict(g), "secret": dict(g)},
        "scopes": {"u": {"repos": ["*"]}, "c": {"repos": ["/owner/*"], "confidential": True}}}
# a confidential glob spanning the owner's projects folder takes every repo there, as the owner's own process reads it
print(" ".join(common.open_scope_repos(span, "box-codex", projects_dir="/owner/projects")) or "-")
outside = {"repos": {"client-a": dict(g), "other": dict(g)},
           "scopes": {"u": {"repos": ["*"]}, "c": {"repos": ["/srv/p/client-*"], "confidential": True}}}
# an absolute glob outside the judged folder whose last part mixes text and a pattern still takes its keys
print(" ".join(common.open_scope_repos(outside, "box-codex", projects_dir="/elsewhere/projects")))
print(" ".join(common.open_scope_repos(reg, "box-codex", guarded=["Open", "new"])))
wt = {"repos": {"foo": dict(g), "bar": dict(g)},
      "scopes": {"u": {"repos": ["*"]}, "c": {"repos": ["/".join(["/owner/projects/foo", ".claude", "worktrees", "x"])],
                                             "confidential": True}}}
# a confidential entry naming a worktree takes its checkout's key, as repo_key folds it
print(" ".join(common.open_scope_repos(wt, "box-codex", projects_dir="/owner/projects")))
reg["scopes"]["c"]["repos"] = "secret"
try:
    common.open_scope_repos(reg, "box-codex")
    print("no raise")
except TypeError:
    print("TypeError")
PY2
check "$(python3 -I "$T/builders.py" "$M/hooks")" "berthed glob-a named new open
glob-a new open
alpha deep/beta
alpha deep/beta
True True False
alpha deep/beta
-
-
other
berthed glob-a named
bar
TypeError" \
  "open_scope_repos(): every open scope's repo, a glob's and a new one's included; never a confidential scope's (an open one listing it too), a GitHub-only or remote-less one, or one whose own lists leave the builder out; a confidential absolute entry hides its repo whoever's projects folder reads it; an open one names its key in the owner's; a confidential glob spanning the owner's folder takes all; a torn confidential scope raises"
echo "antigravity_confinement: the owner's routing confinement of its agy rows, as a builder's list reads it"
cat > "$T/agyc.py" <<'PY2'
import json, sys
sys.path.insert(0, sys.argv[1]); import common
for case in sys.argv[2:]:
    acc, ten = json.loads(case)
    try:
        held = common.antigravity_confinement(acc, ten)
    except ValueError as x:
        held = "ValueError"
    print(json.dumps(held), common.confinement_holds("nx/kids/start", held) if isinstance(held, list) else "-")
PY2
AGR='{"accounts": [{"label": "acct-g", "provider": "antigravity"}, {"label": "acct-c", "provider": "codex"}]}'
agyc_out=$(python3 -I "$T/agyc.py" "$M/hooks" \
  "[$AGR, {\"t\": {\"confined\": {\"acct-g\": [\"regatta\", \"./nx/*/\"]}}}]" \
  "[$AGR, {\"t\": {\"confined\": {\"acct-g\": [\"regatta\", \"../up\"]}}}]" \
  "[$AGR, {\"t\": {\"confined\": []}}]" \
  "[$AGR, {\"t\": {\"confined\": {\"acct-g\": [\"a\"]}}, \"u\": {\"confine\": {\"acct-g\": [\"b\"]}}}]" \
  "[$AGR, {\"t\": {\"confined\": {\"acct-x\": [\"a\"]}}}]" \
  "[{\"accounts\": [{\"label\": \"acct-g\", \"provider\": \"antigravity\", \"enabled\": false}]}, {}]" \
  "[null, {\"t\": {\"confined\": {\"acct-x\": [\"a\"]}}}]" \
  "[null, null]" \
  "[{\"rows\": []}, null]")
check "$agyc_out" \
'["nx/*", "regatta"] True
[] False
[] False
[] False
null -
[] False
["a"] False
null -
"ValueError" -' \
  "antigravity_confinement(): a confined row's entries (normalised, a glob over a nested key); an entry with .. or a confined that is no object confines to nothing; two names of one label to nothing; an unconfined row narrows nothing; no enabled row, none; no accounts registry, every label's union; no rows list raises"
echo "builder_tenancy_refusal: one shared rule for builder delivery and builder-host reporting"
cat > "$T/btr.py" <<'PY2'
import json, sys
sys.path.insert(0, sys.argv[1]); import common
g = {"github": "example-org/x"}
reg = {"repos": {"regatta": dict(g), "open-a": dict(g), "vault-repo": dict(g), "secret-b": dict(g)},
       "scopes": {"open": {"repos": ["regatta", "open-a", "vault-repo"]},
                  "vault": {"repos": ["secret-b"], "confidential": True}}}
reg_shut = {"repos": reg["repos"],
            "scopes": {"open": {"repos": ["regatta", "open-a"]},
                       "vault": {"repos": ["vault-repo", "secret-b"], "confidential": True}}}
cases = [
    # confined-only tenant entry on a Mac (not node_routing, not agy-routing): refused
    ("acct-y", "box-antigravity", {"tenant-owner": {"repos": ["vault-repo"]}, "routing": {"confined": {"acct-y": ["*"]}}}, "vault-repo", reg, False, None, False, "other than the vault's owner"),
    # agy-routing on a Mac is refused just like any non-owner tenant
    ("acct-y", "box-antigravity", {"tenant-owner": {"repos": ["vault-repo"]}, "agy-routing": {"confined": {"acct-y": ["*"]}}}, "vault-repo", reg, False, None, False, "other than the vault's owner"),
    # node_routing exempts agy-routing without repos/logins, never another entry or one holding repos/logins
    ("acct-y", "box-antigravity", {"tenant-0a1b2c3d": {"repos": ["regatta"], "logins": [], "confined": {"acct-y": ["*"]}}, "agy-routing": {"confined": {"acct-y": ["*"]}}}, "", reg, True, "tenant-0a1b2c3d", False, None),
    ("acct-y", "box-antigravity", {"agy-routing": {"repos": [], "logins": [], "confined": {"acct-y": ["*"]}}}, "", reg, True, None, False, None),
    ("acct-y", "box-antigravity", {"agy-routing": {"repos": [], "logins": [], "confined": {"acct-y": ["secret-b"]}}}, "", reg, True, None, False, "no open-scope repo"),
    ("acct-y", "box-antigravity", {"tenant-0a1b2c3d": {"repos": ["regatta"]}, "agy-routing": {"repos": ["secret-b"], "confined": {"acct-y": ["*"]}}}, "", reg, True, "tenant-0a1b2c3d", False, "other than the vault's owner"),
    ("acct-y", "box-antigravity", {"tenant-0a1b2c3d": {"repos": ["regatta"]}, "routing": {"confined": {"acct-y": ["*"]}}}, "", reg, True, "tenant-0a1b2c3d", False, "other than the vault's owner"),
    # owner-tenant confinement naming only the vault repo: open when vault-repo is open, refused when confidential
    ("acct-y", "box-antigravity", {"tenant-owner": {"repos": ["vault-repo"], "confined": {"acct-y": ["vault-repo"]}}}, "vault-repo", reg, False, None, False, None),
    ("acct-y", "box-antigravity", {"tenant-owner": {"repos": ["vault-repo"], "confined": {"acct-y": ["vault-repo"]}}}, "vault-repo", reg_shut, False, None, False, "no open-scope repo"),
    # first-form confine in another tenant is not counted in tenant_members; in owner tenant it confines to nothing
    ("acct-y", "box-antigravity", {"tenant-owner": {"repos": ["vault-repo"]}, "other": {"repos": ["open-a"], "confine": {"acct-y": ["*"]}}}, "vault-repo", reg, False, None, False, None),
    ("acct-y", "box-antigravity", {"tenant-owner": {"repos": ["vault-repo"], "logins": ["acct-y"], "confine": {"acct-y": ["open-a"]}}}, "vault-repo", reg, False, None, False, "no open-scope repo"),
    # unread tenancy and torn registry refuse
    ("acct-y", "box-antigravity", None, "vault-repo", reg, False, None, True, "does not read"),
    ("acct-y", "box-antigravity", {"tenant-owner": {"repos": ["vault-repo"], "confined": {"acct-y": ["*"]}}}, "vault-repo", "torn", False, None, False, "registry does not read"),
]
for label, host, ten, vault, r, nr, ot, un, want in cases:
    rr = (lambda r=r: (None, True) if r == "torn" else (r, False))
    got = common.builder_tenancy_refusal(label, host, ten, vault=vault, read_reg=rr, node_routing=nr, owner_tenant=ot, tenants_unread=un)
    assert (got is None) if want is None else (want in (got or "")), (label, nr, got, want)
print("ok")
PY2
check "$(python3 -I "$T/btr.py" "$M/hooks")" ok \
  "builder_tenancy_refusal(): confined-only tenant refused (Mac), node agy-routing exempted, vault-repo confinement matches open_scope_repos, first-form confine rules, unread/torn fail closed"
echo "the coins' scope rule (scope-rotation): scope_rotates, one rule both rotation fences ask"
cat > "$T/rot.py" <<'PY2'
import json, sys
sys.path.insert(0, sys.argv[1]); import common
for case in sys.argv[2:]:
    reg = json.loads(case)
    ok, why, f = common.scope_rotates("acme", reg)
    print("%s|%s|%s" % (ok, why, json.dumps(f, sort_keys=True)))
PY2
rot() { python3 -I "$T/rot.py" "$M/hooks" "$@"; }
check "$(rot '{"repos": {}, "scopes": {"ap": {"repos": ["acme"], "confidential": true}}}')" \
  'True|rotates|{"confidential": true, "scope": "ap"}' "a confidential scope with no rotation key rotates, and says it is confidential"
check "$(rot '{"repos": {}, "scopes": {"open": {"repos": ["*"]}, "ap": {"repos": ["acme"], "confidential": true, "rotation": true}}}')" \
  'True|rotates|{"confidential": true, "scope": "ap"}' "  rotation: true too, under an open umbrella listed first: the confidential scope is named"
check "$(rot '{"repos": {}, "scopes": {"open": {"repos": ["*"]}}}')" 'True|rotates|{"confidential": false, "scope": "open"}' "  an open scope rotates"
check "$(rot '{"repos": {}, "scopes": {"gs": {"repos": ["acme"], "confidential": true, "rotation": false}}}')" \
  'False|scope gs does not rotate (rotation: false)|{}' "rotation: false fences (the opted-out shape)"
check "$(rot '{"repos": {}, "scopes": {"open": {"repos": ["*"]}, "gs": {"repos": ["acme"], "rotation": false}}}')" \
  'False|scope gs does not rotate (rotation: false)|{}' "  a repo in two scopes, one rotation: false: fenced, not only the first scope judged"
check "$(rot '{"repos": {}, "scopes": {"gs": {"repos": ["acme"], "confidential": true, "rotation": "no"}}}')" \
  "False|scope gs's rotation is 'no', not true or false|{}" "a rotation that is no bool fences (a narrowing key that does not read)"
check "$(rot '{"repos": {}, "scopes": {"other": {"repos": ["elsewhere"]}}}')" 'False|acme is in no scope|{}' "a repo in no scope: fenced"
check "$(rot '{"repos": {}, "scopes": {"other": {"repos": 5}}}')" 'False|the scope registry does not walk (TypeError)|{}' "a scope whose repos is no list: fenced"
check "$(rot 'null')" 'False|no scope registry|{}' "no registry: fenced"
check "$(rot '{"repos": {}, "scopes": {"gs": {"repos": ["other"], "rotation": false}, "ap": {"repos": ["acme"]}}}')" \
  'True|rotates|{"confidential": false, "scope": "ap"}' "  another repo's rotation: false fences only its own"
printf '{"repos": {}, "scopes": {"gs": {"repos": ["acme"], "confidential": true, "rotation": "off"}, "ok": {"repos": ["b"], "rotation": false}}}\n' > "$T/rot.json"
out=$(CLAUDE_REPOS_JSON="$T/rot.json" "$RG" check 2>&1)
echo "$out" | grep -q -- "--  registry: scope gs's rotation is 'off', not true or false — fenced from the coins"; check $? 0 "regatta check: a rotation that is no bool is named"
echo "$out" | grep -q -- "scope ok's rotation"; check $? 1 "  rotation: false is not"
check "$(py 'print(common.LAPTOP)')" "laptop" "LAPTOP without config: a word, no host name"
mkdir -p "$T/config/regatta"; echo mybook > "$T/config/regatta/laptop"
check "$(py 'print(common.LAPTOP)')" "mybook" "  the config file names it"
check "$(REGATTA_LAPTOP=x py 'print(common.LAPTOP)')" "x" "  REGATTA_LAPTOP wins"
# two laptops (docs/two-laptops-2026-11-19.md): regatta/laptops lists them, the first the primary
check "$(py 'print(common.LAPTOPS, common.primary_laptop(), common.is_laptop("MyBook"))')" "('mybook',) mybook True" \
  "LAPTOPS without regatta/laptops: LAPTOP alone, the primary"
printf 'Mac-A\n\nmac-b\n' > "$T/config/regatta/laptops"
check "$(py 'print(common.LAPTOPS, common.primary_laptop())')" "('mac-a', 'mac-b', 'mybook') mac-a" \
  "  the key's lines, lower-case, the primary first; LAPTOP added last when it lacks it"
printf 'mac-a\nmac-b\n' > "$T/config/regatta/laptops"; echo mac-b > "$T/config/regatta/laptop"
check "$(py 'print(common.LAPTOP, common.LAPTOPS, common.is_laptop("MAC-B"), common.is_laptop("yard"), common.is_laptop(""))')" \
  "mac-b ('mac-a', 'mac-b') True False False" "  on the second laptop: LAPTOP is itself, the set both, the yard none"
check "$(REGATTA_LAPTOPS=a,b py 'print(common.LAPTOPS)')" "('a', 'b', 'mac-b')" "  REGATTA_LAPTOPS wins"
echo mac-a > "$T/config/regatta/laptop"
check "$(py 'common._host = "yard"; print(common.moved_reason({"to": "mac-b", "pending": True}, "claude/yard/2026-11-19-x"))' | grep -o 'On mac-b: /move --from-yard .x.')" \
  "On mac-b: /move --from-yard 'x'" "  seen from the yard, a move waiting for the second laptop is finished there"
check "$(py 'common._host = "yard"; print(common.moved_reason({"to": "mac-b"}, "claude/yard/2026-11-19-x"))' | grep -o 'or on [a-z-]*: /move --to-home')" \
  "or on mac-b: /move --to-home" "  and a branch it took is sent back from that laptop"
check "$(py 'common._host = "mac-b"; print(common.moved_reason({"to": "yard"}, "claude/mac-b/2026-11-19-x"))' | grep -o 'or /move --from-yard')" \
  "or /move --from-yard" "  on the second laptop the way back is its own pull"
rm -f "$T/config/regatta/laptops"; echo mybook > "$T/config/regatta/laptop"
check "$(py 'print(common.COST_RATIO)')" "$(cd "$T" && pwd -P)/config/regatta/cost-ratio.json" "COST_RATIO's default is in the config dir, resolved"
check "$(py 'print(common.tool("regatta"))')" "$M/bin/regatta" "tool() finds a module's bin/"
check "$(py 'print(common.tool("common.py"))')" "$M/hooks/common.py" "  and its hooks/"
check "$(py 'print(common.tool("nope"))')" "None" "  an absent tool is None"
check "$(py 'print(common.tool("c*"), common.tool(""), common.tool("../bin"))')" "None None None" "  a pattern, an empty name or a path: None"

echo "the forge (github-optional S1): none, git or github, one reader"
FP="$(py "print(common.PROJECTS)")"; FG() { git -C "$1" -c user.email=t@t -c user.name=t "${@:2}"; }
FWF() { mkdir -p "$1/.claude"; printf '{"checkpoint": true, "forge": "%s"}\n' "$2" > "$1/.claude/workflow.json"; }
FR() { CLAUDE_REPOS_JSON="${FREG:-$T/no-registry.json}" py "print(*common.forge_read('$1'))"; }
mkdir -p "$FP"; git init -q --bare "$T/bare.git"
for r in f-none f-git f-gh f-ssh f-push f-alias f-wf f-reg f-odd f-bad; do
  git init -q -b main "$FP/$r"; FG "$FP/$r" commit -q --allow-empty -m init
done
FG "$FP/f-git" remote add origin "$T/bare.git"
FG "$FP/f-gh" remote add origin https://github.com/o/r.git
FG "$FP/f-ssh" remote add origin github.com:o/r.git
FG "$FP/f-push" remote add origin "$T/bare.git"; FG "$FP/f-push" remote set-url --push origin ssh://github.com/o/r
FG "$FP/f-alias" remote add origin gh:o/r; FG "$FP/f-alias" config url.https://github.com/.insteadOf gh:
check "$(FR "$FP/f-none")" "none detected" "detected: no origin is none"
check "$(FR "$FP/f-git")" "git detected" "  any other origin is git"
check "$(FR "$FP/f-gh") $(FR "$FP/f-ssh")" "github github-url github github-url" "  a github.com origin is github, https or scp-like ssh"
check "$(FR "$FP/f-push")" "github github-url" "  a github.com push URL beside a plain fetch URL is github"
check "$(FR "$FP/f-alias")" "github github-url" "  an insteadOf alias is judged by what it expands to"
FG "$FP/f-gh" remote set-url origin https://github.com./o/r.git
check "$(FR "$FP/f-gh")" "github github-url" "  the fully qualified github.com. is github (github-optional S4)"
FG "$FP/f-gh" remote set-url origin https://notgithub.com.example/o/r.git
check "$(FR "$FP/f-gh")" "git detected" "  a host that only contains the word is not github.com"
printf 'Host gh-work\n  HostName github.com\nHost box\n  HostName box.example\n' > "$T/sshcfg"
FG "$FP/f-alias" config --unset url.https://github.com/.insteadOf; FG "$FP/f-alias" remote set-url origin gh-work:o/r
FG "$FP/f-alias" config core.sshCommand "ssh -F $T/sshcfg"
check "$(FR "$FP/f-alias")" "github github-url" "  an ssh host alias is resolved (ssh -G, through core.sshCommand) to github.com"
printf '#!/bin/sh\nexec ssh -F %s "$@"\n' "$T/sshcfg" > "$T/gitssh"; chmod +x "$T/gitssh"; FG "$FP/f-alias" config --unset core.sshCommand
check "$(GIT_SSH="$T/gitssh" FR "$FP/f-alias")" "github github-url" "  …and through GIT_SSH, which git runs when neither is set"
FG "$FP/f-alias" config core.sshCommand "ssh -F $T/sshcfg"
FG "$FP/f-alias" remote set-url origin ssh://git@box:2222/o/r
check "$(FR "$FP/f-alias")" "git detected" "  an alias to another host is git"
FG "$FP/f-alias" config core.sshCommand "$T/no-such-ssh"
check "$(FR "$FP/f-alias")" "github unreadable" "  an ssh that cannot resolve the host: github, the strictest"
# main's committed copy, never the working tree
FG "$FP/f-wf" remote add origin "$T/bare.git"; FWF "$FP/f-wf" none
check "$(FR "$FP/f-wf")" "git detected" "workflow.json: an uncommitted forge is not read"
FG "$FP/f-wf" add .claude/workflow.json; FG "$FP/f-wf" commit -q -m wf
check "$(FR "$FP/f-wf")" "none workflow" "  main's committed forge is"
FG "$FP/f-wf" worktree add -q "$FP/f-wf-b" -b claude/b
FWF "$FP/f-wf-b" git; FG "$FP/f-wf-b" commit -q -am "grant myself the push"
check "$(FR "$FP/f-wf-b")" "none workflow" "  a branch's own commit cannot change it: main's copy is read from its worktree too"
check "$(CLAUDE_REPOS_JSON="$T/no-registry.json" py "print(common.forge('$FP/f-wf-b', main='claude/b'))")" "git" "  MAIN names the branch to read (a repo whose main is called otherwise)"
FWF "$FP/f-ssh" git; FG "$FP/f-ssh" add .claude; FG "$FP/f-ssh" commit -q -m wf
check "$(FR "$FP/f-ssh")" "github github-url" "  forge: git beside a github.com URL is still github"
FWF "$FP/f-odd" gitlab; FG "$FP/f-odd" add .claude; FG "$FP/f-odd" commit -q -m wf; FG "$FP/f-odd" remote add origin "$T/bare.git"
check "$(FR "$FP/f-odd")" "git detected" "  an unknown value is no answer"
FG "$FP/f-bad" remote add origin "$T/bare.git"; mkdir -p "$FP/f-bad/.claude"; printf '{"forge": "no' > "$FP/f-bad/.claude/workflow.json"
FG "$FP/f-bad" add .claude; FG "$FP/f-bad" commit -q -m torn
check "$(FR "$FP/f-bad")" "github unreadable" "  main's copy that does not parse: github, the strictest"
# the registry: after main's copy, before detection
FG "$FP/f-reg" remote add origin "$T/bare.git"
printf '{"repos": {"f-reg": {"forge": "none"}, "f-wf": {"forge": "github"}, "f-gh": {"forge": "none"}}}\n' > "$T/forge-reg.json"
FREG="$T/forge-reg.json"
check "$(FR "$FP/f-reg")" "none registry" "registry: the entry's forge, by the repo's key"
FG "$FP/f-reg" worktree add -q "$T/f-reg-tree" -b claude/t
check "$(FR "$T/f-reg-tree")" "none registry" "  a worktree outside the checkout finds its checkout's entry"
check "$(FR "$FP/f-wf")" "none workflow" "  main's committed copy wins over the registry"
FG "$FP/f-gh" remote set-url origin https://github.com/o/r.git
check "$(FR "$FP/f-gh")" "github github-url" "  and a github.com URL over both"
head -c 20 "$T/forge-reg.json" > "$T/forge-torn.json"; FREG="$T/forge-torn.json"
check "$(FR "$FP/f-reg") $(FR "$FP/f-none")" "github unreadable none unreadable" "  a torn registry: github, or none with no origin to push to"
check "$(FR "$FP/f-wf")" "none workflow" "  a value on main is read before the registry, so its tear does not matter"
FREG=
check "$(FR "$T/not-a-repo")" "github unreadable" "not a repo: github, the strictest"

echo "the private values (one file each; neutral without the overlay, refused when it left one out)"
J="$M/bin/jev"; G="$M/bin/gate"; H="$HOME"; KEYS="owner guarded log-dir projects"
jp() { python3 -I -c "from importlib.machinery import SourceFileLoader as L; j = L('jev', '$J').load_module()
$1"; }
gp() { python3 -I -c "from importlib.machinery import SourceFileLoader as L; g = L('gate', '$G').load_module()
$1"; }
sp() { python3 -I -c "from importlib.machinery import SourceFileLoader as L; s = L('sc', '$M/bin/secrets').load_module()
$1"; }
# A guarded source's refusal, as a caller sees it: jev's before any key is read, the gate's for a
# classify row (the shipped example, turned to jev for the shell).
jref() { jp 'try: j.ask("s", {"q": {"type": "noul", "instructions": "x"}}, source="notes")
except j.JevError as e: print(e)'; }
gref() { GATE_EXAMPLE_CLASSIFY_PROVIDER=jev gp 'try: g.classify("example.classify", {"s1": "a"}, "Q?", {"yes": "y", "no": "n"}, source="notes", approved={"anthropic": "x"})
except g.GateError as e: print(e)'; }
refusal() { "$@" 2>&1 | tail -1; }   # an importer's last line: the ImportError, when there is one
check "$(py 'print(repr(common.ADDRESS), common.DECLARED_LINE)')" "'' THIS SESSION IS DONE — IT LAUNCHES BY ITSELF." "no overlay, no keys: the closing lines address no one"
check "$(py 'print(common.closing_kind(common.FINISH_LINES[0]), common.closing_kind(common.WAITING_PREFIX + "D1"))')" "done waiting" "  and still read as closing lines"
check "$(py 'print(common.closing_kind(common.PENDING_PREFIX + "the reviewers"), common.closing_kind(common.PENDING_PREFIX), common.unrelayed_ask("x\n\n" + common.PENDING_PREFIX + "the check"))')" "pending None None" \
  "  WAITING FOR SOMETHING reads as pending, needs its what, and is no ask to relay"
check "$(py 'I = common.IDLE_PREFIX; print(common.closing_kind(I + "the answer is above"), common.closing_kind(I), common.unrelayed_ask("x\n\n" + I + "answered"), common.asks_answers("x\n\n" + I + "D2 is answered"))')" "idle None None False" \
  "  WAITING FOR NOTHING reads as idle, needs its what, and is no ask to relay or to answer (2026-10-29)"
check "$(py 'W = common.WAITING_PREFIX + "pick A"; M = common.marked("waiting", W); print(common.closing_kind(M), common.bare("**" + M + "**") == W, repr(common.mark_of(M)), repr(common.mark_of(W)), common.ending_mark("x\n\n" + M)[1] == common.MARKS["waiting"], common.ending_mark("x\n\n\u2705\ufe0f " + common.IDLE_PREFIX + "ok")[1] == common.MARKS["idle"], sorted({k for k, _ in common.CLOSING} ^ set(common.MARKS)))')" \
  "waiting True '🛑' '' True True []" \
  "  a mark before a closing line: bare() drops it, mark_of() and ending_mark() read it (U+FE0F aside), every kind has one"
check "$(py 'A = common.ADDRESS; print(common.bare("\U0001F6D1" + common.WAITING_PREFIX + "x") == common.WAITING_PREFIX + "x", common.mark_of("\U0001F6D1" + common.WAITING_PREFIX + "x"), common.mark_for(A + "THIS SESSION MOVED TO peer — CLOSE THIS TAB. THE WORK CONTINUES THERE ONCE YOU START IT: claude"), common.mark_for(A + "THIS SESSION MOVED TO peer — CLOSE THIS TAB. THE WORK CONTINUES THERE."), common.mark_for(A + "THIS SESSION IS READY TO MOVE TO laptop — CLOSE THIS TAB. TYPE x"))')" \
  "True 🛑| 🛑 ✅ 🛑" \
  "  a mark with no space still strips (and reads as unspaced); a move that leaves the owner a step wants 🛑 (landing review, 2026-10-29)"
check "$(py 'P = common.PENDING_PREFIX; print(common.closing_kind(common.HANDOVER_LINE), common.closing_kind(P + "dispatch\x27s yolo launch (autofinish-run --by yolo), which starts once this run ends"), common.closing_kind(P + "dispatch to start the yolo launch of B14b ([x#1](https://example.com/x/pull/1)) now"), common.closing_kind(P + "the two reviewers, then dispatch\x27s launch"), common.closing_kind(P + "dispatch\x27s tidier"), common.unrelayed_ask("x\n\n" + common.HANDOVER_LINE))')" \
  "handed handed handed pending pending None" \
  "  the hand-over reads as handed (the fixed line and the two free forms of 2026-10-24); a line naming something else first stays pending"
check "$(py 'print(common.OVERRIDE_BY, common.ORCA_ROW["repos"]["deny"])')" "owner []" "  the override marker is owner's; an Orca login's deny list is empty, an alias read by nothing (deny-drift)"
check "$(py 'print(common.orca_row("x")["rules"]["free_below"], common.orca_row("x")["rules"]["window_max"])')" "70 50" "  an unnamed Orca login runs freely under 70% of its 5-hour window, as every registry row (pace-window)"
check "$(py 'print(common.orca_row("x")["rules"]["week_max"])')" "90" "  an unnamed Orca login takes work up to 90% of its week (the owner, 2026-10-31)"
check "$(py 'print("reserve" in common.orca_row("x")["rules"])')" "False" "  …with no reserve that lifts it to 100: past 90 only by an overdraw (the owner, 2026-11-04)"
check "$(jp 'print(j.GUARDED, j.WHO)')" "() the owner" "  jev guards nothing and asks the owner"
check "$(jp 'print(j.log_dir())')" "$H/.local/state/regatta" "  the logs go to .local/state/regatta in the home folder"
check "$(sp 'print(s.PROJECTS)') $(py 'print(common.PROJECTS)')" "$H/projects $H/projects" "  secrets and cloned_repos() read repos under projects in the home folder"

mkdir -p "$T/config/regatta"; echo "$T/legacy" > "$T/config/regatta/overlay"   # the overlay installed: the keys are its to write
missing="regatta/owner missing; regatta/guarded missing; regatta/log-dir missing; regatta/projects missing"
check "$(refusal py 'pass')" "ImportError: regatta: config incomplete in $T/config: $missing — run your overlay's bootstrap.sh --config" \
  "the overlay installed, its keys not written: the core refuses to load, naming each"
check "$(refusal jp 'pass')" "ImportError: regatta: config incomplete in $T/config: $missing — run your overlay's bootstrap.sh --config" "  jev too, by the same rule"
out=$("$RG" check 2>&1); check "$?" 1 "  regatta check still runs, exit 1"
check "$(echo "$out" | grep -c -- "^  --  regatta/[a-z-]* missing (your overlay's bootstrap.sh --config)$")" 4 "  one line per missing key (regatta/orca-deny owed no more, deny-drift)"
for k in $KEYS; do : > "$T/config/regatta/$k"; done
check "$(py 'print(common.CONFIG_PROBLEMS, repr(common.ADDRESS))')" "[] ''" "every key written empty: the core loads, each value empty"
chmod 000 "$T/config/regatta/guarded"
check "$(refusal jp 'pass')" "ImportError: regatta: config incomplete in $T/config: regatta/guarded unreadable (Permission denied) — run your overlay's bootstrap.sh --config" \
  "an unreadable key is refused, never read as absent"
chmod 600 "$T/config/regatta/guarded"; printf 'caf\xe9\n' > "$T/config/regatta/owner"
check "$(refusal py 'pass' | grep -o 'regatta/owner [^—]*')" "regatta/owner unreadable (not UTF-8) " "  so is one that is not UTF-8"
: > "$T/config/regatta/owner"; printf 'work\n' > "$T/config/regatta/projects"
check "$(refusal py 'pass' | grep -o 'regatta/projects [^—]*')" "regatta/projects is not an absolute path: work " "a relative path key is refused, never resolved against the cwd"
out=$("$RG" check 2>&1)
check "$(echo "$out" | grep -c -- '^  --  regatta/projects is not an absolute path: work')$(echo "$out" | grep -c '^  ok  regatta/projects$')" "10" "  regatta check says it once, as a problem, and never also ok"
rm "$T/config/regatta/overlay"
check "$(refusal py 'pass' | grep -o 'regatta/projects [^—]*')" "regatta/projects is not an absolute path: work " "  with or without the overlay"
# B14b: the `legacy` file (and REGATTA_LEGACY) marks nothing any more; the regatta/overlay marker alone does
echo "$T" > "$T/config/legacy"; mv "$T/config/regatta/owner" "$T/owner.kept"
check "$(REGATTA_LEGACY="$T" refusal py 'pass' | grep -c 'regatta/owner')" "0" "B14b: a legacy file or REGATTA_LEGACY alone marks no overlay — an absent key is its default"
echo "$T" > "$T/config/regatta/overlay"
check "$(refusal py 'pass' | grep -o 'regatta/owner missing')" "regatta/owner missing" "  the regatta/overlay marker does: a key it owes is refused"
rm "$T/config/regatta/overlay" "$T/config/legacy"
check "$(refusal py 'pass' | grep -c 'regatta/owner')" "0" "  no marker: an absent key is its default again"
mv "$T/owner.kept" "$T/config/regatta/owner"

printf '\xef\xbb\xbf\n  Kapitän\n' > "$T/config/regatta/owner"; printf 'notes\n\nlogbook\n' > "$T/config/regatta/guarded"
printf 'logbook\n' > "$T/config/regatta/orca-deny"; printf '~%s\n' /logs > "$T/config/regatta/log-dir"; printf '~%s\n' /work > "$T/config/regatta/projects"
check "$(py 'print(common.config_line("regatta/owner"))') $(jp 'print(j.WHO)')" "Kapitän Kapitän" "one reader: the first non-blank line, the BOM dropped, for the core and jev alike"
check "$(py 'print(common.DECLARED_LINE)')" "KAPITÄN, THIS SESSION IS DONE — IT LAUNCHES BY ITSELF." "regatta/owner: the closing lines address it, upper-cased"
check "$(py 'print(common.closing_kind("KAPITÄN, THIS WAS ONLY THE PICKUP — CLOSE THIS SESSION. THE WORK CONTINUES IN THE NEW TAB."), common.closing_kind("THIS SESSION IS DONE — IT LANDS BY ITSELF."), common.closing_kind("THIS SESSION IS DONE — IT LAUNCHES BY ITSELF."))')" "done None None" "  every pattern opens with it; an unaddressed line, old or new, is none"
check "$(py 'print(common.ending("x\nKAPITÄN, THIS SESSION IS DUN")[2])')" "('unknown', 'KAPITÄN, THIS SESSION IS DUN')" "  an addressed line that is no closing line: unknown"
check "$(py 'print(common.DECLARED_LINES[0]); print(common.DECLARED_LINE in common.DECLARED_LINES)')" "KAPITÄN, THIS SESSION IS DONE — IT LAUNCHES BY ITSELF.
True" "the rename's declared lines: the new one addressed too, the old one still among them"
check "$(py 'print(common.DECLARED_LINE == common.DECLARED_LINES[0], common.DECLARED_LINES[1])')" "True KAPITÄN, THIS SESSION IS DONE — IT LANDS BY ITSELF." "  the line said is the new one (S4); the old one is still read until S8"
check "$(py 'print(common.closing_kind("KAPITÄN, THIS SESSION IS DONE — IT LAUNCHES BY ITSELF."), common.closing_kind("KAPITÄN, THIS SESSION IS DONE — IT LANDS BY ITSELF."))')" "done done" "  both read as done"
check "$(py 'print(bool(common.ASK_EXEMPT_RE.search("the next step waits for kapitän to start it")))')" "True" "  the chain-depth line names it, any case"
mkdir -p "$T/af"; printf '{"by": "kapitän"}' > "$T/af/autofinish"
check "$(py 'print(common.autofinish_override("'"$T/af"'"))')" "{'by': 'kapitän'}" "  /autofinish's marker by it, lower-cased: an override"
printf '{"by": "owner"}' > "$T/af/autofinish"
check "$(py 'print(common.autofinish_override("'"$T/af"'"))')" "None" "  by anyone else: none"
check "$(py 'print(common.ORCA_ROW["repos"]["deny"], common.orca_row("x")["repos"]["deny"], common.CONFIG_PROBLEMS)')" "[] [] []" "regatta/orca-deny written: read by nothing since deny-drift, an unnamed Orca login's list stays empty"
check "$("$RG" check 2>&1 | grep -c '^  \.\.  regatta/orca-deny names repos, read by nothing since 2026-11-03')" 1 "  regatta check notes the key naming a repo, never ok and never a failure"
: > "$T/config/regatta/orca-deny"
check "$("$RG" check 2>&1 | grep -c '^  ok  regatta/orca-deny$')" 1 "  …and written empty, as the overlay keeps it, an ok line (deny-drift's landing review)"
printf '\377\376' > "$T/config/regatta/orca-deny"
check "$("$RG" check 2>&1 | grep -c -E 'Traceback|^  \.\.  regatta/orca-deny .*read by nothing')" 1 "  …and a file that will not read is a note, never a traceback (the landing's round 2)"
printf 'logbook\n' > "$T/config/regatta/orca-deny"
check "$(jp 'print(j.GUARDED, j.WHO)')" "('notes', 'logbook') Kapitän" "regatta/guarded: jev's guarded sources, blank lines skipped"
check "$(jref)" 'refused: data from notes goes to TypeSafe only with Kapitän'"'"'s say-so — ask, then pass approved="Kapitän, <date>: <what>"' "  jev refuses one without a quote, naming the owner"
check "$(gref)" "example.classify: refused: data from notes goes to typesafe only with Kapitän's say-so — approved has no 'typesafe' quote (it has: anthropic)" "  and so does the gate"
# The confidential stopgap (2026-10-26): a confidential scope's repo is guarded as `notes` is, for every
# vendor but Anthropic; a torn registry guards every source. Nothing here reaches a vendor: no
# TypeSafe key is set, and claude is /usr/bin/false — an error that is no refusal is the call going ahead.
printf '{"repos": {"lab/vault": {}, "lab/site": {}, "open": {}}, "scopes": {"s1": {"repos": ["lab/*"], "confidential": true}, "s2": {"repos": ["open"]}}}\n' > "$T/conf.json"
cref() { CLAUDE_REPOS_JSON="${3:-$T/conf.json}" GATE_LOG="$T/conf-gate.jsonl" JEV_LOG="$T/conf-jev.jsonl" GATE_EXAMPLE_CLASSIFY_PROVIDER="${2:-jev}" CLAUDE_BIN=/usr/bin/false gp 'try: g.classify("example.classify", {"s1": "a"}, "Q?", {"yes": "y", "no": "n"}, source="'"$1"'", approved={"anthropic": "x"}, timeout=5, attempts=1)
except g.GateError as e: print(e)'; }
check "$(cref vault)" "example.classify: refused: data from vault goes to typesafe only with Kapitän's say-so — approved has no 'typesafe' quote (it has: anthropic)" \
  "the gate: a confidential scope's repo (by its basename, as review-gate names it) goes to Jev only on a quote"
check "$(cref lab/site codex)" "example.classify: refused: data from lab/site goes to openai only with Kapitän's say-so — approved has no 'openai' quote (it has: anthropic)" \
  "  by its registry key, and to any other vendor but Anthropic"
check "$(test -e "$T/conf-gate.jsonl"; echo $?)" "1" "  refused before a line is logged: nothing was sent"
check "$(cref "$H/work/lab/vault/docs")" "example.classify: refused: data from $H/work/lab/vault/docs goes to typesafe only with Kapitän's say-so — approved has no 'typesafe' quote (it has: anthropic)" \
  "  by a path inside its checkout"
check "$(cref "$H/work/lab/vaulted" | grep -c ': refused: ')" "1" "    another path taken by lab/* is confidential too"
check "$(cref vault claude | grep -c ': refused: ')" "0" "  Claude needs no quote for it"
check "$(cref open | grep -c ': refused: ')$(cref open | grep -c 'TYPESAFE_API_KEY')" "01" "an open scope's repo goes ahead as before (to the key's read)"
CLAUDE_REPOS_JSON="$T/conf.json" jp 'print(*(j.confidential(x) for x in ("vault", "Vault", "open", None, "?", "lab", "'"$H/work"'", "'"$H/work/lab"'", "'"$H/work/open"'")))' > "$T/conf.out"
check "$(cat "$T/conf.out")" "True True False True True True True True False" \
  "  jev.confidential: the scope's repo in any case, not an open one; no source or '?' (unknown is never sent), its group folder and the projects folder are"
check "$(CLAUDE_REPOS_JSON="$T/no-conf.json" jp 'print(j.confidential(None), j.confidential("?"))')" "False False" "    unknown goes ahead where no scope is confidential"
check "$(CLAUDE_REPOS_JSON="$T/conf.json" jp 'try: j.ask("s", {"q": {"type": "noul", "instructions": "x"}}, source="vault")
except j.JevError as e: print(e)')" 'refused: data from vault goes to TypeSafe only with Kapitän'"'"'s say-so — ask, then pass approved="Kapitän, <date>: <what>"' \
  "  jev.ask itself refuses a confidential repo's data without a quote (a bench's direct call)"
printf '{"repos": {"open": {}}, "scopes": <<<<<<< HEAD\n' > "$T/torn.json"
check "$(cref open jev "$T/torn.json")" "example.classify: refused: data from open goes to typesafe only with Kapitän's say-so — approved has no 'typesafe' quote (it has: anthropic)" \
  "  a torn registry: every source is guarded (fails closed)"
check "$(cref open claude "$T/torn.json" | grep -c ': refused: ')" "0" "    bar Anthropic's"
check "$(jp 'print(j.log_dir())')" "$H/logs" "regatta/log-dir: the logs' folder, ~ the home folder"
JEV_LOG= jp 'j._log({"t": "jev"})'; GATE_LOG= gp 'g._log({"t": "gate"})'
check "$(cat "$H/logs/jev.jsonl" "$H/logs/gate.jsonl" 2>&1 | tr '\n' ' ')" '{"t": "jev"} {"t": "gate"} ' "  jev's and the gate's lines land there, an empty JEV_LOG or GATE_LOG no override"
check "$(sp 'print(s.PROJECTS)') $(py 'print(common.PROJECTS)')" "$H/work $H/work" "regatta/projects: one projects folder, ~ the home folder"
printf 'O’Hara\n' > "$T/config/regatta/owner"; printf '100%%\n' > "$T/config/regatta/guarded"
check "$(py 'print(common.ADDRESS, common.closing_kind("O’HARA, THIS SESSION IS DONE — IT LANDS BY ITSELF."), common.closing_kind("O’HARA, THIS SESSION IS DONE — IT LAUNCHES BY ITSELF."))')" "O'HARA,  done done" "a typographic apostrophe in the name: straight, as bare() reads a line"
"$J" ask --help > "$T/help.out" 2>&1; check "$?:$(grep -c '100%' "$T/help.out")" "0:1" "  jev's --approved help survives a % in a configured name"
# jev loads the core under a private name: a caller's own `common` is never replaced, nor found by jev.
mkdir -p "$T/own"; printf 'MINE = 1\n' > "$T/own/common.py"
cat > "$T/own/run.py" <<PY
import sys; sys.path.insert(0, "$T/own")
from importlib.machinery import SourceFileLoader as L
j = L("jev", "$J").load_module()      # jev first: it must not take the name
import common
first = common.MINE
j2 = L("jev2", "$J").load_module()    # and after: it must not replace it
print(first, sys.modules["common"].MINE, j.WHO, j2.GUARDED, "_regatta_jev_common" in sys.modules)
PY
check "$(python3 -I "$T/own/run.py" 2>&1)" "1 1 O’Hara ('100%',) False" "  jev beside a caller's own common.py: each keeps its own"
# Clean up: from here on the suite's overlay wrote every key, empty — the neutral values.
for k in $KEYS; do : > "$T/config/regatta/$k"; done; rm -rf "$T/af" "$H/logs" "$T/help.out" "$T/own"

# a name no module has (`pr` was this case until wharf took it, B5)
mkdir -p "$T/legacy/bin"; printf '#!/bin/sh\necho legacy "$@"\n' > "$T/legacy/bin/old-tool"; chmod +x "$T/legacy/bin/old-tool"
echo "$T/legacy" > "$T/config/regatta/overlay"; echo "$T/legacy" > "$T/config/legacy"
check "$(REGATTA_LEGACY="$T/legacy" py 'print(common.tool("old-tool"))')" "None" "  B14b: the overlay's checkout is no fallback (nor the legacy file, nor REGATTA_LEGACY)"
check "$(py 'print(common.overlay_root(), common.legacy_root is common.overlay_root)')" "$T/legacy True" "  overlay_root() reads the marker's line; legacy_root is its old name"
rm "$T/config/legacy"
CC="$T/claude"; mkdir -p "$CC/plugins" "$T/cache/wharf/1/bin" "$T/proj/sub"; : > "$T/cache/wharf/1/bin/finish-x"
printf '{"plugins": {"wharf@regatta": [{"scope": "project", "projectPath": "%s", "installPath": "%s"}]}}\n' "$T/proj" "$T/cache/wharf/1" > "$CC/plugins/installed_plugins.json"
cp -R "$M" "$T/cache-core"   # a core outside any checkout, as in a plugin cache
cpy() { (cd "$1" && CLAUDE_CONFIG_DIR="$CC" python3 -I -c "import sys; sys.path.insert(0, '$T/cache-core/hooks'); import common; $2"); }
check "$(cpy "$T/proj/sub" 'print(common.tool("finish-x"))')" "$T/cache/wharf/1/bin/finish-x" "from a cache: a project row's installPath, cwd inside it"
check "$(cpy "$T" 'print(common.tool("finish-x"))')" "None" "  cwd outside the project: not found"
check "$(cpy "$T/proj" 'print(common.module_path("wharf"))')" "$T/cache/wharf/1" "  module_path() reads the same row"
mkdir "$T/gonecwd"
check "$(cd "$T/gonecwd" && rmdir "$T/gonecwd" && CLAUDE_CONFIG_DIR="$CC" "$PYBIN" -I -c "import sys; sys.path.insert(0, '$T/cache-core/hooks'); import common; print(common.tool('nope'))" 2>&1)" "None" "  a removed cwd: None, no traceback"

echo "the rename's readers (both words count)"
old='2026-10-18T10:00:00-07:00 run r claude/x landed pr=#3 session=s tip=t rule=C by=sweep — ok'  # the old word, kept beside launched: the map keeps a line holding both
new='2026-10-18T10:00:00-07:00 run r claude/x launched pr=#3 session=s tip=t rule=C by=sweep account=a — ok'
check "$(py "print(bool(common.RUN_LAUNCHED.match('$old')), bool(common.RUN_LAUNCHED.match('$new')), common.RUN_LANDED is common.RUN_LAUNCHED)")" "True True True" "RUN_LAUNCHED reads an old and a new run line; RUN_LANDED is its old name"
check "$(py 'print(common.autofinish_outcome({"outcome": "landed", "pr": 3})); print(common.autofinish_outcome({"outcome": "launched", "pr": 4}))')" "this branch launched as #3
this branch launched as #4" "autofinish_outcome: both words merged the branch, said in the new word (rename S3)"
mkdir -p "$T/cd/claude"; printf '2026-10-18T10:00 landed claude/a #1\n2026-10-18T11:00 launched claude/b #2\n' > "$T/cd/claude/autofinished"
check "$(py 'print([(e["outcome"], common.autofinished_phrase(e)) for e in common.autofinished("'"$T/cd"'")])')" "[('landed', 'claude/a launched as #1'), ('launched', 'claude/b launched as #2')]" "  autofinished takes both; its phrase says launched for each"
check "$(py 'print(common.REFUSED_GATES)')" "('refused', 'not-launched')" "REFUSED_GATES: the gate word and its old one"
check "$(py 'print(common.ORIGIN_RC)')" "6" "ORIGIN_RC: one home for autofinish-run and cold_prompt (finish-stale-tip (g))"

echo "the CLI"
check "$("$RG" root)" "$ROOT" "regatta root"
check "$("$RG" has regatta)" "$M" "regatta has regatta"
# helm absent: a core-only copy of the checkout, since this one holds helm since B12 (AGENTS.md's
# "peer absent" trap); the overlay's checkout above holds no helm either, and is no fallback
CO="$T/core-only"; mkdir -p "$CO/.claude-plugin" "$CO/modules"; cp "$ROOT/.claude-plugin/marketplace.json" "$CO/.claude-plugin/"
cp -R "$M" "$CO/modules/"
out=$("$CO/modules/regatta/bin/regatta" has helm); check "$?:$out" "1:helm not installed" "regatta has helm: not installed, exit 1"
out=$("$CO/modules/regatta/bin/regatta" helm board 2>&1); check "$?:$out" "2:regatta: helm not installed" "regatta helm …: one line, exit 2 (G28)"
if [ -d "$ROOT/modules/helm" ]; then
  check "$("$RG" which helm)" "$ROOT/modules/helm/libexec/helm" "regatta which helm: libexec/, off PATH (C1)"
fi
mkdir -p "$CO/modules/zz-stand-in/bin"; cp "$T/legacy/bin/old-tool" "$CO/modules/zz-stand-in/bin/"
check "$("$CO/modules/regatta/bin/regatta" old-tool ready 7)" "legacy ready 7" "regatta <tool> …: runs the tool where it is, args passed"
check "$("$RG" old-tool ready 7 2>&1 >/dev/null | grep -c .)" 1 "  a tool only the overlay holds: not found, one line"
out=$("$RG" which 2>&1); check "$?:$out" "2:regatta which: wrong arguments — \`regatta help\`" "regatta which, no name: a usage error, exit 2"
rm "$T/config/regatta/overlay"
out=$("$RG" check); check "$?" 1 "regatta check without a home: exit 1"
echo "$out" | grep -q -- "--  home: none"; check $? 0 "  it says so"
out=$(REGATTA_HOME="$ROOT" "$RG" check); check "$?" 1 "  REGATTA_HOME set, still no home file: exit 1"
echo "$ROOT" > "$T/config/home"; ln -s "$T/gone" "$T/config/regatta/broken"
out=$("$RG" check); check "$?" 1 "  a dangling link: exit 1"
echo "$out" | grep -q -- "--  regatta/broken → $T/gone (missing)"; check $? 0 "  it names the link and its target"
rm "$T/config/regatta/broken"; out=$("$RG" check); check "$?" 0 "  all well: exit 0"
# B14b landing review: a `legacy` file with no marker is an overlay from before B14a, read as absent
echo "$T" > "$T/config/legacy"; out=$("$RG" check); check "$?" 1 "  a legacy file without regatta/overlay: exit 1"
echo "$out" | grep -q -- "--  legacy without regatta/overlay"; check $? 0 "  it says the overlay reads as absent"
rm "$T/config/legacy"
# a module's own keys (modules/<m>/config-keys): said by the check, never by the core's import
mkdir -p "$T/config/wharf-runs/ssh"; out=$("$RG" check); check "$?" 1 "  a module's key that cannot be read: exit 1"
echo "$out" | grep -q -- "--  wharf-runs/ssh unreadable"; check $? 0 "  it names the key"
rmdir "$T/config/wharf-runs/ssh"
for k in owner guarded orca-deny; do echo x > "$T/config/regatta/$k"; done
echo "$T/logs" > "$T/config/regatta/log-dir"; echo "$T/repos" > "$T/config/regatta/projects"; echo "$T" > "$T/config/regatta/overlay"
out=$("$RG" check); check "$?" 1 "  an overlay without a module's keys: exit 1"
check "$(echo "$out" | grep -c -- '^  --  wharf-runs/\(orca-pairs\|ssh\) missing')" 2 "  each missing key named"
check "$(py 'print(common.CONFIG_PROBLEMS)')" "[]" "  and the core still loads: a module's key is not the core's"
printf 'a:b\n' > "$T/config/wharf-runs/orca-pairs"; printf 'b:c\n' > "$T/config/wharf-runs/ssh"
# every other module's listed keys too (lighthouse's since B9): this case is about wharf-runs'
for k in $(cat "$ROOT"/modules/*/config-keys 2>/dev/null | grep -v '^#'); do
  [ -e "$T/config/$k" ] || { mkdir -p "$(dirname "$T/config/$k")"; echo x > "$T/config/$k"; }
done
out=$("$RG" check); check "$?" 0 "  with them written: exit 0"
rm -r "$T/config/wharf-runs" "$T/config/regatta/overlay"; for k in owner guarded orca-deny log-dir projects; do rm "$T/config/regatta/$k"; done
rm -rf "$T/config/aurora"   # the x the loop wrote: aurora/host has its own rows below
# the yard rows (scope-yard-any-host: one rule, common.scope_yard_allowed): one per scope, its yard or none
mkdir -p "$T/config/lighthouse"; printf 'laptop\nstudio\n' > "$T/config/lighthouse/hosts"
printf '{"repos": {"a": {}, "b": {}, "c": {}},\n "scopes": {"one": {"file": "o", "repos": ["a"], "yard": "studio"}, "two": {"file": "t", "repos": ["b"], "yard": null}, "three": {"file": "h", "repos": ["c"]}}}\n' > "$T/yd.json"
out=$("$RG" check); check "$?:$(echo "$out" | grep -c ' yard: ')" "0:0" "  no registry: no yard rows"
out=$(CLAUDE_REPOS_JSON="$T/yd.json" "$RG" check); check "$?" 0 "  every yard a listed host or none: exit 0"
check "$(echo "$out" | grep -c '^  ok  scope [a-z]* yard: ')" 3 "  one row per scope"
echo "$out" | grep -qx "  ok  scope one yard: studio"; check $? 0 "    a yard by its host"
check "$(echo "$out" | grep -c ' pass road: ')" 0 "    and no pass road row, where no scope names one"
sed 's/"yard": "studio"/"yard": "studio", "pass_road": "queue"/' "$T/yd.json" > "$T/pr.json"
out=$(CLAUDE_REPOS_JSON="$T/pr.json" "$RG" check); check "$?" 1 "  pass_road: queue with no slot key: exit 1"
echo "$out" | grep -qx -- "  --  scope one pass road: queue, and aurora/pass-slot is absent, so nothing on the queue road runs"; check $? 0 "    it names the scope and the key"
mkdir -p "$T/config/aurora"; printf 'sat\n07:00\n' > "$T/config/aurora/pass-slot"
CLAUDE_REPOS_JSON="$T/pr.json" "$RG" check > /dev/null; check "$?" 1 "  a slot that does not read: exit 1"
printf 'sat\n07:00\nUTC\n' > "$T/config/aurora/pass-slot"
out=$(CLAUDE_REPOS_JSON="$T/pr.json" "$RG" check); check "$?:$(echo "$out" | grep -cx '  ok  scope one pass road: queue')" "0:1" "  with a slot: ok"
sed 's/"pass_road": "queue"/"pass_road": "cloud"/' "$T/pr.json" > "$T/pr2.json"
CLAUDE_REPOS_JSON="$T/pr2.json" "$RG" check > /dev/null; check "$?" 1 "  a word that is neither road: exit 1"
rm "$T/config/aurora/pass-slot"; rmdir "$T/config/aurora"
out=$(CLAUDE_REPOS_JSON="$T/yd.json" "$RG" check)
echo "$out" | grep -qx "  ok  scope two yard: none"; check $? 0 "    null: none"
echo "$out" | grep -qx "  ok  scope three yard: none"; check $? 0 "    absent: none"
sed 's/"studio"/"nowhere"/' "$T/yd.json" > "$T/yd2.json"
out=$(CLAUDE_REPOS_JSON="$T/yd2.json" "$RG" check); check "$?" 1 "  an unknown yard for an open berthless scope: exit 1"
echo "$out" | grep -qx -- "  --  scope one yard: nowhere is not a known fleet host here (laptop, studio)"; check $? 0 "    it names the scope, the host and the known hosts"
head -c 30 "$T/yd.json" > "$T/yd3.json"
out=$(CLAUDE_REPOS_JSON="$T/yd3.json" "$RG" check); check "$?:$(echo "$out" | grep -c ' yard: ')" "1:0" "  a torn registry: exit 1, no row read from it"
# dedicated node isolation, berthless confidential scopes, and the unknown-folder note
printf '{"repos": {"k": {}, "o": {}, "p": {}, "s": {}},\n "scopes": {"sec": {"file": "s", "repos": ["k"], "confidential": true, "yard": "sec-agent"},\n  "far": {"file": "f", "repos": ["s"], "confidential": true, "yard": "far-agent"}}}\n' > "$T/yn.json"
printf '{"repos": {"k": {}, "o": {}, "p": {}},\n "scopes": {"sec": {"file": "s", "repos": ["k"], "confidential": true, "yard": "sec-agent"},\n  "oth": {"file": "o", "repos": ["o"], "confidential": true, "yard": "sec-agent"},\n  "opn": {"file": "p", "repos": ["p"], "yard": "sec-agent"}}}\n' > "$T/yn2.json"
mkdir -p "$T/config/wharf-runs/nodes/sec"; echo sec > "$T/config/wharf-runs/nodes/sec/scope"; echo sec-agent > "$T/config/wharf-runs/nodes/sec/ssh"
out=$(CLAUDE_REPOS_JSON="$T/yn.json" "$RG" check); check "$?" 0 "  a confidential scope's own node, and a node no folder here gives: exit 0"
echo "$out" | grep -qx "  ok  scope sec yard: sec-agent"; check $? 0 "    its own node folder: ok"
echo "$out" | grep -qx "  ..  scope far yard: far-agent, a node no folder here gives (judged where its node folder is)"; check $? 0 "    a berthless confidential scope's -agent yard with no folder here: a note, not a finding"
out=$(CLAUDE_REPOS_JSON="$T/yn2.json" "$RG" check); check "$?:$(echo "$out" | grep -c -- '^  --  scope [a-z]* yard: ')" "1:2" "  another scope's node, an open scope naming a confidential scope's node: two findings"
echo "$out" | grep -qx -- "  --  scope oth yard: sec-agent is scope sec's own node, not oth's"; check $? 0 "    another scope's node: names whose node it is"
echo "$out" | grep -qx -- "  --  scope opn yard: sec-agent is scope sec's own node, not opn's"; check $? 0 "    an open scope naming another scope's node: a finding"
# an open berthless scope on a shared node `scopes set` accepted where its folder is: a note here, never for a name another scope owns
printf '{"repos": {"k": {}, "p": {}},\n "scopes": {"sec": {"file": "s", "repos": ["k"], "confidential": true},\n  "opn": {"file": "p", "repos": ["p"], "yard": "box-agent"}}}\n' > "$T/yo.json"
out=$(CLAUDE_REPOS_JSON="$T/yo.json" "$RG" check); check "$?" 0 "  an open berthless scope's shared node with no folder here: exit 0"
echo "$out" | grep -qx "  ..  scope opn yard: box-agent, a node no folder here gives (judged where its node folder is)"; check $? 0 "    a note, as a confidential scope's"
sed 's/"confidential": true/"confidential": "yes"/; s/box-agent/sec-agent/' "$T/yo.json" > "$T/yo2.json"
sed 's/box-agent/sec-agent/' "$T/yo.json" > "$T/yo3.json"
mv "$T/config/wharf-runs/nodes/sec" "$T/sec.off"
for f in yo2 yo3; do
  out=$(CLAUDE_REPOS_JSON="$T/$f.json" "$RG" check)
  echo "$out" | grep -qx -- "  --  scope opn yard: sec-agent is scope sec's own node, not opn's"; check $? 0 "    a confidential scope's node by its name, untold here ($f): still a finding"
done
mv "$T/sec.off" "$T/config/wharf-runs/nodes/sec"
# the overlay may list the node in lighthouse/hosts too (2026-11-04): a listed dedicated node is still its own scope's only
printf 'laptop\nstudio\nSec-Agent\n' > "$T/config/lighthouse/hosts"
out=$(CLAUDE_REPOS_JSON="$T/yn2.json" "$RG" check); check "$?:$(echo "$out" | grep -c -- '^  --  scope [a-z]* yard: ')" "1:2" "  a node lighthouse/hosts lists: another scope's and an open scope's yard on it still two findings"
echo "$out" | grep -qx "  ok  scope sec yard: sec-agent"; check $? 0 "    …its own scope's yard on it: ok"
echo "$out" | grep -qx -- "  --  scope oth yard: sec-agent is scope sec's own node, not oth's"; check $? 0 "    …oth refused even when lighthouse/hosts lists the node"
printf 'laptop\nstudio\n' > "$T/config/lighthouse/hosts"
# Finding 1: a confidential scope's node folder with no ssh is NEVER counted as a shared node
rm "$T/config/wharf-runs/nodes/sec/ssh"
out=$(CLAUDE_REPOS_JSON="$T/yn.json" "$RG" check); check "$?" 1 "  its node folder with no ssh: exit 1"
echo "$out" | grep -q -- "^  --  scope sec yard: .*nodes/sec names scope sec and no ssh"; check $? 0 "    it says the folder has no ssh"
out=$(CLAUDE_REPOS_JSON="$T/yn2.json" "$RG" check); check "$?:$(echo "$out" | grep -c -- '^  --  scope [a-z]* yard: ')" "1:3" "  Finding 1: a confidential scope's node folder with no ssh refuses sec, oth and open berthless opn alike"
echo "$out" | grep -qx -- "  --  scope opn yard: sec-agent is scope sec's own node, not opn's"; check $? 0 "    open berthless scope never mistakes it for a shared node"
echo sec-agent > "$T/config/wharf-runs/nodes/sec/ssh"; printf 'x\n' > "$T/config/wharf-runs/nodes/stray"
out=$(CLAUDE_REPOS_JSON="$T/yn.json" "$RG" check); check "$?" 1 "  a node entry that is no folder: exit 1, no node told (fails closed)"
echo "$out" | grep -q -- "^  --  scope sec yard: .*nodes/stray is not a folder"; check $? 0 "    it names the entry"
echo "$out" | grep -q -- "^  --  scope far yard: .*nodes/stray is not a folder"; check $? 0 "    …and no node reads as unknown-here: far's note is a finding too"
rm "$T/config/wharf-runs/nodes/stray"
# case-blind peer matching, shared node as berthless confidential yard, unreadable nodes folder
printf '{"repos": {"k": {}, "o": {}},\n "scopes": {"sec": {"file": "s", "repos": ["k"], "confidential": true, "yard": "sec-agent"},\n  "oth": {"file": "o", "repos": ["o"], "confidential": true, "yard": "SEC-AGENT"}}}\n' > "$T/yn4.json"
out=$(CLAUDE_REPOS_JSON="$T/yn4.json" "$RG" check)
echo "$out" | grep -qx -- "  --  scope oth yard: SEC-AGENT is scope sec's own node, not oth's"; check $? 0 "  another scope's node in capitals: still a finding (peers matched case-blind)"
rm -r "$T/config/wharf-runs/nodes"; mkdir -p "$T/config/wharf-runs/node"; echo box > "$T/config/wharf-runs/node/name"
sed 's/"yard": "sec-agent"/"yard": "box-agent"/' "$T/yn.json" > "$T/yn5.json"
out=$(CLAUDE_REPOS_JSON="$T/yn5.json" "$RG" check)
echo "$out" | grep -q -- "^  --  scope sec yard: box-agent has no access to confidential scope sec"; check $? 0 "  the shared node this Mac drives as a berthless confidential scope's yard: a finding, never the note"
rm -r "$T/config/wharf-runs/node"
mkdir -p "$T/config/wharf-runs/nodes/sec"; echo sec > "$T/config/wharf-runs/nodes/sec/scope"; echo sec-agent > "$T/config/wharf-runs/nodes/sec/ssh"
if [ "$(id -u)" != 0 ]; then   # root searches any folder
  chmod 0644 "$T/config/wharf-runs/nodes"
  check "$(CLAUDE_REPOS_JSON="$T/yn.json" py 'r, t = common.read_registry(); p, w, h = common.nodes_here(r); print(p, "does not read" in (w or ""))' 2>&1)" "{} True" \
    "  a nodes folder it may list but not search: nothing told, said why, never a raise"
  chmod 0755 "$T/config/wharf-runs/nodes"
fi
# scope_yard_allowed: the one rule across every road
YH() { CLAUDE_REPOS_JSON="$1" py "r, t = common.read_registry(); $2"; }
check "$(YH "$T/yn2.json" 'print(common.scope_yard_allowed("sec", "sec-agent", r)[0], common.scope_yard_allowed("oth", "sec-agent", r)[0], common.scope_yard_allowed("opn", "sec-agent", r)[0])')" \
  "True False False" "  scope_yard_allowed: a confidential scope's own node folder; never another scope's, never an open scope's"
check "$(YH "$T/yn2.json" 'print(common.scope_yard_allowed("sec", "sec-agent", r, confidential=False)[0], common.scope_yard_allowed("opn", "sec-agent", r, confidential=True)[0])')" \
  "True False" "    …opening sec still keeps its own dedicated node; flagging opn adds no other scope's node"
echo opn > "$T/config/wharf-runs/nodes/sec/scope"
check "$(YH "$T/yn2.json" 'print(common.scope_yard_allowed("opn", "sec-agent", r, require_known=True)[0], common.scope_yard_allowed("opn", "sec-agent", r, confidential=True, require_known=True)[0], common.scope_yard_allowed("sec", "sec-agent", r)[0])')" \
  "False False False" "    …a folder of sec's name dedicated to opn: the name wins, and the folder keeps it from sec"
# a builder row is a vendor login on a host, never a host: berthed, listed in features, or on another scope's node
printf '{"repos": {"k": {}, "o": {}}, "scopes": {"opn": {"repos": ["o"]}, "ber": {"repos": ["o"], "berths": ["laptop", "studio-gpt", "sec-agent-gpt"]}, "sec": {"repos": ["k"], "confidential": true}}}\n' > "$T/yb.json"
[ -e "$T/config/wharf-runs/features" ] && cp "$T/config/wharf-runs/features" "$T/features.keep"
echo "studio-gpt:codex" > "$T/config/wharf-runs/features"
check "$(YH "$T/yb.json" 'a = common.scope_yard_allowed; print(a("opn", "studio-gpt", r, require_known=True), a("ber", "Studio-GPT", r)[0], a("ber", "sec-agent-gpt", r)[0], a("ber", "laptop", r)[0], "studio-gpt" in common._fleet_yard_hosts(r, {}, {}))')" \
  "(False, 'studio-gpt is a builder login of studio, not a host') False False True False" "  a builder row (in features, in berths, on another scope's node): never a yard, and never a known host"
rm "$T/config/wharf-runs/features"; [ -e "$T/features.keep" ] && mv "$T/features.keep" "$T/config/wharf-runs/features"
# a hand-edited yard with stray spaces reads as the rule reads it; a yard named and refused is told, not dropped in silence
printf '{"repos": {"o": {}}, "scopes": {"pad": {"repos": ["o"], "yard": " studio "}, "blank": {"repos": ["o"], "yard": "  "}, "out": {"repos": ["o"], "berths": ["laptop"], "yard": "studio"}}}\n' > "$T/yp.json"
check "$(YH "$T/yp.json" 'print(common.scope_yard("pad"), common.scope_yard("blank"), sorted(common.scope_yards().items()), common.allowed_yard_hosts(me="studio"), common.refused_yards(me="studio"), common.refused_yards(me="laptop"), common.yard_drives("pad", "studio", r, me="laptop"), common.yard_drives("out", "studio", r, me="laptop"))')" \
  "studio None [('out', 'studio'), ('pad', 'studio')] ({'studio'}, False) [('out', \"studio has no access to scope out (not in out's berths: laptop)\")] [] True False" \
  "  scope_yard strips; refused_yards names the scope this host may not drive, and why; yard_drives judges a peer's yard"
# a peer's yard that is by its name another confidential scope's own node: its tick refuses the scope, so nothing is left to it
check "$(YH "$T/yn2.json" 'd = lambda s: common.yard_drives(s, "sec-agent", r, me="laptop"); print(d("sec"), d("opn"), d("oth"))')" "True False False" \
  "  yard_drives: a confidential scope's own node drives its scope alone, judged from another host"
printf '{"repos": {"p": {}, "k": {}}, "scopes": {"sec": {"repos": ["k"], "confidential": true, "berths": ["sec-agent"]}, "opn": {"repos": ["p"], "yard": "sec-agent"}}}\n' > "$T/yq.json"
check "$(YH "$T/yq.json" 'print(common.allowed_yard_hosts(me="laptop"), common.allowed_yard_hosts(me="sec-agent"))')" "(set(), False) (set(), False)" \
  "  allowed_yard_hosts: that node is no yard for an open scope, from the laptop and on the node alike"
# an entry that is no object holds no repo: it refuses no other scope's keyed road
printf '{"repos": {"o": {}}, "scopes": {"opn": {"repos": ["o"], "yard": "studio"}, "old": null}}\n' > "$T/ynull.json"
check "$(YH "$T/ynull.json" 'print(common.scope_yard_allowed("opn", "studio", r, key="o"))')" "(True, None)" "  a null scope entry beside it: a keyed send is still allowed"
# Finding 1 direct check on nodes_here + scope_yard_allowed: confidential folder with no ssh
echo sec > "$T/config/wharf-runs/nodes/sec/scope"; rm "$T/config/wharf-runs/nodes/sec/ssh"
check "$(YH "$T/yn2.json" 's, sc, hp = set(), dict(), dict(); p, w, h = common.nodes_here(r, shared=s, scoped=sc, held_peers=hp); print(sorted(s), sc, "sec-agent" in hp, common.scope_yard_allowed("opn", "sec-agent", r)[0], common.scope_yard_allowed("sec", "sec-agent", r)[0])')" \
  "[] {'sec-agent': 'sec'} True False False" "  Finding 1: confidential node folder with no ssh is in scoped and held_peers, never shared, refused for opn and sec"
# this host as a named node (ME stands in for host_name): its payload's `scope`, else (an older render) its clones
rm -r "$T/config/wharf-runs/nodes"; mkdir -p "$T/config/wharf-runs/node"; NK="$T/config/wharf-runs/node"
echo sec > "$NK/scope"
check "$(YH "$T/yn2.json" 'print(common.scope_yard_allowed("sec", "box-agent", r, me="box-agent")[0], common.scope_yard_allowed("oth", "box-agent", r, me="box-agent")[0], common.nodes_here(r, me="Box-Agent")[0])')" \
  "True False {'box-agent': 'sec'}" "  this host as a node by its payload's scope: that scope's yard, no other's"
echo opn > "$NK/scope"
check "$(YH "$T/yn2.json" 'print(common.scope_yard_allowed("opn", "box-agent", r, me="box-agent", require_known=True)[0], common.scope_yard_allowed("opn", "box-agent", r, confidential=True, me="box-agent")[0], common.scope_yard_allowed("sec", "box-agent", r, me="box-agent")[0])')" \
  "True True False" "    …an open scope's node: opn's yard open or confidential, never sec's"
: > "$NK/scope"; printf 'k gh/k\n' > "$NK/clones"
check "$(YH "$T/yn2.json" 'print(common.nodes_here(r, me="sec-agent")[0], common.scope_yard_allowed("sec", "sec-agent", r, me="sec-agent")[0], common.scope_yard_allowed("opn", "sec-agent", r, me="sec-agent", require_known=True)[0])')" \
  "{'sec-agent': None} False False" "    an empty scope: a shared node, refused for berthless confidential sec and, by its name, for opn on the node itself too"
rm "$NK/scope"; printf 'k gh/k\np gh/p\n' > "$NK/clones"
check "$(YH "$T/yn2.json" 'print(common.scope_yard_allowed("sec", "sec-agent", r, me="sec-agent")[0], common.scope_yard_allowed("oth", "sec-agent", r, me="sec-agent")[0], common.scope_yard_allowed("opn", "sec-agent", r, me="sec-agent")[0])')" \
  "True False False" "  no scope key (an older render): the confidential scope its clones hold, no other, never an open one"
check "$(YH "$T/yn2.json" 'print(common.scope_yard_allowed("sec", "me-agent", r, me="me-agent")[0], common.scope_yard_allowed("opn", "me-agent", r, me="me-agent")[0])')" "False True" \
  "    …only where this host's name is that scope's peer: a shared node that carries its repo keeps opn's yard"
check "$(YH "$T/yn2.json" 'print(common.scope_yard_allowed("opn", "opn-agent", r, confidential=True, me="opn-agent")[0])')" "False" \
  "    …judged on the registry's own flags: a write that flags a carried repo's scope gets no node"
printf 'k gh/k\no gh/o\n' > "$NK/clones"
check "$(YH "$T/yn2.json" 'ok, w = common.scope_yard_allowed("sec", "sec-agent", r, me="sec-agent"); print(ok, "several confidential scopes (oth, sec)" in (w or ""))')" \
  "False True" "    clones of two confidential scopes' repos: refused, said why"
printf 'p gh/p\n' > "$NK/clones"
check "$(YH "$T/yn2.json" 'print(common.nodes_here(r, me="me-agent")[0], common.scope_yard_allowed("sec", "me-agent", r, me="me-agent")[0])')" \
  "{'me-agent': None} False" "    a shared node (no confidential repo cloned): no berthless confidential scope's yard"
rm -r "$T/config/wharf-runs"
# One rule across berths: any host in a scope's berths may be its yard — Mac or node, confidential or open,
# hosts-fenced or logins-fenced, whether or not lighthouse/hosts lists it
printf '{"repos": {"k": {}, "o": {}, "p": {}},\n "scopes": {"lf": {"file": "l", "repos": ["k"], "confidential": true, "fence": "logins", "berths": ["laptop", "Box-Agent"], "yard": "box-agent"},\n  "hf": {"file": "h", "repos": ["o"], "confidential": true, "berths": ["studio", "box-agent"], "yard": "box-agent"},\n  "opn": {"file": "p", "repos": ["p"], "berths": ["box-agent"], "yard": "box-agent"}}}\n' > "$T/ys.json"
NK="$T/config/wharf-runs/node"; FD="$T/config/wharf-runs/nodes/box"; mkdir -p "$FD"; echo box-guest > "$FD/ssh"
check "$(YH "$T/ys.json" 's = set(); p, w, h = common.nodes_here(r, shared=s); print(p, sorted(s)); print(common.scope_yard_allowed("lf", "box-agent", r, require_known=True)[0], common.scope_yard_allowed("hf", "box-agent", r, require_known=True)[0], common.scope_yard_allowed("hf", "studio", r, require_known=True)[0], common.scope_yard_allowed("opn", "box-agent", r, require_known=True)[0])')" \
  "{'box-agent': None} ['box-agent']
True True True True" "  one rule: any berthed host — shared node or Mac, logins-fenced, hosts-fenced or open — allowed"
out=$(CLAUDE_REPOS_JSON="$T/ys.json" "$RG" check); check "$?" 0 "    regatta check: all three ok (exit 0)"
echo "$out" | grep -qx "  ok  scope lf yard: box-agent"; check $? 0 "      lf ok"
echo "$out" | grep -qx "  ok  scope hf yard: box-agent"; check $? 0 "      hf ok (no fence==logins special case)"
echo "$out" | grep -qx "  ok  scope opn yard: box-agent"; check $? 0 "      opn ok (open scope may use a shared node)"
sed 's/"berths": \["laptop", "Box-Agent"\]/"berths": ["laptop"]/' "$T/ys.json" > "$T/ys2.json"
check "$(YH "$T/ys2.json" 'print(common.scope_yard_allowed("lf", "box-agent", r, require_known=True)[0], common.scope_yard_allowed("lf", "studio", r, require_known=True)[0], common.scope_yard_allowed("lf", "laptop", r, require_known=True)[0])')" \
  "False False True" "    berths that omit a host (node or listed Mac): refused; host in berths: allowed"
sed 's/"fence": "logins", "berths": \["laptop", "Box-Agent"\]/"fence": "logins", "berths": "box-agent"/' "$T/ys.json" > "$T/ys3.json"
check "$(YH "$T/ys3.json" 'print(common.scope_yard_allowed("lf", "box-agent", r)[0])')" "False" "    berths that do not read (a string): refused"
mkdir -p "$NK"; echo box > "$NK/name"; echo box-host > "$NK/ssh"
check "$(YH "$T/ys.json" 'print(common.scope_yard_allowed("lf", "box-agent", r)[0])')" "True" \
  "    the shared node's own keys beside its folder: still allowed"
rm "$FD/ssh"
check "$(YH "$T/ys.json" 's = set(); common.nodes_here(r, shared=s); ok, w = common.scope_yard_allowed("lf", "box-agent", r); print(sorted(s), ok, "no ssh" in (w or ""))')" "[] False True" \
  "    …the folder with no ssh: refused, saying no ssh"
rm -r "$T/config/wharf-runs/nodes"
check "$(YH "$T/ys.json" 's = set(); p, w, h = common.nodes_here(r, shared=s); print(p, sorted(s), common.scope_yard_allowed("lf", "box-agent", r, require_known=True)[0])')" "{'box-agent': None} [] True" \
  "    …with no node folder, box-agent in berths is still allowed (access vs transport; node/ssh never dialed)"
echo box-guest > "$NK/agent-ssh"
check "$(YH "$T/ys.json" 's = set(); p, w, h = common.nodes_here(r, shared=s); print(sorted(s), common.scope_yard_allowed("lf", "box-agent", r)[0], common.scope_yard_allowed("hf", "box-agent", r)[0])')" "['box-agent'] True True" \
  "    …with its guest's alias in node/agent-ssh: positively told shared, allowed for both lf and hf"
rm "$NK/agent-ssh"; ln -s "$T/gone" "$NK/agent-ssh"
check "$(YH "$T/ys.json" 's = set(); p, w, h = common.nodes_here(r, shared=s); print(p, w, sorted(s)); print(common.nodes_here(r))')" "{'box-agent': None} None []
({'box-agent': None}, None, {})" \
  "    …a guest alias that will not read: none shared, no reason, and a caller not asking for SHARED reads as before"
rm -r "$NK"; mkdir -p "$FD"; echo box-guest > "$FD/ssh"; echo opn > "$FD/scope"
check "$(YH "$T/ys.json" 's = set(); common.nodes_here(r, shared=s); print(sorted(s), common.scope_yard_allowed("lf", "box-agent", r)[0], common.scope_yard_allowed("opn", "box-agent", r)[0])')" "[] False True" \
  "    an open scope's dedicated node folder: never shared, refused for lf, allowed for opn"
mkdir -p "$T/config/wharf-runs/nodes/box2"; echo box > "$T/config/wharf-runs/nodes/box2/name"; echo box-guest > "$T/config/wharf-runs/nodes/box2/ssh"
check "$(YH "$T/ys.json" 's = set(); common.nodes_here(r, shared=s); print(sorted(s), common.scope_yard_allowed("lf", "box-agent", r)[0])')" "[] False" \
  "    …beside a scope-less folder of the same peer: still not shared, still refused for lf"
echo hf > "$FD/scope"; rm "$FD/ssh"
check "$(YH "$T/ys.json" 's = set(); p, w, h = common.nodes_here(r, shared=s); print(sorted(s), common.scope_yard_allowed("lf", "box-agent", r)[0], sorted(h))')" "[] False ['hf']" \
  "    …nor beside another confidential scope's held folder of the same peer"
rm -r "$T/config/wharf-runs/nodes/box2"; echo box-guest > "$FD/ssh"
check "$(YH "$T/ys.json" 'print(common.scope_yard_allowed("lf", "box-agent", r)[0], common.scope_yard_allowed("hf", "box-agent", r)[0])')" "False True" \
  "    another confidential scope's node: its own scope's alone"
printf 'x\n' > "$T/config/wharf-runs/nodes/stray"; rm "$FD/scope"
check "$(YH "$T/ys.json" 's = set(); p, w, h = common.nodes_here(r, shared=s); print(sorted(s), bool(w), common.scope_yard_allowed("lf", "box-agent", r)[0], common.scope_yard_allowed("hf", "studio", r)[0], common.scope_yard_allowed("hf", "studio", r, me="studio")[0])')" "[] True False True True" \
  "    a node entry that does not read: fails closed for -agent peers, Mac yard in berths (even me=studio) still allowed"
mkdir -p "$NK"; ln -s "$T/missing-node-scope" "$NK/scope"
check "$(YH "$T/ys.json" 'print(common.scope_yard_allowed("hf", "studio", r, me="studio")[0])')" "False" \
  "    an unreadable wharf-runs/node/scope: refuses non-agent host matching me"
rm -r "$NK"
rm -r "$T/config/wharf-runs/nodes"; mkdir -p "$NK"; : > "$NK/scope"
check "$(YH "$T/ys.json" 'print(common.scope_yard_allowed("lf", "box-agent", r, me="box-agent")[0], common.scope_yard_allowed("hf", "box-agent", r, me="box-agent")[0])')" "True True" \
  "    this host as a shared node (an empty payload scope): allowed for both berthed scopes"
rm -r "$T/config/wharf-runs"
# Finding 2: open berthless umbrella taking a confidential repo never refuses the confidential scope's own node,
# while sending the confidential repo under the open umbrella to a host without access to the confidential scope refuses
printf '{"repos": {"sec-r": {}, "open-r": {}},\n "scopes": {"all": {"repos": ["*"], "yard": "studio"},\n  "sec": {"repos": ["sec-r"], "confidential": true, "yard": "sec-agent"}}}\n' > "$T/yumb.json"
mkdir -p "$T/config/wharf-runs/nodes/sec"; echo sec > "$T/config/wharf-runs/nodes/sec/scope"; echo sec-agent > "$T/config/wharf-runs/nodes/sec/ssh"
check "$(YH "$T/yumb.json" 'print(common.scope_yard_allowed("sec", "sec-agent", r, key="sec-r")[0], common.scope_yard_allowed("all", "studio", r, key="sec-r")[0], common.scope_yard_allowed("all", "studio", r, key="open-r")[0])')" \
  "True False True" "  Finding 2: open berthless umbrella does not refuse sec's own node for sec-r, still refuses open send of sec-r to studio"
rm -r "$T/config/wharf-runs"
# With no node folder here, the registry's names still tell a confidential scope's own node (an open repo's `hosts` may name it)
printf '{"repos": {"p": {}, "q": {"hosts": ["sec-agent"]}, "k": {}},\n "scopes": {"opn": {"repos": ["p", "q"]},\n  "sec": {"repos": ["k"], "confidential": true, "berths": ["sec-agent"], "yard": "sec-agent"}}}\n' > "$T/yname.json"
check "$(YH "$T/yname.json" 'ok, w = common.scope_yard_allowed("opn", "Sec-Agent", r, require_known=True); t, tw = common.scope_yard_allowed("opn", "typo", r, require_known=True); print(ok, w, t, "sec-agent" in tw, common.scope_yard_allowed("sec", "sec-agent", r)[0])')" \
  "False Sec-Agent is scope sec's own node, not opn's False False True" "  a confidential scope's node untold here: refused for an open scope by its name, and never listed as a known host"
# A berthless confidential scope's anchor listed by its path: its repo's `hosts` read as by its key
check "$(YH "$T/yname.json" 'r = {"repos": {"know": {"hosts": ["studio"]}}, "scopes": {"abs": {"repos": [str(common.PROJECTS / "know")], "confidential": True}}}; print(common.scope_yard_allowed("abs", "studio", r)[0], common.scope_yard_allowed("abs", "laptop", r)[0])')" \
  "True False" "  an anchor listed by path: its explicit hosts may be the yard, no other"
# Malformed non-boolean confidential flag fails closed in cross-scope key= check and never leaks hosts into _fleet_yard_hosts
printf '{"repos": {"sec-r": {"hosts": ["sec-host"]}, "open-r": {}},\n "scopes": {"all": {"repos": ["*"], "yard": "studio"},\n  "sec": {"repos": ["sec-r"], "confidential": "true", "berths": ["sec-agent"]}}}\n' > "$T/ybadc.json"
check "$(YH "$T/ybadc.json" 'ok, w = common.scope_yard_allowed("all", "studio", r, key="sec-r"); print(ok, "not true or false" in (w or ""), common.scope_yard_allowed("all", "sec-agent", r, require_known=True)[0], common.scope_yard_allowed("all", "sec-host", r, require_known=True)[0])')" \
  "False True False False" "  non-boolean confidential flag on sibling scope fails closed in key= and _fleet_yard_hosts"
# Confidential scope omitting repos is treated as empty (matching registry_malformed/scope_of_repo), never breaking open sends or repo hosts
printf '{"repos": {"open-r": {"hosts": ["extra-mac"]}},\n "scopes": {"dock": {"repos": ["open-r"], "yard": "studio"},\n  "empty_conf": {"file": "e.code-workspace", "confidential": true}}}\n' > "$T/yomitted.json"
check "$(YH "$T/yomitted.json" 'print(common.scope_yard_allowed("dock", "studio", r, key="open-r")[0], common.scope_yard_allowed("dock", "extra-mac", r, require_known=True)[0])')" \
  "True True" "  confidential scope omitting repos never blocks open sends or drops open repo hosts"
# Opening a confidential scope (confidential=False, require_known=True) includes its own repo hosts in _fleet_yard_hosts
printf '{"repos": {"know": {"hosts": ["far-mac"]}},\n "scopes": {"sec": {"repos": ["know"], "confidential": true}}}\n' > "$T/yopen.json"
check "$(YH "$T/yopen.json" 'print(common.scope_yard_allowed("sec", "far-mac", r, confidential=False, require_known=True)[0])')" \
  "True" "  confidential=False with require_known=True includes the opening scope's own repo hosts"
# shared_yard: positive evidence only, for the readers that fence every confidential `-agent` yard (plumb's)
SY='s = set(); p, w, h = common.nodes_here(r, shared=s); sy = lambda n, sc: common.shared_yard(n, sc, p, s)'
FD="$T/config/wharf-runs/nodes/box"; mkdir -p "$FD"; echo box-guest > "$FD/ssh"
check "$(YH "$T/ys.json" "$SY"'; print(sy("lf", r["scopes"]["lf"]), sy("hf", r["scopes"]["hf"]), sy("opn", dict(r["scopes"]["opn"], yard="box-agent")))')" \
  "True True False" "  shared_yard: any confidential scope's berthed yard this host tells shared (lf and hf alike); not an open scope"
check "$(YH "$T/ys.json" "$SY"'; print(sy("lf", dict(r["scopes"]["lf"], yard="lf-agent", berths=["lf-agent"])), sy("lf", dict(r["scopes"]["lf"], berths=["laptop"])), sy("lf", dict(r["scopes"]["lf"], berths="box-agent")), sy("lf", dict(r["scopes"]["lf"], yard=["box-agent"])))')" \
  "False False False False" "    …never its own node's peer, a yard its berths lack, berths or a yard that do not read"
echo lf > "$FD/scope"
check "$(YH "$T/ys.json" "$SY"'; print(sy("lf", r["scopes"]["lf"]))')" "False" "    …nor the scope's own node named otherwise (its folder's scope)"
rm "$FD/ssh"
check "$(YH "$T/ys.json" "$SY"'; print(sy("lf", r["scopes"]["lf"]), sy("hf", r["scopes"]["hf"]))')" "False False" "    …nor a confidential scope's node folder with no ssh (Finding 1)"
rm -r "$T/config/wharf-runs"
check "$(YH "$T/ys.json" "$SY"'; print(sy("lf", r["scopes"]["lf"]))')" "False" "    …nor a yard this host cannot tell (no folder, no guest alias): fenced as before"
check "$(YH "$T/yd3.json" 'ok, w = common.scope_yard_allowed("one", "studio"); print(ok, "does not read" in (w or ""))')" "False True" \
  "  a torn registry: refused, said why"
# open_berths (mirror-push-split S24): known fleet hosts admitted by scope_yard_allowed(..., require_known=True) for at least one open scope
printf '{"repos": {"open-r": {"hosts": ["peer-a", "sec-agent", "studio-gpt"]}, "sec-r": {"hosts": ["sec-only"]}},\n "scopes": {"opn": {"repos": ["open-r"]}, "opn2": {"repos": ["open-r"], "berths": ["peer-b"]},\n  "sec": {"repos": ["sec-r"], "confidential": true, "berths": ["sec-agent", "sec-only"]},\n  "badc": {"repos": ["sec-r"], "confidential": "true", "berths": ["bad-host"]}}}\n' > "$T/yob.json"
mkdir -p "$T/config/wharf-runs/nodes/box"; echo sec > "$T/config/wharf-runs/nodes/box/scope"; echo box-ssh > "$T/config/wharf-runs/nodes/box/ssh"
mkdir -p "$T/config/wharf-runs/nodes/shr"; echo shr-ssh > "$T/config/wharf-runs/nodes/shr/ssh"
printf 'studio\nbox-agent\n' > "$T/config/lighthouse/hosts"
check "$(YH "$T/yob.json" 'print(common.open_berths(reg=r, me="laptop"))')" "(['peer-a', 'peer-b', 'shr-agent', 'studio'], None)" \
  "  open_berths: admits open-scope berths and shared nodes; excludes confidential nodes (named or folder-bound), confidential-only hosts, malformed-flag scopes, builders and invented hosts"
check "$(YH "$T/yob.json" 'print(common.open_berths(path="'"$T/yd3.json"'")[0], "does not read" in (common.open_berths(path="'"$T/yd3.json"'")[1] or ""))')" "[] True" \
  "  open_berths: torn registry fails closed"
check "$(YH "$T/yob.json" 'print(common.open_berths(path="'"$T/no-such.json"'"))')" "([], None)" \
  "  open_berths: missing registry without overlay returns empty with no error"
mkdir -p "$T/config/wharf-runs/nodes/oth"; printf '\377\n' > "$T/config/wharf-runs/nodes/oth/ssh"
check "$(YH "$T/yob.json" 'h, w = common.open_berths(reg=r, me="laptop"); print(h, "cannot all be told" in (w or ""))')" "['peer-a', 'peer-b', 'studio'] True" \
  "  open_berths: a node folder that does not read gives its reason beside the hosts still told"
rm -r "$T/config/wharf-runs/nodes/oth"
check "$(YH "$T/yob.json" 'exec("def bad(*a, **k): raise common.re.error(\"bad range\")"); common._fleet_yard_hosts = bad; h, w = common.open_berths(reg=r, me="laptop"); print(h, "pattern does not read" in (w or ""))')" "[] True" \
  "  open_berths: a repos pattern Python 3.9 refuses fails closed, with no raise"
check "$(YH "$T/yob.json" 'exec("def bad(*a, **k): raise common.re.error(\"bad range\")"); common._nodes_snapshot = bad; h, w = common.open_berths(reg=r, me="laptop"); print(h, "pattern does not read" in (w or ""))')" "[] True" \
  "    …nor where the node snapshot meets it first"
# Import the core before placing the marker: this fixture does not install the overlay's required keys.
mkdir -p "$T/config/regatta"
check "$(YH "$T/yob.json" '(common.CONFIG / "regatta" / "overlay").write_text("fixture\n"); h, w = common.open_berths(path="'"$T/no-such.json"'"); print(h, "missing beside an overlay" in (w or ""))')" "[] True" \
  "  open_berths: missing registry beside overlay fails closed"
rm -f "$T/config/regatta/overlay"
printf '{"repos": {"sec-r": {}}, "scopes": {"sec": {"repos": ["sec-r"], "confidential": true, "berths": ["studio"]}}}\n' > "$T/yobc.json"
check "$(YH "$T/yobc.json" 'print(common.open_berths(reg=r, me="laptop"))')" "([], None)" \
  "  open_berths: confidential scopes alone admit no open berth"
rm -rf "$T/config/wharf-runs"
rm -r "$T/config/lighthouse"
# the fleet queue's two rows (dispatch-queue S2): a home, and the queue-sweep job beside it
mkdir -p "$T/config/wharf-runs"; echo off > "$T/config/wharf-runs/queue-repo"
out=$("$RG" check); check "$?:$(echo "$out" | grep -c '  queue home: \|  queue-sweep: ')" "0:0" "  a queue home off: exit 0, no queue row"
echo "$T/q.git" > "$T/config/wharf-runs/queue-repo"; echo org.example.claude > "$T/config/wharf-runs/label-prefix"
LA="$HOME/Library/LaunchAgents"; SWEEP="$LA/org.example.claude.queue-sweep.plist"   # dispatch's own LA, the job's path once
# Linux reads the same plist through wharf-runs' systemd-launchctl (S7), so the same cases: its user manager
# stood in as up (the shim's `manager` probe asks systemctl is-system-running), and once as down below
printf '#!/bin/sh\ncase "$*" in *is-system-running*) echo "${STUB_MANAGER:-running}"; [ "${STUB_MANAGER:-running}" = running ];; esac\n' > "$T/systemctl"
chmod +x "$T/systemctl"; export SYSTEMD_LAUNCHCTL_SYSTEMCTL="$T/systemctl"
out=$("$RG" check); rc=$?
if [ "$(uname)" != Darwin ]; then
  out2=$(STUB_MANAGER=offline "$RG" check); check "$?" 0 "  a queue home with no user manager answering: exit 0, the sweep a note"
  echo "$out2" | grep -q -- "..  queue-sweep: no launchd or systemd user manager here"; check $? 0 "    its row says so (a systemctl on PATH is no manager)"
fi
check "$rc" 1 "  a queue home and no queue-sweep job: exit 1"
echo "$out" | grep -qx "  ok  queue home: $T/q.git"; check $? 0 "    the home's row"
echo "$out" | grep -q -- "--  queue-sweep: no job here ($SWEEP)"; check $? 0 "    the sweep's row names the job it looked for"
mkdir -p "$LA"; touch "$SWEEP"
# launchd stood in: it holds the job while $T/held exists (S2a's landing review, item 3: the file is not the job)
printf '#!/bin/sh\n[ "$1" = print ] && [ -f "%s/held" ]\n' "$T" > "$T/launchctl"; chmod +x "$T/launchctl"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 1 "  the plist but launchd does not hold it: exit 1"
echo "$out" | grep -q -- "--  queue-sweep: its plist is here but launchd does not hold it ($SWEEP)"; check $? 0 "    its row says so"
touch "$T/held"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 0 "  with the job loaded: exit 0"
echo "$out" | grep -q "^  ok  queue-sweep: every 10 min"; check $? 0 "    its row ok"
# queue-no-eat S6: the audit's row, read from the sweep's last verdict (queue-audit.json beside the queue's log)
echo "$out" | grep -q -- "..  queue audit: no verdict yet"; check $? 0 "  no audit verdict yet: a note, exit 0 above"
AV="${LA%/LaunchAgents}/Logs/claude-weekly/queue-audit.json"; mkdir -p "$(dirname "$AV")"
printf '{"at": %s, "findings": 2, "rules": {"N1": 1, "N3": 1}, "stores": ["fleet"], "unread": []}' "$(date +%s)" > "$AV"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 1 "  an audit verdict with findings: exit 1"
echo "$out" | grep -qF -- "--  queue audit: 2 finding(s) (N1 1, N3 1), 0 min ago — \`dispatch-queue audit --no-eat\` names each"; check $? 0 "    its row counts them by rule"
printf '{"at": %s, "findings": 2, "rules": {"N3": 2}, "stores": ["fleet"], "unread": []}' "$(( $(date +%s) - 4 * 3600 ))" > "$AV"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 0 "  an old verdict's findings: a note, exit 0"
echo "$out" | grep -qF -- "..  queue audit: 2 finding(s) (N3 2), 4 h ago"; check $? 0 "    its row a note naming them"
printf '{"at": %s, "findings": 0, "legacy": 7, "rules": {}, "stores": ["fleet"], "unread": []}' "$(( $(date +%s) - 4 * 3600 ))" > "$AV"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 0 "  an old clean verdict: exit 0, legacy findings beside"
echo "$out" | grep -q "queue audit: no job eaten"; check $? 1 "    no 'no job eaten' of a verdict that says nothing of now"
echo "$out" | grep -q -- "..  queue audit: no verdict for 4 h"; check $? 0 "    an old verdict a note"
echo "$out" | grep -q -- "..  queue audit: 7 legacy finding(s): entries from before the ledger"; check $? 0 "    legacy findings a note"
printf '{"at": %s, "findings": 0, "rules": {}, "stores": ["fleet"], "unread": ["scope=ab"]}' "$(date +%s)" > "$AV"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 0 "  a store unread: exit 0"
echo "$out" | grep -q -- "..  queue audit: scope=ab did not read"; check $? 0 "    a note naming it"
echo "$out" | grep -q "queue audit: no job eaten"; check $? 1 "    and no 'no job eaten'"
printf '{"at": %s, "findings": 0, "legacy": 7, "rules": {}, "stores": ["fleet"], "unread": []}' "$(date +%s)" > "$AV"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 0 "  a fresh clean verdict: exit 0"
echo "$out" | grep -q "^  ok  queue audit: no job eaten (0 min ago)"; check $? 0 "    its row ok"
printf '{"at": %s, "findings": 0, "rules": {}, "stores": ["fleet"], "unread": [], "cached": ["fleet"]}' "$(date +%s)" > "$AV"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 0 "  a store read from this host's last fetch: exit 0"
echo "$out" | grep -q -- "..  queue audit: no finding, but fleet read this host's last fetch"; check $? 0 "    a note naming it"
echo "$out" | grep -q "queue audit: no job eaten"; check $? 1 "    and no 'no job eaten' of a copy that may be days old"
printf '{"at": %s, "findings": 0, "rules": {}, "stores": [], "unread": []}' "$(date +%s)" > "$AV"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check)
echo "$out" | grep -q -- "..  queue audit: no finding in what read, and not every store read"; check $? 0 "  no store judged: a note, never ok"
rm -f "$AV"
# a label move (wharf-runs/label-prefix-previous): the sweep under the previous prefix is read while the new one is absent
OSW="$LA/org.old.jobs.queue-sweep.plist"; rm -f "$SWEEP"; touch "$OSW"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 1 "  no previous key: a sweep under another prefix is not this host's (today's behaviour)"
echo org.old.jobs > "$T/config/wharf-runs/label-prefix-previous"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 0 "  with it, the sweep under the previous prefix loaded: exit 0"
echo "$out" | grep -qF "  ok  queue-sweep: every 10 min ($OSW) — under the previous label prefix; the next dispatch here relabels it"; check $? 0 "    its row names it and what moves it"
touch "$SWEEP"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check)
echo "$out" | grep -qF "  ok  queue-sweep: every 10 min ($SWEEP)"; check $? 0 "    both there: the current prefix's is the one read"
echo "$out" | grep -q "under the previous label prefix"; check $? 1 "    and its row names no move"
echo org.example.claude > "$T/config/wharf-runs/label-prefix-previous"
out=$(DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check)
echo "$out" | grep -q "under the previous label prefix"; check $? 1 "  a previous key equal to the prefix is none: no move named"
rm -f "$OSW" "$T/config/wharf-runs/label-prefix-previous"
if [ "$(uname)" = Darwin ]; then   # the listener row is a note off macOS
  # S8: a kick-roads line naming sheep for this host wants its listener service held by launchd
  printf '#!/bin/sh\ncase "$2" in *queue-sweep) exit 0;; *dev.spacesheep.stream.*) [ -f "%s/heard" ];; *) exit 1;; esac\n' "$T" > "$T/launchctl"
  out=$(DISPATCH_HOST=hosta DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?:$(echo "$out" | grep -c 'kick listener')" "0:0" "  no kick-roads line: no listener row"
  echo "hosta:sheep,ssh" > "$T/config/wharf-runs/kick-roads"
  out=$(DISPATCH_HOST=hosta DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 1 "  a line naming sheep and no listener: exit 1"
  echo "$out" | grep -q -- "--  kick listener: wharf-runs/kick-roads names sheep for hosta, and launchd holds no listener on kick/hosta (dev.spacesheep.stream.kick-hosta)"; check $? 0 "    the row names the stream and the CLI's label"
  printf 'hosta:\nsheep,\nssh\n' > "$T/config/wharf-runs/kick-roads"
  out=$(DISPATCH_HOST=hosta DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?:$(echo "$out" | grep -c -- '--  kick listener')" "1:1" "  the line written one word per line reads the same (S8 review)"
  touch "$T/heard"
  out=$(DISPATCH_HOST=hosta DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$?" 0 "  the listener held: exit 0"
  echo "$out" | grep -q "^  ok  kick listener: kick/hosta"; check $? 0 "    its row ok"
  out=$(DISPATCH_HOST=hostb DISPATCH_LAUNCHCTL="$T/launchctl" "$RG" check); check "$(echo "$out" | grep -c 'kick listener')" 0 "  another host's line: no row here"
  rm -f "$T/heard" "$T/config/wharf-runs/kick-roads"
fi
rm -f "$SWEEP" "$T/held" "$T/launchctl"
unset SYSTEMD_LAUNCHCTL_SYSTEMCTL
rm -r "$T/config/wharf-runs"
# aurora/host against lighthouse/hosts (the weekly host rule's row): case-blind, as the rule compares
mkdir -p "$T/config/lighthouse" "$T/config/aurora"; printf 'laptop\nstudio\n' > "$T/config/lighthouse/hosts"; echo Studio > "$T/config/aurora/host"
out=$("$RG" check); check "$?:$(echo "$out" | grep -c -- '--  aurora/host')" "0:0" "  aurora/host a host lighthouse/hosts lists (in capitals): exit 0, no finding"
echo nowhere > "$T/config/aurora/host"
out=$("$RG" check); check "$?" 1 "  aurora/host naming a host lighthouse/hosts does not list: exit 1"
echo "$out" | grep -qx -- "  --  aurora/host names nowhere, which lighthouse/hosts does not list (laptop, studio): no host here runs the weekly jobs (your overlay's bootstrap.sh --config)"; check $? 0 "    it names the host and the list"
check "$(echo "$out" | grep -c '^  ok  aurora/host')" 0 "    and the key is not also ok"
rm "$T/config/lighthouse/hosts"
out=$("$RG" check); check "$?" 0 "  no lighthouse/hosts: nothing to check the host against, exit 0"
echo my_mac > "$T/config/aurora/host"
out=$("$RG" check); check "$?" 1 "  aurora/host naming what no host name can be (an underscore): exit 1"
echo "$out" | grep -q -- "--  aurora/host names my_mac, which no host's name can be"; check $? 0 "    saying so"
printf 'laptop\nstudio\n' > "$T/config/aurora/host"
out=$("$RG" check); check "$?" 1 "  aurora/host with two lines: exit 1"
echo "$out" | grep -q -- "--  aurora/host has 2 lines, and names one host: the weekly jobs refuse"; check $? 0 "    saying so"
rm -r "$T/config/lighthouse" "$T/config/aurora"

echo "the weekly jobs' host rule (common.weekly_host: weekly-run's night, sextant-run, both installers)"
# A config dir of its own; each case writes the keys it reads. Moved from aurora's and sextant's suites
# (2026-10-24): each runner's suite keeps the cases for how it treats a verdict.
WH="$T/wh"; mkdir -p "$WH/aurora"; AH="$WH/aurora/host"; SKH="$WH/aurora/skip-hosts"
H=$(py 'print(common.host_name())'); HU=$(printf %s "$H" | tr a-z A-Z)
wh() { REGATTA_CONFIG="$WH" py "v, l, n = common.weekly_host($1); print(v + '|' + l + '|' + ' / '.join(n))"; }
AHINT="aurora install.sh --schedule refuses here, --remove unloads a job loaded before"
SHINT="sextant install.sh --schedule refuses here, --unschedule removes a job loaded before"
NOTE="note: aurora/skip-hosts is deprecated: write aurora/host, the one host the weekly jobs run on (your overlay's bootstrap.sh --config)"
check "$(wh '"aurora"')" "run||" "neither key and no overlay: run (an install on one machine)"
echo "$H" > "$AH"; check "$(wh '"aurora"')" "run||" "aurora/host names this host: run, no note"
printf '\xEF\xBB\xBF%s \r\n' "$HU" > "$AH"; check "$(wh '"aurora"')" "run||" "  in capitals, with a BOM, a trailing space and CRLF: still this host"
echo host-a > "$AH"
check "$(wh '"aurora"')" "skip|skipped: aurora does not run on $H (aurora/host names host-a; $AHINT)|" "aurora/host names another host: skip, naming it and aurora's --remove"
check "$(wh '"sextant"')" "skip|skipped: sextant does not run on $H (aurora/host names host-a; $SHINT)|" "  sextant's hint names --unschedule, never --remove (which takes the ideas intake with it)"
check "$(wh '"night"')" "skip|skipped: night does not run on $H (aurora/host names host-a)|" "  a job with no installer: no hint"
: > "$AH"; check "$(wh '"aurora"')" "refuse|refused: aurora/host is empty: it names no host to run on|" "aurora/host empty: refuse"
printf '%s\nhost-a\n' "$H" > "$AH"; check "$(wh '"aurora"')" "refuse|refused: aurora/host names one host, and it has 2 lines|" "two lines, this host first: refuse (one host, never a list)"
rm "$AH"; mkdir "$AH"; check "$(wh '"aurora"' | cut -d'(' -f1)" "refuse|refused: aurora/host cannot be read " "aurora/host unreadable (a folder): refuse"
rmdir "$AH"; ln -s "$T/not-mounted/host" "$AH"
check "$(wh '"aurora"')" "refuse|refused: aurora/host cannot be read (a link whose target is missing)|" "aurora/host a dangling link: refuse, never read as no key"
rm "$AH"; echo host-a > "$SKH"
check "$(wh '"aurora"')" "run||$NOTE" "no aurora/host, a skip-hosts not listing this host: the old rule runs it, with the deprecation note"
printf 'elsewhere\n%s\n' "$HU" > "$SKH"
check "$(wh '"aurora"')" "skip|skipped: aurora does not run on $H (aurora/skip-hosts; $AHINT)|$NOTE" "  this host listed (in capitals): skip, the note too"
printf '\xEF\xBB\xBF%s \r\n' "$H" > "$SKH"; check "$(wh '"aurora"' | cut -d'|' -f1)" "skip" "  a BOM, a trailing space and CRLF still match"
echo "$H" > "$AH"; check "$(wh '"aurora"')" "run||" "aurora/host beside a skip-hosts listing this host: aurora/host decides, skip-hosts is not read"
rm "$AH" "$SKH"; mkdir "$SKH"
check "$(wh '"aurora"' | sed 's/cannot be read (.*)|/cannot be read (..)|/')" "refuse|refused: aurora/skip-hosts cannot be read (..)|$NOTE" "no aurora/host, skip-hosts unreadable: refuse, with the note"
rmdir "$SKH"
# Beside an overlay the core loads only with its five keys (common.OVERLAY_KEYS), made up here
mkdir -p "$WH/regatta"; touch "$WH/regatta/overlay"; for k in owner guarded orca-deny log-dir projects; do echo "$T/$k" > "$WH/regatta/$k"; done
check "$(wh '"aurora"')" "refuse|refused: no $WH/aurora/host (your overlay's bootstrap.sh --config writes it)|" "neither key beside an overlay: refuse, naming the key"
echo "a scope's pass: the scope's yard, else aurora/host"
printf '{"repos": {"y": {}, "n": {}},\n "scopes": {"yd": {"file": "y", "repos": ["y"], "yard": "%s"},\n  "far": {"file": "f", "repos": ["y"], "yard": "host-b"},\n  "ny": {"file": "n", "repos": ["n"]}}}\n' "$HU" > "$T/wh-reg.json"
export CLAUDE_REPOS_JSON="$T/wh-reg.json"
check "$(wh '"aurora", "yd"')" "run||" "a yard naming this host (in capitals): run, though no aurora/host beside an overlay (aurora/host is never read)"
echo host-a > "$AH"
check "$(wh '"aurora", "far"')" "skip|skipped: scope far runs on its yard host-b, not on $H (the registry names it)|" "a yard on another host: skip, naming it"
check "$(wh '"aurora", "ny"')" "skip|skipped: aurora does not run on $H (aurora/host names host-a; $AHINT)|" "no yard: aurora/host decides"
# the queue road (evolve-any-node S3): the registry's pass_road takes a scope off the yard rule, and only a claim starts it
printf '{"repos": {"y": {}},\n "scopes": {"yd": {"repos": ["y"], "yard": "%s", "pass_road": "queue"}, "typo": {"repos": ["y"], "pass_road": "Queue"}, "nul": {"repos": ["y"], "yard": "%s", "pass_road": null}}}\n' "$HU" "$HU" > "$CLAUDE_REPOS_JSON"
road() { py 'print(*[common.pass_road(s) for s in ("yd", "typo", "nul", "none-such")])'; }
check "$(road)" "queue None yard yard" "pass_road: queue by its word alone, yard where the line is null or absent, neither for another word"
check "$(wh '"aurora", "yd"' | cut -d'(' -f1)" "skip|skipped: scope yd is on the queue road " "a queue-road scope on its own yard: skip, saying the road"
check "$(wh '"aurora", "yd", claimed=True')" "run||" "  under a claim: run"
check "$(wh '"aurora", "typo"' | cut -d'|' -f1) $(wh '"aurora", "typo", claimed=True' | cut -d'|' -f1)" "refuse refuse" "  a word that is neither road: refused, a claim or none"
check "$(wh '"aurora", "nul"' | cut -d'|' -f1) $(wh '"aurora", "nul", claimed=True' | cut -d'|' -f1)" "run refuse" "  no line: the yard rule, and a claim handed for it is refused"
printf '{"repos": {"y": {}},\n<<<<<<< ours\n' > "$CLAUDE_REPOS_JSON"
check "$(road)" "None None None None" "  a torn registry: no road is known"
check "$(wh '"aurora", "yd"')" "closed|refused: the registry $T/wh-reg.json cannot be read, so scope yd has no known yard (fails closed)|" "a torn registry: closed (the yard unknown)"
check "$(wh '"aurora"' | cut -d'|' -f1)" "closed" "  the whole night too: a registry that does not read may have moved its role (the roles, below)"
echo "regatta weekly-host: the installers' face"
WR() { REGATTA_CONFIG="$WH" "$RG" weekly-host "$@"; }
cp "$CLAUDE_REPOS_JSON" "$T/wh-torn.json"; printf '{"repos": {}}\n' > "$CLAUDE_REPOS_JSON"
echo "$H" > "$AH"; out=$(WR aurora); check "$?:$out" "0:" "run: exit 0, nothing said"
echo host-a > "$AH"; out=$(WR sextant); check "$?:$out" "3:skipped: sextant does not run on $H (aurora/host names host-a; $SHINT)" "skip: exit 3, its line"
: > "$AH"; out=$(WR aurora); check "$?:$out" "4:refused: aurora/host is empty: it names no host to run on" "refuse: exit 4 (never 1, a crash's code)"
out=$(CLAUDE_REPOS_JSON="$T/wh-torn.json" WR aurora --scope yd); check "$?" 5 "closed: exit 5"
rm "$AH"; rm "$WH/regatta/overlay"; echo host-a > "$SKH"
out=$(WR aurora); check "$?:$out" "0:$NOTE" "a note is said before the verdict"
WR >/dev/null 2>&1; check "$?" 2 "no job: a usage error, exit 2"
WR aurora --scope >/dev/null 2>&1; check "$?" 2 "  --scope without a name: exit 2"
unset CLAUDE_REPOS_JSON
echo "the roles: the registry's line, home first (common.role_host)"
RR="$T/roles.json"; export CLAUDE_REPOS_JSON="$RR"; rm -f "$SKH"; echo host-a > "$AH"
roles() { printf '{"repos": {}, "roles": %s}\n' "$1" > "$RR"; }
rh() { REGATTA_CONFIG="$WH" py "print('|'.join(str(x) for x in common.role_host('$1')))"; }
roles '{}'; check "$(rh night)" "None|None|" "no line for the role: no verdict, the job's key decides"
check "$(wh '"aurora"' | cut -d'|' -f1)" "skip" "  so aurora/host still does"
printf '{"repos": {}}\n' > "$RR"; check "$(rh night)" "None|None|" "no roles at all: the same"
roles "{\"night\": [\"$HU\", \"host-b\"], \"desk\": [\"host-b\", \"$H\"], \"rc\": [\"host-b\"]}"
check "$(rh night)" "run|$H|" "the first of the list (in capitals): the home, run"
check "$(wh '"aurora"')" "run||" "  the line beats aurora/host, which names another host"
check "$(rh desk)" "standby|host-b|skipped: role desk runs on host-b, not on $H (a standby: its jobs stay loaded)" "a later one: standby, naming the home"
check "$(rh rc)" "skip|host-b|skipped: role rc runs on host-b, not on $H" "on no list: skip"
echo "$H" > "$AH"
check "$(wh '"backlog"')" "skip|skipped: backlog does not run on $H (the registry's role desk names host-b; this one a standby: its job stays loaded)|" "the backlog follows the desk's line, though aurora/host names this host; a standby is a skip to a job"
check "$(WR backlog >/dev/null; echo $?) $(WR sextant >/dev/null; echo $?)" "6 0" "  and exit 6 to an installer, which loads it"
roles '{"night": ["host-b"]}'; check "$(wh '"sextant"')" "skip|skipped: sextant does not run on $H (the registry's role night names host-b; $SHINT)|" "a host on no list: skip, with the unschedule hint, though aurora/host names it"
for bad in '[]' '"host-a"' '["host-a", 5]' '["a b"]' 'null'; do
  roles "{\"night\": $bad}"; check "$(rh night | cut -d'|' -f1,2)" "closed|None" "a line that is no list of host names ($bad): closed, never the key"
done
roles '["night"]'; check "$(rh desk | cut -d'|' -f1)" "closed" "roles that are no table: every role closed"
printf '{"repos": {},\n<<<<<<< ours\n' > "$RR"; check "$(rh intake)" "closed|None|refused: role intake is closed on $H: the registry $RR cannot be read" "a torn registry: closed"
echo "the roles after a boot: closed until the registry's checkout has heard from origin"
RO="$T/role-origin.git"; RC="$T/role-clone"; RS="$T/role-seed"
rg() { git -c user.name=t -c user.email=t -c init.defaultBranch=main "$@"; }
rg init -q --bare "$RO"; rg clone -q "$RO" "$RS" 2>/dev/null
seed() { printf '{"repos": {}, "roles": {"night": ["%s"]}}\n' "$1" > "$RS/repos.json"; rg -C "$RS" add repos.json; rg -C "$RS" commit -q -m "$1"; rg -C "$RS" push -q origin HEAD:main; }
seed "$H"; rg clone -q "$RO" "$RC"; ln -sf "$RC/repos.json" "$T/roles-link.json"; export CLAUDE_REPOS_JSON="$T/roles-link.json"
stale() { REGATTA_BOOTED_AT="$1" rh night | sed 's/.*closed on [^:]*: //'; }
NOW=$(date +%s); LATER=$((NOW + 1000))
rg -C "$RC" fetch -q origin; check "$(stale $((NOW - 1000)))" "run|$H|" "fetched since the boot, through the config's link: run"
check "$(stale "$LATER")" "this host has not fetched it since it booted" "no fetch since the boot: closed"
check "$(REGATTA_BOOTED_AT="$LATER" wh '"aurora"' | cut -d'|' -f1)" "closed" "  and so is the night"
touch -t 209901010000 "$RC/.git/FETCH_HEAD"; check "$(stale "$LATER")" "this host has not fetched it since it booted" "a FETCH_HEAD dated ahead vouches for no boot to come: closed"
HEARD="$(REGATTA_CONFIG="$WH" py "print(common.LOG_DIR / 'registry-heard.json')")"; cp "$HEARD" "$T/heard.kept"
printf '{"%s": 4070908800}\n' "$(git -C "$RC" rev-parse --show-toplevel)" > "$HEARD"
check "$(stale "$LATER")" "this host has not fetched it since it booted" "  nor does a kept time dated ahead"
printf '{"%s": 1%0400d}\n' "$(git -C "$RC" rev-parse --show-toplevel)" 0 > "$HEARD"
check "$(stale "$LATER")" "this host has not fetched it since it booted" "  nor one too large for a float"; cp "$T/heard.kept" "$HEARD"
REFLOG="$RC/.git/logs/refs/remotes/origin/main"; mkdir -p "${REFLOG%/*}"; [ ! -f "$REFLOG" ] || cp "$REFLOG" "$T/reflog.kept"
printf '%040d %s t <t> 4070908800 +0000\tfetch\n' 0 "$(git -C "$RC" rev-parse origin/main)" > "$REFLOG"
check "$(stale "$LATER")" "this host has not fetched it since it booted" "  nor a reflog entry dated ahead"
rm "$REFLOG"; [ ! -f "$T/reflog.kept" ] || cp "$T/reflog.kept" "$REFLOG"; cp "$T/heard.kept" "$HEARD"
sleep 1; BOOT=$(date +%s); rm -f "$RC/.git/FETCH_HEAD"; check "$(stale "$BOOT")" "this host has not fetched it since it booted" "a boot after main's last move, no fetch yet: closed"
sleep 1; rg -C "$RC" fetch -q origin; check "$(stale "$BOOT")" "run|$H|" "  a fetch that moves nothing opens it"
: > "$RC/.git/FETCH_HEAD"; check "$(stale "$BOOT")" "run|$H|" "  and it stays open for that boot once a later fetch fails or takes another branch"
check "$(stale "$LATER")" "this host has not fetched it since it booted" "  the next boot closes it again"
rg -C "$RC" remote set-url origin "$T/role-gone.git"; rg -C "$RC" fetch -q origin 2>/dev/null; sleep 1; BOOT=$(date +%s); : > "$RC/.git/FETCH_HEAD"
check "$(stale "$BOOT")" "this host has not fetched it since it booted" "a failed fetch, its FETCH_HEAD emptied: closed"
printf '%s\t\tbranch '"'claude/x'"' of %s\n' "$(git -C "$RC" rev-parse HEAD)" "$RO" > "$RC/.git/FETCH_HEAD"
check "$(stale "$BOOT")" "this host has not fetched it since it booted" "a fetch of another branch alone: closed"
rg -C "$RC" remote set-url origin "$RO"; seed host-b; rg -C "$RC" fetch -q origin
check "$(stale $((NOW - 1000)))" "origin's main has another list for it, and this checkout is still to fast-forward" "fetched, the fast-forward still to come: the old list closed"
rg -C "$RC" merge -q --ff-only origin/main; check "$(stale $((NOW - 1000)) | cut -d'|' -f1,2)" "skip|host-b" "  and fast-forwarded: the new home"
printf '{"repos": {}}\n' > "$RS/repos.json"; rg -C "$RS" commit -qam none; rg -C "$RS" push -q origin HEAD:main; rg -C "$RC" pull -q --ff-only origin main
check "$(stale "$LATER")" "None|None|" "no line here nor at origin's main: the key decides, whatever the boot"
seed host-b; rg -C "$RC" fetch -q origin; echo "$H" > "$AH"
check "$(stale "$LATER")" "origin's main has another list for it, and this checkout is still to fast-forward" "a role's first line, fetched and still to be fast-forwarded: closed"
check "$(wh '"aurora"' | cut -d'|' -f1)" "closed" "  so the old key does not run the night beside the new home"
out=$(REGATTA_CONFIG="$WH" "$RG" role --check); check "$?:$(echo "$out" | grep -c -- '--  refused: role night is closed')" "1:1" "  and role --check, unasked, names it: exit 1"
check "$("$RG" check | grep -c -- '--  registry: role night is closed here')" 1 "  as does regatta check"
rg -C "$RC" merge -q --ff-only origin/main; check "$(stale $((NOW - 1000)) | cut -d'|' -f1,2)" "skip|host-b" "  and fast-forwarded: the line decides"
check "$(stale x)" "this host's boot time does not read" "a boot time that does not read: closed"
# a daily job started at the boot (common.role_host_heard): the checkout fetched, the role asked again, for a bounded time
heard() { REGATTA_BOOTED_AT="$1" REGATTA_CONFIG="$WH" py "
import time; t = time.monotonic(); v = common.role_host_heard('night', $2, 0.2); print('|'.join(str(x) for x in v[:2]), 'slow' if time.monotonic() - t > 30 else 'soon')"; }
sleep 1; BOOT=$(date +%s); rm -f "$RC/.git/FETCH_HEAD"; sleep 1
check "$(stale "$BOOT" | cut -c1-13) $(heard "$BOOT" 60)" "this host has skip|host-b soon" "role_host_heard, closed since the boot: it fetches the checkout and the line decides"
seed "$H"; rg -C "$RC" fetch -q origin; (sleep 1; rg -C "$RC" merge -q --ff-only origin/main) &
check "$(heard "$BOOT" 60)" "run|$H soon" "  the fast-forward still to come: waited for"; wait
rg -C "$RC" remote set-url origin "$T/role-gone.git"; sleep 1; BOOT=$(date +%s); : > "$RC/.git/FETCH_HEAD"
check "$(heard "$BOOT" 1)" "closed|None soon" "  origin not answering: closed once the wait is out"
rg -C "$RC" remote set-url origin "$RO"; seed host-b; rg -C "$RC" fetch -q origin; rg -C "$RC" merge -q --ff-only origin/main
printf '{"repos": {}, "roles": {"night": []}}\n' > "$T/role-bad.json"
check "$(CLAUDE_REPOS_JSON="$T/role-bad.json" heard "$BOOT" 60)" "closed|None soon" "  a line that does not read: closed at once, no wait mends it"
rg -C "$RC" remote remove origin; check "$(stale "$LATER" | cut -d'|' -f1)" "skip" "a checkout with no origin: nothing to fetch, its own list stands"
check "$(REGATTA_CONFIG="$WH" py 'import time; b = common.booted_at(); print(b is not None and 0 < b <= time.time())')" "True" "this host's boot time reads"
export CLAUDE_REPOS_JSON="$RR"
echo "regatta role: the roles' face, and each role's jobs as this host holds them"
RL() { REGATTA_CONFIG="$WH" HOME="$T/role-user" DISPATCH_LAUNCHCTL="$T/role-lc" "$RG" role "$@"; }
mkdir -p "$T/role-user/Library/LaunchAgents"; printf '#!/bin/sh\ncase "$2" in */held.*) exit 0 ;; esac\nexit 113\n' > "$T/role-lc"; chmod +x "$T/role-lc"
job() { python3 -c 'import plistlib, sys; plistlib.dump({"Label": sys.argv[2], "ProgramArguments": sys.argv[3:]}, open(sys.argv[1], "wb"))' "$T/role-user/Library/LaunchAgents/$1.plist" "$@"; }
printf '{"repos": {}}\n' > "$RR"; out=$(RL --check); check "$?:$(echo "$out" | grep -c 'no roles')" "0:1" "no roles in the registry: said, exit 0"
roles "{\"publish\": [\"$H\", \"host-b\"], \"desk\": [\"host-b\", \"$H\"], \"rc\": [\"host-b\"], \"intake\": []}"
check "$(for r in publish desk rc intake night; do RL $r > /dev/null; printf '%s ' $?; done)" "0 6 3 5 7 " "exit 0 home, 6 standby, 3 elsewhere, 5 closed, 7 no line"
RL nope > /dev/null 2>&1; check "$?" 2 "a role no job asks for: a usage error"
out=$(RL publish --check); check "$?:$(echo "$out" | grep -c -- '--    helloworld nightly: not loaded here')" "1:1" "--check on the home with no job loaded: exit 1"
job idle.pub /opt/x/helloworld nightly; RL publish --check > /dev/null; check "$?" 1 "  a plist launchd does not hold is no job"
job held.pub /opt/x/launcher /opt/x/helloworld nightly; out=$(RL publish --check); check "$?:$(echo "$out" | grep -c 'ok    helloworld nightly: held.pub')" "0:1" "  loaded, behind a launcher, under any label: exit 0"
out=$(RL desk --check); check "$?:$(echo "$out" | grep -c '^  ..    ops sample: not loaded here')" "0:1" "  a standby with none: a note, exit 0"
check "$(echo "$out" | grep -c '^  ..    ops judge: not loaded here')" 1 "  the weekly judge's job among the desk's (issue-loop S28)"
roles "{\"desk\": [\"$H\"]}"; job held.jread /usr/bin/python3 /opt/x/ops judge --read; job held.jchk /usr/bin/python3 /opt/x/ops judge --check-read
out=$(RL desk --check); check "$?:$(echo "$out" | grep -c '^  --    ops judge: not loaded here')" "1:1" "  a Mac reader job (--read) never satisfies desk's ops judge (issue-loop S43)"
job held.judge /usr/bin/python3 /opt/x/ops judge; out=$(RL desk --check); check "$(echo "$out" | grep -c '^  ok    ops judge: held.judge')" "1" "  plain ops judge satisfies desk's ops judge"
rm -f "$T/role-user/Library/LaunchAgents/held.jread.plist" "$T/role-user/Library/LaunchAgents/held.jchk.plist" "$T/role-user/Library/LaunchAgents/held.judge.plist"
roles "{\"publish\": [\"$H\", \"host-b\"], \"desk\": [\"host-b\", \"$H\"], \"rc\": [\"host-b\"], \"intake\": []}"
RL intake --check > /dev/null; check "$?" 1 "  a line that does not read: exit 1"
roles "{\"night\": [\"$H\"]}"; mkdir -p "$WH/wharf-runs"; printf '%s:aurora\n%s:sextant\n' "$H" "$H" > "$WH/wharf-runs/clock-jobs"
RL night --check > /dev/null; check "$?" 1 "  the night's sessions declared to the clock on this host, tidy's own job missing: exit 1"
job held.tidy /usr/bin/python3 /opt/x/tidy --scheduled; RL night --check > /dev/null; check "$?" 0 "  with it loaded: held"
printf '%s:sextant\n' "$H" > "$WH/wharf-runs/clock-jobs"; job held.scope /opt/x/weekly-run aurora --scope pub
out=$(RL night --check); check "$?:$(echo "$out" | grep -c -- '--    aurora: not loaded here')" "1:1" "  a scope's pass is not the night's aurora"
rm -r "$WH/wharf-runs"
echo "regatta check: the roles' rows"
mkdir -p "$T/config/lighthouse" "$T/config/aurora"; printf 'laptop\nstudio\n' > "$T/config/lighthouse/hosts"; echo nowhere > "$T/config/aurora/host"
roles '{"night": ["studio", "laptop"]}'; out=$("$RG" check); check "$(echo "$out" | grep -c -- '-- .*\(aurora/host\|registry: role\)')" 0 "a night's line naming the fleet: the key that disagrees is no finding"
roles '{"night": ["nowhere"], "nigth": ["studio"], "rc": []}'; out=$("$RG" check); check "$?" 1 "a line's host, name or shape wrong: exit 1"
check "$(echo "$out" | grep -c -- '--  registry: role night names nowhere\|--  registry: roles names nigth\|--  registry: role rc is closed here')" 3 "  each named"
rm -r "$T/config/lighthouse" "$T/config/aurora"; unset CLAUDE_REPOS_JSON

echo "the gate's table"
G="$M/bin/gate"
check "$(gp 'print(g._path())')" "$M/settings/models.json" "no config table: the defaults beside the gate"
check "$("$G" check >/dev/null 2>&1; echo $?)" 0 "  which validate"
R2="$T/ov"; mkdir -p "$R2/settings"; cp "$M/settings/models.json" "$R2/settings/models.json"
python3 - "$R2/settings/models.json" <<'PY'
import json, sys
p = sys.argv[1]; t = json.load(open(p)); t["sites"]["x.y"] = {"kind": "generate", "provider": "claude", "when_off": "fail"}
open(p, "w").write(json.dumps(t, indent=2) + "\n")
PY
git -C "$R2" init -q -b main && git -C "$R2" add -A && git -C "$R2" -c user.name=t -c user.email=t@t commit -qm t
ln -s "$R2/settings/models.json" "$T/config/regatta/models.json"
check "$(gp 'print(g._path())')" "$T/config/regatta/models.json" "a config table wins over the defaults"
check "$(GATE_TABLE=/z gp 'print(g._path())')" "/z" "  GATE_TABLE over both"
printf '{"sites": {"only.here": {"kind": "classify", "provider": "off"}}}\n' > "$T/gtonly.json"
check "$(GATE_TABLE="$T/gtonly.json" GATE_EXAMPLE_CLASSIFY_MODEL=x gp 'try: g.resolve("only.here"); print("passed")
except Exception as e: print(type(e).__name__)')" "GateError" \
  "  GATE_TABLE alone: a variable for a site only the shipped table holds is the typo it is, never skipped (round 6)"
check "$(gp 'print(g._rel(g._path()))')" "settings/models.json" "  named as its repo names it, through the link"
out=$("$G" set x.y model=haiku 2>&1); check "$?" 1 "set through the link onto a main checkout: refused"
echo "$out" | grep -q "settings/models.json is on main"; check $? 0 "  the refusal names the real file"
git -C "$R2" checkout -q -b claude/flip
"$G" set x.y model=haiku >/dev/null 2>&1; check $? 0 "  on a branch: written"
[ -L "$T/config/regatta/models.json" ]; check $? 0 "  the link is still a link"
check "$(python3 -c "import json; print(json.load(open('$R2/settings/models.json'))['sites']['x.y']['model'])")" "haiku" "  and the real table changed"
"$G" show 2>/dev/null | grep -q "table: settings/models.json @ "; check $? 0 "  show names it with its commit, git run where it is"
mv "$T/config/regatta/models.json" "$T/models.link"; ln -s "$T/gone.json" "$T/config/regatta/models.json"
"$G" check >/dev/null 2>&1; check $? 1 "  a dangling config link: check fails, never the defaults"
rm "$T/config/regatta/models.json"; mv "$T/models.link" "$T/config/regatta/models.json"
cp -R "$M" "$T/gcopy"
out=$(REGATTA_CONFIG="$T/none" "$T/gcopy/bin/gate" set example.classify provider=off 2>&1); check "$?" 1 "  outside git, no config table: set refuses the shipped defaults"

echo "the gate: antigravity (Google's agy), vet, a module's own table (principal tier S3)"
check "$(gp 'print(g.VENDOR["antigravity"], "antigravity" in g.PROVIDERS["generate"], "antigravity" in g.PROVIDERS["review"], "antigravity" in g.PROVIDERS["classify"])')" \
  "google True True False" "antigravity: VENDOR google, a generate and a review provider, no classify adapter"
check "$(gp 'print(g.validate({"sites": {"a.b": {"kind": "classify", "provider": "antigravity"}}}, "t"))')" \
  "[\"t: sites.a.b: provider 'antigravity' is not one a classify row takes (jev, claude, codex, off)\"]" "  a classify row on it does not validate"
MT="$T/mods"; mkdir -p "$MT/thing/settings"; cp -R "$M" "$MT/regatta"
printf '{"sites": {"thing.x": {"kind": "generate", "provider": "antigravity", "model": "m1", "when_off": "skip"}}}\n' > "$MT/thing/settings/models.json"
MG="$MT/regatta/bin/gate"; NC="$T/none-cfg"; mkdir -p "$NC"
mp() { REGATTA_CONFIG="$NC" python3 -I -c "from importlib.machinery import SourceFileLoader as L; g = L('gate', '$MG').load_module()
$1"; }
echo notes > "$NC/regatta-guarded"; mkdir -p "$NC/regatta"; mv "$NC/regatta-guarded" "$NC/regatta/guarded"
check "$(mp 'try: g.vet({"site": "x.y", "provider": "antigravity"}, "notes", {"anthropic": "q"})
except g.GateError as e: print(e)')" "x.y: refused: data from notes goes to google only with the owner's say-so — approved has no 'google' quote (it has: anthropic)" \
  "vet: a guarded source needs Google's own quote for an antigravity row"
check "$(mp 'print(g.vet({"site": "x.y", "provider": "antigravity"}, "notes", {"google": " Sam, 2026-10-27: yes "}))')" "Sam, 2026-10-27: yes" "  with it: the quote, trimmed"
check "$(mp 'print(g.vet({"site": "x.y", "provider": "antigravity"}, "elsewhere"))')" "None" "  an unguarded source: no quote asked"
check "$(CLAUDE_REPOS_JSON="$T/conf.json" mp 'try: g.vet({"site": "x.y", "provider": "antigravity"}, "lab/site", {"anthropic": "q"})
except g.GateError as e: print("refused")')/$(CLAUDE_REPOS_JSON="$T/conf.json" mp 'print(g.vet({"site": "x.y", "provider": "claude"}, "lab/site"))')" \
  "refused/None" "  a confidential scope's repo: Google needs the quote, Anthropic does not"
rm -rf "$NC/regatta"
check "$(mp 'print(g.module_table("thing"), g.module_tables())')" "$MT/thing/settings/models.json {'thing': '$MT/thing/settings/models.json'}" \
  "module_table: the module's shipped table beside the core, listed"
check "$(mp 't = g.module_table("thing"); print(g.resolve("thing.x", table=t)["model"])')" "m1" "  resolve reads it with the table's rules"
mkdir -p "$NC/thing"; printf '{"sites": {"thing.x": {"kind": "generate", "provider": "antigravity", "model": "m2"}}}\n' > "$NC/thing/models.json"
check "$(mp 't = g.module_table("thing"); print(t == "'"$NC/thing/models.json"'", g.resolve("thing.x", table=t)["model"])')" "True m2" "  the config dir's <module>/models.json wins, whole"
check "$(GATE_THING_X_MODEL=m3 mp 'print(g.resolve("example.classify"), g.resolve("thing.x", table=g.module_table("thing"))["model"])')" "None m3" \
  "  an override of a module's site: the core's table leaves it, the module's applies it"
check "$(GATE_THING_Y_MODEL=m3 mp 'try: g.resolve("example.classify")
except g.GateError as e: print("raised")')" "raised" "  a typo still raises"
# gate set writes the table that holds the site: a module's row in its module's table, the one its caller reads
# (the council's third landing review, finding 10: `set council.codex …` said "no such row", and kind= made a dead
# row in the core's). The config dir's copy is set aside meanwhile: the module's shipped table is the one written
mv "$NC/thing" "$T/nc-thing"
git -C "$MT" init -q -b claude/flip && git -C "$MT" add -A && git -C "$MT" -c user.name=t -c user.email=t@t commit -qm t
tj() { python3 -c "import json,sys; c = json.load(open(sys.argv[2]))['sites']; print(json.load(open(sys.argv[1]))['sites']['thing.x'].get(sys.argv[3]), 'thing.x' in c)" \
  "$MT/thing/settings/models.json" "$MT/regatta/settings/models.json" "$1"; }
REGATTA_CONFIG="$NC" "$MG" set thing.x model=m9 > "$T/gs.out" 2>&1; check "$?/$(tj model)" "0/m9 False" \
  "gate set on a module's site: written in the module's table, no row in the core's"
grep -q "thing.x is thing's row" "$T/gs.out"; check $? 0 "  saying whose table it wrote"
REGATTA_CONFIG="$NC" "$MG" set thing.x kind=generate provider=off >/dev/null 2>&1; check "$?/$(tj provider)" "0/off False" \
  "  kind= on a module's site: the module's row, never a dead one in the core's"
git -C "$MT" checkout -q -b main
REGATTA_CONFIG="$NC" "$MG" set thing.x model=m8 > "$T/gs.out" 2>&1; check "$?/$(tj model)" "1/m9 False" "  a module's table on main: refused, live at save"
mv "$T/nc-thing" "$NC/thing"
# a marketplace install: each plugin in a cache folder of its own, so a module is never beside the core
# (the council's second landing review, finding 10); another version of the core beside it is no module
PI="$T/plugcache"; mkdir -p "$PI/regatta" "$PI/wharf/0.2.0/settings" "$PI/cfg/plugins"; cp -R "$M" "$PI/regatta/0.1.0"; cp -R "$M" "$PI/regatta/0.0.9"
printf '{"sites": {"council.x": {"kind": "generate", "provider": "codex", "model": "w1", "when_off": "skip"}}}\n' > "$PI/wharf/0.2.0/settings/models.json"
printf '{"plugins": {"regatta@regatta": [{"scope": "user", "installPath": "%s"}], "wharf@regatta": [{"scope": "user", "installPath": "%s"}]}}\n' \
  "$PI/regatta/0.1.0" "$PI/wharf/0.2.0" > "$PI/cfg/plugins/installed_plugins.json"
mkdir -p "$PI/rc"
pip() { REGATTA_CONFIG="$PI/rc" CLAUDE_CONFIG_DIR="$PI/cfg" REGATTA_HOME= python3 -I -c "from importlib.machinery import SourceFileLoader as L; g = L('gate', '$PI/regatta/0.1.0/bin/gate').load_module()
$1"; }
check "$(pip 'print(g.module_table("wharf"), sorted(g.module_tables()))')" "$PI/wharf/0.2.0/settings/models.json ['wharf']" \
  "module_table in a plugin install: wharf's table at its own install path (common's installed roots), no core version listed"
check "$(GATE_COUNCIL_X_MODEL=w2 pip 'print(g.resolve("example.classify"), g.resolve("council.x", table=g.module_table("wharf"))["model"])')" "None w2" \
  "  an override of wharf's site there: the core's table leaves it, wharf's applies it"
REGATTA_CONFIG="$NC" "$MG" check > "$T/gc.out" 2>&1; check "$?" 0 "check validates the core's table and each module's"
grep -q "gate: thing's .*thing/models.json validates, 1 sites" "$T/gc.out"; check "$?" 0 "  naming the module's"
printf '{"sites": {"thing.x": {"kind": "generate", "provider": "nope"}}}\n' > "$NC/thing/models.json"
REGATTA_CONFIG="$NC" "$MG" check > /dev/null 2>&1; check "$?" 1 "  a bad module table fails check"
REGATTA_CONFIG="$NC" "$MG" show > /dev/null 2>&1; check "$?" 1 "  and so does show, which reads every table"

echo "the gate's module rows: a site the config table lacks runs the module's own"
# A copy of the module, so its table holds synthetic sites; a config table of its own, on a branch for set.
GC="$T/gcopy/bin/gate"; C3="$T/c3"; R3="$T/cfg3"; mkdir -p "$C3/regatta" "$R3"
printf '%s\n' '{"defaults": {"claude": {"model": "mod-model", "effort": "low"}},' \
  ' "sites": {"mod.only": {"kind": "classify", "provider": "claude"}, "both.site": {"kind": "generate", "provider": "claude", "model": "mod-both"}}}' \
  > "$T/gcopy/settings/models.json"
printf '%s\n' '{"defaults": {"claude": {"model": "cfg-model"}},' \
  ' "sites": {"both.site": {"kind": "generate", "provider": "claude", "effort": "high"}, "cfg.only": {"kind": "generate", "provider": "claude"}}}' \
  > "$R3/models.json"
git -C "$R3" init -q -b main && git -C "$R3" add -A && git -C "$R3" -c user.name=t -c user.email=t@t commit -qm t
git -C "$R3" checkout -q -b claude/w
ln -s "$R3/models.json" "$C3/regatta/models.json"
gc() { REGATTA_CONFIG="$C3" python3 -I -c "from importlib.machinery import SourceFileLoader as L; g = L('gate', '$GC').load_module()
$1"; }
check "$(gc 'r = g.resolve("mod.only"); print(r["model"], r["effort"], r["table"])')" \
  "mod-model low settings/models.json (module default)" "a site only in the module's table: its row, its defaults, named"
check "$(gc 'r = g.resolve("both.site"); print(r["model"], r["effort"], "table" in r)')" "cfg-model high False" \
  "  a site in both: the config row whole, the config's defaults"
check "$(gc 'try: g.resolve("nope.site")
except g.GateError as e: print(e)')" "models.json: no row for nope.site — a call site needs its row before it runs" \
  "  a site in neither: refused, as before (the config table, named as its repo names it)"
check "$(GATE_MOD_ONLY_MODEL=haiku gc 'r = g.resolve("mod.only"); print(r["model"], r["env"]["GATE_MOD_ONLY_MODEL"])')" "haiku haiku" \
  "  an override on a module row applies, never 'names no site'"
check "$(GATE_TABLE="$R3/models.json" gc 'try: g.resolve("mod.only")
except g.GateError as e: print(e)')" "models.json: no row for mod.only — a call site needs its row before it runs" \
  "  GATE_TABLE: that file alone, no fallback"
out=$(REGATTA_CONFIG="$C3" "$GC" show 2>&1)
echo "$out" | grep -q '^mod.only .*mod-model.* (module default)$'; check $? 0 "show marks a module row"
echo "$out" | grep -q '^rows marked (module default): settings/models.json @ '; check $? 0 "  and names the table it came from"
echo "$out" | grep -q '^both.site .*(module default)'; check $? 1 "  a site in both is the config's, unmarked"
# grep, not the last line: a folder beside the copy that ships a table reads as a module of its own (module_tables)
check "$(REGATTA_CONFIG="$C3" "$GC" check 2>&1 | grep -F '(module default) validates')" "gate: settings/models.json (module default) validates, 2 sites, 1 of them the table lacks" \
  "check validates the module's table too"
cp "$T/gcopy/settings/models.json" "$T/mod.keep"; printf '{"sites": {"bad": {"kind": "x"}}}\n' > "$T/gcopy/settings/models.json"
REGATTA_CONFIG="$C3" "$GC" check >/dev/null 2>&1; check $? 1 "  a broken module table fails check, never skipped"
check "$(gc 'print(g.resolve("cfg.only")["model"])')" "cfg-model" "  and a config site still runs: the core's edit never stops the owner's rows"
check "$(gc 'try: g.resolve("mod.only")
except g.GateError as e: print("refused" if "module default" in str(e) else e)')" "refused" "  while a module site is refused, naming the module's table"
printf '%s\n' '{"sites": {"mod.only": {"kind": "classify", "provider": "claude"}, "cfg-only": {"kind": "generate", "provider": "claude"}}}' \
  > "$T/gcopy/settings/models.json"
check "$(gc 'print(g.resolve("cfg.only")["model"])')" "cfg-model" "a module site whose override variables clash with a config site's: the config site runs"
check "$(gc 'try: g.resolve("cfg-only")
except g.GateError as e: print("clash" if "shares its override variables" in str(e) else e)')" "clash" "  the clashing module site is refused, saying why"
REGATTA_CONFIG="$C3" "$GC" check >/dev/null 2>&1; check $? 1 "  and check fails on it"
cp "$T/mod.keep" "$T/gcopy/settings/models.json"
cp "$R3/models.json" "$T/gt.json"
GATE_TABLE="$T/gt.json" REGATTA_CONFIG="$C3" "$GC" set mod.only effort=medium >/dev/null 2>&1; check $? 0 "set with GATE_TABLE (a worktree's copy) on a module row: written"
check "$(python3 -c "import json; r = json.load(open('$T/gt.json'))['sites']['mod.only']; print(r['model'], r['effort'])")" "mod-model medium" \
  "  the module's row copied into that file"
out=$(REGATTA_CONFIG="$C3" "$GC" set mod.only effort=huge 2>/dev/null); check "$?" 1 "a refused set on a module row"
case "$out" in *copied*) check "copied" "" "  says nothing was copied";; *) check "" "" "  says nothing was copied";; esac
printf '%s\n' '{"defaults": {"claude": {"model": "cfg-model", "batch": 3}}, "sites": {"cfg.only": {"kind": "generate", "provider": "claude"}}}' > "$T/gx.json"
out=$(GATE_TABLE="$T/gx.json" REGATTA_CONFIG="$C3" "$GC" set mod.only model=m 2>&1); check "$?" 1 "a copy the config table's defaults would change: refused"
echo "$out" | grep -q "name batch= in this set"; check $? 0 "  naming the key to set"
REGATTA_CONFIG="$C3" "$GC" set mod.only effort=medium >/dev/null 2>&1; check $? 0 "set on a module row: written"
check "$(python3 -c "import json; r = json.load(open('$R3/models.json'))['sites']['mod.only']; print(r['kind'], r['provider'], r['model'], r['effort'])")" \
  "classify claude mod-model medium" "  into the config table: the module's row, its model kept, the key changed"
check "$(python3 -c "import json; print(sorted(json.load(open('$T/gcopy/settings/models.json'))['sites']))")" "['both.site', 'mod.only']" \
  "  the module's table untouched"
check "$(gc 'r = g.resolve("mod.only"); print(r["effort"], "table" in r)')" "medium False" "  and the site now resolves from the config table"

echo "jev's key"
J="$M/bin/jev"
jk() { python3 -I -c "from importlib.machinery import SourceFileLoader as L; j = L('jev', '$J').load_module()
try: print(j._key())
except Exception as e: print('ERR', type(e).__name__)"; }
check "$(jk | cut -c1-3)" "ERR" "no key anywhere: an error, never another file"
printf 'TYPESAFE_API_KEY=alt\n' > "$T/config/regatta/.env.fallback"
check "$(jk)" "alt" "only .env.fallback in the config dir: it is read"
printf 'TYPESAFE_API_KEY=own\n' > "$T/config/regatta/.env"
check "$(jk)" "own" "  an own .env there: it wins, .env.fallback unread"
printf 'TYPESAFE_API_KEY=env\n' > "$T/k.env"
check "$(JEV_ENV_FILE=$T/k.env jk)" "env" "  JEV_ENV_FILE first"
# Local non-Drive key copy (regatta/jev.env): .env first where it reads without Drive, jev.env first
# where .env is a Drive link outside claude-host; while jev.env is absent a Drive-backed .env is tried as on main.
printf 'TYPESAFE_API_KEY=old\n' > "$T/config/regatta/jev.env"; chmod 600 "$T/config/regatta/jev.env"
printf 'TYPESAFE_API_KEY=newer\n' > "$T/config/regatta/.env"
check "$(jk)" "newer" "  a plain .env (no Drive in the way) is read before jev.env: a rotated key reaches every caller"
check "$(CLAUDE_UNATTENDED=dispatch REGATTA_CLAUDE_HOST=0 jk)" "newer" "    even unattended outside claude-host"
rm -f "$T/config/regatta/jev.env"
mkdir -p "$T/drive/vault"
printf 'TYPESAFE_API_KEY=drv\n' > "$T/drive/vault/coding.env"
ln -sf "$T/drive/vault/coding.env" "$T/config/regatta/.env"
check "$(REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=0 jk)" "drv" \
  "  interactive terminal reads Drive-backed .env while jev.env is absent"
check "$(CLAUDE_UNATTENDED=dispatch REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=0 jk)" "drv" \
  "  unattended run also tries Drive-backed .env while jev.env is absent"
printf 'TYPESAFE_API_KEY=loc\n' > "$T/config/regatta/jev.env"; chmod 600 "$T/config/regatta/jev.env"
check "$(CLAUDE_UNATTENDED=dispatch REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=0 jk)" "loc" \
  "  local jev.env serves unattended/launchd jobs without opening Drive"
check "$(REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=0 jk)" "loc" \
  "  a terminal outside claude-host with jev.env reads it before the Drive link"
check "$(REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=1 jk)" "drv" \
  "  under claude-host the vault's .env comes first, so a rotation reaches it"
check "$(CLAUDE_UNATTENDED=dispatch REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=1 jk)" "drv" \
  "  an unattended caller under claude-host also reads the vault first"
: > "$T/config/regatta/jev.env"
check "$(CLAUDE_UNATTENDED=dispatch REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=0 jk)" "ERR JevError" \
  "  unattended skip applies once jev.env exists (empty copy never falls through to Drive)"
check "$(REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=0 jk)" "drv" \
  "  an attended terminal still falls back to Drive-backed .env when jev.env is empty"
printf 'TYPESAFE_API_KEY=loc\n' > "$T/config/regatta/jev.env"; chmod 600 "$T/config/regatta/jev.env"
cat > "$T/j401.py" <<'PY'
import importlib.util, io, sys, urllib.error, urllib.request
from importlib.machinery import SourceFileLoader as L
spec = importlib.util.spec_from_loader("jev", L("jev", sys.argv[1]))
j = importlib.util.module_from_spec(spec); spec.loader.exec_module(j)
code, mode = int(sys.argv[2]), sys.argv[3]
def refuse(req, timeout=None):
    raise urllib.error.HTTPError(req.full_url, code, "Err", {}, io.BytesIO(b'{"detail": "invalid api key"}'))
urllib.request.urlopen = refuse
try:
    if mode == "models": j.models()
    else: j.ask("s", {"q": {"type": "noul", "instructions": "x"}}, source="open", caller="test")
except j.JevError as e:
    print(e.status, "jev.env" in str(e), "jev key --sync" in str(e))
PY
j401() { JEV_LOG="$T/j401.jsonl" python3 -I "$T/j401.py" "$J" "$1" "$2"; }
out=$(REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=0 j401 401 models)
check "$out" "401 True True" "  models() 401 on the copy names jev.env and jev key --sync"
out=$(REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=0 j401 401 ask)
check "$out" "401 True True" "  ask() 401 on the copy names jev.env and jev key --sync too"
out=$(REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=0 j401 403 models)
check "$out" "403 True True" "  403 on jev.env names jev.env and jev key --sync as well"
out=$(REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=0 j401 422 models)
check "$out" "422 False False" "  non-auth 4xx on jev.env adds no stale-copy note"
out=$(REGATTA_DRIVE_ROOTS="$T/drive" REGATTA_CLAUDE_HOST=1 j401 401 models)
check "$out" "401 False False" "  a 401 on the vault's .env key says nothing of jev.env"
rm -f "$T/config/regatta/jev.env" "$T/config/regatta/.env"
ln -s "$T/k.env" "$T/config/regatta/jev.env"
check "$(jk)" "ERR JevError" "  symlinked jev.env is refused and never falls back to .env.fallback"
rm -f "$T/config/regatta/jev.env" "$T/j401.py" "$T/j401.jsonl"
: > "$T/config/regatta/jev.env"
check "$(jk)" "ERR JevError" "  an empty copy without .env never reads the existing .env.fallback"
rm -f "$T/config/regatta/jev.env"
printf 'TYPESAFE_API_KEY=own\n' > "$T/config/regatta/.env"
check "$(python3 -I "$M/tests/jev_key.py" 2>&1)" "ok" "  key check/sync: digests, modes, refusal, atomic writes and no value in logs"

echo "the shim (P5: one shape for every Python file)"
mkdir -p "$T/old/hooks" "$T/old/bin"
"$RG" shim modules/regatta/hooks/common.py > "$T/old/hooks/common.py"; check $? 0 "regatta shim writes a source shim"
"$RG" shim modules/regatta/bin/cost > "$T/old/bin/cost"; chmod +x "$T/old/bin/cost"
cat > "$T/t.py" <<'PY'
import importlib.util, os, sys
from importlib.machinery import SourceFileLoader
case, shim = sys.argv[1], sys.argv[2]
if case == "imp":
    sys.path.insert(0, os.path.dirname(shim)); import common as m
elif case == "lm":
    m = SourceFileLoader("common", shim).load_module()
else:
    spec = importlib.util.spec_from_loader("common", SourceFileLoader("common", shim))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.config_line = lambda name: "patched"   # a caller's monkeypatch (test_repos.sh patches common.api so)
print(m.__file__, m.overlay_root(), sys.modules.get("common") is m)
PY
core="$M/hooks/common.py"
for c in imp lm em; do
  out=$(python3 -I "$T/t.py" "$c" "$T/old/hooks/common.py" 2>&1)
  case $c in em) want="$core patched False" ;; *) want="$core patched True" ;; esac
  check "$out" "$want" "  $c: the core's __file__, a patch reaches the module's own functions"
done
out=$(env -i HOME="$HOME" PATH=/usr/bin:/bin REGATTA_CONFIG="$T/config" /usr/bin/python3 -I -c "import sys; sys.path.insert(0, '$T/old/hooks'); import common; print(common.__file__, common.tool('regatta'))")
check "$out" "$core $M/bin/regatta" "  env -i: found through the home file; tool() from that root"
out=$(env -i HOME="$HOME" PATH=/usr/bin:/bin REGATTA_CONFIG="$T/config" "$T/old/bin/cost" 1.00)
echo "$out" | grep -q '^\$1.00'; check $? 0 "  a script through its shim runs the module's __main__"
out=$(REGATTA_HOME=/nowhere python3 -I -c "import sys; sys.path.insert(0, '$T/old/hooks'); import common" 2>&1 | tail -1)
check "$out" "ImportError: regatta: core missing at /nowhere/modules/regatta/hooks/common.py" "  a home with no core: one ImportError line"
out=$(REGATTA_CONFIG="$T/empty" python3 -I -c "import sys; sys.path.insert(0, '$T/old/hooks'); import common" 2>&1 | tail -1)
case "$out" in "ImportError: regatta: core not found: no REGATTA_HOME and no $T/empty/home"*) r=0 ;; *) r=1 ;; esac
check "$r" 0 "  no home file: one ImportError line naming it"
mkdir -p "$T/eh"; : > "$T/eh/home"
out=$(REGATTA_CONFIG="$T/eh" python3 -I -c "import sys; sys.path.insert(0, '$T/old/hooks'); import common" 2>&1 | tail -1)
check "$out" "ImportError: regatta: core not found: $T/eh/home is empty" "  an empty home file: one ImportError line saying so"
printf 'Kapitän\n' > "$T/config/regatta/owner"   # its own owner, a non-ASCII one, put back empty after
out=$(LC_ALL=en_US.ISO8859-1 LANG=en_US.ISO8859-1 "$PYBIN" -I -c "import sys; sys.path.insert(0, '$T/old/hooks'); import common; print(ascii(common.DECLARED_LINE))" 2>&1)
check "$out" "'KAPIT\\xc4N, THIS SESSION IS DONE \\u2014 IT LAUNCHES BY ITSELF.'" "  a non-UTF-8 locale: the core and its config decode as an import would"
# The same under an ASCII locale with Python's UTF-8 mode off (-X utf8=0, which -I leaves in force): a Linux
# image has no en_US.ISO8859-1 (no locale-gen), and an absent locale falls back to C, where Python
# enters UTF-8 mode, so the case above then proves nothing about decoding; here open() with no encoding
# would raise on the owner's "ä", on any OS.
out=$(LC_ALL=C LANG=C "$PYBIN" -I -X utf8=0 -c "import sys; sys.path.insert(0, '$T/old/hooks'); import common; print(ascii(common.DECLARED_LINE))" 2>&1)
check "$out" "'KAPIT\\xc4N, THIS SESSION IS DONE \\u2014 IT LAUNCHES BY ITSELF.'" "  an ASCII locale, UTF-8 mode off: the same line, decoded as UTF-8 by the core"
: > "$T/config/regatta/owner"
mkdir -p "$T/root/.claude-plugin" "$T/root/modules"; : > "$T/root/.claude-plugin/marketplace.json"; cp -R "$M" "$T/root/modules/regatta"
printf '#!/usr/bin/env bash\necho "bash $*"\n' > "$T/root/modules/regatta/bin/.probe-sh"; chmod +x "$T/root/modules/regatta/bin/.probe-sh"
"$T/root/modules/regatta/bin/regatta" shim modules/regatta/bin/.probe-sh > "$T/old/bin/probe"; chmod +x "$T/old/bin/probe"
head -2 "$T/old/bin/probe" | grep -q "Exec shim"; check $? 0 "a bash file gets an exec shim"
check "$(REGATTA_HOME="$T/root" "$T/old/bin/probe" a b)" "bash a b" "  which runs it, args passed"
# A deny hook's shim (C4): with no core it refuses a PreToolUse call, exit 0, rather than dying
# with exit 1 — which Claude Code reads as no objection. With a core it is the plain shim.
printf 'import sys\nprint("module", __file__)\n' > "$T/root/modules/regatta/hooks/probe_deny.py"
"$T/root/modules/regatta/bin/regatta" shim --deny modules/regatta/hooks/probe_deny.py > "$T/old/hooks/probe_deny.py"; check $? 0 "regatta shim --deny writes a deny hook's shim"
grep -q 'Made by `regatta shim --deny modules/regatta/hooks/probe_deny.py`' "$T/old/hooks/probe_deny.py"; check $? 0 "  saying how it was made"
check "$(echo '{}' | REGATTA_HOME="$T/root" python3 "$T/old/hooks/probe_deny.py")" "module $T/root/modules/regatta/hooks/probe_deny.py" "  with a core: the module runs, its own __file__"
out=$(echo '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"git commit -m x"}}' \
  | env -u REGATTA_HOME REGATTA_CONFIG="$T/empty" python3 "$T/old/hooks/probe_deny.py" 2>"$T/deny.err"; echo "rc=$?")
check "$(echo "$out" | head -1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["hookSpecificOutput"]["permissionDecision"])')" "deny" "  no core, PreToolUse: denied"
check "$(echo "$out" | tail -1) $(grep -c 'a deny hook: refusing' "$T/deny.err")" "rc=0 1" "  exit 0, one line on stderr"
check "$(echo '{"hook_event_name":"Stop"}' | env -u REGATTA_HOME REGATTA_CONFIG="$T/empty" python3 "$T/old/hooks/probe_deny.py" 2>/dev/null; echo "rc=$?")" "rc=0" "  no core, any other event: nothing, exit 0"
pull() { jq -nc --arg c "$1" '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$c}}' \
  | env -u REGATTA_HOME REGATTA_CONFIG="$T/empty" python3 "$T/old/hooks/probe_deny.py" 2>/dev/null; }
check "$(pull "git -C $T/root pull --ff-only"; echo "rc=$?")" "rc=0" "  no core: a plain pull --ff-only of a checkout passes, the repair"
check "$(pull 'git -C /x pull --ff-only; rm -rf /x' | grep -c '"deny"')" "1" "  …but not one with a shell operator after it"
check "$(pull 'git -C /x fetch --upload-pack /tmp/e.sh /x' | grep -c '"deny"')" "1" "  …nor one carrying an option that runs a program (B9 review)"
check "$(pull 'git -C /x fetch -u /tmp/e.sh /x' | grep -c '"deny"')" "1" "  …in its short form either"
check "$(pull "git -C $T/root fetch --all --prune"; echo "rc=$?")" "rc=0" "  a fetch --all --prune passes, a usual repair"
prompt() { echo '{"hook_event_name":"UserPromptSubmit"}' | env -u REGATTA_HOME REGATTA_CONFIG="$T/empty" "$@" 2>/dev/null; echo "rc=$?"; }
check "$(prompt env CLAUDE_CONFIG_DIR=/x python3 "$T/old/hooks/probe_deny.py")" "rc=0" "  --deny, no core, a prompt in a secondary login dir: passes (checkpoint's B5 choice)"
# A prompt guard's shim (`--deny-prompt`, B9 review): DENY_TAIL, and a prompt in a secondary
# login dir is blocked with no core, as account_guard blocks when bin/account cannot run.
"$T/root/modules/regatta/bin/regatta" shim --deny-prompt modules/regatta/hooks/probe_deny.py > "$T/old/hooks/probe_prompt.py"; check $? 0 "regatta shim --deny-prompt writes a prompt guard's shim"
check "$(echo '{}' | REGATTA_HOME="$T/root" python3 "$T/old/hooks/probe_prompt.py")" "module $T/root/modules/regatta/hooks/probe_deny.py" "  with a core: the module runs"
out=$(prompt env CLAUDE_CONFIG_DIR=/x python3 "$T/old/hooks/probe_prompt.py")
check "$(echo "$out" | head -1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["decision"])') $(echo "$out" | tail -1)" "block rc=0" "  no core, a prompt in a secondary login dir: blocked, exit 0"
check "$(prompt env -u CLAUDE_CONFIG_DIR python3 "$T/old/hooks/probe_prompt.py")" "rc=0" "  no core, a prompt in the default login: passes, the repair stays reachable"
check "$(echo '{"hook_event_name":"Stop"}' | env -u REGATTA_HOME REGATTA_CONFIG="$T/empty" CLAUDE_CONFIG_DIR=/x python3 "$T/old/hooks/probe_prompt.py" 2>/dev/null; echo "rc=$?")" "rc=0" "  no core, any other event: nothing, exit 0"
check "$(echo '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"git commit -m x"}}' | env -u REGATTA_HOME REGATTA_CONFIG="$T/empty" python3 "$T/old/hooks/probe_prompt.py" 2>/dev/null | grep -c '"deny"')" "1" "  no core, PreToolUse: denied, as --deny"
# A broken module, not a missing one (B5 review): a conflicted pull's SyntaxError still denies.
cp "$T/root/modules/regatta/hooks/probe_deny.py" "$T/probe_deny.ok"; printf '<<<<<<< ours\n' >> "$T/root/modules/regatta/hooks/probe_deny.py"
out=$(echo '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"git commit -m x"}}' \
  | REGATTA_HOME="$T/root" python3 "$T/old/hooks/probe_deny.py" 2>/dev/null; echo "rc=$?")
check "$(echo "$out" | head -1 | grep -c '"deny"') $(echo "$out" | tail -1)" "1 rc=0" "  a module with conflict markers: denied, exit 0 — never exit 1"
cp "$T/probe_deny.ok" "$T/root/modules/regatta/hooks/probe_deny.py"
out=$(env -u REGATTA_HOME REGATTA_CONFIG="$T/empty" python3 -I -c "import sys; sys.path.insert(0, '$T/old/hooks'); import probe_deny" 2>&1 | tail -1 | cut -c1-12)
check "$out" "ImportError:" "  imported with no core: the ImportError reaches the importer"
check "$("$T/root/modules/regatta/bin/regatta" shim --deny modules/regatta/bin/.probe-sh 2>&1 >/dev/null; echo "rc=$?")" "regatta shim --deny: modules/regatta/bin/.probe-sh is no Python hook
rc=2" "  a bash file: refused"
# Any other hook's shim: with no core, one line and exit 0 (exit 1 printed a traceback at every
# session start); with a core, the module.
"$T/root/modules/regatta/bin/regatta" shim --hook modules/regatta/hooks/probe_deny.py > "$T/old/hooks/probe_hook.py"; check $? 0 "regatta shim --hook writes a hook's shim"
check "$(echo '{}' | REGATTA_HOME="$T/root" python3 "$T/old/hooks/probe_hook.py")" "module $T/root/modules/regatta/hooks/probe_deny.py" "  with a core: the module runs"
out=$(echo '{"hook_event_name":"PreToolUse"}' | env -u REGATTA_HOME REGATTA_CONFIG="$T/empty" python3 "$T/old/hooks/probe_hook.py" 2>"$T/hook.err"; echo "rc=$?")
check "$out $(wc -l < "$T/hook.err" | tr -d ' ')" "rc=0 1" "  no core: no output, exit 0, one line on stderr — never a deny"
out=$(env -u REGATTA_HOME REGATTA_CONFIG="$T/empty" python3 -I -c "import sys; sys.path.insert(0, '$T/old/hooks'); import probe_hook" 2>&1 | tail -1 | cut -c1-12)
check "$out" "ImportError:" "  imported with no core: the ImportError reaches the importer"

mkdir -p "$HOME/.config/regatta"; echo "$ROOT" > "$HOME/.config/regatta/home"
out=$(env -i HOME="$HOME" PATH=/usr/bin:/bin /usr/bin/python3 -I -c "import sys; sys.path.insert(0, '$T/old/hooks'); import common; print(common.__file__)")
check "$out" "$core" "  env -i, no REGATTA_CONFIG: the default ~/.config/regatta/home"

echo "cost ratio lists every provider (a subscription bag measured by hand carries its date)"
printf '%s\n' '{"providers": {"anthropic": {"ratio": 0.02, "week_ending": "2026-10-25", "plan": "Max 20x", "plan_usd_week": 46, "list_usd_week": 2300},' \
  '"codex": {"ratio": 0.084, "measured": "2026-10-29", "plan": "Codex Pro", "plan_usd_week": 23, "list_usd_week": 275}}}' > "$T/ratio.json"
out=$(COST_RATIO="$T/ratio.json" "$M/bin/cost" ratio | sed -n 2p)
check "$out" 'codex: list × 0.084, measured 2026-10-29 (Codex Pro $23.00 a week over a $275 bag at list)' "  a second provider: its own line, with its date"
out=$(COST_RATIO="$T/ratio.json" "$M/bin/cost" 10 --provider codex)
check "$out" '$10 ($0.84 effective)' "  cost --provider codex prices at codex's ratio"
out=$(COST_RATIO="$T/ratio.json" "$M/bin/cost" 10 --provider codex 2>&1 >/dev/null)
check "$out" "cost: codex's ratio was measured by hand on 2026-10-29 — \`cost ratio\` lists it" "  …and names its measured date on stderr"
out=$(COST_RATIO="$T/ratio.json" "$M/bin/cost" ratio --json | python3 -c 'import json,sys; print(sorted(json.load(sys.stdin)["others"]))')
check "$out" "['codex']" "  --json carries the others beside Anthropic's entry"
printf '%s\n' '{"providers": {"anthropic": {"ratio": 0.02, "week_ending": "2026-10-25", "plan": "Max 20x", "plan_usd_week": 46, "list_usd_week": 2300}}}' > "$T/ratio1.json"
out=$(COST_RATIO="$T/ratio1.json" "$M/bin/cost" ratio)
check "$out" 'Anthropic list × 0.0200, week ending 2026-10-25 (Max 20x $46.00 a week over $2,300 of list spend); other providers: pay-per-use, × 1' "  Anthropic alone: the one line as before (the overlay's cost test reads it)"
printf '%s\n' '{"providers": {"anthropic": {"ratio": 0.0388, "week_ending": "2026-11-08", "plan": "Ultra", "plan_usd_week": 46, "list_usd_week": 1186.66,' \
  '"weeks": [{"monday": "2026-11-02", "list_usd": 1186.66}]}}}' > "$T/ratio3.json"
out=$(COST_RATIO="$T/ratio3.json" "$M/bin/cost" ratio)
check "$out" 'Anthropic list × 0.0388, week ending 2026-11-08 (Ultra $46.00 a week over $1,187 of list spend, 1 week from 2026-11-02); other providers: pay-per-use, × 1' "  an entry listing its weeks: the plan and how many weeks the ratio rests on (Ultra from 2026-11-02)"
printf '%s\n' '{"providers": {"anthropic": {"ratio": 0.0388, "week_ending": "2026-11-08", "plan": "Ultra", "plan_usd_week": 46, "list_usd_week": 1186.66, "weeks": 4}}}' > "$T/ratio4.json"
out=$(COST_RATIO="$T/ratio4.json" "$M/bin/cost" ratio 2>&1; echo "rc=$?")
check "$out" 'Anthropic list × 0.0388, week ending 2026-11-08 (Ultra $46.00 a week over $1,187 of list spend); other providers: pay-per-use, × 1
rc=0' "  a hand-written weeks that is no list reads as none, never a traceback"
printf '%s\n' '{"providers": {"anthropic": {"ratio": 0.02, "week_ending": "2026-10-25", "plan": "Max 20x", "plan_usd_week": 46, "list_usd_week": 2300},' \
  '"codex": {"ratio": 0.084, "plan_usd_week": "23x", "list_usd_week": null}, "Gemini": {"ratio": 0.05}}}' > "$T/ratio2.json"
out=$(COST_RATIO="$T/ratio2.json" "$M/bin/cost" ratio 2>&1; echo "rc=$?")
check "$(printf '%s\n' "$out" | grep -c '^codex: list × 0.084, measured ? (? \$? a week over a \$? bag at list)$')" "1" "  a hand-written field that is no number reads \$?, never a traceback"
check "$(printf '%s\n' "$out" | grep -c '^Gemini: no usable ratio')" "1" "  a key --provider would not apply is listed as unusable, not with its ratio"
check "$(printf '%s\n' "$out" | tail -1)" "rc=0" "  …and exits 0"

echo "cost tokens prices Google models separately (no family's key stands in for another) and by the day spent"
mkdir -p "$T/gprice/wharf-runs"
printf 'in=5 out=10\n' > "$T/gprice/wharf-runs/argon-price"
printf '{"providers": {}}\n' > "$T/gprice/ratio.json"
gcost() { REGATTA_CONFIG="$T/gprice" COST_RATIO="$T/gprice/ratio.json" "$M/bin/cost" tokens "$@" 2>&1; }
out=$(gcost --input 1000000 --output 0 --at 2026-12-01)
check "$out" '$3.00 ($3.00 effective)' "  with argon-price alone, default Neon (Antigravity's own) reads its own row, never Argon's key"
out=$(gcost --model gemini-4-argon-high --input 1000000 --output 0)
check "$out" '$5.00 ($5.00 effective)' "  --model gemini-4-argon-high reads wharf-runs/argon-price"
out=$(gcost --model gemini-4-argon-high --input 1000000 --output 0 --at 2026-12-01)
check "$out" '$5.00 ($5.00 effective)' "  …a host key has no date: it wins whole after the step too"
out=$(gcost --model gemini-3.8-flash --input 1000000 --output 0)
check "$out" "tokens only" "  a Google model no Gemini 4 family names (3.8 Flash: no live site) has no price"
out=$(gcost --model gemini-4-carbon-high --input 1000000 --output 1000000 --cache 1000000 --at 2026-11-30)
check "$out" '$12 ($12 effective)' "  Carbon on 2026-11-30, the last day before the step: \$2 in, \$10 out, \$0.10 cache"
out=$(gcost --model gemini-4-carbon-high --input 1000000 --output 1000000 --cache 1000000 --at 2026-12-01)
check "$out" '$24 ($24 effective)' "  Carbon from 2026-12-01: \$4 in, \$20 out, \$0.20 cache (Google's step)"
out=$(gcost --model gemini-4-carbon-high --input 1000000 --output 0 --at 2026-11-01)
check "$out" "tokens only" "  a day before a family's first row (Carbon's 2026-11-10) prices nothing, never a guess"
out=$(gcost --model gemini-4-neon-xhigh --input 1000000 --output 1000000 --cache 1000000 --at 2026-12-01)
check "$out" '$18 ($18 effective)' "  Neon, any level: \$3 in, \$15 out, \$0.15 cache, no step"
out=$(gcost --model gemini-4-hydrogen-high --input 1000000 --output 1000000 --cache 2000000 --at 2026-12-01)
check "$out" '$9.15 ($9.15 effective)' "  Hydrogen: \$1.50 in, \$7.50 out, \$0.075 cache, no step"
out=$(gcost --model gemini-4-hydrogen-high --input 1 --output 0 --at 2026-13-01; echo "rc=$?")
check "$(printf '%s\n' "$out" | tail -1)" "rc=2" "  an --at that is no day is refused, never priced at today's row"
printf 'in=3 out=15\n' > "$T/gprice/wharf-runs/carbon-price"
out=$(gcost --model gemini-4-carbon-high --input 1000000 --output 0)
check "$out" '$3.00 ($3.00 effective)' "  with wharf-runs/carbon-price set, Carbon reads its own rate over the row"
printf 'in=7 out=15\n' > "$T/gprice/wharf-runs/neon-price"
out=$(gcost --input 1000000 --output 0)
check "$out" '$7.00 ($7.00 effective)' "  with wharf-runs/neon-price set, Neon reads its own rate; Hydrogen still its row"
out=$(gcost --model gemini-4-hydrogen-high --input 1000000 --output 0)
check "$out" '$1.50 ($1.50 effective)' "  …and Hydrogen, with no key of its own, reads its row"

echo "cost lint (effective applies to Claude prices, not real money)"
lintcase() {  # $1 line, $2 expected exit, $3 label
  printf '%s\n' "$1" > "$T/case.md"; "$M/bin/cost" lint "$T/case.md" > "$T/case.out"; check "$?" "$2" "$3"
}
lintcase 'The run was $0.' 0 'a $0 amount needs no effective figure'
lintcase 'The run was $0.05.' 1 'a small non-zero amount still does'
lintcase 'A step costs $10 ($0.19 effective).' 0 'a model cost with its effective figure passes'
lintcase 'The plan is $44 a month (list-only).' 0 'real money written plain passes'
lintcase 'The plan is $44 ($0.84 effective) a month.' 1 'an effective figure on a monthly bill warns'
grep -q 'effective figure on real money' "$T/case.out"; check $? 0 "  and says so"
lintcase 'The domain is $12 ($0.23 effective).' 1 'an effective figure after a domain warns'
lintcase 'No rent; a step is $10 ($0.19 effective) and the plan $44 a month (list-only).' 0 'a plain bill beside a Claude figure passes'
lintcase 'Run `echo $1 ($0.2 effective) a month` here.' 0 'real money inside inline code is not read'

echo "secrets"
SC="$M/bin/secrets"; mkdir -p "$T/vault" "$T/sp/r"; ln -s "$T/vault" "$T/vlink"
printf 'A=\n' > "$T/sp/r/.env.example"; printf 'A=1\n' > "$T/vault/r.env"
out=$(SECRETS_DIR="$T/nofolder" SECRETS_PROJECTS="$T/sp" SECRETS_REPOS=/dev/null "$SC" check r 2>&1); check "$?" 1 "no shared folder, no .env: exit 1"
SECRETS_DIR="$T/vlink" SECRETS_PROJECTS="$T/sp" SECRETS_REPOS=/dev/null SECRETS_HOST=h "$SC" check r --fix >/dev/null 2>&1
check "$(readlink "$T/sp/r/.env")" "$(cd "$T/vault" && pwd -P)/r.env" "  --fix links .env to the shared file itself, not through the folder link"
mkdir -p "$T/sp/q"; printf 'A=\n# per-host\nB=\n' > "$T/sp/q/.env.example"; printf 'A=1\n' > "$T/vault/q.env"
SECRETS_DIR="$T/vlink" SECRETS_PROJECTS="$T/sp" SECRETS_REPOS=/dev/null SECRETS_HOST=h "$SC" check q --fix >/dev/null 2>&1
grep -qx 'B=' "$T/vault/q.h.env" 2>/dev/null; check $? 0 "  the run that links it counts the file as in the folder: this host's file made"
out=$(SECRETS_DIR="$T/nofolder" SECRETS_PROJECTS="$T/sp" SECRETS_REPOS=/dev/null SECRETS_HOST=h "$SC" check q 2>&1); check "$?" 0 "the folder's link missing, a linked repo: read through its link, exit 0"
echo "$out" | grep -qx "ok q: 2 keys"; check $? 0 "  ok, the host file beside it read"
echo "$out" | grep -q "^-- $T/nofolder is missing"; check $? 0 "  the missing link said, as a note"
echo "$out" | grep -q "^-- q: read through its link, in "; check $? 0 "  and where the link reads from"
printf 'A=\nC=\n# per-host\nB=\n' > "$T/sp/q/.env.example"; touch -t 202001010000 "$T/vault/q.env"; cp "$T/vault/q.env" "$T/q.before"
SECRETS_DIR="$T/nofolder" SECRETS_PROJECTS="$T/sp" SECRETS_REPOS=/dev/null SECRETS_HOST=h "$SC" check q --fix >/dev/null 2>&1; check "$?" 1 "  --fix with a key missing: the finding, exit 1"
cmp -s "$T/vault/q.env" "$T/q.before"; check $? 0 "  and nothing written until the link is back"
SECRETS_DIR="$T/vlink" SECRETS_PROJECTS="$T/sp" SECRETS_REPOS=/dev/null SECRETS_HOST=h "$SC" check q --fix >/dev/null 2>&1
grep -qx 'C=' "$T/vault/q.env"; check $? 0 "  with it back, --fix appends"
# check names no line of a vault file but a key of the example's (secrets-paste-split S5): a value over several lines
# reads as names, and each is part of a secret.
mkdir -p "$T/sp/w"; printf 'A=\n# per-host\nB=\nD=\n' > "$T/sp/w/.env.example"; ln -s "$T/vault/w.env" "$T/sp/w/.env"
wcheck() { SECRETS_DIR="$T/vlink" SECRETS_PROJECTS="$T/sp" SECRETS_REPOS=/dev/null SECRETS_HOST=h "$SC" check w 2>&1; }
printf 'A=1\nW="QUJDREVG\nqz7Qo="\nJ=\047{\n  "qz7a": "b=c",\n  "qz7d": "e=f"\n}\047\n' > "$T/vault/w.env"; out=$(wcheck)
check "$?" 0 "a vault file with a wrapped value and a JSON one: exit 0"
echo "$out" | grep -qx -- "-- w: 5 names not in .env.example"; check $? 0 "  the names the example lacks are a count"
echo "$out" | grep -E 'qz7|QUJD|b=c' >/dev/null; check $? 1 "  and none of their text is printed"
echo "$out" | grep -qx -- "-- w.h.env: not on this host — B, D"; check $? 0 "  the per-host keys with no line: not on this host"
printf 'A=1\n' > "$T/vault/w.env"; printf 'B=\nX=1\n' > "$T/vault/w.h.env"; out=$(wcheck)
echo "$out" | grep -qx -- "-- w.h.env: empty on this host — B"; check $? 0 "  one there and empty: empty on this host"
echo "$out" | grep -qx -- "-- w.h.env: not on this host — D"; check $? 0 "  beside one with no line"
echo "$out" | grep -qx -- "-- w: 1 name not in .env.example"; check $? 0 "  one name of the host file's: counted"
printf 'A=1\nqz7=\377\n' > "$T/vault/w.env"; out=$(wcheck)
check "$? $out" "1 !! w.env: not UTF-8 text, so not read — look at it by hand" "a vault file that is not UTF-8: its fixed words, exit 1"
printf '# caf\351\nA=\n' > "$T/sp/w/.env.example"; out=$(wcheck)
check "$? $out" "1 !! w/.env.example: not UTF-8 text, so not read" "  an example that is not: the same, no traceback"
printf '# caf\303\251\nA=\n' > "$T/sp/w/.env.example"
out=$(LC_ALL=C PYTHONCOERCECLOCALE=0 python3 -X utf8=0 -c 'import importlib.machinery, importlib.util, pathlib, sys
load = importlib.machinery.SourceFileLoader("sc", sys.argv[1])
sc = importlib.util.module_from_spec(importlib.util.spec_from_loader("sc", load)); load.exec_module(sc)
print(ascii(sc.parse_example(pathlib.Path(sys.argv[2]))[0][1]))' "$SC" "$T/sp/w/.env.example")
check "$out" "['# caf\\xe9']" "  its comments are read as UTF-8 whatever the locale, as they are written to the vault file"

echo "the plugin"
if command -v claude >/dev/null; then
  claude plugin validate --strict "$ROOT" >/dev/null 2>&1; check $? 0 "claude plugin validate --strict (the marketplace)"
  claude plugin validate --strict "$M" >/dev/null 2>&1; check $? 0 "  and this module"
else
  echo "  skip claude plugin validate: no claude on PATH"
fi

# Each catalogue entry names its module's folder outright: `plugin validate` passes a bare source
# under metadata.pluginRoot, but `plugin install` (2.1.303) ignores pluginRoot, so a stranger's
# install failed on it (2026-10-19).
bad=$(python3 -I - "$ROOT" <<'PY'
import json, os, sys
root = sys.argv[1]
d = json.load(open(os.path.join(root, ".claude-plugin", "marketplace.json")))
bad = [p["name"] for p in d["plugins"]
       if not (isinstance(p.get("source"), str) and p["source"].startswith("./modules/")
               and os.path.isfile(os.path.join(root, p["source"], ".claude-plugin", "plugin.json")))]
print(" ".join(bad) or "none")
PY
)
check "$bad" none "every marketplace source is ./modules/<name> and holds a plugin.json"

# A newer Python turns an invalid escape into a SyntaxWarning on stderr, which every case that
# reads a tool's output then fails on (CI's ubuntu, 2026-10-18: `\~` in EXEC_SHIM). The Macs' 3.9
# stays quiet, so the compile runs with warnings as errors here.
# Bytes, so compile() decodes as import does (PEP 263), whatever the locale; one interpreter for all.
bad=$(python3 -I -W error - "$ROOT" <<'PY'
import os, sys
root, bad = sys.argv[1], []
files = sorted(os.path.join(d, n) for d, _, ns in os.walk(os.path.join(root, "modules")) for n in ns)
for f in files:
    if not os.path.isfile(f) or os.path.islink(f):
        continue
    with open(f, "rb") as fh:
        src = fh.read()
    if not f.endswith(".py") and b"python" not in src.split(b"\n", 1)[0]:
        continue
    try:
        compile(src, f, "exec")
    except (SyntaxError, SyntaxWarning, DeprecationWarning) as e:
        bad.append("%s (%s)" % (os.path.relpath(f, root), e))
print("; ".join(bad) or "none")
PY
)
check "$bad" none "every module's Python compiles with warnings as errors"

# The list's cases (coverage, class 1, class 2) live in tests/classes.sh, a file on autofinish_exclude, so a
# sweep that lands this suite cannot weaken them (the autofinish-exclude landing review, finding 20). It runs on
# the caller's config dir and HOME, which it reads for the overlay marker only.
REGATTA_CONFIG="$REAL_RC" HOME="$REAL_HOME" bash "$M/tests/classes.sh" | sed 's/^/  /'
check "${PIPESTATUS[0]}" 0 "tests/classes.sh: the list covers every live path, class 1 and class 2"
# Every gate call site the modules name has a row in the module's table, found by an AST walk (Evolve S11); the
# suite clears its own environment and reads the tree, and is on autofinish_exclude beside classes.sh.
bash "$M/tests/gate_sites.sh" | sed 's/^/  /'
check "${PIPESTATUS[0]}" 0 "tests/gate_sites.sh: every call site a module names resolves under an empty config"
# A token login's children get its token: the core's token_login_env, the gate, the fence's Claude arm and every
# claude -p a module builds on a gate row (token-children); fake tokens and a stub Messages API in its own temp root
python3 -I "$M/tests/token_children.py" "$M" "$ROOT" | sed 's/^/  /'
check "${PIPESTATUS[0]}" 0 "tests/token_children.py: a run's child claude on a token login carries its token, a stray file never"
bash "$M/tests/flare.sh" | sed 's/^/  /'
check "${PIPESTATUS[0]}" 0 "tests/flare.sh: regatta flare files, retries and refuses as it says"
bash "$M/tests/attribution.sh" | sed 's/^/  /'
check "${PIPESTATUS[0]}" 0 "tests/attribution.sh: common.attribution resolves and regatta attribution appends as it says"
bash "$M/tests/agy-kit.sh" | sed 's/^/  /'
check "${PIPESTATUS[0]}" 0 "tests/agy-kit.sh: a signed release installs, checks, rolls back and leaves as it says, a bad one writes nothing, and a rehearsal catches what must not go out"
bash "$M/tests/limit.sh" | sed 's/^/  /'
check "${PIPESTATUS[0]}" 0 "tests/limit.sh: regatta limit sets, reads and refuses live limits, and every reader reads the live layer first"
# The suites of bin/jev, gate, cost and secrets, the overlay's until coding-scope S5: each on a config dir and a HOME of
# its own, no two writing one file, so they run side by side and are read in order.
pids=
for s in jev gate cost secrets; do
  ( bash "$M/tests/$s.sh" > "$T/$s.log" 2>&1; echo $? > "$T/$s.rc" ) & pids="$pids $!"
done
wait $pids   # these four alone: a bare wait would wait on every job this suite still holds
for s in jev gate cost secrets; do
  sed 's/^/  /' "$T/$s.log"; check "$(cat "$T/$s.rc")" 0 "tests/$s.sh: bin/$s, on fixture config"
done


# Every module targets going public, and nothing forces it (the owner, 2026-10-23: "target every
# module to go opensource. But not enforce it … swap a failure to a regular message, so that we
# don't forget"). A tracked file under modules/ off `.helloworld/allowlist.txt` stays out of the twin
# unseen otherwise (atlaslib.py was, B10), so this note names each; unrelated held files never fail the check.
# Required references from listed code do fail: the public file set must stand on its own (twin-green).
# No `.helloworld/` (the public twin): skipped. An unread inventory is a failure.
notpublic() {
  python3 "$M/tests/public_files.py" "$1"
}
echo "a model asked by alias against the id that served (model-aliases)"
FAM() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common as c; print(eval(sys.argv[2]))' "$HOOKS_DIR_FAM" "$1" 2>&1; }
HOOKS_DIR_FAM="$(cd "$(dirname "$0")/../hooks" && pwd)"
check "$(FAM '[c.model_family(m) for m in ("opus", "claude-opus-5-6", "claude-opus-5-6[1m]", "claude-opus-5", "Sonnet")]')" \
  "['opus', 'opus', 'opus', 'opus', 'sonnet']" "model_family(): an alias, a full id, a context suffix, an old id"
check "$(FAM '[c.model_family(m) for m in ("opusx", "gpt-6.1-sol", "<synthetic>", "", None, 5)]')" "[None, None, None, None, None, None]" \
  "  None for another vendor's model, a synthetic entry and no text"
check "$(FAM '[c.same_family("opus", "claude-opus-9-9"), c.same_family("opus", "claude-sonnet-5-6"), c.same_family("gpt-6.1-sol", "gpt-6.1-sol"), c.same_family(None, None)]')" \
  "[True, False, True, False]" "same_family(): by family for Claude, by text for the rest, never on nothing"
check "$(FAM '[c.served_models({"modelUsage": {"claude-haiku-5-5": {}, "claude-opus-5-6[1m]": {}}}, "opus"), c.served_models({"modelUsage": {"claude-haiku-5-5": {}}}, "opus"), c.served_models({}, "opus"), c.served_models(None)]')" \
  "[['claude-opus-5-6[1m]'], ['claude-haiku-5-5'], [], []]" "served_models(): the asked family's ids as written, every id where none is of it, [] where none is named"

echo "transcript: the last main-chain call (one reader for cold_prompt, pickup, the harness adapter)"
cat > "$T/tx.py" <<'PY'
import json, os, sys
sys.path.insert(0, sys.argv[1])
import transcript as tx
d = sys.argv[2]
def rec(model="claude-opus-5-5", ts="2026-10-24T10:00:00.000Z", side=False, u=None):
    u = {"input_tokens": 3, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 20} if u is None else u
    return {"type": "assistant", "isSidechain": side, "timestamp": ts, "message": {"model": model, "content": [], "usage": u}}
def write(name, rows):
    p = os.path.join(d, name)
    with open(p, "w") as f:
        f.write("".join((r if isinstance(r, str) else json.dumps(r, separators=(",", ":"))) + "\n" for r in rows))
    return p
user = {"type": "user", "timestamp": "2026-10-24T10:05:00Z", "message": {"content": "hi"}}
zero = {"input_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
case = sys.argv[3]
if case == "real":
    print(tx.last_call(write("a", [rec(model="x"), rec(), user])))
elif case == "sidechain":
    print(tx.last_call(write("b", [rec(), rec(model="claude-sonnet-5-5", side=True, ts="2026-10-24T11:00:00Z")]))[1])
elif case == "synthetic":
    print(tx.last_call(write("c", [rec(), rec(model="<synthetic>", u=zero, ts="2026-10-24T11:00:00Z")]))[1:])
elif case == "zero":
    print(tx.last_call(write("e", [rec(), rec(model="claude-fable-5-1", u=zero, ts="2026-10-24T11:00:00Z")]))[1:])
elif case == "nocall":
    print(tx.last_call(write("f", [user, rec(side=True), rec(model="<synthetic>", u=zero)])), tx.last_call(os.path.join(d, "none")), tx.last_call(""))
elif case == "cut":
    # one line whose second half is a whole call of its own: cut there, the half must not count
    inner = json.dumps(rec(model="half"), separators=(",", ":"))
    p = write("g", [rec(model="whole"), json.dumps(user, separators=(",", ":")) + inner])
    print(tx.last_call(p, tail=len(inner) + 1), tx.last_call(p)[1])
elif case == "edge":
    # the tail starts exactly at a line start: that line is whole and counts
    last = json.dumps(rec(model="edge"), separators=(",", ":"))
    p = write("h", [rec(model="before"), last])
    print(tx.last_call(p, tail=len(last) + 1)[1])
elif case == "time":
    print(tx.last_call(write("i", [rec(ts="nope")]))[0], tx.call(rec(ts="2026-10-24T10:00:00+00:00"))[0])
elif case == "line":
    print(tx.call_line("{not json"), tx.call_line(json.dumps(user)), tx.call_line("{\"type\":\"assistant\",\"usage\":"), tx.call_line(json.dumps(rec()))[1:])
PY
TX() { python3 -I "$T/tx.py" "$M/hooks" "$T" "$1" 2>&1; }
check "$(TX real)" "(1792836000.0, 'claude-opus-5-5', 123)" "a real call: its epoch, model and input + cache read + cache write"
check "$(TX sidechain)" "claude-opus-5-5" "  a later sidechain call is a subagent: the main chain's wins"
check "$(TX synthetic)" "('claude-opus-5-5', 123)" "  a <synthetic> entry after a real call is no call"
check "$(TX zero)" "('claude-opus-5-5', 123)" "  nor is a zero total"
check "$(TX nocall)" "None None None" "  no call, no file, no path: None"
check "$(TX cut)" "None whole" "  a line cut at the tail's start is dropped, even when its rest parses"
check "$(TX edge)" "edge" "  a tail that starts at a line start keeps that line"
check "$(TX time)" "None 1792836000.0" "  a time that does not parse: epoch None; an offset time reads"
check "$(TX line)" "None None None ('claude-opus-5-5', 123)" "  call_line(): foreign, user or cut lines are None"

echo "transcript: machine_start(), the one rule for a launcher's prompt (plumb's asks, aurora's week-digest)"
cat > "$T/ms.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import transcript as tx
for line in sys.stdin.read().split("\n=====\n"):
    print(tx.machine_start(line))
PY
MS() { python3 -I "$T/ms.py" "$M/hooks" 2>&1 | tr '\n' ' '; }
check "$(printf '%s' "You are an unattended session started by dispatch on host-a at 2026-11-04 02:33 UTC; nobody is watching
=====
  You are an unattended session started by dispatch on host-a" | MS)" "dispatch dispatch " "a dispatch brief, leading space or not"
check "$(printf '%s' "/finish claude/h/2026-11-01-x --unattended --merge
=====
<command-message>finish is running…</command-message>
<command-name>/finish</command-name>
<command-args>claude/h/2026-11-01-x --unattended --by=handed</command-args>
=====
<command-name>/finish</command-name>
<command-message>finish</command-message>
<command-args>claude/h/2026-11-01-x --unattended</command-args>" | MS)" "autofinish autofinish autofinish " "autofinish-run's launch prompt, flattened and raw (its tags in either order)"
check "$(printf '%s' "/pickup 'claude/h/2026-11-01-seed' --fresh
=====
<command-message>pickup</command-message>
<command-name>/pickup</command-name>
<command-args>'claude/h/2026-11-01-seed' --note 'x' --fresh</command-args>
=====
Picked up with /pickup (2026-11-01 10:00): claude/h/2026-11-01-seed.
=====
Moved from host-b with /move (2026-11-01 10:00): claude/h/x." | MS)" "pickup pickup pickup pickup " "a seed's pickup tab (its quoted prefill, raw and flat) and the orientation it sends"
check "$(printf '%s' "reply with the single word ok
=====
Reply with the single word ready.
=====
Reply with the single word that fits best here" | MS)" "probe probe None " "a start's one-word probe, however it is spelled; a longer sentence stays the owner's"
check "$(printf '%s' "Picked up with /pickup (2026-11-01 10:00): claude/h/2026-11-01-seed. Read its last commits, then say what is next. Then: let's add a rule that the digest never counts seeds" | MS)" "None " "  an orientation that carries the owner's --note (\`. Then: <note>\`) stays the owner's"
check "$(printf '%s' "You are skipper · regatta, the skipper of scope regatta on host-a: you hold the leases
=====
You are one arm of a council on a design question." | MS)" "skipper council " "helm's skipper brief and a council arm"
check "$(printf '%s' "You are a great help — let's add a rule for this
=====
You are the best, now rename it
=====
you are an unattended session? then why did you ask me
=====
/finish
=====
/finish --local
=====
/finish --local --unattended
=====
You are wrong, the skipper of scope regatta should have asked me
=====
/pickup claude/h/x
=====
Please read: You are an unattended session started by dispatch on host-a
=====
Unattended runs should never merge without asking me
=====
read first: docs/x.md, then fix the digest
=====
task: rename the file
=====
Why did this build stop? Fix the cause.

A vendor build's builder (codex) could not commit or check its work on claude/h/x, so
=====
" | MS)" "None None None None None None None None None None None None None None " "  an owner's prompt that only looks like one is the owner's (a typed /finish, a flag where the branch goes, a sentence naming the skipper, a typed /pickup, a quote mid-prompt, a sentence opening like an old brief frame, a question above a pasted remedy prompt, empty)"

echo "  each launcher's real prompt, rendered from its own template, reads as that launcher's"
# a launcher that rewords its prompt breaks this, never the readers quietly (the landing review's ask, 2026-11-05)
cat > "$T/tpl.py" <<'PY'
import re
import sys

sys.dont_write_bytecode = True   # a loaded tool never leaves a cache beside it (the tree scans)
from importlib.machinery import SourceFileLoader
from pathlib import Path

hooks, root = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, hooks)
import transcript as tx  # noqa: E402

b = {"name": "claude/h/2026-11-05-x", "dirty": 0, "caught_up": 0, "incoming": 0, "unpushed": 0, "behind_main": 0}


def load(rel, name):
    path = root / rel
    if not path.is_file():
        return None
    sys.path.insert(0, str(path.parent))
    return SourceFileLoader(name, str(path)).load_module()


def src(rel, pattern):
    path = root / rel
    if not path.is_file():
        return None
    m = re.search(pattern, path.read_text(encoding="utf-8"))
    return m.group(1) if m else "(the template's line is gone)"


def rendered():
    """(launcher, its real prompt, or None when its module is not in this tree)"""
    mp = load("modules/wharf-runs/lib/mergeprompt.py", "tpl_merge_prompt")
    for cli in ("claude", "codex", "antigravity"):
        yield "dispatch merge " + cli, mp and mp.merge_prompt(
            "merge-topic", cli, "main", "0123456789abcdef", b["name"], Path("/w/x"),
            ["code.py"], ["bash tests/check.sh"], Path("/w/verdict"),
            check=str(root / "modules/wharf-runs/bin/check"), idle_prefix="")
    af = load("modules/wharf-runs/bin/autofinish-run", "tpl_autofinish_run")
    yield "autofinish-run", af and af.finish_prompt(b["name"], by="handed", merge=True, sent_from="host-b")
    pk = load("modules/wharf-runs/bin/pickup", "tpl_pickup")
    yield "pickup orientation", pk and pk.orientation(b, "/w/x", None, "")
    yield "pickup move", pk and pk.orientation(b, "/w/x", None, "", how="Moved from host-b with /move")
    yield "pickup cloud brief", pk and pk.cloud_brief(b, Path("/p/regatta"), "")
    hl = load("modules/wharf-runs/bin/hail", "tpl_hail")
    yield "hail", hl and hl.frame("report", "the check is green", None, "skipper · regatta")
    yield "hail moved", hl and hl.frame("moved", "moved: peer took this doc's answer event for a fresh run", None, "the lookout on host-a")
    rc = load("modules/wharf-runs/bin/dispatch-rc", "tpl_dispatch_rc")
    yield "dispatch-rc nudge", rc and rc.NUDGE_FRAME % ("overloaded_error", "529")
    # public-deps: optional — load answers None for a file that is not here, and no row is judged from it
    ck = load("modules/wharf-runs/bin/clock", "tpl_clock")
    yield "clock", ck and ck.PROMPT_HEAD + "\n\n    regatta check"
    sk = load("modules/helm/bin/skipperlib.py", "tpl_skipperlib")
    yield "skipper brief", sk and sk.BRIEF.format(holder=sk.holder("regatta"), scope="regatta", host="host-a",
                                                  helm="helm", ask="ask", screen="skipper-regatta", queue="dispatch-queue")
    # read, not loaded: the head stands inside a function. The name's line is matched too, so a reworded head fails
    sb = src("modules/wharf-runs/bin/run-vendor",
             r'return \("%s\\n\\n"\s+"(A vendor build\'s builder \(%s\) could not commit or check its work on %s)')
    yield "sandbox remedy run", sb and "merge-x\n\n" + sb
    yield "dispatch brief", src("modules/wharf-runs/bin/dispatch", r'prompt="(You are an unattended session [^$"]*)')
    yield "evolve meta", src("modules/aurora/lib/evolve_meta.py", r'ASK = """([^\n]*)')
    yield "dispatch probe", src("modules/wharf-runs/bin/dispatch", r'probe_prompt="([^"]*)"')


got = [(name, text) for name, text in rendered() if text is not None]   # a module absent here (the twin's tree) is not judged
print([name for name, text in got if not tx.machine_start(text)], len(got))
PY
n=0
template_files=(wharf-runs/lib/mergeprompt.py:3 wharf-runs/bin/autofinish-run:1 wharf-runs/bin/pickup:3 wharf-runs/bin/hail:2 wharf-runs/bin/dispatch-rc:1
                wharf-runs/bin/clock:1 helm/bin/skipperlib.py:1 wharf-runs/bin/dispatch:2 wharf-runs/bin/run-vendor:1
                aurora/lib/evolve_meta.py:1)
for f in "${template_files[@]}"; do
  [ -f "$ROOT/modules/${f%:*}" ] && n=$((n + ${f##*:}))
done
check "$(python3 "$T/tpl.py" "$M/hooks" "$ROOT" 2>&1 | tail -1)" "[] $n" \
  "  merge prompts, autofinish-run's finish_prompt, pickup's orientation, move and cloud brief, hail's frames (a moved one too), dispatch-rc's nudge, clock's head, the skipper brief, dispatch's brief and probe, a sandbox remedy's, evolve meta's"
if [ -f "$ROOT/.helloworld/allowlist.txt" ]; then
  python3 - "$ROOT" "$T/template-twin" <<'PY'
from pathlib import Path
import shutil
import sys

root, twin = map(Path, sys.argv[1:])
entries = [s.strip() for s in (root / ".helloworld/allowlist.txt").read_text().splitlines()
           if s.strip() and not s.lstrip().startswith("#")]
helper = "modules/wharf-runs/lib/mergeprompt.py"
assert not (root / helper).is_file() or helper in entries, "the merge prompt helper must be public"
for rel in entries:
    src, dest = root / rel, twin / rel
    if src.is_symlink():
        raise ValueError("the public fixture never follows links: " + rel)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
PY
  check "$?" 0 "  the template fixture contains exactly the allowlisted files"
  public_n=0
  for f in "${template_files[@]}"; do
    [ -f "$T/template-twin/modules/${f%:*}" ] && public_n=$((public_n + ${f##*:}))
  done
  check "$(python3 -I "$T/tpl.py" "$T/template-twin/modules/regatta/hooks" "$T/template-twin" 2>&1 | tail -1)" "[] $public_n" \
    "  the same real launcher templates render and classify in the public tree, without private imports"
fi

echo "module files not yet public (a note: every module targets the twin, none is forced)"
out=$(notpublic "$ROOT"); rc=$?
case "$out" in
  "SKIP "*) [ "$rc" = 0 ] && echo "  skip the public dependency audit: ${out#SKIP }" ;;
  *) check "$rc" 0 "  every required public module dependency is listed" ;;
esac
printf '%s\n' "$out" | sed -n 's/^COUNT /  --   /p'
printf '%s\n' "$out" | sed -n 's/^OFF /  --     /p'
printf '%s\n' "$out" | sed -n -e 's/^BROKEN /  FAIL /p' -e 's/^OPTIONAL /  --   optional: /p'
python3 "$M/tests/public_files_test.py"; check "$?" 0 "  public dependency audit regressions"
L="$T/listed"; mkdir -p "$L/.helloworld" "$L/modules/m/bin"
git init -q "$L"; for f in a b c; do : > "$L/modules/m/bin/$f"; done; : > "$L/top"
git -C "$L" add -A
printf '# a comment\nmodules/m/bin/a\n' > "$L/.helloworld/allowlist.txt"
check "$(notpublic "$L" | sed -n 's/^OFF //p' | tr '\n' ' ')" "modules/m/bin/b modules/m/bin/c " "  the note names each off-list module file, never a listed one or a root file"
check "$(notpublic "$L" | sed -n 's/^COUNT //p')" "2 of 3 module files not yet public" "  and counts them"
rm -rf "$L/.helloworld"
check "$(notpublic "$L" | sed -n 's/^SKIP //p')" "no .helloworld/allowlist.txt in this tree (the public twin has none)" "  no .helloworld/: skipped"

echo "spacesheep plans: the plan read, the deploy log, the budget (spacesheep-tiers, 2026-10-24)"
SD="$T/sheep"; SB="$T/sheep-bin"; mkdir -p "$SB"
cat > "$SB/free" <<'EOF'
#!/bin/sh
echo "$*" >> "$(dirname "$0")/calls"
echo '{"ok": true, "pro": false, "enabled": false}'
EOF
cat > "$SB/off" <<'EOF'
#!/bin/sh
echo '{"ok": true, "pro": true, "enabled": false}'
EOF
cat > "$SB/allowed" <<'EOF'
#!/bin/sh
echo '{"enabled": true, "allowed": true, "settings_url": "https://spacesheep.dev/settings/talk", "this_machine": false}'
EOF
cat > "$SB/notallowed" <<'EOF'
#!/bin/sh
echo '{"enabled": true, "allowed": false}'
EOF
cat > "$SB/broken" <<'EOF'
#!/bin/sh
echo "✗ not signed in" >&2; exit 3
EOF
chmod +x "$SB"/*
# its own name and environment: line 121's sp() loads secrets, and a REGATTA_SHEEP_PLAN left set would
# stand in for every read below (SHP_PLAN sets it for one case)
shp() { env -u MEMO_SHEEP_BIN -u REGATTA_SHEEP_PLAN REGATTA_SHEEP_DIR="${SHP_DIR-$SD}" ${SHP_PLAN:+REGATTA_SHEEP_PLAN=$SHP_PLAN} \
          python3 -I -c "import sys; sys.path.insert(0, '$M/hooks'); import common; $1"; }
check "$(shp 'p = common.sheep_plan(None); print(p["plan"], p["cap"], common.sheep_talk_refusal(p))')" "none 400 None" "no CLI: the plan is none, budgeted as Free, and Talk says nothing of a plan"
check "$(shp "p = common.sheep_plan('$SB/free'); print(p['plan'], p['cap'], p['talk'])")" "free 400 False" "Free: pro false is a cap of 400 and no Talk"
check "$(shp "print(common.sheep_talk_refusal(common.sheep_plan('$SB/free')))")" "Talk needs spacesheep Pro (spacesheep.dev/plans) — the file backend still relays on this Mac" "  the one line a relay says"
check "$(wc -l < "$SB/calls" | tr -d ' ')" "1" "  the second read came from the cache, not the CLI"
check "$(shp "print(common.sheep_plan(None, cached_only=True)['plan'])")" "free" "  a hook reads the cache only"
check "$(shp "print(common.sheep_plan('$SB/off', refresh=True)['plan'], common.sheep_talk_refusal(common.sheep_plan('$SB/off'))[:20])")" "pro Talk is off for this" "Pro with Talk switched off: its own line, not the upgrade's"
check "$(SHP_DIR="$T/sheep-al" shp "p = common.sheep_plan('$SB/allowed'); print(p['plan'], p['cap'], p['talk'])")" "pro 2000 True" "the CLI 1.38 answer (allowed, no pro): Talk on the plan reads as Pro, 2,000 a day"
check "$(SHP_DIR="$T/sheep-na" shp "p = common.sheep_plan('$SB/notallowed'); print(p['plan'], p['cap'], p['talk'])")" "free 400 False" "  allowed false reads as Free"
check "$(shp "p = common.sheep_plan('$SB/broken', refresh=True); print(p['plan'], p['cap'], p['error'])")" "pro 2000 ✗ not signed in" "a failed read after a good one: the plan stands (Pro keeps its cap), the CLI's words kept"
check "$(SHP_DIR="$T/sheep-new" shp "p = common.sheep_plan('$SB/broken'); print(p['plan'], p['cap'], common.sheep_plan_words(p))")" "unknown 400 Free, as far as this Mac knows" "  a failed first read: unknown, budgeted as Free, and worded so"
check "$(env -u REGATTA_SHEEP_DIR MEMO_SHEEP_BIN=/x python3 -I -c "import sys; sys.path.insert(0, '$M/hooks'); import common; print(common.sheep_dir())")" "None" "a stand-in CLI with no sheep dir of its own: nothing is read or written"
check "$(SHP_PLAN=free shp 'print(common.sheep_plan(None)["plan"])')" "free" "REGATTA_SHEEP_PLAN stands in for the read"
shp 'common.sheep_record("keel"); common.sheep_record("helm-board"); common.sheep_record("keel", ok=False, err="rate_limited: publishes per 24h (retry in 600s)")'
printf '{"ts": %s, "by": "keel", "ok": true}\nnot json\n' "$(( $(date +%s) - 90000 ))" >> "$SD/deploys.jsonl"
check "$(shp 'print(common.sheep_count())')" "2" "the count: published deploys of the last 24 h (no refusal, no older row, no junk)"
check "$(shp 'import time; print(590 < common.sheep_refused_until() - time.time() <= 600)')" "True" "  a cap refusal is kept with the retry it named"
printf '{"ts": %s, "by": "keel", "ok": true}\n' "$(( $(date +%s) - 200000 ))" > "$T/sheep-old.jsonl"; cat "$SD/deploys.jsonl" >> "$T/sheep-old.jsonl"; mv "$T/sheep-old.jsonl" "$SD/deploys.jsonl"
before=$(wc -l < "$SD/deploys.jsonl" | tr -d ' ')
shp 'common.sheep_record("keel")'
check "$before $(wc -l < "$SD/deploys.jsonl" | tr -d ' ') $(shp 'print(common.sheep_count())')" "6 4 3" "  an oldest row past twice the kept 25 h prunes the log to 25 h (the 25-hour row stays, the junk goes)"
shp 'common.sheep_record("keel")'
check "$(wc -l < "$SD/deploys.jsonl" | tr -d ' ') $(ls "$SD" | tr '\n' ' ')" "5 deploys.jsonl deploys.lock plan.json " "  the next append only appends; the prune left no temp file"
check "$(shp "b = common.sheep_budget(common.sheep_plan('$SB/free', refresh=True)); print(b['cap'], b['machines'], b['helm_limit'], b['keel_warn'])")" "400 1 300 360" "Free on one machine (no sheep/machines, no lighthouse/hosts): helm stops at 300, keel warns at 360"
mkdir -p "$(cfg_own lighthouse)"; printf 'mac-a\nmac-b\n' > "$(cfg_own lighthouse/hosts)"
check "$(shp "b = common.sheep_budget(common.sheep_plan('$SB/free')); print(b['machines'], b['helm_limit'], b['keel_warn'])")" "2 150 180" "  two hosts in lighthouse/hosts: two machines, 150 and 180 a Mac"
mkdir -p "$(cfg_own sheep)"; echo 1 > "$(cfg_own sheep/machines)"
check "$(SHP_PLAN=pro shp 'b = common.sheep_budget(common.sheep_plan(None)); print(b["cap"], b["helm_limit"], b["keel_warn"])')" "2000 1500 1800" "Pro with sheep/machines 1 (over the hosts list): 1,500 and 1,800"
rm -rf "$(cfg_own sheep)" "$(cfg_own lighthouse)"
check "$(shp 'print(common.sheep_cap_refusal("deploy refused — rate_limited: 400 publishes per 24h (retry in 3600s)"), common.sheep_cap_refusal("space not found"))')" "True False" "a cap refusal is told from another failure"
check "$(shp 'print([common.sheep_cap_refusal(t) for t in ("deploy refused — too many files (retry in 2400s)", "file size limit exceeded", "storage quota exceeded", "deploy refused — rate_limited: slow down (retry in 30s)", "daily limit of 24 hours reached", "too many publishes today")])')" \
  "[False, False, False, False, True, True]" "  a deploy's own limits and a bare rate limit are not the publish cap; publish or 24 h beside the word is"
echo "claude_host(): the kernel's responsible process, pinned for the suites (orca-launcher S4)"
check "$(REGATTA_CLAUDE_HOST=0 py 'print(common.claude_host())') $(REGATTA_CLAUDE_HOST=1 py 'print(common.claude_host())')" "False True" "  REGATTA_CLAUDE_HOST=0|1 pins it"
check "$(py 'print(common.claude_host() in (True, False))')" "True" "  unpinned it answers, never raises (False off macOS)"
DB="$T/db"; mkdir -p "$DB/drive" "$DB/cfg"; : > "$DB/drive/f.json"; : > "$DB/cfg/plain.json"
ln -s "$DB/drive/f.json" "$DB/cfg/in.json"; ln -s "$DB/cfg/plain.json" "$DB/cfg/out.json"; ln -s ../drive/f.json "$DB/cfg/rel.json"
ln -s "$DB/cfg/in.json" "$DB/cfg/chain.json"
check "$(REGATTA_DRIVE_ROOTS="$DB/drive" py "print([common.drive_backed('$DB/cfg/' + n) for n in ('in.json', 'rel.json', 'chain.json', 'out.json', 'plain.json', 'none.json')])")" \
  "[True, True, True, False, False, False]" "drive_backed(): a link into the drive (absolute, relative, through a link) is; a plain file, a link elsewhere, nothing are not"
AGD="$ROOT/modules/lighthouse/hooks/account_guard.py"
if [ -f "$AGD" ]; then
  check "$(REGATTA_DRIVE_ROOTS="$DB/drive" python3 -c 'import sys
from importlib.machinery import SourceFileLoader as L
g = L("ag", sys.argv[1]).load_module()
print([g.drive_backed(sys.argv[2] + n) for n in ("in.json", "rel.json", "chain.json", "out.json", "plain.json", "none.json")])' "$AGD" "$DB/cfg/")" \
    "[True, True, True, False, False, False]" "  account_guard's copy answers the same"
fi
rm "$DB/drive/f.json"
check "$(REGATTA_DRIVE_ROOTS="$DB/drive" py "print(common.drive_backed('$DB/cfg/in.json'))")" "True" "  a dangling link into the drive still is: judged from its text, no stat"

# G4 (docs/orca-launcher-2026-10-24.md): a hook, or a verb a hook runs, that opens a Drive link outside
# claude-host fails, naming the line. Each reader a hook reaches runs against a fixture config whose
# Drive-backed keys (the tenants file, the logins file, the secrets folder) are links into a stand-in
# drive, with their local copies beside them, under tests/drive_audit's audit hook; a module that is
# not here is skipped. The controls under REGATTA_CLAUDE_HOST=1 prove the audit sees an open at all.
echo "G4: Drive-backed files a hook opens outside claude-host"
G4="$T/g4"; GD="$G4/drive"; GHM="$G4/home"; GC="$G4/config"; GL="$G4/opens.log"
mkdir -p "$GD/_secrets" "$GC/regatta" "$GC/lighthouse" "$GHM/.claude" "$GHM/.claude-work" "$GHM/.claude-lab" \
  "$GHM/.gemini" "$GHM/orca/pz"
echo Owner > "$GC/regatta/owner"
for r in acme-one app privy; do git init -q "$GHM/projects/$r"; done
printf '{"accounts":[{"label":"work","home":"~/.claude-work"},{"label":"lab","home":"~/.claude-lab"},{"label":"main","home":"~/.claude","primary":true},{"label":"agy","provider":"antigravity","home":"%s/.gemini"}]}\n' "$GHM" > "$GC/lighthouse/accounts.json"
printf '{"acme":{"repos":["acme-*"],"logins":["lab"]},"own":{"repos":["privy"],"logins":["main"]}}\n' > "$GD/tenants.json"
printf '{"logins":{"work":{"email":"z@example.com"},"agy":{"email":"pat@example.com"}},"share":{"design":[{"email":"pat@example.com"}]}}\n' > "$GD/logins.json"
printf '{"at":1800000000,"limits":{"plan":"Google AI Pro","five_hour":10,"five_hour_resets":1800018000,"seven_day":20,"seven_day_resets":1800604800,"locked":[],"kinds":["five_hour","seven_day"],"email":"pat@example.com"}}\n' > "$GHM/.gemini/usage-probe.json"
printf '{"lab":{"week_max":95},"acct-ghost":{"week_max":50}}\n' > "$GD/budgets.json"   # a label no row has: KnownLabels reads the logins key
for f in tenants logins budgets; do ln -s "$GD/$f.json" "$GC/lighthouse/$f.json"; cp "$GD/$f.json" "$GC/lighthouse/.$f.json.last"; done
printf '{"oauthAccount":{"accountUuid":"u-z","emailAddress":"z@example.com"}}\n' > "$GHM/orca/pz/.claude.json"
ln -s "$GD/_secrets" "$GC/regatta/secrets"; echo 'A=1' > "$GD/_secrets/app.env"; echo 'A=' > "$GHM/projects/app/.env.example"
ln -s "$GD/_secrets/app.env" "$GHM/projects/app/.env"
# g4 HOST CMD…: CMD in the fixture, the audit on; prints CMD's output, the opens go to $GL
g4() { local host=$1; shift; : > "$GL"
  env -u ACCOUNTS_FILE -u TENANTS_FILE -u ACCOUNT_LOGINS -u ACCOUNT_BUDGETS -u SECRETS_DIR -u SECRETS_PROJECTS \
    HOME="$GHM" REGATTA_CONFIG="$GC" REGATTA_CLAUDE_HOST="$host" REGATTA_DRIVE_ROOTS="$GD" ACCOUNT_ORCA_DATA="$GHM/orca" ACCOUNT_ORCA_FILE="$G4/no-orca.json" \
    PYTHONPATH="$M/tests/drive_audit" DRIVE_AUDIT_ROOT="$GD" DRIVE_AUDIT_LOG="$GL" "$@" 2>&1; }
GDR=$(cd "$GD" && pwd -P); RTR=$(cd "$ROOT" && pwd -P)   # the audit logs real paths: mktemp's resolve through /private
opened() { sed "s#$GDR/##; s#$RTR/##; s#$ROOT/##" "$GL" | sort -u | tr '\n' ';'; }
g4n=0; g4c=0   # readers run, Drive-backed opens seen
LH="$ROOT/modules/lighthouse"; WH="$ROOT/modules/wharf/hooks/sync.py"; PT="$ROOT/modules/plumb/hooks/tier_check.py"
if [ -f "$LH/hooks/account_guard.py" ]; then
  out=$(echo "{\"cwd\":\"$GHM/projects/acme-one\"}" | g4 0 python3 "$LH/hooks/account_guard.py")
  check "$(echo "$out" | grep -c "acme-one is off main: it is acme's") $(opened)" "1 " "  account_guard, the default dir in a tenant's repo: blocked from the copies, no open"
  g4n=$((g4n+1)); [ -s "$GL" ] && g4c=$((g4c+1))
  out=$(echo "{\"cwd\":\"$GHM/projects/privy\"}" | CLAUDE_CONFIG_DIR="$GHM/orca/pz" g4 0 python3 "$LH/hooks/account_guard.py")
  check "$(echo "$out" | grep -c "privy is off work: it is own's") $(opened)" "1 " "  account_guard on an Orca dir (allowed reads the logins file): work's tenancy from the copy, no open"
  g4n=$((g4n+1)); [ -s "$GL" ] && g4c=$((g4c+1))
  mv "$GC/lighthouse/.budgets.json.last" "$G4/budgets.held"   # the budgets file with no copy yet: the hook never seeds it
  out=$(echo "{\"cwd\":\"$GHM/projects/acme-one\"}" | g4 0 python3 "$LH/hooks/account_guard.py")
  check "$(echo "$out" | grep -c "acme-one is off main: it is acme's") $(opened)" "1 " "  account_guard with the budgets file's copy missing: the registry's rules, no open"
  g4n=$((g4n+1)); [ -s "$GL" ] && g4c=$((g4c+1))
  mv "$G4/budgets.held" "$GC/lighthouse/.budgets.json.last"
  out=$(echo "{\"cwd\":\"$GHM/projects/acme-one\"}" | g4 1 python3 "$LH/hooks/account_guard.py")
  launch_line=$(grep -nF 'proc = subprocess.Popen([sys.executable, "-I", "-c", reader' "$LH/bin/account" | cut -d: -f1)
  check "$(opened)" "budgets.json at modules/lighthouse/bin/account:$launch_line;tenants.json at modules/lighthouse/bin/account:$launch_line;" \
    "  control: under claude-host bin/account opens the link, and the audit names its line"
  out=$(g4 0 python3 "$LH/bin/account" pick --provider antigravity --repo "$GHM/projects/app" --json --cached)
  check "$(echo "$out" | grep -c '"email": "pat@example.com"') $(opened)" "1 " "  account pick --provider antigravity --cached (vendor_refusal): email from the logins copy, no open"
  g4n=$((g4n+1)); [ -s "$GL" ] && g4c=$((g4c+1))
  out=$(g4 1 python3 "$LH/bin/account" pick --provider antigravity --repo "$GHM/projects/app" --json --cached)
  check "$(opened | grep -c 'logins.json at modules/lighthouse/bin/account:')" 1 "  control: under claude-host account pick opens logins.json and refreshes its copy"
else echo "  --   lighthouse is not here: its readers skipped"; fi
if [ -f "$LH/bin/account-tokens" ]; then
  tokens_email() { g4 "$1" python3 -c 'import sys; sys.path.insert(0, sys.argv[2]); import common; print(bool(common.load_source("g4_tokens", sys.argv[1]).row_email({"label": "work"})))' "$LH/bin/account-tokens" "$M/hooks"; }
  out=$(tokens_email 0)
  check "$out $(opened)" "True " "  account-tokens expected email: from the logins copy outside claude-host, no open"
  g4n=$((g4n+1)); [ -s "$GL" ] && g4c=$((g4c+1))
  out=$(tokens_email 1)
  check "$out $(opened | grep -c 'logins.json at modules/lighthouse/bin/account:')" "True 1" \
    "  control: under claude-host account-tokens reuses account's bounded logins reader"
fi
if [ -f "$LH/hooks/design_route.py" ]; then
  out=$(g4 0 python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; print(L("dr", sys.argv[1]).load_module().share_list())' "$LH/hooks/design_route.py")
  check "$out $(opened)" "[('pat@example.com', 'view')] " "  design_route's share list: from the logins file's copy, no open"
  g4n=$((g4n+1)); [ -s "$GL" ] && g4c=$((g4c+1))
fi
if [ -f "$PT" ]; then
  out=$(g4 0 python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; L("tc", sys.argv[1]).load_module().account_lines(); print("ran")' "$PT")
  check "$out $(opened)" "ran " "  tier_check's account lines (account limits --cached): no open"
  g4n=$((g4n+1)); [ -s "$GL" ] && g4c=$((g4c+1))
fi
if [ -f "$WH" ]; then
  sn() { g4 "$1" python3 -c 'import sys; from pathlib import Path; from importlib.machinery import SourceFileLoader as L; print(L("sy", sys.argv[1]).load_module().secrets_notes(Path(sys.argv[2])))' "$WH" "$GHM/projects/app"; }
  out=$(sn 0)
  check "$out $(opened)" "[] " "  sync.py's secrets check, outside claude-host: skipped, no open"
  g4n=$((g4n+1)); [ -s "$GL" ] && g4c=$((g4c+1))
  out=$(sn 1)
  check "$(opened | grep -c '_secrets/app.env at modules/regatta/bin/secrets:')" 1 "  control: under claude-host it runs, and the audit names bin/secrets' line"
fi
if [ -f "$LH/bin/drive-limits" ]; then
  ln -s "$GD" "$GC/lighthouse/drive"   # publish's Drive destination, a link into the stand-in drive
  out=$(g4 0 python3 "$LH/bin/drive-limits" ensure; echo "rc=$?")
  check "$(echo "$out" | tail -1) $(opened)" "rc=0 " "  drive-limits ensure (sync.py starts it): judges the Drive key by its link, no open"
  g4n=$((g4n+1)); [ -s "$GL" ] && g4c=$((g4c+1))
  rm -f "$GC/lighthouse/drive"
fi
check "$g4c" 0 "  G4: of $g4n hook readers, the number that opened a Drive-backed file (target 0)"

echo "session names: <verb>-<topic>, fitted to regatta/session-name-max (the owner, 2026-11-01)"
check "$(py 'print(common.session_launched_by("claude-code", "Parent._:-9"))')" "claude-code:Parent._:-9" "launcher: protocol id characters"
check "$(py 'print(common.session_launched_by("codex", "x" * 128) != "", common.session_launched_by("codex", "x" * 129) == "")')" "True True" "launcher: 128 character limit"
check "$(py 'print(common.session_launched_by("codex", "a/b"), common.session_launched_by("codex", "id", subagent=True), common.session_launched_by("codex", "id", child_harness="codex", child_id="id"), sep="|")')" "||" "launcher: invalid id, subagent and self are absent"
sn() { py "print(common.session_name($1))"; }
check "$(sn '"build", "queue-s8-kick"')" "build-queue-s8-kick" "a short topic: the verb, then the topic"
check "$(sn '"build", "principal-council-fences"')" "build-principal-council" "  past 27: whole words go from the end"
check "$(sn '"work", "finish · vendor-hooks-names", lead=True')" "finish-vendor-hooks-names" "  --lead: a name that opens with a verb keeps it (autofinish's NAME)"
check "$(sn '"work", "claude/host/2026-11-01-session-names", lead=True')" "work-session-names" "  …else the fallback; a branch's host and date dropped"
check "$(sn '"build", "build-review"')" "build-build-review" "  without --lead a topic's first word stays a word (a topic named build-review)"
check "$(sn '"work", "build-review", lead=True')" "work-build-review" "  --lead takes only the \"<verb> · \" form: a slug's first word is a topic's"
check "$(sn '"work", "finish · finish-stale-tip", lead=True')" "finish-stale-tip" "  a topic that repeats its verb says it once"
check "$(sn '"work", "fix · bl-bug-12-drain", lead=True')|$("$RG" session-name --verbs | grep -c '^fix ')" "fix-bl-bug-12-drain|1" \
  "  fix is a verb (the issue loop's S6): a bug's run, its brief's Issue: line"
check "$(sn '"design", "supercalifragilisticexpialidocious"')" "design-supercalifragilisticexpialidocious" "  one word too long stays whole: the cap is soft, a cut word names nothing"
mkdir -p "$(cfg_own regatta)"; echo 40 > "$(cfg_own regatta/session-name-max)"
check "$(sn '"build", "principal-council-fences"')" "build-principal-council-fences" "  the cap is the config key's"
echo 5 > "$(cfg_own regatta/session-name-max)"
check "$(sn '"build", "principal-council-fences"' 2>&1)" "regatta/session-name-max: '5' is no whole number of at least 12; using 27
build-principal-council" "  a key below 12 or not a number: one line and the default, never an error"
rm -f "$(cfg_own regatta/session-name-max)"
check "$("$RG" session-name --lead work "finish · x")|$("$RG" session-name build a b c)" "finish-x|build-a-b-c" "  the CLI: regatta session-name [--lead] VERB TOPIC…"
check "$("$RG" session-name --verbs | head -1 | cut -c1-14)" "build   a buil" "  --verbs lists each verb with what it names"
check "$(py 'print(common.autofinish_window({}, "claude/h/2026-11-01-vendor-hooks-names"))')" "finish-vendor-hooks-names" \
  "autofinish_window: a record without a window reads as the session dispatch names"
check "$(py 'print(common.autofinish_window({}, "claude/h/2026-11-01-finish-stale-tip"))')" "finish-stale-tip" \
  "  the same call dispatch makes, so a topic finish-x is finish-x, never finish-finish-x"

# Records-moved-from's path scope (logbook moved-trailer-scope): one reader for crew-report, the decisions corpus and
# keel. The scope means what git's pathspec means for those paths: `git show --diff-filter=A -- <scope>` of the commit
# lists the files moved_scope calls moved.
mkdir -p "$T/mv/docs/record" "$T/mv/docs/step" "$T/mv/docs2" "$T/mv/bin"
for f in docs/record/a.md docs/step/own.md docs/b.md docs2/c.md bin/x; do echo "$f" > "$T/mv/$f"; done
git -C "$T/mv" init -q && git -C "$T/mv" add -A \
  && git -C "$T/mv" -c user.name=t -c user.email=t@t commit -qm $'move\n\nRecords-moved-from: the old repo -- docs/ :!docs/step/'
if python3 - "$M/hooks" "$T/mv" <<'PY'
import subprocess, sys
sys.path.insert(0, sys.argv[1])
import common
repo = sys.argv[2]
added = ["bin/x", "docs/b.md", "docs/record/a.md", "docs/step/own.md", "docs2/c.md"]
def ms(msg):
    t = common.moved_scope(msg)
    return None if t is None else [p for p in added if t(p)]
assert ms("plain\n\nCo-Authored-By: x") is None, "no trailer: no move"
assert ms("m\n\nRecords-moved-from: the old repo") == added, "no scope: every added file (the first form)"
assert ms("m\n\nRecords-moved-from: the old repo -- docs/ :!docs/step/") == ["docs/b.md", "docs/record/a.md"], "include less exclude"
assert ms("m\n\nRecords-moved-from: x -- docs") == ["docs/b.md", "docs/record/a.md", "docs/step/own.md"], "docs is docs/, never docs2/"
assert ms("m\n\nRecords-moved-from: x -- :^docs/step") == ["bin/x", "docs/b.md", "docs/record/a.md", "docs2/c.md"], "excludes alone"
assert ms("m\n\nRecords-moved-from: x -- docs/record/a.md ./bin/x") == ["bin/x", "docs/record/a.md"], "a file, ./"
assert ms("m\n\nRecords-moved-from: x -- docs/*.md") == added, "a glob does not read: every file"
assert ms("m\n\nRecords-moved-from: x -- :(icase)docs") == added, "other magic does not read: every file"
assert ms("m\n\nRecords-moved-from: x -- docs2\nRecords-moved-from: y -- bin") == ["bin/x", "docs2/c.md"], "two lines: the union"
assert ms("m\n\nnot at a line start Records-moved-from: x") is None, "the trailer starts its line"
assert ms("m\n\nquoted:\n\nRecords-moved-from: x -- docs\n\nmore.\n\nCo-Authored-By: x") is None, "a body line is no trailer"
assert ms("m\n\nRecords-moved-from: x -- /docs/") == added, "an absolute path does not read: every file"
assert ms("m\n\nRecords-moved-from: x -- ../docs") == added, "a path out of the repo does not read: every file"
assert ms("m\n\nRecords-moved-from: x -- docs/ :!") == added, "an empty exclude does not read: every file"
assert ms("m\n\nRecords-moved-from: x -- docs/./record") == ["docs/record/a.md"], "a middle ./ is git's literal path"
msg =subprocess.run(["git", "-C", repo, "log", "-1", "--format=%B"], capture_output=True, text=True).stdout
scope = msg.split("Records-moved-from: the old repo -- ", 1)[1].split()
via_git = subprocess.run(["git", "-C", repo, "show", "--diff-filter=A", "--name-only", "--format=", "HEAD", "--"] + scope,
                         capture_output=True, text=True).stdout.split()
assert sorted(via_git) == ms(msg), (via_git, ms(msg))
PY
then echo "  ok   moved_scope: no trailer, the first form, include and exclude, globs, magic and paths out of the repo read as every file, the trailer block alone, git's own pathspec agrees"
else echo "  FAIL moved_scope (see the assertion above)"; fails=$((fails+1)); fi

# coding-deps-test (2026-11-11): the owner said three times not to put new regatta dependencies in the overlay.
# Every reference a module makes into it today is counted, with its reason, in tests/overlay_refs.txt; a new
# one fails here until a reviewed line allows it. The overlay's name is a private word, read from the caller's
# marker (the second read of the caller's config dir); without one the name kind is skipped, as on the twin.
echo "no module gains a new reference into the overlay (overlay_refs)"
OR="$M/tests/overlay_refs.py"
# rc and stderr read with the verdict: a crash (rc 1) or an input that does not read (rc 2) is never a pass
rc_real="${REAL_RC:-$REAL_HOME/.config/regatta}"
lb="$rc_real/wharf-runs/launcher-bin"
mk="$rc_real/regatta/overlay"
# the name kind is the private repo's: on the twin (no .helloworld/) a stranger's overlay is never judged by this list
if { [ -e "$lb" ] || [ -L "$lb" ] || [ -e "$mk" ] || [ -L "$mk" ]; } && [ -d "$ROOT/.helloworld" ]; then want="rc=0"; else want="overlay_refs: no overlay named here: the name kind is not checked
rc=0"; fi
check "$(REGATTA_CONFIG="$rc_real" python3 "$OR" "$ROOT" 2>&1; echo "rc=$?")" "$want" \
  "  today's references are the allow-list's, each with its reason (else: <kind> <file>: found, allowed)"
mkdir -p "$T/or/modules/m/bin" "$T/or/modules/m/tests" "$T/or/modules/m/hooks"
# the stand-in name is spelt apart: the lint must find it whole, and this file holds only its halves
on="ovl""ay-ck"
printf 'x = common.overlay_root()\n# common.overlay_root() in a comment\n' > "$T/or/modules/m/bin/tool"
printf 'p = "/srv/projects/%s/settings/a.json"\n' "$on" > "$T/or/modules/m/hooks/h.py"
printf 'root = common.overlay_root()  # a case, not code\ncfg / "regatta" / "overlay"\n' > "$T/or/modules/m/tests/t.sh"
printf 'root modules/m/bin/tool 1 — a stand-in\nname modules/m/hooks/h.py 1 — a stand-in\nname modules/gone/x 1 — a private file the twin lacks\n' > "$T/or/allow.txt"
check "$(python3 "$OR" "$T/or" --allow "$T/or/allow.txt" --name "$on"; echo "rc=$?")" "rc=0" \
  "  the allowed counts pass; a # line, a tests/ file's code and an absent file's line (the twin) are not counted"
mkdir "$T/or/.helloworld"
check "$(python3 "$OR" "$T/or" --allow "$T/or/allow.txt" --name "$on"; echo "rc=$?")" "name modules/gone/x: 0 found, 1 allowed — a stale line: lower its count
rc=3" "  in the private repo (a .helloworld/ beside) an absent file's line is stale, so it pre-allows no later file"
rmdir "$T/or/.helloworld"
printf 'y = common.legacy_root()\nz = getattr(common, "overlay_root", None)()\n' >> "$T/or/modules/m/bin/tool"
printf 'q = CONFIG / "regatta" / "overlay"\nr = os.path.join(c, "regatta", "overlay")\ns = overlay("settings", "n.json")\n' > "$T/or/modules/m/hooks/new.py"
printf 'see %s/rules and projects/%s\n' "$on" "$on" > "$T/or/modules/m/README.md"
check "$(python3 "$OR" "$T/or" --allow "$T/or/allow.txt" --name "$on"; echo "rc=$?")" \
"marker modules/m/hooks/new.py: 2 found, 0 allowed — a new reference into the overlay: remove it, or add the reviewed line with its reason
name modules/m/README.md: 2 found, 0 allowed — a new reference into the overlay: remove it, or add the reviewed line with its reason
root modules/m/bin/tool: 3 found, 1 allowed — a new reference into the overlay: remove it, or add the reviewed line with its reason
root modules/m/hooks/new.py: 1 found, 0 allowed — a new reference into the overlay: remove it, or add the reviewed line with its reason
rc=3" "  a new call, a getattr and a wrapper's call, the marker joined or as arguments, and the name in a doc each fail"
mkdir -p "$T/or2/modules/m/bin"; ln -s "../../../../$on/bin/x" "$T/or2/modules/m/bin/linked"
printf 'x = common.overlay_root()\n# caf\351\n' > "$T/or2/modules/m/bin/latin"; printf 'if atlaslib.overlay(): pass\n"""the overlay(s) it keeps"""\n' > "$T/or2/modules/m/bin/qual"
: > "$T/or2/allow.txt"
check "$(python3 "$OR" "$T/or2" --allow "$T/or2/allow.txt" --name "$on" | cut -d: -f1 | tr '\n' ';'; echo "rc=${PIPESTATUS[0]}")" \
  "name modules/m/bin/linked;root modules/m/bin/latin;root modules/m/bin/qual;rc=3" \
  "  a dangling link judged by the path it holds, a file not UTF-8 read whole, a qualified wrapper call counted (prose's overlay(s) not)"
mkdir "$T/or2/.helloworld"
check "$(REGATTA_CONFIG="$T/or2cfg" python3 "$OR" "$T/or2" --allow "$T/or2/allow.txt" 2>&1 | grep -c '^name ')" "0" \
  "  no flags: the config dir's marker, absent here, so the name kind is skipped"
mkdir -p "$T/or2cfg/regatta" "$T/or2hm/.config/regatta/regatta"; printf '/srv/projects/%s\n' "$on" > "$T/or2cfg/regatta/overlay"
cp "$T/or2cfg/regatta/overlay" "$T/or2hm/.config/regatta/regatta/overlay"
check "$(REGATTA_CONFIG="$T/or2cfg" python3 "$OR" "$T/or2" --allow "$T/or2/allow.txt" 2>&1 | grep -c '^name modules/m/bin/linked')" "1" \
  "  …and the config dir's marker, when it has one, names the overlay"
mkdir -p "$T/or2cfg/wharf-runs"
printf '/srv/projects/regatta-overlay\n' > "$T/or2cfg/regatta/overlay"
printf '/srv/projects/%s/bin\n' "$on" > "$T/or2cfg/wharf-runs/launcher-bin"
check "$(REGATTA_CONFIG="$T/or2cfg" python3 "$OR" "$T/or2" --allow "$T/or2/allow.txt" 2>&1 | grep -c '^name modules/m/bin/linked')" "1" \
  "  …with wharf-runs/launcher-bin set, a flipped overlay marker still judges the launcher repo's word (coding-scope S2)"
rm -f "$T/or2cfg/regatta/overlay"
check "$(REGATTA_CONFIG="$T/or2cfg" python3 "$OR" "$T/or2" --allow "$T/or2/allow.txt" 2>&1 | grep -c '^name modules/m/bin/linked')" "1" \
  "  …and wharf-runs/launcher-bin alone works with no overlay marker"
printf '/srv/projects/regatta-overlay\n' > "$T/or2cfg/regatta/overlay"
check "$(REGATTA_CONFIG="$T/or2cfg" python3 "$OR" "$T/or2" --allow "$T/or2/allow.txt" --marker "$T/or2cfg/regatta/overlay" 2>&1 | grep -c '^name modules/m/bin/linked')" "0" \
  "  …explicit --marker still overrides wharf-runs/launcher-bin"
printf 'bin\n' > "$T/or2cfg/wharf-runs/launcher-bin"
check "$(REGATTA_CONFIG="$T/or2cfg" python3 "$OR" "$T/or2" --allow "$T/or2/allow.txt" >/dev/null 2>&1; echo $?)" "2" \
  "  …a launcher-bin with no parent repo name exits 2 rather than falling back to the marker"
printf '/bin\n' > "$T/or2cfg/wharf-runs/launcher-bin"
check "$(REGATTA_CONFIG="$T/or2cfg" python3 "$OR" "$T/or2" --allow "$T/or2/allow.txt" >/dev/null 2>&1; echo $?)" "2" \
  "  …a root /bin launcher-bin exits 2 too"
printf '\n\n' > "$T/or2cfg/wharf-runs/launcher-bin"
check "$(REGATTA_CONFIG="$T/or2cfg" python3 "$OR" "$T/or2" --allow "$T/or2/allow.txt" >/dev/null 2>&1; echo $?)" "2" \
  "  …a blank launcher-bin exits 2 too"
rm -f "$T/or2cfg/wharf-runs/launcher-bin"
printf '/srv/projects/%s\n' "$on" > "$T/or2cfg/regatta/overlay"
check "$(REGATTA_CONFIG= HOME="$T/or2hm" python3 "$OR" "$T/or2" --allow "$T/or2/allow.txt" 2>&1 | grep -c '^name modules/m/bin/linked')" "1" \
  "  …with REGATTA_CONFIG unset, the home folder's config dir, as the core's CONFIG"
rmdir "$T/or2/.helloworld"
check "$(REGATTA_CONFIG="$T/or2cfg" python3 "$OR" "$T/or2" --allow "$T/or2/allow.txt" 2>&1 | grep -c '^name \|no overlay named here')" "1" \
  "  the public twin (no .helloworld/): the name kind skipped, its list being this owner's, whatever the marker says"
mkdir -p "$T/or3/modules/m/bin"; git init -q "$T/or3"; printf 'w = common.overlay_root()\n' > "$T/or3/modules/m/bin/new"; : > "$T/or3/allow.txt"
check "$(python3 "$OR" "$T/or3" --allow "$T/or3/allow.txt" --name "$on" | cut -d: -f1)" "root modules/m/bin/new" \
  "  in a git checkout, a file not yet added is judged too"
printf 'root modules/m/bin/tool 4 — a stand-in\nroot modules/m/bin/tool 1 — twice\nmarker modules/m/hooks/new.py one — no count\n' > "$T/or/allow2.txt"
check "$(python3 "$OR" "$T/or" --allow "$T/or/allow2.txt" 2>&1 | grep -c 'listed twice\|not `<kind>\|stale line')" "3" \
  "  a line listed twice, one that does not read and a count above today's are each named"
check "$(python3 "$OR" "$T/or" --allow "$T/or/allow.txt" 2>&1 >/dev/null)" "overlay_refs: no overlay named here: the name kind is not checked" \
  "  no marker and no --name: the name kind is skipped with one line, never a pass that read it"
mkdir "$T/or/.helloworld" "$T/or/mkdir"; printf '\n\n' > "$T/or/mkblank"; printf '\377\376/x\n' > "$T/or/mkbad"; ln -s "$T/or/none" "$T/or/mkdead"
check "$(for k in mkdir mkblank mkbad mkdead; do python3 "$OR" "$T/or" --allow "$T/or/allow.txt" --marker "$T/or/$k" >/dev/null 2>&1; printf '%s ' $?; done)" "2 2 2 2 " \
  "  a marker that is a folder, blank, undecodable or a dangling link: exit 2, never read as no overlay"
printf '\377\376\n' > "$T/or/allow3.txt"
check "$(python3 "$OR" "$T/or" --allow "$T/or/allow3.txt" --name "$on" 2>/dev/null; echo "rc=$?")" "rc=2" "  an allow-list that does not read: exit 2"

echo "common.launcher_bin and common.launcher_repo (coding-scope S2)"
mkdir -p "$T/lb-cfg/regatta" "$T/lb-cfg/wharf-runs" "$T/lb-src"
printf 'owner\n' > "$T/lb-cfg/regatta/owner"; printf 'g\n' > "$T/lb-cfg/regatta/guarded"
: > "$T/lb-cfg/regatta/orca-deny"; printf '%s/logs\n' "$T" > "$T/lb-cfg/regatta/log-dir"; printf '%s/proj\n' "$T" > "$T/lb-cfg/regatta/projects"
cat > "$T/lb-src/claude-host.c" <<'CFILE'
/* comment: /srv/projects/comment-only/bin/dispatch */
// line comment: /srv/projects/line-only/bin/dispatch
static const char *fmt1 = "%s/projects/layer-box/bin/%s";
static const char *fmt2 = "%s/projects/layer-box/bin/rc-hosts";
static const char *fmt3 = "must live under projects/layer-box/bin\n";
static const char *errf = "bad: projects/%s/bin";
static const char quote = '"';
CFILE
cat > "$T/lb-src/ambig.c" <<'CFILE'
static const char *a = "%s/projects/one/bin/%s";
static const char *b = "%s/projects/two/bin/%s";
CFILE
cat > "$T/lb-check.py" <<'PY'
import os, sys
sys.path.insert(0, sys.argv[1])
import common
print("none:", common.launcher_bin())
(common.CONFIG / "regatta/overlay").write_text("/srv/projects/old-layer\n")
print("fallback:", common.launcher_bin())
(common.CONFIG / "wharf-runs/launcher-bin").write_text("/srv/projects/old-layer/bin\n")
(common.CONFIG / "regatta/overlay").write_text("/srv/projects/regatta-overlay\n")
print("key:", common.launcher_bin())
print("repo:", common.launcher_repo(sys.argv[2]))
print("ambig:", common.launcher_repo(sys.argv[3]))
print("missing:", common.launcher_repo(sys.argv[3] + ".gone"))
PY
check "$(REGATTA_CONFIG="$T/lb-cfg" python3 "$T/lb-check.py" "$M/hooks" "$T/lb-src/claude-host.c" "$T/lb-src/ambig.c" | tr '\n' '|')" \
  "none: None|fallback: /srv/projects/old-layer/bin|key: /srv/projects/old-layer/bin|repo: layer-box|ambig: None|missing: None|" \
  "  launcher_bin reads wharf-runs/launcher-bin over regatta/overlay; launcher_repo parses C string literals only"

# 2026-10-25: a block of test_helm.sh run in a shell whose HOME was the real one emptied the build
# Mac's run records. A suite's recursive or glob delete under HOME goes
# through its rm_own, which deletes only under the suite's own $T and is absent from a block run outside.
echo "a suite deletes under HOME only through its rm_own (F2)"
# (this file holds the lint's own fixture below, so it is not scanned)
out=$(find "$ROOT/modules" -path '*/tests/*' -name '*.sh' ! -path "$M/tests/check.sh" -print0 | xargs -0 python3 "$M/tests/home_rm.py" | sed "s#$ROOT/##")
check "$out" "" "  no suite's recursive or glob delete names a path under HOME (else: <file>:<line>, to go through rm_own)"
if [ -x /bin/bash ] && [ "$(uname)" = Darwin ]; then
  # macOS's bash 3.2 cannot parse an unpaired apostrophe in a quoted heredoc inside "$(…)": the suite then ends early,
  # its later cases never run (AGENTS.md's trap; hit three times, the last in fence.sh, the council's landing review)
  echo "every suite parses under macOS's /bin/bash 3.2"
  out=$(find "$ROOT/modules" -path '*/tests/*' -name '*.sh' -print0 | xargs -0 -n1 /bin/bash -n 2>&1 | sed "s#$ROOT/##")
  check "$out" "" "  bash -n on every modules/*/tests/*.sh (else: the file and line it stops at)"
fi
hv='$HOME' tl='~'   # the fixture's home paths, spelled apart: the publish gate refuses them whole
printf 'R="%s/Library/Logs/x"\nrm -rf "$R"\nrm -fr %s/y\nrm_own "$R"\nrm -rf "$T/z"\n# rm -rf "%s"\n' "$hv" "$tl" "$hv" > "$T/hr.sh"
check "$(python3 "$M/tests/home_rm.py" "$T/hr.sh" | sed "s#$T/##" | tr '\n' ';')" "hr.sh:2: rm -rf \"\$R\";hr.sh:3: rm -fr $tl/y;" \
  "  the lint: a variable from HOME and a tilde path flagged; rm_own, \$T and a comment not"
# the shapes the landing review found missed: a variable built from another, the flag later in the run, a
# glob, find -delete, a backslash continuation; a single named file, a \${X:?} and a quoted case are not
printf 'P="%s/p"; Q="$P/q"\nrm -rf "$Q/x"\nrm -f -r "$P"\nrm -f "$P"/*.json\nfind "$P" -name y -delete\nrm -rf \\\n  "$Q"\nrm -f "${P:?}/one.json"\nx "rm -rf $P"\n' "$hv" > "$T/hr2.sh"
check "$(python3 "$M/tests/home_rm.py" "$T/hr2.sh" | sed "s#$T/##" | cut -d: -f2 | tr '\n' ' ')" "2 3 4 5 6 " \
  "  …and through a second variable, a later -r, a glob, find -delete and a continued line; not one named file"
defs=$(grep -rh --include='*.sh' '^rm_own() ' "$ROOT/modules" /dev/null < /dev/null | sort -u)
check "$(printf '%s' "$defs" | grep -c '^rm_own() ')" "1" "  every suite's rm_own is the same line"
mkdir -p "$T/own/in" "$T/away"; touch "$T/away/keep" "$T/own/keep"
check "$( (eval "$defs"; T="$T/own"; rm_own "$T/in" && echo deleted; rm_own "$T/../away/keep" 2>/dev/null || echo refused-dots
          rm_own "$T/../away" 2>/dev/null || echo refused-outside) | tr '\n' ' ')" "deleted refused-dots refused-outside " \
  "  rm_own deletes under its \$T and refuses a path outside it or climbing out"
o="$T"; ( eval "$defs"; T=; rm_own "$o/own/keep" ) 2>/dev/null; r=$?
check "$([ "$r" -ne 0 ] && echo refused)|$(ls "$T/own")|$(ls "$T/away")" "refused|keep|keep" \
  "  …and with \$T empty (a block run outside its suite) it deletes nothing"
check "$( (eval "$defs"; T="$T/own"; rm_own "$T//" 2>/dev/null || echo refused-double) )|$(ls "$T/own")" "refused-double|keep" \
  "  …nor \$T itself, spelled with a double slash"

# 2026-11-12: test_vendor.py, run by itself as a node's agy builder, took that login's live config dir from its
# caller and left wharf-runs/features reading `laptop:codex` and wharf-runs/only `codex`; the host claimed no agy
# build for about 31 h (builder-config-leak). A suite makes its own config dir, or refuses one outside its temp root.
echo "a suite writes wharf-runs/ keys only into a config dir of its own (builder-config-leak)"
out=$(find "$ROOT/modules" -path '*/tests/*' \( -name '*.sh' -o -name '*.py' \) -type f ! -path "$M/tests/check.sh" -print0 \
      | xargs -0 python3 "$M/tests/own_config.py" lint | sed "s#$ROOT/##")
check "$out" "" "  no suite writes a wharf-runs/ key into a config dir it never makes (else: <file>: why)"
mkdir -p "$T/oc"
printf 'printf x > "$REGATTA_CONFIG/wharf-runs/only"\n' > "$T/oc/a.sh"
printf 'export HOME="$T/h" REGATTA_CONFIG="$T/config"\nprintf x > "$REGATTA_CONFIG/wharf-runs/only"\n' > "$T/oc/b.sh"
printf 'REGATTA_CONFIG="$T/c" dispatch --cap\nprintf x > "${REGATTA_CONFIG}/wharf-runs/only"\n' > "$T/oc/c.sh"
printf '. ./config_fixture.sh; fixture_config "$T/config"\nprintf x > "$REGATTA_CONFIG"/wharf-runs/only\n' > "$T/oc/d.sh"
printf 'import os\np = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs" / "only"\n' > "$T/oc/e.py"
printf 'import os\nown_config.own(T, "x.sh")\np = Path(os.environ.get("REGATTA_CONFIG")) / "wharf-runs/only"\n' > "$T/oc/f.py"
printf 'REGATTA_CONFIG="$T/c"\nprintf x > "$REGATTA_CONFIG/wharf-runs/only"\n' > "$T/oc/g.sh"
ln -s "$T/oc/no-such" "$T/oc/h.sh"
check "$(python3 "$M/tests/own_config.py" lint "$T"/oc/*.sh "$T"/oc/*.py | sed "s#$T/oc/##; s#:.*##" | tr '\n' ' ')" "a.sh c.sh g.sh h.sh e.py " \
  "  the lint: a write into a handed dir, a one-command prefix, an unexported assignment, an unreadable file and a python read flagged; an export, a fixture and the guard not"
cp "$T/oc/e.py" "$T/oc/overlay_refs.py"
check "$(python3 "$M/tests/own_config.py" lint "$M/tests/overlay_refs.py" "$T/oc/overlay_refs.py" | sed "s#$T/oc/##; s#:.*##")" "overlay_refs.py" \
  "  …and only the sibling read-only linter overlay_refs.py is skipped, never another file of that name"
rm -f "$T/oc/overlay_refs.py"
# every python suite that takes its config dir from its caller, run by itself with a live-looking dir outside its
# temp root: refused (exit 2) before its first write, the dir as it was
mkdir -p "$T/oc/live/wharf-runs"; printf 'node-x-antigravity:agy\n' > "$T/oc/live/wharf-runs/features"
find "$ROOT/modules" -path '*/tests/*' -name '*.py' -type f -print0 | xargs -0 python3 "$M/tests/own_config.py" inherits > "$T/oc/inherits"
while IFS= read -r f; do
  fr=${f#"$ROOT/"}
  out=$(REGATTA_CONFIG="$T/oc/live" HOME="$T/oc/h" CODEX_HOME="$T/oc/codex" python3 "$f" "$T/oc/arg" "$T/oc/root" "$T/oc/arg" 2>&1); r=$?
  check "$r|$(printf '%s' "$out" | grep -c 'refused — REGATTA_CONFIG=')|$(cd "$T/oc/live" && find . -type f | tr '\n' ' ')" \
        "2|1|./wharf-runs/features " "  $fr, run by itself with a live config dir: refused, nothing written"
done < "$T/oc/inherits"
for s in wharf-runs/tests/test_vendor.py wharf-runs/tests/test_queue_keeps.py plumb/tests/trim_argon.py; do
  case "$s:$([ -f "$ROOT/modules/$s" ] && echo here)" in
    plumb/*:) echo "  --   $s is not in this checkout (private)";;
    *) check "$(grep -cx "$ROOT/modules/$s" "$T/oc/inherits")" "1" "  …$s is among them";;
  esac
done
# …and lets each runner's own layout through: a change to own_config.py alone runs only this suite (check_scope reads a
# tests/ change as its module's own), so the roots test_vendor.sh, test_queue.sh and trim.sh make are judged here
OC1=$(mktemp -d "${TMPDIR:-/tmp}/oc-vendor.XXXXXX"); OC2=$(mktemp -d)   # outside $T, so the EXIT trap names them too
for r in "$OC1" "$OC2" "$T/oc/nested"; do
  mkdir -p "$r"; rr=$(cd "$r" && pwd -P)
  check "$(HOME="$r/home" REGATTA_CONFIG="$r/config" CODEX_HOME="$r/codex" python3 -c 'import sys; sys.path.insert(0, sys.argv[1])
import own_config as o; o.own(sys.argv[2], "x.sh", extra=("CODEX_HOME",)); o.own(sys.argv[3], "x.sh"); print("passed")' "$M/tests" "$r" "$rr" 2>&1)" \
        "passed" "  the guard lets a runner's own layout through (root $r, HOME, REGATTA_CONFIG and CODEX_HOME inside it)"
  case "$r" in "$T"/*) ;; *) rm -rf "$r";; esac
done
check "$(python3 -c 'import os, sys; sys.path.insert(0, sys.argv[1]); import own_config as o
h = o.real_home(); ok = {"REGATTA_CONFIG": h + "/x/c", "HOME": h + "/x/h"}
print(len(o.problems("/", ok)), len(o.problems(os.path.dirname(h), ok)), len(o.problems(h + "/.config/regatta/t", ok)),
      len(o.problems(h + "/.config", ok)), o.problems(h + "/x", ok), len(o.problems(h + "/x", {"HOME": h + "/x/h"})),
      len(o.problems(h + "/x", dict(ok, HOME=h + "/y"))), len(o.problems(h + "/x", dict(ok, CODEX_HOME=h + "/y"), o.NAMES + ("CODEX_HOME",))))
o.real_home = lambda: None   # a uid with no passwd entry: the names alone judge
print(o.problems(h + "/x", ok), len(o.problems(h + "/x", dict(ok, HOME=h + "/y"))), len(o.problems("/", ok)))' "$M/tests" | tr '\n' ' ')" "1 1 1 1 [] 1 1 1 [] 1 1 " \
  "  the guard: a root of /, one holding the login's home, inside or holding its live config refused; an unset name, HOME or CODEX_HOME outside refused; with no passwd entry the names judge"
# a root spelled in another case is the same folder on a case-insensitive volume (a Mac's default): still refused
cased=$(python3 -c 'import os, sys; sys.path.insert(0, sys.argv[1]); import own_config as o
h = o.real_home(); u = h.swapcase()
if h is None or not os.path.isdir(u) or os.path.realpath(u) == h: print("case-sensitive")
else: print(len(o.problems(u, {"REGATTA_CONFIG": u + "/.config/regatta", "HOME": u + "/fake"})))' "$M/tests")
case "$cased" in case-sensitive) echo "  --   this volume is case-sensitive: the case-spelling case does not apply";;
  *) check "$cased" "1" "  the guard: a root naming this login's home in another case is refused";; esac

# 2026-11-15: three runs of test_helm.sh's S7 block, extracted and run outside the suite, appended its
# `yardhost:yard-alias` to a node login's live wharf-runs/ssh (builder-config-leak). A suite's write into its
# config dir goes through cfg_own, which refuses a REGATTA_CONFIG outside the suite's own $T and is absent from a block
# run outside, as rm_own is for deletes (suite-config-writes).
echo "a suite writes into its config dir only through its cfg_own (suite-config-writes)"
out=$(find "$ROOT/modules" -path '*/tests/*' -name '*.sh' -type f -print0 \
      | xargs -0 python3 "$M/tests/own_config.py" writes 2>&1 | sed "s#$ROOT/##")
check "$out" "" "  no suite writes into \$REGATTA_CONFIG (or a variable built from it) but through cfg_own (else: <file>:<line>)"
defs=$(grep -rh --include='*.sh' '^cfg_own() ' "$ROOT/modules" /dev/null < /dev/null | sort -u)
check "$(printf '%s\n' "$defs" | grep -c '^cfg_own() ')|$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import own_config; print(own_config.CFG_OWN == sys.argv[2])' "$M/tests" "$defs")" "1|True" \
  "  every suite's cfg_own is the same line, own_config.py's"
mkdir -p "$T/cw"; printf '%s\n' "$defs" > "$T/cw/config_fixture.sh"
cat > "$T/cw/w.sh" <<'EOF'
. "$(dirname "$0")/config_fixture.sh"
printf 'x\n' > "$REGATTA_CONFIG/wharf-runs/ssh"
echo y >> "${REGATTA_CONFIG}/wharf-runs/ssh" 2>&1
mkdir -p "$REGATTA_CONFIG"/a "$T/b"
cp "$T/src" "$REGATTA_CONFIG/a/b"
K="$REGATTA_CONFIG/k"; echo > "$K"
C="$REGATTA_CONFIG"; D="$C/x"; rm -f "$D"
printf 'z' | tee -a "$REGATTA_CONFIG/log" >/dev/null
sed -i.bak 's/a/b/' "$REGATTA_CONFIG/f"
out=$(echo x > "$REGATTA_CONFIG/in-subst"; cat "$T/x")
touch \
  "$REGATTA_CONFIG/continued"
mv "$REGATTA_CONFIG/a" "$T/moved-away"
cp "$REGATTA_CONFIG/a" "$T/keep"; cat "$REGATTA_CONFIG/a" > "$T/read"
printf x > "$(cfg_own a)"; G="$(cfg_own k)"; echo > "$G"; mkdir -p "$(cfg_own)"/{c,d}
# echo > "$REGATTA_CONFIG/a"
cat > "$T/stub" <<'STUB'
echo x > "$REGATTA_CONFIG/a"
STUB
check "$(cat "$T/x")" "x > $REGATTA_CONFIG/a" "a quoted case"
sh -c 'echo x > "$REGATTA_CONFIG/a"'; REGATTA_CONFIG="$T/c" tool > "$T/out" 2>&1
EOF
check "$(python3 "$M/tests/own_config.py" writes "$T/cw/w.sh" | sed "s#$T/cw/##" | cut -d: -f2 | tr '\n' ' ')" "2 3 4 5 6 7 8 9 10 11 13 " \
  "  the lint: a redirect, a tee, mkdir, cp's target, rm and sed -i, through a variable or two, in \$( ), a continued line and mv's source flagged; a read, cfg_own, a comment, a heredoc, quotes not"
printf 'mkdir -p "$(cfg_own a)"\n' > "$T/cw/nodef.sh"
mkdir -p "$T/cw/bare"; printf 'fixture_config() { :; }\n' > "$T/cw/bare/config_fixture.sh"
printf '. "$(dirname "$0")/config_fixture.sh"\nmkdir -p "$(cfg_own a)"\n' > "$T/cw/bare/f.sh"
check "$(python3 "$M/tests/own_config.py" writes "$T/cw/nodef.sh" "$T/cw/bare/f.sh" | sed "s#$T/cw/##" | tr '\n' ';')" \
  "nodef.sh:1: calls cfg_own and never defines it (own_config.CFG_OWN, or a config_fixture.sh that does);bare/f.sh:2: calls cfg_own and never defines it (own_config.CFG_OWN, or a config_fixture.sh that does);" \
  "  …and a suite that calls cfg_own without its line, or sources a fixture beside it that lacks it"
# the shapes a review found hid a later write: a here-string, a shift in \$(( )), <<\EOF with an apostrophe, a
# \$( ) argument before the target; and an unreadable suite beside a hit is a hit of its own, never an empty list
cat > "$T/cw/lx.sh" <<'EOF'
. "$(dirname "$0")/config_fixture.sh"
read -r x <<< foo
n=$((1<<n))
cat > "$T/q" <<\Q
it's
Q
mkdir -p "$(cfg_own a)" "$REGATTA_CONFIG/b"
cp $(echo src) "$REGATTA_CONFIG/c"
(( n = 1<<n ))
echo x >| "$REGATTA_CONFIG/d"
exec 3<> "$REGATTA_CONFIG/e"
cp "$T/a" "$REGATTA_CONFIG/k1" 2>/dev/null
cp "$T/a" "$REGATTA_CONFIG/k2" < /dev/null
ln -sf "$T/a" "$REGATTA_CONFIG/k3" >/dev/null 2>&1 || true
echo a >& "$REGATTA_CONFIG/r5"
x=${y:-'}'}
x=`mkdir -p "$REGATTA_CONFIG/b"`
cat < "$REGATTA_CONFIG/read" 2>&1 >&2
EOF
: > "$T/cw/locked.sh"; chmod 000 "$T/cw/locked.sh"
lx=$(python3 "$M/tests/own_config.py" writes "$T/cw/lx.sh" "$T/cw/locked.sh" 2>&1 | sed "s#$T/cw/##" | cut -d: -f1,2 | tr '\n' ' ')
chmod 644 "$T/cw/locked.sh"
case "$lx" in *"locked.sh:0"*) lk=1;; *) lk=0;; esac
[ "$(id -u)" = 0 ] && lk=1   # root reads a mode-000 file
check "$(printf '%s' "$lx" | sed 's/locked.sh:0 //')|$lk" "lx.sh:7 lx.sh:8 lx.sh:10 lx.sh:11 lx.sh:12 lx.sh:13 lx.sh:14 lx.sh:15 lx.sh:17 |1" \
  "  …past a here-string, a shift (in \$(( )) or a bare (( ))), a <<\\EOF body, a \$( ) argument and a quoted } in \${ }; >|, <>, >&file, a backtick's command and cp's target before a redirect are writes; an unreadable suite is a hit"
# the helper itself: the path under its $T, else a line on stderr, exit 1 and a path no write can take, root's included
# this login's home as cfg_own spells it (~user, passwd's pw_dir unresolved): a realpath would not match a home through a link
mkdir -p "$T/cw/t"; rh=$(u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u"; case "$h" in ("~"*) ;; (*) printf '%s' "$h";; esac;; esac)
co() { ( eval "$defs"; T=$1 REGATTA_CONFIG=$2; shift 2; o=$(cfg_own "$@" 2>"$CW_ERR"); echo "$?:$o:$(grep -c '^cfg_own: refused' "$CW_ERR")" ); }
CW_ERR="$T/cw/err"
check "$(co "$T/cw/t" "$T/cw/t/config" wharf-runs/ssh)" "0:$T/cw/t/config/wharf-runs/ssh:0" "  cfg_own: a key under the suite's own \$T"
check "$(co "$T/cw/t" "$T/cw/t/config")" "0:$T/cw/t/config:0" "  …and the dir itself"
for bad in "$T/cw/t|$T/cw/live|k" "|$T/cw/t/config|k" "/|/config|k" "$T/cw/t|$T/cw/t|k" "$T/cw/t|$T/cw/t//c|k" \
           "$T/cw/t|$T/cw/t/c|../../live/k" "$T/cw/t|$T/cw/t/c|/k" "$T/cw/nope|$T/cw/nope/c|k"; do
  IFS='|' read -r bt bc br <<< "$bad"
  check "$(co "$bt" "$bc" "$br")" "1:/dev/null/refused:1" "  cfg_own refuses T [$bt], REGATTA_CONFIG [$bc], key [$br]"
done
if [ -n "$rh" ] && [ "$(dirname "$rh")" != / ]; then
  check "$(co "$(dirname "$rh")" "$(dirname "$rh")/x/config" k)" "1:/dev/null/refused:1" "  …and a \$T that holds this login's own home"
fi
if [ -n "$rh" ] && [ -d "$rh/.config" ]; then
  check "$(co "$rh/.config" "$rh/.config/regatta" k)" "1:/dev/null/refused:1" "  …and a \$T that holds its live config dir, not its home"
fi
check "$( (id() { return 1; }; HOME="$T/cw/t/home" co "$T/cw/t" "$T/cw/t/config" k) )" "0:$T/cw/t/config/k:0" \
  "  …and with no user name (a uid with no passwd entry) the names alone judge, HOME under \$T or not"
check "$( (id() { [ "${1-}" = -un ] && echo "acct x; touch $T/cw/pwned" || command id "$@"; }; co "$T/cw/t" "$T/cw/t/config" k); [ -e "$T/cw/pwned" ] && echo " ran")" \
  "0:$T/cw/t/config/k:0" "  …and a user name that is no plain name is never run as code (the names alone judge)"
( : > /dev/null/refused/k ) 2>/dev/null; check "$?" "1" "  a write under /dev/null/refused fails"
# the case the leak was: test_helm.sh's S7 block, extracted and run in a shell whose REGATTA_CONFIG is a login's live dir
S7B=$(sed -n '/^echo "helm send (skipper-resilience S7)/,/^LP="\$S7\/plans"/{p;/^LP=/q;}' "$ROOT/modules/helm/tests/test_helm.sh")
check "$(printf '%s\n' "$S7B" | grep -c 'cfg_own wharf-runs/ssh')" "1" "  test_helm.sh's S7 block still writes its yard alias (else: the cases below read another block)"
s7run() {   # <T> <REGATTA_CONFIG> [define]: the block in a fresh bash, HOME a scratch one; the live file's lines after
  mkdir -p "$2/wharf-runs" "$T/cw/s7home"; printf 'buildbox:real-alias\n' > "$2/wharf-runs/ssh"
  { [ -n "${3:-}" ] && printf '%s\n' "$defs"; printf 'T=%q\n%s\n' "$1" "$S7B"; } > "$T/cw/s7.sh"
  env -i PATH="$PATH" HOME="$T/cw/s7home" REGATTA_CONFIG="$2" bash "$T/cw/s7.sh" > "$T/cw/s7.out" 2>&1
  tr '\n' ' ' < "$2/wharf-runs/ssh"
}
mkdir -p "$T/cw/sess"
# whether the block met cfg_own, not how often: since c4bfd7b7 (every suite's config dir through cfg_own) it calls it twice
check "$(s7run "$T/cw/sess" "$T/cw/live7")|$(grep -q 'cfg_own: command not found' "$T/cw/s7.out" && echo 1 || echo 0)" "buildbox:real-alias |1" \
  "  S7's block run outside the suite, its live-looking config dir outside the session's \$T: nothing written"
check "$(s7run "$T/cw/sess" "$T/cw/live7" define)|$(grep -q '^cfg_own: refused wharf-runs/ssh' "$T/cw/s7.out" && echo 1 || echo 0)" "buildbox:real-alias |1" \
  "  …nor with the suite's cfg_own defined: refused"
check "$(s7run "$T/cw/sess" "$T/cw/sess/config" define)" "buildbox:real-alias yardhost:yard-alias " \
  "  …and with its config dir under \$T, as inside the suite, the line is written"
for fx in helm wharf-runs; do   # a pasted fixture line with no T: refused, and REGATTA_CONFIG left naming no dir, never the caller's
  check "$(env -u T REGATTA_CONFIG="$T/cw/live7" bash -c '. "$1"; fixture_config "$T/config"; echo "$?|$REGATTA_CONFIG"' _ "$ROOT/modules/$fx/tests/config_fixture.sh" 2>/dev/null)|$(ls "$T/cw/live7" | tr '\n' ' ')" \
    "1|/dev/null/refused|wharf-runs " "  $fx's fixture_config pasted without its T: refused, REGATTA_CONFIG names no dir, the live one untouched"
done

echo "TODO.md: this repo's items and their citations (wharf's todo-md lint; todo-ids, 2026-10-31)"
# The core's suite runs on any change under modules/ and on a root Markdown file (wharf-runs' check scope),
# so TODO.md and the code citing its items are judged here. A docs-only branch reaches no suite: the check
# line's own `todo-md lint` command judges it on the Macs.
if [ -f "$ROOT/modules/wharf/bin/todo-md" ]; then
  # --base: an item done on main that a union merge brought back fails too (when the ref is there)
  b=; git -C "$ROOT" rev-parse -q --verify origin/main >/dev/null 2>&1 && b="--base origin/main"
  out=$(python3 "$ROOT/modules/wharf/bin/todo-md" lint "$ROOT" $b 2>&1); r=$?
  check "$r" 0 "todo-md lint: every item has an id, every citation names one ($(echo "$out" | tail -1))"
  [ "$r" -eq 0 ] || echo "$out" | grep FAIL
  # a branch that grows a list over its cap: said in the log, never failed (ev26-todo-stale)
  echo "$out" | grep '^  NOTE ' || :
else
  echo "  --   wharf absent: TODO.md not judged"
fi

echo "core finder parity: every lib/find_core.py and lib/core_path.py matches templates/find_core.py (code-quality S6)"
TPL="$M/templates/find_core.py"
check "$([ -f "$TPL" ] && echo yes || echo no)" "yes" "  the canonical template modules/regatta/templates/find_core.py exists"
fc_diff=""
fc_count=0
for fc in "$ROOT"/modules/*/lib/find_core.py "$ROOT"/modules/*/lib/core_path.py; do
  [ -f "$fc" ] || continue
  fc_count=$((fc_count + 1))
  cmp -s "$TPL" "$fc" || fc_diff="${fc_diff}${fc#"$ROOT/"} "
done
check "$fc_diff" "" "  all $fc_count find_core.py and core_path.py copies match templates/find_core.py byte-for-byte"
check "$([ "$fc_count" -ge 1 ] && echo yes || echo no)" "yes" "  at least one module copy checked"
# a differing copy is caught; helm_render.py's prepend compiles cleanly; --suite-lib resolves suite.sh
mkdir -p "$T/fc/m/lib"; cp "$TPL" "$T/fc/m/lib/find_core.py"; printf '# drift\n' >> "$T/fc/m/lib/find_core.py"
check "$(cmp -s "$TPL" "$T/fc/m/lib/find_core.py" && echo same || echo drift)" "drift" "  a differing copy is detected"
check "$(python3 - "$TPL" <<'PY'
import sys
src = "__file__ = '/peer/probe/lib/find_core.py'\n" + open(sys.argv[1]).read()
compile(src, "peer.py", "exec")
print("ok")
PY
)" "ok" "  templates/find_core.py compiles with a prepended __file__ (helm_render peer probe)"
python3 -I "$M/tests/core_finder.py" "$TPL"
check "$?" 0 "  core finder keeps accepted layouts, precedence, malformed registry handling and missing-core contracts"

echo "shared suite library: isolated plugin copy finds tests/lib/suite.sh (code-quality S6)"
# Copy one module alone (no modules/regatta beside it) and verify its suite still finds suite.sh via
# REGATTA_HOME, via REGATTA_CONFIG/home, and via installed_plugins.json, and exits 2 when no core is configured.
if [ -d "$ROOT/modules/atlas" ]; then
  ISO="$T/iso-mod"
  mkdir -p "$ISO"
  cp -R "$ROOT/modules/atlas" "$ISO/atlas"
  # 1. via REGATTA_HOME
  out=$(REGATTA_HOME="$ROOT" REGATTA_CONFIG="$T/iso-empty-cfg" CLAUDE_CONFIG_DIR="$T/iso-empty-cc" bash "$ISO/atlas/tests/routine.sh" 2>&1); rc=$?
  check "$rc" 0 "  isolated plugin copy finds suite.sh via REGATTA_HOME (atlas/tests/routine.sh)"
  # 2. via REGATTA_CONFIG/home
  mkdir -p "$T/iso-cfg-home"; printf '%s\n' "$ROOT" > "$T/iso-cfg-home/home"
  out=$(env -u REGATTA_HOME REGATTA_CONFIG="$T/iso-cfg-home" CLAUDE_CONFIG_DIR="$T/iso-empty-cc" bash "$ISO/atlas/tests/routine.sh" 2>&1); rc=$?
  check "$rc" 0 "  isolated plugin copy finds suite.sh via REGATTA_CONFIG/home"
  # 3. via installed_plugins.json (installPath pointing directly at modules/regatta)
  mkdir -p "$T/iso-cc/plugins"
  python3 -c 'import json, sys; json.dump({"plugins": {"regatta@regatta": [{"installPath": sys.argv[1]}]}}, open(sys.argv[2], "w"))' "$M" "$T/iso-cc/plugins/installed_plugins.json"
  out=$(env -u REGATTA_HOME REGATTA_CONFIG="$T/iso-empty-cfg" CLAUDE_CONFIG_DIR="$T/iso-cc" bash "$ISO/atlas/tests/routine.sh" 2>&1); rc=$?
  check "$rc" 0 "  isolated plugin copy finds suite.sh via installed_plugins.json"
  # 4. no core configured at all -> exits 2 cleanly
  out=$(env -u REGATTA_HOME REGATTA_CONFIG="$T/iso-empty-cfg" CLAUDE_CONFIG_DIR="$T/iso-empty-cc" HOME="$T/iso-empty-u" bash "$ISO/atlas/tests/routine.sh" 2>&1); rc=$?
  check "$rc" 2 "  isolated plugin copy with no core configured exits 2"
  # 5. wharf-runs config_fixture.sh sourced after suite.sh and env scrub (isolated copy): does not re-run core_path.py
  if [ -f "$ROOT/modules/wharf-runs/tests/config_fixture.sh" ]; then
    ISOW="$T/iso-wr/wharf-runs"
    mkdir -p "$ISOW/lib" "$ISOW/tests"
    cp "$ROOT/modules/wharf-runs/lib/core_path.py" "$ISOW/lib/"
    cp "$ROOT/modules/wharf-runs/tests/config_fixture.sh" "$ISOW/tests/"
    cat > "$ISOW/tests/probe.sh" <<'EOF'
#!/usr/bin/env bash
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
unset REGATTA_HOME CLAUDE_CONFIG_DIR
export HOME="$T/u" REGATTA_CONFIG="$T/empty"
. "$(dirname "$0")/config_fixture.sh"
type sedi >/dev/null 2>&1 && type dateat >/dev/null 2>&1 && echo ok
EOF
    out=$(REGATTA_HOME="$ROOT" REGATTA_CONFIG="$T/iso-empty-cfg" CLAUDE_CONFIG_DIR="$T/iso-empty-cc" bash "$ISOW/tests/probe.sh" 2>&1); rc=$?
    check "$rc:$out" "0:ok" "  isolated wharf-runs copy: config_fixture.sh skips core_path.py when suite.sh already sourced"
    out=$(env -u REGATTA_HOME REGATTA_CONFIG="$T/iso-cfg-home" CLAUDE_CONFIG_DIR="$T/iso-empty-cc" bash -c 'T=$(mktemp -d); trap '\''rm -rf "$T"'\'' EXIT; . "$1"; fixture_config "$T/config"; type dateat >/dev/null && echo ok' _ "$ISOW/tests/config_fixture.sh" 2>&1); rc=$?
    check "$rc:$out" "0:ok" "  isolated wharf-runs copy: config_fixture.sh finds suite.sh via REGATTA_CONFIG/home when sourced first"
  fi
else
  echo "  --   atlas absent: isolated plugin copy check uses a synthetic module"
  ISO="$T/iso-syn/mod"
  mkdir -p "$ISO/lib" "$ISO/tests"
  cp "$TPL" "$ISO/lib/find_core.py"
  cat > "$ISO/tests/s.sh" <<'EOF'
#!/usr/bin/env bash
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
fails=0; check 1 1 ok; [ "$fails" -eq 0 ]
EOF
  out=$(REGATTA_HOME="$ROOT" REGATTA_CONFIG="$T/iso-empty-cfg" CLAUDE_CONFIG_DIR="$T/iso-empty-cc" bash "$ISO/tests/s.sh" 2>&1); rc=$?
  check "$rc" 0 "  isolated synthetic module finds suite.sh via REGATTA_HOME"
fi
echo "shared suite library: a call whose arguments broke fails, never a bare ok (issue [keel-check-empty-ok])"
# Run in a child bash so the probe's own FAIL lines count there, not here.
printf 'x\n' > "$T/se-file"
out=$(bash -c 'fails=0; . "$1"; check a a "same"; check "" "" ""; check "" "" "empty both, described"; has "$2" "" "empty needle"; has "$2" x ""; has "$2" x "found"; check "" "" "x" "shifted"; has "$2" "" x "shifted"; echo "fails=$fails"' _ "$M/tests/lib/suite.sh" "$T/se-file" 2>&1)
check "$(printf '%s\n' "$out" | grep -c '^  ok ') $(printf '%s\n' "$out" | grep -c '^  FAIL') $(printf '%s\n' "$out" | tail -1)" "3 5 fails=5" "  check with no description, has with no needle or description, either with four words (a two-word expansion shifted them): FAIL; a described empty match still ok"
# a suite's own copy keeps the guard by starting with broke (issue [suite-local-helpers]); --first: (label, got, want)
out=$(bash -c 'fails=0; . "$1"; mine() { broke --first check "$@" && { fails=$((fails+1)); return; }; [ "$2" = "$3" ] && echo "  ok   $1"; }; mine "label" a a; mine "" a a; mine label a; check --first x "--first is data"; echo "fails=$fails"' _ "$M/tests/lib/suite.sh" 2>&1)
check "$(printf '%s\n' "$out" | grep -c '^  ok ') $(printf '%s\n' "$out" | grep -c '^  FAIL') $(printf '%s\n' "$out" | tail -1)" "1 3 fails=3" "  a suite's own copy through broke --first: an empty label and two words FAIL, counted its own way; a got of --first is data"
check "$(printf '%s\n' "$out" | grep -c 'FAIL (check: no description)') $(printf '%s\n' "$out" | grep -c 'FAIL (check: got 2 arguments, wants 3)') $(printf '%s\n' "$out" | grep -c 'FAIL --first is data: expected')" "1 1 1" "  each broken call's line names its rule"
echo "shared launcher sentinel: every module check runs under it and refuses real launcher writes (suite-job-guard)"
miss=""
for cs in "$ROOT"/modules/*/tests/check.sh; do
  grep -qE 'type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap .* \|\| exit 2' "$cs" || miss="$miss $(printf '%s' "$cs" | sed "s#$ROOT/##")"
done
check "$miss" "" "  every module's tests/check.sh fails closed under the shared launcher sentinel in modules/regatta/tests/lib/suite.sh"
mkdir -p "$T/ls-behind" "$T/ls-mod/tests"
for tool in launchctl systemctl systemd-run; do
  printf '#!/bin/sh\nprintf "%%s %%s\\n" "%s" "$*" >> "%s/ls-behind.calls"\necho "standin %s $*"\n' "$tool" "$T" "$tool" > "$T/ls-behind/$tool"
  chmod +x "$T/ls-behind/$tool"
done
cat > "$T/ls-mod/tests/check.sh" <<EOF
#!/usr/bin/env bash
set -u
_SL="$M/tests/lib/suite.sh"
[ -n "\$_SL" ] && [ -f "\$_SL" ] && . "\$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "synthetic's check" "\$0" \${1+"\$@"} || exit 2
case "\${1:-}" in
  read) launchctl print gui/501/probe; systemctl --user -p ActiveState --value show foo.service ;;
  read-cd) cd /tmp && launchctl print gui/501/rel-probe ;;
  leak-lc) launchctl bootstrap gui/501 /tmp/mod-leak.plist || true ;;
  leak-asuser) launchctl asuser 501 /bin/launchctl bootstrap gui/501 /tmp/x.plist || true ;;
  leak-sd) systemctl --user start mod-leak.service || true ;;
  leak-sd-flags)
    systemctl --user --kill-whom main kill foo.service || true
    systemctl --user --what show clean foo.timer || true
    systemctl --user daemon-reexec || true
    ;;
  leak-five) for _n in 1 2 3 4 5; do launchctl bootstrap gui/501 "/tmp/five-\$_n.plist" || true; done ;;
  leak-run) systemd-run --user /bin/true || true ;;
  leak-cd) cd /tmp && launchctl bootstrap gui/501 /tmp/rel-cd-leak.plist || true ;;
  normal-gc)
    (sleep 60; launchctl bootstrap gui/501 /tmp/after-normal.plist) </dev/null >/dev/null 2>&1 &
    echo "\$!" > "$T/ls-normal.pid"
    ;;
  body) echo BODY ;;
  tty-read) read -r _x || echo NO-TERMINAL ;;
  slow-clean)
    (trap 'trap "" TERM; sleep 4; : > "$T/ls-slow.done"; exit 0' TERM; : > "$T/ls-slow.ready"; while :; do sleep 0.1; done) &
    trap 'kill -TERM "\$!"; exit 143' TERM
    while :; do sleep 0.1; done
    ;;
  orphan)
    echo "\$\$" > "$T/ls-orphan.pid"
    sleep 60
    ;;
  gap)
    echo "\$\$" > "$T/ls-gap.pid"
    sleep 1; launchctl bootstrap gui/501 /tmp/gap.plist
    sleep 60
    ;;
  term-double)
    trap '' TERM
    : > "$T/ls-double.ready"
    sleep 30
    ;;
  trap-int)
    trap 'kill "\${_sp:-}" 2>/dev/null || true; echo TRAPPED-INT > "$T/ls-int.log"; exit 130' INT
    sleep 10 &
    _sp=\$!
    : > "$T/ls-int.ready"
    wait "\$_sp"
    ;;
  term-gc)
    (sleep 0.5; launchctl bootstrap gui/501 /tmp/after-term.plist) &
    : > "$T/ls-term.ready"
    sleep 10
    ;;
  term-stubborn)
    (trap '' TERM; : > "$T/ls-stubborn.ready"; sleep 10; launchctl bootstrap gui/501 /tmp/after-stubborn.plist) &
    echo "\$!" > "$T/ls-stubborn.pid"
    sleep 10
    ;;
esac
EOF
ls_path=""; _oifs="$IFS"; IFS=:
for _d in $PATH; do [ -n "${_LAUNCHER_SENTINEL:-}" ] && [ "$_d" = "$_LAUNCHER_SENTINEL/bin" ] && continue; ls_path="${ls_path:+$ls_path:}$_d"; done
IFS="$_oifs"
rm -f "$T/ls-behind.calls"
out=$(env -u _LAUNCHER_SENTINEL PATH="$T/ls-behind:$ls_path" bash "$T/ls-mod/tests/check.sh" read 2>&1); rc=$?
check "$rc:$(grep -c '^launchctl print gui/501/probe$' "$T/ls-behind.calls" 2>/dev/null || echo 0):$(grep -c '^systemctl --user -p ActiveState --value show foo.service$' "$T/ls-behind.calls" 2>/dev/null || echo 0)" "0:1:1" "  module check road: read verbs pass through to the launcher behind the sentinel"
rm -f "$T/ls-behind.calls"
out=$(env -u _LAUNCHER_SENTINEL PATH="$T/ls-behind:$ls_path" bash "$T/ls-mod/tests/check.sh" leak-lc 2>&1); rc=$?
check "$rc:$([ -f "$T/ls-behind.calls" ] && echo reached || echo clean)" "1:clean" "  module check road: unstubbed launchctl bootstrap fails and never reaches the stand-in behind the sentinel"
check "$(printf '%s\n' "$out" | grep -c 'launchctl bootstrap gui/501 /tmp/mod-leak.plist')" "1" "  …and names the refused launchctl bootstrap call"
rm -f "$T/ls-behind.calls"
out=$(env -u _LAUNCHER_SENTINEL PATH="$T/ls-behind:$ls_path" bash "$T/ls-mod/tests/check.sh" leak-asuser 2>&1); rc=$?
check "$rc:$([ -f "$T/ls-behind.calls" ] && echo reached || echo clean):$(printf '%s\n' "$out" | grep -c 'launchctl asuser 501')" "1:clean:1" "  module check road: unlisted launchctl verb (asuser) fails closed without reaching the stand-in"
rm -f "$T/ls-behind.calls"
out=$(env -u _LAUNCHER_SENTINEL PATH="$T/ls-behind:$ls_path" bash "$T/ls-mod/tests/check.sh" leak-sd 2>&1); rc=$?
check "$rc:$([ -f "$T/ls-behind.calls" ] && echo reached || echo clean):$(printf '%s\n' "$out" | grep -c 'systemctl --user start mod-leak.service')" "1:clean:1" "  module check road: unstubbed systemctl --user start fails naming the call without reaching the stand-in"
rm -f "$T/ls-behind.calls"
out=$(env -u _LAUNCHER_SENTINEL PATH="$T/ls-behind:$ls_path" bash "$T/ls-mod/tests/check.sh" leak-sd-flags 2>&1); rc=$?
check "$rc:$([ -f "$T/ls-behind.calls" ] && echo reached || echo clean):$(printf '%s\n' "$out" | grep -c '^    systemctl --user ')" "1:clean:3" "  module check road: systemctl --kill-whom, --what and daemon-reexec all fail closed without reaching the stand-in"
rm -f "$T/ls-behind.calls"
out=$(env -u _LAUNCHER_SENTINEL PATH="$T/ls-behind:$ls_path" bash "$T/ls-mod/tests/check.sh" leak-run 2>&1); rc=$?
check "$rc:$([ -f "$T/ls-behind.calls" ] && echo reached || echo clean):$(printf '%s\n' "$out" | grep -c 'systemd-run --user /bin/true')" "1:clean:1" "  module check road: unstubbed systemd-run fails naming the call without reaching the stand-in"
rm -f "$T/ls-behind.calls"
out=$(env -u _LAUNCHER_SENTINEL PATH="$T/ls-behind:$ls_path" bash "$T/ls-mod/tests/check.sh" leak-five 2>&1); rc=$?
check "$rc:$([ -f "$T/ls-behind.calls" ] && echo reached || echo clean):$(printf '%s\n' "$out" | tail -1)" \
  "1:clean:  FAIL synthetic's check: 5 calls to the real launcher refused, the first: launchctl bootstrap gui/501 /tmp/five-1.plist" \
  "  several refused calls end on one line that counts them and names the first"
mkdir -p "$T/ls-reltmp"
rm -f "$T/ls-behind.calls"
out=$(cd "$T" && env -u _LAUNCHER_SENTINEL TMPDIR=ls-reltmp PATH="$T/ls-behind:$ls_path" bash "$T/ls-mod/tests/check.sh" leak-cd 2>&1); rc=$?
check "$rc:$([ -f "$T/ls-behind.calls" ] && echo reached || echo clean):$(printf '%s\n' "$out" | grep -c 'launchctl bootstrap gui/501 /tmp/rel-cd-leak.plist'):$(ls -A "$T/ls-reltmp" | wc -l | tr -d ' ')" "1:clean:1:0" \
  "  relative TMPDIR canonicalizes sentinel dir so cd cannot bypass it and cleanup removes it"
# Relative PATH entries canonicalize the wrapped real binary so read verbs survive cd;
# caller-defined shell functions are skipped by type -P so the wrapper never self-exec loops.
mkdir -p "$T/ls-relpath/relbin"
cp "$T/ls-behind/launchctl" "$T/ls-relpath/relbin/launchctl"
rm -f "$T/ls-behind.calls"
out=$(cd "$T/ls-relpath" && env -u _LAUNCHER_SENTINEL CDPATH=/tmp PATH="relbin:$ls_path" bash "$T/ls-mod/tests/check.sh" read-cd 2>&1); rc=$?
check "$rc:$(grep -c '^launchctl print gui/501/rel-probe$' "$T/ls-behind.calls" 2>/dev/null || echo 0)" "0:1" \
  "  relative PATH entry is canonicalized so read verbs survive cd"
rm -f "$T/ls-behind.calls"
fn_res=$(python3 -c '
import os, shutil, subprocess, sys
suite_lib, tdir, behind, clean_path = sys.argv[1:5]
bash_bin = shutil.which("bash", path=clean_path) or "/bin/bash"
util_dir = os.path.join(tdir, "ls-fn-utils")
os.makedirs(util_dir, exist_ok=True)
for cmd in ("mkdir", "chmod", "dirname", "basename"):
    p = shutil.which(cmd, path=clean_path)
    if p and not os.path.exists(os.path.join(util_dir, cmd)):
        os.symlink(p, os.path.join(util_dir, cmd))
s1 = os.path.join(tdir, "ls-fn-none")
r1 = subprocess.run(
    [bash_bin, "-c", "set -u; . \"$1\"; launchctl() { echo fn; }; launcher_sentinel_init \"$2\" fn-none", "_", suite_lib, s1],
    env=dict(os.environ, PATH=util_dir), capture_output=True, text=True, timeout=5,
)
none_ok = (r1.returncode == 0 and not os.path.exists(os.path.join(s1, "bin", "launchctl")))
s2 = os.path.join(tdir, "ls-fn-real")
r2 = subprocess.run(
    [bash_bin, "-c", "set -u; . \"$1\"; launchctl() { echo fn; }; launcher_sentinel_init \"$2\" fn-real; PATH=\"$LAUNCHER_SENTINEL_BIN:$PATH\" \"$LAUNCHER_SENTINEL_BIN/launchctl\" print gui/501/fn-probe", "_", suite_lib, s2],
    env=dict(os.environ, PATH=behind + ":" + clean_path), capture_output=True, text=True, timeout=5,
)
real_ok = (r2.returncode == 0 and "standin launchctl print gui/501/fn-probe" in r2.stdout)
print(f"{int(none_ok)}:{int(real_ok)}")
' "$M/tests/lib/suite.sh" "$T" "$T/ls-behind" "$ls_path" 2>&1)
check "$fn_res:$(grep -c '^launchctl print gui/501/fn-probe$' "$T/ls-behind.calls" 2>/dev/null || echo 0)" "1:1:1" \
  "  caller-defined launcher shell functions are skipped by type -P without self-exec loops"
mkdir -p "$T/ls-tmp"
printf '%s\n' "$M/tests/lib/suite.sh" > "$T/ls-lib"
sig_res=$(python3 -c '
import os, signal, subprocess, sys, time
scr, tdir, tlog, blog, path, base, behind = sys.argv[1:8]
env = dict(os.environ, TMPDIR=tdir, PATH=path)
env.pop("_LAUNCHER_SENTINEL", None)
def reset_sig():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGQUIT, signal.SIG_DFL)
def wait_file(f, non_empty=False, deadline=5.0):
    end = time.monotonic() + deadline
    while time.monotonic() < end:
        if os.path.exists(f) and (not non_empty or os.path.getsize(f) > 0):
            return True
        time.sleep(0.02)
    return False
def pid_gone(pid):
    r = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, errors="replace")
    st = r.stdout.strip()
    return not st or st.startswith(("Z", "X"))
def live_matching(needle, exclude=()):
    r = subprocess.run(["ps", "-A", "-o", "pid=,stat=,args="], capture_output=True, text=True, errors="replace")
    out = []
    for ln in r.stdout.splitlines():
        parts = ln.strip().split(None, 2)
        if len(parts) < 3: continue
        pid, st, args = parts
        if st.startswith(("Z", "X")) or pid in exclude: continue
        if needle in args:
            out.append(pid)
    return out
def stop_pg(proc):
    if proc.poll() is None:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except OSError: pass
        try: proc.communicate(timeout=2)
        except Exception: pass
# 7, started first, read last: after a SIGTERM a cleanup longer than the 3 s of a normal end is let finish.
os.makedirs(tdir + "7", exist_ok=True)
p7 = subprocess.Popen(["bash", scr, "slow-clean"], env=dict(env, TMPDIR=tdir + "7"), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
ready7 = wait_file(base + "/ls-slow.ready", deadline=20.0)
if ready7: os.kill(p7.pid, signal.SIGTERM)
# 1. SIGINT trap preserved even when this test runs under a caller that ignored SIGINT.
p = subprocess.Popen(["bash", scr, "trap-int"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, preexec_fn=reset_sig)
ready1 = False
try:
    ready1 = wait_file(base + "/ls-int.ready")
    if ready1:
        os.killpg(p.pid, signal.SIGINT)
        p.communicate(timeout=20)
finally:
    stop_pg(p)
int_ok = (ready1 and p.returncode == 130 and os.path.exists(tlog) and open(tlog).read().strip() == "TRAPPED-INT" and not os.listdir(tdir))
# 2. SIGTERM kills grandchildren before removing sentinel, without stalling on unreaped zombie descendants.
if os.path.exists(blog): os.unlink(blog)
p2 = subprocess.Popen(["bash", scr, "term-gc"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
ready2 = False
term_dt = 99.0
try:
    ready2 = wait_file(base + "/ls-term.ready")
    if ready2:
        t_term = time.monotonic()
        os.kill(p2.pid, signal.SIGTERM)
        p2.communicate(timeout=20)
        term_dt = time.monotonic() - t_term
finally:
    stop_pg(p2)
time.sleep(0.7)
term_ok = (ready2 and p2.returncode == 143 and term_dt < 15 and not os.path.exists(blog) and not os.listdir(tdir))
# 3. SIGTERM leaves no watchdog or guard behind and still escalates to SIGKILL for a TERM-ignoring grandchild.
if os.path.exists(blog): os.unlink(blog)
p3 = subprocess.Popen(["bash", scr, "term-stubborn"], env=dict(env, LAUNCHER_SENTINEL_GRACE="2"), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
ready3 = False
try:
    ready3 = wait_file(base + "/ls-stubborn.ready") and wait_file(base + "/ls-stubborn.pid", non_empty=True)
    spid = open(base + "/ls-stubborn.pid").read().strip() if ready3 else ""
    if ready3:
        os.kill(p3.pid, signal.SIGTERM)
        p3.communicate(timeout=20)
finally:
    stop_pg(p3)
stubborn_ok = (ready3 and not live_matching(scr + " term-stubborn") and p3.returncode == 143 and bool(spid) and pid_gone(spid) and not os.path.exists(blog) and not os.listdir(tdir))
# 4. Second SIGTERM during shutdown terminates and reaps the watchdog subshell before exiting.
p4 = subprocess.Popen(["bash", scr, "term-double"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
ready4 = False
try:
    ready4 = wait_file(base + "/ls-double.ready")
    if ready4:
        os.kill(p4.pid, signal.SIGTERM)
        time.sleep(0.3)
        os.kill(p4.pid, signal.SIGTERM)
        p4.communicate(timeout=20)
finally:
    stop_pg(p4)
double_ok = (ready4 and p4.returncode == 143 and not os.listdir(tdir) and not live_matching(scr + " term-double"))
# 5. Normal exit drains surviving grandchildren before removing the sentinel directory.
if os.path.exists(blog): os.unlink(blog)
p5 = subprocess.Popen(["bash", scr, "normal-gc"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
try:
    p5.communicate(timeout=20)
finally:
    stop_pg(p5)
npid = open(base + "/ls-normal.pid").read().strip() if wait_file(base + "/ls-normal.pid", non_empty=True) else ""
normal_gc_ok = (p5.returncode == 0 and bool(npid) and pid_gone(npid) and not os.path.exists(blog) and not os.listdir(tdir))
def gone_soon(pid, deadline=20.0):
    end = time.monotonic() + deadline
    while time.monotonic() < end:
        if pid_gone(pid): return True
        time.sleep(0.1)
    return False
# 6. A SIGKILL to the wrapper and its whole group still ends the suite, which has a group of its own.
p6 = subprocess.Popen(["bash", scr, "orphan"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
opid = open(base + "/ls-orphan.pid").read().strip() if wait_file(base + "/ls-orphan.pid", non_empty=True, deadline=20.0) else ""
os.killpg(p6.pid, signal.SIGKILL)
orphan_ok = bool(opid) and gone_soon(opid)   # looked at before the wrapper is reaped: a zombie is a dead wrapper
p6.wait(timeout=20)
# 8. A signal between the fork and the line that keeps its pid stops the suite, never the sentinel alone.
lib = open(os.path.join(base, "ls-lib")).read().strip()
text = open(lib).read()
gap = text.replace("\n  child=$!\n", "\n  kill -TERM $$; child=$!\n")
open(base + "/ls-gap-suite.sh", "w").write(gap)
gscr = base + "/ls-gap-check.sh"
open(gscr, "w").write(open(scr).read().replace(lib, base + "/ls-gap-suite.sh"))
if os.path.exists(blog): os.unlink(blog)
p8 = subprocess.Popen(["bash", gscr, "gap"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
try: p8.wait(timeout=30)
finally: stop_pg(p8)
time.sleep(1.5)
gap_ok = (gap != text and p8.returncode == 143 and not live_matching(gscr) and not os.path.exists(blog))
try: p7.wait(timeout=30)
finally: stop_pg(p7)
slow_ok = (ready7 and p7.returncode == 143 and os.path.exists(base + "/ls-slow.done") and not os.listdir(tdir + "7"))
# 9. A BASH_ENV file that prepends to PATH neither starts the check again and again nor hides the sentinel.
open(base + "/ls-bashenv", "w").write("export PATH=\"%s:$PATH\"\n" % behind)
p9 = subprocess.Popen(["bash", scr, "body"], env=dict(env, BASH_ENV=base + "/ls-bashenv"), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True, text=True)
try: body = p9.communicate(timeout=20)[0]
except subprocess.TimeoutExpired: body = "looped"
finally: stop_pg(p9)
r9 = subprocess.run(["bash", scr, "leak-lc"], env=dict(env, BASH_ENV=base + "/ls-bashenv"), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
env_ok = (body == "BODY\n" and r9.returncode == 1 and not os.path.exists(blog))
# 10. A suite that reads its stdin ends at once when the check was started in a terminal.
import pty
master, slave = pty.openpty()
p10 = subprocess.Popen(["bash", scr, "tty-read"], env=env, stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True, text=True)
os.close(slave)
try: tty_ok = p10.communicate(timeout=20)[0] == "NO-TERMINAL\n"
except subprocess.TimeoutExpired: tty_ok = False
finally:
    stop_pg(p10); os.close(master)
print(f"{int(int_ok)}:{int(term_ok)}:{int(stubborn_ok)}:{int(double_ok)}:{int(normal_gc_ok)} {int(orphan_ok)}:{int(slow_ok)}:{int(gap_ok)}:{int(env_ok)}:{int(tty_ok)}")
' "$T/ls-mod/tests/check.sh" "$T/ls-tmp" "$T/ls-int.log" "$T/ls-behind.calls" "$T/ls-behind:$ls_path" "$T" "$T/ls-behind" 2>&1)
check "${sig_res#* }" "1:1:1:1:1" "  a killed wrapper's suite is ended, reaped or not, a suite has no terminal, a stopped suite's cleanup may take over 3 s, a signal as it starts still stops it, and a BASH_ENV that prepends to PATH neither loops nor hides the sentinel"
check "${sig_res% *}" "1:1:1:1:1" "  launcher_sentinel_wrap preserves SIGINT traps, drains zombie/normal/stubborn grandchildren, and reaps its watchdog on single and double SIGTERM"
echo "every suite's own check, has, hasnt or lacks starts with the shared guard, broke (issue [suite-local-helpers])"
# (the lint's own fixtures below start each line with `|`, so this file's scan never reads them as copies)
out=$(find "$ROOT/modules" \( -path '*/tests/*' -o -path '*/bench/*' \) -name '*.sh' -print0 | xargs -0 python3 "$M/tests/suite_helpers.py" 2>&1 | sed "s#$ROOT/##")   # 2>&1: a crash is no pass
check "$out" "" "  no suite's own check, has, hasnt, lacks or assert_has skips broke, nor calls it unloaded (else: <file>:<line>: <name>, to start its body with broke)"
sed 's/^|//' > "$T/sh1.sh" <<'EOF'
|has() { case "$1" in *"$2"*) echo ok;; esac; }
|check() {
|  broke check "$@" && { fails=$((fails+1)); return; }
|}
|has() { broke check "$@" && { fails=$((fails+1)); return; }; }
|has() { x; }   # broke: a predicate
|has() { [ -z "${QUIET:-}" ] || return 0; broke has "$@" && { rc=1; return; }; }
|lacks() { broke has "$@" && { rc=1; return; }; }
|hasnt() { broke hasnt "$@" && return; }
|function check { x; }
|check()
|{ broke --first check "$@" && { failed+=("b"); return; }; }
|has()
|{
|  y
|}
EOF
sed 's/^|//' > "$T/sh2.sh" <<'EOF'
|. "$_SL"
|hasnt() {   # a comment after the brace
|  broke hasnt "$@" && { fails=$((fails+1)); return; }
|}
|check()
|x "it broke R1's window"
|hasnt() { broke hasnt "$@" && { local x=1; return; }; }
|lacks() { broke lacks "$@" && { echo "a=b"; return; }; }
|check() ( broke check "$@" && { fails=1; exit; } )
|has() {
|  # the guard
|
|  broke has "$@" && { fails=$((fails+1)); return; }
|}
EOF
check "$(python3 "$M/tests/suite_helpers.py" "$T/sh1.sh" "$T/sh2.sh" "$T/no-such.sh" | sed "s#$T/##" | tr '\n' ';')" \
  "sh1.sh:1: has;sh1.sh:5: has;sh1.sh:8: lacks;sh1.sh:9: hasnt;sh1.sh:10: check;sh1.sh:13: has;sh1.sh: calls broke, loads no suite.sh;sh2.sh:7: hasnt;sh2.sh:8: lacks;sh2.sh:9: check;no-such.sh: unreadable (No such file or directory);" \
  "  the lint: no broke, another name's broke, one that counts nothing (no brace, a local, an echo), a function, next-line or subshell form without it, a file calling broke unloaded, an unreadable file flagged; the next line, a marker, a quiet return, --first, a comment before broke or after the brace, a bare call and the word in text pass"

echo "the vendor box: tests/vendorbox_cases.py (the launcher every vendor turn composes through)"
PYTHONPYCACHEPREFIX="$T/pycache" python3 "$M/tests/vendorbox_cases.py" || fails=$((fails+1))
echo "quality: the code-quality gate's hard rules over the tree (wharf's quality --whole --base auto; code-quality S2, S3)"
# The check line's `quality . --base auto` is a `line-<n>` id, which runs in the Macs' share only (share.sh), so
# this case is how the Linux share, which runs this suite as `regatta`, reaches the trap lint, bash -n, ruff over
# the tree and shellcheck's ratchet on the change (S3; a missing binary fails where linux-tools.sh ran, LINUX_TOOLS=1,
# and prints SKIP anywhere else).
if [ -f "$ROOT/modules/wharf/bin/quality" ]; then
  out=$(QUALITY_TOOLS="$QTOOLS" python3 "$ROOT/modules/wharf/bin/quality" "$ROOT" --whole --base auto 2>&1); r=$?
  check "$r" 0 "quality --whole --base auto: no unmarked trap-lint hit, every marker well formed, bash -n, ruff and shellcheck pass ($(echo "$out" | tail -1))"
  printf '%s\n' "$out" | grep '^WAIVER shellcheck ' || true
  [ "$r" -eq 0 ] || echo "$out" | grep '^FAIL'
  # the call proved: the same command over a tree holding one unmarked hit fails, naming it (the shape spelled
  # through a variable, so this file holds no hit of its own)
  mkdir -p "$T/qw/modules/x/bin"; sd=sed
  printf '#!/usr/bin/env bash\n%s -i %s s/a/b/ f\n' "$sd" "''" > "$T/qw/modules/x/bin/t.sh"
  # the ceiling keeps git from walking up into a checkout that holds $T (the empty-.git trap's mirror)
  out=$(GIT_CEILING_DIRECTORIES="$T" QUALITY_TOOLS="$QTOOLS" python3 "$ROOT/modules/wharf/bin/quality" "$T/qw" --whole 2>&1); r=$?
  check "$r:$(echo "$out" | grep -c '^FAIL lint sed-i modules/x/bin/t.sh:2')" "1:1" "  …and the same call fails a tree holding an unmarked hit"
else
  echo "  --   wharf absent: the quality gate not run"
fi

# A host may be named after a confidential scope: what names it in an open repo asks host_word (scope-host-names)
echo "host_word: this host in a branch, an attribution line and a commit's identity (scope-host-names)"
check "$(python3 -I "$M/tests/host_word.py" rule "$M/hooks" 2>&1)" "ok" \
  "  a neutral stand-in in an open repo, the host's own name in a scope's, nothing on a torn registry"
check "$(python3 -I "$M/tests/host_word.py" roads "$ROOT" 2>&1)" "" "  no module line names a branch by the real host (else: <file>:<line>)"
mkdir -p "$T/hw/modules/x/bin"
cat > "$T/hw/modules/x/bin/t" <<'PY'
b = "claude/%s/%s" % (common.host_name(), day)
t = f"claude/{common.host_name()}/x"
PY
check "$(python3 -I "$M/tests/host_word.py" roads "$T/hw" | cut -d: -f1,2 | tr '\n' ' ')" "modules/x/bin/t:1 modules/x/bin/t:2 " "    and the scan sees both spellings"
printf '{"scopes": {"zeta": {"confidential": true, "repos": []}}}\n' > "$T/hw/reg.json"; printf '{"scopes":' > "$T/hw/torn.json"
check "$(CLAUDE_REPOS_JSON="$T/hw/reg.json" "$RG" host-word "$T/hw" zeta-agent) $(CLAUDE_REPOS_JSON="$T/hw/reg.json" "$RG" host-word "$T/hw" studio)" "node studio" \
  "  regatta host-word <repo> <host>: the word, for a shell caller"
check "$(CLAUDE_REPOS_JSON="$T/hw/reg.json" "$RG" host-word --own "$T/hw" zeta-agent | sed 's/-x[0-9a-f]\{8\}$/ marked/') $(CLAUDE_REPOS_JSON="$T/hw/reg.json" "$RG" host-word --own "$T/hw" studio)" \
  "node marked studio" "    --own: the stand-in marked as that host's"
out=$(CLAUDE_REPOS_JSON="$T/hw/torn.json" "$RG" host-word "$T/hw" studio 2>"$T/hw/err"); r=$?
check "$r $out" "1 " "    a torn registry: exit 1, no word"
check "$(grep -c 'registry cannot be read' "$T/hw/err")" 1 "    and why"
git init -q "$T/hw/repo"
CI() { CLAUDE_REPOS_JSON="$T/hw/$1.json" GIT_AUTHOR_NAME=t GIT_COMMITTER_NAME="$2" GIT_AUTHOR_EMAIL=t GIT_COMMITTER_EMAIL=t "$RG" commit-identity "$T/hw/repo" 2>/dev/null; }
check "$(CI reg zeta-agent | cut -d= -f1 | tr '\n' ' ')$(CI reg zeta-agent | grep -c '=node')" "GIT_AUTHOR_EMAIL GIT_AUTHOR_NAME GIT_COMMITTER_EMAIL GIT_COMMITTER_NAME 4" \
  "  regatta commit-identity <repo>: a stand-in's four settings where git's own name a scope"
out=$(CI reg t); r=$?; check "$r $out" "0 " "    nothing where they name none"
out=$(CI torn t); r=$?; check "$r $out" "1 " "    a torn registry: exit 1"

# Python 3.15 removed load_module(); common.load_source is the one loader of a peer's file, and a file that runs
# without the core keeps a copy that must stay its body (code-quality S4)
echo "load_source: the core's loader of a peer's file, and its copies (code-quality S4)"
check "$(python3 -I "$M/tests/load_source.py" copies "$ROOT" 2>&1)" "" \
  "  every _load_source copy is load_source's body; no code outside the suites calls load_module (else: <file>:<line>)"
check "$(python3 -I "$M/tests/load_source.py" probe "$M/hooks" 2>&1)" "ok" \
  "  load_source keeps load_module's facts: the attributes, the entry, a reload, a second path, a failed load"
python3 - "$M/hooks/common.py" "$T/ls" <<'PY'
import os, sys
core, root = sys.argv[1], sys.argv[2]
text = open(core).read()
start = text.index("def load_source(name, path):")
end = text.index("    return sys.modules[name]\n", start) + len("    return sys.modules[name]\n")
fn = text[start:end].replace("def load_source(", "def _load_source(", 1)
for d in ("modules/regatta/hooks", "modules/x/bin", "modules/x/tests"):
    os.makedirs(os.path.join(root, d), exist_ok=True)
open(os.path.join(root, "modules/regatta/hooks/common.py"), "w").write(text)
call = 'm = SourceFileLoader("a", "b").load_' + 'module()'
open(os.path.join(root, "modules/x/bin/same"), "w").write("#!/usr/bin/env python3\n" + fn)
open(os.path.join(root, "modules/x/bin/drift"), "w").write("#!/usr/bin/env python3\n" + fn.replace("sys.modules.pop(name, None)", "pass"))
open(os.path.join(root, "modules/x/bin/sig"), "w").write("#!/usr/bin/env python3\n" + fn.replace("(name, path):", "(name, path, extra=None):", 1))
open(os.path.join(root, "modules/x/bin/old.sh"), "w").write("#!/bin/sh\npython3 -c '%s'\n# %s\n" % (call, call))
open(os.path.join(root, "modules/x/tests/t.py"), "w").write(call + "\n")
PY
check "$(python3 -I "$M/tests/load_source.py" copies "$T/ls" | sed 's/: .*//' | tr '\n' ' ')" \
  "modules/x/bin/drift:2 modules/x/bin/old.sh:2 modules/x/bin/sig:2 " \
  "  …and names a drifted body, a changed signature and a shell's call; not an equal copy, a comment or a suite"

echo "mirror_transcripts: the transcript mirror's one reader for whole transcripts"
python3 -I - "$M/hooks" "$T/mirror-tx" > "$T/mirror-tx.out" 2>&1 <<'PY'
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import common
top = Path(sys.argv[2]).resolve() / "transcripts"
def put(rel, age=0, cwd=None):
    f = top / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("{}\n[1]\n" + (json.dumps({"cwd": cwd}) + "\n" if cwd else ""))
    os.utime(f, (time.time() - age,) * 2)
put("peer-a/.claude/projects/-Users-zed-projects-open-app/live.jsonl")
put("peer-a/.claude-b/projects/-Users-zed-projects-open-app--claude-worktrees-t/wt.jsonl")
put("peer-a/.claude/projects/-Users-zed-projects-open-app-x/sibling.jsonl")
put("peer-a/.claude/projects/-Users-zed-projects-grp-inner/nested.jsonl")
put("peer-a/.claude/projects/-Users-zed-projects-open-app/old.jsonl", 9 * 86400)
put("peer-a/projects/transcripts/open-app/arch.jsonl")
put("peer-a/projects/transcripts/inner/arch2.jsonl")
put("peer-a/projects/transcripts/twin/arch3.jsonl")   # two keys' last part, one of them that name itself: neither's
home = "/".join(["", "Users", "zed", "projects", ""])   # an archived file's own cwd tells what its folder's name cannot
put("peer-a/projects/transcripts/twin/by-cwd.jsonl", cwd="/".join([home + "one/twin", ".claude", "worktrees", "t"]))
put("peer-a/projects/transcripts/open-app/in-sub.jsonl", cwd=home + "open-app/docs")
put("peer-a/projects/transcripts/open-app/clone.jsonl", cwd="/tmp/open-app")
put("peer-a/projects/transcripts/open-app/deeper.jsonl", cwd=home + "scratch/open-app")
put("peer-a/projects/transcripts/other/nested-in.jsonl", cwd=home + "open-app/vendor/other")   # another checkout inside it
put("peer-a/projects/transcripts/inner/slug.jsonl", cwd=home + "grp/inner/docs")   # grp-inner has the same slug
put("peer-a/projects/transcripts/t/gone-wt.jsonl", cwd="/".join([home + "sealed", ".claude", "worktrees", "t"]))   # sealed's own, by a folder that does not say so
put("peer-a/projects/transcripts/open-app/in-sealed.jsonl", cwd=home + "sealed/vendor/open-app")
sealed = lambda *at: "/".join(["", *at, ".claude", "worktrees", "t"])   # a removed worktree of a confidential repo, wherever it stood
put("peer-a/projects/transcripts/t/srv-wt.jsonl", cwd=sealed("srv", "ci", "projects", "sealed"))
put("peer-a/projects/transcripts/t/deep-wt.jsonl", cwd=sealed("Users", "zed", "work", "projects", "sealed"))
put("peer-a/projects/transcripts/t/below-wt.jsonl", cwd=sealed("Users", "zed", "projects", "umb", "hidden"))   # the scope's entry is below the key umb
put("peer-a/projects/transcripts/t/abs-wt.jsonl", cwd=sealed("opt", "vault-x"))   # an absolute member, in no projects folder
put("peer-a/projects/transcripts/t/work-wt.jsonl", cwd=sealed("Users", "zed", "work", "sealed"))   # in no projects folder: by its name
put("peer-a/projects/transcripts/scratch-p/scratch.jsonl", cwd="/scratch/-Users-zed-projects-sealed/id/scratch-p")
put("peer-a/projects/transcripts/t/late-wt.jsonl", cwd=sealed("Users", "zed", "projects", "sealed"))
put("peer-a/projects/transcripts/t/torn-wt.jsonl", cwd=home + "open-app")
torn = top / "peer-a/projects/transcripts/t/torn-wt.jsonl"
torn.write_text(json.dumps({"cwd": sealed("Users", "zed", "projects", "sealed"), "x": "y"})[:-3] + "\n" + torn.read_text())   # began in sealed, its line cut
late = top / "peer-a/projects/transcripts/t/late-wt.jsonl"
late.write_text("{}\n" * 80 + late.read_text())   # its first cwd far down
put("peer-a/projects/transcripts/open-app/same-name.jsonl", cwd=home + "open-app/open-app")   # a package folder named after its repo
put("peer-a/projects/transcripts/umb/umb-docs.jsonl", cwd=home + "umb/docs")
put("a-first/projects/transcripts/twin/early.jsonl")   # sorts before peer-a, whose live copies are still read first
put("peer-a/.claude/projects/-Users-zed-projects-sealed/s.jsonl")
put("peer-a/projects/transcripts/sealed/s2.jsonl")
put("peer-a/.claude/projects/-Users-zed-work-q/odd.jsonl")
put("peer-a/.claude/projects/-private-tmp-c-501--Users-zed-projects-open-app--claude-worktrees-t-id-scratch-p/probe.jsonl")
put("peer-a/.claude/projects/-Users-zed--claude-projects--Users-zed-projects-open-app-memory/login.jsonl")
put("node-b/.claude/projects/-home-ci-projects-open-app/linux.jsonl")
put("node-b/.claude/projects/-root-projects-open-app/root.jsonl")
put("node-b/.claude/projects/-srv-ci-projects-open-app/srv.jsonl")   # a home kept elsewhere reaches no repo
(top / "empty-c").mkdir()
(top / "linked").symlink_to(top / "peer-a")
(top / "node-b/.claude/projects/-home-ci-projects-ln").symlink_to(top / "peer-a/.claude/projects/-Users-zed-projects-open-app")
common.MIRROR_DIR = top
reg = {"repos": {"open-app": {}, "grp-inner": {}, "grp/inner": {}, "sealed": {}, "one/twin": {}, "twin": {}, "umb": {}},
       "scopes": {"qz": {"repos": ["sealed", "umb/hidden", "/opt/vault-x"], "confidential": True}}}
files, fenced, hosts = common.mirror_transcripts(time.time() - 7 * 86400, reg=reg)
got = sorted((f.stem, h, r) for f, h, r in files)
want = [("arch", "peer-a", "open-app"), ("by-cwd", "peer-a", "one/twin"), ("clone", "peer-a", ""), ("deeper", "peer-a", "scratch/open-app"),
        ("early", "a-first", ""), ("nested-in", "peer-a", "open-app/vendor/other"), ("slug", "peer-a", "grp/inner"), ("in-sub", "peer-a", "open-app"), ("same-name", "peer-a", "open-app"), ("umb-docs", "peer-a", "umb"), ("arch2", "peer-a", "grp/inner"), ("arch3", "peer-a", ""), ("linux", "node-b", "open-app"),
        ("live", "peer-a", "open-app"), ("login", "peer-a", ""), ("nested", "peer-a", "grp-inner"), ("probe", "peer-a", ""), ("root", "node-b", "open-app"),
        ("sibling", "peer-a", "open-app-x"), ("srv", "node-b", ""), ("wt", "peer-a", "open-app")]
assert got == sorted(want), got
assert (fenced, hosts) == (12, ["a-first", "node-b", "peer-a"]), (fenced, hosts)
order = [f.stem for f, h, r in files]
assert order.index("nested") < order.index("early"), order   # any host's live copy before any host's archive
assert order.index("nested") < order.index("arch2"), order   # a live copy before the archive's
loads = json.loads
def deep(s, *a, **kw):
    raise RecursionError   # a line nested past the parser's depth: a cwd that could not be read is fenced, never the run's end
json.loads = deep
got = common.mirror_transcripts(reg=reg)
assert "clone" not in {f.stem for f, h, r in got[0]} and "arch" in {f.stem for f, h, r in got[0]}, got
assert ("clone", "open-app") in {(f.stem, r) for f, h, r in common.mirror_transcripts(reg={**reg, "scopes": {}})[0]}   # no scope to hide
json.loads = loads
import builtins
real_open = builtins.open
def shut(p, *a, **kw):
    if str(p).endswith("gone-wt.jsonl"):
        raise OSError("unreadable for a moment")
    return real_open(p, *a, **kw)
builtins.open = shut
got = common.mirror_transcripts(reg=reg)
builtins.open = real_open
assert "gone-wt" not in {f.stem for f, h, r in got[0]}, got
real = Path.stat
def gone(self, **kw):
    if self.name == "live.jsonl":
        raise FileNotFoundError(str(self))
    return real(self, **kw)
Path.stat = gone   # the pull removes one file between the listing and its stat: the rest of its folder still counts
left = {f.stem for f, h, r in common.mirror_transcripts(reg=reg)[0]}
Path.stat = real
assert "live" not in left and "old" in left, left
common.read_registry = lambda path=None: (None, True)
assert common.mirror_transcripts() == ([], 35, ["a-first", "node-b", "peer-a"]), common.mirror_transcripts()   # torn: all fenced
common.read_registry, common.overlay_installed = lambda path=None: (None, False), lambda *a: True
assert common.mirror_transcripts()[:2] == ([], 35), common.mirror_transcripts()   # no registry beside an overlay: as torn
common.MIRROR_DIR = top.parent / "link"
common.MIRROR_DIR.symlink_to(top)
assert common.mirror_transcripts(reg=reg) == ([], 0, [])
common.MIRROR_DIR = top / "nowhere"
assert common.mirror_transcripts(reg=reg) == ([], 0, [])
print("ok")
PY
check "$(cat "$T/mirror-tx.out")" "ok" \
  "mirror_transcripts: another user's slug, a worktree, a Linux home, root's and the archive read as their repo; a sibling, a home elsewhere, a scratch folder, a confidential scope, a torn registry and a link not"

echo "gh-etag: common.api's GETs of an open repo are conditional on the last ETag, a 304 free of the REST limit"
check "$(python3 -I "$M/tests/gh_etag.py" "$M/hooks" 2>&1)" "ok" \
  "  a 304 reads as the kept body; a change, no ETag, a POST, a token, a spoilt file, a sealed repo, the off switches"

python3 -I "$M/tests/gh_calls_test.py"
check "$?" 0 "gh-calls: counted and free replies, private paths, concurrent writers, retention and read-only report"

echo "repo_action_guard: action refusal parity, override notices and unchanged gather_fence (names-open S19)"
check "$(python3 -I "$M/tests/repo_action_guard.py" "$M/hooks" 2>&1)" "ok" \
  "  config and registry guards, guarded child keys, aliases, 28 address layouts, torn/missing after import, override notices, gather_fence"

echo "machine-voice: a POST that speaks on GitHub goes out as the registry's machine account where this host holds it"
check "$(python3 -I "$M/tests/machine_voice.py" "$M/hooks" 2>&1)" "ok" \
  "  comments, issues and reviews speak as the machine; a chosen token, other calls, GH_TOKEN, a refusal, no login keep theirs"

echo "nolookup: walk, a realpath that stops at the NAS root (vendor-nas-write-guard-redo S2, S5)"
check "$(python3 -I "$M/tests/nolookup_walk.py" "$M/hooks" 2>&1)" "ok" \
  "  seeded paths by both spellings: 0 lookups under the root, the real path's text, main's answers, under/fold wrappers; loops, home, long chains, cost"

echo "run_context: a session's record, read through the caller's ancestors, never its environment (vendor-github-parity-redo S9)"
check "$(python3 -I "$M/tests/run_context.py" "$M/hooks" 2>&1)" "ok" \
  "  probe a2's texts on a stand-in session; reused pid, torn, open, link, sweep, ps -A, override, crash; keys; the core's gate drop"
echo "start_key: whose repository a session's start folder is in, read once at the stamp (vendor-github-parity-redo S14)"
check "$(python3 -I "$M/tests/start_key.py" "$M/hooks" 2>&1)" "ok" \
  "  probe k1's and k4's layouts on a real git, the run's own moves after the stamp, GIT_DIR, a sleeping and an absent git"
echo "jev_named: one function names a source from a path, a key or nothing (jev-gates-split S4)"
check "$(python3 -I "$M/tests/jev_named.py" "$M" 2>&1)" "ok" \
  "  real-git fixtures for rows 01-52, readlink mount bound, NUL/unencodable rejection, symlink loops, peer paths"
echo "jev_refusal: one guarded/confidential judge for ask, state paths and vet (jev-gates-split S5)"
check "$(python3 -I "$M/tests/jev_refusal.py" 2>&1)" "ok" \
  "  all 52 shapes against main, with and without a registry; vendor exceptions, carry controls and source labels"
echo "gh_core: every module tool that starts gh imports the core, which drops the gate at import, or is named (R4)"
check "$(python3 -I "$M/tests/gh_core.py" "$ROOT" 2>&1)" "ok" \
  "  each tool starting gh without the core in its text is named with why; no stale row"
mkdir -p "$T/ghc/modules/x/bin"
printf '#!/usr/bin/env python3\nimport os, subprocess\nsubprocess.run([os.environ.get("X_GH") or "gh", "pr", "list"])\n' > "$T/ghc/modules/x/bin/t"
printf '#!/bin/bash\n# gh here is a comment\nif true; then gh pr view 1; fi\n' > "$T/ghc/modules/x/bin/u"
printf '#!/usr/bin/env python3\nimport subprocess\nhit("gh")\nsubprocess.run(["git", "status"])\n' > "$T/ghc/modules/x/bin/v"
check "$(python3 -I "$M/tests/gh_core.py" "$T/ghc" 2>&1 | grep -o '^modules/x/bin/[a-z]* ' | tr '\n' '|')" \
  "modules/x/bin/t |modules/x/bin/u |" \
  "  …and fails a new tool that starts gh without the core (an or-\"gh\" default, a shell line), never a word named"

# One sandbox (S9): a seatbelt profile, proxy, or vendor CLI turn composed outside vendorbox.py and fence.py fails
echo "vendorbox_lint: one turn-box composition in vendorbox.py and fence.py (one-sandbox S9)"
vl_out=$(python3 -I "$M/tests/vendorbox_lint.py" "$ROOT" 2>&1); vl_rc=$?
check "$vl_rc:$vl_out" "0:" \
  "  no seatbelt profile, proxy or vendor CLI start is composed outside vendorbox.py and fence.py; callers route through vendorbox and adapters keep argv/stream code (else: <file>:<line>: <what>)"
python3 - "$T/vl" "$T/vla" <<'PY'
import os, sys

vl, vla = sys.argv[1], sys.argv[2]
for d in ("modules/regatta/hooks", "modules/wharf-runs/bin/harness_adapters", "modules/wharf-runs/node", "modules/wharf/bin", "modules/x/bin", "modules/x/tests"):
    os.makedirs(os.path.join(vl, d), exist_ok=True)
open(os.path.join(vl, "modules/regatta/hooks/fence.py"), "w").write('P = "(version 1) (deny default)"\nclass Proxy:\n    def do_CONNECT(self): pass\n')
open(os.path.join(vl, "modules/regatta/hooks/vendorbox.py"), "w").write('fence.wrap()\n')
open(os.path.join(vl, "modules/wharf-runs/bin/renderrelay.py"), "w").write('import vendorbox\nSANDBOX_EXEC = "/usr/bin/sandbox-exec"\np = f.profile("/tmp/w")\nsubprocess.run([SANDBOX_EXEC, "-p", p, "chrome"])\n')
open(os.path.join(vl, "modules/wharf-runs/node/node-up.py"), "w").write('import tempfile\ndef codex_probe():\n    return tempfile.TemporaryDirectory(prefix="vendor-turn.")\n')
open(os.path.join(vl, "modules/wharf-runs/bin/harness_adapters/agy.py"), "w").write('import subprocess, vendorbox\nvendorbox.Box(0).run()\ndef _argv(): return []\nEV = ("step_update", "result")\ndef sandbox_probe(): subprocess.run(["agy", "--input-format", "stream-json"])\n')
open(os.path.join(vl, "modules/wharf-runs/bin/harness_adapters/codex.py"), "w").write('import subprocess, vendorbox\nb = vendorbox.Box(0); b.run(); b.seatbelt(); b.wrap()\ndef _argv(): return []\nEV = "turn.completed"\ndef _add_usage(): pass\ndef _wrap_run(box):\n    if box: return subprocess.run(["codex", "exec", "x"])\n')
open(os.path.join(vl, "modules/wharf-runs/bin/vendorlib.py"), "w").write('import vendorbox\nvendorbox.Box(0).run()\n')
open(os.path.join(vl, "modules/wharf-runs/bin/agybuild.py"), "w").write('import vendorbox\nvendorbox.Box(0).run()\n')
open(os.path.join(vl, "modules/wharf-runs/bin/harness_adapters/orca.py"), "w").write('import vendorbox\nvendorbox.Box(0).command()\n')
open(os.path.join(vl, "modules/wharf/bin/council"), "w").write('#!/usr/bin/env python3\nimport subprocess, vendorbox\nb = vendorbox.Box(0); b.seatbelt(); b.wrap(); vendorbox.listing()\ndef run_cli(argv): return subprocess.run(["codex", "exec", "x"])\n')
open(os.path.join(vl, "modules/x/bin/ok.py"), "w").write('"""(version 1) (deny default)"""\nimport subprocess\n# sandbox-exec -f x\nsubprocess.run(["claude", "-p", "--tools", "", "hi"])\n')
open(os.path.join(vl, "modules/x/tests/t.py"), "w").write('P = "(version 1) (deny default)"\n')
open(os.path.join(vl, "modules/x/bin/sbpl.py"), "w").write('P = "(version 1)\\n(deny default)\\n"\n')
open(os.path.join(vl, "modules/x/bin/wrap.py"), "w").write('fence.write_profile("/tmp/p", "")\n')
open(os.path.join(vl, "modules/x/bin/prof.py"), "w").write('fence.profile("/tmp/w")\n')
open(os.path.join(vl, "modules/x/bin/proxy.py"), "w").write('class Proxy:\n    def do_CONNECT(self): pass\n')
open(os.path.join(vl, "modules/x/bin/turn_codex.py"), "w").write('import subprocess\nsubprocess.run(["codex", "exec", "hi"])\n')
open(os.path.join(vl, "modules/x/bin/turn_agy.py"), "w").write('import subprocess\nsubprocess.run(["agy", "--input-format", "stream-json"])\n')
open(os.path.join(vl, "modules/x/bin/turn_claude.py"), "w").write('import subprocess\nsubprocess.run(["claude", "-p", "--tools", "Bash", "hi"])\n')
open(os.path.join(vl, "modules/x/bin/scratch.py"), "w").write('import tempfile\ntempfile.mkdtemp(prefix="vendor-turn.")\n')
open(os.path.join(vl, "modules/x/bin/var.py"), "w").write('import subprocess\ndef go():\n    argv = ["codex", "exec"] + ["hi"]\n    subprocess.Popen(argv)\n')
open(os.path.join(vl, "modules/x/bin/alias.py"), "w").write('import subprocess as sp\nfrom subprocess import run\nsp.run(["claude", "--print", "--tools", "Bash", "hi"])\nrun(args=["codex", "review"])\n')
open(os.path.join(vl, "modules/x/bin/door.py"), "w").write('import socketserver\nclass Door(socketserver.StreamRequestHandler):\n    def handle(self):\n        if self.rfile.readline().split()[0] == b"CONNECT":\n            pass\n')
open(os.path.join(vl, "modules/x/bin/sbx.py"), "w").write('SBX = "/usr/bin/sandbox-exec"\n')
open(os.path.join(vl, "modules/x/bin/toolless.py"), "w").write('import subprocess\nsubprocess.run(["claude", "-p", "--tools", "", "x"])\nsubprocess.run(["claude", "-p", "--tools", "Bash", "--append-system-prompt", "", "x"])\n')
open(os.path.join(vl, "modules/x/bin/esc.py"), "w").write('import re\nR = re.compile("\\d+")  # claude\n')
open(os.path.join(vl, "modules/x/bin/bad.py"), "wb").write(b'import subprocess  # \xff\n')
open(os.path.join(vl, "modules/x/bin/helper.py"), "w").write('import subprocess\ndef run(cmd, **kw):\n    return subprocess.run(cmd, **kw)\nrun(["codex", "exec", "hi"])\n')
open(os.path.join(vl, "modules/x/bin/tools2.py"), "w").write('import subprocess\nNONE = ""\nsubprocess.run(["claude", "-p", "--tools", "", "--tools", "Bash", "x"])\nsubprocess.run(["claude", "-p", "--tools", NONE, "--allowedTools", NONE, "x"])\n')
open(os.path.join(vl, "modules/x/bin/broker.py"), "w").write('# see vendorbox\nimport renderrelay as rr\nrr.Broker(1)\n')
open(os.path.join(vl, "modules/x/bin/sh_turn.sh"), "w").write('#!/bin/sh\n# sandbox-exec -f p x\nsandbox-exec -f p x\ncodex exec hi\ncodex -m o3 exec hi\nclaude -p --tools "" x\n')

for d in ("modules/regatta/hooks", "modules/wharf-runs/bin/harness_adapters", "modules/wharf/bin"):
    os.makedirs(os.path.join(vla, d), exist_ok=True)
open(os.path.join(vla, "modules/regatta/hooks/fence.py"), "w").write("")
open(os.path.join(vla, "modules/regatta/hooks/vendorbox.py"), "w").write('FLAGS = ["--input-format"]\n')
open(os.path.join(vla, "modules/wharf-runs/bin/harness_adapters/codex.py"), "w").write("import vendorbox\n")
open(os.path.join(vla, "modules/wharf-runs/bin/harness_adapters/agy.py"), "w").write("import vendorbox\n")
open(os.path.join(vla, "modules/wharf-runs/bin/vendorlib.py"), "w").write("import subprocess as sp, vendorbox\nB = vendorbox.Box\ndef turn(argv): return sp.run(argv)\n")
open(os.path.join(vla, "modules/wharf/bin/council"), "w").write("#!/usr/bin/env python3\nimport vendorbox\n# vendorbox.Box seatbelt wrap listing\n")
PY
vl_syn=$(python3 -I "$M/tests/vendorbox_lint.py" "$T/vl" 2>&1); vl_syn_rc=$?
check "$vl_syn_rc:$(printf '%s\n' "$vl_syn" | sed 's/: .*//' | tr '\n' ' ')" \
  "1:modules/wharf-runs/bin/harness_adapters/agy.py:5 modules/wharf-runs/bin/harness_adapters/codex.py:7 modules/wharf/bin/council:4 modules/x/bin/alias.py:3 modules/x/bin/alias.py:4 modules/x/bin/bad.py:1 modules/x/bin/broker.py:3 modules/x/bin/door.py:4 modules/x/bin/helper.py:4 modules/x/bin/prof.py:1 modules/x/bin/proxy.py:1 modules/x/bin/proxy.py:2 modules/x/bin/sbpl.py:1 modules/x/bin/sbx.py:1 modules/x/bin/scratch.py:2 modules/x/bin/sh_turn.sh:3 modules/x/bin/sh_turn.sh:4 modules/x/bin/sh_turn.sh:5 modules/x/bin/toolless.py:3 modules/x/bin/tools2.py:3 modules/x/bin/turn_agy.py:2 modules/x/bin/turn_claude.py:2 modules/x/bin/turn_codex.py:2 modules/x/bin/var.py:4 modules/x/bin/wrap.py:1 " \
  "  …and flags seatbelt profiles, fence/proxy calls (a socketserver CONNECT too), temp scratch, vendor turns through a variable argv, an import alias or a module's own wrapper, a second --tools, a sandbox-exec name, shell starts, a Broker beside a comment and an undecodable file; not renderrelay, docstrings, comments, toolless probes (a Name's \"\" too), an escape warning or tests; the dropped exemptions (run_cli, _wrap_run, sandbox_probe) fail"
vla_syn=$(python3 -I "$M/tests/vendorbox_lint.py" "$T/vla" 2>&1); vla_syn_rc=$?
check "$vla_syn_rc:$(printf '%s\n' "$vla_syn" | sed 's/: .*//' | tr '\n' ' ')" \
  "1:modules/regatta/hooks/vendorbox.py:1 modules/wharf-runs/bin/harness_adapters/agy.py:1 modules/wharf-runs/bin/harness_adapters/agy.py:1 modules/wharf-runs/bin/harness_adapters/codex.py:1 modules/wharf-runs/bin/harness_adapters/codex.py:1 modules/wharf-runs/bin/vendorlib.py:1 modules/wharf/bin/council:1 " \
  "  …and fails when adapter CLI flags leak into vendorbox, adapters drop argv/stream code, or a caller names vendorbox only in comments or never calls Box"
rm -rf "$T/vl" "$T/vla"

echo "in_place_ignored: a .gitignore with a negation rule is judged against main's tree (evolve-in-place-followups)"
# 220labs' home ignores dreams/ and evolve/ beside `!.env.example`; every such repo had read as writing main in place.
cat > "$T/ipi.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import common
neg = "dreams/\nevolve/\n!.env.example\n"
keep = "dreams/*\nevolve/\n!dreams/keep.md\n"
under = lambda files: (lambda e: [f for f in files if f.startswith(e.rstrip("/") + "/")])
print(sorted(common.in_place_ignored(neg, ["dreams", "evolve"])),
      sorted(common.in_place_ignored(neg, ["dreams", "evolve"], tree=under([".env.example"]))),
      sorted(common.in_place_ignored(keep, ["dreams", "evolve"], tree=under(["dreams/keep.md"]))),
      sorted(common.in_place_ignored(keep, ["dreams", "evolve"], tree=under(["dreams/x.md"]))),
      sorted(common.in_place_ignored(neg, ["dreams", "evolve"], tree=lambda e: None)))
PY
check "$(python3 -I "$T/ipi.py" "$M/hooks" 2>&1)" "[] ['dreams', 'evolve'] ['evolve'] ['dreams', 'evolve'] []" \
  "  no tree: none; a negation off the entries: both; a tracked un-ignored record: not its entry; ignored files only: both; unread: none"
rm -f "$T/ipi.py"

echo "cgroup: cpu.max reader and suite worker pool bounds (ci-solid R16)"
python3 -B "$M/tests/test_cgroup.py" || fails=$((fails+1))
cat > "$T/cg_cases.py" <<'PY'
import os, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import cgroup

real_affinity_cpus = cgroup.affinity_cpus
cgroup.affinity_cpus = lambda: None  # These cases isolate quota; test_cgroup.py covers affinity.
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    # Missing directory or file -> None, pool_jobs returns default
    assert cgroup.cgroup_cpus(t / "missing") is None
    assert cgroup.pool_jobs(6, t / "missing") == 6
    assert cgroup.pool_jobs(0, t / "missing") == 1

    # Uncapped ("max") and malformed values -> None, default kept
    for raw in ("max 100000\n", "", "bad\n", "0 100000\n", "-100 100000\n",
                "100000 0\n", "100000\n", "100000 100000 extra\n"):
        (t / "cpu.max").write_text(raw)
        assert cgroup.cgroup_cpus(t) is None, raw
        assert cgroup.pool_jobs(6, t) == 6, raw

    # Integer, fractional (ceil), sub-1 (floor at 1), non-standard period, and default cap
    for raw, want_cpus, default, want_jobs in (
        ("200000 100000\n", 2.0, 6, 2),
        ("200000 100000\n", 2.0, 1, 1),
        ("250000 100000\n", 2.5, 6, 3),
        ("50000 100000\n", 0.5, 6, 1),
        ("800000 100000\n", 8.0, 6, 6),
        ("50000 20000\n", 2.5, 4, 3),
    ):
        (t / "cpu.max").write_text(raw)
        assert abs(cgroup.cgroup_cpus(t) - want_cpus) < 1e-9, raw
        assert cgroup.pool_jobs(default, t) == want_jobs, (raw, default)

    # Nested cgroup chain via /proc/self/cgroup: tightest ancestor wins
    root = t / "cg"
    leaf = root / "user.slice" / "app.slice" / "job.service"
    leaf.mkdir(parents=True)
    proc = t / "proc_cgroup"
    proc.write_text("0::/user.slice/app.slice/job.service\n")
    (root / "user.slice" / "cpu.max").write_text("max 100000\n")
    (root / "user.slice" / "app.slice" / "cpu.max").write_text("200000 100000\n")
    assert cgroup.pool_jobs(8, root, proc) == 2   # leaf missing cpu.max, parent slice caps at 2
    (leaf / "cpu.max").write_text("max 100000\n")
    assert cgroup.pool_jobs(8, root, proc) == 2   # leaf uncapped, parent slice still caps at 2
    (leaf / "cpu.max").write_text("300000 100000\n")
    assert cgroup.pool_jobs(8, root, proc) == 2   # parent tighter than leaf
    (leaf / "cpu.max").write_text("150000 100000\n")
    assert cgroup.pool_jobs(8, root, proc) == 2   # ceil(1.5) == 2, leaf tighter than parent
    # outside the namespace root: no quota is read, not a sibling's nor the root's
    (root / "job.scope").mkdir()
    (root / "job.scope" / "cpu.max").write_text("100000 100000\n")
    (root / "cpu.max").write_text("100000 100000\n")
    proc.write_text("0::/../../job.scope\n")
    assert cgroup.pool_jobs(6, root, proc) == 6
    (root / "cpu.max").unlink()

    # CLI and REGATTA_CGROUP_DIR
    (t / "cpu.max").write_text("250000 100000\n")
    env = dict(os.environ, REGATTA_CGROUP_DIR=str(t))
    out = subprocess.check_output([sys.executable, "-I", str(Path(sys.argv[1]) / "cgroup.py"), "6"], env=env, text=True)
    assert out.strip() == str(min(3, real_affinity_cpus() or 3)), out
    for bad_args in ([], ["0"], ["abc"], ["6", "7"]):
        r = subprocess.run([sys.executable, "-I", str(Path(sys.argv[1]) / "cgroup.py")] + bad_args,
                           env=env, capture_output=True, text=True)
        assert r.returncode == 2, (bad_args, r)
print("ok")
PY
check "$(python3 -I "$T/cg_cases.py" "$M/hooks" 2>&1)" "ok" \
  "  cgroup_cpus, pool_jobs, nested ancestor chains, malformed cpu.max and CLI"
rm -f "$T/cg_cases.py"
if [ -f "$ROOT/modules/helm/lib/find_core.py" ] && [ -f "$ROOT/modules/wharf-runs/lib/core_path.py" ]; then
  mkdir -p "$T/cg2"; printf '200000 100000\n' > "$T/cg2/cpu.max"
  cg_want=$(python3 -c 'import os; print(min(2, len(os.sched_getaffinity(0))) if hasattr(os, "sched_getaffinity") else 2)')
  for mod in helm keel lighthouse; do
    check "$(REGATTA_CGROUP_DIR="$T/cg2" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import cgroup; print(cgroup.pool_jobs(8), cgroup.pool_jobs(4), cgroup.pool_jobs(6))' "$ROOT/modules/$mod/lib")" \
      "$cg_want $cg_want $cg_want" "  $mod's find_core loads cgroup.pool_jobs within quota and affinity"
  done
  check "$(REGATTA_CGROUP_DIR="$T/cg2" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; sys.path.insert(0, core_path.hooks()); import cgroup; print(cgroup.pool_jobs(6))' "$ROOT/modules/wharf-runs/lib")" \
    "$cg_want" "  wharf-runs core_path loads cgroup.pool_jobs within quota and affinity"
  for spec in "helm:HELM_CHECK_JOBS" "keel:KEEL_CHECK_JOBS" "lighthouse:LIGHTHOUSE_CHECK_JOBS"; do
    mod="${spec%%:*}"; var="${spec#*:}"
    grep -q 'cgroup\.pool_jobs(' "$ROOT/modules/$mod/tests/check.sh"; rc=$?
    check "$rc:$(env "$var=0" bash "$ROOT/modules/$mod/tests/check.sh" >/dev/null 2>&1; echo $?)" "0:2" \
      "  $mod/tests/check.sh uses cgroup.pool_jobs and rejects $var=0"
  done
  # a leading zero or a count `[` cannot read left the side loop spinning (ci-solid's fix-round review): refused at once
  for spec in "helm:HELM_CHECK_JOBS" "keel:KEEL_CHECK_JOBS"; do
    mod="${spec%%:*}"; var="${spec#*:}"
    # bounded from outside (no `timeout` on a Mac): a regression would run the suite's parts, or spin
    check "$(python3 "$M/tests/jobs_refusal.py" "$ROOT/modules/$mod/tests/check.sh" "$var")" "2:True 2:True 2:True" \
      "  $mod/tests/check.sh refuses $var of 00, 01 and twenty digits before any part runs"
  done
  check "$(grep -c 'cgroup\.pool_jobs(6)' "$ROOT/modules/wharf-runs/tests/test_vendor.sh")" "1" \
    "  wharf-runs/tests/test_vendor.sh uses cgroup.pool_jobs(6)"
fi

echo "pass_slot: one rule names a weekly pass's cycle"
python3 "$M/tests/pass_slot_cases.py" > "$T/pass-slot.out" 2>&1; rc=$?; check "$rc" 0 "tests/pass_slot_cases.py: $(tail -1 "$T/pass-slot.out")"
[ "$rc" = 0 ] || cat "$T/pass-slot.out"

echo "sheep_repo_team: sheep.repo_teams resolution and three-reach fencing"
python3 "$M/tests/sheep_repo_team.py" > "$T/sheep-rt.out" 2>&1; rc=$?; check "$rc" 0 "tests/sheep_repo_team.py: $(tail -1 "$T/sheep-rt.out")"
[ "$rc" = 0 ] || cat "$T/sheep-rt.out"

echo "size_split: code vs test path classifier and scaled cap helpers"
python3 -I - "$M/hooks" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import size_split

assert size_split.CODE_RATIO == 1.5
assert size_split.TEST_RATIO == 4

test_paths = (
    "tests/smoke.py",
    "./tests/a.sh",
    "modules/wharf/tests/check.sh",
    "a/tests/fixtures/data.json",
    "test_foo.py",
    "src/test_helper.sh",
    "a/b_test.py",
    "scripts/run_test.sh",
    "web/app.test.js",
    "ui/view.test.ts",
)
code_paths = (
    "docs/tests-guide.md",
    "test_utils/helper.py",
    "testing/a.py",
    "docs/test-notes.md",
    "modules/regatta/tests",
    "CHANGELOG.md",
    "src/app.py",
    "foo_test.js",
    "bar.test.py",
)
for p in test_paths:
    assert size_split.is_test_path(p), f"expected test path: {p}"
for p in code_paths:
    assert not size_split.is_test_path(p), f"expected code path: {p}"

assert size_split.split_counts({"src/a.py": 10, "docs/tests-guide.md": 5, "tests/test_a.py": 20, "b_test.sh": 7}) == (15, 27)
assert size_split.split_counts([("x.py", 3), ("a.test.ts", 9)]) == (3, 9)

assert size_split.scaled_caps(100) == (150, 400)
assert size_split.scaled_caps(1000) == (1500, 4000)
assert size_split.scaled_caps(51) == (76.5, 204)
assert size_split.fmt_cap(150.0) == "150"
assert size_split.fmt_cap(76.5) == "76.5"

assert size_split.within_cap(149, 399, 100)
assert not size_split.within_cap(150, 0, 100)
assert not size_split.within_cap(0, 400, 100)
assert size_split.at_or_over_cap(150, 0, 100)
assert not size_split.at_or_over_cap(1499, 3999, 1000)
assert size_split.at_or_over_cap(1500, 0, 1000)
assert size_split.at_or_over_cap(0, 4000, 1000)

assert size_split.breaches(150, 400, 100, strict=True) == []
assert size_split.breaches(151, 400, 100, strict=True) == [("code", 151, 150)]
assert size_split.breaches(150, 401, 100, strict=True) == [("test", 401, 400)]
assert size_split.breaches(150, 400, 100, strict=False) == [("code", 150, 150), ("test", 400, 400)]

raw_text = b"10\t2\tsrc/a.py\0003\t1\tdocs/tests-guide.md\00025\t5\ttests/a.py\000"
assert size_split.numstat_split(raw_text) == ((13, 25), ["src/a.py", "docs/tests-guide.md", "tests/a.py"], False)
assert size_split.numstat_split(raw_text, changed=True) == ((16, 30), ["src/a.py", "docs/tests-guide.md", "tests/a.py"], False)
raw_bin = raw_text + b"-\t-\tblob.dat\000"
assert size_split.numstat_split(raw_bin) == ((13, 25), ["src/a.py", "docs/tests-guide.md", "tests/a.py", "blob.dat"], True)
assert size_split.numstat_split(raw_bin, changed=True) is None
PY
check "$?" 0 "  size_split unit cases"

echo "subject_mark and subject_of (issue-loop S29)"
python3 - "$M/hooks" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import common

sha_a = "a" * 40
sha_b = "0123456789abcdef" * 2 + "01234567"

samples = [
    {"kind": "queue", "store": "fleet", "job_id": "job-123", "qid": "fleet:app--work--retry",
     "repo": "org/app", "branch": "claude/host-a/2026-12-20-work--retry", "tip": sha_a},
    {"kind": "breaker", "store": "fleet", "breaker": "host-a|build:claude"},
    {"kind": "breaker", "store": "fleet", "breaker": "*|arm:codex"},
    {"kind": "step", "repo": "org/app", "branch": "claude/host-a/2026-12-20-s29", "tip": sha_b, "job_id": "job-456"},
    {"kind": "step", "repo": "org/app", "branch": "claude/host-a/2026-12-20-s29", "tip": sha_b},
    {"kind": "landing", "repo": "org/app", "branch": "claude/host-a/2026-12-20-s29", "tip": sha_a},
    {"kind": "landing", "branch": "claude/host-a/2026-12-20-s29", "tip": sha_a},
    {"kind": "ask", "repo": "org/app", "branch": "claude/host-a/2026-12-20-s29", "ask_head": sha_a,
     "ref": "docs/plan-2026-12-20.md#D3", "hash": "0123456789abcdef"},
]
for rec in samples:
    mark = common.subject_mark(rec)
    assert mark.startswith("<!-- regatta-subject: {") and mark.endswith("} -->"), mark
    want = dict(rec, v=1)
    got = common.subject_of("Lead line\n\n%s\n" % mark)
    assert got == want, (got, want)
    assert common.subject_of("Lead line\r\n\r\n%s\r\n" % mark) == want
    assert common.subject_mark(got) == mark

# Absent fields and non-40-hex tips/ask_heads are left out, never guessed.
no_tip = common.subject_mark({"kind": "queue", "store": "fleet", "qid": "fleet:app--t", "repo": "org/app",
                              "branch": "claude/host-a/2026-12-20-t", "tip": None, "job_id": ""})
assert common.subject_of(no_tip) == {"v": 1, "kind": "queue", "store": "fleet", "qid": "fleet:app--t",
                                     "repo": "org/app", "branch": "claude/host-a/2026-12-20-t"}
for bad_sha in ("", "tip0", "HEAD", "A" * 40, "g" * 40, "a" * 39, "a" * 41):
    m = common.subject_mark({"kind": "landing", "branch": "claude/host-a/2026-12-20-t", "tip": bad_sha})
    assert common.subject_of(m) == {"v": 1, "kind": "landing", "branch": "claude/host-a/2026-12-20-t"}, bad_sha
    m2 = common.subject_mark({"kind": "ask", "repo": "app", "branch": "claude/host-a/2026-12-20-t",
                              "ask_head": bad_sha, "ref": "docs/d.md#D1", "hash": "1234567890abcdef"})
    assert "ask_head" not in common.subject_of(m2), bad_sha

# HTML comment terminators, Unicode line separators and @mentions inside values stay escaped and decode clean.
tricky = {"kind": "breaker", "store": "fleet", "breaker": "host-a-->b--!>|<c>@user\u2028\u2029\x85"}
tmark = common.subject_mark(tricky)
assert "-->" not in tmark[:-4] and "--!>" not in tmark and "@" not in tmark and "\u2028" not in tmark, tmark
assert common.subject_of(tmark) == dict(tricky, v=1)

# Quoted markers in untrusted prose are neutralized by unmark_subject so the real subject line wins.
quoted = common.unmark_subject("prose quoting\n" + common.subject_mark(samples[0]))
assert common.subject_of(quoted) is None
combined = quoted + "\n\n" + common.subject_mark(samples[1])
assert common.subject_of(combined) == dict(samples[1], v=1)

# Writer refuses bad inputs without raising.
for bad_in in (None, "x", [], {}, {"kind": "unknown", "branch": "b"}, {"kind": "step"},
               {"kind": "step", "branch": "b", "extra": "x"}, {"kind": "step", "branch": 123},
               {"kind": "step", "branch": "a\nb"}, {"kind": "step", "v": 2, "branch": "b"},
               {"kind": "step", "v": True, "branch": "b"}, {"kind": "breaker", "store": "fleet"}):
    assert common.subject_mark(bad_in) == "", bad_in

# Reader refuses none, two lines, malformed lines, bad JSON, duplicate keys, bad SHAs and unknown versions.
m1 = common.subject_mark(samples[0])
m2 = common.subject_mark(samples[1])
for bad_txt in (
    None, "", "plain issue body with no marker",
    m1 + "\n" + m2,
    m1 + " " + m2,
    m1 + "\n<!-- regatta-subject: {broken -->",
    "prefix " + m1,
    m1 + " suffix",
    "<!-- regatta-subject: not-json -->",
    "<!-- regatta-subject: [] -->",
    '<!-- regatta-subject: {"v": 2, "kind": "step", "branch": "b"} -->',
    '<!-- regatta-subject: {"v": true, "kind": "step", "branch": "b"} -->',
    '<!-- regatta-subject: {"v": "1", "kind": "step", "branch": "b"} -->',
    '<!-- regatta-subject: {"kind": "step", "branch": "b"} -->',
    '<!-- regatta-subject: {"v": 1, "kind": "unknown", "branch": "b"} -->',
    '<!-- regatta-subject: {"v": 1, "kind": "step"} -->',
    '<!-- regatta-subject: {"v": 1, "kind": "step", "branch": "b", "extra": "x"} -->',
    '<!-- regatta-subject: {"v": 1, "kind": "step", "branch": ""} -->',
    '<!-- regatta-subject: {"v": 1, "kind": "step", "branch": 7} -->',
    '<!-- regatta-subject: {"v": 1, "kind": "step", "branch": "a\\nb"} -->',
    '<!-- regatta-subject: {"v": 1, "kind": "step", "branch": "b", "tip": "not40hex"} -->',
    '<!-- regatta-subject: {"v": 2, "v": 1, "kind": "step", "branch": "b"} -->',
    '<!-- regatta-subject: {"v": 1, "kind": "breaker", "store": "fleet", "breaker": "a-->b"} -->',
    '<!-- regatta-subject: {"v": 1, "kind": "breaker", "store": "fleet", "breaker": "a--!>b"} -->',
    "prefix\u2028" + m1,
    "prefix\x0b" + m1,
    "<!-- regatta-subject: " + ("[" * 2000) + ("]" * 2000) + " -->",
):
    assert common.subject_of(bad_txt) is None, bad_txt
PY
check "$?" 0 "  subject_mark, subject_of and unmark_subject unit cases"

echo "topic notes: tests/topic_notes.py (issue-loop S34), its cases and the three races of two writers side by side"
tn_pids=""; tn_n=0
for part in "Subjects Topics Settles" Interleavings.test_a_join_while_the_last_clear_closes \
    Interleavings.test_a_back_races_a_clear Interleavings.test_both_clear_at_once; do
  tn_log="${part%% *}"; tn_log="tn-${tn_log##*.}.log"
  # shellcheck disable=SC2086  # a part is one or more case names
  python3 -I "$M/tests/topic_notes.py" "$ROOT/modules" $part > "$T/$tn_log" 2>&1 &
  tn_pids="$tn_pids $!:$tn_log"
done
for pid in $tn_pids; do
  wait "${pid%%:*}"; rc=$?
  check "$rc" 0 "  topic_notes.py, ${pid#*:}"
  [ "$rc" = 0 ] || tail -40 "$T/${pid#*:}" | sed 's/^/    /'
  tn_n=$((tn_n + $(sed -n 's/^Ran \([0-9]*\) test.*/\1/p' "$T/${pid#*:}" | grep . || echo 0)))
done
check "$tn_n" "$(grep -c '^    def test_' "$M/tests/topic_notes.py")" "  every case of topic_notes.py is in one part"

# AGENTS.md loads into every session here and again after each compaction, so its size is a cost every turn pays;
# it held 27,070 bytes before agents-md-cap (2026-12-13) moved the long lists into docs/contract/. A bullet that grows
# past the cap moves its detail to a doc and keeps a pointer. The public twin has no AGENTS.md: skipped there.
AGENTS_MD_MAX=20000
echo "AGENTS.md stays within $AGENTS_MD_MAX bytes (loaded into every session)"
if [ -f "$ROOT/AGENTS.md" ]; then
  n=$(wc -c < "$ROOT/AGENTS.md" | tr -d ' ')
  check "$([ "$n" -le "$AGENTS_MD_MAX" ] && echo within || echo "$n bytes")" "within" \
    "  AGENTS.md: $n of $AGENTS_MD_MAX bytes (over: move a bullet's detail to docs/, keep a pointer)"
else
  echo "  skip no AGENTS.md here (the public twin)"
fi

echo "hand: a step handed to the owner, run under a pty and watched (tests/hand.py)"
mkdir -p "$T/hand-case" && python3 "$M/tests/hand.py" "$M/bin/hand" "$T/hand-case" || fails=$((fails+1))

echo "secrets paste: the owner's read, under a pty (tests/secrets_paste.py)"
mkdir -p "$T/paste-case" && python3 "$M/tests/secrets_paste.py" "$M/bin/secrets" "$T/paste-case" || fails=$((fails+1))
echo "secrets paste --hand: the step a session makes, and the owner's run of it (tests/secrets_hand.py)"
mkdir -p "$T/hand-paste" && python3 "$M/tests/secrets_hand.py" "$M/bin/secrets" "$T/hand-paste" || fails=$((fails+1))
out=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1] + "/hooks"); import common
a, b = (common.load_source("paste_" + n, "%s/bin/%s" % (sys.argv[1], n)).AGENT_MARKERS for n in ("hand", "secrets"))
print(bool(a) and a == b)' "$M")
check "$out" True "  the markers of an agent's shell: secrets and hand hold the same"

echo "the council's fence: tests/fence.sh (its own scratch HOME)"
bash "$M/tests/fence.sh" || fails=$((fails+1))

[ "$fails" -eq 0 ] && echo "core: all ok" || echo "core: $fails failed"
[ "$fails" -eq 0 ]
