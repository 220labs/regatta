#!/usr/bin/env bash
# shellcheck disable=SC2319 # a case reads the test it just ran: its status is the verdict checked
# knowledge-home's cases: where a repo's memory lives by the registry's flag (`where`), the move
# and the link (`adopt`) for each login dir, the knowledge repo's skeleton (`init`) and G2's check
# (`check`). Everything is a fixture: a scratch copy of the core and this module, a scratch home,
# projects folder, registry, vault and login dirs; no real memory is read or moved. No network.
#   bash modules/atlas/tests/knowledge-home.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
M="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$M/../.." && pwd)"
T=$(cd "$(mktemp -d)" && pwd -P); trap 'rm -rf "$T"' EXIT   # physical: the tool reports resolved paths
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(ATLAS[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset XDG_DATA_HOME ACCOUNTS_FILE
H="$T/u"; export HOME="$H" REGATTA_CONFIG="$T/cfg"; mkdir -p "$H" "$(cfg_own)"
mkdir -p "$(cfg_own wharf-runs)"; echo h1 > "$(cfg_own wharf-runs/host)"   # the host in every `.from-<host>-<login>` name
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
export GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=maintenance.auto GIT_CONFIG_VALUE_0=false GIT_CONFIG_KEY_1=gc.auto GIT_CONFIG_VALUE_1=0
fails=0

S="$T/root"; mkdir -p "$S/modules"
cp -R "$ROOT/modules/regatta" "$ROOT/modules/atlas" "$S/modules/"
KH="python3 $S/modules/atlas/bin/knowledge-home"
P="$H/projects"; mkdir -p "$P"
export CLAUDE_REPOS_JSON="$T/repos.json" ATLAS_VAULT="$T/vault" ACCOUNTS_FILE="$T/accounts.json"
mkdir -p "$T/vault/memory"; echo '{"accounts": []}' > "$ACCOUNTS_FILE"
cat > "$CLAUDE_REPOS_JSON" <<'EOF'
{"repos": {"acme-knowledge": {}, "acme/app": {}, "acme/site": {}, "acme/wiki": {}, "tools": {}, "other/site": {}, "loner": {}},
 "scopes": {"acme": {"file": "acme.code-workspace", "repos": ["acme-knowledge", "acme/*"], "confidential": true},
            "open": {"file": "open.code-workspace", "repos": ["tools", "other/site"]}}}
EOF
repo() { mkdir -p "$P/$1" && git -C "$P/$1" init -q -b main && git -C "$P/$1" commit -q --allow-empty -m init; }
slug() { python3 -c "import re,sys;print(re.sub('[^A-Za-z0-9]','-',sys.argv[1]))" "$1"; }
# a login dir whose settings.json runs the hook: check faults on a plain folder there, notes it elsewhere (D1-B)
wire() { local d; for d in "$@"; do mkdir -p "$d"; printf '{"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "python3 \\"%s\\""}]}]}}\n' "$S/modules/atlas/hooks/memory_links.py" > "$d/settings.json"; done; }
repo acme/app; repo tools
C1="$T/login1"; mkdir -p "$C1/projects"

echo "where: the registry's flag picks the home"
check "$($KH where "$P/tools" | cut -f1,2)" "$T/vault/memory/tools	vault" "an open scope's repo: the vault's memory/<repo>"
check "$($KH where "$P/acme/app" | cut -f1,2,3)" "$P/acme-knowledge/memory/app	node	acme" "a confidential scope's repo: its anchor's memory/<repo>"
mkdir -p "$T/loose"; git -C "$T/loose" init -q -b main
check "$($KH where "$T/loose" | cut -f2)" "vault" "a repo the registry lacks: the vault, as before"
git -C "$P/acme/app" worktree add -q "$P/acme/app/.claude/worktrees/w" -b w 2>/dev/null
check "$($KH where "$P/acme/app/.claude/worktrees/w" | cut -f1)" "$P/acme-knowledge/memory/app" "  a worktree folds into its repo"
check "$(cd "$T" && $KH where "$P/tools" --vault vault | cut -f1)" "$T/vault/memory/tools" "  a relative --vault is made absolute"
python3 - "$CLAUDE_REPOS_JSON" "$T/pre.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["scopes"] = {"pre": {"repos": ["tools", "acme/app"]}, **d["scopes"]}
json.dump(d, open(sys.argv[2], "w"))
PY
check "$(CLAUDE_REPOS_JSON="$T/pre.json" $KH where "$P/acme/app" | cut -f2,3)" "node	acme" "  a repo in an open scope listed first and a confidential one: the node"
printf '{"repos": {"acme/app": {}' > "$T/torn.json"
CLAUDE_REPOS_JSON="$T/torn.json" $KH where "$P/acme/app" >/dev/null 2>"$T/torn.err"; check $? 1 "  a registry that does not read: refused, never the vault"
grep -q "cannot be read" "$T/torn.err"; check $? 0 "  and says so"
CLAUDE_REPOS_JSON="$T/torn.json" $KH check >/dev/null 2>&1; check $? 1 "  check fails on it too"
CLAUDE_REPOS_JSON="$T/gone.json" $KH where "$P/acme/app" >/dev/null 2>&1; check $? 1 "  a registry named but gone: refused too"
python3 - "$CLAUDE_REPOS_JSON" "$T/unlisted.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["scopes"]["acme"]["repos"].append("acme/new")
json.dump(d, open(sys.argv[2], "w"))
PY
repo acme/new
check "$(CLAUDE_REPOS_JSON="$T/unlisted.json" $KH where "$P/acme/new" | cut -f2,3)" "node	acme" "  a member the scope names but repos lacks: still the node"

echo "adopt: an open repo, into the vault (bootstrap.sh adopt-memory's old behaviour)"
s=$(slug "$P/tools"); mkdir -p "$C1/projects/$s/memory"; echo m > "$C1/projects/$s/memory/note.md"
$KH adopt "$P/tools" --config-dir "$C1" >/dev/null; check $? 0 "exit 0"
check "$(cat "$T/vault/memory/tools/note.md" 2>/dev/null)" m "  the folder moved into the vault"
check "$(readlink "$C1/projects/$s/memory")" "$T/vault/memory/tools" "  and is linked back"
$KH adopt "$P/tools" --config-dir "$C1" | grep -q '^  ok '; check $? 0 "  a second run: ok, nothing moved"

echo "adopt: a confidential repo needs its knowledge repo"
s=$(slug "$P/acme/app"); mkdir -p "$C1/projects/$s/memory"; echo secret > "$C1/projects/$s/memory/n.md"
$KH adopt "$P/acme/app" --config-dir "$C1" 2>"$T/e1"; check $? 1 "the anchor not on this Mac: refused"
grep -q "not on this Mac" "$T/e1"; check $? 0 "  and says so"
check "$(cat "$C1/projects/$s/memory/n.md")" secret "  nothing moved"

echo "init: the knowledge repo's skeleton"
$KH init acme --dry-run >"$T/dry"; check $? 0 "--dry-run: exit 0"
[ ! -e "$P/acme-knowledge" ]; check $? 0 "  and writes nothing"
$KH init nope 2>/dev/null; check $? 1 "a scope the registry lacks: refused"
$KH init acme >"$T/init"; check $? 0 "a new knowledge repo: exit 0"
for f in docs/README.md .claude/workflow.json .gitignore; do
  [ -f "$P/acme-knowledge/$f" ]; check $? 0 "  $f written"
done
# the plain PR workflow every scope's knowledge repo but the vault runs (the owner, 2026-10-31): no merge key
check "$(python3 -c "import json,sys;print(json.dumps(json.load(open(sys.argv[1]))))" "$P/acme-knowledge/.claude/workflow.json")" \
  '{"checkpoint": true, "main": "main", "autofinish": "all", "records": ["docs/", "TODO.md"], "in_place": ["memory/", "dreams/", "evolve/"], "autofinish_exclude": [".claude/workflow.json"]}' \
  "  the workflow: autofinish all, docs/ and TODO.md records, memory/, dreams/ and evolve/ in place, its own file excluded, no merge"
check "$(git -C "$P/acme-knowledge" log --oneline | wc -l | tr -d ' ')|$(git -C "$P/acme-knowledge" status --porcelain | wc -l | tr -d ' ')" "1|0" "  committed on main, one commit, clean"
for e in .claude/worktrees/ memory/ dreams/ evolve/; do
  git -C "$P/acme-knowledge" check-ignore -q "${e}x"; check $? 0 "  $e ignored"
done
r=0; [ -d "$P/acme-knowledge/memory" ] || r=1; check "$r" 0 "  memory/ made, for adopt"
check "$(git -C "$P/acme-knowledge" ls-files memory dreams evolve | wc -l | tr -d ' ')" 0 "  nothing in place tracked: /finish takes the PR road"
# aurora's `evolve where` reads the anchor's in_place for dreams/ and evolve/: a home init builds is ready past it
# (evolve-in-place-followups, 2026-11-29: every home read `ready no — evolve/ not in the anchor's in_place`)
if [ -f "$ROOT/modules/aurora/bin/evolve" ]; then
  cp -R "$ROOT/modules/aurora" "$S/modules/"; git init -q "$T/ev-vault"
  cat > "$T/ev-ready.py" <<'PY'
import importlib.machinery, importlib.util, sys, types
from pathlib import Path
ld = importlib.machinery.SourceFileLoader("evolve_kh", sys.argv[1])
ev = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(ev)
sc = types.SimpleNamespace(profile_error=None, anchor=Path(sys.argv[2]), label="acme", confidential=False, vault_records=False)
print(ev.scope_readiness(sc, Path(sys.argv[3])))
PY
  check "$(python3 "$T/ev-ready.py" "$S/modules/aurora/bin/evolve" "$P/acme-knowledge" "$T/ev-vault" 2>&1)" None \
    "  evolve's scope_readiness on the home init built: ready (dreams/ and evolve/ in its in_place)"
  rm -rf "$S/modules/aurora" "$T/ev-vault" "$T/ev-ready.py"
else
  echo "  skip evolve's scope_readiness: aurora is not in this tree"
fi
echo n > "$P/acme-knowledge/memory/note.md"
check "$(git -C "$P/acme-knowledge" status --porcelain | wc -l | tr -d ' ')" 0 "  a memory written on main leaves the tree clean"
rm "$P/acme-knowledge/memory/note.md"
check "$(python3 "$S/modules/atlas/bin/docs-index" check --repo "$P/acme-knowledge" 2>&1 | grep -c '^ERROR')" 0 "  docs-index maps its docs/: no problem"
check "$(python3 "$S/modules/atlas/bin/docs-index" mode --repo "$P/acme-knowledge")" dry "  the map starts dry"
$KH init acme | grep -q "already holds"; check $? 0 "a second run writes nothing"
mkdir -p "$P/acme-knowledge/dreams"; echo dream > "$P/acme-knowledge/dreams/2026-11-23.md"
git -C "$P/acme-knowledge" add -f dreams/2026-11-23.md; git -C "$P/acme-knowledge" commit -qm 'a landed dream'
out=$($KH init acme); rc=$?
check "$rc|$(echo "$out" | grep -c 'dreams/ is tracked')|$(echo "$out" | grep -c 'already holds')" "0|0|1" \
  "  a dream the scope's pass landed past the ignore line: still ok, never 'untrack it' (the landing review)"
git -C "$P/acme-knowledge" rm -q dreams/2026-11-23.md; git -C "$P/acme-knowledge" commit -qm 'dream away'
repo tools2; mkdir -p "$P/tools2/.claude"; echo '{"checkpoint": true, "in_place": ["notes/"]}' > "$P/tools2/.claude/workflow.json"
python3 - "$CLAUDE_REPOS_JSON" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["repos"]["tools2"] = {}; d["scopes"]["t2"] = {"file": "t2.code-workspace", "repos": ["tools2"]}
json.dump(d, open(sys.argv[1], "w"))
PY
out=$($KH init t2); rc=$?
check "$rc|$(echo "$out" | grep -c 'no memory/ in in_place')" "1|1" "an existing workflow.json without memory/ in place: named, exit 1"
check "$(cat "$P/tools2/.claude/workflow.json")" '{"checkpoint": true, "in_place": ["notes/"]}' "  and never rewritten"
echo "$out" | grep -q "missing — add it on a claude/\* branch of tools2"; check $? 0 "  an existing checkout: each missing file named for a branch"
echo "$out" | grep -q 'has no dreams/ in in_place — add "dreams/" to its "in_place" list on a claude/\* branch of tools2'; check $? 0 \
  "  dreams/ missing from in_place: named with the exact edit, so scope-pass's not-ready points somewhere true (S2 review, 15)"
echo "$out" | grep -q 'has no evolve/ in in_place — add "evolve/" to its "in_place" list on a claude/\* branch of tools2'; check $? 0 \
  "  evolve/ too: aurora's evolve where asks for it beside dreams/"
[ ! -e "$P/tools2/memory" ] && [ ! -e "$P/tools2/docs" ] && [ ! -e "$P/tools2/.gitignore" ]; check $? 0 "  and nothing written on its main"
$KH init t2 --dry-run >/dev/null; check $? 1 "  --dry-run gives the real run's answer"
echo .claude/ > "$P/tools2/.gitignore"
out=$($KH init t2)
check "$(echo "$out" | grep -c '.gitignore is missing')" 0 "  worktrees ignored in another spelling: not missing"
check "$(echo "$out" | grep -c 'gitignore lacks memory/, dreams/, evolve/ — add them on a claude/\* branch of tools2')" 1 "  the ignore lines it lacks: named"
r=0; [ ! -e "$P/tools2/memory" ] || r=1; check "$r" 0 "  memory/ not ignored: never made on its main"
gi() { printf '%s' "$2" > "$P/$1/.gitignore" && git -C "$P/$1" add .gitignore && git -C "$P/$1" commit -qm gitignore; }   # init reads HEAD's .gitignore
gi tools2 '.claude/
memory/
dreams/
'
$KH init t2 >/dev/null
r=0; [ -d "$P/tools2/memory" ] || r=1; check "$r" 0 "  memory/ ignored but absent (a fresh clone): made, nothing tracked changes"
check "$(git -C "$P/tools2" status --porcelain --untracked-files=all | grep -c memory)" 0 "  and it shows in no status"
rm -rf "$P/tools2/memory"; gi tools2 '.claude/
memory/
'
out=$($KH init t2)
check "$([ -d "$P/tools2/memory" ] && echo made)|$(echo "$out" | grep -c 'lacks dreams/, evolve/ — add them')" "made|1" "  memory/ ignored, dreams/ not: memory/ made, the dreams/ and evolve/ lines named"
rm -rf "$P/tools2/memory"; git -C "$P/tools2" rm -q .gitignore; git -C "$P/tools2" commit -qm 'no gitignore'
echo "init: the old init's shape, half converted (round 2 of the landing review)"
cp "$P/tools2/.claude/workflow.json" "$T/t2wf"
echo '{"checkpoint": true, "merge": "auto", "in_place": ["memory/", "dreams/"]}' > "$P/tools2/.claude/workflow.json"
mkdir -p "$P/tools2/memory"; echo note > "$P/tools2/memory/README.md"
git -C "$P/tools2" add memory/README.md; git -C "$P/tools2" commit -qm 'old shape: memory tracked'
gi tools2 '.claude/
memory/
dreams/
'
out=$($KH init t2); rc=$?
check "$rc|$(echo "$out" | grep -c 'holds a merge key — drop it')|$(echo "$out" | grep -c 'memory/ is tracked — untrack it with `git rm -r --cached memory`')|$(echo "$out" | grep -c 'already holds')" \
  "1|1|1|0" "  ignore lines added, memory/ still tracked and merge kept: both named, never ok"
git -C "$P/tools2" rm -r -q --cached memory; git -C "$P/tools2" commit -qm 'untrack memory'
echo '{"checkpoint": true, "in_place": ["memory/", "dreams/"]}' > "$P/tools2/.claude/workflow.json"
out=$($KH init t2)
check "$(echo "$out" | grep -c 'merge key')|$(echo "$out" | grep -c 'is tracked — untrack')" "0|0" "  converted: neither named"
cp "$T/t2wf" "$P/tools2/.claude/workflow.json"; rm -rf "$P/tools2/memory"
git -C "$P/tools2" rm -q .gitignore; git -C "$P/tools2" commit -qm 'no gitignore'

echo "check: G2"
out=$($KH check --config-dir "$C1"); rc=$?
check "$rc" 1 "a confidential repo's memory still a folder outside the node: exit 1"
echo "$out" | grep -q "is a folder outside acme's node"; check $? 0 "  named, with the adopt line"

echo "adopt: a confidential repo into its node"
$KH adopt "$P/acme/app" --config-dir "$C1" >/dev/null; check $? 0 "exit 0"
check "$(cat "$P/acme-knowledge/memory/app/n.md" 2>/dev/null)" secret "  the folder moved into <anchor>/memory/app"
check "$(readlink "$C1/projects/$s/memory")" "$P/acme-knowledge/memory/app" "  and is linked back"
out=$($KH check --config-dir "$C1"); check $? 0 "check: clean"
echo "$out" | head -1 | grep -q '^✓ memory homes: 1 confidential scope,'; check $? 0 "  its first line, for bootstrap.sh"
git -C "$P/acme-knowledge" remote add origin https://github.com/o/acme-knowledge.git
out=$($KH check --config-dir "$C1"); rc=$?
check "$rc|$(echo "$out" | grep -c 'has no .github/workflows/automerge.yml on its main')" "0|1" \
  "  an anchor on GitHub with no automerge: a note, its records pull requests wait for a hand merge (S2's third review)"
git -C "$P/acme-knowledge" remote remove origin

echo "adopt: one move per real projects folder, a link from the vault rehomed"
C2="$T/login2"; mkdir -p "$C2"; ln -s "$C1/projects" "$C2/projects"
$KH adopt "$P/acme/app" --config-dir "$C1" --config-dir "$C2" | grep -c '^  ok ' | grep -qx 1; check $? 0 "a login dir linking its projects to another's is acted on once"
repo acme/site; s2=$(slug "$P/acme/site")
mkdir -p "$T/vault/memory/site"; echo old > "$T/vault/memory/site/x.md"
mkdir -p "$C1/projects/$s2"; ln -s "$T/vault/memory/site" "$C1/projects/$s2/memory"
out=$($KH check --config-dir "$C1"); rc=$?
check "$rc|$(echo "$out" | grep -c 'outside acme.s node')" "1|1" "check: a link into the vault, outside the node"
check "$(echo "$out" | grep -c 'the vault holds')" 0 "  site is also an open repo's name: the vault's copy is not counted twice"
out=$($KH adopt "$P/acme/site" --config-dir "$C1"); rc=$?
check "$rc|$(echo "$out" | grep -c 'also the memory of repo other/site')" "1|1" "adopt: a vault folder an open repo shares never moves into the node"
check "$(cat "$T/vault/memory/site/x.md")|$(readlink "$C1/projects/$s2/memory")" "old|$T/vault/memory/site" "  nothing moved, the link left"
python3 - "$CLAUDE_REPOS_JSON" "$T/beta.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); del d["repos"]["other/site"]; d["scopes"]["open"]["repos"] = ["tools"]
d["repos"]["beta-knowledge"] = {}; d["repos"]["beta/site"] = {}
d["scopes"]["beta"] = {"repos": ["beta-knowledge", "beta/site"], "confidential": True}
json.dump(d, open(sys.argv[2], "w"))
PY
out=$(CLAUDE_REPOS_JSON="$T/beta.json" $KH adopt "$P/acme/site" --config-dir "$C1"); rc=$?
check "$rc|$(echo "$out" | grep -c 'also the memory of repo beta/site')" "1|1" "  nor one another confidential scope's repo shares"
rm "$C1/projects/$s2/memory"; rm -rf "$T/vault/memory/site"
repo acme/wiki; s5=$(slug "$P/acme/wiki")
mkdir -p "$T/vault/memory/wiki"; echo old > "$T/vault/memory/wiki/x.md"
mkdir -p "$C1/projects/$s5" "$H/.claude/projects/$s5"
ln -s "$T/vault/memory/wiki" "$C1/projects/$s5/memory"; ln -s "$T/vault/memory/wiki" "$H/.claude/projects/$s5/memory"
$KH adopt "$P/acme/wiki" --config-dir "$C1" | grep -q 'rehome'; check $? 0 "adopt: the vault's folder moved to the node"
check "$(cat "$P/acme-knowledge/memory/wiki/x.md")|$(readlink "$C1/projects/$s5/memory")" "old|$P/acme-knowledge/memory/wiki" "  its content in the node, the link re-pointed"
[ ! -e "$T/vault/memory/wiki" ]; check $? 0 "  and gone from the vault"
check "$(readlink "$H/.claude/projects/$s5/memory")" "$P/acme-knowledge/memory/wiki" "  a login dir not named that linked to it: re-pointed too"
rm -rf "$H/.claude/projects/$s5"
mkdir -p "$T/vault/memory/acme-knowledge"
out=$($KH check --config-dir "$C1"); rc=$?
check "$rc|$(echo "$out" | grep -c 'the vault holds')" "1|1" "check: the vault's memory/<repo> of a confidential repo is a fault"
rmdir "$T/vault/memory/acme-knowledge"

echo "adopt: a home that holds files beside a folder — merged, nothing in the home overwritten (memory-links)"
repo acme/extra 2>/dev/null; python3 - "$CLAUDE_REPOS_JSON" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["repos"]["acme/extra"] = {}; json.dump(d, open(sys.argv[1], "w"))
PY
s3=$(slug "$P/acme/extra"); src="$C1/projects/$s3/memory"; hm="$P/acme-knowledge/memory/extra"; mkdir -p "$src" "$hm"
echo a > "$src/a.md"; echo s > "$src/same.md"; echo mine > "$src/clash.md"
printf -- '- [A](a.md) — a\n- [C](clash.md) — c\n- [S](same.md) — s\n' > "$src/MEMORY.md"
echo b > "$hm/b.md"; echo s > "$hm/same.md"; echo theirs > "$hm/clash.md"
printf -- '- [B](b.md) — b\n- [S](same.md) — s' > "$hm/MEMORY.md"
out=$($KH adopt "$P/acme/extra" --config-dir "$C1" --dry-run); rc=$?
check "$rc|$(echo "$out" | grep -c '^  would merge ')" "0|1" "--dry-run: would merge"
[ -d "$src" ] && [ ! -L "$src" ] && [ ! -e "$hm/a.md" ]; check $? 0 "  and moves nothing"
out=$($KH adopt "$P/acme/extra" --config-dir "$C1"); rc=$?
check "$rc" 0 "exit 0"
echo "$out" | grep -q "merge .*1 moved, 1 the same, 1 renamed .from-h1-login1, MEMORY.md +2 lines"; check $? 0 "  one line says what moved"
check "$(cat "$hm/a.md")|$(cat "$hm/b.md")|$(cat "$hm/same.md")|$(cat "$hm/clash.md")|$(cat "$hm/clash.from-h1-login1.md" 2>/dev/null)" "a|b|s|theirs|mine" \
  "  a file the home lacks moved in; one that differs beside it, never over it"
check "$(cat "$hm/MEMORY.md")" "- [B](b.md) — b
- [S](same.md) — s
- [A](a.md) — a
- [C](clash.from-h1-login1.md) — c" "  MEMORY.md: the home's lines kept, the folder's new ones appended, the renamed file's pointer re-pointed"
check "$(readlink "$src")" "$hm" "  the emptied folder is the link"
$KH adopt "$P/acme/extra" --config-dir "$C1" | grep -q '^  ok '; check $? 0 "  a second run: ok"
rm -rf "$C1/projects/$s3"
$KH adopt "$P/acme/extra" --dry-run --config-dir "$C1" | grep -q '^  would create'; check $? 0 "--dry-run says what it would do"
[ ! -e "$C1/projects/$s3/memory" ]; check $? 0 "  and does nothing"

echo "adopt: an empty home is taken over"
repo loner; s6=$(slug "$P/loner"); CA="$T/la"; CB="$T/lb"; mkdir -p "$CA/projects" "$CB/projects/$s6/memory"; echo n > "$CB/projects/$s6/memory/n.md"
$KH adopt "$P/loner" --config-dir "$CA" --config-dir "$CB" >/dev/null; check $? 0 "a login dir with no memory first, one with a folder second: exit 0"
check "$(cat "$T/vault/memory/loner/n.md" 2>/dev/null)|$(readlink "$CA/projects/$s6/memory")|$(readlink "$CB/projects/$s6/memory")" "n|$T/vault/memory/loner|$T/vault/memory/loner" "  the folder moved in, both linked"

echo "adopt: the landing review's cases (2026-10-22)"
repo acme/unreg; su=$(slug "$P/acme/unreg"); mkdir -p "$C1/projects/$su/memory"; echo u > "$C1/projects/$su/memory/u.md"
$KH where "$P/acme/unreg" >/dev/null 2>&1; check $? 1 "a clone under a confidential glob the registry lacks: no home, never the vault"
$KH adopt "$P/acme/unreg" --config-dir "$C1" 2>/dev/null; check $? 1 "  adopt: refused"
[ -d "$C1/projects/$su/memory" ] && [ ! -L "$C1/projects/$su/memory" ] && [ ! -e "$T/vault/memory/unreg" ]; check $? 0 "  nothing moved"
rm -rf "$C1/projects/$su"
python3 - "$CLAUDE_REPOS_JSON" <<'PY2'
import json, sys
d = json.load(open(sys.argv[1])); d["repos"].update({"acme/two": {}, "acme/three": {}, "acme/four": {}}); json.dump(d, open(sys.argv[1], "w"))
PY2
repo acme/two; st=$(slug "$P/acme/two"); CA2="$T/la2"; CB2="$T/lb2"; mkdir -p "$CA2/projects/$st/memory" "$CB2/projects/$st/memory"; echo n > "$CA2/projects/$st/memory/n.md"
$KH adopt "$P/acme/two" --config-dir "$CA2" --config-dir "$CB2" >/dev/null; check $? 0 "a folder first, an empty folder second: exit 0"
check "$(cat "$P/acme-knowledge/memory/two/n.md" 2>/dev/null)|$(readlink "$CB2/projects/$st/memory")" "n|$P/acme-knowledge/memory/two" "  the folder moved in, the empty one linked"
repo acme/three; s8=$(slug "$P/acme/three"); CA3="$T/la3"; CB3="$T/lb3"; mkdir -p "$CA3/projects/$s8/memory" "$CB3/projects/$s8" "$T/vault/memory/three"
echo a > "$CA3/projects/$s8/memory/a.md"; echo v > "$T/vault/memory/three/v.md"; ln -s "$T/vault/memory/three" "$CB3/projects/$s8/memory"
$KH adopt "$P/acme/three" --config-dir "$CA3" --config-dir "$CB3" --dry-run >/dev/null 2>&1; check $? 1 "a folder in one login, a link to a full old home in another: --dry-run refuses"
$KH adopt "$P/acme/three" --config-dir "$CA3" --config-dir "$CB3" >/dev/null 2>&1; check $? 1 "  the real run too, up front"
check "$(cat "$CA3/projects/$s8/memory/a.md")|$(readlink "$CB3/projects/$s8/memory")" "a|$T/vault/memory/three" "  nothing moved"
rm -rf "$CA3" "$CB3" "$T/vault/memory/three"
repo acme/four; s9=$(slug "$P/acme/four"); mkdir -p "$C1/projects/$s9"; ln -s "$P/acme-knowledge/memory/four" "$C1/projects/$s9/memory"
$KH adopt "$P/acme/four" --config-dir "$C1" >/dev/null; check $? 0 "a link to the node's folder, the folder missing (a fresh clone): exit 0"
[ -d "$P/acme-knowledge/memory/four" ]; check $? 0 "  the folder created"
python3 - "$CLAUDE_REPOS_JSON" "$T/twin.json" <<'PY2'
import json, sys
d = json.load(open(sys.argv[1])); d["repos"]["acme/old/app"] = {}; json.dump(d, open(sys.argv[2], "w"))
PY2
repo acme/old/app
CLAUDE_REPOS_JSON="$T/twin.json" $KH adopt "$P/acme/old/app" --config-dir "$C1" 2>/dev/null; check $? 1 "two members of one scope with one folder name: refused"
[ ! -e "$C1/projects/$(slug "$P/acme/old/app")/memory" ]; check $? 0 "  nothing linked"
CLAUDE_REPOS_JSON="$T/twin.json" $KH check --config-dir "$C1" | grep -q "app is the folder name of 2"; check $? 0 "  check names it"

echo "adopt: a confidential scope with no anchor"
python3 - "$CLAUDE_REPOS_JSON" "$T/glob.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["repos"]["g/x"] = {}; d["scopes"]["g"] = {"repos": ["g/*"], "confidential": True}
json.dump(d, open(sys.argv[2], "w"))
PY
repo g/x; s7=$(slug "$P/g/x"); mkdir -p "$C1/projects/$s7/memory"; echo s > "$C1/projects/$s7/memory/s.md"
CLAUDE_REPOS_JSON="$T/glob.json" $KH where "$P/g/x" >/dev/null 2>&1; check $? 1 "where: no home, never the vault"
CLAUDE_REPOS_JSON="$T/glob.json" $KH adopt "$P/g/x" --config-dir "$C1" 2>/dev/null; check $? 1 "adopt: refused"
[ -d "$C1/projects/$s7/memory" ] && [ ! -L "$C1/projects/$s7/memory" ] && [ ! -e "$T/vault/memory/x" ]; check $? 0 "  nothing moved"
rm -rf "$C1/projects/$s7"

echo "the login dirs by default"
s4=$(slug "$P/tools2"); mkdir -p "$H/.claude/projects/$s4/memory"
CLAUDE_CONFIG_DIR="$C1" $KH adopt "$P/tools2" >/dev/null
[ -d "$H/.claude/projects/$s4/memory" ] && [ ! -L "$H/.claude/projects/$s4/memory" ]; check $? 0 "\$CLAUDE_CONFIG_DIR set: only that dir is touched"
rm -rf "$T/vault/memory/tools2" "$C1/projects/$s4"
$KH adopt "$P/tools2" >/dev/null
[ -L "$H/.claude/projects/$s4/memory" ]; check $? 0 "unset: every login dir here (the home folder's .claude)"
mkdir -p "$H/.claude/projects/$(slug "$P/acme/app")/memory"
CLAUDE_CONFIG_DIR="$C1" $KH check | grep -q "$H/.claude/projects/.* is a folder outside"; check $? 0 "check reads every login dir, \$CLAUDE_CONFIG_DIR set or not"
rm -rf "$H/.claude/projects/$(slug "$P/acme/app")"

echo "check: the knowledge repo's own state"
mv "$P/acme-knowledge/.claude/workflow.json" "$T/wf"
$KH check --config-dir "$C1" | grep -q 'workflow.json is missing'; check $? 0 "no workflow.json in the node: a fault"
mv "$T/wf" "$P/acme-knowledge/.claude/workflow.json"
mv "$P/acme-knowledge" "$T/away"
out=$($KH check --config-dir "$C1"); rc=$?
check "$rc|$(echo "$out" | grep -c 'not on this Mac')" "0|1" "the anchor not here: a note; links into its path are no fault"
mv "$T/away" "$P/acme-knowledge"
echo "a fresh clone: memory/ ignored and absent (the landing review, 2026-11-23)"
mv "$P/acme-knowledge/memory" "$T/mem-away"
out=$($KH check --config-dir "$C1"); rc=$?
check "$(echo "$out" | grep -c 'no memory/ yet (git-ignored')|$(echo "$out" | grep -c 'has no memory/ —')" "1|0" "check: a note, never the fault"
$KH init acme --dry-run | grep -c 'already holds' | grep -qx 0; check $? 0 "  init --dry-run says would make, never ok"
echo "$out" | grep -q "memory links to .*, which is missing (memory/ is git-ignored"; check $? 0 "  a login's link into the absent memory/: named, with adopt"
out=$(CLAUDE_REPOS_JSON="$T/twin.json" $KH adopt "$P/acme/old/app" --config-dir "$C1" 2>/dev/null); rc=$?
made=0; [ -e "$P/acme-knowledge/memory" ] && made=1; check "$rc|$made|$(echo "$out" | grep -c '^made')" "1|0|0" "  adopt refused (twins): memory/ not made"
cp "$P/acme-knowledge/.gitignore" "$T/gi"; grep -v '^memory/$' "$T/gi" > "$P/acme-knowledge/.gitignore"
git -C "$P/acme-knowledge" commit -qam 'memory/ not ignored'
printf 'memory/\n' > "$T/global-excludes"; echo 'memory/' >> "$P/acme-knowledge/.gitignore"
out=$(GIT_CONFIG_COUNT=3 GIT_CONFIG_KEY_2=core.excludesFile GIT_CONFIG_VALUE_2="$T/global-excludes" $KH init acme 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'lacks memory/')|$(echo "$out" | grep -c '^  made')" "1|1|0" \
  "  init: neither a global excludes file nor an uncommitted line is the home's committed .gitignore"
cp "$T/gi" "$P/acme-knowledge/.gitignore"; git -C "$P/acme-knowledge" commit -qam 'memory/ ignored again'
out=$($KH init acme 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'made .*memory/')|$(echo "$out" | grep -c 'already holds')" "0|1|0" "  init makes it, and never says it already held it"
mv "$P/acme-knowledge/memory/app" "$T/app-away" 2>/dev/null || true
out=$($KH check --config-dir "$C1")
echo "$out" | grep -q "which is missing (its folder .*/memory/app is missing)"; check $? 0 "  memory/ here, a member's folder gone: named as that, never a fresh clone"
[ -d "$T/app-away" ] && mv "$T/app-away" "$P/acme-knowledge/memory/app"
rm -rf "$P/acme-knowledge/memory"
cp "$P/acme-knowledge/.claude/workflow.json" "$T/wf2"; python3 - "$P/acme-knowledge/.claude/workflow.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["in_place"] = ["dreams/"]; json.dump(d, open(sys.argv[1], "w"))
PY
$KH check --config-dir "$C1" >/dev/null; check $? 1 "  the rest is still checked: a workflow.json without memory/ in place fails"
cp "$T/wf2" "$P/acme-knowledge/.claude/workflow.json"
$KH adopt "$P/acme/app" --config-dir "$C1" | grep -q '^made .*memory/ (git-ignored)'; check $? 0 "adopt makes it"
r=0; [ -d "$P/acme-knowledge/memory" ] || r=1; check "$r" 0 "  and it is there"
rm -rf "$P/acme-knowledge/memory"; echo f > "$P/acme-knowledge/memory"
out=$($KH init acme 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'is not a folder')|$(echo "$out" | grep -c Traceback)" "1|1|0" "init: a memory that is a file is a fault, no traceback"
rm "$P/acme-knowledge/memory"; mv "$T/mem-away" "$P/acme-knowledge/memory"
python3 - "$CLAUDE_REPOS_JSON" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["scopes"]["acme"]["confidential"] = False; json.dump(d, open(sys.argv[1], "w"))
PY
out=$($KH check --config-dir "$C1"); check $? 0 "no confidential scope: clean"
check "$($KH where "$P/acme/app" | cut -f2)" vault "  the flag off: the vault is the home again"
$KH adopt "$P/acme/app" --config-dir "$C1" | grep -q rehome; check $? 0 "  and adopt moves it back"

echo "adopt --all: every registered repo here, in every login dir (memory-links)"
cat > "$T/all.json" <<'EOF'
{"repos": {"n1": {}, "n2": {}, "gone": {}, "c-knowledge": {}, "c/cw": {}, "d/app2": {}},
 "scopes": {"c": {"repos": ["c-knowledge", "c/*"], "confidential": true},
            "d": {"repos": ["d-knowledge", "d/app2"], "confidential": true}}}
EOF
repo n1; repo n2; CLAUDE_REPOS_JSON="$T/all.json" $KH init c >/dev/null; repo c/cw; repo d/app2
KA="env CLAUDE_REPOS_JSON=$T/all.json $KH"
L1="$T/all1"; L2="$T/all2"; mkdir -p "$L1" "$L2/projects/$(slug "$P/n1")/memory" "$L1/projects/$(slug "$P/n1")/memory" "$T/vault/memory/n1"
echo one > "$L1/projects/$(slug "$P/n1")/memory/x.md"; echo two > "$L2/projects/$(slug "$P/n1")/memory/x.md"; echo y > "$T/vault/memory/n1/y.md"
$KA adopt --all --dry-run --config-dir "$L1" --config-dir "$L2" >/dev/null; check $? 0 "--dry-run: exit 0"
[ ! -e "$L1/projects/$(slug "$P/n2")" ] && [ ! -L "$L1/projects/$(slug "$P/n1")/memory" ]; check $? 0 "  and changes nothing"
out=$($KA adopt --all --show-confidential --config-dir "$L1" --config-dir "$L2"); rc=$?
check "$rc" 0 "a fresh login dir and two plain folders: exit 0"
check "$(readlink "$L1/projects/$(slug "$P/n2")/memory")|$(readlink "$L1/projects/$(slug "$P/c/cw")/memory")" \
  "$T/vault/memory/n2|$P/c-knowledge/memory/cw" "  the fresh dir linked: an open repo to the vault, a confidential one to its node"
check "$(readlink "$L1/projects/$(slug "$P/n1")/memory")|$(readlink "$L2/projects/$(slug "$P/n1")/memory")" "$T/vault/memory/n1|$T/vault/memory/n1" \
  "  both plain folders linked"
check "$(cat "$T/vault/memory/n1/y.md")|$(cat "$T/vault/memory/n1/x.md")|$(cat "$T/vault/memory/n1/x.from-h1-all2.md" 2>/dev/null)" "y|one|two" \
  "  both merged into the home that held a file already, nothing overwritten"
[ ! -e "$L1/projects/$(slug "$P/d/app2")/memory" ] && [ ! -e "$T/vault/memory/app2" ]; check $? 0 "  a confidential repo whose knowledge repo is not here: left, never the vault"
echo "$out" | grep -q "d/app2: .*not on this Mac"; check $? 0 "  and said as a note"
[ ! -e "$L1/projects/$(slug "$P/gone")" ]; check $? 0 "  a registered repo not checked out here: nothing made"
check "$($KA adopt --all --quiet --config-dir "$L1" --config-dir "$L2")" "" "--quiet, a second run: prints nothing"
$KA adopt --all --quiet --config-dir "$T/nope" >/dev/null; [ ! -e "$T/nope" ]; check $? 0 "a login dir that does not exist: never made"
rm "$L1/projects/$(slug "$P/n2")/memory" && mkdir "$L1/projects/$(slug "$P/n2")/memory"
echo z > "$L1/projects/$(slug "$P/n2")/memory/z.md"
out=$($KA check --config-dir "$L1" --config-dir "$L2"); rc=$?
check "$rc|$(echo "$out" | grep -c -- "$(slug "$P/n2")/memory is a plain folder.*memory_links.py yet, TODO.md \\[memory-links-wiring\\]")" "0|1" \
  "check: a plain folder in a login dir that does not run the hook is a note, naming the wiring (D1-B)"
echo "$out" | head -1 | grep -q '1 plain folder where the hook is not wired (noted below)$'; check $? 0 "  its first line counts it"
echo '{"permissions": {"allow": ["Bash(python3 memory_links.py)"]}}' > "$L1/settings.json"
$KA check --config-dir "$L1" --config-dir "$L2" >/dev/null; check $? 0 "  a settings.json naming the hook outside hooks: still a note"
echo '{"hooks": ' > "$L1/settings.json"
$KA check --config-dir "$L1" --config-dir "$L2" >/dev/null; check $? 0 "  a settings.json that does not read: a note, never a crash"
wire "$L1"
out=$($KA check --config-dir "$L1" --config-dir "$L2"); rc=$?
check "$rc|$(echo "$out" | grep -c -- "$(slug "$P/n2")/memory is a plain folder")" "1|1" "check: an open repo's plain memory folder fails where the hook runs, naming it"
echo "$out" | grep -q 'adopt --all'; check $? 0 "  with the fix"
mkdir -p "$L2/projects/$(slug "$P/n2")--claude-worktrees-w/memory"; echo w > "$L2/projects/$(slug "$P/n2")--claude-worktrees-w/memory/w.md"
$KA adopt --all --quiet --config-dir "$L1" --config-dir "$L2" | grep -q '^  move '; check $? 0 "adopt --all --quiet: prints the move"
check "$(cat "$T/vault/memory/n2/z.md" 2>/dev/null)" z "  its file in the home"
out=$($KA check --config-dir "$L1" --config-dir "$L2"); rc=$?
check "$rc" 0 "  check is clean after it"
echo "$out" | head -1 | grep -q '^✓ memory homes: 2 confidential scopes, .* [0-9]* open repo memories linked, no plain folder'; check $? 0 "  its first line counts the links"
echo "$out" | grep -q 'claude-worktrees-w/memory holds memory adopt never reads'; check $? 0 "  a worktree's slug holding memory: a note"
printf '{"repos": ' > "$T/all-torn.json"
CLAUDE_REPOS_JSON="$T/all-torn.json" $KH adopt --all --config-dir "$L1" >/dev/null 2>&1; check $? 1 "a registry that does not read: refused"

echo "adopt --all: two open repos of one folder name, a confidential member named by path (round 1's review)"
cat > "$T/twin-open.json" <<'EOF'
{"repos": {"x/film": {}, "oss/film": {}}, "scopes": {"o": {"repos": ["x/film", "oss/film"]}}}
EOF
repo x/film; repo oss/film; LT="$T/twin1"; mkdir -p "$LT/projects/$(slug "$P/x/film")/memory" "$LT/projects/$(slug "$P/oss/film")/memory"
echo x > "$LT/projects/$(slug "$P/x/film")/memory/x.md"; echo o > "$LT/projects/$(slug "$P/oss/film")/memory/o.md"
mkdir -p "$T/vault/memory/film"; echo o > "$T/vault/memory/film/o.md"   # a folder both wrote before each had a home (memory-twins.sh has the rule's cases)
out=$(CLAUDE_REPOS_JSON="$T/twin-open.json" $KH adopt --all --config-dir "$LT"); rc=$?
check "$rc|$(echo "$out" | grep -c 'shares the vault.s memory/film with')" "0|2" "two open twins: each passed by with a note, never linked to one folder (round 2)"
[ -d "$LT/projects/$(slug "$P/x/film")/memory" ] && [ ! -L "$LT/projects/$(slug "$P/x/film")/memory" ]; check $? 0 "  the folders left as they were"
LT2="$T/twin2"; mkdir -p "$LT2"
CLAUDE_REPOS_JSON="$T/twin-open.json" $KH adopt --all --quiet --config-dir "$LT2" >/dev/null
[ ! -e "$LT2/projects/$(slug "$P/x/film")/memory" ] && [ ! -e "$LT2/projects/$(slug "$P/oss/film")/memory" ]; check $? 0 "  a fresh login dir: no twin linked"
CLAUDE_REPOS_JSON="$T/twin-open.json" $KH adopt "$P/x/film" --config-dir "$LT" --vault "$T/vault" 2>&1 | grep -q 'shares the vault.s memory/film with oss/film'; check $? 0 \
  "  a single adopt by hand: the merge into the twin's home still refused"
check "$(ls "$T/vault/memory/film" | tr '\n' ' ')" "o.md " "  the home holds one project's memory"
CLAUDE_REPOS_JSON="$T/twin-open.json" ATLAS_VAULT="$T/vault" $KH check --config-dir "$LT" | grep -q 'shares the vault.s memory/film with oss/film (the same folder name) until `knowledge-home split film` is run'; check $? 0 \
  "  check names the split, not adopt --all"
LT9="$T/tw9"; mkdir -p "$LT9/projects/$(slug "$P/x/film")/memory"; echo x > "$LT9/projects/$(slug "$P/x/film")/memory/x.md"
CLAUDE_REPOS_JSON="$T/twin-open.json" ATLAS_VAULT="$T/vault" $KH check --config-dir "$LT9" >/dev/null; check $? 0 \
  "  a twin's plain folder: check notes it, never a fault adopt --all cannot clear (round 2)"
rm -rf "$T/vault/memory/film"
cat > "$T/ctw.json" <<'EOF2'
{"repos": {"acme-knowledge": {}, "acme/site": {}, "other/site": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "acme/*"], "confidential": true}}}
EOF2
repo other/site 2>/dev/null; mkdir -p "$T/cv/memory/site"; echo secret > "$T/cv/memory/site/secret.md"; LC="$T/ctw1"; mkdir -p "$LC"
out=$(CLAUDE_REPOS_JSON="$T/ctw.json" $KH adopt --all --quiet --vault "$T/cv" --config-dir "$LC"); rc=$?
[ ! -e "$LC/projects/$(slug "$P/other/site")/memory" ]; check $? 0 \
  "an open repo whose vault folder may hold a confidential repo's memory of its name: never linked there (round 2)"
mkdir -p "$LC/projects/$(slug "$P/other/site")"; ln -s "$T/cv/memory/site" "$LC/projects/$(slug "$P/other/site")/memory"
CLAUDE_REPOS_JSON="$T/ctw.json" $KH check --vault "$T/cv" --config-dir "$LC" | grep -q 'may hold the memory of confidential acme/site'; check $? 0 \
  "  a link made by hand into it: a fault"
cat > "$T/abs.json" <<EOF
{"repos": {"c-knowledge": {}, "e/cv": {}}, "scopes": {"c": {"repos": ["c-knowledge", "$P/e/cv"], "confidential": true}}}
EOF
repo e/cv; LA="$T/abs1"; mkdir -p "$LA/projects/$(slug "$P/e/cv")/memory"; echo s > "$LA/projects/$(slug "$P/e/cv")/memory/s.md"
check "$(CLAUDE_REPOS_JSON="$T/abs.json" $KH where "$P/e/cv" | cut -f2)" node "a confidential member listed by its path: its home is the node"
CLAUDE_REPOS_JSON="$T/abs.json" $KH adopt --all --quiet --config-dir "$LA" >/dev/null
check "$(readlink "$LA/projects/$(slug "$P/e/cv")/memory")" "$P/c-knowledge/memory/cv" "  adopt --all moves it there"
[ ! -e "$T/vault/memory/cv" ]; check $? 0 "  never into the vault"

echo "adopt --all: round 2's cases — a linked checkout, a sparse vault, --quiet's held lines, --dry-run's merge"
mkdir -p "$T/ext"; git init -q -b main "$T/ext/acme-ln"; git -C "$T/ext/acme-ln" commit -q --allow-empty -m init
mkdir -p "$P/e"; ln -s "$T/ext/acme-ln" "$P/e/ln"
cat > "$T/ln.json" <<'EOF'
{"repos": {"c-knowledge": {}, "e/ln": {}}, "scopes": {"c": {"repos": ["c-knowledge", "e/ln"], "confidential": true}}}
EOF
LN="$T/ln1"; mkdir -p "$LN/projects/$(slug "$T/ext/acme-ln")/memory"; echo secret > "$LN/projects/$(slug "$T/ext/acme-ln")/memory/s.md"
CLAUDE_REPOS_JSON="$T/ln.json" $KH adopt --all --quiet --config-dir "$LN" >/dev/null
check "$(readlink "$LN/projects/$(slug "$T/ext/acme-ln")/memory")|$(cat "$P/c-knowledge/memory/ln/s.md" 2>/dev/null)" "$P/c-knowledge/memory/ln|secret" \
  "a confidential checkout reached through a link: judged by its key, into the node"
[ ! -e "$T/vault/memory/ln" ] && [ ! -e "$T/vault/memory/acme-ln" ]; check $? 0 "  never into the vault"
git init -q -b main "$T/svault"; git -C "$T/svault" config core.sparseCheckout true
cat > "$T/sp.json" <<'EOF'
{"repos": {"n1": {}}, "scopes": {}}
EOF
LS="$T/sp1"; mkdir -p "$LS/projects/$(slug "$P/n1")/memory"; echo local > "$LS/projects/$(slug "$P/n1")/memory/l.md"
out=$(CLAUDE_REPOS_JSON="$T/sp.json" $KH adopt --all --vault "$T/svault" --config-dir "$LS"); rc=$?
check "$rc|$(echo "$out" | grep -c 'sparse checkout without memory/')" "0|1" "a sparse vault without memory/ (a scope node's): passed by with a note"
[ ! -e "$T/svault/memory" ] && [ -d "$LS/projects/$(slug "$P/n1")/memory" ] && [ ! -L "$LS/projects/$(slug "$P/n1")/memory" ]; check $? 0 "  nothing moved into it"
out=$(CLAUDE_REPOS_JSON="$T/sp.json" $KH check --vault "$T/svault" --config-dir "$LS"); rc=$?
check "$rc|$(echo "$out" | grep -c 'this host keeps its memory local')" "0|1" "  check: a note, not a fault"
cat > "$T/q.json" <<'EOF'
{"repos": {"c-knowledge": {}, "c/qq": {}, "n9": {}}, "scopes": {"c": {"repos": ["c-knowledge", "c/qq"], "confidential": true}}}
EOF
repo c/qq; repo n9; LQ="$T/q1"; mkdir -p "$LQ"
out=$(CLAUDE_REPOS_JSON="$T/q.json" $KH adopt --all --quiet --config-dir "$LQ"); rc=$?
check "$rc|$(echo "$out" | grep -c 'c/qq\|c-knowledge')|$(echo "$out" | grep -c 'confidential repos: .* held back, 0 refused')|$(echo "$out" | grep -c 'vault/memory/n9')" "0|0|1|1" \
  "--quiet: a confidential repo's lines held back as a count, an open repo's said"
check "$(readlink "$LQ/projects/$(slug "$P/c/qq")/memory")" "$P/c-knowledge/memory/qq" "  and the confidential repo still linked"
LD1="$T/dr1"; LD2="$T/dr2"; mkdir -p "$LD1/projects/$(slug "$P/n9")x" "$LD1/projects/$(slug "$P/n2")/memory" "$LD2/projects/$(slug "$P/n2")/memory"
rm -rf "$T/vault/memory/n2"; echo a > "$LD1/projects/$(slug "$P/n2")/memory/a.md"; echo b > "$LD2/projects/$(slug "$P/n2")/memory/a.md"
out=$(CLAUDE_REPOS_JSON="$T/all.json" $KH adopt "$P/n2" --dry-run --config-dir "$LD1" --config-dir "$LD2"); rc=$?
check "$rc|$(echo "$out" | grep -c '^  would move ')|$(echo "$out" | grep -c '^  would merge ')" "0|1|1" "--dry-run: two folders and no home: would move, then would merge, as the real run"
[ ! -e "$T/vault/memory/n2" ]; check $? 0 "  and nothing moved"
echo "$out" | grep -q '^  would merge .*(counts at the real run;'; check $? 0 "  its counts left to the real run, which alone knows them (round 3)"

echo "round 3's cases — a vault not cloned, a twin only a scope names, a linked checkout by hand"
LV="$T/nv1"; mkdir -p "$LV/projects/$(slug "$P/n1")/memory"; echo k > "$LV/projects/$(slug "$P/n1")/memory/k.md"
out=$(CLAUDE_REPOS_JSON="$T/sp.json" $KH adopt --all --vault "$T/not-cloned" --config-dir "$LV"); rc=$?
check "$rc|$(echo "$out" | grep -c 'is not cloned here')" "0|1" "a vault not cloned here: passed by with a note"
[ ! -e "$T/not-cloned" ] && [ ! -L "$LV/projects/$(slug "$P/n1")/memory" ]; check $? 0 "  no folder made in its place, nothing moved"
wire "$LV"; out=$(CLAUDE_REPOS_JSON="$T/sp.json" $KH check --vault "$T/not-cloned" --config-dir "$LV"); rc=$?
check "$rc|$(echo "$out" | grep -c 'not cloned here — clone it')" "1|1" "  check fails the plain folder, saying clone the vault"
cat > "$T/named-twin.json" <<'EOF'
{"repos": {"oss/film": {}}, "scopes": {"o": {"repos": ["x/film", "oss/film"]}}}
EOF
LW="$T/nt1"; mkdir -p "$LW/projects/$(slug "$P/oss/film")/memory"; echo o > "$LW/projects/$(slug "$P/oss/film")/memory/o.md"
out=$(CLAUDE_REPOS_JSON="$T/named-twin.json" $KH adopt --all --config-dir "$LW"); rc=$?
check "$rc|$(readlink "$LW/projects/$(slug "$P/oss/film")/memory")|$(readlink "$LW/projects/$(slug "$P/x/film")/memory")" "0|$T/vault/memory/oss-film|$T/vault/memory/x-film" \
  "a twin only a scope names: a twin all the same, each linked to a home of its own"
CLAUDE_REPOS_JSON="$T/ln.json" $KH where "$P/e/ln" | cut -f2 | grep -qx node; check $? 0 "where: a confidential checkout reached through a link, by its key: the node"
LH="$T/lh1"; mkdir -p "$LH/projects/$(slug "$T/ext/acme-ln")/memory"; echo hand > "$LH/projects/$(slug "$T/ext/acme-ln")/memory/h.md"
CLAUDE_REPOS_JSON="$T/ln.json" $KH adopt "$P/e/ln" --config-dir "$LH" >/dev/null
check "$(cat "$P/c-knowledge/memory/ln/h.md" 2>/dev/null)" hand "  adopt by hand: into the node, never the vault"

echo "the finish review's cases — an open key linking to a confidential checkout, check's links, a merge cut short"
git init -q -b main "$T/ext/acme-l2"; git -C "$T/ext/acme-l2" commit -q --allow-empty -m init
ln -s "$T/ext/acme-l2" "$P/e/l2"; ln -s "$T/ext/acme-l2" "$P/aaa"
cat > "$T/alias.json" <<'EOF2'
{"repos": {"c-knowledge": {}, "e/l2": {}, "aaa": {}}, "scopes": {"c": {"repos": ["c-knowledge", "e/l2"], "confidential": true}}}
EOF2
LA="$T/al1"; mkdir -p "$LA/projects/$(slug "$T/ext/acme-l2")/memory"; echo secret > "$LA/projects/$(slug "$T/ext/acme-l2")/memory/s.md"
CLAUDE_REPOS_JSON="$T/alias.json" $KH adopt --all --config-dir "$LA" >/dev/null
check "$(cat "$P/c-knowledge/memory/l2/s.md" 2>/dev/null)" secret "an open key sorting first, linking to a confidential checkout: judged by the confidential key, into the node"
[ ! -e "$T/vault/memory/aaa" ] && [ ! -e "$T/vault/memory/l2" ]; check $? 0 "  never into the vault"
CLAUDE_REPOS_JSON="$T/alias.json" $KH where "$P/aaa" | cut -f2 | grep -qx node; check $? 0 "  where by the open key: the node"
LB="$T/al2"; mkdir -p "$LB/projects/$(slug "$T/ext/acme-l2")" "$T/vault/memory/l2"; echo n > "$T/vault/memory/l2/n.md"
ln -s "$T/vault/memory/l2" "$LB/projects/$(slug "$T/ext/acme-l2")/memory"
out=$(CLAUDE_REPOS_JSON="$T/alias.json" $KH check --config-dir "$LB" 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'in place of the link')" "1|0" \
  "  check: the open key's link is the confidential checkout's, faulted as G2's, never advised as an open repo's (build review 2026-11-28)"
rm -rf "$LB" "$T/vault/memory/l2"
repo acme/gl; ln -s "$P/acme/gl" "$P/gl"
cat > "$T/glob.json" <<'EOF2'
{"repos": {"acme-knowledge": {}, "gl": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "acme/*"], "confidential": true}}}
EOF2
LG="$T/gl1"; mkdir -p "$LG/projects/$(slug "$P/acme/gl")/memory"; echo secret > "$LG/projects/$(slug "$P/acme/gl")/memory/s.md"
out=$(CLAUDE_REPOS_JSON="$T/glob.json" $KH adopt --all --show-confidential --config-dir "$LG"); rc=$?
check "$rc|$(echo "$out" | grep -c "glob but the registry lacks it")" "1|1" "an open key linking to a checkout only a confidential glob holds: refused, as main refused it"
[ ! -e "$T/vault/memory/gl" ] && [ ! -L "$LG/projects/$(slug "$P/acme/gl")/memory" ]; check $? 0 "  nothing moved"
out=$(CLAUDE_REPOS_JSON="$T/glob.json" $KH adopt --all --dry-run --config-dir "$LG" 2>&1)
check "$(echo "$out" | grep -c 'acme')|$(echo "$out" | grep -c 'held back')" "0|1" \
  "  a plain --all --dry-run, the form a session runs: the confidential line a count, never its names (finish review 2026-12-07)"
# a link to a vault folder no key's leaf names is the repo's old home: rehomed, never "left alone" (finish review 2026-12-07)
repo wj; mkdir -p "$T/vst/memory/wj-old"; echo n > "$T/vst/memory/wj-old/n.md"
echo '{"repos": {"wj": {}}}' > "$T/rst.json"
mkdir -p "$T/lst/projects/$(slug "$P/wj")"; ln -s "$T/vst/memory/wj-old" "$T/lst/projects/$(slug "$P/wj")/memory"
out=$(CLAUDE_REPOS_JSON="$T/rst.json" $KH check --config-dir "$T/lst" --vault "$T/vst" 2>&1)
check "$(echo "$out" | grep -c "old home")" "1" "a link to a vault folder no key names: check reads it as the old home, a note"
out=$(CLAUDE_REPOS_JSON="$T/rst.json" $KH adopt --all --config-dir "$T/lst" --vault "$T/vst" 2>&1); rc=$?
check "$rc|$(readlink "$T/lst/projects/$(slug "$P/wj")/memory")|$(cat "$T/vst/memory/wj/n.md" 2>/dev/null)|$([ -e "$T/vst/memory/wj-old" ]; echo $?)" \
  "0|$T/vst/memory/wj|n|1" "  adopt --all rehomes it into the key's home and links it there"
CLAUDE_REPOS_JSON="$T/glob.json" $KH where "$P/gl" >/dev/null 2>&1; check $? 1 "  where refuses it too"
repo n7; LK="$T/lk1"; mkdir -p "$LK/projects/$(slug "$P/n7")"; ln -s "$T/gone/memory/n7" "$LK/projects/$(slug "$P/n7")/memory"
cat > "$T/n7.json" <<'EOF2'
{"repos": {"n7": {}}, "scopes": {}}
EOF2
out=$(CLAUDE_REPOS_JSON="$T/n7.json" $KH check --config-dir "$LK"); rc=$?
check "$rc|$(echo "$out" | grep -c "links to $T/gone/memory/n7, not n7's home")" "1|1" "check: a link that misses the repo's home is a fault, never counted linked"
rm -f "$LK/projects/$(slug "$P/n7")/memory"; mkdir -p "$LK/projects/$(slug "$P/n7")/memory" "$T/vault/memory/n7"
m="$LK/projects/$(slug "$P/n7")/memory"
printf -- '- [a](a.md)\n' > "$m/MEMORY.md"; printf -- '- [c](c.md)\n' > "$m/.MEMORY.md.knowledge-home-1"; echo finder > "$m/.DS_Store"
echo a > "$m/a.md"; echo c > "$m/c.md"; printf -- '- [h](h.md)\n' > "$T/vault/memory/n7/MEMORY.md"; echo h > "$T/vault/memory/n7/h.md"
CLAUDE_REPOS_JSON="$T/n7.json" $KH adopt --all --config-dir "$LK" >/dev/null
check "$(readlink "$m")|$(cat "$T/vault/memory/n7/MEMORY.md" | tr '\n' ' ')" "$T/vault/memory/n7|- [h](h.md) - [c](c.md) - [a](a.md) " \
  "a merge: MEMORY.md and an earlier run's index left aside both appended, then linked"
ls -A "$T/vault/memory/n7" | grep -c 'DS_Store\|knowledge-home' | grep -qx 0; check $? 0 "  no .DS_Store, no index left aside, filed into the home"
mkdir -p "$T/xv/src/d" "$T/xv/dst"; echo f > "$T/xv/src/d/f.md"; mkdir -p "$T/xv/dst/.d.knowledge-home-partial"; echo cut > "$T/xv/dst/.d.knowledge-home-partial/f.md"
cat > "$T/xv.py" <<'PY'
import errno, importlib.machinery, importlib.util, os, sys
sys.dont_write_bytecode = True
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader("kh", ld)); ld.exec_module(kh)
src, dst = sys.argv[2], sys.argv[3]
real = os.rename
def rename(a, b):   # another volume: any rename out of a's folder (the stage beside it stays on a's)
    if os.path.dirname(str(a)) != os.path.dirname(str(b)):
        raise OSError(errno.EXDEV, "cross-device")
    return real(a, b)
kh.os.rename = rename
kh.move(src, dst)
print(sorted(os.listdir(os.path.dirname(dst))), open(os.path.join(dst, "f.md")).read().strip(), os.path.exists(src))
PY
check "$(python3 -B "$T/xv.py" "$S/modules/atlas/bin/knowledge-home" "$T/xv/src/d" "$T/xv/dst/d")|$(ls -A "$T/xv/src")" "['d'] f False|" \
  "a move to another volume: staged, copied under a partial name, renamed into place, an earlier cut copy cleared, the stage removed"
# a merge whose 'same' entry a session changes after the plan: no index merged, the next run points at the new copy
mkdir -p "$T/k6/src" "$T/k6/dest"; echo B > "$T/k6/src/notes.md"; printf -- '- [n](notes.md)\n' > "$T/k6/src/MEMORY.md"
echo A > "$T/k6/dest/notes.md"; echo B > "$T/k6/dest/notes.from-acct.md"
cat > "$T/k6.py" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
sys.dont_write_bytecode = True
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader("kh", ld)); ld.exec_module(kh)
T = Path(sys.argv[2])
if sys.argv[3] == "edit":
    real, hit = kh.write_whole, []
    def ww(path, text):   # a session edits notes.md once the pointers are settled, before any move
        real(path, text)
        if not hit:
            hit.append(1)
            (T / "src" / "notes.md").write_text("B edited\n")
    kh.write_whole = ww
kh.merge_into(T / "src", T / "dest", "acct", False)
PY
python3 -B "$T/k6.py" "$S/modules/atlas/bin/knowledge-home" "$T/k6" edit
check "$([ -e "$T/k6/dest/MEMORY.md" ]; echo $?)|$(cat "$T/k6/src/MEMORY.md")|$(cat "$T/k6/src/notes.md")" "1|- [n](notes.md)|B edited" \
  "a 'same' entry a session changed mid-merge: kept, no index merged, MEMORY.md back in place"
python3 -B "$T/k6.py" "$S/modules/atlas/bin/knowledge-home" "$T/k6" plain
check "$(cat "$T/k6/dest/MEMORY.md")|$(cat "$T/k6/dest/notes.from-acct-2.md")" "- [n](notes.from-acct-2.md)|B edited" \
  "  the next run moves it in, and the home's pointer names the new copy"

echo "the landing review's cases (2026-11-21) — one login folder for two checkouts, single adopt beside a confidential twin"
repo acme/web; repo acme-web
cat > "$T/slug.json" <<'EOF2'
{"repos": {"acme-knowledge": {}, "acme/web": {}, "acme-web": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "acme/*"], "confidential": true}}}
EOF2
check "$(slug "$P/acme-web")" "$(slug "$P/acme/web")" "  (the fixture: one slug for both)"
LS="$T/ls1"; mkdir -p "$LS/projects/$(slug "$P/acme-web")/memory"; echo secret > "$LS/projects/$(slug "$P/acme-web")/memory/s.md"
out=$(CLAUDE_REPOS_JSON="$T/slug.json" $KH adopt --all --quiet --config-dir "$LS"); rc=$?
check "$rc|$(echo "$out" | grep -c 'acme/web')" "1|0" "two checkouts with one login folder: adopt --all refuses, the confidential one never named"
[ ! -e "$T/vault/memory/acme-web" ] && [ ! -e "$P/acme-knowledge/memory/web" ] && [ -f "$LS/projects/$(slug "$P/acme-web")/memory/s.md" ]; check $? 0 "  nothing moved, into the vault or the node"
CLAUDE_REPOS_JSON="$T/slug.json" $KH adopt "$P/acme-web" --config-dir "$LS" >/dev/null 2>&1; check $? 1 "  single adopt refuses it too"
out=$(CLAUDE_REPOS_JSON="$T/slug.json" $KH check --config-dir "$LS"); rc=$?
check "$rc|$(echo "$out" | grep -c "acme-web's login folder .* is also 1 confidential repo's")" "1|1" "  check faults it"
cat > "$T/slug2.json" <<'EOF2'
{"repos": {"acme-knowledge": {}, "acme-web": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "acme/*"], "confidential": true}}}
EOF2
out=$(CLAUDE_REPOS_JSON="$T/slug2.json" $KH adopt --all --quiet --config-dir "$LS"); rc=$?
check "$rc|$(echo "$out" | grep -c 'acme/web')" "1|0" "  a clone only a confidential glob holds, of the same login folder: refused too (round 2)"
[ ! -e "$T/vault/memory/acme-web" ] && [ -f "$LS/projects/$(slug "$P/acme-web")/memory/s.md" ]; check $? 0 "  nothing moved"
repo Zz/kit; repo zz-kit
cat > "$T/slug3.json" <<'EOF2'
{"repos": {"zz-knowledge": {}, "Zz/kit": {}, "zz-kit": {}}, "scopes": {"zz": {"repos": ["zz-knowledge", "Zz/kit"], "confidential": true}}}
EOF2
LZ="$T/lz1"; mkdir -p "$LZ/projects/$(slug "$P/zz-kit")/memory"; echo secret > "$LZ/projects/$(slug "$P/zz-kit")/memory/s.md"
out=$(CLAUDE_REPOS_JSON="$T/slug3.json" $KH adopt --all --quiet --config-dir "$LZ"); rc=$?
if [ -d "$LZ/PROJECTS" ]; then   # the login dir's volume folds case: -Zz-kit and -zz-kit are one folder
  check "$rc|$(echo "$out" | grep -c 'Zz/kit')" "1|0" "  slugs that differ only in case are one login folder: refused (round 2)"
  [ ! -e "$T/vault/memory/zz-kit" ]; check $? 0 "  nothing moved"
else             # a case-sensitive volume (Linux): two login folders, so no clash (build review 2026-11-28)
  check "$(echo "$out" | grep -c 'login folder')|$(CLAUDE_REPOS_JSON="$T/slug3.json" $KH check --config-dir "$LZ" | grep -c 'login folder')" "0|0" \
    "  slugs that differ only in case on a case-sensitive volume: two login folders, no clash (build review 2026-11-28)"
fi
repo acme/team/web; repo acme-team-web
cat > "$T/slug4.json" <<'EOF2'
{"repos": {"acme-knowledge": {}, "acme-team-web": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "acme/*"], "confidential": true}}}
EOF2
LD="$T/ld1"; mkdir -p "$LD/projects/$(slug "$P/acme-team-web")/memory"; echo secret > "$LD/projects/$(slug "$P/acme-team-web")/memory/s.md"
out=$(CLAUDE_REPOS_JSON="$T/slug4.json" $KH adopt --all --quiet --config-dir "$LD"); rc=$?
check "$rc|$(echo "$out" | grep -c 'acme/team')" "1|0" "  a clone two levels under a confidential glob, of the same login folder: refused (round 3)"
[ ! -e "$T/vault/memory/acme-team-web" ]; check $? 0 "  nothing moved"
python3 - "$T/slug4.json" "$T/slug5.json" "$P" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["scopes"]["acme"]["repos"] = ["acme-knowledge", sys.argv[3] + "/acme/*"]
json.dump(d, open(sys.argv[2], "w"))
PY
out=$(CLAUDE_REPOS_JSON="$T/slug5.json" $KH adopt --all --quiet --config-dir "$LD" 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'Traceback\|NotImplementedError')|$([ -e "$T/vault/memory/acme-team-web" ]; echo $?)" "1|0|1" \
  "  an absolute confidential glob: no crash, refused, nothing moved (round 3)"
repo tk
if [ -d "$P/TK" ]; then   # a case-insensitive volume: TK and tk are one folder
  echo '{"repos": {"TK": {}}, "scopes": {}}' > "$T/case.json"
  CLAUDE_REPOS_JSON="$T/case.json" $KH adopt "$P/TK" --config-dir "$T/lc1" >"$T/case.out" 2>&1; rc=$?
  check "$rc|$(grep -c 'one folder for two projects' "$T/case.out")" "0|0" "  a key spelled in another case than its folder is not its own clash (round 3)"
fi
repo acme/poly; repo poly
cat > "$T/ptw.json" <<'EOF2'
{"repos": {"acme-knowledge": {}, "acme/poly": {}, "poly": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "acme/*"], "confidential": true}}}
EOF2
mkdir -p "$T/vault/memory/poly"; echo conf > "$T/vault/memory/poly/c.md"
LP="$T/lp1"; mkdir -p "$LP/projects/$(slug "$P/poly")/memory"; echo own > "$LP/projects/$(slug "$P/poly")/memory/o.md"
CLAUDE_REPOS_JSON="$T/ptw.json" $KH adopt "$P/poly" --config-dir "$LP" >/dev/null 2>"$T/ptw.err"; rc=$?
check "$rc|$(grep -c 'acme/poly (confidential' "$T/ptw.err")" "1|1" "single adopt beside a confidential twin's vault folder: refused, as --all passes it by"
[ ! -L "$LP/projects/$(slug "$P/poly")/memory" ] && [ ! -e "$T/vault/memory/poly/o.md" ]; check $? 0 "  nothing merged or linked"
rm -rf "$T/vault/memory/poly"

echo "the landing review's cases (2026-11-22, round 1)"
repo gk-knowledge; mkdir -p "$P/gk-knowledge/memory/gkweb"; echo secret > "$P/gk-knowledge/memory/gkweb/s.md"; repo gk/gkweb; repo gkl
LG="$T/lg1"; mkdir -p "$LG/projects/$(slug "$P/gk/gkweb")" "$LG/projects/$(slug "$P/gkl")" "$P/gk-knowledge/memory/gkl"
ln -s "$P/gk-knowledge/memory/gkweb" "$LG/projects/$(slug "$P/gk/gkweb")/memory"
ln -s "$P/gk-knowledge/memory/gkl" "$LG/projects/$(slug "$P/gkl")/memory"
echo '{"repos": {"gk-knowledge": {}, "gk/gkweb": {}, "gkl": {}}, "scopes": {"gk": {"repos": ["gk-knowledge", "gk/gkweb"]}}}' > "$T/gk.json"
out=$(CLAUDE_REPOS_JSON="$T/gk.json" $KH adopt --all --quiet --config-dir "$LG"); rc=$?
check "$rc|$(cat "$P/gk-knowledge/memory/gkweb/s.md")|$([ -e "$T/vault/memory/gkweb" ]; echo $?)" "1|secret|1" \
  "a scope read open by a slip (its flag dropped): adopt --all moves no node's memory into the vault"
check "$(echo "$out" | grep gkweb | grep -c 'gk-knowledge')|$(echo "$out" | grep -c "adopt $P/gk/gkweb\` by hand")" "0|1" \
  "  it names the hand adopt, and its line never names the node's path"
echo '{"repos": {"gk-knowledge": {}, "gk/gkweb": {}, "gkl": {}}, "scopes": {"gk": {"repos": ["gk-knowledge", "gk/gkweb"], "confidential": true}}}' > "$T/gk2.json"
out=$(CLAUDE_REPOS_JSON="$T/gk2.json" $KH adopt --all --quiet --config-dir "$LG")
check "$(echo "$out" | grep -c 'gk-knowledge')|$(echo "$out" | grep -c "links into a confidential scope's node")" "0|1" \
  "an open repo still linked into a confidential node: refused without the node's path"
rm -rf "$P/gk-knowledge/memory/gkweb"   # a fresh clone of the node: git keeps no empty folder, the link dangles
out=$(CLAUDE_REPOS_JSON="$T/gk.json" $KH adopt --all --quiet --config-dir "$LG"); rc=$?
check "$rc|$(readlink "$LG/projects/$(slug "$P/gk/gkweb")/memory")|$(echo "$out" | grep gkweb | grep -c 'gk-knowledge')" \
  "1|$P/gk-knowledge/memory/gkweb|0" "  a dangling link into the node is never re-pointed at the vault either (round 2)"
CLAUDE_REPOS_JSON="$T/gk.json" $KH where --all >/dev/null 2>&1; check $? 2 "where --all: a usage error, never a home for a folder named --all"
repo em
mkdir -p "$T/le1/projects/$(slug "$P/em")/memory"
echo '{"repos": {"em": {}}, "scopes": {}}' > "$T/em.json"
CLAUDE_REPOS_JSON="$T/em.json" ATLAS_VAULT="$T/novault" $KH check --config-dir "$T/le1" >/dev/null; check $? 0 \
  "an empty plain memory folder is no fault, the vault not cloned here"
echo n > "$T/le1/projects/$(slug "$P/em")/memory/n.md"; wire "$T/le1"
CLAUDE_REPOS_JSON="$T/em.json" ATLAS_VAULT="$T/novault" $KH check --config-dir "$T/le1" >/dev/null; check $? 1 "  one that holds a note still is"
repo pk; mkdir -p "$P/pk/web/src"; repo pk-web
mkdir -p "$T/lk1/projects/$(slug "$P/pk-web")/memory"; echo k > "$T/lk1/projects/$(slug "$P/pk-web")/memory/k.md"
echo '{"repos": {"pk": {}, "pk-web": {}}, "scopes": {}}' > "$T/pk.json"
out=$(CLAUDE_REPOS_JSON="$T/pk.json" $KH adopt --all --config-dir "$T/lk1"); rc=$?
check "$rc|$(echo "$out" | grep -c 'one folder for two projects')|$(cat "$T/vault/memory/pk-web/k.md" 2>/dev/null)" "0|0|k" \
  "a source folder inside another repo is no second checkout of the same login folder"

mkdir -p "$P/acme/plainweb"; repo acme-plainweb   # a plain folder under the confidential glob, no .git: a login folder of its own
LW="$T/lw1"; mkdir -p "$LW/projects/$(slug "$P/acme-plainweb")/memory"; echo secret > "$LW/projects/$(slug "$P/acme-plainweb")/memory/s.md"
echo '{"repos": {"acme-knowledge": {}, "acme-plainweb": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "acme/*"], "confidential": true}}}' > "$T/pw.json"
out=$(CLAUDE_REPOS_JSON="$T/pw.json" $KH adopt --all --quiet --config-dir "$LW"); rc=$?
check "$rc|$([ -e "$T/vault/memory/acme-plainweb" ]; echo $?)" "1|1" "a plain folder outside any repo, under a confidential glob, of the same login folder: refused (round 2)"
repo acme/twn; repo twn
echo '{"repos": {"acme-knowledge": {}, "acme/twn": {}, "twn": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "acme/*"], "confidential": true}}}' > "$T/twn.json"
mkdir -p "$T/lt1/projects/$(slug "$P/twn")/memory"; echo own > "$T/lt1/projects/$(slug "$P/twn")/memory/o.md"
out=$(CLAUDE_REPOS_JSON="$T/twn.json" $KH adopt --all --show-confidential --config-dir "$T/lt1"); rc=$?
check "$rc|$(echo "$out" | grep -c 'twn: shares the vault')|$([ -L "$T/lt1/projects/$(slug "$P/twn")/memory" ]; echo $?)" "0|1|1" \
  "an open repo with a confidential twin of its name: passed by even while the vault folder is empty (round 2)"

echo "adopt --all: one checkout reached by two keys, a login's row label, a cut-short aside (finish review 2026-11-23)"
mkdir -p "$P/lk/a/foo" "$P/lk/b" "$T/v2/memory/foo"; git -C "$P/lk/a/foo" init -q -b main; ln -s "$P/lk/a/foo" "$P/lk/b/foo"
echo '{"repos": {"lk/a/foo": {}, "lk/b/foo": {}}, "scopes": {}}' > "$T/lk.json"
LK="$T/lk-login"; sk=$(slug "$P/lk/a/foo"); mkdir -p "$LK/projects/$sk/memory"
printf '{"accounts": [{"label": "acct-lk", "home": "%s"}]}' "$LK" > "$T/lk-accounts.json"
echo old > "$T/v2/memory/foo/old.md"; echo theirs > "$T/v2/memory/foo/c.md"; printf -- '- home line\n' > "$T/v2/memory/foo/MEMORY.md"
echo new > "$LK/projects/$sk/memory/new.md"; echo mine > "$LK/projects/$sk/memory/c.md"
printf -- '- cut line\n' > "$LK/projects/$sk/memory/.MEMORY.md.knowledge-home-1"; printf -- '- new line\n' > "$LK/projects/$sk/memory/MEMORY.md"
KL="env CLAUDE_REPOS_JSON=$T/lk.json ATLAS_VAULT=$T/v2 ACCOUNTS_FILE=$T/lk-accounts.json $KH"
$KL adopt --all --quiet --config-dir "$LK" >/dev/null 2>&1; check $? 0 "a key that links to another key's checkout is no twin: merged, exit 0"
check "$(readlink "$LK/projects/$sk/memory")|$(cat "$T/v2/memory/foo/new.md" 2>/dev/null)" "$T/v2/memory/foo|new" "  linked, its file in the home"
check "$(cat "$T/v2/memory/foo/c.from-h1-acct-lk.md" 2>/dev/null)" "mine" "  a differing file is tagged with the login's accounts row label"
check "$(sort "$T/v2/memory/foo/MEMORY.md" | tr '\n' '|')" "- cut line|- home line|- new line|" "  a cut-short aside's lines and MEMORY.md's both appended"
out=$($KL check --config-dir "$LK" 2>&1)
check "$(echo "$out" | grep -c 'merges and links it')" "0" "  check: no fault for the link key either"

echo "adopt: round 2 of the finish review (2026-11-23) — a cut-short rename, a dry run over two dirs, an error, an absolute key"
mkdir -p "$P/r2/tools" "$T/v3/memory/tools"; git -C "$P/r2/tools" init -q -b main
echo '{"repos": {"r2/tools": {}}, "scopes": {}}' > "$T/r2.json"
K3="env CLAUDE_REPOS_JSON=$T/r2.json ATLAS_VAULT=$T/v3 ACCOUNTS_FILE=$T/r2-accounts.json $KH"; echo '{"accounts": []}' > "$T/r2-accounts.json"
s2=$(slug "$P/r2/tools"); RA="$T/r2a"; RB="$T/r2b"; mkdir -p "$RA/projects/$s2/memory" "$RB/projects/$s2/memory"
echo home > "$T/v3/memory/tools/x.md"; echo one > "$RA/projects/$s2/memory/x.md"; echo two > "$RB/projects/$s2/memory/x.md"
echo y > "$RB/projects/$s2/memory/y.md"
out=$($K3 adopt "$P/r2/tools" --dry-run --config-dir "$RA" --config-dir "$RB")
check "$(echo "$out" | grep -c 'counts at the real run')" "1" "--dry-run over two login dirs: the second merge's counts wait for the real run"
printf -- '- [X](x.md) — mine\n' > "$RA/projects/$s2/memory/MEMORY.md"; chmod 555 "$T/v3/memory/tools"
$K3 adopt "$P/r2/tools" --config-dir "$RA" >"$T/r2.err" 2>&1; rc=$?; chmod 755 "$T/v3/memory/tools"
if [ -w "$T/v3/memory/tools" ] && [ "$(id -u)" != 0 ]; then
  check "$rc|$(grep -c Traceback "$T/r2.err")|$(grep -c 'nothing more moved there' "$T/r2.err")" "1|0|1" "an error mid-merge: one line, exit 1, no traceback"
  check "$(cat "$RA/projects/$s2/memory/MEMORY.md" 2>/dev/null)" "- [X](x.md) — mine" "  MEMORY.md back where Claude Code reads it, naming no file that did not move"
fi
$K3 adopt "$P/r2/tools" --config-dir "$RA" >/dev/null 2>&1; check $? 0 "  the next run merges"
check "$(cat "$T/v3/memory/tools/x.from-h1-r2a.md")|$(grep -c 'x.from-h1-r2a.md' "$T/v3/memory/tools/MEMORY.md")" "one|1" "  the renamed file in, the home's MEMORY.md points at it"
mkdir -p "$T/elsewhere/tool"; git -C "$T/elsewhere/tool" init -q -b main
printf '{"repos": {}, "scopes": {"o": {"repos": ["%s"]}}}' "$T/elsewhere/tool" > "$T/r2abs.json"
sa=$(slug "$T/elsewhere/tool"); RC="$T/r2c"; mkdir -p "$RC/projects/$sa/memory"; echo n > "$RC/projects/$sa/memory/n.md"
KA="env CLAUDE_REPOS_JSON=$T/r2abs.json ATLAS_VAULT=$T/v3 ACCOUNTS_FILE=$T/r2-accounts.json $KH"
wire "$RC"; $KA check --config-dir "$RC" >/dev/null 2>&1; check $? 1 "an absolute key's plain folder outside the projects folder: check faults on it"
$KA adopt --all --quiet --config-dir "$RC" >/dev/null 2>&1; check $? 0 "  adopt --all takes it"
check "$(readlink "$RC/projects/$sa/memory")|$(cat "$T/v3/memory/tool/n.md" 2>/dev/null)" "$T/v3/memory/tool|n" "  linked, its file in the vault"

echo "adopt: the fix round (2026-11-23) — a plain move and a rename never share a name; an error puts MEMORY.md back as it was"
mkdir -p "$P/r3/xa" "$P/r3/nb" "$P/r3/pc" "$T/v4/memory/xa" "$T/v4/memory/nb" "$T/v4/memory/pc"
for r in xa nb pc; do git -C "$P/r3/$r" init -q -b main; done
echo '{"repos": {"r3/xa": {}, "r3/nb": {}, "r3/pc": {}}, "scopes": {}}' > "$T/r3.json"
K4="env CLAUDE_REPOS_JSON=$T/r3.json ATLAS_VAULT=$T/v4 ACCOUNTS_FILE=$T/r2-accounts.json $KH"; R3="$T/r3a"
sx=$(slug "$P/r3/xa"); mkdir -p "$R3/projects/$sx/memory"
echo HOME-x > "$T/v4/memory/xa/x.md"; echo SRC-x > "$R3/projects/$sx/memory/x.md"; echo SRC-xfrom > "$R3/projects/$sx/memory/x.from-h1-r3a.md"
printf -- '- [X](x.md)\n- [XF](x.from-h1-r3a.md)\n' > "$R3/projects/$sx/memory/MEMORY.md"
$K4 adopt "$P/r3/xa" --config-dir "$R3" >/dev/null 2>&1; check $? 0 "a folder holding x.md and x.from-<tag>.md beside a home x.md: merged"
check "$(cat "$T/v4/memory/xa/x.md")|$(cat "$T/v4/memory/xa/x.from-h1-r3a.md" 2>/dev/null)|$(cat "$T/v4/memory/xa/x.from-h1-r3a-2.md" 2>/dev/null)" "HOME-x|SRC-xfrom|SRC-x" \
  "  the plain move keeps its name, the rename takes the next free one: nothing overwritten"
check "$(cat "$T/v4/memory/xa/MEMORY.md" | tr '\n' '|')" "- [X](x.from-h1-r3a-2.md)|- [XF](x.from-h1-r3a.md)|" "  each pointer names its own file"
sn=$(slug "$P/r3/nb"); mkdir -p "$R3/projects/$sn/memory"
echo HOME-n > "$T/v4/memory/nb/notes"; echo SRC-n > "$R3/projects/$sn/memory/notes"; echo SRC-a > "$R3/projects/$sn/memory/notes.from-h1-r3a"
printf -- '- [N](notes)\n- [A](notes.from-h1-r3a)\n' > "$R3/projects/$sn/memory/MEMORY.md"
$K4 adopt "$P/r3/nb" --config-dir "$R3" >/dev/null 2>&1; check $? 0 "a rename that takes a name a plain move wanted: merged"
check "$(cat "$T/v4/memory/nb/notes")|$(cat "$T/v4/memory/nb/notes.from-h1-r3a" 2>/dev/null)|$(cat "$T/v4/memory/nb/notes.from-h1-r3a.from-h1-r3a" 2>/dev/null)" "HOME-n|SRC-n|SRC-a" \
  "  the plain move goes to a free name of its own: nothing overwritten"
check "$(cat "$T/v4/memory/nb/MEMORY.md" | tr '\n' '|')" "- [N](notes.from-h1-r3a)|- [A](notes.from-h1-r3a.from-h1-r3a)|" "  each pointer re-pointed once, never twice"
sp=$(slug "$P/r3/pc"); mkdir -p "$R3/projects/$sp/memory"
echo HOME-y > "$T/v4/memory/pc/y.md"; echo SRC-y > "$R3/projects/$sp/memory/y.md"; printf -- '- [Y](y.md)\n' > "$R3/projects/$sp/memory/MEMORY.md"
chmod 644 "$T/v4/memory/pc"
$K4 adopt "$P/r3/pc" --config-dir "$R3" >/dev/null 2>&1; rc=$?; chmod 755 "$T/v4/memory/pc"
if [ "$(id -u)" != 0 ]; then
  check "$rc|$(cat "$R3/projects/$sp/memory/MEMORY.md" 2>/dev/null)|$(ls -A "$R3/projects/$sp/memory" | grep -c knowledge-home)" "1|- [Y](y.md)|0" \
    "an error while names are settled (a home it cannot search): MEMORY.md back as it was, no aside left"
fi
$K4 adopt "$P/r3/pc" --config-dir "$R3" >/dev/null 2>&1; check $? 0 "  the next run merges"
check "$(cat "$T/v4/memory/pc/y.from-h1-r3a.md" 2>/dev/null)|$(cat "$T/v4/memory/pc/MEMORY.md")" "SRC-y|- [Y](y.from-h1-r3a.md)" "  the renamed file in, its pointer right"

echo "adopt: the fix round's review (round 1, 2026-11-23) — a full disk, a file that appears, an absolute glob, check, held lines"
mkdir -p "$P/r4/fd" "$T/v5/memory/fd"; git -C "$P/r4/fd" init -q -b main
echo '{"repos": {"r4/fd": {}}, "scopes": {}}' > "$T/r4.json"
K5="env CLAUDE_REPOS_JSON=$T/r4.json ATLAS_VAULT=$T/v5 ACCOUNTS_FILE=$T/r2-accounts.json PYTHONDONTWRITEBYTECODE=1 $KH"; R4="$T/r4a"
sf=$(slug "$P/r4/fd"); mkdir -p "$R4/projects/$sf/memory"
echo HOME-x > "$T/v5/memory/fd/x.md"; echo SRC-x > "$R4/projects/$sf/memory/x.md"
{ echo '- [X](x.md) — mine'; for i in $(seq 1 40); do echo "- line $i of the owner's index, long enough to pass a kilobyte at forty lines"; done; } > "$R4/projects/$sf/memory/MEMORY.md"
cp "$R4/projects/$sf/memory/MEMORY.md" "$T/r4-orig.md"
( ulimit -f 1; $K5 adopt "$P/r4/fd" --config-dir "$R4" >/dev/null 2>&1 ); rc=$?
check "$rc|$(cmp -s "$T/r4-orig.md" "$R4/projects/$sf/memory/MEMORY.md"; echo $?)|$(ls -A "$R4/projects/$sf/memory" | grep -c knowledge-home)" "1|0|0" \
  "a write cut short (a file-size limit, as a full disk): MEMORY.md back whole, no aside or rewrite left"
$K5 adopt "$P/r4/fd" --config-dir "$R4" >/dev/null 2>&1; check $? 0 "  the next run merges"
check "$(grep -c 'of the owner' "$T/v5/memory/fd/MEMORY.md")|$(grep -c 'x.from-h1-r4a.md' "$T/v5/memory/fd/MEMORY.md")" "40|1" "  every line in the home, the pointer re-pointed"
check "$(python3 - "$S/modules/atlas/bin/knowledge-home" "$T/pl" <<'PY2'
import os, sys
import importlib.machinery, importlib.util
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader("kh", ld)); ld.exec_module(kh)
d = sys.argv[2]; os.makedirs(d)
open(f"{d}/a", "w").write("MINE"); open(f"{d}/b", "w").write("THEIRS")
try:
    kh.place(f"{d}/a", f"{d}/b"); r = "placed"
except FileExistsError:
    r = "refused"
print(r, open(f"{d}/a").read(), open(f"{d}/b").read())
PY2
)" "refused MINE THEIRS" "a file another writer made at the target since names were settled: refused, both kept"
repo acme/gla; ln -s "$P/acme/gla" "$P/gla"
printf '{"repos": {"acme-knowledge": {}, "gla": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "%s/acme/*"], "confidential": true}}}' "$P" > "$T/globabs.json"
LGA="$T/gla1"; mkdir -p "$LGA/projects/$(slug "$P/acme/gla")/memory"; echo secret > "$LGA/projects/$(slug "$P/acme/gla")/memory/s.md"
out=$(CLAUDE_REPOS_JSON="$T/globabs.json" $KH adopt --all --quiet --config-dir "$LGA"); rc=$?
[ "$rc" = 1 ] && [ ! -e "$T/vault/memory/gla" ] && [ ! -L "$LGA/projects/$(slug "$P/acme/gla")/memory" ]
check $? 0 "an open key linking to a checkout an absolute confidential glob holds: refused, never the vault"
LGC="$T/glc1"; mkdir -p "$LGC/projects/$(slug "$P/acme/gl")" "$T/vault/memory/gl"; echo secret > "$T/vault/memory/gl/s.md"
ln -s "$T/vault/memory/gl" "$LGC/projects/$(slug "$P/acme/gl")/memory"
out=$(CLAUDE_REPOS_JSON="$T/glob.json" $KH check --config-dir "$LGC" 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'no home it may link to')|$(echo "$out" | grep -c 'acme/')" "1|1|0" \
  "check: a link from a checkout only a confidential glob holds is a fault, never counted linked, its scope unnamed"
rm -f "$LGC/projects/$(slug "$P/acme/gl")/memory"; rm -rf "$T/vault/memory/gl"
mkdir -p "$P/hc-knowledge/memory" "$P/hc/web"; git -C "$P/hc/web" init -q -b main; git -C "$P/hc-knowledge" init -q -b main
echo '{"repos": {"hc-knowledge": {}, "hc/web": {}, "tools": {}}, "scopes": {"hc": {"repos": ["hc-knowledge", "hc/web"], "confidential": true}}}' > "$T/hc.json"
LH="$T/hc1"; mkdir -p "$LH/projects/$(slug "$P/hc/web")/memory" "$LH/projects/$(slug "$P/tools")/memory"
echo s > "$LH/projects/$(slug "$P/hc/web")/memory/s.md"; echo t > "$LH/projects/$(slug "$P/tools")/memory/t.md"
out=$(CLAUDE_REPOS_JSON="$T/hc.json" $KH adopt --all --hold-confidential --config-dir "$LH"); rc=$?
check "$rc|$(echo "$out" | grep -c 'hc-knowledge\|hc/web\|hc-web')|$(echo "$out" | grep -c 'confidential repos\{0,1\}: .* held back')|$(echo "$out" | grep -c 'tools')" "0|0|1|1" \
  "--hold-confidential: a confidential repo's lines a count, the open repo's said"
check "$(cat "$P/hc-knowledge/memory/web/s.md" 2>/dev/null)" "s" "  the confidential repo still linked into its node"

echo "adopt: the fix round's review (round 2, 2026-11-23) — races at the move and the drop, a dry run's counts, an alias, an aside into an empty home, check's advice, --scope"
cat > "$T/r5.py" <<'PY2'
import os, sys
from pathlib import Path
import importlib.machinery, importlib.util
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader("kh", ld)); ld.exec_module(kh)
T = Path(sys.argv[2]); out = []
d = T / "pl2"; d.mkdir()
(d / "a").write_text("V1")
link = os.link
def racing(a, b, **k):   # a session replaces `a` (write-then-rename) right after it is linked in
    link(a, b, **k); (d / "new").write_text("V2 a session's edit"); os.rename(str(d / "new"), str(a))
os.link = racing
kh.place(d / "a", d / "b"); os.link = link
out.append(f"{(d / 'a').read_text()}|{(d / 'b').read_text()}")
src, dest = T / "sm-src", T / "sm-dest"; src.mkdir(); dest.mkdir()
(src / "s.md").write_text("S"); (dest / "s.md").write_text("S"); (src / "x.md").write_text("SX"); (dest / "x.md").write_text("HX")
(src / "MEMORY.md").write_text("- [X](x.md)\n")
ww = kh.write_whole
def editing(path, text):   # a session edits s.md after the names were settled
    ww(path, text); (src / "s.md").write_text("S + a line a live session added")
kh.write_whole = editing
kh.merge_into(src, dest, "t", False); kh.write_whole = ww
out.append((src / "s.md").read_text() if (src / "s.md").exists() else "gone")
for dry in (True, False):
    s2, d2 = T / f"dc-src-{dry}", T / f"dc-dest-{dry}"; s2.mkdir(); d2.mkdir()
    (s2 / "a.md").write_text("A"); (d2 / "z.md").write_text("Z")
    (s2 / f"{kh.ASIDE}1-2").write_text("- cut line\n"); (s2 / "MEMORY.md").write_text("- new line\n")
    n = kh.merge_into(s2, d2, "t", dry); out.append(f"{n['moved']}/{n['lines']}")
print(" ".join(out))
PY2
check "$(python3 "$T/r5.py" "$S/modules/atlas/bin/knowledge-home" "$T")" "V2 a session's edit|V1 S + a line a live session added 2/1 2/1" \
  "a file replaced after it was linked in, a 'same' file edited before its drop: both kept in the login folder; a dry run counts as the real run"
mkdir -p "$P/r5/real" "$T/v6/memory/real"; git -C "$P/r5/real" init -q -b main; ln -s "$P/r5/real" "$P/r5/alias"
echo '{"repos": {"r5/real": {}, "r5/alias": {}}, "scopes": {}}' > "$T/r5.json"
K6="env CLAUDE_REPOS_JSON=$T/r5.json ATLAS_VAULT=$T/v6 ACCOUNTS_FILE=$T/r2-accounts.json $KH"; R5="$T/r5a"
sr=$(slug "$P/r5/real"); mkdir -p "$R5/projects/$sr"; echo n > "$T/v6/memory/real/n.md"; ln -s "$T/v6/memory/real" "$R5/projects/$sr/memory"
$K6 adopt --all --quiet --config-dir "$R5" >/dev/null 2>&1; check $? 0 "an open alias sorting before the real key: judged by the checkout's own key, the link left as it is"
$K6 check --config-dir "$R5" >/dev/null 2>&1; check $? 0 "  check agrees"
mkdir -p "$P/r5/ep" "$T/v6/memory/ep"; git -C "$P/r5/ep" init -q -b main
echo '{"repos": {"r5/real": {}, "r5/alias": {}, "r5/ep": {}}, "scopes": {}}' > "$T/r5.json"
se=$(slug "$P/r5/ep"); mkdir -p "$R5/projects/$se/memory"; echo A > "$R5/projects/$se/memory/a.md"
printf -- '- [A](a.md) — the only index\n' > "$R5/projects/$se/memory/.MEMORY.md.knowledge-home-123-456"
$K6 adopt "$P/r5/ep" --config-dir "$R5" >/dev/null 2>&1; check $? 0 "a cut-short aside beside an empty home: merged"
check "$(cat "$T/v6/memory/ep/MEMORY.md" 2>/dev/null)|$(cat "$T/v6/memory/ep/a.md" 2>/dev/null)|$(ls -A "$T/v6/memory/ep" | grep -c knowledge-home)" "- [A](a.md) — the only index|A|0" \
  "  MEMORY.md written in the home from the aside, never carried in hidden"
LGP="$T/glp1"; mkdir -p "$LGP/projects/$(slug "$P/acme/gl")/memory"; echo s > "$LGP/projects/$(slug "$P/acme/gl")/memory/s.md"
wire "$LGP"; out=$(CLAUDE_REPOS_JSON="$T/glob.json" $KH check --config-dir "$LGP" 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'no home it may link to')|$(echo "$out" | grep -c 'adopt --all. merges')" "1|1|0" \
  "check: a plain folder adopt --all refuses gets no advice to run it"
mkdir -p "$P/hd-knowledge/memory" "$P/hd/app"; git -C "$P/hd/app" init -q -b main; git -C "$P/hd-knowledge" init -q -b main
echo '{"repos": {"hc-knowledge": {}, "hc/web": {}, "hd-knowledge": {}, "hd/app": {}}, "scopes": {"hc": {"repos": ["hc-knowledge", "hc/web"], "confidential": true}, "hd": {"repos": ["hd-knowledge", "hd/app"], "confidential": true}}}' > "$T/hd.json"
LD="$T/hd1"; mkdir -p "$LD/projects/$(slug "$P/hd/app")/memory" "$LD/projects/$(slug "$P/hc/web")/memory"
echo d > "$LD/projects/$(slug "$P/hd/app")/memory/d.md"; echo c > "$LD/projects/$(slug "$P/hc/web")/memory/c.md"
out=$(CLAUDE_REPOS_JSON="$T/hd.json" $KH adopt --all --scope hd --config-dir "$LD"); rc=$?
check "$rc|$(echo "$out" | grep -c 'hd-knowledge')|$(echo "$out" | grep -c 'hc-knowledge\|hc/web\|hc-web')|$(echo "$out" | grep -c 'held back')" "0|2|0|1" \
  "--scope: its own scope's lines whole, another confidential scope's a count"
CLAUDE_REPOS_JSON="$T/hd.json" $KH adopt --all --scope nope --config-dir "$LD" >/dev/null 2>&1; check $? 2 "  a --scope that names no confidential scope: refused"
mkdir -p "$P/sx-knowledge/memory" "$P/sx/web"; git -C "$P/sx/web" init -q -b main; git -C "$P/sx-knowledge" init -q -b main
echo '{"repos": {"sx-knowledge": {}, "sx/web": {}, "sy-knowledge": {}, "sy/web": {}}, "scopes": {"sx": {"repos": ["sx-knowledge", "sx/web"], "confidential": true}, "sy": {"repos": ["sy-knowledge", "sy/web"], "confidential": true}}}' > "$T/sxy.json"
LX="$T/sx1"; mkdir -p "$LX/projects/$(slug "$P/sx/web")" "$T/vsx/memory/web"; echo old > "$T/vsx/memory/web/n.md"
ln -s "$T/vsx/memory/web" "$LX/projects/$(slug "$P/sx/web")/memory"
out=$(CLAUDE_REPOS_JSON="$T/sxy.json" $KH adopt --all --dry-run --scope sx --config-dir "$LX" --vault "$T/vsx" 2>&1)
check "$(echo "$out" | grep -c 'sy/web')|$(echo "$out" | grep -c 'is also the memory of 1 confidential repo')" "0|1" \
  "  --scope: another confidential scope's same-name repo is a count in the refusal, never its name (build review 2026-11-28)"
out=$(CLAUDE_REPOS_JSON="$T/sxy.json" $KH adopt --all --quiet --config-dir "$LX" --vault "$T/vsx" 2>&1)
check "$(echo "$out" | grep -c 'held back')|$(echo "$out" | grep -c 'knowledge-home check')" "1|0" \
  "  the held summary names the scoped dry run, never check, which prints every scope (build review 2026-11-28)"

echo "adopt: the build fix round (round 3, 2026-11-24) — a move to another volume beside a live session, check by the checkout's own key"
cat > "$T/r6.py" <<'PY3'
import errno, os, shutil, sys
from pathlib import Path
import importlib.machinery, importlib.util
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader("kh", ld)); ld.exec_module(kh)
T = Path(sys.argv[2]); out = []
link, rename, copy2 = os.link, os.rename, shutil.copy2
def xdev(f):   # another volume: a link or rename out of the entry's own folder
    def g(a, b, **k):
        if os.path.dirname(str(a)) != os.path.dirname(str(b)):
            raise OSError(errno.EXDEV, "cross-device")
        return f(a, b, **k)
    return g
kh.os.link, kh.os.rename = xdev(link), xdev(rename)
def run(name, during):
    src, dest = T / f"{name}-src", T / f"{name}-dest"; src.mkdir(); dest.mkdir()
    (src / "a.md").write_text("V1")
    def copying(a, b, **k):
        r = copy2(a, b, **k); during(src, Path(a)); return r
    kh.shutil.copy2 = copying
    kh.move(src / "a.md", dest / "a.md"); kh.shutil.copy2 = copy2
    left = sorted(os.listdir(src))
    out.append(f"{(dest / 'a.md').read_text()}|{(src / 'a.md').read_text() if (src / 'a.md').exists() else 'GONE'}|{len(left)}")
def replaced(src, staged):   # a session writes a.md anew (write-then-rename) while it is copied
    (src / "new").write_text("V2 a session's edit"); rename(str(src / "new"), str(src / "a.md"))
def appended(src, staged):   # a session appends to the file it had open, now the stage
    with open(staged, "a") as f:
        f.write(" + a line")
run("rp", replaced); run("ap", appended)
src, dest = T / "cut-src", T / "cut-dest"; src.mkdir(); dest.mkdir()
(src / f"{kh.STAGE}1-2-c.md").write_text("C"); (src / "MEMORY.md").write_text("- [C](c.md)\n")
kh.merge_into(src, dest, "t", False)
out.append(f"{(dest / 'c.md').read_text() if (dest / 'c.md').exists() else 'missing'}|{len(os.listdir(src))}")
print(" ".join(out))
PY3
check "$(python3 "$T/r6.py" "$S/modules/atlas/bin/knowledge-home" "$T")" "V1|V2 a session's edit|1 V1|V1 + a line|1 C|0" \
  "another volume: a file written anew or appended to during the copy stays in the login folder; a stage a cut run left is merged under its name"
mkdir -p "$P/r7/st" "$T/v7/memory"; git -C "$P/r7/st" init -q -b main; echo '{"repos": {"r7/st": {}}, "scopes": {}}' > "$T/r7.json"
R7="$T/r7a"; s7=$(slug "$P/r7/st"); mkdir -p "$R7/projects/$s7/.knowledge-home-stage-1-2-memory"; echo n > "$R7/projects/$s7/.knowledge-home-stage-1-2-memory/n.md"
env CLAUDE_REPOS_JSON="$T/r7.json" ATLAS_VAULT="$T/v7" ACCOUNTS_FILE="$T/r2-accounts.json" $KH adopt "$P/r7/st" --config-dir "$R7" >/dev/null 2>&1; rc=$?
check "$rc|$(readlink "$R7/projects/$s7/memory")|$(cat "$T/v7/memory/st/n.md" 2>/dev/null)|$(ls -A "$R7/projects/$s7" | grep -c knowledge-home)" "0|$T/v7/memory/st|n|0" \
  "  a whole folder a cut run left staged: put back, then moved and linked"
mkdir -p "$P/r8/real" "$T/v8/memory/real"; git -C "$P/r8/real" init -q -b main; ln -s "$P/r8/real" "$P/r8/alias"
echo '{"repos": {"r8/real": {}, "r8/alias": {}, "c8-knowledge": {}, "c8/real": {}}, "scopes": {"c8": {"repos": ["c8-knowledge", "c8/real"], "confidential": true}}}' > "$T/r8.json"
K8="env CLAUDE_REPOS_JSON=$T/r8.json ATLAS_VAULT=$T/v8 ACCOUNTS_FILE=$T/r2-accounts.json $KH"; R8="$T/r8a"; s8=$(slug "$P/r8/real")
mkdir -p "$R8/projects/$s8"; ln -s "$T/v8/memory/real" "$R8/projects/$s8/memory"
out=$($K8 check --config-dir "$R8" 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'may hold the memory of confidential c8/real.*plain folder in place of the link')" "1|1" \
  "check: an open alias sorting first is judged by the checkout's own key — its link into a confidential twin's folder is a fault"
echo '{"repos": {"r8/real": {}, "r8/alias": {}, "o8/real": {}}, "scopes": {}}' > "$T/r8.json"
echo z > "$T/v8/memory/real/z.md"; rm "$R8/projects/$s8/memory"; mkdir -p "$R8/projects/$s8/memory"; echo p > "$R8/projects/$s8/memory/p.md"
out=$($K8 check --config-dir "$R8" 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'shares the vault.s memory/real with o8/real')|$(echo "$out" | grep -c 'adopt --all. merges')" "0|1|0" \
  "  and an open twin of its own key's name: the twins note adopt --all agrees with, never its advice"

echo "adopt: the build review's round 1 (2026-11-24) — what a cut-short move to another volume leaves, put back; the held count"
cat > "$T/kill.py" <<'PY4'
import errno, os, shutil, sys
import importlib.machinery, importlib.util
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader("kh", ld)); ld.exec_module(kh)
rename, link, ct = os.rename, os.link, shutil.copytree
def xdev(f):   # another volume: a link or rename out of the entry's own folder
    def g(a, b, **k):
        if os.path.dirname(str(a)) != os.path.dirname(str(b)):
            raise OSError(errno.EXDEV, "cross-device")
        return f(a, b, **k)
    return g
kh.os.rename, kh.os.link = xdev(rename), xdev(link)
def killed(a, b, **k):   # the hook's timeout, mid-copy
    ct(a, b, **k); os._exit(9)
kh.shutil.copytree = killed
sys.exit(kh.main(sys.argv[2:]))
PY4
mkdir -p "$P/k9/app" "$P/k9-knowledge/memory" "$T/v9/memory/app"; git -C "$P/k9/app" init -q -b main; git -C "$P/k9-knowledge" init -q -b main
echo '{"repos": {"k9-knowledge": {}, "k9/app": {}}, "scopes": {"k9": {"repos": ["k9-knowledge", "k9/app"], "confidential": true}}}' > "$T/k9.json"
K9="env CLAUDE_REPOS_JSON=$T/k9.json ATLAS_VAULT=$T/v9 ACCOUNTS_FILE=$T/r2-accounts.json"; L9="$T/k9a"; s9=$(slug "$P/k9/app")
echo old > "$T/v9/memory/app/old.md"; mkdir -p "$L9/projects/$s9"; ln -s "$T/v9/memory/app" "$L9/projects/$s9/memory"
$K9 python3 "$T/kill.py" "$S/modules/atlas/bin/knowledge-home" adopt --all --quiet --config-dir "$L9" >/dev/null 2>&1
$K9 $KH adopt --all --quiet --config-dir "$L9" >/dev/null 2>&1; rc=$?
check "$rc|$(cat "$P/k9-knowledge/memory/app/old.md" 2>/dev/null)|$(ls -A "$T/v9/memory" | grep -c knowledge-home-stage)" "0|old|0" \
  "a rehome to another volume killed mid-copy: the next run puts the old home back and moves it, never an empty home"
check "$($K9 $KH check --config-dir "$L9" 2>&1 | grep -c 'app.knowledge-home-partial is a cut-short copy')" "1" "  check notes the copy the kill left"
mkdir -p "$P/k8/app"; git -C "$P/k8/app" init -q -b main; echo '{"repos": {"k8/app": {}}, "scopes": {}}' > "$T/k8.json"
K8b="env CLAUDE_REPOS_JSON=$T/k8.json ATLAS_VAULT=$T/v9 ACCOUNTS_FILE=$T/r2-accounts.json"; L8="$T/k8a"; s8b=$(slug "$P/k8/app")
mkdir -p "$L8/projects/$s8b/memory"; echo OLD > "$L8/projects/$s8b/memory/old.md"
$K8b python3 "$T/kill.py" "$S/modules/atlas/bin/knowledge-home" adopt --all --quiet --config-dir "$L8" >/dev/null 2>&1
check "$($K8b $KH adopt --all --dry-run --config-dir "$L8" 2>&1 | grep -c 'would move .*knowledge-home-stage-.*-memory')" "1" \
  "  a whole folder staged by a killed move: the dry run reads the stage, as the real run moves it"
$K8b $KH check --config-dir "$L8" 2>&1 | grep -q "knowledge-home-stage-.*-memory is what a cut-short move"; check $? 0 "  check faults on the stage"
mkdir -p "$L8/projects/$s8b/memory"; echo NEW > "$L8/projects/$s8b/memory/new.md"   # a session writes before the next start
$K8b $KH adopt --all --quiet --config-dir "$L8" >/dev/null 2>&1; rc=$?
check "$rc|$(ls -A "$T/v9/memory/app" | tr '\n' ' ')|$(ls -A "$L8/projects/$s8b" | tr '\n' ' ')" "0|new.md old.md |memory " \
  "  beside a memory/ a session made anew: the stage merged in, then moved and linked"
cat > "$T/r7.py" <<'PY5'
import errno, os, shutil, sys
from pathlib import Path
import importlib.machinery, importlib.util
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader("kh", ld)); ld.exec_module(kh)
T = Path(sys.argv[2]); out = []
link, rename, copy2, ct = os.link, os.rename, shutil.copy2, shutil.copytree
def xdev(f):
    def g(a, b, **k):
        if os.path.dirname(str(a)) != os.path.dirname(str(b)):
            raise OSError(errno.EXDEV, "cross-device")
        return f(a, b, **k)
    return g
kh.os.link, kh.os.rename = xdev(link), xdev(rename)
src, dest = T / "pf-src", T / "pf-dest"; src.mkdir(); dest.mkdir(); (src / "a.md").write_text("A")
def racing(a, b, **k):   # a writer makes the name in the home during the copy
    r = copy2(a, b, **k); (dest / "a.md").write_text("B"); return r
kh.shutil.copy2 = racing
try:
    kh.move(src / "a.md", dest / "a.md")
except OSError:
    pass
kh.shutil.copy2 = copy2
out.append(f"{sorted(os.listdir(src))}{sorted(os.listdir(dest))}")
src, dest = T / "tf-src" / "memory", T / "tf-dest"; src.mkdir(parents=True); (src / "MEMORY.md").write_text("- [A](a.md)\n")
f = open(src / "MEMORY.md", "a")
def appending(a, b, **k):   # a session appends to the file it held open, after the copy
    r = ct(a, b, **k); f.write("- a late line\n"); f.flush(); return r
kh.shutil.copytree = appending
kh.move(src, dest); kh.shutil.copytree = ct; f.close()
stage = [e for e in (T / "tf-src").iterdir() if kh.STAGED_RE.match(e.name)]
out.append(f"{len(stage)}|{(stage[0] / 'MEMORY.md').read_text().count('late') if stage else 0}")
src, dest = T / "sn-src", T / "sn-dest"; src.mkdir(); dest.mkdir()
(src / "notes.md").write_text("new"); (src / f"{kh.STAGE}1-2-notes.md").write_text("old"); (src / "MEMORY.md").write_text("- [N](notes.md)\n")
(dest / "keep.md").write_text("K")
kh.merge_into(src, dest, "t", False)
out.append(f"{sorted(os.listdir(dest))}|{(dest / 'notes.md').read_text()}|{(dest / 'notes.from-t.md').read_text()}")
print(" ".join(out))
PY5
check "$(python3 "$T/r7.py" "$S/modules/atlas/bin/knowledge-home" "$T")" "['a.md']['a.md'] 1|1 ['MEMORY.md', 'keep.md', 'notes.from-t.md', 'notes.md']|new|old" \
  "a move refused at the end leaves no partial copy; a folder written in place after its copy keeps its stage; a stage beside its name merges as .from-<login>"
mkdir -p "$P/o9/web" "$P/c9-knowledge/memory"; git -C "$P/o9/web" init -q -b main; git -C "$P/c9-knowledge" init -q -b main
echo '{"repos": {"o9/web": {}, "c9-knowledge": {}, "c9/web": {}}, "scopes": {"c9": {"repos": ["c9-knowledge", "c9/web"], "confidential": true}}}' > "$T/c9.json"
K9c="env CLAUDE_REPOS_JSON=$T/c9.json ATLAS_VAULT=$T/v9 ACCOUNTS_FILE=$T/r2-accounts.json $KH"; mkdir -p "$T/c9a/projects"
out=$($K9c adopt --all --hold-confidential --config-dir "$T/c9a" 2>&1)
check "$(echo "$out" | grep -c '1 confidential repo: 1 line held back; 1 open repo held for a confidential twin')" "1" \
  "--hold-confidential: an open repo held for its confidential twin is counted as one, never as a confidential repo (the anchor is the one)"
check "$($K9c adopt --all --scope c9 --config-dir "$T/c9a" 2>&1 | grep -c 'o9/web: shares the vault.s memory/web with c9/web')" "1" \
  "  --scope of the twin's own scope: its line whole"
check "$($K9c adopt --all --quiet --config-dir "$T/c9a" 2>&1 | grep -c 'held for a confidential twin')" "0" \
  "--quiet (the hook): an open repo held for its confidential twin alone says nothing at every start (the finish review)"
# a confidential twin whose folder name differs only in case is a twin: a Mac's volume gives them one folder
mkdir -p "$P/o8/site" "$P/c8-knowledge/memory" "$T/v8c/memory"; git -C "$P/o8/site" init -q -b main; git -C "$P/c8-knowledge" init -q -b main
echo '{"repos": {"o8/site": {}, "c8-knowledge": {}, "c8/Site": {}}, "scopes": {"c8": {"repos": ["c8-knowledge", "c8/Site"], "confidential": true}}}' > "$T/c8.json"
s8=$(slug "$(cd "$P/o8/site" && pwd -P)"); mkdir -p "$T/c8a/projects/$s8/memory"; echo o > "$T/c8a/projects/$s8/memory/o.md"
env CLAUDE_REPOS_JSON="$T/c8.json" ATLAS_VAULT="$T/v8c" ACCOUNTS_FILE="$T/r2-accounts.json" $KH adopt --all --quiet --config-dir "$T/c8a" >/dev/null 2>&1
check "$([ -L "$T/c8a/projects/$s8/memory" ] && echo linked || echo plain)|$(ls -A "$T/v8c/memory" 2>/dev/null | grep -ci '^site$')" "plain|0" \
  "a case-only confidential twin (c8/Site beside open o8/site): the open repo is held, never linked into memory/site (the landing review)"
# a confidential repo reached through a link, which main homed in the vault under its resolved name: rehomed into its node
mkdir -p "$T/ext7/acme-ln" "$P/e7" "$P/c7-knowledge/memory" "$T/v7/memory/acme-ln"; git -C "$T/ext7/acme-ln" init -q -b main
git -C "$P/c7-knowledge" init -q -b main; ln -s "$T/ext7/acme-ln" "$P/e7/ln"; echo s > "$T/v7/memory/acme-ln/s.md"
echo '{"repos": {"c7-knowledge": {}, "e7/ln": {}}, "scopes": {"c7": {"repos": ["c7-knowledge", "e7/ln"], "confidential": true}}}' > "$T/c7.json"
s7=$(slug "$(cd "$T/ext7/acme-ln" && pwd -P)"); mkdir -p "$T/c7a/projects/$s7"; ln -s "$T/v7/memory/acme-ln" "$T/c7a/projects/$s7/memory"
env CLAUDE_REPOS_JSON="$T/c7.json" ATLAS_VAULT="$T/v7" ACCOUNTS_FILE="$T/r2-accounts.json" $KH adopt --all --quiet --config-dir "$T/c7a" >/dev/null 2>&1; rc=$?
check "$rc|$(readlink "$T/c7a/projects/$s7/memory")|$(cat "$P/c7-knowledge/memory/ln/s.md" 2>/dev/null)" "0|$P/c7-knowledge/memory/ln|s" \
  "a linked confidential repo's old vault home under its resolved name: rehomed into its node (the landing review)"
# a key under a folder this login cannot search reads as not here, never a traceback (the finish review)
mkdir -p "$P/lk10/app" && chmod 000 "$P/lk10"
echo '{"repos": {"lk10/app": {}}, "scopes": {}}' > "$T/r10.json"
out=$(CLAUDE_REPOS_JSON="$T/r10.json" ATLAS_VAULT="$T/v10" $KH adopt --all --quiet --config-dir "$T/c9a" 2>&1); rc=$?
out2=$(CLAUDE_REPOS_JSON="$T/r10.json" ATLAS_VAULT="$T/v10" $KH check --config-dir "$T/c9a" --vault "$T/v10" 2>&1)
chmod 755 "$P/lk10"
check "$rc|$(echo "$out$out2" | grep -c Traceback)" "0|0" "an unsearchable key's folder: adopt --all and check go on, no traceback"
# repoint: a renamed entry's pointers into it, with ./ and an anchor, follow it (the finish review)
check "$(python3 -B - "$S/modules/atlas/bin/knowledge-home" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader("kh", ld)); ld.exec_module(kh)
r = {"topics": "topics.from-l1", "a.md": "a.from-l1.md"}
print(kh.repoint("[T](topics/a.md) [A](./a.md) [S](a.md#sec) [P](a.md) [K](ab.md)", r))
PY
)" "[T](topics.from-l1/a.md) [A](./a.from-l1.md) [S](a.from-l1.md#sec) [P](a.from-l1.md) [K](ab.md)" \
  "repoint: pointers into a renamed folder, ./ and #anchor forms follow the rename; another name is left alone"

echo "the SessionStart hook (hooks/memory_links.py)"
HK="env CLAUDE_REPOS_JSON=$T/all.json python3 $S/modules/atlas/hooks/memory_links.py"
mkdir -p "$H/.claude/projects/$(slug "$P/n1")/memory"; echo h > "$H/.claude/projects/$(slug "$P/n1")/memory/h.md"
out=$(echo '{}' | $HK); rc=$?
check "$rc|$(echo "$out" | grep -c '^🧠 memory links (atlas): .*merge')" "0|1" "a plain folder in the default login dir: merged, one line"
check "$(readlink "$H/.claude/projects/$(slug "$P/n1")/memory")|$(cat "$T/vault/memory/n1/h.md")" "$T/vault/memory/n1|h" "  linked, its file in the home"
check "$(echo '{}' | $HK)" "" "  the next session start prints nothing"
out=$(echo '{}' | CLAUDE_REPOS_JSON="$T/all-torn.json" python3 "$S/modules/atlas/hooks/memory_links.py"); rc=$?
check "$rc|$(echo "$out" | grep -c 'cannot be read')" "0|1" "  a registry that does not read: one line, exit 0, never a blocked start"

echo "the build review of 2026-11-26, round 1"
# two open keys reaching one checkout outside the projects folder: one home, whichever key a hand adopt names
mkdir -p "$T/ext8/gamma8"; git -C "$T/ext8/gamma8" init -q -b main; ln -s "$T/ext8/gamma8" "$P/al8"; ln -s "$T/ext8/gamma8" "$P/be8"
echo '{"repos": {"al8": {}, "be8": {}}, "scopes": {}}' > "$T/r8.json"; mkdir -p "$T/v8/memory"
m8="$T/l8/projects/$(slug "$T/ext8/gamma8")/memory"; mkdir -p "$m8"; echo a > "$m8/a.md"
K8="env CLAUDE_REPOS_JSON=$T/r8.json $KH"
$K8 adopt "$P/be8" --config-dir "$T/l8" --vault "$T/v8" >/dev/null 2>&1
check "$(readlink "$m8")" "$T/v8/memory/al8" "a checkout two open keys reach: a hand adopt of either links to the first key's home"
$K8 adopt --all --config-dir "$T/l8" --vault "$T/v8" >/dev/null 2>&1; rc=$?
$K8 check --config-dir "$T/l8" --vault "$T/v8" >/dev/null 2>&1
check "$rc|$?" "0|0" "  adopt --all and check agree with it"

# a key only an open scope names, sharing the vault folder a newly confidential repo's link reaches: never moved into the node
repo x4/film; repo oss4/film; repo c4-knowledge; mkdir -p "$P/c4-knowledge/memory" "$T/v4b/memory/film"; echo o > "$T/v4b/memory/film/oss.md"
echo '{"repos": {"x4/film": {}, "c4-knowledge": {}}, "scopes": {"c4": {"repos": ["c4-knowledge", "x4/film"], "confidential": true}, "o4": {"repos": ["oss4/film"]}}}' > "$T/r4b.json"
for r in x4/film oss4/film; do mkdir -p "$T/l4b/projects/$(slug "$P/$r")"; ln -s "$T/v4b/memory/film" "$T/l4b/projects/$(slug "$P/$r")/memory"; done
out=$(CLAUDE_REPOS_JSON="$T/r4b.json" $KH adopt --all --show-confidential --config-dir "$T/l4b" --vault "$T/v4b" 2>&1)
check "$(cat "$T/v4b/memory/film/oss.md" 2>/dev/null)|$(echo "$out" | grep -c 'also the memory of repo oss4/film')" "o|1" \
  "a vault folder a key only an open scope names shares: never moved into a confidential node whole"
# an open alias of a confidential checkout is no other repo: the old vault folder rehomes into the node
repo ca13/app; repo ca13-knowledge; mkdir -p "$P/ca13-knowledge/memory" "$P/zz13" "$T/v13/memory/app"; ln -s "$P/ca13/app" "$P/zz13/app"
echo '{"repos": {"ca13-knowledge": {}, "ca13/app": {}, "zz13/app": {}}, "scopes": {"ca13": {"repos": ["ca13-knowledge", "ca13/app"], "confidential": true}}}' > "$T/r13.json"
echo s > "$T/v13/memory/app/s.md"; mkdir -p "$T/l13/projects/$(slug "$P/ca13/app")"; ln -s "$T/v13/memory/app" "$T/l13/projects/$(slug "$P/ca13/app")/memory"
CLAUDE_REPOS_JSON="$T/r13.json" $KH adopt --all --config-dir "$T/l13" --vault "$T/v13" >"$T/r13.out" 2>&1
check "$?|$(cat "$P/ca13-knowledge/memory/app/s.md" 2>/dev/null)|$(grep -c 'also the memory of repo' "$T/r13.out")" "0|s|0" \
  "an open alias of a confidential checkout: the old vault folder rehomes into the node, never refused as another repo's"

# --hold-confidential on a host where everything is linked: no held count, so account setup reads ok
repo c5/app; repo c5-knowledge; mkdir -p "$P/c5-knowledge/memory" "$T/l5/projects"
echo '{"repos": {"c5/app": {}, "c5-knowledge": {}}, "scopes": {"c5": {"repos": ["c5-knowledge", "c5/app"], "confidential": true}}}' > "$T/r5.json"
CLAUDE_REPOS_JSON="$T/r5.json" $KH adopt --all --hold-confidential --config-dir "$T/l5" >/dev/null 2>&1
out=$(CLAUDE_REPOS_JSON="$T/r5.json" $KH adopt --all --hold-confidential --config-dir "$T/l5" 2>&1); rc=$?
check "$(readlink "$T/l5/projects/$(slug "$P/c5/app")/memory")" "$P/c5-knowledge/memory/app" "  (its link made by the first run)"
check "$rc|$(echo "$out" | grep -c 'held back')" "0|0" "--hold-confidential, all linked: no held count (an ok line is never held)"

# a scope whose repos is a string: no key per character
repo x6/s; repo tools6
echo '{"repos": {"x6/s": {}, "tools6": {}}, "scopes": {"o6": {"repos": "tools6"}}}' > "$T/r6.json"
check "$(CLAUDE_REPOS_JSON="$T/r6.json" $KH adopt --all --dry-run --config-dir "$T/l6" 2>&1 | grep -c 'shares the vault')" "0" \
  "a scope's repos as a string names no key per character"

# check's advice where adopt --all refuses: a plain folder beside a link to the full old home (rule 5)
mkdir -p "$T/ext12/tooling12"; git -C "$T/ext12/tooling12" init -q -b main; ln -s "$T/ext12/tooling12" "$P/tools12"
echo '{"repos": {"tools12": {}}, "scopes": {}}' > "$T/r12.json"; mkdir -p "$T/v12/memory/tooling12"; echo b > "$T/v12/memory/tooling12/b.md"
s12=$(slug "$T/ext12/tooling12"); mkdir -p "$T/l12a/projects/$s12/memory" "$T/l12b/projects/$s12"; echo a > "$T/l12a/projects/$s12/memory/a.md"
ln -s "$T/v12/memory/tooling12" "$T/l12b/projects/$s12/memory"
out=$(CLAUDE_REPOS_JSON="$T/r12.json" $KH check --config-dir "$T/l12a" --config-dir "$T/l12b" --vault "$T/v12" 2>&1)
check "$(echo "$out" | grep -c 'merge the two into one by hand')|$(echo "$out" | grep -c 'adopt --all. merges and links it')" "1|0" \
  "check: a plain folder beside a link to the full old home is a hand merge, never adopt --all's"
CLAUDE_REPOS_JSON="$T/r12.json" $KH adopt --all --config-dir "$T/l12a" --config-dir "$T/l12b" --vault "$T/v12" >"$T/r12.out" 2>&1
check "$?|$(grep -c 'places hold' "$T/r12.out")" "1|1" "  …which adopt --all refuses"

# the hook's cut lines are kept whole in the core's log dir, and its line names that file
rs=""; for i in 1 2 3 4 5; do repo h14/r$i; rs="$rs\"h14/r$i\": {},"; d="$H/.claude/projects/$(slug "$P/h14/r$i")/memory"; mkdir -p "$d"; echo x > "$d/x$i.md"; done
echo "{\"repos\": {${rs%,}}, \"scopes\": {}}" > "$T/r14.json"
out=$(echo '{}' | CLAUDE_REPOS_JSON="$T/r14.json" python3 "$S/modules/atlas/hooks/memory_links.py")
check "$(echo "$out" | grep -c "+1 more: $H/.local/state/regatta/memory-links.log")|$(grep -c 'vault/memory/r[1-5]' "$H/.local/state/regatta/memory-links.log" 2>/dev/null)" "1|5" \
  "the hook: past its few lines, the whole output kept in the log dir and named"

echo "the landing review's fix round (2026-12-10) — MEMORY.md's bytes kept, a non-UTF-8 name, the host in the tag"
# MEMORY.md's bytes pass through a merge as they are, a non-UTF-8 one included, through the aside and the append (kh-index-bytes)
repo b15/tools; echo '{"repos": {"b15/tools": {}}, "scopes": {}}' > "$T/r15.json"
L15="$T/l15/projects/$(slug "$P/b15/tools")/memory"; mkdir -p "$L15" "$T/v15/memory/tools"
echo theirs > "$T/v15/memory/tools/a.md"; printf -- '- [A](a.md)\n' > "$T/v15/memory/tools/MEMORY.md"
echo b > "$L15/b.md"; echo mine > "$L15/a.md"; printf -- '- [B](b.md) caf\351\n- [M](a.md) mine\n' > "$L15/MEMORY.md"
CLAUDE_REPOS_JSON="$T/r15.json" $KH adopt --all --quiet --config-dir "$T/l15" --vault "$T/v15" >/dev/null 2>&1; rc=$?
printf -- '- [A](a.md)\n- [B](b.md) caf\351\n- [M](a.from-h1-l15.md) mine\n' | cmp -s - "$T/v15/memory/tools/MEMORY.md"
check "$rc|$?|$(cat "$T/v15/memory/tools/a.from-h1-l15.md" 2>/dev/null)" "0|0|mine" \
  "a merge keeps MEMORY.md's non-UTF-8 byte as it was, never U+FFFD, the renamed file's pointer re-pointed"

# a non-UTF-8 name prints escaped under a strict stdout: the run goes on to the next repo (kh-say-encode)
repo b16/tools; repo b16/zeta; echo '{"repos": {"b16/tools": {}, "b16/zeta": {}}, "scopes": {}}' > "$T/r16.json"
cafe=$(printf 'caf\351'); mkdir -p "$T/v16/memory/$cafe" "$T/l16/projects/$(slug "$P/b16/tools")"; echo t > "$T/v16/memory/$cafe/t.md"
ln -s "$T/v16/memory/$cafe" "$T/l16/projects/$(slug "$P/b16/tools")/memory"
Z16="$T/l16/projects/$(slug "$P/b16/zeta")/memory"; mkdir -p "$Z16"; echo z > "$Z16/z.md"
out=$(CLAUDE_REPOS_JSON="$T/r16.json" PYTHONIOENCODING=utf-8:strict $KH adopt --all --config-dir "$T/l16" --vault "$T/v16" 2>&1)
check "$(echo "$out" | grep -c Traceback)|$(readlink "$Z16")" "0|$T/v16/memory/zeta" \
  "a non-UTF-8 name under a strict stdout: no traceback, the next repo still linked"

# the `.from-` tag names the host: one login label merging on two hosts makes two names, never one with two contents (kh-from-host)
repo b17/tools; echo '{"repos": {"b17/tools": {}}, "scopes": {}}' > "$T/r17.json"; s17=$(slug "$P/b17/tools")
mkdir -p "$(cfg_own h2/wharf-runs)"; echo h2 > "$(cfg_own h2/wharf-runs/host)"
for h in a b; do
  mkdir -p "$T/v17$h/memory/tools" "$T/h17$h/main/projects/$s17/memory"; echo home > "$T/v17$h/memory/tools/notes.md"
  echo "$h" > "$T/h17$h/main/projects/$s17/memory/notes.md"
done
CLAUDE_REPOS_JSON="$T/r17.json" $KH adopt --all --quiet --config-dir "$T/h17a/main" --vault "$T/v17a" >/dev/null 2>&1
CLAUDE_REPOS_JSON="$T/r17.json" REGATTA_CONFIG="$T/cfg/h2" $KH adopt --all --quiet --config-dir "$T/h17b/main" --vault "$T/v17b" >/dev/null 2>&1
check "$(cat "$T/v17a/memory/tools/notes.from-h1-main.md" 2>/dev/null)|$(cat "$T/v17b/memory/tools/notes.from-h2-main.md" 2>/dev/null)" "a|b" \
  "one login label on two hosts: each host's rename carries its host name"

echo "the landing review of 2026-12-11 — an empty old home, a crash's line"
# an empty old home holds nothing to move: rehomed beside a home another login filled first, never refused at every start
mkdir -p "$T/v18/memory/realname18" "$P/realname18"; git -C "$P/realname18" init -q -b main; ln -s "$P/realname18" "$P/alias18"
echo '{"repos": {"alias18": {}}, "scopes": {}}' > "$T/r18.json"; s18=$(slug "$P/realname18")
mkdir -p "$T/l18a/projects/$s18" "$T/l18b/projects/$s18/memory"; ln -s "$T/v18/memory/realname18" "$T/l18a/projects/$s18/memory"
echo note > "$T/l18b/projects/$s18/memory/n.md"
out=$(CLAUDE_REPOS_JSON="$T/r18.json" $KH adopt --all --config-dir "$T/l18b" --config-dir "$T/l18a" --vault "$T/v18" 2>&1); rc=$?
check "$rc|$(readlink "$T/l18a/projects/$s18/memory")|$(cat "$T/v18/memory/alias18/n.md" 2>/dev/null)|$([ -e "$T/v18/memory/realname18" ]; echo $?)|$(echo "$out" | grep -c 'merge by hand')" \
  "0|$T/v18/memory/alias18|note|1|0" "an empty old home beside a filled new one: rehomed, the empty folder gone, no refusal"

echo "the build review of 2026-12-14 — a twin's empty old home, an alias in a confidential scope"
# an empty old home an open twin still links to stays: the confidential repo is rehomed, the twin's link never dangles
mkdir -p "$P/k19-knowledge/memory" "$P/k19/site19" "$P/o19/site19" "$T/v19/memory/site19"
for r in k19-knowledge k19/site19 o19/site19; do git -C "$P/$r" init -q -b main; done
echo '{"repos": {"k19-knowledge": {}, "k19/site19": {}, "o19/site19": {}}, "scopes": {"k19": {"repos": ["k19-knowledge", "k19/site19"], "confidential": true}}}' > "$T/r19.json"
L19="$T/l19"; mkdir -p "$L19/projects/$(slug "$P/k19/site19")" "$L19/projects/$(slug "$P/o19/site19")"
ln -s "$T/v19/memory/site19" "$L19/projects/$(slug "$P/k19/site19")/memory"; ln -s "$T/v19/memory/site19" "$L19/projects/$(slug "$P/o19/site19")/memory"
CLAUDE_REPOS_JSON="$T/r19.json" $KH adopt --all --quiet --config-dir "$L19" --vault "$T/v19" >/dev/null 2>&1; rc=$?
CLAUDE_REPOS_JSON="$T/r19.json" $KH adopt --all --quiet --config-dir "$L19" --vault "$T/v19" >/dev/null 2>&1
check "$rc|$(readlink "$L19/projects/$(slug "$P/k19/site19")/memory")|$([ -d "$L19/projects/$(slug "$P/o19/site19")/memory" ]; echo $?)" \
  "0|$P/k19-knowledge/memory/site19|0" "an empty old home an open twin links to: the confidential repo rehomed, the twin's link still resolves (round 1)"
# a confidential checkout two scope entries reach (a key that is a link, and its absolute path) is no twin of itself
mkdir -p "$P/k20-knowledge/memory" "$T/ext20/app20" "$P/k20"; git -C "$P/k20-knowledge" init -q -b main; git -C "$T/ext20/app20" init -q -b main
ln -s "$T/ext20/app20" "$P/k20/app20"
printf '{"repos": {"k20-knowledge": {}, "k20/app20": {}}, "scopes": {"k20": {"repos": ["k20-knowledge", "k20/app20", "%s"], "confidential": true}}}' "$T/ext20/app20" > "$T/r20.json"
L20="$T/l20"; mkdir -p "$L20/projects"
out=$(CLAUDE_REPOS_JSON="$T/r20.json" $KH adopt --all --quiet --config-dir "$L20" --vault "$T/v19" 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c "[1-9][0-9]* refused\|✗")|$(readlink "$L20/projects/$(slug "$T/ext20/app20")/memory")" "0|0|$P/k20-knowledge/memory/app20" \
  "a confidential checkout a link key and its absolute path both name: linked into its node, never refused as its own twin (round 1)"

# a knowledge-home that crashes (here a core that refuses to import) gives the hook one line naming the cause
mkdir -p "$T/hc/modules"; cp -R "$S/modules/atlas" "$S/modules/regatta" "$T/hc/modules/"
printf 'raise ImportError("config incomplete: a stand-in")\n' >> "$T/hc/modules/regatta/hooks/common.py"
out=$(echo '{}' | python3 "$T/hc/modules/atlas/hooks/memory_links.py" 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c Traceback)|$(echo "$out" | grep -c 'knowledge-home failed: ImportError: config incomplete: a stand-in')" "0|0|1" \
  "the hook over a crash: exit 0, no traceback, one line naming the cause"

echo "the landing review of 2026-12-22 — scopes read safe, one lock, a shared old home, folders, links, pointers"
reg() { CLAUDE_REPOS_JSON="$T/$1.json"; export CLAUDE_REPOS_JSON; }   # the registry the next runs read
plain() { mkdir -p "$1/projects/$(slug "$2")/memory"; echo "$4" > "$1/projects/$(slug "$2")/memory/$3"; }   # login, checkout, file, text
memof() { echo "$1/projects/$(slug "$2")/memory"; }
OLDREG="${CLAUDE_REPOS_JSON-}"
repo k21-knowledge; mkdir -p "$P/k21-knowledge/memory"; repo k21/app21
for e in '/srv/owner/projects/k21/*' '/srv/owner/projects/k21/app21'; do
  rm -rf "$T/l21"; plain "$T/l21" "$P/k21/app21" n.md secret
  printf '{"repos": {"k21-knowledge": {}, "k21/app21": {}}, "scopes": {"k21": {"repos": ["k21-knowledge", "%s"], "confidential": true}}}' "$e" > "$T/r21.json"; reg r21
  out=$($KH adopt --all --quiet --config-dir "$T/l21" --vault "$T/v21" 2>&1); rc=$?
  check "$rc|$(cat "$(memof "$T/l21" "$P/k21/app21")/n.md")|$([ -e "$T/v21/memory/app21" ]; echo $?)|$(echo "$out" | grep -c app21)" "1|secret|1|0" \
    "a confidential entry for another host's projects folder ($e): nothing moved to the vault, the repo not named"
  mkdir -p "$T/v21/memory"
  check "$($KH where "$P/k21/app21" --vault "$T/v21" 2>&1 | grep -c "absolute entry for another host")|$($KH check --config-dir "$T/l21" --vault "$T/v21" | grep -c 'its memory has no home here')" "1|1" \
    "  where and check say why"
done
for f in '"true"' 1; do
  rm -rf "$T/l22" "$P/k21-knowledge/memory/app21"; plain "$T/l22" "$P/k21/app21" n.md secret; mkdir -p "$T/v22/memory"
  printf '{"repos": {"k21-knowledge": {}, "k21/app21": {}}, "scopes": {"k21": {"repos": ["k21-knowledge", "k21/app21"], "confidential": %s}}}' "$f" > "$T/r22.json"; reg r22
  $KH adopt --all --quiet --config-dir "$T/l22" --vault "$T/v22" >/dev/null 2>&1
  check "$(cat "$P/k21-knowledge/memory/app21/n.md" 2>/dev/null)|$([ -e "$T/v22/memory/app21" ]; echo $?)" "secret|1" "a confidential flag of $f: the memory goes to the node, never the vault"
done
# one lock for a hand adopt and the hook's
repo b23; echo '{"repos": {"b23": {}}, "scopes": {}}' > "$T/r23.json"; reg r23; mkdir -p "$T/v23/memory"; plain "$T/l23" "$P/b23" n.md x
LK=$(python3 -c "import sys; sys.path.insert(0, '$S/modules/regatta/hooks'); import common; print(common.LOG_DIR)")/knowledge-home.lock; mkdir -p "$(dirname "$LK")"
cat > "$T/hold.py" <<'PY'
import fcntl, subprocess, sys
f = open(sys.argv[1], "w"); fcntl.flock(f, fcntl.LOCK_EX)
r = subprocess.run(sys.argv[2:], capture_output=True, text=True)
print("%d|%d" % (r.returncode, "another run holds the lock" in r.stderr))
PY
check "$(python3 "$T/hold.py" "$LK" $KH adopt "$P/b23" --config-dir "$T/l23" --vault "$T/v23")|$([ -L "$(memof "$T/l23" "$P/b23")" ]; echo $?)" "1|1|1" "a hand adopt beside a running one: waits, then refuses, nothing moved"
$KH adopt "$P/b23" --config-dir "$T/l23" --vault "$T/v23" >/dev/null; check "$?|$(cat "$T/v23/memory/b23/n.md")" "0|x" "  the lock free again: moved"
$KH adopt --all --config-dir "$T/no23" --vault "$T/v23" >/dev/null 2>"$T/e23"; check "$?|$(grep -c 'no login dir' "$T/e23")" "2|1" "adopt --all with a mistyped --config-dir: exit 2, said"
# an old home two projects link to is never moved whole to one
repo b24/x24; repo b24/y24; echo '{"repos": {"b24/x24": {}, "b24/y24": {}}, "scopes": {}}' > "$T/r24.json"; reg r24
mkdir -p "$T/v24/memory/shared24"; echo n > "$T/v24/memory/shared24/n.md"
for r in x24 y24; do mkdir -p "$T/l24/projects/$(slug "$P/b24/$r")"; ln -s "$T/v24/memory/shared24" "$(memof "$T/l24" "$P/b24/$r")"; done
$KH adopt --all --quiet --config-dir "$T/l24" --vault "$T/v24" >/dev/null 2>&1; rc=$?
check "$rc|$(cat "$(memof "$T/l24" "$P/b24/x24")/n.md")|$(cat "$(memof "$T/l24" "$P/b24/y24")/n.md")" "1|n|n" "two repos linked to one old vault folder: refused, both still read it"
check "$($KH check --config-dir "$T/l24" --vault "$T/v24" | grep -c "another project's memory links to too")" 2 "  check faults both, never advising the rehome"
mkdir -p "$T/ext25a/site25" "$T/ext25b/site25" "$T/v25/memory/site25"; echo n > "$T/v25/memory/site25/n.md"
for x in a b; do git -C "$T/ext25$x/site25" init -q -b main; ln -s "$T/ext25$x/site25" "$P/web25$x"; mkdir -p "$T/l25/projects/$(slug "$T/ext25$x/site25")"; ln -s "$T/v25/memory/site25" "$(memof "$T/l25" "$T/ext25$x/site25")"; done
echo '{"repos": {"web25a": {}, "web25b": {}}, "scopes": {}}' > "$T/r25.json"; reg r25
$KH adopt --all --quiet --config-dir "$T/l25" --vault "$T/v25" >/dev/null 2>&1; rc=$?
check "$rc|$(cat "$(memof "$T/l25" "$T/ext25a/site25")/n.md")|$(cat "$(memof "$T/l25" "$T/ext25b/site25")/n.md")" "1|n|n" "two outside checkouts of one name homed by the old rule: refused, both still read it"
# two members of one folder name under an absolute glob
repo k26-knowledge; mkdir -p "$P/k26-knowledge/memory"; repo k26/a/web26; repo k26/b/Web26
printf '{"repos": {"k26-knowledge": {}, "k26/a/web26": {}, "k26/b/Web26": {}}, "scopes": {"k26": {"repos": ["k26-knowledge", "%s/k26/*"], "confidential": true}}}' "$P" > "$T/r26.json"; reg r26
plain "$T/l26" "$P/k26/a/web26" n.md a; plain "$T/l26" "$P/k26/b/Web26" n.md b; mkdir -p "$T/v26/memory"
$KH adopt --all --quiet --config-dir "$T/l26" --vault "$T/v26" >/dev/null 2>&1; rc=$?
check "$rc|$(ls "$P/k26-knowledge/memory" | grep -ci web26)" "1|0" "two repos of one folder name under a scope's absolute glob: refused, never merged"
out=$($KH check --config-dir "$T/l26" --vault "$T/v26"); check "$?|$(echo "$out" | grep -c 'folder name of 2 of its repos')" "1|1" "  check faults the shared name, compared as adopt compares it"
printf '{"repos": {"k26-knowledge": {}, "k26/a/web26": {}}, "scopes": {"k26": {"repos": ["k26-knowledge", "k26/a/web26", "%s/k26/a/web26"], "confidential": true}}}' "$P" > "$T/r26.json"
check "$($KH check --config-dir "$T/l26" --vault "$T/v26" | grep -c 'folder name of')" 0 "  one repo named by key and by path: no twin of itself"
# an open scope led by the vault: its home is no old home
repo vlt27; mkdir -p "$P/vlt27/memory/tools27"; echo h > "$P/vlt27/memory/tools27/h.md"; repo tools27
echo '{"repos": {"vlt27": {}, "tools27": {}}, "scopes": {"o27": {"repos": ["vlt27", "tools27"]}}}' > "$T/r27.json"; reg r27
mkdir -p "$T/l27a/projects/$(slug "$P/tools27")"; ln -s "$P/vlt27/memory/tools27" "$(memof "$T/l27a" "$P/tools27")"; plain "$T/l27b" "$P/tools27" n.md n
$KH adopt --all --quiet --config-dir "$T/l27a" --config-dir "$T/l27b" --vault "$P/vlt27" >/dev/null 2>&1; rc=$?
check "$rc|$(ls "$P/vlt27/memory/tools27" | tr '\n' ' ')|$($KH check --config-dir "$T/l27a" --vault "$P/vlt27" | grep -c 'old home')" "0|h.md n.md |0" "an open scope whose first repo is the vault: a second login's folder merged, no old home"
# folders, links and pointers in a merge
repo b28; echo '{"repos": {"b28": {}}, "scopes": {}}' > "$T/r28.json"; reg r28; mkdir -p "$T/v28/memory"
for l in a b c; do M="$(memof "$T/l28$l" "$P/b28")"; mkdir -p "$M/topics/deep"; echo t > "$M/topics/deep/a.md"; ln -s deep "$M/topics/ln"; echo '- [A](topics/deep/a.md)' > "$M/MEMORY.md"; done
echo extra > "$(memof "$T/l28c" "$P/b28")/topics/new.md"
$KH adopt --all --quiet --config-dir "$T/l28a" --config-dir "$T/l28b" --config-dir "$T/l28c" --vault "$T/v28" >/dev/null 2>&1
check "$(ls "$T/v28/memory/b28" | LC_ALL=C sort | tr '\n' ' ')|$(grep -c '' "$T/v28/memory/b28/MEMORY.md")|$(cat "$T/v28/memory/b28/topics.from-h1-l28c/new.md")" "MEMORY.md topics topics.from-h1-l28c |2|extra" \
  "a folder the home holds the same is dropped, one with a file more is kept beside it"
repo b29; echo '{"repos": {"b29": {}}, "scopes": {}}' > "$T/r29.json"; reg r29; mkdir -p "$T/v29/memory"; M="$(memof "$T/l29" "$P/b29")"
mkdir -p "$M"; echo out > "$M/../outside.md"; ln -s ../outside.md "$M/rel.md"; echo i > "$M/in.md"; ln -s in.md "$M/inner.md"
$KH adopt --all --quiet --config-dir "$T/l29" --vault "$T/v29" >/dev/null 2>&1
check "$(cat "$T/v29/memory/b29/rel.md")|$(readlink "$T/v29/memory/b29/inner.md")" "out|in.md" "a relative link out of the folder still resolves once moved; one inside stays relative"
repo b30; echo '{"repos": {"b30": {}}, "scopes": {}}' > "$T/r30.json"; reg r30; mkdir -p "$T/v30/memory/b30"; M="$(memof "$T/l30" "$P/b30")"; mkdir -p "$M"
for n in t.md 'my notes.md'; do echo home > "$T/v30/memory/b30/$n"; echo mine > "$M/$n"; done
printf '%s\n' '- [T](t.md "title")' '- [N](<my notes.md>)' '- [M](my%20notes.md)' > "$M/MEMORY.md"
$KH adopt --all --quiet --config-dir "$T/l30" --vault "$T/v30" >/dev/null 2>&1
check "$(cat "$T/v30/memory/b30/MEMORY.md")" "- [T](t.from-h1-l30.md \"title\")
- [N](<my notes.from-h1-l30.md>)
- [M](my%20notes.from-h1-l30.md)" "a renamed file's pointer follows with a title, angle brackets or percent escapes"
# two login dirs of one projects folder: the hook wired in either faults a plain folder
repo b31; echo '{"repos": {"b31": {}}, "scopes": {}}' > "$T/r31.json"; reg r31; mkdir -p "$T/v31/memory" "$T/l31b"; plain "$T/l31a" "$P/b31" n.md n
ln -s "$T/l31a/projects" "$T/l31b/projects"; echo '{"hooks": {"SessionStart": [{"hooks": [{"command": "x/memory_links.py"}]}]}}' > "$T/l31b/settings.json"
$KH check --config-dir "$T/l31a" --config-dir "$T/l31b" --vault "$T/v31" >/dev/null; check $? 1 "a projects folder two logins share, the hook wired in the second: a plain folder faults"
if [ -n "$OLDREG" ]; then CLAUDE_REPOS_JSON="$OLDREG"; else unset CLAUDE_REPOS_JSON; fi
# a crash part-way: the hook names it first, whatever was printed before
mkdir -p "$T/hd32/modules"; cp -R "$S/modules/atlas" "$S/modules/regatta" "$T/hd32/modules/"
printf 'for i in range(5): print("  move    repo%%d" %% i)\nraise RuntimeError("half way")\n' > "$T/hd32/modules/atlas/bin/knowledge-home"
out=$(echo '{}' | python3 "$T/hd32/modules/atlas/hooks/memory_links.py" 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'knowledge-home failed: RuntimeError: half way')" "0|1" "the hook over a crash after five moves: the cause is said"

echo "the landing review of 2026-12-22, round 2"
OLDREG="${CLAUDE_REPOS_JSON-}"
# a flag that is no boolean over a member list that is no list: refused, as under a real true
repo k33/app33; mkdir -p "$T/v33/memory"; plain "$T/l33" "$P/k33/app33" n.md s
echo '{"repos": {"k33/app33": {}}, "scopes": {"k33": {"repos": "k33/*", "confidential": "true"}}}' > "$T/r33.json"; reg r33
$KH adopt --all --quiet --config-dir "$T/l33" --vault "$T/v33" >/dev/null 2>"$T/e33"; check "$?|$(grep -c 'cannot be read' "$T/e33")|$([ -e "$T/v33/memory/app33" ]; echo $?)" "1|1|1" "a confidential scope whose repos is no list, its flag a string: nothing done"
# a clone the registry lacks under another host's confidential glob
repo k21/new34; ln -s "$P/k21/new34" "$P/newlink34"; plain "$T/l34" "$P/k21/new34" n.md s; mkdir -p "$T/v34/memory"
echo '{"repos": {"k21-knowledge": {}, "newlink34": {}}, "scopes": {"k21": {"repos": ["k21-knowledge", "/srv/owner/projects/k21/*"], "confidential": true}}}' > "$T/r34.json"; reg r34
$KH adopt --all --quiet --config-dir "$T/l34" --vault "$T/v34" >/dev/null 2>&1; rc=$?
check "$rc|$(ls "$T/v34/memory" | grep -c 34)|$($KH where "$P/k21/new34" --vault "$T/v34" 2>/dev/null)" "1|0|" "an unregistered clone under another host's confidential glob, reached by an open link key: never the vault"
# MEMORY.md joins as a block: fences, blank lines and repeats kept, a held index line left out, the same text never twice
repo b35; echo '{"repos": {"b35": {}}, "scopes": {}}' > "$T/r35.json"; reg r35; mkdir -p "$T/v35/memory/b35"
printf '# Memory\n- [H](h.md) — held\n' > "$T/v35/memory/b35/MEMORY.md"
F35='## Deploy\n```\nmake x\n```\n- owner: ann\n\n## Test\n```\nmake y\n```\n- owner: ann\n'
for l in a b; do M="$(memof "$T/l35$l" "$P/b35")"; mkdir -p "$M"; printf -- "- [H](h.md) — held\n- [N](n.md)\n$F35" > "$M/MEMORY.md"; done
$KH adopt --all --quiet --config-dir "$T/l35a" --config-dir "$T/l35b" --vault "$T/v35" >/dev/null 2>&1
check "$(cat "$T/v35/memory/b35/MEMORY.md")" "$(printf -- "# Memory\n- [H](h.md) — held\n- [N](n.md)\n$F35")" "MEMORY.md merges as a block, its fences whole, the second login's same text not added again"
repo b36; echo '{"repos": {"b36": {}}, "scopes": {}}' > "$T/r36.json"; reg r36; mkdir -p "$T/v36/memory/b36"; M="$(memof "$T/l36" "$P/b36")"; mkdir -p "$M"
printf -- '- a\r\n- b\r\n' > "$M/MEMORY.md"; echo theirs > "$T/v36/memory/b36/c.md"; echo mine > "$M/c.md"; echo 'see [C](c.md)' > "$M/t.md"; ln -s /etc/hosts "$M/l"; ln -s /etc/hosts "$T/v36/memory/b36/l"
$KH adopt --all --quiet --config-dir "$T/l36" --vault "$T/v36" >/dev/null 2>&1; D="$T/v36/memory/b36"
check "$(od -c "$D/MEMORY.md" | grep -c '\\r')|$(cat "$D/t.md")|$(ls "$D" | grep -c '^l')" "1|see [C](c.from-h1-l36.md)|1" "line ends kept, a moved note's link follows its renamed neighbour, a link the home holds the same dropped"
# another host's sync took the old home away: its last committed files come back into the node
repo k37-knowledge; mkdir -p "$P/k37-knowledge/memory"; repo k37/w37; git init -q -b main "$T/v37"; mkdir -p "$T/v37/memory/w37/sub"; echo n > "$T/v37/memory/w37/n.md"; echo d > "$T/v37/memory/w37/sub/d.md"
git -C "$T/v37" add -A; git -C "$T/v37" commit -qm one; git -C "$T/v37" rm -rq memory; git -C "$T/v37" commit -qm moved
echo '{"repos": {"k37-knowledge": {}, "k37/w37": {}}, "scopes": {"k37": {"repos": ["k37-knowledge", "k37/w37"], "confidential": true}}}' > "$T/r37.json"; reg r37
mkdir -p "$T/l37/projects/$(slug "$P/k37/w37")"; ln -s "$T/v37/memory/w37" "$(memof "$T/l37" "$P/k37/w37")"
out=$($KH adopt --all --show-confidential --config-dir "$T/l37" --vault "$T/v37" 2>&1)
check "$(cat "$(memof "$T/l37" "$P/k37/w37")/n.md")|$(cat "$P/k37-knowledge/memory/w37/sub/d.md")|$(echo "$out" | grep -c '2 files put back')" "n|d|1" "an old home another host moved away: its files come back from the vault's history, said"
# one login dir that cannot be written never stops the next
repo b38; echo '{"repos": {"b38": {}}, "scopes": {}}' > "$T/r38.json"; reg r38; mkdir -p "$T/v38/memory" "$T/l38a"; ln -s "$T/gone38" "$T/l38a/projects"; plain "$T/l38b" "$P/b38" n.md n
out=$($KH adopt --all --quiet --config-dir "$T/l38a" --config-dir "$T/l38b" --vault "$T/v38" 2>&1); rc=$?
check "$rc|$([ -L "$(memof "$T/l38b" "$P/b38")" ]; echo $?)|$(echo "$out" | grep -c "✗ $T/l38a")" "1|0|1" "a login dir whose projects folder is gone: named, the next one still linked"
# a same-named checkout no registry holds links to the folder too
repo k21/site39; repo mine39/site39; mkdir -p "$T/v39/memory/site39"; echo n > "$T/v39/memory/site39/n.md"
echo '{"repos": {"k21-knowledge": {}, "k21/site39": {}}, "scopes": {"k21": {"repos": ["k21-knowledge", "k21/site39"], "confidential": true}}}' > "$T/r39.json"; reg r39
for r in k21 mine39; do mkdir -p "$T/l39/projects/$(slug "$P/$r/site39")"; ln -s "$T/v39/memory/site39" "$(memof "$T/l39" "$P/$r/site39")"; done
$KH adopt --all --quiet --config-dir "$T/l39" --vault "$T/v39" >/dev/null 2>&1; rc=$?
check "$rc|$(cat "$(memof "$T/l39" "$P/mine39/site39")/n.md")" "1|n" "an unregistered checkout of the same name links to the old home: refused, its memory kept"
rm -rf "$P/mine39"; $KH adopt --all --quiet --config-dir "$T/l39" --vault "$T/v39" >/dev/null 2>&1; rc=$?
check "$rc|$(cat "$P/k21-knowledge/memory/site39/n.md" 2>/dev/null)" "0|n" "  its checkout gone, the stale link keeps nothing in the vault"
# a repo an open scope also lists by another host's path is no twin of itself; a twin's link is read
repo tools40; echo '{"repos": {"tools40": {}}, "scopes": {"o": {"repos": ["/srv/owner/projects/tools40"]}}}' > "$T/r40.json"; reg r40; mkdir -p "$T/v40/memory"; plain "$T/l40" "$P/tools40" n.md n
$KH adopt --all --quiet --config-dir "$T/l40" --vault "$T/v40" >/dev/null 2>&1; check "$?|$(cat "$T/v40/memory/tools40/n.md" 2>/dev/null)" "0|n" "a repo listed by another host's path too: linked, no twin of itself"
repo x41/film41; repo o41/film41; mkdir -p "$T/v41/memory" "$P/k21-knowledge/memory/z41" "$T/l41/projects/$(slug "$P/x41/film41")"; ln -s "$P/k21-knowledge/memory/z41" "$(memof "$T/l41" "$P/x41/film41")"
echo '{"repos": {"k21-knowledge": {}, "x41/film41": {}, "o41/film41": {}}, "scopes": {"k21": {"repos": ["k21-knowledge"], "confidential": true}}}' > "$T/r41.json"; reg r41
out=$($KH check --config-dir "$T/l41" --vault "$T/v41"); check "$?|$(echo "$out" | grep -c "links to a confidential scope's node, not x41/film41's home")" "1|1" "check: a twin's link into a confidential node faults"
echo '{"repos": {"x41/film41": {}, "o41/film41": {}}, "scopes": {}}' > "$T/r41.json"; rm "$(memof "$T/l41" "$P/x41/film41")"; plain "$T/l41" "$P/x41/film41" n.md n
mkdir -p "$T/v41/memory/film41"; echo z > "$T/v41/memory/film41/z.md"
out=$($KH check --config-dir "$T/l41" --vault "$T/v41"); check "$?|$(echo "$out" | head -1 | grep -c '1 plain folder left on purpose (noted below)')" "0|1" "  its plain folder: the first line counts it"
if [ -n "$OLDREG" ]; then CLAUDE_REPOS_JSON="$OLDREG"; else unset CLAUDE_REPOS_JSON; fi
# the hook: a run past its bound is killed with its children and left; the log keeps an earlier run
sed 's/^TIMEOUT = 20 /TIMEOUT = 1 /' "$S/modules/atlas/hooks/memory_links.py" > "$T/hd32/modules/atlas/hooks/memory_links.py"
printf 'import subprocess, sys\np = subprocess.Popen(["sleep", "30"])\nopen(%s, "w").write(str(p.pid))\np.wait()\n' "'$T/kid42'" > "$T/hd32/modules/atlas/bin/knowledge-home"
t0=$(date +%s); out=$(echo '{}' | python3 "$T/hd32/modules/atlas/hooks/memory_links.py" 2>&1); rc=$?; t1=$(date +%s); sleep 0.3
case "$(ps -o stat= -p "$(cat "$T/kid42")" 2>/dev/null)" in (""|Z*) kid=gone;; (*) kid=alive;; esac
check "$rc|$(echo "$out" | grep -c 'ran past 1 s')|$([ $((t1 - t0)) -lt 10 ]; echo $?)|$kid" "0|1|0|gone" "the hook past its bound: said, the start goes on, the child's own child killed"
for w in first second; do
  printf 'for i in range(6): print("  %s   repo%%d" %% i)\n' "$w" > "$T/hd32/modules/atlas/bin/knowledge-home"
  out=$(echo '{}' | python3 "$T/hd32/modules/atlas/hooks/memory_links.py" 2>&1)
done
LG42=$(echo "$out" | sed -n 's/.*more: \(.*\))$/\1/p'); check "$(grep -c 'first   repo' "$LG42")|$(grep -c 'second   repo' "$LG42")" "6|6" "  two starts' logs: the first's kept beside the second's"

echo "the landing review of 2026-12-22, the cap's fixes — one restore a repo, whole or not at all; other repos' links"
OLDREG="${CLAUDE_REPOS_JSON-}"; N="$P/k21-knowledge/memory"
kreg() { printf '{"repos": {"k21-knowledge": {}, "k21/%s": {}%s}, "scopes": {"k21": {"repos": ["k21-knowledge", "k21/%s"%s], "confidential": true}}}' "$1" "${2-}" "$1" "${3-}" > "$T/$1.json"; reg "$1"; }
goneat() {   # vault folder name, then its files: committed, then the folder's removal committed
  local v="$T/v$1" n="$1" f; shift; git init -q -b main "$v"; mkdir -p "$v/memory/$n"; for f in "$@"; do echo "$f" > "$v/memory/$n/$f.md"; done
  git -C "$v" add -A; git -C "$v" commit -qm one; git -C "$v" rm -rq memory; git -C "$v" commit -qm moved
}
dangle() { mkdir -p "$1/projects/$(slug "$2")"; ln -s "$3" "$(memof "$1" "$2")"; }
# a different repo another host lists by a path of the same ending is a twin still
repo site50; mkdir -p "$T/v50/memory/site50"; echo c > "$T/v50/memory/site50/client.md"; plain "$T/l50" "$P/site50" mine.md m
echo '{"repos": {"site50": {}}, "scopes": {"o": {"repos": ["site50", "/srv/owner/projects/acme/site50"]}}}' > "$T/r50.json"; reg r50
$KH adopt --all --quiet --config-dir "$T/l50" --vault "$T/v50" >/dev/null 2>&1
check "$(ls "$T/v50/memory/site50")|$([ -L "$(memof "$T/l50" "$P/site50")" ]; echo $?)" "client.md|1" "another host's different repo of the same folder name: a twin, never merged"
# a folder two repos shared is never restored into one repo's node
repo k21/s51; repo o51/s51; goneat s51 mine theirs; kreg s51 ', "o51/s51": {}'; dangle "$T/l51" "$P/k21/s51" "$T/vs51/memory/s51"
out=$($KH adopt --all --show-confidential --config-dir "$T/l51" --vault "$T/vs51" 2>&1)
check "$(ls "$N/s51")|$(echo "$out" | grep -c "also the memory of repo o51/s51: its notes stay")" "|1" "a gone folder another repo shared: not restored, the commit named"
repo k21/s52; goneat s52 n; kreg s52 '' ', "/srv/owner/projects/k21/s52"'; dangle "$T/l52" "$P/k21/s52" "$T/vs52/memory/s52"
$KH adopt --all --quiet --config-dir "$T/l52" --vault "$T/vs52" >/dev/null 2>&1; check "$?|$(cat "$N/s52/n.md" 2>/dev/null)" "0|n" "  the same repo under another host's path shares nothing: restored"
# another project's live link refuses the rehome: a registered repo of another name, a checkout outside the projects folder
for w in reg out; do
  a="a53$w"; repo "k21/$a"; mkdir -p "$T/v53$w/memory/$a"; echo n > "$T/v53$w/memory/$a/n.md"
  if [ $w = reg ]; then repo foo53; O="$P/foo53"; kreg "$a" ', "foo53": {}'; else O="$H/work/$a"; mkdir -p "$O"; git -C "$O" init -q -b main; kreg "$a"; fi
  dangle "$T/l53$w" "$P/k21/$a" "$T/v53$w/memory/$a"; dangle "$T/l53$w" "$O" "$T/v53$w/memory/$a"
  $KH adopt --all --quiet --config-dir "$T/l53$w" --vault "$T/v53$w" >/dev/null 2>&1; rc=$?
  check "$rc|$(cat "$(memof "$T/l53$w" "$O")/n.md" 2>/dev/null)|$([ -e "$N/$a" ]; echo $?)" "1|n|1" "an old home linked by $( [ $w = reg ] && echo 'a registered repo of another name' || echo 'an unregistered checkout outside the projects folder'): refused, its notes stay"
done
# a restore is whole or not at all
repo k21/s54; goneat s54 a b c; kreg s54; dangle "$T/l54" "$P/k21/s54" "$T/vs54/memory/s54"
o=$(git -C "$T/vs54" rev-parse HEAD^:memory/s54/b.md); f="$T/vs54/.git/objects/$(echo "$o" | cut -c1-2)/$(echo "$o" | cut -c3-)"; mv "$f" "$T/obj54"
$KH adopt --all --quiet --config-dir "$T/l54" --vault "$T/vs54" >/dev/null 2>&1; rc=$?
check "$rc|$([ -e "$N/s54" ]; echo $?)|$(ls -A "$N" | grep -c partial)|$(readlink "$(memof "$T/l54" "$P/k21/s54")")" "1|1|0|$T/vs54/memory/s54" "a note git cannot read back: refused, nothing half written, the link left for the next run"
mkdir -p "$N/.s54.knowledge-home-partial"; echo half > "$N/.s54.knowledge-home-partial/a.md"; mv "$T/obj54" "$f"   # what a killed run leaves
$KH adopt --all --quiet --config-dir "$T/l54" --vault "$T/vs54" >/dev/null 2>&1; rc=$?
check "$rc|$(cat "$N/s54/a.md" "$N/s54/b.md" "$N/s54/c.md" | tr '\n' ' ')|$(ls -A "$N" | grep -c partial)" "0|a b c |0" "  readable again, beside a killed run's part: all of it back"
# restored before any login dir is acted on: a plain folder merges into it, whichever comes first
repo k21/s55; goneat s55 old; kreg s55; plain "$T/l55a" "$P/k21/s55" new.md new; dangle "$T/l55b" "$P/k21/s55" "$T/vs55/memory/s55"
$KH adopt --all --quiet --config-dir "$T/l55a" --config-dir "$T/l55b" --vault "$T/vs55" >/dev/null 2>&1; rc=$?
check "$rc|$(ls "$N/s55" | tr '\n' ' ')" "0|new.md old.md " "a plain folder in the first login dir: the old notes are back beside its own"
repo k21/s56; goneat s56 old; kreg s56; mkdir -p "$N/s56"; echo h > "$N/s56/here.md"; dangle "$T/l56" "$P/k21/s56" "$T/vs56/memory/s56"
out=$($KH adopt --all --show-confidential --config-dir "$T/l56" --vault "$T/vs56" 2>&1); rc=$?
check "$rc|$(ls "$N/s56")|$(echo "$out" | grep -c 'already holds files: its notes stay in the vault')" "0|here.md|1" "a home that holds files already: left as it is, the commit of the old notes named"
repo k21/s57; mkdir -p "$T/vs57"; git init -q -b main "$T/vs57"; mkdir -p "$T/vs57/memory/s57"; echo x > "$T/vs57/memory/s57/x.md"; git -C "$T/vs57" add -A; git -C "$T/vs57" commit -qm one; rm "$T/vs57/memory/s57/x.md"
kreg s57; for l in a b; do dangle "$T/l57$l" "$P/k21/s57" "$T/vs57/memory/s57"; done
$KH adopt --all --quiet --config-dir "$T/l57a" --config-dir "$T/l57b" --vault "$T/vs57" >/dev/null 2>&1; rc=$?
check "$rc|$(ls "$N/s57")" "0|" "an old home emptied on purpose, two login dirs: nothing deleted comes back"
if [ -n "$OLDREG" ]; then CLAUDE_REPOS_JSON="$OLDREG"; else unset CLAUDE_REPOS_JSON; fi

echo "memory-links-cases (2026-12-22) — the four S3 the landing's cap left"
OLDREG="${CLAUDE_REPOS_JSON-}"
# a held-back repo whose old notes are gone and not in the vault's history: counted, unnamed, where a start shows it
repo k21/s60; mkdir -p "$T/vs60/memory"; kreg s60; dangle "$T/l60" "$P/k21/s60" "$T/vs60/memory/s60"
out=$($KH adopt --all --quiet --config-dir "$T/l60" --vault "$T/vs60" 2>&1)
check "$(echo "$out" | grep -c "1 whose old notes are gone here and not in the vault's git history")|$(echo "$out" | grep -c s60)" "1|0" \
  "a confidential repo's old notes gone, not in the vault's history: counted in the line a start shows, unnamed"
# a confidential scope whose "repos" is null: no entries, as the core reads it
echo '{"repos": {"tools": {}}, "scopes": {"z61": {"repos": null, "confidential": true}}}' > "$T/r61.json"
out=$(CLAUDE_REPOS_JSON="$T/r61.json" $KH where "$P/tools" 2>&1); rc=$?
check "$rc|$(echo "$out" | cut -f2)" "0|vault" "a confidential scope whose repos is null: no members, never a registry that does not read"
# a merge's moved note names an entry renamed beside it by its planned name: that entry's move fails, the next run makes it
mkdir -p "$T/m62/src" "$T/m62/dest"; printf 'see [b](b.md)\n' > "$T/m62/src/a.md"; echo new > "$T/m62/src/b.md"; echo home > "$T/m62/dest/b.md"
cat > "$T/m62.py" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
sys.dont_write_bytecode = True
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader("kh", ld)); ld.exec_module(kh)
T = Path(sys.argv[2]); real = kh.move
def failing(a, b):   # b.md's move fails once a.md is in
    if a.name == "b.md":
        raise OSError(28, "No space left on device", str(b))
    real(a, b)
kh.move = failing
try:
    kh.merge_into(T / "src", T / "dest", "t", False)
except OSError:
    print(f"{(T / 'src/b.md').exists()}|{(T / 'dest/a.md').exists()}")   # b.md left behind, a.md in the home
kh.move = real
kh.merge_into(T / "src", T / "dest", "t", False)   # the next run
PY
out=$(python3 -B "$T/m62.py" "$S/modules/atlas/bin/knowledge-home" "$T/m62" 2>&1)
l62=$(sed -n 's/.*](\(.*\))$/\1/p' "$T/m62/dest/a.md")
check "$out|$(cat "$T/m62/dest/$l62" 2>/dev/null)|$(cat "$T/m62/dest/b.md")" "True|True|new|home" "a moved note's link when the entry renamed beside it fails to move: healed by the next run, never the home's own note"
# adopt --all --dry-run says what restore_gone would put back
repo k21/s63; goneat s63 a b; kreg s63; dangle "$T/l63" "$P/k21/s63" "$T/vs63/memory/s63"; at63=$(git -C "$T/vs63" rev-parse --short HEAD^)
out=$($KH adopt --all --dry-run --show-confidential --config-dir "$T/l63" --vault "$T/vs63" 2>&1)
check "$(echo "$out" | grep -c "would restore .*s63 is gone here: 2 files into .* from $at63 in the vault's git history")|$([ -e "$N/s63" ]; echo $?)" "1|1" \
  "adopt --all --dry-run: the files a restore would put back and their commit named, nothing written"
repo k21/s64; mkdir -p "$T/vs64/memory"; kreg s64; dangle "$T/l64" "$P/k21/s64" "$T/vs64/memory/s64"
out=$($KH adopt --all --dry-run --show-confidential --config-dir "$T/l64" --vault "$T/vs64" 2>&1)
check "$(echo "$out" | grep -c "would restore .*s64 is gone here: the vault's git history holds none of it")" "1" "  and where the history holds none, that"
# build review round 1: a dry run's failed git read writes nothing; a rename chain is re-pointed once; a restore fills the home
mkdir -p "$T/m65/v/memory" "$T/m65/node/.s65.knowledge-home-partial"; echo half > "$T/m65/node/.s65.knowledge-home-partial/a.md"
mkdir -p "$T/m66/src" "$T/m66/dest"; echo a-src > "$T/m66/src/A.md"; echo af-src > "$T/m66/src/A.from-t.md"; printf 'see [x](A.md)\n' > "$T/m66/src/note.md"
echo '- [n](note.md)' > "$T/m66/src/MEMORY.md"; echo a-dest > "$T/m66/dest/A.md"; echo a-src > "$T/m66/dest/A.from-t.md"; echo '- [h](A.md)' > "$T/m66/dest/MEMORY.md"
cat > "$T/m65.py" <<'PY'
import errno, importlib.machinery, importlib.util, sys
from pathlib import Path
sys.dont_write_bytecode = True
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader("kh", ld)); ld.exec_module(kh)
T = Path(sys.argv[2])
def slow(old):
    raise OSError(errno.ETIMEDOUT, "git rev-list ran past 15 s")
kh.gone_files = slow
r = kh.restore_gone(T / "m65/v/memory/s65", T / "m65/node/s65", (), True)
print(f"{r}|{(T / 'm65/node/.s65.knowledge-home-partial/a.md').exists()}")
def full(have, text):   # the index merge fails once every note is in
    raise OSError(errno.ENOSPC, "No space left on device")
kh.index_add = full
try:
    kh.merge_into(T / "m66/src", T / "m66/dest", "t", False)
except OSError:
    pass
PY
out=$(python3 -B "$T/m65.py" "$S/modules/atlas/bin/knowledge-home" "$T" 2>&1)
check "$(echo "$out" | tail -1)|$(echo "$out" | grep -c 'would restore .*the real run would link nothing')" "False|True|1" "a dry run whose git read fails: says so, a real run's partial folder left in place"
l66=$(sed -n 's/.*](\(.*\))$/\1/p' "$T/m66/dest/note.md")
check "$l66|$(cat "$T/m66/dest/$l66" 2>/dev/null)" "A.from-t.md|a-src" "a rename chain and an index merge that fails after: the note re-pointed once, to its own note"
repo k21/s67; goneat s67 old; kreg s67; plain "$T/l67b" "$P/k21/s67" new.md new; dangle "$T/l67a" "$P/k21/s67" "$T/vs67/memory/s67"
out=$($KH adopt --all --dry-run --show-confidential --config-dir "$T/l67a" --config-dir "$T/l67b" --vault "$T/vs67" 2>&1)
check "$(echo "$out" | grep -c "would restore .*s67")|$(echo "$out" | grep -c "would move")" "1|0" "  a dry restore fills the home: a plain folder after it is no move into an empty one"
if [ -n "$OLDREG" ]; then CLAUDE_REPOS_JSON="$OLDREG"; else unset CLAUDE_REPOS_JSON; fi

echo
[ "$fails" = 0 ] && echo "knowledge-home: all ok" || echo "knowledge-home: $fails FAILED"
[ "$fails" = 0 ]
