#!/usr/bin/env bash
# Tests for bin/finish-stuck-rebase — a scratch repo left mid-rebase of main the way the vault was
# (2026-10-10): the first pick committed, three to go, records written in place meanwhile.
#   bash modules/wharf/tests/test_finish_stuck_rebase.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/ (B6)
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t TMPDIR="$T"

# stuck <dir> [<file>]: main = base + four picks appending to <file> (default bulletin.md); onto =
# base + a log line; HEAD = onto + pick 1, detached, rebase-merge naming picks 2-4; log.md written
# in place since. The caller then edits <file> in place.
stuck() {
  local R="$1" F="${2:-bulletin.md}"
  git init -q -b main "$R"
  printf 'top\n\n\n\nbottom\n' > "$R/$F"; echo log > "$R/log.md"
  git -C "$R" add -A; git -C "$R" commit -qm base
  local p
  for p in 1 2 3 4; do
    printf 'pick %s\n' "$p" >> "$R/$F"; git -C "$R" commit -qam "Vault: $F (pick $p)"
  done
  git -C "$R" branch onto main~4
  git -C "$R" checkout -q onto; echo "upstream" >> "$R/log.md"; git -C "$R" commit -qam upstream
  git -C "$R" checkout -q --detach onto
  git -C "$R" cherry-pick main~3 >/dev/null
  local G; G=$(git -C "$R" rev-parse --absolute-git-dir); mkdir -p "$G/rebase-merge"
  echo refs/heads/main > "$G/rebase-merge/head-name"; git -C "$R" rev-parse main > "$G/rebase-merge/orig-head"
  for p in 2 1 0; do echo "pick $(git -C "$R" rev-parse "main~$p") # Vault: $F" >> "$G/rebase-merge/git-rebase-todo"; done
  echo "in place" >> "$R/log.md"
}
state() { [ -d "$(git -C "$1" rev-parse --absolute-git-dir)/rebase-merge" ] && echo left || echo gone; }

# The tool needs git 2.40 (merge-tree --write-tree --merge-base). On an older one every case below
# fails in a way that names nothing (`fatal: ref HEAD is not a symbolic ref`, a 2016 runner Mac's
# git on macOS 12, 2026-10-28), so the suite says it once and fails: never a skip.
gv=$(git --version)
if printf '%s\n' "$gv" | grep -qE '^git version (1\.|2\.([0-9]|[1-3][0-9])\.)'; then
  echo "  FAIL $gv here: finish-stuck-rebase needs git 2.40 or newer (merge-tree --write-tree --merge-base) — put a newer git first on this PATH"  # cq: git-floor the suite names the floor it needs
  echo "1 finish-stuck-rebase test(s) failed"; exit 1
fi

echo "an older git (a stand-in that says 2.37.1): refused at once, nothing changed"
R="$T/oldgit"; stuck "$R"; old=$(git -C "$R" rev-parse main); head=$(git -C "$R" rev-parse HEAD)
mkdir -p "$T/oldgit-bin"; real=$(command -v git)
printf '#!/bin/sh\n[ "$1" = --version ] && { echo "git version 2.37.1 (Apple Git-137.1)"; exit 0; }\nexec "%s" "$@"\n' "$real" > "$T/oldgit-bin/git"
chmod +x "$T/oldgit-bin/git"
out=$(PATH="$T/oldgit-bin:$PATH" "$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 1 "exits 1, as every refusal"
check "$(echo "$out" | grep -c 'needs git 2.40 or newer .* this is git version 2.37.1 .* stopped, nothing changed')" "1" "  names the floor and this git"
check "$(git -C "$R" rev-parse main)" "$old" "  main where it was"
check "$(git -C "$R" rev-parse HEAD)" "$head" "  HEAD where it was"
check "$(state "$R")" "left" "  the rebase state left"

echo "the real shape: bulletin.md appended in place after the same line the picks append to"
R="$T/ok"; stuck "$R"; old=$(git -C "$R" rev-parse main)
echo "a post written in place" >> "$R/bulletin.md"
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 0 "exits 0 (a union merge for the append-only records)"
check "$(git -C "$R" symbolic-ref HEAD)" "refs/heads/main" "  HEAD is on main again"
check "$(state "$R")" "gone" "  the rebase state is gone"
check "$(git -C "$R" log --format=%s main | head -5 | tr '\n' '|')" "Vault: bulletin.md (pick 4)|Vault: bulletin.md (pick 3)|Vault: bulletin.md (pick 2)|Vault: bulletin.md (pick 1)|upstream|" "  main: the four picks on top of upstream"
check "$(git -C "$R" show main:bulletin.md | grep -c '^pick')" "4" "  every pick's line is on main"
check "$(grep -c '^pick' "$R/bulletin.md")" "4" "  …and on disk"
check "$(grep -c '^a post written in place$' "$R/bulletin.md")" "1" "  the post written in place stays"
check "$(tail -1 "$R/log.md")" "in place" "  a file the picks never touched is not rewritten"
check "$(git -C "$R" status --short | sort | tr '\n' '|')" " M bulletin.md| M log.md|" "  both show as uncommitted, nothing staged"
check "$(git -C "$R" merge-base --is-ancestor "$old" main && echo kept || echo rewritten)" "rewritten" "  main moved off the old tip"

echo "a path with a space"
R="$T/space"; stuck "$R" "a b.md"
# -i.bak, then the backup removed: BSD sed wants `-i ''` and GNU sed reads that '' as the script,
# so this is the one spelling both take (regatta's CI runs on ubuntu since B6 moved the suite).
sed -i.bak '1s/^top$/top, written in place/' "$R/a b.md" && rm -f "$R/a b.md.bak"
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 0 "exits 0"
check "$(grep -c '^pick' "$R/a b.md")" "4" "  every pick's line on disk"
check "$(head -1 "$R/a b.md")" "top, written in place" "  the in-place edit stays"
check "$(git -C "$R" status --short --untracked-files=all | grep -c '??')" "0" "  no stray files"

echo "an in-place edit that overlaps a replayed line, in a file that is no append-only record: stopped, nothing changed"
R="$T/clash"; stuck "$R" notes.md; old=$(git -C "$R" rev-parse main); head=$(git -C "$R" rev-parse HEAD)
echo "pick 2, edited in place" >> "$R/notes.md"
before=$(cat "$R/notes.md")
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 1 "exits 1"
check "$(echo "$out" | grep -c 'stopped, nothing changed')" "1" "  says it changed nothing"
check "$(git -C "$R" rev-parse main)" "$old" "  main where it was"
check "$(git -C "$R" rev-parse HEAD)" "$head" "  HEAD where it was"
check "$(state "$R")" "left" "  the rebase state left for a person"
check "$(cat "$R/notes.md")" "$before" "  the live file untouched"

# stuck_upstream <dir> <file>...: upstream appended to every <file> too, and the hand-resolved pick 1
# put its line before upstream's, so pick 2 conflicts in the replay itself (the other Mac's vault,
# 2026-10-15). With NUL=1 the first file's pick 2 line carries a NUL byte, so git calls it binary.
stuck_upstream() {
  local R="$1" F p G
  shift
  git init -q -b main "$R"
  for F in "$@"; do printf 'top\n\nbottom\n' > "$R/$F"; done; git -C "$R" add -A; git -C "$R" commit -qm base
  for p in 1 2 3; do
    for F in "$@"; do printf 'pick %s\n' "$p" >> "$R/$F"; done
    [ "${NUL:-0}" = 1 ] && [ "$p" = 2 ] && printf '\0' >> "$R/$1"
    git -C "$R" commit -qam "Vault: $* (pick $p)"
  done
  git -C "$R" checkout -q --detach main~3
  for F in "$@"; do echo upstream >> "$R/$F"; done; git -C "$R" commit -qam upstream
  for F in "$@"; do printf 'top\n\nbottom\npick 1\nupstream\n' > "$R/$F"; done; git -C "$R" commit -qam "Vault: $* (pick 1)"
  G=$(git -C "$R" rev-parse --absolute-git-dir); mkdir -p "$G/rebase-merge"
  echo refs/heads/main > "$G/rebase-merge/head-name"; git -C "$R" rev-parse main > "$G/rebase-merge/orig-head"
  for p in 1 0; do echo "pick $(git -C "$R" rev-parse "main~$p") # Vault: $*" >> "$G/rebase-merge/git-rebase-todo"; done
}

echo "a pick that conflicts in the replay, in bulletin.md only: union-merged"
R="$T/replay"; stuck_upstream "$R" bulletin.md
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 0 "exits 0"
check "$(echo "$out" | grep -c '^union-merged .*bulletin.md')" "1" "  says which pick it union-merged"
check "$(state "$R")" "gone" "  the rebase state is gone"
check "$(git -C "$R" show main:bulletin.md | grep -cE '^(pick [123]|upstream)$')" "4" "  every pick's line and upstream's are on main"
check "$(git -C "$R" show main:bulletin.md | grep -c '^[<=>]\{7\}')" "0" "  no conflict markers"

echo "a pick that conflicts in the replay, in a file that is no append-only record: stopped, nothing changed"
R="$T/replay-clash"; stuck_upstream "$R" notes.md; old=$(git -C "$R" rev-parse main); head=$(git -C "$R" rev-parse HEAD)
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 1 "exits 1"
check "$(echo "$out" | grep -c 'in notes.md — stopped, nothing changed')" "1" "  names the file, says it changed nothing"
check "$(git -C "$R" rev-parse main)" "$old" "  main where it was"
check "$(git -C "$R" rev-parse HEAD)" "$head" "  HEAD where it was"
check "$(state "$R")" "left" "  the rebase state left for a person"

echo "a pick that conflicts in bulletin.md AND in a file that is no append-only record: stopped, nothing changed"
R="$T/replay-both"; stuck_upstream "$R" bulletin.md notes.md; old=$(git -C "$R" rev-parse main); head=$(git -C "$R" rev-parse HEAD)
st=$(git -C "$R" status --short)
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 1 "exits 1"
check "$(echo "$out" | grep -c 'in notes.md — stopped, nothing changed')" "1" "  names the non-union file"
check "$(git -C "$R" rev-parse main)" "$old" "  main where it was"
check "$(git -C "$R" rev-parse HEAD)" "$head" "  HEAD where it was"
check "$(state "$R")" "left" "  the rebase state left for a person"
check "$(git -C "$R" status --short)" "$st" "  the working tree as it was"

echo "a pick that conflicts in bulletin.md, which holds a NUL byte (binary): stopped, nothing changed"
R="$T/replay-bin"; NUL=1 stuck_upstream "$R" bulletin.md; old=$(git -C "$R" rev-parse main); head=$(git -C "$R" rev-parse HEAD)
st=$(git -C "$R" status --short)
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 1 "exits 1"
check "$(echo "$out" | grep -c 'in bulletin.md: union merge failed — stopped, nothing changed')" "1" "  says the union merge failed, nothing changed"
check "$(git -C "$R" rev-parse main)" "$old" "  main where it was"
check "$(git -C "$R" rev-parse HEAD)" "$head" "  HEAD where it was"
check "$(state "$R")" "left" "  the rebase state left for a person"
check "$(git -C "$R" status --short)" "$st" "  the working tree as it was"

echo "a pick that adds a file in a folder the live tree lacks (memory/books/ on the other Mac, 2026-10-16)"
R="$T/newdir"; stuck "$R"; G=$(git -C "$R" rev-parse --absolute-git-dir)
blob=$(echo "a new memory" | git -C "$R" hash-object -w --stdin)
idx="$T/newdir.index"; GIT_INDEX_FILE="$idx" git -C "$R" read-tree main
GIT_INDEX_FILE="$idx" git -C "$R" update-index --add --cacheinfo "100644,$blob,books/new.md"
c=$(git -C "$R" commit-tree "$(GIT_INDEX_FILE="$idx" git -C "$R" write-tree)" -p main -m "Vault: memory (books)")
git -C "$R" update-ref refs/heads/main "$c"; echo "$c" > "$G/rebase-merge/orig-head"; echo "pick $c # books" >> "$G/rebase-merge/git-rebase-todo"
check "$([ -e "$R/books" ] && echo there || echo absent)" "absent" "  books/ not on disk before the run"
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 0 "exits 0"
check "$(state "$R")" "gone" "  the rebase state is gone"
check "$(cat "$R/books/new.md" 2>/dev/null)" "a new memory" "  the new file is on disk in its new folder"

check "$(echo "$out" | grep -c 'failed after main moved')" "0" "  the after-move trap stays silent on a good run"

echo "a file standing where the new folder goes: stopped before main moves"
R="$T/fileparent"; stuck "$R"; G=$(git -C "$R" rev-parse --absolute-git-dir)
blob=$(echo "a new memory" | git -C "$R" hash-object -w --stdin)
idx="$T/fileparent.index"; GIT_INDEX_FILE="$idx" git -C "$R" read-tree main
GIT_INDEX_FILE="$idx" git -C "$R" update-index --add --cacheinfo "100644,$blob,books/new.md"
c=$(git -C "$R" commit-tree "$(GIT_INDEX_FILE="$idx" git -C "$R" write-tree)" -p main -m "Vault: memory (books)")
git -C "$R" update-ref refs/heads/main "$c"; echo "$c" > "$G/rebase-merge/orig-head"; echo "pick $c # books" >> "$G/rebase-merge/git-rebase-todo"
echo x > "$R/books"
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 1 "exits 1"
check "$(echo "$out" | grep -c 'books is a file in the live tree — stopped, nothing changed')" "1" "  says why, nothing changed"
check "$(git -C "$R" rev-parse main)" "$c" "  main where it was"
check "$(state "$R")" "left" "  the rebase state left"

echo "a todo with more than picks: stopped, nothing changed"
R="$T/verbs"; stuck "$R"; echo "exec true" >> "$(git -C "$R" rev-parse --absolute-git-dir)/rebase-merge/git-rebase-todo"
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 1 "exits 1"
check "$(state "$R")" "left" "  the rebase state left"

echo "an autostash inside the rebase (vault_commit's rebase --autostash): stored, never dropped"
R="$T/autostash"; stuck "$R"; a=$(git -C "$R" stash create)
echo "$a" > "$(git -C "$R" rev-parse --absolute-git-dir)/rebase-merge/autostash"
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 0 "exits 0"
check "$(state "$R")" "gone" "  the rebase state is gone"
check "$(git -C "$R" stash list --format=%H | head -1)" "$a" "  the autostash is the stash's top entry"
check "$(echo "$out" | grep -c "autostash is kept in the stash as $(git -C "$R" rev-parse --short "$a")")" "1" "  and the tool names it"

echo "a rebase that died after making its autostash (the folder holds it alone): stored, the state removed"
R="$T/half"; git init -q -b main "$R"; echo a > "$R/a.md"; git -C "$R" add a.md; git -C "$R" commit -qm base
echo dirty > "$R/a.md"; a=$(git -C "$R" stash create); HG=$(git -C "$R" rev-parse --absolute-git-dir)
mkdir -p "$HG/rebase-merge"; echo "$a" > "$HG/rebase-merge/autostash"
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 0 "exits 0"
check "$(state "$R")" "gone" "  the rebase state is gone"
check "$(git -C "$R" stash list --format=%H | head -1)" "$a" "  the autostash is the stash's top entry"
check "$(echo "$out" | grep -c 'never started')" "1" "  says the rebase never started"
check "$(cat "$R/a.md")" "dirty" "  the tree untouched"
check "$(echo "$out" | grep -c 'the tree still holds those changes')" "1" "  and that the tree still holds the change, so the entry is a copy to drop"

echo "the same, on a path whose name starts ':' and a tree reset since: read literally, the entry is the only copy"
R="$T/half-colon"; git init -q -b main "$R"; echo a > "$R/:a.md"; git -C "$R" --literal-pathspecs add -- :a.md; git -C "$R" commit -qm base
echo dirty > "$R/:a.md"; a=$(git -C "$R" stash create); git -C "$R" reset -q --hard; HG=$(git -C "$R" rev-parse --absolute-git-dir)
mkdir -p "$HG/rebase-merge"; echo "$a" > "$HG/rebase-merge/autostash"
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 0 "exits 0"
check "$(echo "$out" | grep -c 'the tree still holds those changes')|$(echo "$out" | grep -c "git stash show -p $a, apply it")" "0|1" \
  "  never says the tree holds the change: it says to apply the entry"

echo "the autostash cannot be stored after main moved: said so, never an abort"
R="$T/nostore"; stuck "$R"; a=$(git -C "$R" stash create); NG=$(git -C "$R" rev-parse --absolute-git-dir)
echo "$a" > "$NG/rebase-merge/autostash"; mkdir -p "$NG/refs"; : > "$NG/refs/stash.lock"
out=$("$B/finish-stuck-rebase" "$R" 2>&1); check "$?" 1 "exits 1"
check "$(echo "$out" | grep -c 'main moved to .* never git rebase --abort')" "1" "  names main's move and the steps left"
check "$(test -f "$NG/rebase-merge/autostash" && echo kept)" "kept" "  the autostash stays in the state"
rm -f "$NG/refs/stash.lock"

echo "a host whose git address names a confidential scope: the replay's committer is the core's stand-in (scope-host-names)"
SC="$T/standin-cfg"; mkdir -p "$SC"; (cd "$B/../../.." && pwd) > "$SC/home"
printf '{"scopes": {"qz-sealed": {"confidential": true, "repos": []}}}\n' > "$SC/reg.json"; echo '{"scopes":' > "$SC/torn.json"
sealed() { local at=qz-sealed.test; REGATTA_CONFIG="$SC" CLAUDE_REPOS_JSON="$SC/$1.json" GIT_COMMITTER_EMAIL="t@$at" "$B/finish-stuck-rebase" "$R" 2>&1; }
R="$T/standin"; stuck "$R"; was=$(git -C "$R" rev-parse main)
out=$(sealed torn); check "$? $(state "$R") $(git -C "$R" rev-parse main)" "1 left $was" "a torn scope registry: stopped, nothing changed"
out=$(sealed reg); check "$? $(state "$R")" "0 gone" "exits 0"
check "$(git -C "$R" log -3 --format='%an %ae %cn %ce' main | sort -u)" "t t@t node node@node" "  each pick keeps its author, its committer names no scope"

echo "no rebase in progress: nothing to do"
R="$T/none"; git init -q -b main "$R"; git -C "$R" commit -q --allow-empty -m one
check "$("$B/finish-stuck-rebase" "$R" | grep -c 'nothing to do')" "1" "says so, exits 0"

[ "$fails" -eq 0 ] && echo "all finish-stuck-rebase tests passed" || { echo "$fails finish-stuck-rebase test(s) failed"; exit 1; }
