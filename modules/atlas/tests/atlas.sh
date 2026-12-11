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
unset XDG_DATA_HOME KNOWLEDGE_NO_PUSH WEEKLY_LOG_DIR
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

echo "where the vault and the layer are (lib/atlaslib.py)"
check "$(lib 'print(atlaslib.repo("vault"))')" "$T/u/.local/share/atlas" "no overlay, no key: the vault is a plain folder in the XDG data dir"
check "$(lib 'print(atlaslib.repo("layer"))')" "None" "  the layer has no default"
check "$(ATLAS_VAULT="$T/v" lib 'print(atlaslib.repo("vault"))')" "$T/v" "ATLAS_VAULT overrides the path"
mkdir -p "$(cfg_own regatta)"; echo "$T/overlay-checkout" > "$(cfg_own regatta/overlay)"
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

echo "G19: the bulletin's Open line through the core's lookup"
OD="$T/od"; mkdir -p "$OD/r/docs"; printf '# Design\n\nStatus: open\n' > "$OD/r/docs/design.md"
out=$(echo '{"session_id":"g1"}' | MEMO_ROOT="$OD" $BU 2>"$T/g1.err"); rc=$?
check "$rc|$(echo "$out" | grep -c '^📂')|$(wc -c < "$T/g1.err" | tr -d ' ')" "0|0|0" "keel absent: exit 0, no Open line, nothing on stderr"
mkdir -p "$S/modules/keel/bin"
printf 'def open_memos(root):\n    return [{"kind": "open"}]\ndef open_counts(rows):\n    return {"post-mortem": 0, "decisions": 0, "open": len(rows)}\n' > "$S/modules/keel/bin/keel"
check "$(echo '{"session_id":"g2"}' | MEMO_ROOT="$OD" $BU | grep '^📂')" "📂 Open: 1 open doc — /keel open" "keel present beside atlas: found by common.tool, its count shown"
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

echo "knowledge-commit: the two names"
KC="$A/bin/knowledge-commit"
L="$T/layer"; mkdir -p "$L/.claude" "$L/docs" "$L/hooks"; RAN="$T/ran"
for s in hooks/test_hooks.sh bootstrap.sh; do
  printf '#!/usr/bin/env bash\necho %s >> %s\n' "$s" "$RAN" > "$L/$s"; chmod +x "$L/$s"
done
printf '.claude/worktrees/\n' > "$L/.gitignore"; echo a > "$L/docs/a.md"
printf '{"checkpoint": true, "main": "main", "merge": "auto", "records": ["docs/"]}\n' > "$L/.claude/workflow.json"
git -C "$L" init -q -b main && git -C "$L" add -A && git -C "$L" commit -qm base
"$KC" elsewhere -m x >/dev/null 2>"$T/u.err"; check $? 2 "a name that is neither repo: refused"
grep -q "usage: knowledge-commit <mylayer|myvault>" "$T/u.err"; check $? 0 "  the usage names the configured two"
"$KC" ../mylayer -m x >/dev/null 2>&1; check $? 2 "  a path trick: refused"
wt=$("$KC" mylayer --open probe 2>/dev/null); check "$wt" "$L/.claude/worktrees/probe" "--open by the configured name: the layer's worktree"
check "$("$KC" layer --open probe 2>/dev/null)" "$wt" "  the role word reaches the same repo"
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
PO="$T/push-origin.git"; git init -q --bare -b main "$PO"
X="$T/push-x"; Y="$T/push-y"; git clone -q "$PO" "$X" 2>/dev/null
echo a > "$X/a.md"; git -C "$X" add a.md; git -C "$X" commit -q -m a; git -C "$X" push -q origin main
git clone -q "$PO" "$Y"; echo x > "$X/x.md"; git -C "$X" add x.md; git -C "$X" commit -q -m x
cat > "$X/.git/hooks/pre-push" <<SH
#!/bin/sh
echo x >> "$T/push-tries"
[ -n "\$PUSH_ALWAYS_REFUSE" ] && exit 1
[ -e "$T/push-raced" ] && exit 0
: > "$T/push-raced"
cd "$Y" && unset GIT_DIR GIT_WORK_TREE && echo y > y.md && git add y.md && git commit -q -m y && git push -q origin main
exit 1
SH
chmod +x "$X/.git/hooks/pre-push"
pm() { python3 - "$A/hooks" "$X" <<'PY'
import sys, pathlib
sys.path.insert(0, sys.argv[1]); import vault_commit
print(vault_commit.push_main(pathlib.Path(sys.argv[2])))
PY
}
check "$(pm)" "None" "refused once while the other Mac landed: retried, no note"
check "$(wc -l < "$T/push-tries" | tr -d ' ')" 2 "  two pushes tried"
check "$(git -C "$PO" log --format=%s main | tr '\n' ' ')" "x y a " "  origin holds both Macs' commits, this one rebased on top"
check "$(git -C "$X" status -sb | head -1)" "## main...origin/main" "  and this main is level with origin"
echo z > "$X/z.md"; git -C "$X" add z.md; git -C "$X" commit -q -m z
rm -f "$T/push-tries"
check "$(PUSH_ALWAYS_REFUSE=1 pm)" "push-x: push of main refused — see the repo's pre-push" "refused with origin unmoved: one push, one note, no retry"
check "$(wc -l < "$T/push-tries" | tr -d ' ')" 1 "  one push tried"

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

[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; exit 1; }
