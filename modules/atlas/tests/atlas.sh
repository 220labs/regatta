#!/usr/bin/env bash
# atlas's own cases: where the vault and the layer are (lib/atlaslib.py), the bulletin and the
# vault commit on them, knowledge-commit's names, and the two optional edges out of this module —
# keel for the bulletin's Open line and docs-index's sets (G19), wharf's `pr` and `carried.py` for
# knowledge-commit --in (G20) — each with the peer present and absent.
# A scratch copy of the core and this module stands in for the checkout, so a sibling module
# put beside them never decides a case; HOME and the config dir are scratch too. No network:
# "origin" is a bare repo in the scratch folder.
#   bash modules/atlas/tests/atlas.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
M="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$M/../.." && pwd)"
T=$(cd "$(mktemp -d)" && pwd -P); trap 'rm -rf "$T"' EXIT   # physical: the core reports resolved paths
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(MEMO[A-Za-z0-9_]*\)=.*/\1/p; s/^\(ATLAS[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset XDG_DATA_HOME KNOWLEDGE_NO_PUSH KNOWLEDGE_CI_WAIT WEEKLY_LOG_DIR SHEEP_DAEMON_DEAD_WARNS AUTOFINISH_CALLER_UNATTENDED
RHOME=$HOME   # PyYAML may be a user-site install, found only under the real home folder
export HOME="$T/u" REGATTA_CONFIG="$T/cfg"; mkdir -p "$HOME" "$(cfg_own)"
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
export GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=maintenance.auto GIT_CONFIG_VALUE_0=false GIT_CONFIG_KEY_1=gc.auto GIT_CONFIG_VALUE_1=0
fails=0

# The scratch checkout: the marketplace file, the core and this module, nothing else.
S="$T/root"; mkdir -p "$S/.claude-plugin" "$S/modules"
cp "$ROOT/.claude-plugin/marketplace.json" "$S/.claude-plugin/"
cp -R "$ROOT/modules/regatta" "$ROOT/modules/atlas" "$S/modules/"
A="$S/modules/atlas"
lib() { python3 -c "import sys; sys.path.insert(0, '$A/lib'); import atlaslib; $1"; }

echo "where the vault, the layer and the overlay are (lib/atlaslib.py)"
check "$(lib 'print(atlaslib.repo("vault"))')" "$T/u/.local/share/atlas" "no overlay, no key: the vault is a plain folder in the XDG data dir"
check "$(lib 'print(atlaslib.repo("layer"))')" "None" "  the layer has no default"
check "$(lib 'print(atlaslib.repo("overlay"))')" "None" "  the overlay has no default"
lib 'print(atlaslib.missing("overlay"))' | grep -q "regatta/overlay holds no path"; check $? 0 "  and the overlay refusal names the marker"
check "$(lib 'print(atlaslib.missing("overlay").rsplit(", or ", 1)[-1])')" "REGATTA_OVERLAY for this shell)" "  and names REGATTA_OVERLAY"
check "$(REGATTA_OVERLAY="$T/ov" lib 'print(atlaslib.repo("overlay"))')" "$T/ov" "REGATTA_OVERLAY overrides the overlay path"
check "$(ATLAS_OVERLAY="$T/aov" REGATTA_OVERLAY="$T/ov" lib 'print(atlaslib.repo("overlay"))')" "$T/aov" "ATLAS_OVERLAY takes precedence over REGATTA_OVERLAY"
check "$(ATLAS_VAULT="$T/v" lib 'print(atlaslib.repo("vault"))')" "$T/v" "ATLAS_VAULT overrides the path"
mkdir -p "$(cfg_own regatta)"; echo "$T/overlay-checkout" > "$(cfg_own regatta/overlay)"
check "$(lib 'print(atlaslib.key("overlay"))')" "('overlay-checkout', PosixPath('$T/overlay-checkout'))" "the overlay marker gives (folder name, path)"
check "$(lib 'print(atlaslib.repo("overlay"))')" "$T/overlay-checkout" "  and repo('overlay') returns its path"
printf '%s/ov\n' '~' > "$(cfg_own regatta/overlay)"
check "$(lib 'print(atlaslib.key("overlay"))')" "('ov', PosixPath('$T/u/ov'))" "  a leading ~ in the marker is the home folder"
printf 'relative/overlay\n' > "$(cfg_own regatta/overlay)"
check "$(lib 'print(atlaslib.key("overlay"), atlaslib.repo("overlay"), atlaslib.overlay())')" "None None True" "  a relative marker path is no overlay key while the marker still counts as installed"
printf '/\n' > "$(cfg_own regatta/overlay)"
check "$(lib 'print(atlaslib.key("overlay"))')" "None" "  root / has no repo name"
echo "$T/overlay-checkout" > "$(cfg_own regatta/overlay)"
check "$(lib 'print(atlaslib.repo("vault"))')" "None" "the overlay installed (its regatta/overlay marker) and no key: None, never a guess"
lib 'print(atlaslib.missing("vault"))' | grep -q "atlas/vault holds no name and path"; check $? 0 "  and the line says which key"
# With the overlay installed the core loads only with its private values (B2b): neutral ones.
mkdir -p "$(cfg_own atlas)" "$(cfg_own regatta)"
for k in owner guarded orca-deny; do echo x > "$(cfg_own "regatta/$k")"; done
echo "$T/logs" > "$(cfg_own regatta/log-dir)"; echo "$T/u/projects" > "$(cfg_own regatta/projects)"
printf 'myvault\n%s\n' "$T/vault" > "$(cfg_own atlas/vault)"
printf 'mylayer\n~/layer\n' > "$(cfg_own atlas/layer)"
check "$(lib 'print(atlaslib.key("vault"))')" "('myvault', PosixPath('$T/vault'))" "a key: the name, then the path"
check "$(lib 'print(atlaslib.repo("layer"))')" "$T/u/layer" "  a leading ~ is the home folder"
printf 'x\nrelative/path\n' > "$T/rel"; cp "$T/rel" "$(cfg_own atlas/layer)"
check "$(lib 'print(atlaslib.repo("layer"))')" "None" "  a relative path is no key"
printf 'mylayer\n%s\nMY_LAYER_DIR\n' "$T/layer" > "$(cfg_own atlas/layer)"
check "$(MY_LAYER_DIR="$T/elsewhere" lib 'print(atlaslib.repo("layer"))')" "$T/elsewhere" "a key's third line names the installer's own override variable"
check "$(lib 'print(atlaslib.missing("layer").rsplit(", or ", 1)[-1])')" "MY_LAYER_DIR for this shell)" "  and the refusal names it"
check "$(lib 'print(atlaslib.core().regatta_root())')" "$S" "core(): the core of the checkout this module is in"

echo "the bulletin on the configured vault"
BU="python3 $A/hooks/bulletin.py"
export MEMO_ROOT="$T/no-projects" MEMO_STATE_DIR="$T/memo-state"; mkdir -p "$MEMO_ROOT"
$BU --post "why" "a learning" >/dev/null; check $? 0 "--post into the vault"
check "$(grep -c '· why: why · a learning$' "$T/vault/bulletin.md")" 1 "  one line in <vault>/bulletin.md"
out=$(echo '{"session_id":"s1"}' | $BU 2>"$T/s1.err"); check $? 0 "the hook: exit 0"
echo "$out" | grep -q "a learning$"; check $? 0 "  shows the entry once"
check "$(echo '{"session_id":"s1"}' | $BU | grep -c 'a learning')" 0 "  and not twice"
mv "$(cfg_own atlas/vault)" "$T/vault-key"
out=$(echo '{"session_id":"s2"}' | $BU 2>"$T/s2.err"); check $? 0 "no vault configured (overlay): the hook still exits 0"
check "$(grep -c 'atlas/vault' "$T/s2.err")" 1 "  one line on stderr naming the key"
$BU --post "why" "lost" >/dev/null 2>"$T/p.err"; check $? 1 "  a post is refused, never written to a guessed folder"
grep -q "atlas/vault" "$T/p.err"; check $? 0 "  and says which key"
mv "$T/vault-key" "$(cfg_own atlas/vault)"

echo "the dream awaiting /embark: both item shapes counted, the embark memo's line named"
mkdir -p "$T/vault/dreams"; DD="$T/vault/dreams/2026-10-18.md"
printf '# Dream\n\n## P\n\n- **D1 — P1. a change**\n- **D2 — P2. another**\n\nP3. the old shape\n\n## Q\n\n- **D4 — Q1. a question**\n\n## Feedback from the owner\n' > "$DD"
export WEEKLY_LOG_DIR="$T/wlogs"; mkdir -p "$WEEKLY_LOG_DIR"
check "$(echo '{"session_id":"e1"}' | $BU | grep '^📋' | sed 's/, [0-9]* days old\.$//')" \
  "📋 Dream 2026-10-18 awaits /embark — 3 proposals, 1 questions" "keel's D-shaped items and the old P-lines both count"
echo memo > "$T/embark-memo.md"
printf '{"dream": "2026-10-18", "items": 13, "doc": "%s", "line": "[course](u) — [embark-2026-10-25.md](p)"}\n' "$T/embark-memo.md" > "$WEEKLY_LOG_DIR/embark-latest.json"
check "$(echo '{"session_id":"e2"}' | $BU | grep '^📋')" \
  "📋 Dream 2026-10-18 awaits /embark — its memo, first on helm's board (13 items): [course](u) — [embark-2026-10-25.md](p)" "  with the step's memo for this dream: its keel line instead"
rm "$T/embark-memo.md"
check "$(echo '{"session_id":"e3"}' | $BU | grep -c 'its memo')" 0 "  a memo file that is gone: the counts again"
rm -rf "$T/vault/dreams" "$WEEKLY_LOG_DIR"; unset WEEKLY_LOG_DIR

echo "the bulletin's Stood line: every item a doc's stands took, the open ones as the last left them (no-skipper-stands)"
mkdir -p "$T/stoodst"
python3 - "$T/stoodst/stood.jsonl" <<'PY'
import json, sys, time
t = time.time()
row = lambda ago, doc, stood, left: json.dumps(dict(ts=t - ago, repo="r", primary="/r", branch="claude/x", doc=doc, stood=stood, open=left))
open(sys.argv[1], "w").write("\n".join([row(300, "docs/d.md", ["D1"], ["D2", "D3"]), row(200, "docs/e.md", ["D1"], []),
                                        row(150, "docs/d.md", ["D4"], ["D2", "D3"]),
                                        row(100, "docs/d.md", ["D3"], ["D2", "D4"])]) + "\n")
PY
STOODL=$(MEMO_STATE_DIR="$T/stoodst" python3 -c "import sys; sys.path.insert(0, '$A/hooks'); import bulletin; print('|'.join(l.split(' — ', 1)[1] for l in bulletin.stood_lines()))")
check "$STOODL" "D1, D3 stood by default; open: D2, D4. An answer in the box reverts one.|D1 stood by default. An answer in the box reverts one." \
  "  a doc's stands are one line, naming what each took but the one reopened since"

echo "G19: the bulletin's Open line through the core's lookup"
OD="$T/od"; mkdir -p "$OD/r/docs"; printf '# Design\n\nStatus: open\n' > "$OD/r/docs/design.md"
out=$(echo '{"session_id":"g1"}' | MEMO_ROOT="$OD" $BU 2>"$T/g1.err"); rc=$?
check "$rc|$(echo "$out" | grep -c '^📂')|$(wc -c < "$T/g1.err" | tr -d ' ')" "0|0|0" "keel absent: exit 0, no Open line, nothing on stderr"
mkdir -p "$S/modules/keel/bin"
printf 'def open_memos(root):\n    return [{"kind": "open"}]\ndef open_counts(rows):\n    return {"post-mortem": 0, "decisions": 0, "open": len(rows)}\n' > "$S/modules/keel/bin/keel"
check "$(echo '{"session_id":"g2"}' | MEMO_ROOT="$OD" $BU | grep '^📂')" "📂 Open: 1 open doc — /keel open" "keel present beside atlas: found by common.tool, its count shown"
printf 'def open_memos(root):\n    return []\ndef open_counts(rows):\n    return {"post-mortem": 0, "decisions": 0, "open": 0, "approved": 2}\n' > "$S/modules/keel/bin/keel"
check "$(echo '{"session_id":"g2b"}' | MEMO_ROOT="$OD" $BU | grep '^📂')" "📂 Open: 2 approved plans — /keel open" "approved plans are counted, and nothing for a keel without the kind (above)"
printf 'def open_memos(root):\n    raise RuntimeError("boom")\n' > "$S/modules/keel/bin/keel"
out=$(echo '{"session_id":"g3"}' | MEMO_ROOT="$OD" $BU 2>"$T/g3.err"); rc=$?
check "$rc|$(echo "$out" | grep -c '^📂')|$(wc -c < "$T/g3.err" | tr -d ' ')" "0|0|0" "keel raising: exit 0, no Open line, nothing on stderr"
rm -rf "$S/modules/keel"

echo "G19: docs-index without keel"
DS="$T/setrepo"; git init -q -b main "$DS"; mkdir -p "$DS/docs"
printf '# docs\n\nmode: dry\n\n| Topic | Chart | Records | Code |\n| --- | --- | --- | --- |\n| c | — | [c-2026-10-14.md](c-2026-10-14.md) | x |\n' > "$DS/docs/README.md"
printf '# C\n\n[part](c-part-2026-10-14.md)\n' > "$DS/docs/c-2026-10-14.md"; printf '# Part\n' > "$DS/docs/c-part-2026-10-14.md"
git -C "$DS" add -A; git -C "$DS" commit -qm init
out=$(python3 "$A/bin/docs-index" check --repo "$DS" 2>&1); rc=$?
check "$rc" 0 "no keel: check runs, exit 0"
echo "$out" | grep -q "c-part-2026-10-14.md"; check $? 0 "  a component is a record of its own, as before sets (a note names it)"
(cd "$DS" && python3 "$A/bin/docs-index" mode) | grep -qx dry; check $? 0 "no --repo: the checkout of the current directory"

echo "knowledge-commit: the three names"
KC="$A/bin/knowledge-commit"
L="$T/layer"; mkdir -p "$L/.claude" "$L/docs" "$L/hooks"; RAN="$T/ran"
for s in hooks/test_hooks.sh bootstrap.sh; do
  printf '#!/usr/bin/env bash\necho %s >> %s\n' "$s" "$RAN" > "$L/$s"; chmod +x "$L/$s"
done
printf '.claude/worktrees/\n' > "$L/.gitignore"; echo a > "$L/docs/a.md"
printf '{"checkpoint": true, "main": "main", "merge": "auto", "records": ["docs/"]}\n' > "$L/.claude/workflow.json"
git -C "$L" init -q -b main && git -C "$L" add -A && git -C "$L" commit -qm base
"$KC" elsewhere -m x >/dev/null 2>"$T/u.err"; check $? 2 "a name that is none of the three repos: refused"
grep -q "usage: knowledge-commit <mylayer|myvault|overlay-checkout>" "$T/u.err"; check $? 0 "  the usage names the configured three"
"$KC" ../mylayer -m x >/dev/null 2>&1; check $? 2 "  a path trick: refused"
wt=$("$KC" mylayer --open probe 2>/dev/null); check "$wt" "$L/.claude/worktrees/probe" "--open by the configured name: the layer's worktree"
check "$("$KC" layer --open probe 2>/dev/null)" "$wt" "  the role word reaches the same repo"
HWN=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())' "$ROOT/modules/regatta/hooks")
printf '{"scopes": {"%s": {"confidential": true, "repos": []}}}\n' "$HWN" > "$T/hw-reg.json"
wth=$(CLAUDE_REPOS_JSON="$T/hw-reg.json" "$KC" mylayer --open hostword 2>/dev/null)
check "$(git -C "$wth" branch --show-current | sed 's/-x[0-9a-f]\{8\}\/.*//')" "claude/node" "--open on a host a confidential scope is named as: a stand-in in the branch (scope-host-names)"
HWA="t@$HWN.test"; echo h > "$wth/docs/hostword.md"
CLAUDE_REPOS_JSON="$T/hw-reg.json" GIT_AUTHOR_EMAIL="$HWA" GIT_COMMITTER_EMAIL="$HWA" "$KC" mylayer --in "$wth" -m "Docs: hostword" >/dev/null 2>&1
check "$(git -C "$L" log --all -1 --format='%an %cn' -- docs/hostword.md)" "node node" "  its commit's author and committer stand in too, where git's address names the host"
printf '{"scopes":' > "$T/hw-reg.json"; CLAUDE_REPOS_JSON="$T/hw-reg.json" "$KC" mylayer --open hosttorn >/dev/null 2>"$T/hw.err"; r=$?
grep -q "or the scope registry does not read" "$T/hw.err"; check $? 0 "  a torn registry: --open says so, no traceback"
check "$r $([ -e "$L/.claude/worktrees/hosttorn" ] && echo made || echo none)" "1 none" "  a torn registry: refused, no worktree made"
# rebase_own alone, on a repo whose upstream moved: a rebase writes a new committer
git init -q -b main "$T/hwr"; git -C "$T/hwr" commit -q --allow-empty -m base; git -C "$T/hwr" checkout -q -b up
echo u > "$T/hwr/u"; git -C "$T/hwr" add u; git -C "$T/hwr" commit -qm up; git -C "$T/hwr" checkout -q main
echo m > "$T/hwr/m"; git -C "$T/hwr" add m; git -C "$T/hwr" commit -qm mine
{ echo 'set -euo pipefail'; echo "here=\"$ROOT/modules/atlas\""
  sed -n -e '/^atlas() {/,/"\$@"; }$/p' -e '/^commit_id() {/,/^}/p' -e '/^commit_in() {/,/^}/p' -e '/^busy() {/,/^}/p' -e '/^rebase_own() {/,/^}/p' "$KC"
  echo 'rebase_own "$1" up || { echo "$rebase_why"; exit 1; }'; } > "$T/hwr.sh"
check "$(CLAUDE_REPOS_JSON="$T/hw-reg.json" bash "$T/hwr.sh" "$T/hwr" 2>/dev/null)" "whose name its commits may carry cannot be told (above), so nothing was rebased" "  and no rebase, in its own words"
CLAUDE_REPOS_JSON="$T/hw-reg.json" bash "$T/hwr.sh" "$T/hwr" 2>&1 >/dev/null | grep -q "nothing committed in $T/hwr — the scope registry cannot be read"
check $? 0 "    under the core's own reason"
printf '{"scopes": {"%s": {"confidential": true, "repos": []}}}\n' "$HWN" > "$T/hw-reg.json"
CLAUDE_REPOS_JSON="$T/hw-reg.json" GIT_COMMITTER_EMAIL="$HWA" bash "$T/hwr.sh" "$T/hwr" >/dev/null 2>"$T/hwr.err"; check $? 0 "a rebase onto a main that moved, on that host"
check "$(git -C "$T/hwr" log -2 --format='%s %cn %ce' | head -1)" "mine node node@node" "  its committer stands in"
# a core from before the rule (modules install apart): git's own identity, and the registry blamed for nothing
mkdir -p "$T/hwo/modules"; cp -R "$ROOT/modules/atlas" "$ROOT/modules/regatta" "$T/hwo/modules/"
printf '\nfor _n in ("commit_identity", "own_word", "HostWordError"):\n    del globals()[_n]\n' >> "$T/hwo/modules/regatta/hooks/common.py"
sed "s|^here=.*|here=\"$T/hwo/modules/atlas\"|" "$T/hwr.sh" > "$T/hwo.sh"
git -C "$T/hwr" checkout -q up; git -C "$T/hwr" commit -q --allow-empty -m up2; git -C "$T/hwr" checkout -q main
CLAUDE_REPOS_JSON="$T/hw-reg.json" GIT_COMMITTER_EMAIL="$HWA" bash "$T/hwo.sh" "$T/hwr" >/dev/null 2>"$T/hwo.err"; check "$? $(cat "$T/hwo.err")" "0 " "a rebase beside a core from before the rule"
check "$(git -C "$T/hwr" log -1 --format='%s %ce')" "mine $HWA" "  by git's own identity"
mv "$(cfg_own atlas/layer)" "$T/layer-key"
"$KC" mylayer -m x >/dev/null 2>"$T/m.err"; check $? 2 "no layer key (overlay): its old name is unknown"
grep -q "atlas/layer holds no name and path" "$T/m.err"; check $? 0 "  and the refusal names the missing key"
mv "$T/layer-key" "$(cfg_own atlas/layer)"

echo "G20: knowledge-commit --in without wharf, then with it"
git clone -q --bare "$L" "$T/origin.git"; git -C "$L" remote add origin "$T/origin.git"; git -C "$L" fetch -q origin
echo b > "$wt/docs/b.md"; : > "$RAN"
out=$("$KC" mylayer --in "$wt" -m "Docs: b" 2>&1); rc=$?
check "$rc" 0 "online, no wharf: it launches"
echo "$out" | grep -q "wharf is not installed (no pr) — launching on main locally"; check $? 0 "  and says why there is no pull request"
check "$(git -C "$L" show main:docs/b.md 2>/dev/null)" b "  the primary's main has it"
echo "$out" | grep -q "main is ahead of origin"; check $? 0 "  ahead of origin, said so"
check "$(tr '\n' ' ' < "$RAN")" "bootstrap.sh " "  after the layer's prose check"
git -C "$L" push -q origin main
mkdir -p "$S/modules/wharf/bin" "$S/modules/wharf/hooks"
printf '#!/usr/bin/env bash\necho "pr $*" >> %s\nexit 0\n' "$RAN" > "$S/modules/wharf/bin/pr"; chmod +x "$S/modules/wharf/bin/pr"
cat > "$S/modules/wharf/hooks/carried.py" <<PY
import subprocess, sys
open("$RAN", "a").write("carried " + " ".join(sys.argv[1:]) + "\\n")
PY
wt2=$("$KC" mylayer --open second 2>/dev/null); echo c > "$wt2/docs/c.md"; : > "$RAN"
out=$("$KC" mylayer --in "$wt2" -m "Docs: c" 2>&1); rc=$?
check "$rc" 0 "wharf present: --in launches through it"
grep -q "^pr ready" "$RAN" && grep -q "^pr merge" "$RAN"; check $? 0 "  pr ready, then pr merge, found by common.tool"
grep -q "^carried $L --pull" "$RAN"; check $? 0 "  then carried.py --pull on the primary"
git -C "$T/origin.git" rev-parse -q --verify "refs/heads/$(git -C "$wt2" symbolic-ref --short HEAD)" >/dev/null; check $? 0 "  the branch was pushed to origin"
echo "$out" | grep -q "wharf is not installed"; check $? 1 "  and no word of a local launch"
echo "G20: a rerun whose pull request merged already (logbook #1588): merged, never NOT merged"
cp "$S/modules/wharf/bin/pr" "$T/pr-kept"
printf '#!/usr/bin/env bash\necho "pr $*" >> %s\n[ "$1" = ready ] && { echo "pr: the branch holds nothing origin/main lacks — already merged as #9 (u9)" >&2; exit 3; }\nexit 0\n' \
  "$RAN" > "$S/modules/wharf/bin/pr"
wt3=$("$KC" mylayer --open merged-already 2>/dev/null); echo d > "$wt3/docs/d.md"; : > "$RAN"
out=$("$KC" mylayer --in "$wt3" -m "Docs: d" 2>&1); rc=$?
check "$rc" 0 "pr ready names the merged pull request (its exit 3): exit 0"
echo "$out" | grep -q "merged — claude/.*'s pull request merged already (pr ready names it above)"; check $? 0 "  said merged"
echo "$out" | grep -q "NOT merged"; check $? 1 "  never NOT merged with its PR open"
grep -q "^pr merge" "$RAN"; check $? 1 "  no pr merge asked"
grep -q "^carried $L --pull" "$RAN"; check $? 0 "  and the primary pulled, as after its own merge"
# A real rerun after automerge merged the PR (rewritten SHA on origin/main, remote branch deleted): rebase drops the
# commit, and knowledge-commit checks the empty range before pushing so it never recreates the deleted remote branch.
wt3b=$("$KC" mylayer --open merged-rerun 2>/dev/null)
b3b=$(git -C "$wt3b" symbolic-ref --short HEAD)
echo d2 > "$wt3b/docs/d2.md"; git -C "$wt3b" add -A && git -C "$wt3b" commit -qm "Docs: d2"
git clone -q "$T/origin.git" "$T/am-clone"
echo d2 > "$T/am-clone/docs/d2.md"
git -C "$T/am-clone" add -A && git -C "$T/am-clone" commit -qm "Docs: d2 (merged by automerge)"
git -C "$T/am-clone" push -q origin main
rm -rf "$T/am-clone"
: > "$RAN"
out=$("$KC" mylayer --in "$wt3b" -m "Docs: d2" 2>&1); rc=$?
check "$rc" 0 "rerun on a branch whose patch landed on origin/main: exit 0"
echo "$out" | grep -q "merged — claude/.*'s pull request merged already (pr ready names it above)"; check $? 0 "  said merged"
echo "$out" | grep -q "NOT merged"; check $? 1 "  never NOT merged"
git -C "$T/origin.git" rev-parse -q --verify "refs/heads/$b3b" >/dev/null; check $? 1 "  nothing pushed: deleted remote branch not recreated"
grep -q "^bootstrap.sh" "$RAN"; check $? 1 "  checks skipped for the empty range"
grep -q "^pr ready$" "$RAN"; check $? 0 "  asked pr ready (no body, no push) to confirm the merged PR"
grep -q "^pr merge" "$RAN"; check $? 1 "  no pr merge asked"
grep -q "^carried $L --pull" "$RAN"; check $? 0 "  and the primary pulled"
# Same empty-range rebase when GitHub confirms no merged PR (pr ready exits 1): pushes nothing, never says merged, exits 1
printf '#!/usr/bin/env bash\necho "pr $*" >> %s\n[ "$1" = ready ] && { echo "pr: nothing merged" >&2; exit 1; }\nexit 0\n' \
  "$RAN" > "$S/modules/wharf/bin/pr"
wt3c=$("$KC" mylayer --open merged-no-pr 2>/dev/null)
b3c=$(git -C "$wt3c" symbolic-ref --short HEAD)
echo d2 > "$wt3c/docs/d2.md"; git -C "$wt3c" add -A && git -C "$wt3c" commit -qm "Docs: d2 local"
: > "$RAN"
out=$("$KC" mylayer --in "$wt3c" -m "Docs: d2 local" 2>&1); rc=$?
check "$rc" 1 "rerun whose patch is on origin/main with no merge confirmed: exit 1"
echo "$out" | grep -q "NOT launched — after rebasing on origin/main, $b3c holds nothing origin/main lacks, and no merged pull request could be confirmed"; check $? 0 "  says so"
echo "$out" | grep -q "merged —"; check $? 1 "  does not claim a PR merged"
git -C "$T/origin.git" rev-parse -q --verify "refs/heads/$b3c" >/dev/null; check $? 1 "  still pushes nothing"
grep -q "^carried $L --pull" "$RAN"; check $? 1 "  and does not pull the primary"
# The same with the branch's own PR still open: it is named, and the run exits 1
printf '#!/usr/bin/env bash\necho "pr $*" >> %s\n[ "$1" = ready ] && exit 1\n[ "$1" = status ] && printf "#12 Docs: d2\\nhttps://example.test/pull/12\\n"\nexit 0\n' \
  "$RAN" > "$S/modules/wharf/bin/pr"
wt3d=$("$KC" mylayer --open merged-open-pr 2>/dev/null)
b3d=$(git -C "$wt3d" symbolic-ref --short HEAD)
git -C "$wt3d" reset -q --hard "$(git -C "$L" rev-parse main)"
echo d2 > "$wt3d/docs/d2.md"; git -C "$wt3d" add -A && git -C "$wt3d" commit -qm "Docs: d2 again"
: > "$RAN"
out=$("$KC" mylayer --in "$wt3d" -m "Docs: d2 again" 2>&1); rc=$?
check "$rc" 1 "rerun whose patch is on origin/main with its own PR open: exit 1"
echo "$out" | grep -q "its pull request is still open: #12 Docs: d2 https://example.test/pull/12"; check $? 0 "  names the open PR"
git -C "$T/origin.git" rev-parse -q --verify "refs/heads/$b3d" >/dev/null; check $? 1 "  pushes nothing"
grep -q "^carried $L --pull" "$RAN"; check $? 1 "  and does not pull the primary"
git -C "$L" pull -q --ff-only origin main
cp "$T/pr-kept" "$S/modules/wharf/bin/pr"

echo "G21: a checkpoint's commit never launches under its own line"
subj() { git -C "$T/origin.git" log -1 --format=%s "refs/heads/$(git -C "$1" symbolic-ref --short HEAD)" 2>/dev/null; }
m0=$(git -C "$T/origin.git" rev-parse main)
count() { git -C "$T/origin.git" rev-list --count "$m0..refs/heads/$(git -C "$1" symbolic-ref --short HEAD)" 2>/dev/null; }
wt4=$("$KC" mylayer --open wipped 2>/dev/null); echo e > "$wt4/docs/e.md"
git -C "$wt4" add -A && git -C "$wt4" commit -qm "wip: changes between turns (interrupted turn or edits outside Claude)"
echo f > "$wt4/docs/f.md"; git -C "$wt4" add -A && git -C "$wt4" commit -qm "wip(no-summary): add f"; : > "$RAN"
out=$("$KC" mylayer --in "$wt4" -m "Docs: e and f" 2>&1); rc=$?
check "$rc" 0 "only checkpoint commits, nothing new staged: it launches"
check "$(subj "$wt4")" "Docs: e and f" "  under the caller's message, not the hook's"
check "$(count "$wt4")" 1 "  as one commit"
check "$(git -C "$wt4" show HEAD:docs/f.md 2>/dev/null)/$(git -C "$wt4" show HEAD:docs/e.md 2>/dev/null)" "f/e" "  holding both checkpoints' files"
echo "$out" | grep -q "folded 2 checkpoint commit(s)"; check $? 0 "  and says it folded them"
wt5=$("$KC" mylayer --open mixed 2>/dev/null); echo g > "$wt5/docs/g.md"
git -C "$wt5" add -A && git -C "$wt5" commit -qm "Docs: g"
echo h > "$wt5/docs/h.md"; git -C "$wt5" add -A && git -C "$wt5" commit -qm "wip: left by session 1234abcd, committed at session start"
tip5=$(git -C "$wt5" rev-parse HEAD); echo i > "$wt5/docs/i.md"; : > "$RAN"
"$KC" mylayer --in "$wt5" -m "Docs: g and h" >/dev/null 2>"$T/g21.err"; rc=$?
check "$rc" 1 "a checkpoint commit beside the branch's own: refused"
grep -q "wip: left by session 1234abcd" "$T/g21.err"; check $? 0 "  naming the checkpoint"
check "$(git -C "$wt5" rev-parse HEAD)" "$tip5" "  the branch untouched, this run's own commit taken back"
check "$(git -C "$wt5" diff --cached --name-only)" "docs/i.md" "  its edit left staged"
git -C "$T/origin.git" rev-parse -q --verify "refs/heads/$(git -C "$wt5" symbolic-ref --short HEAD)" >/dev/null; check $? 1 "  and nothing pushed"
grep -q "^pr " "$RAN"; check $? 1 "  nor any pr verb run"
wt6=$("$KC" mylayer --open wipdirt 2>/dev/null); echo j > "$wt6/docs/j.md"
git -C "$wt6" add -A && git -C "$wt6" commit -qm "wip: changes between turns (interrupted turn or edits outside Claude)"
echo k > "$wt6/docs/k.md"
out=$("$KC" mylayer --in "$wt6" -m "Docs: j and k" 2>&1); rc=$?
check "$rc" 0 "a checkpoint, then fresh edits this run commits: it launches"
check "$(subj "$wt6")/$(count "$wt6")" "Docs: j and k/1" "  as one commit under the caller's message"
wt7=$("$KC" mylayer --open summed 2>/dev/null); echo l > "$wt7/docs/l.md"
git -C "$wt7" add -A && git -C "$wt7" commit -qm "Done. The rule is in the layer now." \
  -m "Co-Authored-By: Claude Opus 5.5 <agent>
claude-session: abcdef12"
echo "Docs: l" > "$T/g21.msg"
out=$(cd "$T" && "$KC" mylayer --in "$wt7" g21.msg 2>&1); rc=$?
check "$rc" 0 "a checkpoint titled from the reply (its trailer only), a relative message file: it launches"
check "$(subj "$wt7")" "Docs: l" "  under the caller's message"
git -C "$T/origin.git" log -1 --format=%B "refs/heads/$(git -C "$wt7" symbolic-ref --short HEAD)" | grep -q "^Co-Authored-By: Claude Opus 5.5"
check $? 0 "  keeping the checkpoint's Co-Authored-By"
wt8=$("$KC" mylayer --open netzero 2>/dev/null); echo m > "$wt8/docs/m.md"
git -C "$wt8" add -A && git -C "$wt8" commit -qm "wip: changes between turns"
git -C "$wt8" rm -q docs/m.md && git -C "$wt8" commit -qm "wip(no-summary): drop m"
out=$("$KC" mylayer --in "$wt8" -m "Docs: m" 2>&1); rc=$?
check "$rc" 0 "checkpoints that net to nothing"
echo "$out" | grep -q "net to nothing"; check $? 0 "  say there is nothing to launch"

echo "F6: knowledge-commit never ends a rebase it did not start, and a rebase of its own drops no commit"
# stale_rebase <dir> <tracked file>: commit a change to the file, rebase it onto a conflicting one,
# and put back the rebase-merge folder the abort removed: HEAD on its branch, a rebase still "open",
# the state the vault's main was in on 2026-10-25 (an earlier rebase's leftover folder).
stale_rebase() {
  local d=$1 f=$2 b g; b=$(git -C "$d" symbolic-ref --short HEAD)
  git -C "$d" branch -q "stale-onto-$$" HEAD
  echo here > "$d/$f"; git -C "$d" commit -qam here
  git -C "$d" checkout -q "stale-onto-$$"; echo there > "$d/$f"; git -C "$d" commit -qam there; git -C "$d" checkout -q "$b"
  git -C "$d" rebase -q "stale-onto-$$" >/dev/null 2>&1
  g=$(git -C "$d" rev-parse --path-format=absolute --git-path rebase-merge)
  [ -d "$g" ] || { echo "  FAIL stale_rebase: no rebase-merge in $d"; fails=$((fails+1)); return; }
  rm -rf "$T/saved-rm"; cp -R "$g" "$T/saved-rm"; git -C "$d" rebase --abort; cp -R "$T/saved-rm" "$g"
}
KV="$T/kv"; git init -q -b main "$KV"; echo 1 > "$KV/log.md"; git -C "$KV" add -A; git -C "$KV" commit -qm base
git clone -q --bare "$KV" "$T/kv-origin.git"; git -C "$KV" remote add origin "$T/kv-origin.git"; git -C "$KV" fetch -q origin
git -C "$KV" branch -q -u origin/main main
KO="$T/kv-other"; git clone -q "$T/kv-origin.git" "$KO"
stale_rebase "$KV" log.md; before=$(git -C "$KV" rev-parse HEAD)
echo o > "$KO/other.md"; git -C "$KO" add -A; git -C "$KO" commit -qm other; git -C "$KO" push -q origin main   # origin moved
echo r > "$KV/record.md"
ATLAS_VAULT="$KV" "$KC" myvault -m "record" >/dev/null 2>"$T/f6.err"; rc=$?
check "$rc" 1 "a rebase open before the call (HEAD on main, as the vault was on 2026-10-25): refused"
grep -q "a rebase is in progress in $KV, not started here; left as git has it" "$T/f6.err"; check $? 0 "  and says so, naming the repo"
check "$(git -C "$KV" rev-parse HEAD)|$(git -C "$KV" status --porcelain -- record.md)" "$before|?? record.md" "  nothing committed, main where it was, the record still on disk"
test -d "$(git -C "$KV" rev-parse --path-format=absolute --git-path rebase-merge)"; check $? 0 "  the open rebase left as it was"
git -C "$KV" rebase --quit
ATLAS_VAULT="$KV" "$KC" myvault -m "record" >"$T/f6.out" 2>&1; rc=$?
check "$rc|$(git -C "$KV" log -1 --format=%s)|$(git -C "$T/kv-origin.git" log -1 --format=%s main)" "0|record|record" "  settled by rebase --quit, as the refusal says: committed, rebased on origin, pushed"
git -C "$KO" pull -q --ff-only; echo theirs > "$KO/log.md"; git -C "$KO" commit -qam theirs; git -C "$KO" push -q origin main
echo ours > "$KV/log.md"
ATLAS_VAULT="$KV" "$KC" myvault -m "ours" log.md >/dev/null 2>"$T/f6c.err"; rc=$?
check "$rc" 0 "its own push-step rebase conflicts: committed, not pushed"
grep -q "main diverged from origin and the rebase conflicts" "$T/f6c.err"; check $? 0 "  and says so"
check "$(git -C "$KV" symbolic-ref --short HEAD)|$(git -C "$KV" log -1 --format=%s)|$(git -C "$KV" log -2 --format=%s | tail -1)" "main|ours|record" \
  "  its own rebase aborted: main still holds the new commit and the one before"
check "$(git -C "$KV" status --porcelain)|$(test -e "$(git -C "$KV" rev-parse --path-format=absolute --git-path rebase-merge)" && echo open)" "|" "  no rebase left open, nothing dirty"
wt3=$("$KC" mylayer --open third 2>/dev/null); stale_rebase "$wt3" docs/a.md; tip=$(git -C "$wt3" rev-parse HEAD)
echo d > "$wt3/docs/d.md"; : > "$RAN"
"$KC" mylayer --in "$wt3" -m "Docs: d" >/dev/null 2>"$T/f6w.err"; rc=$?
check "$rc" 1 "--in, a rebase open in the worktree (its own git dir): refused"
grep -q "nothing committed or launched — a rebase is in progress in $wt3" "$T/f6w.err"; check $? 0 "  and says so"
check "$(git -C "$wt3" rev-parse HEAD)|$(git -C "$wt3" status --porcelain -- docs/d.md)|$(wc -c < "$RAN" | tr -d ' ')" "$tip|?? docs/d.md|0" "  the branch where it was, the file still on disk, nothing run"
git -C "$wt3" rebase --quit
echo clash > "$L/docs/a.md"; git -C "$L" commit -qam clash; git -C "$L" push -q origin main   # main moves under the branch
"$KC" mylayer --in "$wt3" -m "Docs: d" >/dev/null 2>"$T/f6r.err"; rc=$?
check "$rc" 1 "--in, its own rebase onto origin/main conflicts: not launched"
check "$(git -C "$wt3" symbolic-ref --short HEAD 2>/dev/null | cut -c1-7)|$(git -C "$wt3" log -1 --format=%s)|$(git -C "$wt3" log -2 --format=%s | tail -1)" "claude/|Docs: d|here" \
  "  aborted as its own: the branch keeps the new commit and its earlier one"

pg=$(git -C "$L" rev-parse --path-format=absolute --git-path rebase-merge); mkdir -p "$pg"   # a leftover rebase on the primary
"$KC" mylayer --in "$wt3" -m "Docs: d" >/dev/null 2>"$T/f6p.err"; rc=$?
check "$rc" 1 "--in, a rebase open on the primary: refused before anything lands"
grep -q "nothing committed or launched — a rebase is in progress in $L" "$T/f6p.err"; check $? 0 "  and names the primary"
rmdir "$pg"; touch "$(git -C "$wt3" rev-parse --path-format=absolute --git-path MERGE_HEAD)"   # a merge open in the worktree
"$KC" mylayer --in "$wt3" -m "Docs: d" >/dev/null 2>"$T/f6m.err"; rc=$?
check "$rc" 1 "--in, a merge open in the worktree: refused"
grep -q "a merge is in progress in $wt3" "$T/f6m.err"; check $? 0 "  and says merge"
rm -f "$(git -C "$wt3" rev-parse --path-format=absolute --git-path MERGE_HEAD)"
# Unmerged paths with no operation open (vault_commit leaves an autostash's conflict so when git could
# not store the entry): refused, never added as resolved, committed and pushed with their markers.
KU="$T/ku"; git init -q -b main "$KU"; echo 1 > "$KU/bulletin.md"; git -C "$KU" add -A; git -C "$KU" commit -qm base
git clone -q --bare "$KU" "$T/ku-origin.git"; git -C "$KU" remote add origin "$T/ku-origin.git"; git -C "$KU" fetch -q origin
git -C "$KU" branch -q -u origin/main main; git -C "$KU" checkout -q -b side; echo s >> "$KU/bulletin.md"; git -C "$KU" commit -qam side
git -C "$KU" checkout -q main; echo m >> "$KU/bulletin.md"; git -C "$KU" commit -qam m; git -C "$KU" push -q origin main
git -C "$KU" merge -q side >/dev/null 2>&1; rm -f "$KU/.git/MERGE_HEAD" "$KU/.git/MERGE_MSG" "$KU/.git/MERGE_MODE"
before=$(git -C "$KU" rev-parse HEAD); echo r > "$KU/record.md"
ATLAS_VAULT="$KU" "$KC" myvault -m "dream" >/dev/null 2>"$T/ku.err"; rc=$?
check "$rc|$(git -C "$KU" rev-parse HEAD)|$(git -C "$T/ku-origin.git" rev-parse main)" "1|$before|$before" \
  "unmerged paths and no operation open: refused, nothing committed or pushed"
grep -q "unmerged paths in $KU, conflict markers in the tree: bulletin.md; left as they are" "$T/ku.err"; check $? 0 "  naming each path"
check "$(git -C "$KU" diff --name-only --diff-filter=U)" "bulletin.md" "  the path still unmerged, as it was"

echo "a rebase that died before its first pick: refused while fresh, quit once 2 h old, its checkout's files put back (one Mac's vault, 2026-11-14 → 11-28)"
# The state that vault was in: main one commit ahead of origin, a rebase-merge folder naming
# origin's tip as onto and main's commit as orig-head, nothing done, HEAD still on main; onto's
# version of m.md and its new.md written into the tree by the killed checkout. Origin then moved
# on: m.md changed again and new.md deleted — what a commit of the stale copies would undo. The
# checkout also removed memory/note.md, a record main's own commit added (onto lacks it), and wrote
# onto's a[b].md beside ab.md, which holds an uncommitted edit a glob pathspec would wipe.
KD="$T/kd"; git init -q -b main "$KD"; printf 'a\n' > "$KD/m.md"; echo 1 > "$KD/log.md"; echo x > "$KD/a[b].md"; echo ab > "$KD/ab.md"
git -C "$KD" add -A; git -C "$KD" commit -qm base
git clone -q --bare "$KD" "$T/kd-origin.git"; git -C "$KD" remote add origin "$T/kd-origin.git"; git -C "$KD" fetch -q origin
git -C "$KD" branch -q -u origin/main main
KO2="$T/kd-other"; git clone -q "$T/kd-origin.git" "$KO2"
printf 'a\nb\n' > "$KO2/m.md"; echo n > "$KO2/new.md"; echo y > "$KO2/a[b].md"; git -C "$KO2" add -A; git -C "$KO2" commit -qm onto; git -C "$KO2" push -q origin main
echo 2 > "$KD/log.md"; mkdir -p "$KD/memory"; echo note > "$KD/memory/note.md"; git -C "$KD" add -A; git -C "$KD" commit -qm local; git -C "$KD" fetch -q origin
dg=$(git -C "$KD" rev-parse --path-format=absolute --git-path rebase-merge); donto=$(git -C "$KD" rev-parse origin/main); dhead=$(git -C "$KD" rev-parse HEAD)
mkdir -p "$dg"; echo refs/heads/main > "$dg/head-name"; echo "$donto" > "$dg/onto"; echo "$dhead" > "$dg/orig-head"
echo "pick $dhead # local" > "$dg/git-rebase-todo"; : > "$dg/interactive"
git -C "$KD" show "$donto:m.md" > "$KD/m.md"; git -C "$KD" show "$donto:new.md" > "$KD/new.md"; git -C "$KD" show "$donto:a[b].md" > "$KD/a[b].md"
rm -f "$KD/memory/note.md"; echo edit >> "$KD/ab.md"
printf 'a\nb\nc\n' > "$KO2/m.md"; git -C "$KO2" rm -q new.md; git -C "$KO2" commit -qam later; git -C "$KO2" push -q origin main
echo r > "$KD/record.md"
ATLAS_VAULT="$KD" "$KC" myvault -m "record" >/dev/null 2>"$T/dr1.err"; rc=$?
check "$rc|$(git -C "$KD" rev-parse HEAD)|$(test -d "$dg" && echo open)" "1|$dhead|open" "fresh (under 2 h): refused, main and the folder where they were"
grep -q "a rebase is in progress in $KD" "$T/dr1.err"; check $? 0 "  and says so"
touch -t 202601010000 "$dg" "$dg"/* "$KD/new.md" "$KD/a[b].md"
echo w >> "$KD/m.md"
ATLAS_VAULT="$KD" "$KC" myvault -m "record" >/dev/null 2>"$T/dr3.err"; rc=$?
check "$rc|$(test -d "$dg" && echo open)" "1|open" "2 h old, but a kill-written file edited since: refused, the folder left"
grep -q '^  m.md$' "$T/dr3.err"; check $? 0 "  and names the file"
git -C "$KD" show "$donto:m.md" > "$KD/m.md"; touch -t 202601010000 "$dg" "$KD/m.md"
ATLAS_VAULT="$KD" "$KC" myvault -m "record" >"$T/dr2.out" 2>"$T/dr2.err"; rc=$?
check "$rc|$(test -d "$dg" && echo open)" "0|" "2 h old: quit, nothing refused"
grep -q "quit a rebase in $KD that died before its first pick" "$T/dr2.out"; check $? 0 "  and says so, on stdout (sparks reports the last line: the push verdict stays last)"
grep -q "put back 4 file(s)" "$T/dr2.out"; check $? 0 "  the four files the killed checkout wrote or removed put back"
git -C "$T/kd-origin.git" log --format=%s main > "$T/dr.log"
check "$(tr '\n' ' ' < "$T/dr.log")" "record local later onto base " "  committed, rebased on origin, pushed"
check "$(git -C "$T/kd-origin.git" show main:m.md | tr '\n' ' ')|$(git -C "$T/kd-origin.git" cat-file -e main:new.md 2>/dev/null && echo back)" "a b c |" \
  "  origin's later m.md kept, its deleted new.md not brought back"
check "$(git -C "$T/kd-origin.git" show main:memory/note.md 2>&1)|$(git -C "$T/kd-origin.git" show 'main:a[b].md')|$(git -C "$T/kd-origin.git" show main:ab.md | tr '\n' ' ')" "note|y|ab edit " \
  "  main's own record the checkout removed kept, origin's a[b].md kept, ab.md's edit kept"
check "$(git -C "$KD" status --porcelain)|$(git -C "$KD" rev-parse HEAD)" "|$(git -C "$T/kd-origin.git" rev-parse main)" "  nothing dirty, main level with origin"

# dead_rebase <dir> <onto's change, run in onto's clone>: the same dead state, on a fresh vault whose
# base holds a.md, b.md, x.sh and Notes.md; prints the rebase folder. Its age is set by the caller.
dead_rebase() {
  local v=$1 o="$1-other" g
  git init -q -b main "$v"; echo a > "$v/a.md"; echo b > "$v/b.md"; echo x > "$v/x.sh"; echo N > "$v/Notes.md"
  git -C "$v" add -A; git -C "$v" commit -qm base
  git clone -q --bare "$v" "$v-origin.git"; git -C "$v" remote add origin "$v-origin.git"; git -C "$v" fetch -q origin
  git -C "$v" branch -q -u origin/main main
  git clone -q "$v-origin.git" "$o"; ob=$(git -C "$o" rev-parse HEAD); (cd "$o" && eval "$2")
  [ "$(git -C "$o" rev-parse HEAD)" != "$ob" ] || { git -C "$o" add -A; git -C "$o" commit -qm onto; }   # a change that committed itself (plumbing) stands
  git -C "$o" push -q origin main
  echo l > "$v/l.md"; git -C "$v" add -A; git -C "$v" commit -qm local; git -C "$v" fetch -q origin
  g=$(git -C "$v" rev-parse --path-format=absolute --git-path rebase-merge); mkdir -p "$g"
  echo refs/heads/main > "$g/head-name"; git -C "$v" rev-parse origin/main > "$g/onto"; git -C "$v" rev-parse HEAD > "$g/orig-head"
  echo "pick $(git -C "$v" rev-parse HEAD) # local" > "$g/git-rebase-todo"; : > "$g/interactive"
  echo "$g"
}
echo "a dead rebase's heal judges each file by onto's blob, its mode, its name's fold and a diff it could read"
KE="$T/ke"; eg=$(dead_rebase "$KE" 'echo A > a.md; echo B > b.md')
git -C "$KE" show origin/main:a.md > "$KE/a.md"; printf 'b\na session line\n' > "$KE/b.md"   # b.md: neither blob, inside the minute
touch -t 202601010000 "$eg" "$eg"/* "$KE/a.md" "$KE/b.md"
ATLAS_VAULT="$KE" "$KC" myvault -m "record" >/dev/null 2>"$T/de1.err"; rc=$?
check "$rc|$(test -d "$eg" && echo open)|$(sed -n 2p "$KE/b.md")" "1|open|a session line" "a write inside the minute that is neither blob: refused, the folder and the edit left"
grep -q '^  b.md$' "$T/de1.err"; check $? 0 "  and names the file"
if [ "$(id -u)" != 0 ]; then
  git -C "$KE" show origin/main:b.md > "$KE/b.md"; chmod 000 "$KE/b.md"; touch -t 202601010000 "$KE/b.md"
  ATLAS_VAULT="$KE" "$KC" myvault -m "record" >/dev/null 2>"$T/de2.err"; rc=$?
  chmod 644 "$KE/b.md"
  check "$rc|$(test -d "$eg" && echo open)|$(cat "$KE/b.md")" "1|open|B" "an unreadable file: judged changed, never absent; refused, the file left"
else echo "  skip running as root: an unreadable file reads"; fi
: > "$KE/b.md"; touch -t 202601010000 "$KE/b.md"; echo r > "$KE/r.md"   # a write the kill cut short: empty, a prefix of onto's
ATLAS_VAULT="$KE" "$KC" myvault -m "record" >"$T/de3.out" 2>"$T/de3.err"; rc=$?
check "$rc|$(test -d "$eg" && echo open)" "0|" "onto's copy and a cut-short write of onto's: quit"
grep -q "put back 2 file(s)" "$T/de3.out"; check $? 0 "  both put back"
check "$(git -C "$KE-origin.git" show main:a.md)|$(git -C "$KE-origin.git" show main:b.md)|$(git -C "$KE-origin.git" log -1 --format=%s main)" "A|B|record" "  origin's copies kept, the record pushed"
# A dead rebase whose folder holds an autostash (vault_commit rebases with --autostash): git reset the
# entry's file before the kill, so it reads as HEAD's; the heal quits it, and `rebase --quit` stores the
# entry, which the line names as the only copy.
KA="$T/ka"; ag=$(dead_rebase "$KA" 'echo A > a.md')
echo l2 > "$KA/l.md"; au=$(git -C "$KA" stash create); git -C "$KA" checkout -q HEAD -- l.md; echo "$au" > "$ag/autostash"
git -C "$KA" show origin/main:a.md > "$KA/a.md"; touch -t 202601010000 "$ag" "$ag"/* "$KA/a.md"; echo r > "$KA/r.md"
CLAUDE_BULLETIN="$T/da-bulletin.md" ATLAS_VAULT="$KA" "$KC" myvault -m "record" >"$T/da.out" 2>"$T/da.err"; rc=$?
check "$rc|$(test -d "$ag" && echo open)|$(git -C "$KA" stash list | grep -c autostash)|$(git -C "$KA" stash show -p | grep -c '^+l2$')" "0||1|1" \
  "a dead rebase holding an autostash: quit, the entry in the stash"
grep -q "its autostash is in the stash as ${au:0:12} (git stash show -p" "$T/da.out"; check $? 0 "  and the line names it as the only copy"
check "$(grep -c "why: a vault record is parked in its stash · ka on [^ ]*: a rebase that died was quit; its autostash is in the stash as ${au:0:12}" "$T/da-bulletin.md")" 1 \
  "  on the bulletin too, as the last line an unattended caller keeps is the commit's"
# The vault's own bulletin.md is tracked: a line posted before the push would be the dirt that blocks the
# healed run's own rebase, so it is posted as the script ends (the landing review, 2026-12-12).
KP="$T/kp"; pg=$(dead_rebase "$KP" 'echo A > a.md')   # b.md, tracked since the base, stands in for bulletin.md
echo l2 > "$KP/l.md"; ap=$(git -C "$KP" stash create); git -C "$KP" checkout -q HEAD -- l.md; echo "$ap" > "$pg/autostash"
git -C "$KP" show origin/main:a.md > "$KP/a.md"; touch -t 202601010000 "$pg" "$pg"/* "$KP/a.md"; echo r > "$KP/r.md"
CLAUDE_BULLETIN="$KP/b.md" ATLAS_VAULT="$KP" "$KC" myvault -m "record" r.md >"$T/dp.out" 2>"$T/dp.err"; rc=$?
check "$rc|$(tail -1 "$T/dp.out")|$(git -C "$KP-origin.git" log -1 --format=%s main)" "0|kp: pushed main|record" \
  "a heal that posts to the vault's tracked bulletin, the caller naming its path: its record is still pushed"
check "$(grep -c "stash as ${ap:0:12}" "$KP/b.md")" 1 "  and the line is on the bulletin once the run ends"
# A folder holding the autostash alone (a kill before git wrote head-name): quit as well, the entry stored.
KO="$T/ko"; og=$(dead_rebase "$KO" 'echo A > a.md'); rm -f "$og"/*
echo l3 > "$KO/l.md"; ao=$(git -C "$KO" stash create); git -C "$KO" checkout -q HEAD -- l.md; echo "$ao" > "$og/autostash"
touch -t 202601010000 "$og" "$og/autostash"; echo r > "$KO/r.md"
CLAUDE_BULLETIN="$T/do-bulletin.md" ATLAS_VAULT="$KO" "$KC" myvault -m "record" >"$T/do.out" 2>"$T/do.err"; rc=$?
check "$rc|$(test -d "$og" && echo open)|$(git -C "$KO" stash show -p | grep -c '^+l3$')" "0||1" "a rebase folder holding its autostash alone: quit, the entry in the stash"
grep -q "died making its autostash.*its autostash is in the stash as ${ao:0:12}" "$T/do.out"; check $? 0 "  and the line says so, naming the entry"
KN="$T/kn"; ng=$(dead_rebase "$KN" 'echo A > a.md'); rm -f "$ng"/*
echo l4 > "$KN/l.md"; an=$(git -C "$KN" stash create); git -C "$KN" checkout -q HEAD -- l.md; echo "$an" > "$ng/autostash"
ATLAS_VAULT="$KN" "$KC" myvault -m "record" >/dev/null 2>&1; rc=$?
check "$rc|$(test -d "$ng" && echo open)" "1|open" "  one touched within DEAD_REBASE_AGE: refused, a live rebase may be writing it"
KM="$T/km"; mg=$(dead_rebase "$KM" 'chmod +x x.sh')
chmod +x "$KM/x.sh"; touch -t 202601010000 "$mg" "$mg"/* "$KM/x.sh"
ATLAS_VAULT="$KM" "$KC" myvault -m "record" >"$T/dm.out" 2>"$T/dm.err"; rc=$?
check "$rc|$(grep -c 'put back 1 file(s)' "$T/dm.out")" "0|1" "a mode the kill set, the content HEAD's: put back"
check "$(git -C "$KM-origin.git" show --format= --summary main | grep -c 'mode change')" "0" "  the record carries no mode change"
KF="$T/kf"; fg=$(dead_rebase "$KF" 'git mv Notes.md tmp.md && git mv tmp.md notes.md')
git -C "$KF" config core.ignorecase true; echo N > "$KF/notes.md"; touch -t 202601010000 "$fg" "$fg"/* "$KF/notes.md"
ATLAS_VAULT="$KF" "$KC" myvault -m "record" >/dev/null 2>"$T/df.err"; rc=$?
check "$rc|$(test -d "$fg" && echo open)|$(git -C "$KF" cat-file -e HEAD:Notes.md && echo kept)" "1|open|kept" \
  "a case-only rename on origin, core.ignorecase on: refused, HEAD's Notes.md kept"
grep -q '^  notes.md$' "$T/df.err"; check $? 0 "  and names the folded name"
KH="$T/kh"; hg=$(dead_rebase "$KH" 'git update-index --add --cacheinfo "100644,$(echo x | git hash-object -w --stdin),notes.md" && git commit -qm onto')
git -C "$KH" config core.ignorecase true; echo x > "$KH/notes.md"; touch -t 202601010000 "$hg" "$hg"/* "$KH/notes.md"
ATLAS_VAULT="$KH" "$KC" myvault -m "record" >/dev/null 2>"$T/dh.err"; rc=$?
check "$rc|$(test -d "$hg" && echo open)|$(git -C "$KH" cat-file -e HEAD:Notes.md && echo kept)" "1|open|kept" \
  "a case twin origin added beside an unchanged Notes.md, core.ignorecase on: refused, HEAD's Notes.md kept"
grep -q '^  notes.md$' "$T/dh.err"; check $? 0 "  and names the twin"
KJ="$T/kj"; jg=$(dead_rebase "$KJ" 'echo A > a.md')
git -C "$KJ" show origin/main:a.md > "$KJ/a.md"; touch -t 202601010000 "$jg" "$jg"/* "$KJ/a.md"
cp_head=$(git -C "$KJ" rev-parse --path-format=absolute --git-path CHERRY_PICK_HEAD); git -C "$KJ" rev-parse HEAD > "$cp_head"
ATLAS_VAULT="$KJ" "$KC" myvault -m "record" >/dev/null 2>/dev/null; rc=$?
check "$rc|$(test -d "$jg" && echo open)|$(cat "$KJ/a.md")" "1|open|A" "a cherry-pick open beside the dead rebase: refused, nothing put back"
rm -f "$cp_head"; git -C "$KJ" rm -q --cached b.md
ATLAS_VAULT="$KJ" "$KC" myvault -m "record" >/dev/null 2>/dev/null; rc=$?
check "$rc|$(test -d "$jg" && echo open)|$(cat "$KJ/a.md")|$(git -C "$KJ" status --porcelain --untracked-files=no -- b.md)" "1|open|A|D  b.md" \
  "an index that differs from HEAD (someone's staged change): refused, the change kept"
KG="$T/kg"; sg=$(dead_rebase "$KG" 'echo A > a.md')
git -C "$KG" show origin/main:a.md > "$KG/a.md"; touch -t 202601010000 "$sg" "$sg"/* "$KG/a.md"
gt=$(git -C "$KG" rev-parse 'origin/main^{tree}'); rm -f "$KG/.git/objects/${gt:0:2}/${gt:2}"
if git -C "$KG" diff --quiet HEAD origin/main 2>/dev/null; [ $? -gt 1 ]; then
  ATLAS_VAULT="$KG" "$KC" myvault -m "record" >/dev/null 2>"$T/dg.err"; rc=$?
  check "$rc|$(test -d "$sg" && echo open)" "1|open" "a diff of onto that cannot be read: refused, never read as nothing to put back"
else echo "  skip onto's tree is packed here: the diff still reads"; fi

echo "the vault commit on the configured vault"
V="$T/vault"; git -C "$V" init -q -b main 2>/dev/null; echo m > "$V/memo.md"
echo '{}' | python3 "$A/hooks/vault_commit.py"; check $? 0 "vault_commit: exit 0"
check "$(git -C "$V" log -1 --format=%s 2>/dev/null)" "Vault: bulletin.md, memo.md (2 files)" "  committed the vault's dirt"
mv "$(cfg_own atlas/vault)" "$T/vault-key"; echo n > "$V/n.md"
echo '{}' | python3 "$A/hooks/vault_commit.py" 2>"$T/vc.err"; check $? 0 "no vault configured (overlay): exit 0"
check "$(git -C "$V" status --porcelain | wc -l | tr -d ' ')|$(grep -c 'atlas/vault' "$T/vc.err")" "1|1" "  nothing committed, one line saying why"
mv "$T/vault-key" "$(cfg_own atlas/vault)"

echo "the vault's push when another Mac lands first (push_main)"
# X is this Mac's vault, Y the other Mac's. X's pre-push lands Y's commit on origin and refuses, as
# the vault's guard refuses a push that is no longer a fast-forward; the retry must rebase and land.
# PUSH_RACES=n: the other Mac lands before each of the first n pushes (default 1);
# PUSH_ALWAYS_REFUSE: refuse with origin unmoved; PUSH_DIRTY: a parallel session writes p<n>.md
# into X during the push, the dirt that left records local before (embark 2026-11-02 D5).
PO="$T/push-origin.git"; git init -q --bare -b main "$PO"
X="$T/push-x"; Y="$T/push-y"; git clone -q "$PO" "$X" 2>/dev/null
echo a > "$X/a.md"; git -C "$X" add a.md; git -C "$X" commit -q -m a; git -C "$X" push -q origin main
git clone -q "$PO" "$Y"; echo x > "$X/x.md"; git -C "$X" add x.md; git -C "$X" commit -q -m x
cat > "$X/.git/hooks/pre-push" <<SH
#!/bin/sh
echo x >> "$T/push-tries"; n=\$(wc -l < "$T/push-tries" | tr -d ' ')
[ -n "\$PUSH_DIRTY" ] && echo p > "$X/p\$n.md"
[ -n "\$PUSH_ALWAYS_REFUSE" ] && { echo "guard: main only as a fast-forward" >&2; exit 1; }
[ "\$n" -gt "\${PUSH_RACES:-1}" ] && exit 0
echo x >> "$T/y-lands"; m=\$(wc -l < "$T/y-lands" | tr -d ' ')   # never reset: each landing a new file
( cd "$Y" && unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE && git pull -q --rebase origin main && echo "y\$m" > "y\$m.md" && git add "y\$m.md" && git commit -q -m "y\$m" && git push -q origin main ) >/dev/null 2>&1
exit 1
SH
chmod +x "$X/.git/hooks/pre-push"
pm() { python3 - "$A/hooks" "$X" <<'PY'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
print(vault_commit.push_main(pathlib.Path(sys.argv[2])))
PY
}
tries() { wc -l < "$T/push-tries" | tr -d ' '; }
level() { git -C "$X" status -sb | head -1; }
check "$(pm)" "None" "refused once while the other Mac landed: retried, no note"
check "$(tries)" 2 "  two pushes tried"
check "$(git -C "$PO" log --format=%s main | tr '\n' ' ')" "x y1 a " "  origin holds both Macs' commits, this one rebased on top"
check "$(level)" "## main...origin/main" "  and this main is level with origin"

echo z > "$X/z.md"; git -C "$X" add z.md; git -C "$X" commit -q -m z; rm -f "$T/push-tries"
check "$(PUSH_ALWAYS_REFUSE=1 pm)" "push-x: push of main refused — its pre-push guard refused (guard: main only as a fast-forward) — see the repo's pre-push; origin unmoved, so not retried" \
  "refused with origin unmoved: one push, a note naming the guard and its words, no retry"
check "$(tries)" 1 "  one push tried"

rm -f "$T/push-tries"
check "$(PUSH_RACES=9 pm)" "push-x: push of main refused 3 times, origin moving under each — last: its pre-push guard refused — see the repo's pre-push" \
  "origin moving under every push: stops at the bound, naming the last cause"
check "$(tries)" 3 "  three pushes tried, never a fourth"
check "$(git -C "$X" log -1 --format=%s)|$(git -C "$X" status --porcelain | wc -l | tr -d ' ')" "z|0" "  this main still holds its commit, rebased, the tree clean"

rm -f "$T/push-tries"
check "$(PUSH_DIRTY=1 PUSH_RACES=1 pm)" "None" "a parallel session writes the vault during the refused push: committed and pushed on the retry"
check "$(git -C "$PO" log -1 --format=%s main)|$(git -C "$PO" show --name-only --format= main | sort | tr '\n' ' ')" "Vault: p1.md (1 file)|p1.md " \
  "  its file reached origin in the hook's own commit"
check "$(git -C "$X" status --porcelain | tr '\n' ' ')" "?? p2.md " "  only what the last push itself let in is left, for the next session"
check "$(level)" "## main...origin/main" "  and this main is level with origin"
rm -f "$X/p2.md"

rb() { python3 - "$A/hooks" "$X" <<'PY'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
st = []
n = vault_commit.rebase(pathlib.Path(sys.argv[2]), "push-x", st)
es = [e for e in st if not isinstance(e, str)]   # a str is a whole note naming where a change went
print("OTHERS" if n is vault_commit.OTHERS else n, "|", " ".join(p for e in es for p in e[0]), "|", all(e[1] for e in es))
PY
}
yland() { ( cd "$Y" && git pull -q --rebase origin main && printf '%s\n' "$2" > "$1" && git add "$1" && git commit -q -m "$1" && git push -q origin main ) >/dev/null 2>&1; }
marks() { git -C "$X" grep -c -E '^(<<<<<<< |>>>>>>> )' HEAD -- . 2>/dev/null | wc -l | tr -d ' '; }
yland q.md y; git -C "$X" fetch -q origin; echo late > "$X/late.md"
check "$(rb)" "None |  | True" "the rebase autostashes dirt that came after the commit"
check "$(git -C "$X" status --porcelain | tr '\n' ' ')|$(git -C "$X" log -1 --format=%s)|$(git -C "$X" stash list | wc -l | tr -d ' ')" "?? late.md |q.md|0" \
  "  rebased onto origin, the dirt back in the tree, no stash left"
rm -f "$X/late.md"; git -C "$X" pull -q --rebase origin main
yland a.md ya; git -C "$X" fetch -q origin; echo xa > "$X/a.md"
check "$(rb)" "None | a.md | True" "an autostash that will not re-apply: its paths and the stash entry are kept"
check "$(git -C "$X" status --porcelain | wc -l | tr -d ' ')|$(cat "$X/a.md")|$(git -C "$X" stash list | grep -c autostash)" "0|ya|1" \
  "  no unmerged path left for the next commit to sweep up: the tree is origin's, the change in the stash"
git -C "$X" stash drop -q
# A parallel write lands between git's failed apply and the reset of that path: the tree's copy is
# written as a blob first and named, so the write is in the repo, not lost.
yland a.md yb7; git -C "$X" fetch -q origin; echo xb7 > "$X/a.md"
check "$(python3 - "$A/hooks" "$X" <<'PY'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
repo = pathlib.Path(sys.argv[2]); real = vault_commit.git
def git(r, *args, **kw):
    if args[:1] == ("hash-object",):
        with open(repo / "a.md", "a") as f:
            f.write("parallel append\n")
    return real(r, *args, **kw)
vault_commit.git = git
st = []
vault_commit.rebase(repo, "push-x", st)
saved = [s for e in st for s in e[3]]
blob = saved[0].split("=")[1] if saved else ""
print(len(saved), "|", "parallel append" in real(repo, "cat-file", "-p", blob).stdout if blob else False,
      "|", "copies at the reset are blobs a.md=" in vault_commit.parked_text(st))
PY
)" "1 | True | True" "  a write between the failed apply and the reset: kept as a blob and named"
git -C "$X" stash drop -q
# git could not store its autostash (a parallel store holds refs/stash.lock) and still exits 0: the
# path is left unmerged and named, never reset, as the reset would leave the change in no entry.
yland a.md yc; git -C "$X" fetch -q origin; echo xc > "$X/a.md"; : > "$X/.git/refs/stash.lock"
check "$(rb | sed -E 's/commit [0-9a-f]{12}/commit <sha>/')" "push-x: a.md left unmerged after the autostash, which git could not store (its change is commit <sha>) — resolve by hand, nothing pushed |  | True" \
  "an autostash git could not store: the path left unmerged and named, with the change's commit"
check "$(git -C "$X" diff --name-only --diff-filter=U)|$(git -C "$X" stash list | wc -l | tr -d ' ')" "a.md|0" "  the change still in the tree, nothing in the stash"
rm -f "$X/.git/refs/stash.lock"; git -C "$X" checkout -q HEAD -- a.md
# A path whose name git would C-quote (a double quote): read with -z, so its reset finds it.
yland 'n"q.md' y1; git -C "$X" pull -q --rebase origin main; yland 'n"q.md' y2; git -C "$X" fetch -q origin; echo x > "$X/n\"q.md"
check "$(rb)" 'None | n"q.md | True' "a conflicted path with a double quote in its name: reset and named"
check "$(git -C "$X" diff --name-only --diff-filter=U | wc -l | tr -d ' ')|$(cat "$X/n\"q.md")" "0|y2" "  nothing left unmerged, the tree is origin's"
git -C "$X" stash drop -q
# The reset of a conflicted path meets a held index lock once: retried, never left unmerged.
cat > "$T/retry.py" <<'EOF'
import sys, pathlib, subprocess
sys.path.insert(0, sys.argv[1]); import vault_commit
repo = pathlib.Path(sys.argv[2]); real = vault_commit.git; failed = []
def git(r, *args, **kw):
    if "checkout" in args[:2] and not failed:   # after --literal-pathspecs, git's own option
        failed.append(1)
        return subprocess.CompletedProcess(args, 128, "", "fatal: Unable to create index.lock: File exists")
    return real(r, *args, **kw)
vault_commit.git = git
st = []
print(vault_commit.rebase(repo, "push-x", st), "|", len(failed), "|", vault_commit.unmerged(repo))
EOF
yland a.md yd; git -C "$X" fetch -q origin; echo xd > "$X/a.md"
check "$(python3 "$T/retry.py" "$A/hooks" "$X")" "None | 1 | []" "a reset refused once by the index lock: retried, the path no longer unmerged"
git -C "$X" stash drop -q
# One SessionEnd at a time on a Mac: a second hook waits for the first's flock, then gives up quietly.
cat > "$T/lock.py" <<'EOF'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
repo = pathlib.Path(sys.argv[2])
first = vault_commit.hold(repo)
second = vault_commit.hold(repo, wait=0.3)
first.close()
third = vault_commit.hold(repo, wait=0.3)
print(hasattr(first, "close"), second is None, hasattr(third, "close"))
EOF
check "$(python3 "$T/lock.py" "$A/hooks" "$X")" "True True True" "the hook's flock: a second holder waits, then gives up; free again once the first ends"
check "$(python3 - "$A/hooks" "$X" <<'PY'
import errno, sys, time, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
def nolock(f, how):
    raise OSError(errno.ENOLCK, "No locks available")
vault_commit.fcntl.flock = nolock
t = time.monotonic(); h = vault_commit.hold(pathlib.Path(sys.argv[2]), wait=5)
print(h is not None, time.monotonic() - t < 1)
PY
)" "True True" "  a filesystem with no locks (ENOLCK): no wait, the sweep and push go on"
# Origin changes a.md and deletes f.md; the late dirt touches a.md, f.md and c.md: one path HEAD
# lacks must not leave the others unmerged (a checkout of all of them fails as a whole).
yland c.md c; yland f.md f; git -C "$X" pull -q --rebase origin main
( cd "$Y" && git pull -q --rebase origin main && echo ya2 > a.md && git rm -q f.md && git commit -qam "ya2, rm f" && git push -q origin main ) >/dev/null 2>&1
git -C "$X" fetch -q origin; echo xa > "$X/a.md"; echo xf > "$X/f.md"; echo xc > "$X/c.md"
check "$(rb)" "None | a.md f.md | True" "an autostash that conflicts beside a path origin deleted: every path settled"
check "$(git -C "$X" ls-files -u | wc -l | tr -d ' ')|$(cat "$X/a.md")|$([ -e "$X/f.md" ] && echo f)|$(git -C "$X" status --porcelain | tr '\n' ' ')" "0|ya2||M  c.md " \
  "  a.md back to origin's, f.md gone as origin has it, the clean path re-applied"
python3 -c "import sys, pathlib; sys.path.insert(0, '$A/hooks'); import vault_commit; vault_commit.commit_vault(pathlib.Path('$X'))"
check "$(git -C "$X" log -1 --format=%s)|$(marks)" "Vault: c.md (1 file)|0" "  the next sweep commits no conflict marker"
git -C "$X" stash drop -q; git -C "$X" push -q origin main
yland a.md ya3; echo k > "$X/k.md"; git -C "$X" add k.md; git -C "$X" commit -q -m k; rm -f "$T/push-tries"
# The dirt lands after the attempt's commit (the rebase is wrapped to write it): the autostash will
# not re-apply, then the guard refuses with origin unmoved; the note says both.
check "$(PUSH_ALWAYS_REFUSE=1 python3 - "$A/hooks" "$X" <<'PY' | sed -e 's/as [0-9a-f]\{12\} /as <sha> /' -e 's/a\.md=[0-9a-f]\{12\}/a.md=<blob>/'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
real = vault_commit.rebase
def late(repo, name, st):
    (repo / "a.md").write_text("xa3\n")
    return real(repo, name, st)
vault_commit.rebase = late
print(vault_commit.push_main(pathlib.Path(sys.argv[2])))
PY
)" "push-x: push of main refused — its pre-push guard refused (guard: main only as a fast-forward) — see the repo's pre-push; origin unmoved, so not retried; also uncommitted changes to a.md would not re-apply over origin's and are in its stash as <sha> — git stash show -p <sha>, apply it, then drop that entry; the tree's copies at the reset are blobs a.md=<blob> (git cat-file -p <blob>)" \
  "a record parked in the stash is named on a refusal too, with its entry's sha"
git -C "$X" stash drop -q; git -C "$X" reset -q --hard origin/main
# The same parked record with main()'s `parked` list: the push note stays the day's one line, and
# the stash gets a line of its own, which the day's once never holds.
yland a.md ya4; echo k2 > "$X/k2.md"; git -C "$X" add k2.md; git -C "$X" commit -q -m k2; rm -f "$T/push-tries"
check "$(PUSH_ALWAYS_REFUSE=1 python3 - "$A/hooks" "$X" <<'PY' | sed -e 's/as [0-9a-f]\{12\} /as <sha> /' -e 's/a\.md=[0-9a-f]\{12\}/a.md=<blob>/'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
real = vault_commit.rebase
def late(repo, name, st):
    (repo / "a.md").write_text("xa4\n")
    return real(repo, name, st)
vault_commit.rebase = late
parked = []
print(vault_commit.push_main(pathlib.Path(sys.argv[2]), parked).endswith("so not retried"), "|",
      " / ".join(l for w, l in parked if w == vault_commit.PARKED_WHY))
PY
)" "True | push-x: uncommitted changes to a.md would not re-apply over origin's and are in its stash as <sha> — git stash show -p <sha>, apply it, then drop that entry; the tree's copies at the reset are blobs a.md=<blob> (git cat-file -p <blob>)" \
  "  given main()'s parked list: the stash in a line of its own, the push note without it"
git -C "$X" stash drop -q; git -C "$X" reset -q --hard origin/main
# git stores the autostash with no unmerged path when the tree changed under the rebase (a parallel
# session's write; a post-rewrite hook stands in for it): still named.
yland a.md ya5; git -C "$X" fetch -q origin; echo late > "$X/a.md"
printf '#!/bin/sh\necho parallel >> a.md\n' > "$X/.git/hooks/post-rewrite"; chmod +x "$X/.git/hooks/post-rewrite"
check "$(rb)" "None | a.md | True" "an autostash git would not apply over a tree changed under the rebase: its paths and entry kept"
rm -f "$X/.git/hooks/post-rewrite"; git -C "$X" stash drop -q; git -C "$X" reset -q --hard origin/main
# Another session's rebase is open: the rebase step is not ours to start or abort, and push_main
# leaves it, unmerged paths and all, without a note.
yland a.md ya6; echo xa6 > "$X/a.md"; git -C "$X" commit -qam xa6; git -C "$X" fetch -q origin
git -C "$X" rebase -q origin/main >/dev/null 2>&1
check "$(ls "$X/.git" | grep -c '^rebase-merge$')|$(git -C "$X" ls-files -u | wc -l | tr -d ' ')" "1|3" "  (a parallel session's rebase stopped on a conflict)"
check "$(pm)|$(rb | cut -d' ' -f1)" "None|OTHERS" "another session's rebase open: no note, its rebase left alone"
check "$(ls "$X/.git" | grep -c '^rebase-merge$')" 1 "  still open for its session"
git -C "$X" rebase --abort; git -C "$X" reset -q --hard origin/main

# A rebase that dies between making its autostash and the rest of its state (an index lock at its
# reset; a stand-in git call does it) leaves rebase-merge/ holding autostash alone: --quit, named.
cat > "$T/half.py" <<'PY'
import os, subprocess, sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
real = vault_commit.git
def half(repo, *args, **kw):
    if args[:3] == ("rebase", "-q", "--autostash"):
        made = real(repo, "stash", "create").stdout.strip()
        (repo / ".git" / "rebase-merge").mkdir()
        (repo / ".git" / "rebase-merge" / "autostash").write_text(made + "\n")
        if os.environ.get("HALF_RESET"):   # git reset the tree before it died: the entry is the only copy
            real(repo, "reset", "-q", "--hard")
        return subprocess.CompletedProcess(args, 128, "", "fatal: could not reset --hard\n")
    return real(repo, *args, **kw)
vault_commit.git = half
st = []
n = vault_commit.rebase(pathlib.Path(sys.argv[2]), "push-x", st)
print(n, "|", len(st), "|", vault_commit.usable(pathlib.Path(sys.argv[2])))
print(vault_commit.parked_text(st).split(" in its stash")[0], "|", "the tree still holds them" in vault_commit.parked_text(st))
PY
yland h.md h; git -C "$X" fetch -q origin; echo xh > "$X/a.md"
check "$(python3 "$T/half.py" "$A/hooks" "$X" | tr '\n' '#')" "push-x: the rebase onto origin could not start — fatal: could not reset --hard | 1 | True#a copy of uncommitted changes to a.md is | True#" \
  "a rebase that died after its autostash: quit, the entry named, the repo usable again"
check "$(ls "$X/.git" | grep -c '^rebase-merge$')|$(cat "$X/a.md")" "0|xh" "  no state left, the dirt still in the tree"
git -C "$X" stash drop -q; git -C "$X" reset -q --hard; git -C "$X" pull -q --rebase origin main
# The same death after git reset the tree, on a path whose name starts `:` (pathspec magic, unless read
# literally): the entry is the only copy, and its words say so, never "would not re-apply".
echo g > "$X/:g.md"; git -C "$X" --literal-pathspecs add -- :g.md; git -C "$X" commit -qm g
yland h2.md h2; git -C "$X" fetch -q origin; echo xg > "$X/:g.md"
check "$(HALF_RESET=1 python3 "$T/half.py" "$A/hooks" "$X" | tr '\n' '#')" "push-x: the rebase onto origin could not start — fatal: could not reset --hard | 1 | True#uncommitted changes to :g.md were set aside before the rebase onto origin died, the tree no longer holds them, and they are | False#" \
  "  one that reset the tree first, on a ':' name: set aside and no longer in the tree, never called a copy"
check "$(cat "$X/:g.md")|$(git -C "$X" stash show -p | grep -c '^+xg$')" "g|1" "  the tree reset, the change in the named entry"
git -C "$X" stash drop -q; git -C "$X" reset -q --hard origin/main
# The same death where `rebase --quit` cannot store the entry (a parallel store holds refs/stash.lock):
# git says "cannot store" and exits 0, so the note names the change's commit, the only copy.
cat > "$T/half-lock.py" <<'PY'
import os, subprocess, sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
exec(open(sys.argv[3]).read().split("vault_commit.git = half", 1)[0].split("\n", 2)[2])
vault_commit.git = half
st = []
n = vault_commit.rebase(pathlib.Path(sys.argv[2]), "push-x", st)
whole = [e for e in st if isinstance(e, str)]
print(len(st), "|", len(whole), "|", whole[0].split(" — ")[0] if whole else "")
made = whole[0].split("commit ", 1)[1][:12] if whole else ""
print(vault_commit.git(pathlib.Path(sys.argv[2]), "cat-file", "-t", made).stdout.strip() if made else "")
PY
yland h3.md h3; git -C "$X" fetch -q origin; echo xl > "$X/a.md"; : > "$X/.git/refs/stash.lock"
check "$(HALF_RESET=1 python3 "$T/half-lock.py" "$A/hooks" "$X" "$T/half.py" | tr '\n' '#')" "1 | 1 | push-x: uncommitted changes git's autostash set aside could not be stored in the stash#commit#" \
  "  one whose quit cannot store the entry: the change's commit named, never an empty note"
check "$(ls "$X/.git" | grep -c '^rebase-merge$')|$(git -C "$X" stash list | wc -l | tr -d ' ')" "0|0" "  no state left, and nothing in the stash"
git -C "$X" reset -q --hard origin/main; yland h4.md h4; git -C "$X" fetch -q origin; echo xk > "$X/a.md"
check "$(python3 "$T/half-lock.py" "$A/hooks" "$X" "$T/half.py" | tr '\n' '#')|$(cat "$X/a.md")" "0 | 0 | ##|xk" \
  "  one that died before git's reset, the store failing too: the tree holds the change, so no line calls it lost"
rm -f "$X/.git/refs/stash.lock"; git -C "$X" reset -q --hard origin/main
# Without main()'s `parked`, a note naming a commit git could not store rides in the text returned.
check "$(python3 - "$A/hooks" "$X" <<'PY'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
def stand_in(repo, st, flush=None):
    vault_commit.unstored("push-x", "error: cannot store 0123456789abcdef0123", st, len(st))
    return None
vault_commit._push_main = stand_in
print(vault_commit.push_main(pathlib.Path(sys.argv[2])))
PY
)" "push-x: uncommitted changes git's autostash set aside could not be stored in the stash — its change is commit 0123456789ab (git stash store -m autostash 0123456789ab, then apply it)" \
  "push_main without parked: an unstored note is returned, never dropped"
# A rebase git's own pre-rebase hook refuses. git 2.43 runs the hook after its autostash reset the tree
# (the entry is then the only copy, and the note never says the tree still holds it); a newer git runs
# it first and sets nothing aside. Either way the change is in the tree or in a named entry.
cat > "$T/refused.py" <<'EOF'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
repo = pathlib.Path(sys.argv[2]); st = []
n = vault_commit.rebase(repo, "push-x", st)
text, held = vault_commit.parked_text(st), (repo / "a.md").read_text() == "xr\n"
print(n is not None, "|", held or len(st) == 1, "|", held or "the tree still holds them" not in text)
EOF
yland r.md r; git -C "$X" fetch -q origin; echo xr > "$X/a.md"
printf '#!/bin/sh\nexit 1\n' > "$X/.git/hooks/pre-rebase"; chmod +x "$X/.git/hooks/pre-rebase"
check "$(python3 "$T/refused.py" "$A/hooks" "$X")" "True | True | True" \
  "a pre-rebase refusal: the change in the tree or in a named entry, never called a spare when it is the only copy"
rm -f "$X/.git/hooks/pre-rebase"; rm -rf "$X/.git/rebase-merge"
git -C "$X" stash drop -q 2>/dev/null; git -C "$X" reset -q --hard; git -C "$X" pull -q --rebase origin main
# The note for an autostash git could not store names the change's commit: it goes to the parked lines,
# never held back by the day's one push line.
cat > "$T/unstored.py" <<'EOF'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
repo = pathlib.Path(sys.argv[2]); parked = []; real = vault_commit.rebase
def late(r, name, st):   # the write lands after the last sweep: it reaches the autostash
    (r / "a.md").write_text("xe\n")
    return real(r, name, st)
vault_commit.rebase = late
note = vault_commit.push_main(repo, parked)
print(note is None, "|", len(parked), "|", "could not store" in (parked[0][1] if parked else ""),
      "|", parked[0][0] == vault_commit.UNSTORED_WHY if parked else False)
EOF
echo k > "$X/k.md"; git -C "$X" add k.md; git -C "$X" commit -qm k
yland a.md ye; git -C "$X" fetch -q origin; : > "$X/.git/refs/stash.lock"
check "$(PUSH_RACES=0 python3 "$T/unstored.py" "$A/hooks" "$X")" "True | 1 | True | True" \
  "  and that note rides as a line of its own, never the push line too, under a why saying no stash entry holds it"
rm -f "$X/.git/refs/stash.lock"; git -C "$X" checkout -q HEAD -- a.md; git -C "$X" reset -q --hard origin/main
# A tree that stays dirty after the sweep right before the rebase: re-swept in place a bounded number
# of times, then left for the next SessionEnd, never rebased over (git's autostash reset would lose a
# write landing in a file it set aside). A dirty tree with origin unmoved still pushes.
cat > "$T/skip.py" <<'EOF'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
repo = pathlib.Path(sys.argv[2]); real = vault_commit.rebase; calls = []; sweeps = []
vault_commit.sweep = lambda r=None: sweeps.append(1)   # nothing commits: the tree stays dirty
def rebase(*a, **kw):
    calls.append(1)
    return real(*a, **kw)
vault_commit.rebase = rebase
note = vault_commit._push_main(repo, [])
print(len(calls), "|", note, "|", len(sweeps))
EOF
echo k2 > "$X/k2.md"; git -C "$X" add k2.md; git -C "$X" commit -qm k2; yland s.md s; echo xs > "$X/late.md"
rm -f "$T/push-tries"; : > "$T/push-tries"
check "$(PUSH_RACES=0 python3 "$T/skip.py" "$A/hooks" "$X")|$(tries)|$(git -C "$X" rev-list --count origin/main..main)|$(cat "$X/late.md")" "0 | None | 4|0|1|xs" \
  "a tree still dirty before the rebase: re-swept in place (1 + 3), never rebased over, its commit and its dirt kept for the next SessionEnd"
git -C "$X" pull -q --rebase --autostash origin main; rm -f "$T/push-tries"
check "$(PUSH_RACES=0 python3 "$T/skip.py" "$A/hooks" "$X")|$(tries)|$(level)" "0 | None | 1|1|## main...origin/main" \
  "  with origin unmoved: no rebase is needed, so the dirty tree's main is pushed"
echo k4 > "$X/k4.md"; git -C "$X" add k4.md; git -C "$X" commit -qm k4; rm -f "$T/push-tries"
check "$(PUSH_ALWAYS_REFUSE=1 python3 "$T/skip.py" "$A/hooks" "$X")|$(tries)" "0 | push-x: push of main refused — its pre-push guard refused (guard: main only as a fast-forward) — see the repo's pre-push; origin unmoved, so not retried | 2|1" \
  "  and a lasting refusal there: one push made, and the note names that push"
rm -f "$X/late.md"; git -C "$X" stash list | grep -q autostash && git -C "$X" stash drop -q; git -C "$X" fetch -q origin; git -C "$X" reset -q --hard origin/main
# A record written while the fetch runs, with main level and origin moved (ahead 0, behind 1): the sweep
# right before the rebase commits it, and that commit is pushed now, never left for the next SessionEnd.
cat > "$T/fetchwrite.py" <<'EOF'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
repo = pathlib.Path(sys.argv[2]); real = vault_commit.git; wrote = []
def git(r, *args, **kw):
    out = real(r, *args, **kw)
    if args[:1] == ("fetch",) and not wrote:
        wrote.append(1)
        (repo / "fw.md").write_text("fw\n")
    return out
vault_commit.git = git
print(vault_commit.push_main(repo))
EOF
yland fy.md fy; rm -f "$T/push-tries"
check "$(git -C "$X" rev-list --count origin/main..main)|$(PUSH_RACES=0 python3 "$T/fetchwrite.py" "$A/hooks" "$X")|$(git -C "$PO" show --name-only --format= main | tr '\n' ' ')|$(level)" \
  "0|None|fw.md |## main...origin/main" "a record committed by the sweep before the rebase, main level before it: pushed in the same run"
# A rebase that fails with no state left, its autostash stored rather than re-applied (a write in
# the moment between git's reset and its re-apply; a stand-in git call does it): the entry is named.
cat > "$T/nostart.py" <<'PY'
import subprocess, sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
real = vault_commit.git
def nostart(repo, *args, **kw):
    if args[:3] == ("rebase", "-q", "--autostash"):
        made = real(repo, "stash", "create").stdout.strip()
        real(repo, "stash", "store", "-m", "autostash", made)
        real(repo, "reset", "-q", "--hard")
        return subprocess.CompletedProcess(args, 1, "", "error: could not detach HEAD\n")
    return real(repo, *args, **kw)
vault_commit.git = nostart
st = []
n = vault_commit.rebase(pathlib.Path(sys.argv[2]), "push-x", st)
print(n, "|", " ".join(p for e in st for p in e[0]), "|", all(e[1] for e in st))
PY
yland n.md n; git -C "$X" fetch -q origin; echo xn > "$X/a.md"
check "$(python3 "$T/nostart.py" "$A/hooks" "$X")" "push-x: the rebase onto origin could not start — error: could not detach HEAD | a.md | True" \
  "a rebase that could not start and stored its autostash: the entry named"
git -C "$X" stash drop -q; git -C "$X" reset -q --hard; git -C "$X" pull -q --rebase origin main

echo "the gated line: once per run, and never for a commit that cannot happen"
GV="$T/gated"; git init -q -b main "$GV"; mkdir -p "$GV/.claude" "$GV/memory"
echo '{"in_place": ["memory"]}' > "$GV/.claude/workflow.json"; echo r > "$GV/rules.md"; echo m > "$GV/memory/m.md"
git -C "$GV" add -A; git -C "$GV" commit -q -m base
gs() { CLAUDE_BULLETIN="$T/gated.md" python3 - "$A/hooks" "$GV" <<'PY'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
for _ in range(3):
    vault_commit.sweep(pathlib.Path(sys.argv[2]))
PY
}
echo r2 > "$GV/rules.md"; : > "$GV/.git/index.lock"; gs
check "$(grep -c 'rules.md committed on main without review' "$T/gated.md")|$(git -C "$GV" log --format=%s | wc -l | tr -d ' ')" "1|1" \
  "three sweeps in one run, each commit lost to the index lock: one gated line"
rm -f "$GV/.git/index.lock" "$T/gated.md"; git -C "$GV" checkout -q -b side; echo s > "$GV/rules.md"; git -C "$GV" commit -qam side
git -C "$GV" checkout -q main; echo m2 > "$GV/rules.md"; git -C "$GV" commit -qam m2
git -C "$GV" merge -q side >/dev/null 2>&1; rm -f "$GV/.git/MERGE_HEAD" "$GV/.git/MERGE_MSG" "$GV/.git/MERGE_MODE"
gs
check "$(cat "$T/gated.md" 2>/dev/null | wc -l | tr -d ' ')|$(git -C "$GV" log -1 --format=%s)" "0|m2" "a gated path left unmerged: no commit, so no line claiming one"
yland b.md yb; echo xb > "$X/b.md"; git -C "$X" add b.md; git -C "$X" commit -q -m xb; rm -f "$T/push-tries"
check "$(PUSH_RACES=0 pm)" "push-x: main diverged from origin and the rebase conflicts — resolve by hand" "a rebase that conflicts: aborted and named"
check "$(git -C "$X" log -1 --format=%s)|$(ls "$X/.git" | grep -c '^rebase-')|$(git -C "$X" symbolic-ref --short HEAD)" "xb|0|main" "  main as it was, no rebase left open"
git -C "$X" reset -q --hard origin/main

# The abort of a conflicting rebase can store the autostash itself: a staged new path in it, and a
# writer re-creating that path during the stop (a parallel session). Named as the success road names it.
ZO="$T/abort-origin.git"; git init -q --bare -b main "$ZO"; Z="$T/abort-z"; ZW="$T/abort-w"
git clone -q "$ZO" "$Z" 2>/dev/null; echo a > "$Z/a.md"; echo r0 > "$Z/rec.md"; git -C "$Z" add -A; git -C "$Z" commit -q -m base; git -C "$Z" push -q origin main
git clone -q "$ZO" "$ZW"; echo wa > "$ZW/a.md"; git -C "$ZW" commit -qam wa; git -C "$ZW" push -q origin main
echo za > "$Z/a.md"; git -C "$Z" commit -qam za; git -C "$Z" fetch -q origin
echo r1 >> "$Z/rec.md"; echo n > "$Z/new.md"; git -C "$Z" add new.md
check "$(python3 - "$A/hooks" "$Z" <<'PY'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
repo = pathlib.Path(sys.argv[2]); real = vault_commit.git
def git(r, *args, **kw):
    if args[:2] == ("rebase", "--abort"):
        (repo / "new.md").write_text("parallel\n")
    return real(r, *args, **kw)
vault_commit.git = git
st = []
print(vault_commit.rebase(repo, "abort-z", st), "|", " ".join(p for e in st for p in e[0]), "|", all(e[1] for e in st),
      "|", "main where it was" in vault_commit.parked_text(st), "over origin's" in vault_commit.parked_text(st))
PY
)" "abort-z: main diverged from origin and the rebase conflicts — resolve by hand | new.md rec.md | True | True False" \
  "an abort that stores the autostash itself: its paths and entry named, main where it was, never 'over origin's'"
check "$(git -C "$Z" stash list | grep -c autostash)|$(ls "$Z/.git" | grep -c '^rebase-')" "1|0" "  the entry in the stash, no rebase left open"

# The abort of a conflicting rebase meets an index lock held throughout (a parallel git): retried,
# then named in a line of its own (STUCK_WHY), never the day's push line, which once a day may hold.
KO="$T/stuck-origin.git"; git init -q --bare -b main "$KO"; K="$T/stuck-k"; KW="$T/stuck-w"
git clone -q "$KO" "$K" 2>/dev/null; echo a > "$K/a.md"; echo r0 > "$K/rec.md"; git -C "$K" add -A; git -C "$K" commit -q -m base; git -C "$K" push -q origin main
git clone -q "$KO" "$KW"; echo wa > "$KW/a.md"; git -C "$KW" commit -qam wa; git -C "$KW" push -q origin main
echo ka > "$K/a.md"; git -C "$K" commit -qam ka; git -C "$K" fetch -q origin
check "$(python3 - "$A/hooks" "$K" <<'PY'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
repo = pathlib.Path(sys.argv[2]); real = vault_commit.git; aborts = []
def git(r, *args, **kw):
    if args[:2] == ("rebase", "--abort"):
        aborts.append(1); (repo / ".git" / "index.lock").write_text("")
    return real(r, *args, **kw)
vault_commit.git = git
st = []
note = vault_commit.rebase(repo, "stuck-k", st)
stuck = [w for w in st if isinstance(w, vault_commit.Stuck)]
print(note, "|", len(aborts), "|", len(stuck), "|", all(("finish-stuck-rebase" in w) == vault_commit.FINISH_STUCK.exists() and "commit --no-edit" in w
                                       and "resets every tracked record" in w for w in stuck))
PY
)" "stuck-k: main diverged from origin and the rebase conflicts — resolve by hand | 6 | 1 | True" \
  "an abort the index lock refuses throughout: retried, then a Stuck note of its own"
check "$(ls "$K/.git" | grep -c '^rebase-')" "1" "  the rebase is left open, as the note says"
check "$(python3 - "$A/hooks" <<'PY'
import sys
sys.path.insert(0, sys.argv[1]); import vault_commit
p = []
vault_commit.push_main.__globals__["_push_main"] = lambda repo, st, flush=None: (st.append(vault_commit.Stuck("k: stuck")), "k: diverged")[1]
print(vault_commit.push_main(type("R", (), {"name": "k"})(), p), "|", p)
PY
)" "k: diverged | [('the vault is left mid-rebase', 'k: stuck')]" "  push_main parks a Stuck note under STUCK_WHY, never UNSTORED_WHY"

# The same vault at the next SessionEnd: usable() skips it, so the hook itself names the open rebase, once
# a day, once its folder has sat STUCK_AGE (a hook killed mid-rebase posted nothing; the landing review, 2026-12-12).
rm -f "$K/.git/index.lock"; echo deadbeefdeadbeef > "$K/.git/rebase-merge/autostash"; BK="$T/stuck-bulletin.md"
se() { echo '{}' | CLAUDE_BULLETIN="$BK" ATLAS_VAULT="$1" python3 "$A/hooks/vault_commit.py"; }
se "$K"; check "$(cat "$BK" 2>/dev/null | wc -l | tr -d ' ')" 0 "an open rebase touched moments ago: no line, its session may be at work"
touch -t 202601010000 "$K/.git/rebase-merge" "$K/.git/rebase-merge"/*; se "$K"; se "$K"
check "$(grep -c 'why: the vault is left mid-rebase · stuck-k on [^ ]*: a rebase was left open; .*its autostash, .* is commit deadbeefdead ' "$BK")|$(wc -l < "$BK" | tr -d ' ')" "1|1" \
  "  one left untouched: named with its autostash and this host, once over two SessionEnds"
rm -f "$K/.git/rebase-merge/autostash"; git -C "$K" rebase --abort 2>/dev/null; git -C "$K" reset -q --hard
# A rebase cut by its timeout, and an abort refused once while a parallel session writes: LATE is what happens.
cat > "$T/late.py" <<'PY'
import os, subprocess, sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
repo = pathlib.Path(sys.argv[2]); real = vault_commit.git; how = os.environ["LATE"]; seen = []
def git(r, *args, **kw):
    if how == "cut" and args[:3] == ("rebase", "-q", "--autostash"):
        real(r, *args, **kw)
        raise subprocess.TimeoutExpired("git", 60)
    if how == "abort" and args[:2] == ("rebase", "--abort") and not seen:
        seen.append(1)
        with open(repo / "rec.md", "a") as f:
            f.write("parallel record\n")
        return subprocess.CompletedProcess(args, 128, "", "fatal: index.lock\n")
    return real(r, *args, **kw)
vault_commit.git = git
parked = []
note = vault_commit.push_main(repo, parked)
blob = next((w.split("rec.md=")[1][:12] for _, w in parked if "rec.md=" in w), "")
print(note, "|", [w for w, _ in parked], "|", "ran out of time" in str(parked), "|", "a.md=" in str(parked),
      "|", "parallel record" in real(repo, "cat-file", "-p", blob).stdout if blob else "no blob")
PY
check "$(LATE=abort python3 "$T/late.py" "$A/hooks" "$K")|$(cat "$K/rec.md")|$(ls "$K/.git" | grep -c '^rebase-')" \
  "stuck-k: main diverged from origin and the rebase conflicts — resolve by hand | ['a vault record is in no stash entry'] | False | False | True|r0|0" \
  "an abort refused once, a record written in the wait: the retry's reset copy is a named blob, the conflicted file's own markers are not"
check "$(LATE=cut python3 "$T/late.py" "$A/hooks" "$K")|$(ls "$K/.git" | grep -c '^rebase-')" \
  "None | ['the vault is left mid-rebase'] | True | False | no blob|1" "a rebase cut by its timeout and left open: named, never silent"
git -C "$K" rebase --abort

# Late writes to six files origin changed too: main's own road, through the bulletin. RESET is what happens
# while the conflicted paths go back to HEAD.
NO="$T/many-origin.git"; git init -q --bare -b main "$NO"; N="$T/many-n"; NW="$T/many-w"; git clone -q "$NO" "$N" 2>/dev/null
for i in 0 1 2 3 4 5; do echo b > "$N/m$i.md"; done; echo s > "$N/side.md"
git -C "$N" add -A; git -C "$N" commit -qm base; git -C "$N" push -q origin main; git clone -q "$NO" "$NW"
git -C "$N" worktree add -q "$T/many-wt" -b side
many() {
  git -C "$NW" pull -q --rebase origin main
  for i in 0 1 2 3 4 5; do echo "w$1" > "$NW/m$i.md"; done; git -C "$NW" commit -qam "w$1"; git -C "$NW" push -q origin main
  echo "$1" > "$N/own$1.md"; BN="$T/many$1.md"; rm -f "$BN"
  CLAUDE_BULLETIN="$BN" ATLAS_VAULT="$N" RESET="$1" python3 "$T/many.py" "$A/hooks" "$T/many-wt" </dev/null >"$T/many.out"
}
cat > "$T/many.py" <<'PY'
import os, subprocess, sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
repo = vault_commit.VAULT; real, rebase = vault_commit.git, vault_commit.rebase; how = os.environ["RESET"]; seen = []
bulletin = pathlib.Path(os.environ["CLAUDE_BULLETIN"])
def late(r, name, st):   # the writes land after the last sweep: they reach the autostash
    for i in range(6):
        (repo / f"m{i}.md").write_text("late\n")
    return rebase(r, name, st)
def git(r, *args, **kw):
    refused = subprocess.CompletedProcess(args, 128, "", "fatal: index.lock\n")
    if args[:2] == ("--literal-pathspecs", "checkout"):
        if how == "unmerged" and args[-1] == "m5.md":
            return refused
        if how == "wait" and args[-1] == "m5.md" and not seen:   # a record lands in the wait on the index lock
            seen.append(1)
            (repo / "m5.md").write_text("written in the wait\n")
            return refused
        if how == "stash" and not seen:   # another session of this repo stashes meanwhile
            seen.append(1)
            (pathlib.Path(sys.argv[2]) / "side.md").write_text("x\n")
            real(sys.argv[2], "stash", "push", "-q", "-m", "x")
    if args[:1] == ("push",):
        print("named before the push:", "parked in its stash" in (bulletin.read_text() if bulletin.exists() else ""))
    return real(r, *args, **kw)
vault_commit.git, vault_commit.rebase = git, late
vault_commit.main()
PY
many wait; check "$(cat "$T/many.out")" "named before the push: True" "a parked record is on the bulletin before the push, which may be killed"
check "$(grep -c ' · many-n on [^ ]*: uncommitted changes to .*m0.md=.*m1.md=.*m2.md=.*m3.md=.*m4.md=.*m5.md=.*m5.md=' "$BN")" 1 \
  "  its line names this host and every blob, past the fourth, the one written in the wait beside the first"
b5=$(grep -o 'm5.md=[0-9a-f]*' "$BN" | tail -1); check "$(git -C "$N" cat-file -p "${b5#m5.md=}")" "written in the wait" "  and that last blob holds the record"
git -C "$N" stash drop -q
many stash; check "$(cat "$T/many.out")" "named before the push: True" "another session stashing during the resets: the parked entry is still named"
check "$(grep -c "its stash as $(git -C "$N" rev-parse --short=12 'stash@{1}') " "$BN")" 1 "  by its own sha, not the newer entry's"
git -C "$N" stash drop -q; git -C "$N" stash drop -q
many unmerged; check "$(cat "$T/many.out")" "" "a path whose reset never takes: nothing pushed"
check "$(grep -c 'why: the vault holds unmerged paths · many-n on [^ ]*: m5.md left unmerged' "$BN")|$(grep -c 'a knowledge repo needs a hand' "$BN")" "1|0" \
  "  said under a why of its own, outside the day's push line"
CLAUDE_BULLETIN="$BN" ATLAS_VAULT="$N" python3 "$A/hooks/vault_commit.py" </dev/null
check "$(grep -c 'why: the vault holds unmerged paths' "$BN")" 1 "  and once a day"

pc() { python3 - "$A/hooks" "$X" "$1" <<'PY'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
print(vault_commit.push_cause(pathlib.Path(sys.argv[2]), sys.argv[3]))
PY
}
check "$(pc "fatal: Authentication failed for 'https://github.com/o/v.git/'")" "a credential: fatal: Authentication failed for 'https://github.com/o/v.git/'" "push_cause: a credential"
check "$(pc "fatal: unable to access 'https://github.com/o/v.git/': Could not resolve host: github.com")" "origin unreachable: fatal: unable to access 'https://github.com/o/v.git/': Could not resolve host: github.com" "  the network"
check "$(pc "$(printf 'Permission denied (publickey).\nfatal: Could not read from remote repository.')")" "a credential: Permission denied (publickey)." "  an ssh key refused: a credential, not the network"
check "$(pc "$(printf 'ERROR: Permission to o/v.git denied to someone.\nfatal: Could not read from remote repository.')")" "a credential: ERROR: Permission to o/v.git denied to someone." "  an ssh login without write access"
check "$(pc "$(printf 'ERROR: The key you are authenticating with has been marked as read only.\nfatal: Could not read from remote repository.')")" "a credential: ERROR: The key you are authenticating with has been marked as read only." "  a read-only deploy key"
check "$(pc "$(printf 'fatal: Could not read from remote repository.')")" "origin unreachable: fatal: Could not read from remote repository." "  that line alone: still the network"
check "$(pc "$(printf ' ! [rejected]        main -> main (fetch first)\nerror: failed to push some refs to x')")" "origin moved under it (not a fast-forward)" "  a non-fast-forward"
check "$(pc "$(printf ' ! [remote rejected] main -> main (protected branch hook declined)\nerror: failed to push some refs to x')")" "origin's rules: ! [remote rejected] main -> main (protected branch hook declined)" "  origin's own refusal"
G="$(printf 'refusing this push (knowledge repo): main moves forward only.\n\nNot allowed here:\n  refs/heads/main (not a fast-forward: pull --rebase first)\nThe owner pushes anything with:  GIT_PUSH_OK=1 git push\nerror: failed to push some refs to x')"
check "$(pc "$G")" "origin moved under it (not a fast-forward)" "  the vault's guard refusing a non-fast-forward in its own words: origin moved, retried"
G="$(printf 'refusing this push (knowledge repo): access denied for this ref.\nNot allowed here:\n  refs/heads/other\nThe owner pushes anything with:  GIT_PUSH_OK=1 git push\nerror: failed to push some refs to x')"
check "$(pc "$G")" "its pre-push guard refused (refs/heads/other) — see the repo's pre-push" \
  "  a guard's other refusal: its ref line quoted, never the bypass line, and its 'access denied' is no credential"
check "$(pc "$(printf 'error: RPC failed; HTTP 500 curl 22 The requested URL returned error: 500\nfatal: the remote end hung up unexpectedly\nerror: failed to push some refs to x')")" \
  "error: RPC failed; HTTP 500 curl 22 The requested URL returned error: 500" "  a server's error beside a pre-push hook: git's own line quoted, never the guard blamed"
check "$(pc "$(printf 'fatal: the remote end hung up unexpectedly\nerror: failed to push some refs to x')")" \
  "fatal: the remote end hung up unexpectedly" "  a remote that hung up: quoted, not the guard"

echo "a push note: one bulletin line per repo per day (embark 2026-11-02 D5)"
BQ="$T/once.md"
po() { CLAUDE_BULLETIN="$BQ" CLAUDE_CODE_SESSION_ID="$1" python3 - "$A/hooks" "$2" "$3" <<'PY'
import sys
sys.path.insert(0, sys.argv[1]); import vault_commit
vault_commit.post(sys.argv[2], once=sys.argv[3])
PY
}
po aaaaaaaa-1 "push-x: push of main refused — a credential" "push-x: "
po bbbbbbbb-2 "push-x: main diverged from origin and the rebase conflicts — resolve by hand" "push-x: "
check "$(grep -c '· why: a knowledge repo needs a hand · push-x: ' "$BQ")" 1 "a second session's note the same day, another cause: no second line"
po cccccccc-3 "push-y: push of main refused — a credential" "push-y: "
check "$(grep -c '· why: a knowledge repo needs a hand · push-' "$BQ")" 2 "  another repo's note gets its own line"
sed -i.bak "s/^- $(date +%F) /- 2000-01-01 /" "$BQ" && rm -f "$BQ.bak"
po dddddddd-4 "push-x: push of main refused — a credential" "push-x: "
check "$(grep -c "^- $(date +%F) .* push-x: " "$BQ")" 1 "  a line from an earlier day does not hold today's"
: > "$BQ"
for i in 1 2 3 4 5 6; do po "eeeeeee$i-0" "push-x: push of main refused — a credential" "push-x: " & done; wait
check "$(grep -c 'push-x: ' "$BQ")" 1 "  six sessions ending at once: one line"
: > "$BQ"
CLAUDE_BULLETIN="$BQ" python3 - "$A/hooks" <<'PY'
import sys
sys.path.insert(0, sys.argv[1]); import vault_commit
vault_commit.post("push-x: uncommitted changes to a.md would not re-apply", why=vault_commit.PARKED_WHY)
vault_commit.post("push-x: push of main refused — a credential", once="push-x: ")
PY
check "$(grep -c '· push-x: ' "$BQ")|$(grep -c 'why: a vault record is parked in its stash' "$BQ")" "2|1" "  a parked-stash line earlier the same day never holds the push note: two lines, two whys"
: > "$BQ"; po ffffffff-1 "push-x: push of main refused — a credential" "push-x: "
check "$(CLAUDE_BULLETIN="$BQ" python3 "$A/hooks/bulletin.py" --post "a knowledge repo needs a hand" "push-x: again" --once "push-x: ")|$(grep -c 'push-x: ' "$BQ")" "(posted today already)|1" \
  "  bulletin.py --post --once says so and adds nothing"
CLAUDE_BULLETIN="$BQ" python3 "$A/hooks/bulletin.py" --post "why" "t" --once " " >/dev/null 2>&1; check $? 1 "  an empty --once prefix is refused"
check "$(CLAUDE_BULLETIN="$BQ" python3 "$A/hooks/bulletin.py" --post "other why" "push-x: x" --once "push-x: " | grep -c 'other why')" 1 "  the same prefix under another why is its own line"
: > "$BQ"; po 99999999-1 "push-x: notes·draft.md unmerged on main — resolve by hand" "push-x: "
check "$(grep -c 'push-x: notes-draft.md unmerged on main' "$BQ")" 1 "  a path holding the field separator: the line still posted, the separator replaced"
VO="$T/vault-origin.git"; git init -q --bare -b main "$VO"; git -C "$V" remote add origin "$VO"
printf '#!/bin/sh\necho "guard: credential gone" >&2\nexit 1\n' > "$V/.git/hooks/pre-push"; chmod +x "$V/.git/hooks/pre-push"
for sid in 11111111-a 22222222-b; do echo "$sid" > "$V/$sid.md"; echo '{}' | CLAUDE_CODE_SESSION_ID="$sid" python3 "$A/hooks/vault_commit.py"; done
check "$(grep -c '· why: a knowledge repo needs a hand · vault: push of main refused — its pre-push guard refused (guard: credential gone)' "$V/bulletin.md")" 1 \
  "the hook, two SessionEnds refused the same day: one bulletin line, naming the guard's words"
check "$(git -C "$V" log -1 --format=%s)" "Vault: 22222222-b.md, bulletin.md (2 files)" "  the second session committed its record and the first one's line, locally"
git -C "$V" remote remove origin; rm -f "$V/.git/hooks/pre-push"

echo "the transcript archive drops the per-request records (embark 2026-10-24 D12)"
AR="$T/archive"; mkdir -p "$T/tp/abcdef12-0000/subagents" "$T/trepo" && git -C "$T/trepo" init -q -b main
TS="$T/tp/abcdef12-0000.jsonl"
cat > "$TS" <<'EOF'
{"type":"user","message":{"content":"mentions \"api-request\" in passing"}}
{"type":"api-request","params":{"system":"every always-loaded file"}}
{"type":"api-request-blob","blob":"x"}
{"type":"api-request-shape","shape":"y"}
{"type":"assistant","message":{"content":"a reply"}}
not json, and "api-request" in it
EOF
cp "$TS" "$T/tp/abcdef12-0000/subagents/agent-a1.jsonl"
printf '{"agentType":"reviewer","api-request":1}' > "$T/tp/abcdef12-0000/subagents/agent-a1.meta.json"
arch() { printf '{"transcript_path":"%s","session_id":"abcdef12-0000-1","cwd":"%s"}' "$TS" "$T/trepo" | CLAUDE_TRANSCRIPT_ARCHIVE="$AR" python3 "$A/hooks/archive_transcript.py"; }
arch; check "$?" 0 "the hook exits 0"
f=$(find "$AR/trepo" -maxdepth 1 -name '*-abcdef12.jsonl'); sub="${f%.jsonl}/subagents"
check "$(grep -c . "$f")" 3 "the session copy keeps 3 of 6 lines: the user and assistant records and the unparseable line"
grep -q '"type":"api-request' "$f"; check $? 1 "  no api-request, api-request-blob or api-request-shape record is left"
check "$(grep -c . "$sub/agent-a1.jsonl")" 3 "  a subagent transcript drops them too"
check "$(cat "$sub/agent-a1.meta.json")" '{"agentType":"reviewer","api-request":1}' "  its .meta.json is copied as it is"
echo '{"type":"assistant","message":{"content":"later"}}' >> "$TS"; arch
check "$(grep -c . "$f")" 4 "a grown transcript is archived again"
cp "$TS" "$f"; echo '{"type":"api-request","params":{}}' >> "$f"; echo '{"type":"user","message":{"content":"continued"}}' >> "$TS"; arch
check "$(grep -c . "$f")" 5 "  over a copy archived whole before the drop: the kept records decide, so a continued session still lands"
printf '{"type":"user"}\n' > "$T/tp/short.jsonl"; cp "$f" "$T/before"
printf '{"transcript_path":"%s","session_id":"abcdef12-0000-1","cwd":"%s"}' "$T/tp/short.jsonl" "$T/trepo" | CLAUDE_TRANSCRIPT_ARCHIVE="$AR" python3 "$A/hooks/archive_transcript.py"
cmp -s "$f" "$T/before"; check $? 0 "  a shorter source never overwrites a fuller copy"
check "$(find "$AR" -name '.*' -type f | wc -l | tr -d ' ')" 0 "  and leaves no temporary file behind"
: > "$(dirname "$f")/.$(basename "$f").killed"; touch -t 202001010000 "$(dirname "$f")/.$(basename "$f").killed"
: > "$(dirname "$f")/.$(basename "$f").live"
echo '{"type":"user","message":{"content":"once more"}}' >> "$TS"; arch
check "$(find "$AR" -name '.*' -type f | sed 's/.*\.//' | sort | tr '\n' ' ')" "live " "  a killed hook's old temporary copy is swept at the next archive; one being written now is left"
rm -f "$(dirname "$f")/.$(basename "$f").live"
printf '{"type":"user","message":{"content":"half"}}\n{"type":"api-request","params":{"system":"%s' "$(head -c 20000 /dev/zero | tr '\0' x)" > "$T/tp/half.jsonl"
hp() { printf '{"transcript_path":"%s","session_id":"halfhalf-0000","cwd":"%s"}' "$T/tp/half.jsonl" "$T/trepo" | CLAUDE_TRANSCRIPT_ARCHIVE="$AR" python3 "$A/hooks/archive_transcript.py"; }
hp; printf '"}}\n{"type":"assistant","message":{"content":"FINAL"}}\n' >> "$T/tp/half.jsonl"; hp
hf=$(find "$AR/trepo" -maxdepth 1 -name '*-halfhalf.jsonl')
check "$(grep -c FINAL "$hf")|$(grep -c '"type":"api-request' "$hf")" "1|0" "  a record half-written at one archive and dropped once complete: the next archive still lands the rest"

echo "the skills' frontmatter"
out=$(HOME="$RHOME" python3 "$A/bin/skill-frontmatter" "$A"/skills/*/SKILL.md 2>&1); rc=$?
if [ $rc = 3 ]; then echo "  skip PyYAML is not installed for this python3 — nothing checked"
else check "$rc|$out" "0|4/4 parse" "every skill of the module parses"; fi

echo "the workflows load as the Workflow tool loads them"
out=$(python3 "$A/bin/workflow-check" "$A"/workflows/*.js 2>&1); rc=$?
check "$rc|$(echo "$out" | tail -1)" "0|1/1 load" "every workflow's meta is a literal, its phases match, its body parses"
W="$T/wf"; mkdir -p "$W"
sed "s/phase('Across')/phase('Elsewhere')/" "$A/workflows/survey.js" > "$W/phases.js"
sed 's/const live = /const live = = /' "$A/workflows/survey.js" > "$W/syntax.js"
printf 'export const meta = { name: `x`, description: %s }\n' "'y'" > "$W/template.js"
out=$(python3 "$A/bin/workflow-check" "$W/phases.js" "$W/syntax.js" "$W/template.js" 2>&1); rc=$?
if command -v node >/dev/null; then parsed=1; else parsed=0; echo "  skip node is not installed — the syntax error case reads 0"; fi
check "$rc|$(echo "$out" | grep -c 'phases differ')|$(echo "$out" | grep -c 'does not parse: SyntaxError')|$(echo "$out" | grep -c 'template literal')" "1|1|$parsed|1" "  a renamed phase, a syntax error and a template in meta are each refused, by name"
printf '\n\nexport const meta = { name: %s, description: %s }\nreturn 1\n' "'x'" "'y'" > "$W/blank.js"
out=$(python3 "$A/bin/workflow-check" "$W/blank.js" 2>&1); rc=$?
check "$rc|$(echo "$out" | tail -1)" "0|1/1 load" "  a script that starts with blank lines loads"
for v in "whenToUse: String(1)" "name: 'x' + 'z'" "...{ phases: [] }" "phases: PHASES" "x: true ? 1 : 2"; do
  printf "export const meta = { name: 'x', description: 'y', %s }\nreturn 1\n" "$v" > "$W/nonlit.js"
  out=$(python3 "$A/bin/workflow-check" "$W/nonlit.js" 2>&1); rc=$?
  check "$rc|$(echo "$out" | grep -c 'the loader takes only plain literals')" "1|1" "  a meta holding $v is refused"
done
printf "export const meta = { name: 'x', description: 'y', title: 'Run', phases: [{ title: 'A' }] }\nconst log = []\nphase('A')\nreturn log\n" > "$W/shadow.js"
out=$(python3 "$A/bin/workflow-check" "$W/shadow.js" 2>&1); rc=$?
check "$rc|$(echo "$out" | tail -1)" "0|1/1 load" "  a top-level title and a body const named like a runtime global both load"
printf "export const meta = { name: 'x', description: 'y', n: -1, phases: [{ title: 'Owner\\\\'s pass' }] }\nphase('Owner\\\\'s pass')\nreturn 1\n" > "$W/escaped.js"
out=$(python3 "$A/bin/workflow-check" "$W/escaped.js" 2>&1); rc=$?
check "$rc|$(echo "$out" | tail -1)" "0|1/1 load" "  a negative number and a title holding an escaped apostrophe load"
printf "export const meta = { description: 'y', phases: [{ title: 'A', name: 'x' }] }\nphase('A')\nreturn 1\n" > "$W/nested.js"
out=$(python3 "$A/bin/workflow-check" "$W/nested.js" 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'meta has no name')" "1|1" "  a name inside a phase entry is no name for the meta"

echo "knowledge-commit: a registration's hosts are names the base registry gives, berths included (scope-hosts-readers)"
# the mechanical registry rule (a repo added by github-repo launches unreviewed), read out of the script as it runs it
sed -n "/^  if \[ \"\${acts\[\*\]-}\" = repos.json \] && python3 - \"\$wt\" \"\$base\" \"\$name\" <<'PY'\$/,/^PY\$/p" "$A/bin/knowledge-commit" \
  | sed '1d;$d' > "$T/kc-reg.py"
check "$(grep -c 'known |=' "$T/kc-reg.py")" "1" "  the rule read out of knowledge-commit"
R="$T/kc-reg"; git init -q -b main "$R"
printf '{"repos": {"home": {"github": "o/home"}}, "scopes": {"open": {"repos": ["*"], "berths": ["studio"]}}}\n' > "$R/repos.json"
git -C "$R" add repos.json; git -C "$R" -c user.name=t -c user.email=t@t commit -q -m base
reg() { printf '{"repos": {"home": {"github": "o/home"}, "b": %s}, "scopes": {"open": {"repos": ["*"], "berths": ["studio"]}}}\n' "$1" > "$R/repos.json"
        python3 "$T/kc-reg.py" "$R" main home; echo $?; }
check "$(reg '{"github": "o/b"}')" "0" "  a new repo with no hosts (it inherits its open scope): mechanical"
check "$(reg '{"github": "o/b", "hosts": ["studio"]}')" "0" "  hosts a scope's berths name, though no repo lists them any more: mechanical"
check "$(reg '{"github": "o/b", "hosts": ["open"]}')" "1" "  a scope's name in hosts (a mis-merged register): reviewed"

echo "knowledge-commit: layer-check runs beside bootstrap.sh --check, and hooks/test_hooks.sh runs only where present (coding-scope S1)"
# A layer branch adding a path outside the closed set (even with a review) is refused by layer-check.
wt_lc1=$("$KC" mylayer --open lc-bad 2>/dev/null)
echo bad > "$wt_lc1/random.txt"
"$KC" mylayer --in "$wt_lc1" -m "Add random" >/dev/null 2>"$T/lc1.err"   # writes review.diff
echo "NO_FINDINGS" > "$T/lc1.rev"
out=$("$KC" mylayer --in "$wt_lc1" --review "$T/lc1.rev" -m "Add random" 2>&1); rc=$?
check "$rc" 1 "layer branch adding random.txt: refused by layer-check even with --review"
echo "$out" | grep -q "FAIL ratchet: random.txt"; check $? 0 "  layer-check failure shown"

# Non-prose layer branch when hooks/test_hooks.sh has been deleted (S6): succeeds without calling hooks/test_hooks.sh
L2="$T/layer-nohooks"; mkdir -p "$L2/.claude" "$L2/rules"
printf '#!/usr/bin/env bash\necho bootstrap >> %s\necho "dead-warns=${SHEEP_DAEMON_DEAD_WARNS-unset}" >> %s\necho "  note: control daemon DOWN (stub)"\n' "$RAN" "$RAN" > "$L2/bootstrap.sh"; chmod +x "$L2/bootstrap.sh"
printf '.claude/worktrees/\n' > "$L2/.gitignore"
printf '# rule\n' > "$L2/rules/engineering.md"
printf '{"checkpoint": true, "main": "main", "merge": "auto", "records": ["docs/"]}\n' > "$L2/.claude/workflow.json"
git -C "$L2" init -q -b main && git -C "$L2" add -A && git -C "$L2" commit -qm base
wt_nh=$(ATLAS_LAYER="$L2" "$KC" mylayer --open nh 2>/dev/null)
printf 'echo ok\n' >> "$wt_nh/bootstrap.sh"
ATLAS_LAYER="$L2" "$KC" mylayer --in "$wt_nh" -m "Edit bootstrap" >/dev/null 2>&1   # writes review.diff
echo "NO_FINDINGS" > "$T/nh.rev"; : > "$RAN"
out=$(ATLAS_LAYER="$L2" "$KC" mylayer --in "$wt_nh" --review "$T/nh.rev" -m "Edit bootstrap" 2>&1); rc=$?
check "$rc" 0 "non-prose layer launch with hooks/test_hooks.sh absent: passes (S6 ready)"
grep -qx bootstrap "$RAN"; check $? 0 "  ran bootstrap.sh --check without failing on missing hooks/test_hooks.sh"
grep -qx "dead-warns=1" "$RAN"; check $? 0 "  and its check ran with SHEEP_DAEMON_DEAD_WARNS=1 (a dead sessionpipe daemon warns, never refuses the landing)"
echo "$out" | grep -qF "note: control daemon DOWN (stub)"; check $? 0 "  and a passing check's dead-daemon note reaches the landing's stderr"

echo "knowledge-commit: a suite the repo's CI runs is CI's, never run here (checks-ci-only)"
L3="$T/layer-ci"; mkdir -p "$L3/.claude" "$L3/hooks" "$L3/rules" "$L3/.github/ci"
for s in hooks/test_hooks.sh bootstrap.sh; do
  printf '#!/usr/bin/env bash\necho %s >> %s\n' "$s" "$RAN" > "$L3/$s"; chmod +x "$L3/$s"
done
printf '.claude/worktrees/\n' > "$L3/.gitignore"; printf '# rule\n' > "$L3/rules/engineering.md"
printf '# what CI runs\nbash hooks/test_hooks.sh\n' > "$L3/.github/ci/line"
cp "$L2/.claude/workflow.json" "$L3/.claude/workflow.json"
git -C "$L3" init -q -b main && git -C "$L3" add -A && git -C "$L3" commit -qm base
git clone -q --bare "$L3" "$T/origin3.git"; git -C "$L3" remote add origin "$T/origin3.git"; git -C "$L3" fetch -q origin
KC3() { ATLAS_LAYER="$L3" "$KC" mylayer "$@"; }
# The stub takes the arguments the real check takes and refuses the rest, as it does; its answer is $CK's.
mkdir -p "$S/modules/wharf-runs/bin"; CK="$T/check-says"
cat > "$S/modules/wharf-runs/bin/check" <<SH
#!/usr/bin/env bash
wt=\$1; shift
while [ \$# -gt 0 ]; do case "\$1" in
  --ci-no-merge|--ci-full) shift ;;
  --ci-wait) case "\$2" in ''|*[!0-9]*) exit 2 ;; esac; shift 2 ;;
  *) echo "check: unknown option \$1" >&2; exit 2 ;; esac; done
echo "check \$(git -C "\$wt" rev-parse HEAD) \$(git -C "$T/origin3.git" rev-parse "refs/heads/\$(git -C "\$wt" symbolic-ref --short HEAD)")" >> $RAN
. "$CK"
SH
chmod +x "$S/modules/wharf-runs/bin/check"
wt_ci=$(KC3 --open ci 2>/dev/null); printf 'echo more\n' >> "$wt_ci/hooks/test_hooks.sh"
KC3 --in "$wt_ci" -m "Edit the suite" >/dev/null 2>&1   # writes review.diff
echo "NO_FINDINGS" > "$T/ci.rev"; : > "$RAN"
echo 'echo "PENDING CI — required CI checks timed out: no CI verdict on this tree"; exit 75' > "$CK"
out=$(KC3 --in "$wt_ci" --review "$T/ci.rev" -m "Edit the suite" 2>&1); rc=$?
tip=$(git -C "$wt_ci" rev-parse HEAD)
check "$rc" 75 "no CI verdict yet: exit 75, no failure and no launch"
echo "$out" | grep -q "PENDING — PENDING CI — required CI checks timed out.*run the same line again"; check $? 0 "  says why and to run the line again"
grep -qx "hooks/test_hooks.sh" "$RAN"; check $? 1 "  the hooks suite never ran here"
grep -qx "bootstrap.sh" "$RAN"; check $? 0 "  bootstrap.sh --check still did"
grep -qx "check $tip $tip" "$RAN"; check $? 0 "  check asked about the tip it had pushed"
grep -q "^pr " "$RAN"; check $? 1 "  the pull request neither readied nor merged"
check "$(git -C "$wt_ci" log -1 --format=%s)|$([ -s "$(git -C "$wt_ci" rev-parse --absolute-git-dir)/claude/review.diff" ] && echo kept)" "Edit the suite|kept" "  the commit and the reviewed diff are kept"
# main moves while CI runs: the asked tip is not rebased into a new one CI starts on again
git clone -q "$T/origin3.git" "$T/other3"; echo x > "$T/other3/rules/x.md"
git -C "$T/other3" add -A; git -C "$T/other3" commit -qm other; git -C "$T/other3" push -q origin main; : > "$RAN"
out=$(KC3 --in "$wt_ci" --review "$T/ci.rev" -m "Edit the suite" 2>&1); rc=$?
check "$rc|$(git -C "$wt_ci" rev-parse HEAD)" "75|$tip" "run again, main moved meanwhile: the same tip, CI's one run on it"
echo 'echo "FAILED main moved; PR #7 reads DIRTY: it conflicts with main"; exit 1' > "$CK"; : > "$RAN"
out=$(KC3 --in "$wt_ci" --review "$T/ci.rev" -m "Edit the suite" 2>&1); rc=$?
check "$rc" 1 "a red, or a conflict with the main that moved: exit 1"
echo "$out" | grep -q "NOT launched — CI: FAILED main moved; PR #7"; check $? 0 "  with CI's own words"
grep -q "^pr " "$RAN"; check $? 1 "  nothing merged"
echo 'echo "DONE 2/3"; echo "UNRUN bash hooks/test_hooks.sh"; exit 3' > "$CK"; : > "$RAN"
out=$(KC3 --in "$wt_ci" --review "$T/ci.rev" -m "Edit the suite" 2>&1); rc=$?
check "$rc|$(grep -c '^pr ' "$RAN")" "1|0" "check says the suite itself had no run: no green, nothing merged"
check "$(git -C "$wt_ci" merge-base HEAD origin/main)" "$(git -C "$T/origin3.git" rev-parse main)" "  and the run after a red had rebased on the moved main"
mv "$S/modules/wharf-runs/bin/check" "$T/check3"; : > "$RAN"
out=$(KC3 --in "$wt_ci" --review "$T/ci.rev" -m "Edit the suite" 2>&1); rc=$?
check "$rc|$(grep -c '^pr \|test_hooks' "$RAN")" "1|0" "wharf-runs absent: refused, no run here in its place"
echo "$out" | grep -q "wharf-runs' check, which reads its verdict, is not installed"; check $? 0 "  and says so"
mv "$T/check3" "$S/modules/wharf-runs/bin/check"; : > "$RAN"
out=$(CLAUDE_HOOK_NO_GITHUB=1 KC3 --in "$wt_ci" --review "$T/ci.rev" -m "Edit the suite" 2>&1); rc=$?
check "$rc|$(wc -c < "$RAN" | tr -d ' ')|$(git -C "$L3" log -1 --format=%s main)" "75|0|base" "offline: PENDING too, no suite here and no local launch"
prf=$(find "$S/modules/wharf" -name pr -type f | head -1); mv "$prf" "$T/pr3"; : > "$RAN"
out=$(KC3 --in "$wt_ci" --review "$T/ci.rev" -m "Edit the suite" 2>&1); rc=$?
check "$rc|$(wc -c < "$RAN" | tr -d ' ')|$(git -C "$L3" log -1 --format=%s main)" "1|0|base" "no wharf: refused, as no wait brings it"
echo "$out" | grep -q "wharf's pr, which opens the pull request CI judges, is not installed"; check $? 0 "  and says what is missing"
echo "$out" | grep -q "launching on main locally"; check $? 1 "  with no word of a launch it refuses"
mv "$T/pr3" "$prf"
echo 'echo "DONE 2/2"; echo "UNRUN bash tests/other.sh"; exit 3' > "$CK"; : > "$RAN"
out=$(KC3 --in "$wt_ci" --review "$T/ci.rev" -m "Edit the suite" 2>&1); rc=$?
check "$rc" 0 "CI green (commands CI does not run named UNRUN): it launches"
check "$(grep -o '^check\|^pr [a-z]*' "$RAN" | tr '\n' ' ')" "check pr ready pr merge " "  the verdict first, then ready and merge"
wt_br=$(KC3 --open widen 2>/dev/null); printf 'bash hooks/more.sh\n' > "$wt_br/.github/ci/line"
printf 'echo again\n' >> "$wt_br/hooks/test_hooks.sh"
KC3 --in "$wt_br" -m "Edit the list" >/dev/null 2>&1; echo "NO_FINDINGS" > "$T/br.rev"; : > "$RAN"
out=$(KC3 --in "$wt_br" --review "$T/br.rev" -m "Edit the list" 2>&1); rc=$?
check "$rc|$(grep -c '^check' "$RAN")|$(grep -c 'test_hooks' "$RAN")" "0|1|0" "the list is main's: a branch that edits it moves nothing"
# the asked tip's pull request merged before the next run (automerge's rebase: new shas), its branch deleted
wt_am=$(KC3 --open merged 2>/dev/null); printf 'echo third\n' >> "$wt_am/hooks/test_hooks.sh"
KC3 --in "$wt_am" -m "Merged meanwhile" >/dev/null 2>&1; echo "NO_FINDINGS" > "$T/am.rev"
echo 'echo "PENDING CI — required CI checks timed out: no CI verdict on this tree"; exit 75' > "$CK"
KC3 --in "$wt_am" --review "$T/am.rev" -m "Merged meanwhile" >/dev/null 2>&1; check $? 75 "an asked tip, its verdict owed"
b_am=$(git -C "$wt_am" symbolic-ref --short HEAD); git clone -q "$T/origin3.git" "$T/am3"
echo y > "$T/am3/rules/y.md"; git -C "$T/am3" add -A; git -C "$T/am3" commit -qm later
git -C "$T/am3" cherry-pick "origin/$b_am" >/dev/null 2>&1; git -C "$T/am3" push -q origin main ":refs/heads/$b_am"
check "$(git -C "$T/origin3.git" log -1 --format=%s main)" "Merged meanwhile" "  its pull request merged under a new sha"
: > "$RAN"; KC3 --in "$wt_am" --review "$T/am.rev" -m "Merged meanwhile" >/dev/null 2>&1
check "$(git -C "$T/origin3.git" rev-parse -q --verify "refs/heads/$b_am")|$(grep -c '^check ' "$RAN")" "|0" "  run again: the branch is not pushed anew, CI not asked"

echo "knowledge-commit: any command on main's CI list holds a launch, hooks/test_hooks.sh gone (coding-scope S6's D3)"
L4="$T/layer-ci-nohooks"; mkdir -p "$L4/.claude" "$L4/rules" "$L4/.github/ci"
cp "$L2/bootstrap.sh" "$L4/bootstrap.sh"; cp "$L2/.gitignore" "$L4/.gitignore"; cp "$L2/.claude/workflow.json" "$L4/.claude/workflow.json"
printf '# rule\n' > "$L4/rules/engineering.md"; printf 'a\n' > "$L4/values"
printf '# what CI runs\n\n  bash .github/ci/test_shim.sh  \nbash .github/ci/test_map.sh\n' > "$L4/.github/ci/line"
git -C "$L4" init -q -b main && git -C "$L4" add -A && git -C "$L4" commit -qm base
git clone -q --bare "$L4" "$T/origin4.git"; git -C "$L4" remote add origin "$T/origin4.git"; git -C "$L4" fetch -q origin
KC4() { ATLAS_LAYER="$L4" "$KC" mylayer "$@"; }
sed "s|$T/origin3.git|$T/origin4.git|" "$S/modules/wharf-runs/bin/check" > "$T/check4"; cp "$T/check4" "$S/modules/wharf-runs/bin/check"
wt_l4=$(KC4 --open vals 2>/dev/null); printf 'b\n' >> "$wt_l4/values"
KC4 --in "$wt_l4" -m "Edit values" >/dev/null 2>&1; echo "NO_FINDINGS" > "$T/l4.rev"; : > "$RAN"
out=$(CLAUDE_HOOK_NO_GITHUB=1 KC4 --in "$wt_l4" --review "$T/l4.rev" -m "Edit values" 2>&1); rc=$?
check "$rc|$(wc -c < "$RAN" | tr -d ' ')|$(git -C "$L4" log -1 --format=%s main)" "75|0|base" "offline: PENDING, no local launch"
echo "$out" | grep -qF 'CI runs `bash .github/ci/test_shim.sh`, `bash .github/ci/test_map.sh` and this host'; check $? 0 "  and names the list's commands"
echo 'echo "DONE 2/3"; echo "UNRUN bash .github/ci/test_map.sh"; exit 3' > "$CK"; : > "$RAN"
out=$(KC4 --in "$wt_l4" --review "$T/l4.rev" -m "Edit values" 2>&1); rc=$?
check "$rc|$(grep -c '^check ' "$RAN")|$(grep -c '^pr ' "$RAN")" "1|1|0" "a listed command CI did not run: no green, nothing merged"
echo "$out" | grep -qF 'CI gave no verdict on `bash .github/ci/test_map.sh`'; check $? 0 "  and names it"
echo 'echo "DONE 2/2"; echo "UNRUN ./bootstrap.sh --check"; exit 3' > "$CK"; : > "$RAN"
out=$(KC4 --in "$wt_l4" --review "$T/l4.rev" -m "Edit values" 2>&1); rc=$?
check "$rc|$(grep -o '^check\|^pr [a-z]*' "$RAN" | tr '\n' ' ')" "0|check pr ready pr merge " "CI green: the verdict first, then ready and merge"
wt_pr=$(KC4 --open words 2>/dev/null); printf '# more\n' >> "$wt_pr/rules/engineering.md"
CLAUDE_HOOK_NO_GITHUB=1 KC4 --in "$wt_pr" -m "Edit a rule" >/dev/null 2>&1; echo "NO_FINDINGS" > "$T/l4p.rev"; : > "$RAN"
out=$(CLAUDE_HOOK_NO_GITHUB=1 KC4 --in "$wt_pr" --review "$T/l4p.rev" -m "Edit a rule" 2>&1); rc=$?
check "$rc|$(git -C "$L4" log -1 --format=%s main)" "0|Edit a rule" "prose alone waits for no CI: offline it launches locally, as before"
# off4 <slug> <main's list, printf form>: main takes that list, then a reviewed edit of values launches offline
off4() {
  printf "$2" > "$L4/.github/ci/line"; git -C "$L4" add -A; git -C "$L4" commit -qm "List $1"
  local w; w=$(KC4 --open "$1" 2>/dev/null); printf '%s\n' "$1" >> "$w/values"
  CLAUDE_HOOK_NO_GITHUB=1 KC4 --in "$w" -m "Values $1" >/dev/null 2>&1; echo "NO_FINDINGS" > "$T/$1.rev"; : > "$RAN"
  out=$(CLAUDE_HOOK_NO_GITHUB=1 LC_ALL=en_US.UTF-8 KC4 --in "$w" --review "$T/$1.rev" -m "Values $1" 2>&1); rc=$?; }
off4 latin '# caf\351\nbash .github/ci/test_shim.sh\n'
check "$rc|$(git -C "$L4" log -1 --format=%s main)" "75|List latin" "a list with a byte that is no UTF-8 still holds the launch"
off4 comments '# nothing runs in CI yet\n\n'
check "$rc|$(git -C "$L4" log -1 --format=%s main)" "0|Values comments" "a list of comments alone holds nothing"
mkdir -p "$L4/hooks"; printf '#!/usr/bin/env bash\necho hooks/test_hooks.sh >> %s\n' "$RAN" > "$L4/hooks/test_hooks.sh"
off4 both 'bash .github/ci/test_shim.sh\n'
check "$rc|$(wc -c < "$RAN" | tr -d ' ')" "75|0" "hooks/test_hooks.sh there, other commands listed: offline still PENDING"
git -C "$L4" remote remove origin; off4 alone 'bash hooks/test_hooks.sh\n'
check "$rc|$(grep -c 'test_hooks' "$RAN")|$(git -C "$L4" log -1 --format=%s main)" "0|1|Values alone" "no origin, so no CI: the suite runs here and it launches locally"

# Vault --in launch runs layer-check --vault on the worktree's own me/ budget
VL="$T/vault-budget"; mkdir -p "$VL/.claude" "$VL/me"
printf '.claude/worktrees/\n' > "$VL/.gitignore"
printf '{"checkpoint": true, "main": "main", "merge": "auto", "in_place": ["memory/"], "records": []}\n' > "$VL/.claude/workflow.json"
printf 'ok\n' > "$VL/me/core.md"
git -C "$VL" init -q -b main && git -C "$VL" add -A && git -C "$VL" commit -qm base
wt_vb=$(ATLAS_VAULT="$VL" "$KC" myvault --open meover 2>/dev/null)
python3 - "$wt_vb/me/core.md" <<'PY'
import sys; open(sys.argv[1], "w").write("line\n" * 101)
PY
ATLAS_VAULT="$VL" "$KC" myvault --in "$wt_vb" -m "Over me budget" >/dev/null 2>&1   # writes review.diff
echo "NO_FINDINGS" > "$T/vb.rev"
out=$(ATLAS_VAULT="$VL" ATLAS_LAYER="$L2" "$KC" myvault --in "$wt_vb" --review "$T/vb.rev" -m "Over me budget" 2>&1); rc=$?
check "$rc" 1 "vault --in with me/ at 101 lines: refused by layer-check --vault"
echo "$out" | grep -q "FAIL me/ budget: 101/100"; check $? 0 "  names the me/ budget failure"

echo "knowledge-commit: a records-only launch passes bootstrap.sh --own-repo; every other change gets the full check (kc-records-gate)"
# The stand-in's rows: a file `cross` is a red row of another repo's, `own` a red row of this one's. --own-repo demotes the first.
L3="$T/layer-own"; ROWS="$T/rows"; mkdir -p "$L3/.claude" "$L3/docs" "$L3/rules" "$L3/routines" "$ROWS"
{ printf '#!/usr/bin/env bash\n# bootstrap.sh — a stand-in\n#   bootstrap.sh --check\n#   bootstrap.sh --check --own-repo    only this repo'"'"'s rows fail\n'
  printf 'echo "boot $* vault=${ATLAS_VAULT-}" >> "%s"\nR="%s"\n' "$RAN" "$ROWS"
  cat <<'SH'
rc=0
if [ -e "$R/cross" ]; then
  if [ "${2-}" = --own-repo ]; then echo "  --      another repo's key is missing (not this repo's row: --own-repo demoted it)"
    echo "          ok  repo-a"; echo "          !!  repo-b: KEY_X"; echo "  ok      a green row"; echo "          its detail"
  else echo "⚠ another repo's key is missing" >&2; rc=1; fi
fi
if [ -e "$R/own" ]; then echo "⚠ this repo's row is red" >&2; echo "          docs/x.md: no summary line" >&2; rc=1; fi
for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16; do echo "  ok      row $i"; done
exit $rc
SH
} > "$L3/bootstrap.sh"; chmod +x "$L3/bootstrap.sh"
printf '.claude/worktrees/\n' > "$L3/.gitignore"; echo a > "$L3/docs/a.md"; printf '# rule\n' > "$L3/rules/engineering.md"
printf '{"repos": {"home": {"github": "o/home"}}}\n' > "$L3/repos.json"; printf 'synced: 0a\nprompt\n' > "$L3/routines/r.md"
printf '{"checkpoint": true, "main": "main", "merge": "auto", "records": ["docs/"]}\n' > "$L3/.claude/workflow.json"
git -C "$L3" init -q -b main && git -C "$L3" add -A && git -C "$L3" commit -qm base
k3() { ATLAS_LAYER="$L3" "$KC" mylayer "$@"; }
boots() { grep '^boot ' "$RAN" | sed 's/ vault=.*//' | tr '\n' ';'; }
touch "$ROWS/cross"
w=$(k3 --open rec 2>/dev/null); echo b > "$w/docs/b.md"; : > "$RAN"
out=$(k3 --in "$w" -m "Docs: b" 2>&1); check $? 0 "a records branch, another repo's row red: it launches"
check "$(boots)" "boot --check --own-repo;" "  on bootstrap.sh --check --own-repo"
check "$(git -C "$L3" show main:docs/b.md 2>/dev/null)" b "  and main has it"
echo "$out" | grep -qF "another repo's key is missing (not this repo's row"; check $? 0 "  the demoted row is shown, never swallowed"
check "$(echo "$out" | grep -c 'repo-b: KEY_X')|$(echo "$out" | grep -cE 'repo-a|its detail|green row')" "1|0" "  with the detail that names it, and no green row"
touch "$ROWS/own"; w=$(k3 --open rec-own 2>/dev/null); echo c > "$w/docs/c.md"; : > "$RAN"
out=$(k3 --in "$w" -m "Docs: c" 2>&1); check $? 1 "a records branch, this repo's row red: refused"
echo "$out" | grep -qF "⚠ this repo's row is red"; check $? 0 "  and the red row is named, though more than the tail's rows follow it"
check "$(echo "$out" | grep -c 'docs/x.md: no summary line')|$(echo "$out" | grep -c 'repo-b: KEY_X')" "1|1" "  with its detail, and the demoted row's beside it"
git -C "$L3" cat-file -e main:docs/c.md 2>/dev/null; check $? 128 "  main has nothing of it"
rm "$ROWS/own"
# An awk that dies on the log (macOS's does on a byte that is no character): the rows only inform, so the launch goes on.
mkdir -p "$T/awk-dies"; printf '#!/bin/sh\ncase "$*" in *"control daemon DOWN"*) exit 2 ;; esac\nexec "%s" "$@"\n' "$(command -v awk)" > "$T/awk-dies/awk"; chmod +x "$T/awk-dies/awk"
w=$(k3 --open rec-awk 2>/dev/null); echo f > "$w/docs/f.md"
PATH="$T/awk-dies:$PATH" k3 --in "$w" -m "Docs: f" >/dev/null 2>&1; check $? 0 "a passing check whose rows awk cannot print: it launches all the same"
w=$(k3 --open code 2>/dev/null); printf '# rule two\n' > "$w/rules/engineering.md"; echo d > "$w/docs/d.md"
k3 --in "$w" -m "Rule and record" >/dev/null 2>&1; echo NO_FINDINGS > "$T/k3.rev"; : > "$RAN"
out=$(k3 --in "$w" --review "$T/k3.rev" -m "Rule and record" 2>&1); check $? 1 "a reviewed change beside a record, another repo's row red: refused"
check "$(boots)" "boot --check;" "  on the full check"
w=$(k3 --open reg 2>/dev/null); printf '{"repos": {"home": {"github": "o/home"}, "b": {"github": "o/b"}}}\n' > "$w/repos.json"; : > "$RAN"
out=$(k3 --in "$w" -m "Register b" 2>&1); check "$?|$(boots)" "1|boot --check;" "a registration alone needs no review and is no record: the full check"
w=$(k3 --open routine 2>/dev/null); printf 'synced: 0b\nprompt\n' > "$w/routines/r.md"; : > "$RAN"
out=$(k3 --in "$w" -m "Routine deployed" 2>&1); check "$?|$(boots)" "1|boot --check;" "  a routine's deploy the same"

VR="$T/vault-records"; mkdir -p "$VR/.claude" "$VR/notes"; echo a > "$VR/notes/a.md"
printf '.claude/worktrees/\n' > "$VR/.gitignore"
printf '{"checkpoint": true, "main": "main", "merge": "auto", "in_place": ["memory/"], "records": ["notes/"]}\n' > "$VR/.claude/workflow.json"
git -C "$VR" init -q -b main && git -C "$VR" add -A && git -C "$VR" commit -qm base
v3() { ATLAS_VAULT="$VR" ATLAS_LAYER="$L3" "$KC" myvault "$@"; }
w=$(v3 --open rec 2>/dev/null); echo b > "$w/notes/b.md"; : > "$RAN"
out=$(v3 --in "$w" -m "Notes: b" 2>&1); check $? 0 "the vault's records branch, another repo's row red: it launches"
check "$(grep '^boot ' "$RAN")" "boot --check --own-repo vault=$w" "  on the live layer's --own-repo rows, read against the branch"

# A bootstrap.sh from before the flag ignores the word; one naming it only below its usage does not document it either.
sed -e '/--own-repo    only/d' -e 's/ = --own-repo \]/ = --never ]/' "$L3/bootstrap.sh" > "$T/old-boot"; echo '# --check --own-repo' >> "$T/old-boot"
cp "$T/old-boot" "$L3/bootstrap.sh"; git -C "$L3" commit -qam "An older bootstrap.sh"
w=$(k3 --open old 2>/dev/null); echo e > "$w/docs/e.md"; : > "$RAN"
out=$(k3 --in "$w" -m "Docs: e" 2>&1); check "$?|$(boots)" "1|boot --check;" "a bootstrap.sh without the flag: a records branch gets the full check, and its red row refuses"
check "$(echo "$out" | grep -c 'does not take --own-repo — running its full check')" 1 "  said in one line"
w=$(v3 --open old 2>/dev/null); echo c > "$w/notes/c.md"; : > "$RAN"
out=$(v3 --in "$w" -m "Notes: c" 2>&1); check "$?|$(boots)|$(echo "$out" | grep -c 'does not take --own-repo')" "1|boot --check;|1" "  the vault's the same"
rm "$ROWS/cross"; w=$(k3 --open old 2>/dev/null); : > "$RAN"
k3 --in "$w" -m "Docs: e" >/dev/null 2>&1; check "$?|$(boots)" "0|boot --check;" "  and with every row green it launches"

echo "knowledge-commit: overlay role, review/launch road, layer-check --overlay and config_freeze (coding-scope S13)"
OV="$T/myoverlay"; mkdir -p "$OV/.claude" "$OV/settings" "$OV/organizations" "$OV/rules"
printf '#!/usr/bin/env bash\necho "ov-boot $* dead=${SHEEP_DAEMON_DEAD_WARNS-unset}" >> "%s"\n' "$RAN" > "$OV/bootstrap.sh"
chmod +x "$OV/bootstrap.sh"
printf '.claude/worktrees/\n' > "$OV/.gitignore"
printf '{"checkpoint": true, "main": "main", "merge": "auto", "records": ["TODO.md"]}\n' > "$OV/.claude/workflow.json"
printf 'k v\n' > "$OV/values"; printf 'a b\n' > "$OV/links"; printf 'pk\n' > "$OV/board-keys"
printf '{"repos": {"myoverlay": {"github": "o/myoverlay", "hosts": ["buildbox"]}, "org-repo": {"github": "other-org/x"}}, "scopes": {"open": {"repos": ["*"]}}}\n' > "$OV/repos.json"
printf '{"a": 1}\n' > "$OV/settings/accounts.json"; printf '# org\n' > "$OV/organizations/acme.md"
printf 'KEY=1\n' > "$OV/.env.example"; printf '# overlay\n' > "$OV/README.md"; printf '# todo\n' > "$OV/TODO.md"
# Deliberately include a path outside the layer's closed set and a >250-line rules/ file:
# --overlay must never judge the layer's closed set or rules/ budget (S13-from-S1).
printf 'extra\n' > "$OV/custom-data.txt"
python3 - "$OV/rules/big.md" <<'PY'
import sys; open(sys.argv[1], "w").write("line\n" * 260)
PY
git -C "$OV" init -q -b main && git -C "$OV" add -A && git -C "$OV" commit -qm base
cp "$(cfg_own regatta/overlay)" "$T/ov-marker.keep"
echo "$OV" > "$(cfg_own regatta/overlay)"

# Missing marker refuses cleanly and names the marker and REGATTA_OVERLAY; env override still opens by role or folder name
rm -f "$(cfg_own regatta/overlay)"
out=$("$KC" overlay --open missing 2>&1); rc=$?
check "$rc" 1 "overlay without marker or env override: refused"
echo "$out" | grep -qF "regatta/overlay holds no path"; check $? 0 "  names the missing marker"
echo "$out" | grep -qF "REGATTA_OVERLAY"; check $? 0 "  names REGATTA_OVERLAY"
check "$(REGATTA_OVERLAY="$OV" "$KC" overlay --open env-ov 2>/dev/null)" "$OV/.claude/worktrees/env-ov" "REGATTA_OVERLAY without marker: opens by role word 'overlay'"
check "$(ATLAS_OVERLAY="$OV" "$KC" myoverlay --open env-ov 2>/dev/null)" "$OV/.claude/worktrees/env-ov" "ATLAS_OVERLAY without marker: opens by overridden folder name"
echo "$OV" > "$(cfg_own regatta/overlay)"

# Straight form refused on workflow
"$KC" overlay -m "straight" >/dev/null 2>"$T/ov-str.err"; check $? 2 "overlay straight form: refused on workflow"
grep -qF "use --open <slug>, then --in <path> -m" "$T/ov-str.err"; check $? 0 "  points to --open/--in"

# --open accepts both the role word `overlay` and the marker's folder name `myoverlay`
wt_ov=$("$KC" overlay --open cfg-edit 2>/dev/null)
check "$wt_ov" "$OV/.claude/worktrees/cfg-edit" "--open by role word 'overlay': opens overlay worktree"
check "$("$KC" myoverlay --open cfg-edit 2>/dev/null)" "$wt_ov" "--open by marker folder name 'myoverlay': same worktree"

# Review gate holds config edits until --review is given, then launches on bootstrap.sh + layer-check --overlay
printf 'k2 v2\n' >> "$wt_ov/values"
printf 'more\n' > "$wt_ov/unlisted-extra.txt"
out=$("$KC" overlay --in "$wt_ov" -m "Values: add k2" 2>&1); rc=$?
check "$rc" 1 "overlay edit of values without --review: refused"
echo "$out" | grep -q "NOT launched — unreviewed:.*values"; check $? 0 "  names the unreviewed file"
echo "$out" | grep -qF "knowledge-commit overlay --in $wt_ov --review"; check $? 0 "  gives the rerun command"
echo "NO_FINDINGS" > "$T/ov.rev"; : > "$RAN"
out=$("$KC" overlay --in "$wt_ov" --review "$T/ov.rev" -m "Values: add k2" 2>&1); rc=$?
check "$rc" 0 "overlay edit with --review (config_freeze off): launches even with non-closed file and 260-line rules/"
grep -q "^ov-boot --check dead=1$" "$RAN"; check $? 0 "  ran overlay bootstrap.sh --check with SHEEP_DAEMON_DEAD_WARNS=1"
check "$(git -C "$OV" show main:values | grep -c '^k2 v2$')" 1 "  main has the values change"

# Mechanical repos.json registration works via the overlay role (anchored by the overlay's own owner despite a second org)
wt_reg=$("$KC" myoverlay --open reg-new 2>/dev/null)
printf '{"repos": {"myoverlay": {"github": "o/myoverlay", "hosts": ["buildbox"]}, "org-repo": {"github": "other-org/x"}, "newrepo": {"github": "o/newrepo", "hosts": ["buildbox"]}}, "scopes": {"open": {"repos": ["*"]}}}\n' > "$wt_reg/repos.json"
: > "$RAN"
out=$("$KC" myoverlay --in "$wt_reg" -m "repos.json: register newrepo" 2>&1); rc=$?
check "$rc" 0 "overlay repos.json registration under its own owner: launches without --review"
check "$(git -C "$OV" show main:repos.json | grep -c '"newrepo"')" 1 "  main has newrepo"

# config_freeze enabled on main: blocks frozen config edits (even with --review or mechanical repos.json),
# allows non-config edits and deletions, and honours S10 exemptions (attended env and trailer; refuses unattended env)
printf '{"checkpoint": true, "main": "main", "merge": "auto", "records": ["TODO.md"], "config_freeze": true}\n' > "$OV/.claude/workflow.json"
git -C "$OV" commit -qam "Enable config_freeze"

wt_frz=$("$KC" overlay --open frz-val 2>/dev/null)
printf 'k3 v3\n' >> "$wt_frz/values"
"$KC" overlay --in "$wt_frz" -m "Values: k3" >/dev/null 2>&1   # writes review.diff
echo "NO_FINDINGS" > "$T/frz.rev"
out=$("$KC" overlay --in "$wt_frz" --review "$T/frz.rev" -m "Values: k3" 2>&1); rc=$?
check "$rc" 1 "overlay with config_freeze=true: values edit refused by layer-check --overlay even with --review"
echo "$out" | grep -qF "the check failed: layer-check --overlay --base main ."; check $? 0 "  reports layer-check --overlay"
echo "$out" | grep -qF "FAIL config-freeze: values"; check $? 0 "  names the frozen path"
check "$(git -C "$OV" show main:values | grep -c '^k3 v3$')" 0 "  main was not moved"

# Mechanical repos.json addition cannot bypass config_freeze
wt_freg=$("$KC" overlay --open frz-reg 2>/dev/null)
printf '{"repos": {"myoverlay": {"github": "o/myoverlay", "hosts": ["buildbox"]}, "org-repo": {"github": "other-org/x"}, "newrepo": {"github": "o/newrepo", "hosts": ["buildbox"]}, "blocked": {"github": "o/blocked"}}, "scopes": {"open": {"repos": ["*"]}}}\n' > "$wt_freg/repos.json"
out=$("$KC" overlay --in "$wt_freg" -m "repos.json: blocked" 2>&1); rc=$?
check "$rc" 1 "overlay with config_freeze=true: mechanical repos.json addition is still refused"
echo "$out" | grep -qF "FAIL config-freeze: repos.json"; check $? 0 "  names repos.json"

# Branch cannot disable config_freeze by editing .claude/workflow.json
wt_tamper=$("$KC" overlay --open frz-tamper 2>/dev/null)
printf '{"checkpoint": true, "main": "main", "merge": "auto", "records": ["TODO.md"], "config_freeze": false}\n' > "$wt_tamper/.claude/workflow.json"
printf 'k4 v4\n' >> "$wt_tamper/values"
"$KC" overlay --in "$wt_tamper" -m "Try unfreeze" >/dev/null 2>&1
echo "NO_FINDINGS" > "$T/tamper.rev"
out=$("$KC" overlay --in "$wt_tamper" --review "$T/tamper.rev" -m "Try unfreeze" 2>&1); rc=$?
check "$rc" 1 "overlay with config_freeze=true on base: branch editing workflow.json cannot lift freeze"
echo "$out" | grep -qF "FAIL config-freeze: values"; check $? 0 "  still refuses values"

# Non-config file (record) and deletion of a frozen config file both pass under config_freeze
wt_ok=$("$KC" overlay --open frz-todo 2>/dev/null)
printf '%s\n' '- note' >> "$wt_ok/TODO.md"
out=$("$KC" overlay --in "$wt_ok" -m "TODO: note" 2>&1); rc=$?
check "$rc" 0 "overlay with config_freeze=true: non-config record change passes"
check "$(git -C "$OV" show main:TODO.md | grep -c '^- note$')" 1 "  main has the TODO change"
wt_del=$("$KC" overlay --open frz-del 2>/dev/null)
git -C "$wt_del" rm -q settings/accounts.json
"$KC" overlay --in "$wt_del" -m "Drop accounts" >/dev/null 2>&1
echo "NO_FINDINGS" > "$T/del.rev"
out=$("$KC" overlay --in "$wt_del" --review "$T/del.rev" -m "Drop accounts" 2>&1); rc=$?
check "$rc" 0 "overlay with config_freeze=true: deleting a frozen config path passes"
git -C "$OV" cat-file -e main:settings/accounts.json 2>/dev/null; check $? 128 "  main dropped settings/accounts.json"

# S10 exemption via REGATTA_CONFIG_FREEZE_EXEMPT=s10-carry: refused unattended, allowed attended
out=$(CLAUDE_UNATTENDED=dispatch REGATTA_CONFIG_FREEZE_EXEMPT=s10-carry "$KC" overlay --in "$wt_frz" --review "$T/frz.rev" -m "Values: k3" 2>&1); rc=$?
check "$rc" 1 "overlay config_freeze env exemption under CLAUDE_UNATTENDED: refused"
echo "$out" | grep -qF "never an unattended run's"; check $? 0 "  says why"
out=$(REGATTA_UNATTENDED=dispatch REGATTA_CONFIG_FREEZE_EXEMPT=s10-carry "$KC" overlay --in "$wt_frz" --review "$T/frz.rev" -m "Values: k3" 2>&1); rc=$?
check "$rc" 1 "overlay config_freeze env exemption under REGATTA_UNATTENDED: refused"
out=$(REGATTA_CONFIG_FREEZE_EXEMPT=s10-carry "$KC" overlay --in "$wt_frz" --review "$T/frz.rev" -m "Values: k3" 2>&1); rc=$?
check "$rc" 0 "overlay config_freeze attended REGATTA_CONFIG_FREEZE_EXEMPT=s10-carry: launches"
echo "$out" | grep -qF "WAIVER config-freeze (s10-carry): values"; check $? 0 "  echoes the WAIVER line"
check "$(git -C "$OV" show main:values | grep -c '^k3 v3$')" 1 "  main has k3"

# S10 exemption via commit trailer Config-Freeze-Exempt: s10-carry
wt_tr=$("$KC" overlay --open frz-trailer 2>/dev/null)
printf 'k5 v5\n' >> "$wt_tr/values"
msg_tr="$T/frz-tr.msg"; printf 'S10 carry: values\n\nConfig-Freeze-Exempt: s10-carry\n' > "$msg_tr"
"$KC" overlay --in "$wt_tr" "$msg_tr" >/dev/null 2>&1   # commits with trailer and writes review.diff
echo "NO_FINDINGS" > "$T/tr.rev"
out=$("$KC" overlay --in "$wt_tr" --review "$T/tr.rev" "$msg_tr" 2>&1); rc=$?
check "$rc" 0 "overlay config_freeze with Config-Freeze-Exempt: s10-carry trailer: launches"
echo "$out" | grep -qF "WAIVER config-freeze (s10-carry trailer): values"; check $? 0 "  echoes the trailer WAIVER"
check "$(git -C "$OV" show main:values | grep -c '^k5 v5$')" 1 "  main has k5"

# Online overlay launch with origin + .github/ci/line waits for CI and uses wharf pr
mkdir -p "$OV/.github/ci"; printf 'bash .github/ci/check-overlay.sh\n' > "$OV/.github/ci/line"
printf '{"checkpoint": true, "main": "main", "merge": "auto", "records": ["TODO.md"]}\n' > "$OV/.claude/workflow.json"
git -C "$OV" add -A && git -C "$OV" commit -qm "add ci line and lift freeze"
git clone -q --bare "$OV" "$T/origin-ov.git"; git -C "$OV" remote add origin "$T/origin-ov.git"; git -C "$OV" fetch -q origin
sed "s|$T/origin4.git|$T/origin-ov.git|" "$S/modules/wharf-runs/bin/check" > "$T/check-ov"
cp "$T/check-ov" "$S/modules/wharf-runs/bin/check"
wt_ovci=$("$KC" overlay --open ci-ov 2>/dev/null)
printf 'k6 v6\n' >> "$wt_ovci/values"
"$KC" overlay --in "$wt_ovci" -m "Values: k6" >/dev/null 2>&1
echo "NO_FINDINGS" > "$T/ovci.rev"; : > "$RAN"
out=$(CLAUDE_HOOK_NO_GITHUB=1 "$KC" overlay --in "$wt_ovci" --review "$T/ovci.rev" -m "Values: k6" 2>&1); rc=$?
check "$rc" 75 "overlay non-prose edit with CI list, offline: PENDING (75)"
echo 'echo "DONE 1/1"; exit 0' > "$CK"; : > "$RAN"
out=$("$KC" overlay --in "$wt_ovci" --review "$T/ovci.rev" -m "Values: k6" 2>&1); rc=$?
check "$rc" 0 "overlay non-prose edit with CI green: launches through pr ready and pr merge"
check "$(grep -Eo '^(check|pr [a-z]*)' "$RAN" | tr '\n' ' ')" "check pr ready pr merge " "  checked CI first, then pr ready and pr merge"

# Pre-S10 co-located checkout: when layer and overlay resolve to the same repo, both naming that repo and naming
# `overlay` retain the full layer check (ratchet, docs_freeze, nested rules/ budget) while permitting unfrozen
# transitional config edits and enforcing config_freeze; usage does not duplicate the repo name; symlinked paths
# resolving to the same repo stay co-located; with no layer configured, overlay runs --overlay.
SAME="$T/sameco"; mkdir -p "$SAME/.claude" "$SAME/rules/sub" "$SAME/docs"
printf '#!/usr/bin/env bash\nexit 0\n' > "$SAME/bootstrap.sh"; chmod +x "$SAME/bootstrap.sh"
printf '.claude/worktrees/\n' > "$SAME/.gitignore"; printf '# r\n' > "$SAME/rules/a.md"
printf 'k v\n' > "$SAME/values"; printf '# d\n' > "$SAME/docs/a.md"
printf '{"checkpoint": true, "main": "main", "merge": "auto", "records": ["docs/"], "docs_freeze": true}\n' > "$SAME/.claude/workflow.json"
git -C "$SAME" init -q -b main && git -C "$SAME" add -A && git -C "$SAME" commit -qm base
cp "$(cfg_own atlas/layer)" "$T/layer-key.keep"
printf 'sameco\n%s\n' "$SAME" > "$(cfg_own atlas/layer)"
echo "$SAME" > "$(cfg_own regatta/overlay)"
"$KC" nope -m x >/dev/null 2>"$T/same-u.err"; check $? 2 "co-located layer & overlay: unknown name refused"
grep -qF "usage: knowledge-commit <sameco|myvault|overlay>" "$T/same-u.err"; check $? 0 "  usage names the role word 'overlay' rather than duplicating 'sameco'"
wt_sl=$("$KC" sameco --open col-layer 2>/dev/null)
echo x > "$wt_sl/random.txt"
"$KC" sameco --in "$wt_sl" -m "Random via layer name" >/dev/null 2>&1
echo "NO_FINDINGS" > "$T/sl.rev"
out=$("$KC" sameco --in "$wt_sl" --review "$T/sl.rev" -m "Random via layer name" 2>&1); rc=$?
check "$rc" 1 "co-located: naming 'sameco' selects layer role (ratchet refuses random.txt)"
echo "$out" | grep -qF "FAIL ratchet: random.txt"; check $? 0 "  layer-check ratchet fired"
wt_so=$("$KC" overlay --open col-ov 2>/dev/null)
echo x > "$wt_so/random.txt"
"$KC" overlay --in "$wt_so" -m "Random via overlay role" >/dev/null 2>&1
echo "NO_FINDINGS" > "$T/so.rev"
out=$("$KC" overlay --in "$wt_so" --review "$T/so.rev" -m "Random via overlay role" 2>&1); rc=$?
check "$rc" 1 "co-located: naming 'overlay' still runs full layer-check (ratchet refuses random.txt)"
echo "$out" | grep -qF "the check failed: layer-check --base main ."; check $? 0 "  ran layer-check without --overlay"
echo "$out" | grep -qF "FAIL ratchet: random.txt"; check $? 0 "  ratchet refused random.txt"
wt_sd=$("$KC" overlay --open col-docs 2>/dev/null)
echo "blocked" > "$wt_sd/docs/new.md"
out=$("$KC" overlay --in "$wt_sd" -m "Docs: frozen" 2>&1); rc=$?
check "$rc" 1 "co-located: naming 'overlay' enforces docs_freeze on unreviewed docs/ records"
echo "$out" | grep -qF "FAIL docs-freeze: docs/new.md"; check $? 0 "  docs_freeze refused docs/new.md"
wt_sr=$("$KC" overlay --open col-rules 2>/dev/null)
mkdir -p "$wt_sr/rules/sub"
python3 - "$wt_sr/rules/sub/big.md" <<'PY'
import sys; open(sys.argv[1], "w").write("line\n" * 260)
PY
"$KC" overlay --in "$wt_sr" -m "Rules: over budget" >/dev/null 2>&1
echo "NO_FINDINGS" > "$T/sr.rev"
out=$("$KC" overlay --in "$wt_sr" --review "$T/sr.rev" -m "Rules: over budget" 2>&1); rc=$?
check "$rc" 1 "co-located: naming 'overlay' enforces nested rules/ budget"
echo "$out" | grep -qF "FAIL rules/ budget:"; check $? 0 "  rules/ budget refused rules/sub/big.md"
wt_sv=$("$KC" overlay --open col-val 2>/dev/null)
printf 'k2 v2\n' >> "$wt_sv/values"
"$KC" overlay --in "$wt_sv" -m "Values: k2" >/dev/null 2>&1
echo "NO_FINDINGS" > "$T/sv.rev"
out=$("$KC" overlay --in "$wt_sv" --review "$T/sv.rev" -m "Values: k2" 2>&1); rc=$?
check "$rc" 0 "co-located: naming 'overlay' permits unfrozen transitional config edits"
check "$(git -C "$SAME" show main:values | grep -c '^k2 v2$')" 1 "  main has k2"
# Symlinked overlay marker pointing to the same layer repo still resolves as co-located
ln -s "$SAME" "$T/sameco-link"
echo "$T/sameco-link" > "$(cfg_own regatta/overlay)"
wt_slk=$("$KC" overlay --open col-link 2>/dev/null)
echo x > "$wt_slk/random-link.txt"
"$KC" overlay --in "$wt_slk" -m "Random via symlinked overlay" >/dev/null 2>&1
echo "NO_FINDINGS" > "$T/slk.rev"
out=$("$KC" overlay --in "$wt_slk" --review "$T/slk.rev" -m "Random via symlinked overlay" 2>&1); rc=$?
check "$rc" 1 "co-located via symlinked overlay marker: still runs full layer-check"
echo "$out" | grep -qF "FAIL ratchet: random-link.txt"; check $? 0 "  ratchet fired through symlink resolution"
echo "$SAME" > "$(cfg_own regatta/overlay)"
# Co-located config_freeze enforces freeze and honours s10-carry waiver
printf '{"checkpoint": true, "main": "main", "merge": "auto", "records": ["docs/"], "docs_freeze": true, "config_freeze": true}\n' > "$SAME/.claude/workflow.json"
git -C "$SAME" commit -qam "Enable config_freeze on co-located repo"
wt_sf=$("$KC" overlay --open col-frz 2>/dev/null)
printf 'k3 v3\n' >> "$wt_sf/values"
"$KC" overlay --in "$wt_sf" -m "Values: k3" >/dev/null 2>&1
echo "NO_FINDINGS" > "$T/sf.rev"
out=$("$KC" overlay --in "$wt_sf" --review "$T/sf.rev" -m "Values: k3" 2>&1); rc=$?
check "$rc" 1 "co-located with config_freeze=true: overlay refuses values edit"
echo "$out" | grep -qF "FAIL config-freeze: values"; check $? 0 "  names frozen values"
out=$(REGATTA_CONFIG_FREEZE_EXEMPT=s10-carry "$KC" overlay --in "$wt_sf" --review "$T/sf.rev" -m "Values: k3" 2>&1); rc=$?
check "$rc" 0 "co-located with config_freeze=true: attended s10-carry exemption launches"
echo "$out" | grep -qF "WAIVER config-freeze (s10-carry): values"; check $? 0 "  echoes WAIVER line"
check "$(git -C "$SAME" show main:values | grep -c '^k3 v3$')" 1 "  main has k3"
# When no layer is configured, overlay runs --overlay (ratchet not enforced)
rm -f "$(cfg_own atlas/layer)"
wt_snl=$("$KC" overlay --open col-nolayer 2>/dev/null)
echo x > "$wt_snl/unlisted-ok.txt"
"$KC" overlay --in "$wt_snl" -m "Unlisted without layer key" >/dev/null 2>&1
echo "NO_FINDINGS" > "$T/snl.rev"
out=$("$KC" overlay --in "$wt_snl" --review "$T/snl.rev" -m "Unlisted without layer key" 2>&1); rc=$?
check "$rc" 0 "overlay with no layer configured: selects --overlay and allows non-closed file"
mv "$T/layer-key.keep" "$(cfg_own atlas/layer)"
mv "$T/ov-marker.keep" "$(cfg_own regatta/overlay)"

[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; exit 1; }
