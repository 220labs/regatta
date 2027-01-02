#!/usr/bin/env bash
# scope-pass's suite, and weekly-run's --scope (knowledge-layers S5): one scope's pass under a scratch
# HOME, config dir, registry and vault, every name made up. `node` is confidential (anchor
# node-knowledge, repo `sec`, its word list naming PLUMWORD), `pub` open (anchor pub-knowledge, repo
# `open`), `bare` an anchor with no `records` (none needed: a pull request lands the dream), `np` one
# whose in_place lacks dreams/, `ne` one that has dreams/ but not evolve/ (evolve where refuses it), `sealq` its confidential twin, `ghost` an anchor not cloned. where says what
# the pass reads and when it may not run; check holds a confidential scope's repos, paths and words;
# listing counts
# the files each of its repos has or had here, and an open repo's main, in the one layout it reads; record (Evolve S2) puts the dream
# on the anchor's records branch, pushed with a ready pull request (SCOPE_PASS_PR stands in for GitHub), and the draft — its heading made
# export-safe, scanned, judged, its SHA-256 the receipt — as the vault's inbox file, or holds it back
# inside the anchor; proof
# says which; weekly-run --scope runs it with a stand-in session. No network, no `claude`, no real
# repo touched (knowledge-commit and account are stand-ins).
#   bash modules/aurora/tests/scope-pass.sh
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
D="$(cd "$(dirname "$0")/.." && pwd -P)"
S="$D/bin/scope-pass"; W="$D/bin/weekly-run"
T="$(mktemp -d)" && [ -n "$T" ] && T="$(cd "$T" && pwd -P)" || exit 2
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap '[ -n "${KEEP:-}" ] || rm -rf "$T"' EXIT; [ -n "${KEEP:-}" ] && echo "scratch $T"
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(ATLAS[A-Za-z0-9_]*\)=.*/\1/p; s/^\(WEEKLY[A-Za-z0-9_]*\)=.*/\1/p; s/^\(GATE_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(ACCOUNT[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset TENANTS_FILE CLOCK_CANARY_DIR DRAIN_HOST SECRETS_DIR SSH_CONNECTION
export HOME="$T/u" REGATTA_CONFIG="$T/config" ACCOUNTS_FILE="$T/no-accounts.json" CLAUDE_REPOS_JSON="$T/repos.json" \
       WEEKLY_LOG_DIR="$T/logs" SCOPE_PASS_COMMIT="$T/kc" SCOPE_PASS_PR="$T/pr" \
       GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid
unset AURORA_SECTIONS AURORA_TODAY AURORA_HOUR
fails=0
# local check(): prints two-space ok and multi-line got/want (kept as variant of suite.sh)
check() {
  broke check "$@" && { fails=$((fails+1)); return; }
  if [ "$1" = "$2" ]; then echo "  ok  $3"; else echo "  FAIL $3"; echo "       got:  $1"; echo "       want: $2"; fails=$((fails + 1)); fi
}
P="$T/u/projects"; V="$T/vault"; day=$(date +%F)
mkdir -p "$(cfg_own atlas)" "$(cfg_own aurora)" "$P/sec/docs" "$P/open" "$T/u/.claude/projects"
# the weekly jobs run on this host (weekly-run's host rule: aurora/host; no scope here names a yard)
python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$D/../regatta/hooks" > "$(cfg_own aurora/host)"
printf 'vlt\n%s\n' "$V" > "$(cfg_own atlas/vault)"
newrepo() {  # newrepo <dir> <in_place json or ""> [records json] — a git repo on main, its workflow committed
  mkdir -p "$1"; git -C "$1" init -q -b main
  [ -n "$2" ] && { mkdir -p "$1/.claude"; printf '{"checkpoint": true, "main": "main", "in_place": %s, "records": %s}\n' "$2" "${3:-[]}" > "$1/.claude/workflow.json"; }
  git -C "$1" add -A; git -C "$1" commit -q --allow-empty -m init
}
newrepo "$V" '["inbox/", "dreams/", "log.md"]'
newrepo "$P/node-knowledge" '["memory/", "dreams/", "evolve/"]' '["dreams/"]'
newrepo "$P/pub-knowledge" ""
newrepo "$P/sec" ""   # listed, with no file: the file rule finds nothing in the cases on names
newrepo "$P/bare-anchor" '["memory/", "dreams/", "evolve/"]'
newrepo "$P/ne-knowledge" '["memory/", "dreams/"]'
newrepo "$P/sealq-knowledge" '["memory/", "dreams/"]'
newrepo "$P/nw-knowledge" '["dreams/"]' '["dreams/"]'
newrepo "$P/np-knowledge" '["memory/"]' '["dreams/"]'
host=$(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$D/../regatta/hooks")
rb="claude/$host/$day-scope-pass"; mark="confidential:$(printf node | shasum -a 256 | cut -c1-8)"
unrecord() {  # unrecord <anchor> — today's records branch gone, here and on its origin (a scratch one)
  git -C "$1" update-ref -d "refs/heads/$rb"
  [ "$1" = "$P/node-knowledge" ] && git -C "$T/node-origin.git" update-ref -d "refs/heads/$rb"
  git -C "$1" update-ref -d "refs/remotes/origin/$rb" 2>/dev/null; true
}
unlanded() {   # node's pass of today taken off its main, here and on its origin: the week has none once unrecord ran too
  local a="$P/node-knowledge"
  git -C "$a" rm -qr --ignore-unmatch "dreams/$day.md" "dreams/$day-receipt.json"; git -C "$a" commit -q --allow-empty -m "no pass this week"
  git -C "$T/node-origin.git" fetch -q "$a" +main:main; git -C "$a" fetch -q origin main
}
evolve_half() {   # evolve_half <anchor> <day> <scope label> <cycle> — Evolve's receipt on that day's records branch, as evolve record leaves it
  local a=$1 b="claude/$host/$2-scope-pass" ix="$T/half.index" o
  printf '{"receipt": "complete", "scope": "%s", "cycle": "%s", "day": "%s"}\n' "$3" "$4" "$2" > "$T/half.json"
  o=$(git -C "$a" hash-object -w "$T/half.json"); rm -f "$ix"
  GIT_INDEX_FILE="$ix" git -C "$a" read-tree "$b"; GIT_INDEX_FILE="$ix" git -C "$a" update-index --add --cacheinfo "100644,$o,evolve/$2-receipt.json"
  o=$(GIT_INDEX_FILE="$ix" git -C "$a" write-tree); o=$(git -C "$a" commit-tree "$o" -p "$b" -m "Evolve: $3 $2")
  git -C "$a" update-ref "refs/heads/$b" "$o"
  if git -C "$a" remote get-url origin > /dev/null 2>&1; then
    git -C "$(git -C "$a" remote get-url origin)" fetch -q "$a" "+$b:$b"; git -C "$a" fetch -q origin "+$b:refs/remotes/origin/$b"
  fi
}
week=$(date +%G-W%V)
mkdir -p "$P/node-knowledge/memory/sec" "$P/node-knowledge/dreams" "$P/pub-knowledge/dreams" "$V/memory/open"
printf '# the node'"'"'s own names\nPLUMWORD\n# reserved line\nPlum Orchard\nre:TKT-[0-9]+  # every ticket id\n\n' > "$P/node-knowledge/.claude/words.txt"
git -C "$P/node-knowledge" add -A; git -C "$P/node-knowledge" commit -qm words
printf 'SEALWORD\n' > "$P/sealq-knowledge/.claude/words.txt"; git -C "$P/sealq-knowledge" add -A; git -C "$P/sealq-knowledge" commit -qm words
cat > "$CLAUDE_REPOS_JSON" <<'EOF'
{"repos": {"node-knowledge": {}, "sec": {}, "pub-knowledge": {}, "open": {}, "bare-anchor": {}, "ghost-knowledge": {}, "nw-knowledge": {}, "np-knowledge": {}, "ne-knowledge": {}, "sealq-knowledge": {}},
 "scopes": {"node": {"file": "n", "repos": ["node-knowledge", "sec"], "confidential": true},
            "pub": {"file": "p", "repos": ["pub-knowledge", "open"]},
            "bare": {"file": "b", "repos": ["bare-anchor"]},
            "ghost": {"file": "g", "repos": ["ghost-knowledge"]},
            "nw": {"file": "w", "repos": ["nw-knowledge"], "confidential": true},
            "np": {"file": "q", "repos": ["np-knowledge"]},
            "ne": {"file": "e", "repos": ["ne-knowledge"]},
            "sealq": {"file": "z", "repos": ["sealq-knowledge"], "confidential": true},
            "globby": {"file": "x", "repos": ["sec*"], "confidential": true},
            "seat": {"file": "s", "repos": ["node-knowledge"], "confidential": true, "login": "seat-login"}}}
EOF
# knowledge-commit's stand-in: `<name> -m <msg> <paths…>` from the vault, the straight form without the push
cat > "$T/kc" <<'EOF'
#!/bin/sh
echo "$@" >> "$(dirname "$0")/kc.log"
shift; m="$2"; shift 2
git add -- "$@" && git commit -qm "$m" -- "$@"
EOF
chmod +x "$T/kc"
# GitHub's stand-in for the records branch's pull request: `open|find <anchor> <branch> <main>`; `open`
# readies it, `find` answers what $T/pr.state says (ready unless the case writes another word)
cat > "$T/pr" <<'EOF'
#!/bin/sh
echo "$*" >> "$(dirname "$0")/pr.log"
[ $# = 4 ] || { echo "pr stand-in: want <verb> <anchor> <branch> <main>, got $*" >&2; exit 2; }
case "$1" in
  open) echo "ready https://example.invalid/pr/1" ;;
  find) st=$(cat "$(dirname "$0")/pr.state" 2>/dev/null || echo ready); echo "$st https://example.invalid/pr/1" ;;
  *) echo "pr stand-in: unknown verb $1" >&2; exit 2 ;;
esac
EOF
chmod +x "$T/pr"
wh() { "$S" where "$1" 2>&1 | sed -n "s/^$2 //p"; }

echo "where"
check "$(wh node ready) $(wh node confidential) $(wh node anchor)" "yes yes $P/node-knowledge" "a confidential scope with its anchor here: ready, from the anchor"
check "$(wh node inbox) $(wh node dream)" "$V/inbox/upstream/node.md $P/node-knowledge/dreams/$day.md" "  the inbox file in the vault, the dream in the anchor"
check "$(wh node draft)" "$P/node-knowledge/dreams/$day-upstream.md" "  the draft beside the dream, never in the vault (its SessionEnd hook pushes in_place dirt)"
check "$(wh node memory) $(wh node words) $(wh node members)" "$P/node-knowledge/memory $P/node-knowledge/.claude/words.txt node-knowledge sec" \
  "  its memory in the node, its word list, its members"
check "$(wh pub confidential) $(wh pub memory) $(wh pub words) $(wh pub login)" "no $V/memory/open none none" "an open scope: its members' memory in the vault"
# two open repos of one folder name have a vault folder each, by atlas's rule, beside the one they shared before
printf '{"repos": {"pub-knowledge": {}, "x/film": {}, "oss/film": {}}, "scopes": {"pub": {"repos": ["pub-knowledge", "x/film"]}}}' > "$T/twin-repos.json"
mkdir -p "$V/memory/x-film" "$V/memory/oss-film" "$V/memory/film"
check "$(CLAUDE_REPOS_JSON="$T/twin-repos.json" wh pub memory | tr '\n' ' ')" "$V/memory/x-film $V/memory/film " "  a member that shares its folder name: its own folder and the shared one, never its twin's"
printf '{"repos": {"pub-knowledge": {}, "x/film": {}, "oss/film": {}, ".": {}}, "scopes": {"pub": {"repos": ["pub-knowledge", "x/film", "oss/film", "."]}}}' > "$T/twin-repos.json"
out=$(CLAUDE_REPOS_JSON="$T/twin-repos.json" wh pub memory | tr '\n' ' ')
check "$(echo "$out" | tr ' ' '\n' | grep -c "/memory/x-film$")|$(echo "$out" | tr ' ' '\n' | grep -c "/memory/oss-film$")|$(echo "$out" | tr ' ' '\n' | grep -c "/memory/film$")" "1|1|1" "  a key atlas cannot judge costs the other members nothing, and no folder is listed twice"
mkdir -p "$T/no-atlas"; cat > "$T/no-atlas/run.py" <<'PY'
import importlib.machinery, importlib.util, pathlib, sys
ld = importlib.machinery.SourceFileLoader("sp", sys.argv[1])
sp = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(sp)
sp.common.tool = lambda name: None
print(*sp.vault_memory(pathlib.Path("/v"), ["x/film"], {}, {}))
PY
out=$(python3 -B "$T/no-atlas/run.py" "$S" 2>"$T/no-atlas/err"); check "$out|$(grep -c 'read by its folder name' "$T/no-atlas/err")" "/v/memory/film|1" "  without atlas: the folder name, and one line says so"
rm -rf "$V/memory/x-film" "$V/memory/oss-film" "$V/memory/film"
check "$(wh pub ready)" "yes" "  no workflow.json in the anchor: nothing denies the record"
"$S" where bare >/dev/null 2>&1; check "$? $(wh bare ready)" "0 yes" "an anchor with no records list: ready (a pull request lands the dream, not autofinish)"
"$S" where np >/dev/null 2>&1; check "$? $(wh np ready | grep -c 'dreams/ is not in np-knowledge.s in_place')" "1 1" "an anchor whose in_place lacks dreams/: not ready (the session's draft would be denied in the checkout)"
"$S" where ne >/dev/null 2>&1; check "$? $(wh ne ready)" "0 yes" "an anchor with dreams/ but not evolve/: scope-pass's own rule passes it (evolve's refusal is weekly-run's to ask)"
check "$(wh np ready | grep -c 'add "dreams/" to its "in_place" list on a claude/\* branch')" 1 "  naming the exact edit, not only a command that reports ok on an existing anchor"
check "$(wh node records-branch)" "$rb" "  the records branch: claude/<host>/<day>-scope-pass, no term of the scope"
check "$(wh ghost ready | grep -c 'not cloned here')" 1 "an anchor not cloned here: not ready"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"]["zz-nul"] = {"file": "l", "repos": ["/srv/a\0b"], "confidential": True}; json.dump(d, open(sys.argv[2], "w"))' \
  "$CLAUDE_REPOS_JSON" "$T/nul-repos.json"
CLAUDE_REPOS_JSON="$T/nul-repos.json" "$S" where bare > "$T/out" 2>&1; rc=$?
check "$rc $(grep -c '^ready no — no records branch can be named' "$T/out") $(grep -c 'Traceback\|/srv/a' "$T/out")" "1 1 0" \
  "another scope's entry that cannot be judged: not ready, as no record could be made, and the entry is not named"
"$S" where nw >/dev/null 2>&1; check "$? $(wh nw ready | grep -c 'no .claude/words.txt')" "1 1" "a confidential scope with no word list: not ready"
"$S" where globby > "$T/out" 2>&1; check "$? $(grep -c 'has no anchor' "$T/out") $(grep -c Traceback "$T/out")" "1 1 0" "  a glob first: no anchor, one line, no traceback"
"$S" where nope > /dev/null 2> "$T/err"; check "$? $(grep -c "no scope 'nope'" "$T/err")" "2 1" "an unknown scope: exit 2"

echo "check — a confidential scope's inbox file"
f="$T/f.md"
ck() { printf '%s\n' "$1" > "$f"; "$S" check node "$f" > "$T/ck.out" 2>&1; echo "$? $(sed -n 's/^.*: names \([a-z]*\) .*$/\1/p' "$T/ck.out" | sort -u | tr '\n' ' ')"; }
check "$(ck 'U1. A hook beats a third line of prose — rules/engineering.md')" "0 " "a generalised line: clean"
grep -q 'no judge read it' "$T/ck.out"; check $? 0 "  plain clean output without --judge says no judge read it"
check "$(ck 'Learned in the node scope, three sessions')" "0 " "  bare scope name passes (names-open S8)"
check "$(ck 'Seen in sec twice, branch claude/studio/2026-12-20-retry, anchor node-knowledge')" "0 " "  bare repo, anchor and full branch pass"
check "$(ck 'see node-knowledge/docs/x.md')" "1 path " "  a path under the anchor: held as path"
check "$(ck 'insecure secrets')" "0 " "  a repo name inside a longer word is not a hit (word edges)"
check "$(ck "read $P/sec/docs/a.md")" "1 path " "a path of the scope's: held"
t='~'; check "$(ck "read $t/projects/sec/docs/a.md")" "1 path " "  its ~ form"
# a tilde before a digit is an approximate number, and a ~word with no such login no home: neither is a path,
# even from a cwd in the scope's checkout, which realpath would resolve a relative word against (seed-from-scope)
check "$(cd "$P/sec" && ck "about line ${t}3820, and ${t}40 lines after")" "0 " "  a tilde before a digit (about a number): no path, from a cwd in the scope"
check "$(cd "$P/sec" && ck "see ${t}acct-a/notes and ${t}acct-zz")" "0 " "  a ~word with no home folder behind it: no path either"
check "$(cd "$P/sec" && ck "read $t/projects/sec/docs/a.md")" "1 path " "  while a real ~/ path of the scope's still is"
check "$(cd "$T" && ck "in ${t}acct-a/.claude/projects/$(printf %s "$P/sec" | sed 's/[^A-Za-z0-9]/-/g')--claude-worktrees-gone/a.jsonl" | sed 's/repo //')$(grep -c ": names path ${t}acct-a/" "$T/ck.out")" "1 path 1" \
  "  and a ~word path holding the scope's slug is matched by its parts, never against the cwd (round 1's item 10)"
check "$(printf 'see ~a\000b here\n' > "$f"; "$S" check node "$f" > /dev/null 2> "$T/err"; echo "$? $(grep -c Traceback "$T/err")")" "0 0" "  a NUL after a tilde: no traceback (round 1's item 11)"
check "$(ck "in $T/u/.claude/projects/$(printf %s "$P/sec" | sed 's/[^A-Za-z0-9]/-/g')--claude-worktrees-gone/a.jsonl")" "1 path " \
  "  a login's project folder of a removed worktree (its slug names the repo too)"
check "$(ck 'the plumword client')" "1 word " "a word of the node's list, case-blind: held"
check "$(ck 'U1. x')$(printf 'U2. PLUMWORD\nU3. sec/docs/a.md\n' >> "$f"; "$S" check node "$f" | tail -1 | cut -c1-9)" "0 2 line(s)" "  every hit named, one summary line"
check "$(ck "$(printf 'U1. the Plum\n   Orchard client')")" "1 word " "a two-word name split by a hard wrap: held"
check "$(grep -c "f.md:1: names word Plum Orchard" "$T/ck.out")" 1 "  named by the line it starts on"
check "$(ck 'the plum  orchard client')" "1 word " "  any run of whitespace between its words"
check "$(ck 'a plum, orchard')" "0 " "  never across a comma"
check "$(ck "$(printf '> the Plum\n> Orchard client')")" "1 word " "  nor past a blockquote's wrap"
check "$(ck "$(printf '/* the Plum\n * Orchard client */')")" "1 word " "  nor past a block comment's wrap"
check "$(ck "$(printf -- '- the Plum\n- Orchard client')")" "1 word " "  nor past a bullet's or a -- comment's wrap"
check "$(ck "$(printf '+the Plum\n+Orchard client')")" "1 word " "  nor past a quoted diff's wrap"
check "$(ck "$(printf 'ends on Plum\n\nOrchard Road opens')")" "0 " "  never across a blank line: no name spans paragraphs"
printf 'a Plum\n%s\n' "$(printf '#%.0s' $(seq 1 60))" > "$f"
s0=$(date +%s); "$S" check node "$f" > /dev/null 2>&1; rc=$?; s1=$(date +%s)
check "$rc $([ $((s1 - s0)) -lt 10 ] && echo fast)" "0 fast" "  a line of 60 #s after half a name: no exponential backtracking"
check "$(ck 'see tkt-4411 for it')" "1 pattern " "a re: line of the word list holds a family of ids, case-blind"
check "$(ck 'TKT- alone, XTKT-12 inside a word')" "0 " "  on word edges, never an empty id"
printf 'see tkt-4411 for it\n' > "$f"; "$S" check node "$f" > "$T/o" 2> "$T/e"; "$S" check node "$f" --json > "$T/j" 2> "$T/je"
check "$(cat "$T/o" "$T/e" "$T/j" "$T/je" | grep -c '\[0-9\]') $(grep -c 'names pattern words.txt line 5$' "$T/o") $(grep -c 'names pattern words.txt line 5$' "$T/je")" "0 1 1" \
  "  a hit names the word list's line, never the pattern, in stdout, stderr or --json's stderr"
cp "$P/node-knowledge/.claude/words.txt" "$T/words.keep0"
printf 're:TKT-\\d+\nre:tkt-\\D+\n' >> "$P/node-knowledge/.claude/words.txt"
check "$(ck 'see tkt-ab here')" "1 pattern " "  two patterns alike but for letter case are both kept (\\d and \\D differ only so)"
cp "$T/words.keep0" "$P/node-knowledge/.claude/words.txt"
cp "$P/node-knowledge/.claude/words.txt" "$T/words.keep"
printf 're:^ZQ-[0-9]+$\nre:no[a-z]e\nRE:QQ-[0-9]+\n' >> "$P/node-knowledge/.claude/words.txt"
check "$(ck "$(printf 'intro\nZQ-12')")" "1 pattern " "  a ^ in a pattern anchors each line, not the file"
check "$(ck "$(printf 'intro\r\nZQ-12\r\nmore')")" "1 pattern " "  and each CRLF line: \$ before a CR"
check "$(ck 'see QQ-7')" "1 pattern " "  an RE: prefix is the pattern form too"
check "$(ck 'Learned in the node scope')" "1 pattern " "  an explicit re: pattern matching the scope name holds (no own-name exemption)"
cp "$T/words.keep" "$P/node-knowledge/.claude/words.txt"
for bad in 're:TKT-[0-9' 're:x*' 're:(?P=Brightwater)' 're:(?i)tkt-1' 're:Brightwater(?i)' 're:(?u)tkt-1' 're:Brightwater-[0-9]{4294967296}' 're:[a-z]' 're:\b' \
           're:(?-i:tkt)-[0-9]+' 're:Brightwater|x(?s:.)y' 're:[2-9]' 're:q' 're:(?=@)' 're:(?:TKT-[0-9]+)?(?=@)' 're:TKT-[0-9]+(?(1)>)' 're:--' 're:[-|]{2,}' \
           're:[a-z]{2,}' 're:\d\d' 're:the'; do
  printf '%s\n' "$bad" >> "$P/node-knowledge/.claude/words.txt"
  printf 'nothing of the node\n' > "$f"
  "$S" check node "$f" > /dev/null 2> "$T/err"; rc=$?
  out=$("$S" check node "$f" --json 2>/dev/null)
  check "$rc $(grep -c 'words.txt line 7' "$T/err") $(echo "$out" | grep -ic 'TKT\|Brightwater') $(wh node ready | grep -c 'line 7') $(grep -c Brightwater "$T/err")" "2 1 0 1 0" \
    "a re: line that holds nothing ($bad): exit 2, not ready, no word of the pattern in what it prints"
  cp "$T/words.keep" "$P/node-knowledge/.claude/words.txt"
done
{ printf '\357\273\277re:ZZB-[0-9]+\n'; cat "$T/words.keep"; } > "$P/node-knowledge/.claude/words.txt"
check "$(ck 'see ZZB-41')" "1 pattern " "a BOM before the list's first line: that line still reads, its re: a pattern"
cp "$T/words.keep" "$P/node-knowledge/.claude/words.txt"
for enc in latin1 utf16 bommid nul; do
  case $enc in
    latin1) { cat "$T/words.keep"; printf 'M\374ller\n'; } ;;
    utf16)  python3 -c 'import sys; sys.stdout.buffer.write(open(sys.argv[1], encoding="utf-8").read().encode("utf-16"))' "$T/words.keep" ;;
    bommid) { cat "$T/words.keep"; printf '\357\273\277Brightwater\n'; } ;;
    nul)    { cat "$T/words.keep"; printf 'Bright\000water\n'; } ;;
  esac > "$P/node-knowledge/.claude/words.txt"
  printf 'nothing of the node\n' > "$f"
  "$S" check node "$f" > /dev/null 2> "$T/err"; rc=$?
  check "$rc $(wh node ready | grep -c '^no ') $(grep -c 'not UTF-8\|NUL, a BOM' "$T/err")" "2 1 1" \
    "a word list that does not read as plain UTF-8 ($enc): exit 2, not ready — its words would never match, a silent pass"
done
cp "$T/words.keep" "$P/node-knowledge/.claude/words.txt"
printf 're:ACME-#?[0-9]+\nC# Labs\nre:ZZW-[0-9]+ # a trailing comment\n' >> "$P/node-knowledge/.claude/words.txt"
check "$(ck 'see ACME-123')" "1 pattern " "a # inside a re: pattern is the pattern's, never a comment"
check "$(ck 'the C# Labs team')" "1 word " "  and inside a plain word: C# Labs holds, never cut to C"
check "$(ck 'see ZZW-9')" "1 pattern " "  a # after a space still starts a comment"
cp "$T/words.keep" "$P/node-knowledge/.claude/words.txt"
printf 're:(a+)+b\n' >> "$P/node-knowledge/.claude/words.txt"
printf '%s\n' "$(printf 'a%.0s' $(seq 1 60))" > "$f"
s0=$(date +%s); SCOPE_PASS_SCAN_SECONDS=1 "$S" check node "$f" > /dev/null 2> "$T/err"; rc=$?; s1=$(date +%s)
check "$rc $(grep -c 'ran past 1 s' "$T/err") $([ $((s1 - s0)) -lt 10 ] && echo fast)" "2 1 fast" \
  "a pattern that backtracks catastrophically: the scan stops at its limit, exit 2, never a hang"
cp "$T/words.keep" "$P/node-knowledge/.claude/words.txt"
printf 're:(.|.|.|.)*QQ\n' >> "$P/node-knowledge/.claude/words.txt"
printf 'nothing of the node\n' > "$f"
s0=$(date +%s); SCOPE_PASS_SCAN_SECONDS=1 "$S" check node "$f" > /dev/null 2> "$T/err"; rc=$?
w=$(SCOPE_PASS_SCAN_SECONDS=1 "$S" where node | sed -n 's/^ready //p'); s1=$(date +%s)
check "$rc $(grep -c 'line 7: its re: pattern backtracks' "$T/err") $(echo "$w" | grep -c '^no .*line 7') $([ $((s1 - s0)) -lt 10 ] && echo fast)" "2 1 1 fast" \
  "  a pattern that backtracks on the load-time probe: stopped by the clock there too, exit 2, not ready, never a hang of where"
cp "$T/words.keep" "$P/node-knowledge/.claude/words.txt"
printf 'nothing of the node\n' > "$f"
for lim in -1 0 inf nan x; do SCOPE_PASS_SCAN_SECONDS=$lim "$S" check node "$f" > /dev/null 2> "$T/err"; printf '%s ' "$?$(grep -c Traceback "$T/err")"; done > "$T/lims"
check "$(cat "$T/lims")" "00 00 00 00 00 " "  a scan limit that is no positive number: the default, never a traceback"
printf 're:ID[[]0-9]+\n' >> "$P/node-knowledge/.claude/words.txt"
check "$(wh node ready) $(ck 'see ID[0-9] there')" "yes 1 pattern " "  a pattern that only warns of a nested set: ready, and it holds"
cp "$T/words.keep" "$P/node-knowledge/.claude/words.txt"
printf 're:(?=-)\n' >> "$P/node-knowledge/.claude/words.txt"
printf 'nothing of the node - at all\n' > "$f"
"$S" check node "$f" > /dev/null 2> "$T/err"; check "$? $(grep -c 'line 7: its re: pattern can match an empty string' "$T/err")" "2 1" \
  "a bare lookahead: refused where the list is read (its least width is 0), exit 2, never a hold of every draft nor a pass"
cat > "$T/nest.py" <<'PYEND'
import re, sys, time
sys.dont_write_bytecode = True   # a load beside the tool would leave a __pycache__ in the module on Linux
from importlib.machinery import SourceFileLoader
sp = SourceFileLoader("scope_pass", sys.argv[1]).load_module()
t0 = time.monotonic()
try:
    with sp.clock(0.5):
        with sp.clock(5):
            pass
        re.search(r"(a+)+b", "a" * 32)
    print("no-raise")
except sp._ScanLate:
    print("late", "fast" if time.monotonic() - t0 < 5 else "slow")
PYEND
check "$(python3 "$T/nest.py" "$S")" "late fast" "  a clock inside a clock leaves the outer one armed"
cp "$T/words.keep" "$P/node-knowledge/.claude/words.txt"
printf 'sec and PLUMWORD\n' > "$f"; "$S" check pub "$f" > /dev/null; check $? 0 "an open scope: nothing to hold"
head -c 40 "$CLAUDE_REPOS_JSON" > "$T/torn.json"
CLAUDE_REPOS_JSON="$T/torn.json" "$S" check node "$f" > /dev/null 2>&1; check $? 2 "a torn registry: exit 2, never a pass"
"$S" check nw "$f" > /dev/null 2> "$T/err"; check "$? $(grep -c 'no .claude/words.txt' "$T/err")" "2 1" "a confidential scope with no word list: exit 2 — a scan without its names would pass them"
"$S" check nw "$f" --json > "$T/nw.json" 2> /dev/null
check "$(python3 -c 'import json,sys; v=json.load(open(sys.argv[1])); print(v["scan"], v["code"])' "$T/nw.json")" "error no-words" \
  "  its --json says so by a code, which a caller tests in place of the text"

echo "check — a path written out from a repo's name (names-open S7)"
# A registry of its own: `sec` with its GitHub name, a repo whose GitHub name is not its key, one whose slug re-spells
# its key, one that shares the scope's name. Names are terms still, so a row asserts the hit's kind, never the exit.
forms="$T/forms.json"
h=/home   # apart from the login: the publish gate reads the two together as a machine's path
python3 - "$CLAUDE_REPOS_JSON" "$forms" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["repos"].update({"sec": {"github": "acme/sec"}, "kit-local": {"github": "https://GitHub.com/pkg/kit.git"}, "my_app": {}, "node": {}})
d["scopes"]["node"]["repos"] += ["kit-local", "my_app", "node"]
json.dump(d, open(sys.argv[2], "w"))
PY
rows() {  # rows <kind> <line…> — one check over all the lines: `all`, `none`, the lines on each side, or `no scan`
  local kind=$1; shift
  printf '%s\n' "$@" > "$f"; CLAUDE_REPOS_JSON="$forms" "$S" check node "$f" > "$T/rows.out" 2>&1
  python3 - "$T/rows.out" "$kind" "$@" <<'PY'
import re, sys
rows, out = sys.argv[3:], open(sys.argv[1]).read()
hit = {int(n) for n in re.findall(r"^.*?:(\d+): names %s " % sys.argv[2], out, re.M)}
held, clear = [r for i, r in enumerate(rows, 1) if i in hit], [r for i, r in enumerate(rows, 1) if i not in hit]
ran = re.search(r"^clean: |^\d+ line\(s\) of .* name confidential scope", out, re.M) and "Traceback" not in out
print("no scan" if not ran else "all" if not clear else "none" if not held else "held: %s; not: %s" % (held, clear))
PY
}
check "$(rows path 'sec\client-plan' 'sec&#47;docs/plan.md' '<code>sec</code>/docs/client-plan.md' 'sec</b>/docs/plan.md')" all \
  "a separator escaped or a tag inside the path: held as a path"
check "$(rows path 'moved from node-knowledge -> sec docs/client-plan.md' "node-knowledge's sec docs/client-plan.md" '`node-knowledge` `sec` docs/plan.md' \
  '**sec**: sec docs/plan.md' "sec: sec's docs/client-plan.md" 'node-knowledge sec docs/plan.md' '[sec](https://github.com/acme/sec) docs/plan.md' \
  '[sec](https://github.com/acme/sec): docs/plan.md' 'sec         docs/client-plan.md' '| sec | docs/client-plan.md |' '[sec](<docs/client-plan.md>)' \
  'sec, docs/client-plan.md')" none "  a path only beside the name: no path hit (the listing's and the judge's; the name alone holds it here)"
check "$(rows path 'node-knowledge/docs/x.md' '../sec/docs/a.md' '/srv/x/projects/sec/docs/a.md' 'https://github.com/acme/sec/blob/main/docs/a.md' \
  'sec:docs/a.md' 'sec@main:docs/a.md' 'acme/sec:docs/a.md' 'sec:README.md' 'sec@main:Makefile' 'sec:claude/x/2026-11-01-retry:docs/a.md' \
  '`sec`/docs/plan.md' '**sec**/docs/plan.md' '_sec_/docs/plan.md' '"sec"/docs/plan.md' '`sec`:docs/plan.md' 'sec.git/docs/plan.md' 'sec%2Fdocs%2Fplan.md' \
  'sec/%28draft%29.md' '<a href="https://github.com/acme/sec/blob/main/docs/plan.md">it</a>' 'x?to=acme/sec/pull/1&at=sec/docs/plan.md' \
  'https://github.com/acme/sec/tree/claude/x/2026-11-01-retry/docs/plan.md' '-srv-x-projects-sec--claude-worktrees-a/1.jsonl' \
  '_sec/docs/plan.md_' '__sec__/docs/plan.md' '_sec:docs/plan.md_' '_sec/docs/plan.md holds it_' '-sec/docs/plan.md' '...sec/docs/plan.md' 'sec/wiki' \
  '{"url":"https:\/\/github.com\/acme\/sec\/blob\/main\/docs\/plan.md"}' 's/sec\/docs\/plan.md/x/' '"changes:\n\tsec/docs/plan.md"' \
  '-srv-x-projects-ſec/1.jsonl' 'claude/x/2026-11-01-retry:sec/docs/plan.md' '--srv-x-projects-sec/1.jsonl' '_sec/src/__init__.py_' '${DIR:-sec/docs/plan.md}' \
  'sec:R&D/plan.md' 'sec:notes–v2.md' 'https://github.com/acme/sec/tree/Q&A/docs/plan.md' 'https://github.com/acme/sec/compare/a...b→sec/docs/plan.md' \
  '{"t":"\"sec\"/docs/plan.md"}' 'sec\a\plan.md' 'sec\документы\план.md' 'src/github.com/acme/sec/tree/plan.md' 'docs/claude/sec/2026-12-23-client/plan.md' \
  'docs/claude/sec/2026-12-23-client-plan.md' 'sec@main:2026' '«sec»/docs/plan.md')" all \
  "  the name and a slash or a colon, a GitHub file page, a transcript's slug, marks read through: held"
check "$(rows path 'https://github.com/acme/sec/pull/12, sec/node-knowledge, sec/ and sec.' 'https://github.com/acme/sec/pull/12/files#r1' \
  'https://github.com/acme/sec/#readme' 'https://github.com/acme/sec/tree/main' 'sec/claude/h1/2026-12-15-topic, sec/commit/0a1b2c3d' 'git''@github.com:acme/sec.git' \
  'on sec:claude/x/2026-11-01-retry, sec:retry, **sec:** a retry, sec: docs' 'sec:https://github.com/acme/sec' 'https://github.com/acme/sec/issues' \
  'https://github.com/acme/sec/releases/tag/v1' 'https://github.com/acme/sec/compare/main...x' 'https://github.com/acme/sec/tree/v1.2' \
  'https://github.com/acme/sec/pull/12—merged' 'https://ci.test/?pr=https://github.com/acme/sec/pull/12&x=1' 'sec:1.2.3' 'sec@192.0.2.1:8080' \
  'Branch: claude/sec/2026-12-23-topic' '{"b":"see \"https://github.com/acme/sec/pull/12\""}' 'run it --with-sec')" none \
  "  its address, a pull request, a branch, a commit, another of its names: names, no path"
check "$(rows path '“...sec/docs/plan.md”' 'a|-sec/docs/plan.md|' '<!--sec/docs/plan.md-->' '-`sec`/docs/plan.md' '-<b>sec</b>/docs/plan.md' \
  'sec:docs/plan.md→https://x.test/1' 'acme/sec@main:docs/plan.md=https://x.test' 'sec:docs/' '--Volumes-w-projects-sec/1.jsonl' \
  '{"t":"see \u201csec/docs/plan.md\u201d"}' 'sec\@types\index.d.ts' 'sec:C#/plan.md' 'sec/#inbox/plan.md' 'sec/node-knowledge—client-merger.md' \
  'sec/node-knowledge+notes.md' 'sec/+page.svelte' 'sec/.git' 'sec/claude/notes/2026-12-15-client-plan.md' 'sec:2026/plan.md' 'sec:/docs/plan.md' \
  'sec/issues/12+client-merger.md' 'docs/claude/sec/2026-12-23-R&D-plan.md' 'acme/sec@main:/data/clients.csv' 'sec/+page.svelte:42' 'sec/+Client-Merger' \
  '{"path":"sec\\\u0434\u043e\u043a\\plan.md"}' 'sec\u0026#47;docs/plan.md' 'sec/claude/notes/2026-12-15-client.sqlite' \
  'sec/\ud83d\ude80-plan.md' 'sec/\u200bplan.md' '{"u":"https://x.test","p":"sec\notes\plan.md"}' '-home-sec-projects-sec/1.jsonl' '-home-my-app/1.jsonl' \
  '-Users-x-home-sec-docs/1.jsonl' 'sec/pull/12%20notes.md' 'sec/%1Bcdocs' \
  'sec/pull/12，notes.md' 'sec:2026-12-24-notes.md' 'sec@sha256:docs/a.md' 'sec/pulls/12/notes.md' 'vscode://file/C:/src/sec\reports\q3.md' '_sec/docs/_draft.md_' \
  'sec/claude/h1/2026-12-24-names~2/docs/a.md' "$h/sec/docs/plan.md" "$h/sec/projects/sec/docs/a.md" 'sec:/bin/x.sh')" all \
  "  the same with a mark, a lead, an address, a hash or another name around it: held"
check "$(rows path 'https://github.com/acme/sec/pull/12'\''s diff' 'sec/commit/0a1b2c3d’s message' 'https://github.com/acme/sec/pull/12<br>merged' \
  '`https://github.com/acme/sec/pull/12`merged' '**claude/sec/2026-12-23-topic**' 'main...claude/sec/2026-12-23-topic' 'claude/sec/2026-12-23-topic—done' \
  '_github.com/acme/sec/pulls_' 'https://github.com/acme/sec/compare/main...claude%2Fh1%2F2026-12-15-x+y' 'https://github.com/acme/sec/&x=1' \
  'https://github.com/acme/sec/pull/12→merged' 'https://github.com/acme/sec/pull/12%29' 'https://github.com/acme/sec/pull/12#a/b' \
  'https://github.com/acme/sec/commit/0a1b2c3d..0a1b2c3e' 'http://sec:8080/health' 'sec:/etc/hosts' 'sec:~acct-a/.claude/x.json' 'sec:done→https://x.test' \
  'sec/pull/12→https://x.test' '-no-sec' '{name}-my-sec/docs/plan.md' '${NAME}-dev-sec' '-Users-x-projects-open--claude-worktrees-starter-sec/1.jsonl' \
  "Anna's-sec/docs/a.md" 'sec\$HOME' 'https://github.com/acme/sec/#/route' 'https://github.com/acme/sec/pull/12/#a/b' 'docker run -v sec:/data x' \
  '{"b":"see https://github.com/acme/sec/pull/12.\nThen"}' '{"b":"https://github.com/acme/sec/issues\r\nThen"}' 'claude/sec/2026-12-23-topic\nNext' \
  'acme/sec/pull/12\n' 'https://github.com/acme/sec/pull/12%20ok' 'https://github.com/acme/sec/pull/12…ok' 'https://github.com/acme/sec/pull/12。' \
  'see:github.com/acme/sec/issues' '-home-sec-projects-open/1.jsonl' '-Users-sec-projects-open/1.jsonl' \
  'https://github.com/acme/sec/pull/12，x' 'https://github.com/acme/sec/pull/12（merged）' 'https://github.com/acme/sec/pull/12\' 'ghcr.io/acme/sec@sha256:0a1b2c3d4e5f' \
  '{"dependencies":{"sec":"^1.2.3"}}' 'sec:0.35s' '{"sec":"2026-12-24T10:00:00.123Z"}' 'gh api repos/acme/sec/pulls/12' 'https://api.github.com/repos/acme/sec/pulls' \
  '{"b":"https:\/\/github.com\/acme\/sec\/pull\/12\nThen"}' '_sec/docs/__init__.py' 'sec_/docs/a.md' 'claude/sec/2026-12-24-names~2' 'claude/sec/2026-12-24-names@{u}' \
  'sec/commit/0a1b2c3d~1' "$h/sec/projects/open/docs/x.md" '~sec/projects/open/x' 'sec:/run/secrets' 'sec:/dev/null')" none \
  "  a page, a branch, a flag, a port, a system path or a topic with a mark, a clause or a possessive on it: no path"
check "$(rows path 'sec-web/docs/x.md' 'sec.config.js' 'my_sec/docs/a.md and _sec/docs/a.md' 'x_ y_ z_ _sec/docs/a.md' 'parsec/docs/a.md' 'sec_web/docs/x.md' 'docs/sec-notes.md' 'my-sec/docs/a.md' '<client>-sec/docs/a.md, {x}-sec/docs/a.md')$(rows path "sec: \`$t/.ssh/config\`" "sec:$t/.ssh/config")" nonenone \
  "  a longer name that holds it, a home folder's file: no path of it"
new=('pkg/kit/docs/plan.md' 'https://github.com/pkg/kit/blob/main/a.md' 'kit/docs/plan.md' 's&#101;c/docs/plan.md' '%73ec/docs/plan.md' 's&#101;c/docs/plan.md &#'"$(printf '9%.0s' $(seq 1 5000))"';' 'in -srv-x-projects-my-app/1.jsonl' 'my\_app/docs/plan.md')
check "$(rows path "${new[@]}") $(rows repo "${new[@]}")" "all none" "a GitHub name that is not the key, an encoded name, a slug that re-spells the key: held by the form alone"
check "$(rows path 'node/docs/plan.md') $(rows repo 'node/docs/plan.md') $(rows path 'the node scope, node-wide')" "all none none" "  a path of the repo that shares the scope's name, which a plain check never holds as a name"
python3 - "$f" <<'PY'
import sys
open(sys.argv[1], "w").write("\n\n".join(["docs/a.md in " + "/" * 60000, "docs/a.md in " + "x/" * 40000, "a <b>" + "<b>" * 30000, "sec " + ". " * 40000,
                                           "`a`" + ":1" * 40000 + " x", "[a](" + "x" * 40000, "sec/" * 40000, "sec@" * 40000, "-_a" * 40000, "\\" * 60000 + "a", "&#" + "9" * 5000 + ";",
                                           "claude/a/2026-12-23-" + "_" * 60000 + "~x", "|" * 60000, "sec/" + "&" * 60000,
                                           "done" + "<br />" * 5000 + " x", "claude/a/2026-12-23-" + "-" * 60000 + "~x", "claude/a/2026-12-23-" + "." * 60000 + "~x",
                                           "claude/a/2026-12-23-x" + "~" * 60000, "sec:" + "1." * 30000 + "x"]) + "\n")
PY
cat > "$T/long.py" <<'PY'
import subprocess, sys
try:
    r = subprocess.run([sys.argv[1], "check", "node", sys.argv[2]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    print(r.returncode, "read" if b"name confidential scope" in r.stdout and b"Traceback" not in r.stdout else "died")
except subprocess.TimeoutExpired:
    print("hung")
PY
check "$(CLAUDE_REPOS_JSON="$forms" python3 "$T/long.py" "$S" "$f")" "1 read" "long runs of slashes, folders, tags, dots, colons and names: read to the end inside 60 s"
cp "$f" "$T/long.md"

echo "listing — the files each repo of a confidential scope has or had here, and an open one's main (names-open S17, S18)"
# Repos in the suite's own projects folder, under a registry of theirs, $L: scope `odd` holds one repo a layout. The reasons
# are compared whole, so a fixture that never got made fails its row (`bare-clone`, whose reason a missing one has too, apart).
L="$T/lst.json"; O="$T/off"; mkdir -p "$O"   # $O: what stands outside the projects folder
mk() { mkdir -p "$1"; git -C "$1" init -q -b main; echo a > "$1/a.md"; git -C "$1" add -A; git -C "$1" commit -qm a; }
wt() { git -C "$1" worktree add -q --detach "$2"; }
mk "$P/whole"; echo p > "$P/whole/plan é.md"; git -C "$P/whole" add -A; git -C "$P/whole" commit -qm b
wt "$P/whole" "$P/whole/wt/in"; echo d > "$P/whole/wt/in/in-draft.md"; wt "$P/whole" "$O/out"; echo d > "$O/out/out-draft.md"
wt "$P/whole" "$P/whole/wt/gone"; rm -rf "$P/whole/wt/gone"
: > "$P/whole/.git/refs/heads/x.lock"; chmod 000 "$P/whole/.git/refs/heads/x.lock"   # git's own, midway: no broken ref
echo '*.log' > "$P/whole/.git/info/exclude"; echo i > "$P/whole/ignored.log"
mk "$P/linked-ignore"; ln -s nowhere "$P/linked-ignore/.gitignore"
mk "$P/away"; mk "$P/hidden-one"; mk "$P/gl"; ln -s pub-knowledge "$P/o-link"
for r in wt-lost wt-mount wt-bare rec-empty rec-odd rec-shut recs-shut wt-shut; do mk "$P/$r"; done
wt "$P/wt-lost" "$O/lost"; rm -rf "$O/lost"; wt "$P/wt-mount" "$O/mount"; rm -rf "$O/mount"; mkdir "$O/mount"
wt "$P/wt-bare" "$P/wt-bare/w"; rm "$P/wt-bare/w/.git"
for r in rec-empty rec-odd rec-shut recs-shut; do wt "$P/$r" "$P/$r/w"; done
: > "$P/rec-empty/.git/worktrees/w/gitdir"; echo "$P/rec-odd/w" > "$P/rec-odd/.git/worktrees/w/gitdir"
wt "$P/wt-shut" "$O/shut/w"
mk "$P/sparse"; mkdir "$P/sparse/in" "$P/sparse/far"; echo x > "$P/sparse/in/x.md"; echo y > "$P/sparse/far/y.md"; git -C "$P/sparse" add -A
git -C "$P/sparse" commit -qm b; git -C "$P/sparse" sparse-checkout set --cone --sparse-index in 2>/dev/null
tree=$(git -C "$P/sparse" rev-parse HEAD:far); rm -f "$P/sparse/.git/objects/$(echo "$tree" | cut -c1-2)/$(echo "$tree" | cut -c3-)"
git clone -q -n "$P/whole" "$P/no-index"; mk "$P/wt-no-index"; wt "$P/wt-no-index" "$P/wt-no-index/w"; rm "$P/wt-no-index/.git/worktrees/w/index"
mkdir -p "$O/dirs/x"; for r in apart apart-git; do g="$O/dirs/$r"; [ "$r" = apart ] || g="$O/dirs/x/.git"
  git init -q -b main --separate-git-dir "$g" "$P/$r"; echo a > "$P/$r/a.md"; git -C "$P/$r" add -A; git -C "$P/$r" commit -qm a; wt "$P/$r" "$P/$r-wt"; done
mk "$P/plain-src"; wt "$P/plain-src" "$P/plain-wt"
mk "$P/super"; git -C "$P/super" -c protocol.file.allow=always submodule --quiet add "$P/plain-src" sub
mk "$P/bare-set"; wt "$P/bare-set" "$P/bare-set-wt"; git -C "$P/bare-set" config core.bare true
mk "$P/tree-off"; git -C "$P/tree-off" config core.worktree "$O"
git clone -q --bare "$P/plain-src" "$P/bare-clone"
echo b > "$P/plain-src/b.md"; git -C "$P/plain-src" add -A; git -C "$P/plain-src" commit -qm b; git clone -q --depth 1 "file://$P/plain-src" "$P/shallow"
mkdir -p "$P/new-workdir/.git"; for x in config refs objects info packed-refs; do ln -s "$P/plain-src/.git/$x" "$P/new-workdir/.git/$x"; done
cp "$P/plain-src/.git/HEAD" "$P/plain-src/.git/index" "$P/new-workdir/.git/"
ln -s "$P/plain-src" "$P/a-link"; mk "$P/dir-shut"; mkdir "$P/dir-shut/d"; mk "$P/repo-shut"
for r in head-empty head-shut head-lost; do mk "$P/$r"; wt "$P/$r" "$P/$r/w"; rm -rf "$P/$r/w"; done   # gone, and git drops its commits
h=.git/worktrees/w/HEAD; : > "$P/head-empty/$h"; rm "$P/head-lost/$h"
mk "$P/ref-shut"; git -C "$P/ref-shut" branch d/x; mk "$P/ref-broken"; echo zzz > "$P/ref-broken/.git/refs/heads/x"
git -C "$P/whole" config uploadpack.allowFilter true; git -C "$P/whole" config uploadpack.allowAnySHA1InWant true
git clone -q --filter=tree:0 "file://$P/whole" "$P/no-trees"
shut=("$P/head-shut/$h" "$P/ref-shut/.git/refs/heads/d" "$P/rec-shut/.git/worktrees/w/gitdir" "$P/recs-shut/.git/worktrees" "$O/shut" "$P/dir-shut/d" "$P/repo-shut"); chmod 000 "${shut[@]}"
odd="a layout the listing does not read"; rec="a worktree's record"
want="a-link: $odd
apart-git-wt: $odd
apart-git: $odd
apart-wt: $odd
apart: $odd
bare-clone: no checkout here
bare-set-wt: $odd
bare-set: git rev-parse could not read it
dir-shut: a folder in it does not open
head-empty: $rec does not read
head-lost: $rec or folder does not open
head-shut: $rec or folder does not open
new-workdir: $odd
no-checkout: no checkout here
no-index: a checkout with no index
no-trees: git diff-tree could not read it
plain-wt: $odd
rec-empty: $rec does not read
rec-odd: $rec does not read
rec-shut: $rec or folder does not open
recs-shut: $rec or folder does not open
ref-broken: git rev-list could not read it
ref-shut: a folder of its refs does not open
repo-shut: its folder does not open
shallow: $odd
sparse: git ls-files could not read it
super/sub: $odd
tree-off: $odd
wt-bare: $odd
wt-lost: a worktree outside it is not there (mount its disk or \`git worktree repair\` it; \`git worktree prune\` drops one that is gone)
wt-mount: git rev-parse could not read it
wt-no-index: a checkout with no index
wt-shut: $rec or folder does not open"
python3 - "$CLAUDE_REPOS_JSON" "$L" "$P" "$want" <<'PY'
import json, sys
src, out, projects, want = sys.argv[1:]
d, bad = json.load(open(src)), [l.split(":")[0] for l in want.split("\n")]
good = ["linked-ignore", "hidden-one", "super"]
d["repos"].update({k: {} for k in ["whole", "away", "o-link", "gl", *good, *bad]}, **{"hid": {"github": "own/unsaid"}, "team/hid": {}})
d["repos"]["shut-one"] = {}; d["guarded"] = ["hidden-one", "unsaid", "shut-one", "gl"]
d["scopes"]["far"] = {"file": "l", "repos": ["/srv/x/projects/hid"], "confidential": True}
d["scopes"]["far-slash"] = {"file": "l", "repos": ["/srv/x/projects/hid/"], "confidential": True}
d["scopes"]["far-child"] = {"file": "l", "repos": ["/srv/x/projects/hid/sub"], "confidential": True}
d["scopes"]["far-case"] = {"file": "l", "repos": ["/srv/x/projects/HID"], "confidential": True}
d["scopes"]["far-open"] = {"file": "l", "repos": ["/srv/x/projects/other"], "confidential": True}
off = out.rsplit("/", 1)[0] + "/off"
d["scopes"]["slash"] = {"file": "l", "repos": [off + "/anchor//"], "confidential": True}
d["scopes"]["shut"] = {"file": "l", "repos": ["shut-one", "whole"], "confidential": True}
d["scopes"]["nested"] = {"file": "l", "repos": ["team/hid"], "confidential": True}
d["scopes"]["good"] = {"file": "l", "repos": [projects + "/whole", "/srv/x/projects/away", *good], "confidential": True}
d["scopes"]["odd"] = {"file": "l", "repos": bad, "confidential": True}
d["scopes"]["empty"] = {"file": "l", "confidential": True}
json.dump(d, open(out, "w"))
json.dump(dict(d, guarded="hidden-one"), open(out + ".torn-guard", "w"))
# apart: the core's own_word resolves every scope's paths, so the NUL one stops resolve() for each scope beside it
json.dump(dict(d, scopes={n: {"file": "l", "repos": [p], "confidential": True} for n, p in
                          {"loop": off + "/loop/hid", "nul": "/srv/a\0b"}.items()}), open(out + ".no-path", "w"))
PY
ls_() {  # the scope's rows and the total in ls.out, the open repos' in ls.open
  CLAUDE_REPOS_JSON="$L" "$S" listing "$1" > "$T/ls.all" 2> "$T/ls.err"; local rc=$?
  grep '^open \| open repo(s)' "$T/ls.all" > "$T/ls.open"; grep -v '^open \| open repo(s)' "$T/ls.all" > "$T/ls.out"; return $rc
}
GIT_INDEX_FILE=/nonexistent ls_ good; rc=$?
check "$rc $(sed '$d' "$T/ls.out" | LC_ALL=C sort | tr '\n' ';')" "0 away: 1 file(s), 1 in its history;hidden-one: 1 file(s), 1 in its history;linked-ignore: 2 file(s), 1 in its history;super: 3 file(s), 1 in its history;whole: 4 file(s), 2 in its history;" \
  "each repo once (guard-listed included): worktrees in and out with their drafts, a gone one, a linked .gitignore, an anchor by its path, one by another home's path, a submodule as its folder's name"
check "$(sed -n '$p' "$T/ls.out" | sed 's/[0-9.]* s of git/N s/') $(grep -c 'a\.md\|draft\|plan' "$T/ls.out" "$T/ls.err" | tr '\n' ' ')" "5 repo(s), 0 unlistable, N s $T/ls.out:0 $T/ls.err:0 " \
  "  the total and git's seconds; no file's name printed"
check "$(grep -c "^open .*: not read, a confidential scope's folder does not open\$" "$T/ls.open") $(sed -n '$p' "$T/ls.open") $(grep -c 'gl\|sec' "$T/ls.open")" "4 7 open repo(s), 2 with no checkout here 0" \
  "  a member of another scope that does not open: no open repo read, each saying why, the exit the scope's own"
cat > "$T/old-guard.py" <<'PY'   # scope-pass (or evolve) beside a core from before the action guard
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("old_guard", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("old_guard", ld)); sys.modules["old_guard"] = m; ld.exec_module(m)
del m.common.repo_action_guard
if sys.argv[2] == "meta":
    m.load_lenses = lambda: {"lenses": []}
    try:
        m._meta_scopes(None, None)
    except m.Refused as e:
        print(e); sys.exit(2)
sys.argv = [sys.argv[1], *sys.argv[2:]]
sys.exit(m.main())
PY
said=$(CLAUDE_REPOS_JSON="$L" python3 "$T/old-guard.py" "$S" listing good 2>&1); rc=$?
check "$rc $said" "2 scope-pass: the regatta core predates repo_action_guard: update the regatta plugin" "a core without the action guard: refused in words, exit 2 (cannot tell)"
said=$(python3 "$T/old-guard.py" "$(dirname "$S")/evolve" meta 2>&1); rc=$?
check "$rc $said" "2 the regatta core predates repo_action_guard: update the regatta plugin" "  and evolve's meta pass refuses the same way"
ls_ odd; rc=$?
check "$rc $([ -f "$P/bare-clone/HEAD" ] || echo "no bare clone made")$(cat "$T/ls.err")$(sed '$d; s/: unlistable, /: /' "$T/ls.out" | LC_ALL=C sort)" "1 $(echo "$want" | LC_ALL=C sort)" "every other layout, a record or a folder that does not read: unlistable, each saying why; exit 1"
chmod 700 "${shut[@]}"
said=$(for x in far far-slash far-child far-case far-open nested; do ls_ "$x"; echo "$? $(sed '$d' "$T/ls.out" | LC_ALL=C sort -u)"; done)
check "$said" "1 /srv/x/projects/hid: unlistable, no checkout here
hid: unlistable, no checkout here
1 /srv/x/projects/hid/: unlistable, no checkout here
hid: unlistable, no checkout here
1 /srv/x/projects/hid/sub: unlistable, no checkout here
1 /srv/x/projects/HID: unlistable, no checkout here
1 /srv/x/projects/other: unlistable, no checkout here
1 team/hid: unlistable, no checkout here" "  unlistable anchors print their key directly, guard-listed or not (names-open S19)"
mk "$O/anchor"; ln -s loop "$O/loop"
ls_ slash; check "$? $(sed '$d' "$T/ls.out")" "0 $O/anchor//: 1 file(s), 1 in its history" "  a plain clone by its path with slashes at the end: listed"
L="$L.no-path" ls_ loop; rc=$?   # unlistable (1) or exit 2 before Python 3.13, no traceback
check "$({ [ "$rc" = 2 ] && grep -q 'does not resolve' "$T/ls.err"; } || [ "$rc $(sed '$d' "$T/ls.out")" = "1 $O/loop/hid: unlistable, its folder does not open
hid: unlistable, no checkout here" ] || echo "rc $rc: $(cat "$T/ls.out")") $(grep -c 'Traceback' "$T/ls.out" "$T/ls.err" | tr '\n' ' ')" \
  " $T/ls.out:0 $T/ls.err:0 " "  a path through a symlink loop: said in our words or unlistable, no traceback"
L="$L.no-path" ls_ nul; check "$? $(grep -c 'does not resolve' "$T/ls.err") $(grep -c Traceback "$T/ls.err")" "2 1 0" "  a path no system call takes: exit 2 in our words"
mk "$P/shut-one"; chmod 000 "$P/shut-one"; ls_ shut; rc=$?; chmod 700 "$P/shut-one"
check "$rc $(sed '$d' "$T/ls.out")$(cat "$T/ls.err")" "1 shut-one: unlistable, its folder does not open
whole: 4 file(s), 2 in its history" "  an anchor whose folder does not open, guard-listed: named like any other, and the rest listed"
CLAUDE_REPOS_JSON="$L.torn-guard" "$S" listing node > "$T/ls.out" 2>&1; check "$(sed -n 1p "$T/ls.out"); $(sed '1d;$d; s/:.*//' "$T/ls.out" | grep -v '^0 open' | sort -u | tr '\n' ',')" \
  "the guard list does not read, so no open repo is read; node-knowledge,sec," "  a guard list that does not read: scope repos still named, zero open repos read"
check "$(grep -c '^0 open repo(s)' "$T/ls.out")" "1" "    confirming 0 open repos eligible when the guard list is unreadable"
ls_ empty; check "$? $(sed 's/[0-9.]* s of git/N s/' "$T/ls.out")" "0 0 repo(s), 0 unlistable, N s" "  a scope that lists no repo: none"
ls_ pub; check "$? $(cat "$T/ls.out")" "0 pub is an open scope: nothing to list" "  an open scope: one line, exit 0"
ls_ nope; rc=$?; CLAUDE_REPOS_JSON="$T/torn.json" "$S" listing node > /dev/null 2> "$T/err"; check "$rc $? $(grep -c 'torn.json cannot be read' "$T/err")" "2 2 1" "  no such scope, a torn registry: exit 2"
# git's stand-in: logs each call the listing makes with the road it has out, and sleeps in ls-files where told to
mkdir -p "$T/gitbin"; { echo '#!/bin/sh'; echo "real='$(command -v git)' log='$T/git.calls'"; cat <<'EOS'
case " $* " in *" core.fsmonitor=false "*) printf '%s\n' "$GIT_ALLOW_PROTOCOL $GIT_NO_LAZY_FETCH $5" >> "$log"
  [ -z "${SLEEP_GIT:-}" ] || [ "$5" != ls-files ] || exec sleep "$SLEEP_GIT" ;; esac
exec "$real" "$@"
EOS
} > "$T/gitbin/git"; chmod +x "$T/gitbin/git"
PATH="$T/gitbin:$PATH" ls_ good; check "$? $(LC_ALL=C sort -u "$T/git.calls" | tr '\n' ';')" "0 none 1 diff-tree;none 1 ls-files;none 1 ls-tree;none 1 rev-list;none 1 rev-parse;" "git is asked for a layout, files and commits alone, with no transport and no lazy fetch"
check "$(cat "$T/ls.open")" "open pub-knowledge: 0 file(s) on its main
open bare-anchor: 1 file(s) on its main
open np-knowledge: 1 file(s) on its main
open ne-knowledge: 1 file(s) on its main
open o-link: not read, $odd
7 open repo(s), 2 with no checkout here" "  each open repo with a checkout here: its main's count, or why it is not read; the rest counted, a guard-listed one in no row"
t0=$SECONDS; : > "$T/git.calls"; PATH="$T/gitbin:$PATH" SLEEP_GIT=20 SCOPE_PASS_LIST_SECONDS=5 ls_ good; rc=$?
check "$rc $(grep -c "unlistable, past the run's 5 s of git" "$T/ls.out") $([ $((SECONDS - t0)) -lt 15 ] && echo ended) $(grep -c ls-files "$T/git.calls")" "1 5 ended 1" "git asleep past the bound: that repo unlistable, and each one after it, git not asked again"
cat > "$T/listing.py" <<'PY'
import importlib.util, sys
from importlib.machinery import SourceFileLoader
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_loader("scope_pass", SourceFileLoader("scope_pass", sys.argv[1]))
sp = importlib.util.module_from_spec(spec); spec.loader.exec_module(sp)
info, _ = sp.resolve("good", "2026-03-01")
open(sys.argv[2], "w").write('{"repos": {')   # torn once resolve() has read it
files = sp.Listing(info["registry"], "good", 30.0)
print(*files.repos, "|", *(ascii(n) for n in sorted(files.ask("whole").names)), "|", len(files.ask("away").names), files.ask("nope"))
PY
check "$(CLAUDE_REPOS_JSON="$L" python3 "$T/listing.py" "$S" "$L")" "whole away linked-ignore hidden-one super | 'a.md' 'in-draft.md' 'out-draft.md' 'plan \\xe9.md' | 1 Listed(names=None, why='neither a repo of the scope nor an open one', now=0, ever=0)" \
  "the registry torn after resolve() read it: the same repos, each name as git has it"

# S18: `hist` holds each way a name can be in history alone; the open repos' cases name their own scopes
G() { git -C "$P/hist" "$@"; }; mk "$P/hist"; G mv a.md "new é.md"; G commit -qm mv; G rm -q "new é.md"; echo k > "$P/hist/k.md"
printf '[submodule "s"]\n\tpath = subm\n\turl = x\n\tignore = all\n' > "$P/hist/.gitmodules"; G update-index --add --cacheinfo "160000,$(G rev-parse HEAD),subm"
G add k.md .gitmodules; G commit -qm rm; G branch side; echo k2 > "$P/hist/k.md"; G commit -qam k2
G checkout -q side; echo s > "$P/hist/side.md"; G add side.md; G commit -qm s; G checkout -q main
G merge -q --no-commit side > /dev/null 2>&1; echo m > "$P/hist/merge-alone.md"; G add merge-alone.md; G commit -qm merge; G branch -q -D side
echo u > "$P/hist/stashed.md"; G stash -q -u; wt "$P/hist" "$P/hist/w"
echo d > "$P/hist/w/detached.md"; git -C "$P/hist/w" add detached.md; git -C "$P/hist/w" commit -qm d; rm -rf "$P/hist/w"
wt "$P/hist" "$P/hist/v"; echo o > "$P/hist/v/odd.md"; git -C "$P/hist/v" add odd.md; git -C "$P/hist/v" commit -qm o; rm -rf "$P/hist/v"
mv "$P/hist/.git/worktrees/v" "$P/hist/.git/worktrees/v 1"   # a name no ref may have: git's --all skips it
for r in o m other o-linked o-wt o-moved o-glob o-deep o-two o-far grp/plain; do mk "$P/$r"; done; mkdir -p "$P/grp/x/.dot" "$P/mono"; mk "$P/mono"; mkdir "$P/mono/sub"
G() { git -C "$P/o" "$@"; }; G branch side; G checkout -q side; echo s > "$P/o/side.md"; G add -A; G commit -qm s; echo u > "$P/o/untracked.md"   # `side` stays checked out
mk "$P/big"; mk "$P/big/in"; ln -s ../o-glob "$P/big/on"; ln -s ../o-linked/sub "$P/big/sub"; mkdir "$P/o-linked/sub"; ln -s big "$P/nest-l"; mk "$P/mono/cl/o"; ln -s mono/cl "$P/sub-l"
mk "$P/src"; git -C "$P/src" branch -m master; git clone -q "$P/src" "$P/o-master"
ln -s o-linked "$P/m-link"; ln -s ../../../o-deep "$P/grp/x/.dot/l"; ln -s o-glob "$P/client-a"; ln -s grp "$P/team-g"
wt "$P/m" "$P/of-m"; wt "$P/other" "$P/of-other"; wt "$P/gl" "$P/of-gl"; wt "$P/o-wt" "$P/m-wt"; wt "$P/o-moved" "$O/mv"; mv "$O/mv" "$P/m-moved"; wt "$P/o-two" "$P/grp/x/w"
mk "$P/shut-in/m"; mkdir -p "$P/torn/.git"
mkdir -p "$P/bk/[!]/ab"; ln -s ../../../o-glob "$P/bk/[!]/ab/l"
mk "$P/pick-a"; ln -s ../grp "$P/pick-a/data"; ln -s grp "$P/pick-g"
mkdir -p "$(cfg_own lighthouse)"; printf '%s\n' "$O/nas" > "$(cfg_own lighthouse/nas)"; mk "$P/far-in"; ln -s "$O/nas/x" "$P/far-l"; ln -s "$O/nas/x" "$P/far-in/l"   # no $O/nas: looked up, a link to nowhere
cat > "$T/open.py" <<'PY'
import importlib.util, os, subprocess, sys
from importlib.machinery import SourceFileLoader
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_loader("scope_pass", SourceFileLoader("scope_pass", sys.argv[1]))
sp = importlib.util.module_from_spec(spec); spec.loader.exec_module(sp)
P, O = sys.argv[2:4]
bad = 0
def listing(mine, other=(), limit=30.0, keys=()):
    keys = [*keys, "o", "o-link", "of-m", "of-other", "of-gl", "o-linked", "o-wt", "o-moved", "o-glob", "o-deep", "o-two", "o-far", "mono", "gl", "hist", "big", "big/in", "mono/cl/o", "o-master"]
    return sp.Listing({"repos": dict.fromkeys(keys, {}), "guarded": ["gl"], "scopes": {
        "mine": {"repos": ["hist", *mine], "confidential": True}, "two": {"repos": list(other), "confidential": True}}}, "mine", limit)
def case(what, got, want):
    global bad
    bad += got != want
    print("  ok " if got == want else "  FAIL", "", what, "" if got == want else f"\n       got:  {got}\n       want: {want}")
def shut(files, *keys):   # the keys not read
    return [k for k in keys or files.open_repos if files.ask(k).names is None]
hist = lambda *a: subprocess.run(["git", "-C", P + "/hist", *a], check=True, capture_output=True, text=True).stdout.strip()
f = listing([]); got = f.ask("hist")
want = {"a.md", "new \xe9.md", "k.md", ".gitmodules", "subm", "side.md", "merge-alone.md", "stashed.md", "detached.md", "odd.md"}
case("history: a first commit's file, a renamed one's old name, a deleted one, a merge's own, a stashed untracked one, a detached worktree's, a submodule told to be ignored", (got.names, got.ever), (want, len(want)))
case("  no open repo read, nor a confidential folder asked for, by that", (sorted(f.got), f.taken), (["hist"], None))
tip, root = hist("rev-parse", "HEAD"), hist("rev-list", "--max-parents=0", "main")
hist("replace", tip, root)
os.makedirs(P + "/hist/.git/info", exist_ok=True); open(P + "/hist/.git/info/grafts", "w").write(tip + "\n")
for k, v in {"diff.orderFile": "/nonexistent", "diff.renames": "copies", "log.diffMerges": "off", "diff.ignoreSubmodules": "all", "diff.relative": "true"}.items():
    hist("config", k, v)
case("  the same under a replace ref, a graft and the login's diff and log settings", listing([]).ask("hist"), got)

f = listing(["m"], ["other"])
case("open: main's files, no other branch's and no untracked one", f.ask("o"), sp.Listed(frozenset({"a.md"}), None))
case("  a link, a worktree of a member, of another scope's repo, of a guard-listed one: not read", (shut(f), {f.ask(k).why for k in shut(f)}), (["o-link", "of-m", "of-other", "of-gl"], {sp.ODD}))
case("  a guard-listed key, a member of another scope: refused", [listing([], ["o"]).ask(k).why for k in ("gl", "o")], ["neither a repo of the scope nor an open one"] * 2)
odd = shut(f)
for what, entry, *keys in [("a member that is a link to it", "m-link", "o-linked"), ("a member that is its worktree", "m-wt", "o-wt"), ("one moved by hand", "m-moved", "o-moved"),
                           ("a link a glob takes", "client-*", "o-glob"), ("an absolute glob's", P + "/client-*", "o-glob"),
                           ("a link a glob takes, with a repo and a link below its end", "nest-*", "o-linked", "o-glob", "big", "big/in"), ("one to a plain folder of a repo, with a repo in it", "sub-*", "mono", "mono/cl/o"),
                           ("a link a glob takes below a folder really called `[!]`", "bk/[!]/ab/?", "o-glob"),
                           ("a link under a dot-named folder, and a worktree, both two folders deep", "grp/x*", "o-deep", "o-two"),
                           ("a subfolder of it", "mono/sub", "mono"), ("a subfolder a glob takes", "mon*/sub", "mono"), ("a glob below it", "mono/s*", "mono")]:
    for where in ([entry], []), ([], [entry]):
        f = listing(*where)
        case(f"  {what}, in {'this' if where[0] else 'another'} scope: not read, the others are", ([k for k in shut(f) if k not in odd], {f.ask(k).why for k in keys}),
             (keys, {"a confidential scope's checkout"}))
case("  one a scope lists by a path in another home: not open", listing([], ["/srv/h/projects/o-far"]).ask("o-far").why, "neither a repo of the scope nor an open one")
case("  its worktree, that a scope lists so and the registry names: not read", listing([], ["/srv/h/projects/m-wt"], keys=["m-wt"]).ask("o-wt").why, "a confidential scope's checkout")
os.environ["GIT_DIR"] = P + "/m/.git"
case("  main by the repo's own word under a hook's GIT_DIR, which stays set", (listing([]).ask("o-master").names, os.environ.pop("GIT_DIR")), ({"a.md"}, P + "/m/.git"))
os.chmod(P + "/shut-in", 0)
for what, entry, why in [("a member in a folder that does not open", "shut-in/m", " does not open"), ("a glob over one", "shut-*", " does not open"), ("a link a glob takes to a plain group folder", "team-*", "s do not read: a link a glob could reach a repo through"),
                         ("a link on the way to what a glob takes", "team-*/m", "s do not read: a link a glob could reach a repo through"), ("a member git does not answer for", "torn", "s do not read: git rev-parse could not read it"),
                         *[(f"{w} under the NAS root", e, "s do not read: one leads under the NAS root, where nothing is looked up") for w, e in [("a member", "far-l"), ("a link a glob takes", "far-l*"), ("a link below a glob's folder", "far-i*"), ("a glob's own prefix", "far-l/*")]]]:
    f = listing([], [entry])
    case(f"  {what}: no open repo read", (len(shut(f)), f.ask("o").why, f.ask("hist").why), (len(f.open_repos), "a confidential scope's folder" + why, None))
os.chmod(P + "/shut-in", 0o700)
for path in (O + "/loop/hid", "/srv/a\0b"):   # the first raises in the core before Python 3.13, and reads as a folder that does not open since
    f = listing([], [path, "o"])
    case("  another scope's path that does not resolve: no open repo read, its own not called open, this scope's repos listed", (shut(f), "o" in f.open_repos, f.ask("hist").why), (f.open_repos, False, None))
case("  that a path no system call takes leaves no key told open", (f.open_repos, str(f.taken)), ([], "a confidential scope's path does not resolve"))
for what, entry in [("a plain group folder", "grp"), ("a member not on this host", "nowhere/m"), ("a glob that takes nothing here", "nowhere-*"),
                    ("a glob that takes no key as long as a link below its folder", "pick-?"), ("one of its links to a plain folder, with nothing longer to take", "pick-[!a-f]")]:
    case(f"  a scope that names {what}: the others read", shut(listing([], [entry])), odd)
f = listing([])
try:
    print("  FAIL  a walk past the bound ended", list(f.walk(P, "*-x", 0))); bad += 1
except sp.Unlisted as e:
    case("  a walk past the bound: no open repo read", str(e), "past the run's 30 s")
sys.exit(bool(bad))
PY
python3 "$T/open.py" "$S" "$P" "$O"; check $? 0 "each case of S18's own, above"; rm -f "$(cfg_own lighthouse/nas)"

echo "check and record — a path by the scope's own files (names-open S13)"
# A home of its own: `sec` and the anchor hold the files below, `pub-x` is an open repo with a checkout here. Names are terms
# still, so a row asks for the hit's kind: `file`, or none.
FH="$T/fh"; FP="$FH/projects"; own="$T/files.json"
put() { local r=$1 p; shift; for p in "$@"; do mkdir -p "$(dirname "$FP/$r/$p")"; echo "# x" > "$FP/$r/$p"; done; git -C "$FP/$r" add -A; git -C "$FP/$r" commit -qm put; }
for r in sec node-knowledge pub-x; do mk "$FP/$r"; done
put sec docs/plan.md docs/client-plan.md "docs/r&d+ops.md" docs/arch.excalidraw docs/Makefile docs/gone.md deals/term.docx deals/LICENSE modules/m/docs/deep-plan.md client/plan.md 'app/[id]/screen.tsx' \
  bin/deploy src/pay/ledger.py .mcp.json .env .gitignore .claude/skills/acme/SKILL.md .github/actions/setup/action.yml "web/(auth)/o'brien,x.ts" "app/[slug]/page.tsx" "docs/résumé.md" "документы/план.md" README.md src/app/main.py pkg/@acme/x.ts root-plan.md "docs/acme's_plan.md" components/button.tsx \
  .claude/rules/traps-own.md notes/2026-11-02.md lib/util/a.py "app/[k]/p's.tsx" 'app/routes/$slug.tsx' 'docs/{acme}.md' config.yml 'app/routes/$userId/edit.tsx' '$types/acme.d.ts'
git -C "$FP/sec" rm -q docs/gone.md; git -C "$FP/sec" commit -qm gone
put node-knowledge .claude/words.txt .claude/scope-pass.md .claude/workflow.json AGENTS.md dreams/2026-11-01.md dreams/2026-11-01-upstream.md dreams/2026-11-01-upstream-held.md \
  dreams/2026-11-01-receipt.json dreams/2026-11-01-receipt-held.json
put pub-x README.md AGENTS.md .gitignore modules/x/docs/plan.md lib/main.py rules/x.md modules/foo/bar.py templates/.mcp.json modules/x/lib/util/a.py "app/[slug]/page.tsx" modules/x/license "app/(site)/components/button.tsx" a/client/plan.md "web/app/[k]/p's.tsx" _config.yml
printf '{"repos": {"node-knowledge": {}, "sec": {"github": "acme/sec"}, "pub-x": {}}, "scopes": {"node": {"file": "n", "repos": ["node-knowledge", "sec"], "confidential": true}}}\n' > "$own"
own_rows() { HOME="$FH" forms="$own" rows file "$@"; }
check "$(own_rows 'docs/client-plan.md in sec' 'it moved docs/client-plan.md' 'sec-x' 'client-plan.md in sec' 'client-plan.md of node-knowledge' 'rules/x.md in sec')" \
  "held: ['docs/client-plan.md in sec', 'it moved docs/client-plan.md', 'client-plan.md in sec', 'client-plan.md of node-knowledge']; not: ['sec-x', 'rules/x.md in sec']" \
  "a file of the scope's by its path anywhere, by its base name in a text naming any repo of the scope: a file hit; an open repo's path: none"
check "$(own_rows 'client-plan.md moved, docs/gone-too.md')$(grep -c . "$T/rows.out")" none1 "  a base name with no repo named, a path in no listing: none"
own_rows 'see Docs/Client-Plan.md' > /dev/null
check "$(sed -n 1p "$T/rows.out" | sed 's/^[^:]*:1: //')" "names file Docs/Client-Plan.md (a file of sec)" "  the hit quotes the text's token and names the repo, never the listing's own path"
cat > "$T/files.py" <<'PY'
import importlib.util, json, os, re, sys, urllib.parse
from importlib.machinery import SourceFileLoader
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_loader("scope_pass", SourceFileLoader("scope_pass", sys.argv[1]))
sp = importlib.util.module_from_spec(spec); spec.loader.exec_module(sp)
P, sections, bad = sys.argv[2], sys.argv[3], 0
info, _ = sp.resolve("node", "2026-11-02")
def files(text, rule):
    return [t for _, kind, t in sp.hits_in(info, text, files=rule) if kind == "file"]
def case(what, got, want):
    global bad
    bad += got != want
    print("  ok " if got == want else "  FAIL", "", what, "" if got == want else f"\n       got:  {got}\n       want: {want}")
def held(what, *texts, rule=None):
    case(what, [t for t in texts if not files(t, rule or whole)], [])
def clear(what, *texts, rule=None):
    case(what, [(t, files(t, rule or whole)) for t in texts if files(t, rule or whole)], [])
whole = sp.FileRule(info)
clear("a text with no path", "Seen in sec twice. A retry helps there")
case("  lists nothing", whole.listing, None)
clear("  one with a path of none of its files", "sec: see modules/foo/other.py")
case("  reads no open repo", sorted(whole.listing.got), ["node-knowledge", "sec"])
held("sixteen ways to stand beside the name (FR1)", "moved from node-knowledge -> sec docs/client-plan.md", "node-knowledge's sec docs/client-plan.md", "`node-knowledge` `sec` docs/client-plan.md",
     "**sec**: sec docs/client-plan.md", "sec: sec's docs/client-plan.md", "node-knowledge sec docs/client-plan.md", "[sec](https://github.com/acme/sec) docs/client-plan.md",
     "[sec](https://github.com/acme/sec): docs/client-plan.md", "sec         docs/client-plan.md", "| sec | docs/client-plan.md |", "[sec](<docs/client-plan.md>)", "sec, docs/client-plan.md",
     "<code>sec</code>/docs/client-plan.md", "sec</b>/docs/client-plan.md", "sec -- docs/plan.md", "docs/plan.md, sec")
held("a dotted file at the root (FR2-1)", ".mcp.json in sec", "| .mcp.json | sec |", "./.mcp.json in sec", "sec's .env")
clear("  one an open repo has at its root too, an extension alone", ".gitignore in sec", "sec README.md", "sec: .md files", "any .json in sec")
held("a fence, a heading, a list, a tag, a bracket, whatever opens it (FR2-2 to FR2-12)", 'In sec:\n```python title="x"\ndocs/plan.md\n```', "In sec:\n```{.sh}\ndocs/plan.md\n```", "In sec:\n1. ```sh\n   docs/plan.md\n   ```",
     "In sec:\n\n```\ndocs/plan.md\n```", "## 1. sec\n\n- docs/plan.md", "docs/plan.md (https://github.com/acme/sec/pull/12)", "docs/plan.md (sec's repo)", '<a href="docs/plan.md">\nsec\n</a>', "> sec:\n>\n> - docs/plan.md",
     "sec:\n- [x] docs/plan.md", "docs/plan.md [sec]", "docs/plan.md in git" "@github.com:acme/sec.git", '<a href="docs/plan.md" class="x"><b>sec</b></a>', "sec [the plan](docs/plan.md)", "see \u201cclient/plan.md\u201d in sec")
clear("  an open repo's path, or one of no repo here, in the same places", '```python title="x"\nprint(1)\n```\n\nIn sec:\n\nA retry, as\nrules/x.md says', "Start here: modules/x/bin/y (sec hit it)",
      "- A hook; learned\n  in sec\n- modules/foo/bar.py: add a case", "| the hook | sec\n| rules/x.md | open", "- No change in sec\n- modules/foo/bar.py: add a case", "Learned in sec -- .claude/rules/traps-x.md",
      '"rules/x.md" says the retry moved from open -> sec', "sec: `~" "/.ssh/config`", "sec-web/docs/x.md, my_sec/docs/x.md", "sec read/write split")
held("a dotted path after a dash that is the scope's (FR2-15), a folder of two parts or more", "Learned in sec -- .claude/rules/traps-own.md", "Learned there \u2014 .claude/rules/traps-own.md", "sec .claude/skills/acme", "sec: .github/actions/setup/")
held("a bracket in or around the path, which ends a form", "sec/[id]/screen.tsx", "[sec]/docs/plan.md", "[sec](https://x.test)/docs/plan.md")
held("a diff's sides, a root, a variable in front", "diff --git a/docs/client-plan.md b/docs/client-plan.md", "+++ b/docs/client-plan.md", "/workspace/docs/client-plan.md in sec", "file:///w/docs/client-plan.md", "$REPO/docs/client-plan.md in sec",
     "${REPO}/docs/client-plan.md", "x=$REPO/docs/client-plan.md", "../docs/client-plan.md", "C:/w/docs/client-plan.md")
clear("  no other prefix, nor an address of another site or repo", "pub-x/docs/client-plan.md", "backup/docs/client-plan.md", "https://github.com/pub/x/blob/main/docs/client-plan.md in sec", "github.com/pub/x/blob/main/docs/client-plan.md", "/workspace/root-plan.md/x")
held("a listed name with what ends a token in it, by its whole path, a tail or its base name", "see `app/[id]/screen.tsx`", "see (app/[id]/screen.tsx:12)", "[x](/w/app/[id]/screen.tsx)",
     "+++ b/App/[id]/screen.tsx", "app/\\[id\\]/screen.tsx", "app/%5Bid%5D/screen.tsx", "$REPO/web/(auth)/o'brien,x.ts", "o'brien,x.ts in sec", "(auth)/o'brien,x.ts",
     "${REPO}/app/[id]/screen.tsx", "[sec](https://x.test)/app/[id]/screen.tsx", "-app/[id]/screen.tsx", "_app/[id]/screen.tsx_", "~~app/[id]/screen.tsx~~", "app/[id]/screen.tsx--merged",
     "app/[id]//screen.tsx", "app/&#91;id&#93;/screen.tsx", "Stra\u00dfe: app/[id]/screen.tsx, re\u0301")
held("  behind a command, a placeholder, with a possessive in it", "$(git rev-parse --show-toplevel)/app/[id]/screen.tsx", "f'{repo}/app/[id]/screen.tsx'", "see docs/acme's_plan.md", "/w/(n)/app/[id]/screen.tsx",
     "file:///w/app/[id]/screen.tsx", "_see app/[id]/screen.tsx_")
loose = ["modules/<name>/", "modules/{a,b}/", "app/(x)/[slug]/", "modules/${NAME}/", "modules/\u2026/", "https://github.com/pub/x/blob/<sha>/", "/w/<name>/", "C:/w/{n}/", "../{repo}/", "acme/sec/<branch>/", "x<y>/",
         "modules/{a}-{b}/", "foo_<n>/", "x@{v}/", "modules/${{ m.x }}/", "modules/&lt;the name&gt;/", "modules/\\<name\\>/", 'modules/"$m"/', "modules/'*'/", "modules/`x`/", "modules/$(basename $d)/", "modules/x?/", "modules/[x](https://x.test)/", ".../", "modules/.../",
         "modules/@(a|b)/", "modules/!(x)/", "modules/\\u003cname\\u003e/", "modules/%2A/", "%2A%2A/", "modules/&#42;/", "modules/%3Cname%3E/",
         "modules/*/", "`modules/**/", "**/", "*/", "pub*/", "/w/*/", "~" "/w/*/", "- item `*/", "*really* pub*/", '{"glob":"**/', "-g'**/", '"!**/', ".+/", "modules/\\*/",
         "**Path:**/w/", "*Path:*/w/", "**sec's**/", "**[the repo](https://x.test)**/", "**`$REPO`**/", '**"w"**/', "_**/w/", "-**/w/", "\u770b**/w/", "***b:***/w/", "**a *b***/w/", "`pub*/w/"]
clear("a slash behind a star or a glued bracket, a root or none: an open repo's path at any depth, its folder or its file, passes", *(a + p for a in loose for p in ("docs/plan.md", "lib/util/", "app/[k]/p's.tsx")),
      "Edit app/(site)/components/button.tsx", "Run `**/docs/plan.md` with **care**", "find . -path '*/docs/plan.md' -o -name '*.md'", "`*.py`, `pub*/docs/plan.md`", "docs/*/plan.md", "`**/docs/plan.md`, `lib**`", r"\303\7 \377", '"Files:\\nmodules/x/docs/plan.md"', r"modules\/*\/docs\/plan.md", "$'Touches:\\nmodules/x/docs/plan.md'", "main...HEAD")
held("  one the scope alone has is held behind each, whatever closes it", *(a + p + z for a in loose for p in ("docs/client-plan.md", "app/[id]/screen.tsx") for z in ("", "**", "** is", "*/", "`", " is\nthe draft**")),
     "**/root-plan.md", "web/[a]/app/[id]/screen.tsx", "*the plan is in\nthis repo*/docs/client-plan.md", "**see\nthe repo:**/docs/client-plan.md", '"Files:\\ndocs/client-plan.md.\\nnext"', "docs/client-plan.md...")
held("  an underscore's emphasis that closes a line on", "_docs/client-plan.md is\nthe draft_", "**__docs/client-plan.md is\nit__**", "_app/[id]/screen.tsx is\nit_")
clear("  a tail behind a prefix, a folder really called `B`", "/w/docs/deep-plan.md", "*/pay/ledger.py", "B/docs/client-plan.md")
clear("  an open repo's own name with a lead underscore", "see _config.yml here", "sec: `_config.yml`")
clear("  an open repo's path behind any written line break", *(w + "modules/x/docs/plan.md" for w in ("Files:\\n\\n", "Files:\\r\\n", "Files:\\n\\t", '{"s": "Two moved:\\n\\n', '"\\u201cmove it\\u201d\\n', "the team's\\n", "Option B:\\n")))
clear("  whatever mark follows it, behind a pattern's escape or in a shell's own quote", '{"b": "Changed:\\n\\n**modules/x/docs/plan.md**"}', '{"d": "@@ -1 +1 @@\\n-modules/x/docs/plan.md"}', '"Changed:\\n\\n@modules/x/docs/plan.md"',
      *(w + "modules/x/docs/plan.md" for w in ("sed 's#\\b", "rg '\\s", "printf '\\0", "r'\\A", "echo $'", 'echo $"',
      r"awk '\x27", r"sed 's#\(.*\)#\1", r"rg 'File:\s", r"rg 'modules/\w+/", r"modules/\d{4}/", '"modules/\\\\S+/')),
      r"p.match(/\bmodules\/x\/docs\/plan\.md/)", r"p.match(/^modules\/x\/docs\/plan\.md/)")
held("  a drive behind a written break or an underscore, a share by its address, a root's anchor, a dot file in a pattern", '{"t": "Files:\\nC:\\\\dev\\\\docs\\\\plan.md"}', r"Moved _C:\dev\docs\plan.md_ today", r"On \\192.0.2.5\share\docs\plan.md", r"\2024\docs\plan.md",
     r"p.match(/^\/docs\/plan\.md/)", r"rg '\b\.mcp\.json\b' .")
clear("  a folder called by a number is no escape", r"Copied v\1\config.yml over", r"releases\12\root-plan.md", r"C:\releases\12\root-plan.md")
held("  a folder really called by a variable's name", "Fixed $userId/edit.tsx", "$types/acme.d.ts", "$X/$types/acme.d.ts")
held("  the scope's own behind each", '{"b": "Changed:\\n\\n**docs/client-plan.md**"}', '{"d": "@@ -1 +1 @@\\n-docs/client-plan.md"}', r"grep -rnE '\bdocs/client-plan\.md\b' .", r"printf 'docs/client-plan.md\0docs/x.md\0'", "echo $'docs/client-plan.md'", r"printf 'docs/client-plan.md\x00'", r"awk '{print \x27docs/client-plan.md\x27}'", r"rg 'modules/\w+/docs/client-plan.md'",
     r"p.match(/\bdocs\/client-plan\.md\b/)", r"C:\2024\docs\plan.md", r"C:\w\docs\plan.md")
held("  the scope's own behind one, and below a Windows folder a written break looks like", *(w + "docs/client-plan.md" for w in ("Files:\\n\\n", "Files:\\r\\n", "the team's\\n")), *(w + r"docs\client-plan.md" for w in ("C:\\repo\\", "C:\\w\\new\\", "C:\\$x\\tmp\\", r"%22\n\r1" "\\")))
held("  a root file behind a variable whose name folds longer", "$GR\u00d6\u00dfE/root-plan.md")
odd = ("docs/client-plan.md", "app/[id]/screen.tsx", "web/(auth)/o'brien,x.ts", "docs/acme's_plan.md", "docs/r&d+ops.md", "app/routes/$slug.tsx", "docs/{acme}.md", "docs/r\u00e9sum\u00e9.md")
as_written = {"plainly": str, "in a link": urllib.parse.quote, "in a page": lambda p: re.sub(r"[^\w/.-]", lambda m: f"&#{ord(m[0])};", p), "in JSON": lambda p: json.dumps(p.translate({c: f"%u{c:04x}" for c in map(ord, "&'")})).strip('"').replace("%u", "\\u"),
              "in a shell or a pattern": lambda p: re.sub(r"[^\w/-]", lambda m: "\\" + m[0], p)}
for how, write in as_written.items():
    held(f"  any name's characters, written {how}", *(a + write(p) + z for p in odd for a, z in (("", ""), ("a/", ":12"), ("/w/", "\u2014x"), ("modules/<n>/", "*/"), ("**_", " is"), ("\\n", "\\n"))))
held("  a folder of any name, whatever follows its slash", *(p + z for p in ("src/pay/", "app/[id]/", "web/(auth)/") for z in ("", "*.tsx", "**/*.tsx", "{a,b}.tsx", ": x", "\u2014moved", "\u2026")))
held("  a bracket or a quote at a word's start is a root, or a tag: an open repo's whole path alone excuses it", "<repo>/docs/plan.md", "$(pwd)/docs/plan.md", "{{ repo }}/docs/plan.md", "_${REPO}/docs/plan.md_", "see:${REPO}/docs/plan.md", "-{repo}/docs/plan.md", '"$REPO"/docs/plan.md',
     "docs/<b>plan.md</b>", "modules/<b>m</b>/docs/deep-plan.md", "**Path:** /w/docs/plan.md", "*docs/plan.md*")
held("  a character none sees, a line's last backslash, a pattern's dot", "docs/plan.md\u200b is", "docs/\u00adplan.md", "\ufeffdocs/plan.md", "It moved docs/plan.md\\\nthen", "docs/plan.md\\, then", "grep 'docs/plan\\.md' x")
clear("  behind another prefix, short of its end, or an open repo's too", "pub-x/app/[id]/screen.tsx", "app/[id]/screen.tsx2", "app/[id]/other.md", "app/[id]/_components/x.tsx", "app/[id]/__tests__/x.tsx", "app/[id]/~x.ts", "o'brien,x.ts", "app/[slug]/page.tsx")
held("a name git quotes byte by byte", '"docs/r\\303\\251sum\\303\\251.md"', 'diff --git "a/docs/r\\303\\251sum\\303\\251.md" "b/docs/x.md"', '{"p": "a/docs/r\\\\303\\\\251sum\\\\303\\\\251.md"}')
held("another letter case, a doubled slash, a dot folder, an accent composed or not", "docs/Client-Plan.md", "docs//client-plan.md", "docs/./client-plan.md", "docs/x/../client-plan.md", "docs/r\u00e9sum\u00e9.md", "docs/re\u0301sume\u0301.md", "ДОКУМЕНТЫ/план.md")
held("a mark glued on, a line, an anchor, a query", *("docs/client-plan.md" + x for x in ("\u2014merged", "\u2013x", "&x", "+x", ":12", ":12-20", "#L4", "?plain=1", "\u2026", ".", "\u2192https://x.test/a", "+https://x.test/a", "--https://x.test/a")), "main:docs/client-plan.md", "path=docs/client-plan.md",
     "https://x.test/a\u2014docs/client-plan.md", "docs%2Fclient-plan.md", "docs\\client-plan.md", "main:pkg/@acme/x.ts:12")
held("  a listed name that holds one: whole", "docs/r&d+ops.md", "a/docs/r&d+ops.md:12", "docs/R&amp;D+ops.md")
held("a tail of two parts or more", "docs/deep-plan.md", "m/docs/deep-plan.md in sec")
held("like for like: a whole path an open repo has as a tail alone, a deleted file", "docs/plan.md", "see docs/gone.md")
clear("  a tail or a base name it has too, an absolute path that is one of its own", "util/a.py", "main.py in sec", "/w/modules/x/docs/plan.md", "a/client/plan.md")
held("a base name with no dot that is a file's by its look", "sec Makefile")
clear("  a bare word, a route, a word in capitals", "sec deploy", "sec: the docs", "sec: run /deploy next", "sec: GET /deploy", "sec DEPLOY=1")
clear("  one an open repo has in another letter case", "sec LICENSE")
held("a base name by any name of a repo of the scope's, one GitHub alone has too", "client-plan.md in other-kit", rule=sp.FileRule(dict(info, **{"repo-names": ["other-kit"]})))
case("a file of a guard-listed repo: held and named directly (names-open S19)", files("docs/client-plan.md", sp.FileRule(dict(info, registry=dict(info["registry"], guarded=["sec"])))),
     ["docs/client-plan.md (a file of sec)"])
case("a guard-listed open repo never excuses a shared filename", files("sec README.md", sp.FileRule(dict(info, registry=dict(info["registry"], guarded=["pub-x"])))),
     ["README.md (a file of sec)"])
clear("what every anchor has, whole, as a tail or by base name", *(f"node-knowledge: {p}{n}" for n in ("2026-11-01.md", "2026-11-01-upstream.md", "2026-11-01-upstream-held.md", "2026-11-01-receipt.json", "2026-11-01-receipt-held.json") for p in ("dreams/", "", "/w/dreams/")),
      *(f"node-knowledge: {p}{n}" for n in ("words.txt", "scope-pass.md", "workflow.json") for p in (".claude/", "", "a/.claude/")))
held("  a day's file elsewhere is no convention", "notes/2026-11-02.md", "sec 2026-11-02.md")
clear("  the sections a scope's pass reads", *(open(f"{sections}/{n}.md", encoding="utf-8").read() for n in ("evolve-scope", "dream-scope")))
open(P + "/node-knowledge/dreams/2026-11-01-acme-merger.md", "w").close()   # untracked
held("  a day's file with a topic is none", "dreams/2026-11-01-acme-merger.md in sec", "2026-11-01-acme-merger.md in sec", rule=sp.FileRule(info))

os.rename(P + "/sec", P + "/away")
rule = sp.FileRule(info)
held("a repo of the scope that cannot be listed: every path-shaped token of a text naming any of them", "rules/any.md in sec", "node-knowledge\n\nmodules/foo/bar.py", "acme/sec: notes.txt", "in -srv-x-projects-sec/1.jsonl, x.csv", *(f"sec: {p}bin/deploy" for p in ("", "a/", "/srv/w/", "$REPO/", "C:/w/")), rule=rule)
case("  saying which and why", files("sec, notes.txt", rule), ["notes.txt (any path: sec cannot be listed, no checkout here)"])
clear("  never a text that names none, nor what is no path", "rules/any.md", "sec `~" "/.ssh/config`", "sec https://x.test/a.md", "sec on claude/h1/2026-12-24-topic, claude/h1/2026-12-24-move.documentation", "sec ~" "/.claude/settings.json", "sec read/write, e.g. v1.2", "git" "@github.com:acme/sec.git", rule=rule)
case("  a listing that cannot be made: the same, no traceback", files("sec, notes.txt", sp.FileRule(dict(info, registry=dict(info["registry"], scopes={"node": {"repos": ["/srv/a\0b"], "confidential": True}})))),
     ["notes.txt (any path: the scope cannot be listed, a path in the registry does not resolve)"])
os.rename(P + "/away", P + "/sec"); os.rename(P + "/node-knowledge/.git", P + "/off.git")
held("  the anchor as any other", "sec: rules/any.md", rule=sp.FileRule(info))
os.rename(P + "/off.git", P + "/node-knowledge/.git"); os.rename(P + "/pub-x", P + "/away")
held("an open repo that cannot be read excuses nothing", "sec README.md", rule=sp.FileRule(info))
os.rename(P + "/away", P + "/pub-x"); os.rename(P + "/pub-x/.git/HEAD", P + "/away")
case("  one with a checkout here that does not read: the hit says so", files("sec README.md", sp.FileRule(info)), ["README.md (a file of sec; 1 open repo(s) here not read)"])
os.rename(P + "/away", P + "/pub-x/.git/HEAD")
case("proof's read lists nothing", [sp.leak_hits(info, "see docs/client-plan.md"), sp.leak_hits(info, "see sec"), sp.leak_hits(info, "see sec/docs/client-plan.md")], [False, False, True])
# S8 exit-code check over S7/S13 rows + grouped key and full branch passing beside a real file path
import subprocess
def exit_of(text):
    p = os.path.join(P, "exit-check.md")
    open(p, "w").write(text + "\n")
    r = subprocess.run([sys.argv[1], "check", "node", p], capture_output=True, text=True)
    return r.returncode
case("S7/S13 exit codes: bare names, grouped key and branch pass (0); paths and listed files hold (1)",
     [exit_of("sec"), exit_of("node-knowledge"), exit_of("grp/kit"), exit_of("claude/h1/2026-12-23-topic in sec"),
      exit_of("sec/docs/client-plan.md"), exit_of("see docs/client-plan.md"), exit_of("sec client-plan.md")],
     [0, 0, 0, 0, 1, 1, 1])
# D2-A: the scope's own node hosts are held in prose, never as a branch's segment, where main's name terms held them; in
# certified bytes only `<scope>-agent`, so no node's config turns a day judged clean into a leak (R13)
real, nodes = sp.common.nodes_here, [None, None]
def fake(reg, scoped=None, **kw):
    if nodes[1] is None and scoped is not None:
        scoped.update({"yardbox": "node", "sec-peer": "node", "sec": "node", "sec-dark": "node", "else-agent": "else"})
    return {} if nodes[1] else {"sec-dark": None, "sec-peer": "node"}, nodes[1], {}
sp.common.nodes_here = fake
kinds = lambda text, i=info: sorted({(k, t) for _, k, t in sp.hits_in(i, text)})
case("a node's own host: held alone", [kinds("ran on Node-Agent today"), kinds("ran on sec-peer"), sp.leak_hits(info, "ran on node-agent")],
     [[("host", "node-agent")], [("host", "sec-peer")], True])
case("  one whose folder names no ssh: held too", [kinds("ran on sec-dark")], [[("host", "sec-dark")]])
case("  in a branch: shown in full", [kinds("see claude/node-agent/2026-12-20-retry and origin/claude/sec-peer/day-fix")], [[]])
case("  nor one its builder row's name begins", [kinds("see claude/node-agent-gpt/2026-12-30-topic"), kinds("ran on node-agent-gpt")], [[], [("host", "node-agent")]])
def older(reg):
    return {}, None, {}
sp.common.nodes_here = older
case("  a core whose nodes_here takes no `scoped`: not ready, said, no traceback", ["update the regatta plugin" in (sp.own_nodes(info["registry"])[1] or "")], [True])
sp.common.nodes_here = fake
case("  not under a dot folder, nor beside the branch", [kinds("/w/.claude/node-agent/x"), kinds("claude/node-agent/2026-12-20-retry ran on node-agent")],
     [[("host", "node-agent")]] * 2)
case("  a peer of another name, another scope's node, a host called as a repo is: no term", [kinds("ran on yardbox, else-agent and sec")], [[]])
case("  a peer this host knows never turns certified bytes into a leak", [sp.leak_hits(info, "ran on sec-peer and yardbox")], [False])
reg = info["registry"]; scopes = dict(reg["scopes"]); scopes["node"] = dict(scopes["node"], yard="node-vm", hosts=["node-shared", "plainbox"])
scopes["opn"] = {"repos": [], "hosts": ["node-shared"]}
here = dict(info, registry=dict(reg, scopes=scopes))
case("  a host the registry gives the scope alone: held, in certified bytes not", [kinds("on node-vm", here), kinds("on node-shared and plainbox", here), sp.leak_hits(here, "on node-vm")],
     [[("host", "node-vm")], [], False])
nodes[1] = "a node folder does not read"
def told(text):
    try:
        return kinds(text)
    except sp.NodesError:
        return "no verdict"
case("  nodes that cannot be told: no verdict, and certified bytes read as before", [told("any text"), sp.leak_hits(info, "ran on sec-peer"), sp.leak_hits(info, "on node-agent")],
     ["no verdict", False, True])
nodes[1] = None
fold = dict(here, keys=[*info["keys"], "acme.ai"], registry=dict(reg, scopes=dict(scopes, node=dict(scopes["node"], yard="acme-ai-vm"))))
case("  one named after a repo as a host's name folds it (`acme.ai` is `acme-ai`): held", [kinds("on acme-ai-vm", fold), kinds("acme.ai moved", fold), sp.leak_hits(fold, "on acme-ai-vm")],
     [[("host", "acme-ai-vm")], [], False])
acc, home, lines = P + "/acc.json", os.environ.get("HOME"), sp.common.config_lines
open(acc, "w").write('{"accounts": [{"label": "node-seat", "home": "~node/.claude"}, {"label": "sec-seat", "home": "/w/s1"}, {"label": "plain-1", "home": "/w/claude-1"}]}')
os.environ["ACCOUNTS_FILE"] = acc; os.environ["HOME"] = P + "/node-build"
sp.common.config_lines = lambda key: ["sec-vm", "plainhost"] if key == "lighthouse/hosts" else lines(key)
said = sp.fleet_context(info)[0]
case("  a login, its home, a home folder and a host named after the scope or a repo: never called the owner's",
     [w in said for w in ("node-seat", "~node", "node-build", "sec-seat", "/w/s1", "sec-vm")], [False] * 6)
case("    the others are", [w in said for w in ("plain-1", "/w/claude-1", "plainhost")], [True] * 3)
os.environ["HOME"] = home
def own(text, scopes=None, *flags):
    p, env = os.path.join(P, "own-check.md"), dict(os.environ)
    if scopes:
        env["CLAUDE_REPOS_JSON"] = P + "/own-reg.json"
        json.dump(dict(reg, scopes={**reg["scopes"], **scopes}), open(env["CLAUDE_REPOS_JSON"], "w"))
    open(p, "w").write(text + "\n")
    r = subprocess.run([sys.argv[1], "check", "node", p, "--json", *(flags or ["--own-name"])], capture_output=True, text=True, env=env)
    return r.returncode if r.stdout.startswith("{") else r.stderr[-300:]
case("--own-name: a file beside a repo's name or the scope's holds; the name, or the file on another line, passes",
     [own("In sec, docs/client-plan.md says May"), own("In node, docs/client-plan.md says May"), own("sec moved"), own("sec moved\nsee docs/client-plan.md")], [1, 1, 0, 0])
wl = P + "/node-knowledge/.claude/words.txt"; words = open(wl).read()
open(wl, "w").write(words + "\nre:alpha[\\s\\S]{0,200}beta\n")
case("  a bounded pattern is judged on the text as written, never across the lines left out",
     [own("sec alpha\n" + "a line of filler\n" * 20 + "sec beta"), own("sec alpha\nsec beta")], [0, 1])
open(wl, "w").write(words)
case("  as a packet's index names a lens file a member lacks: on one line refused, in two fields not",
     [own(json.dumps({"what": "client-plan.md of 1-sec"}, indent=1)), own(json.dumps({"what": "client-plan.md", "repo": "1-sec"}, indent=1))], [1, 0])
by_path = {"node": {"repos": ["node-knowledge", P + "/sec"], "confidential": True}}
case("  a repo the scope lists by its path: by its name too", [own("In sec, docs/client-plan.md says May", by_path), own("sec moved", by_path)], [1, 0])
case("    and an unlisted path by that name, as by a key", [own(t, by_path) for t in ("see sec/planned/new.md", "see node-knowledge/planned/new.md")], [1, 1])
odd = dict(reg, repos={**reg["repos"], "/srv/a\0b": {}, P + "/sec": {}}, scopes=by_path)
case("  one registered key that is no path hides no other", [sp.taken_keys(odd, "node")], [["node-knowledge", "sec", P + "/sec"]])
case("  a form feed is a line end to it, as to the scan", [sp.beside_names(info, "a\fb\nsec moved").splitlines()], [["", "", "sec moved"]])
no_rule = sp.common.names_scope; del sp.common.names_scope
case("  a core from before names_scope: a prompt that names no host, login or home", [sp.fleet_context(info)[1]], [[]])
sp.common.names_scope = no_rule
os.symlink(P + "/loop", P + "/loop")
for what, entry in (("a link loop", P + "/loop/x"), ("a NUL", "/srv/a\0b")):
    another, mine = {"else": {"repos": [entry], "confidential": True}}, {"node": {"repos": ["node-knowledge", entry, P + "/sec"], "confidential": True}}
    case(f"an entry that is {what}, another scope's or its own: a verdict, never a traceback",
         [own("pub-x moved", s, *f) for s in (another, mine) for f in ((), ("--json",))] + [own("In sec, docs/client-plan.md says May", mine)], [0] * 4 + [1])
    for s in (another, mine):   # what the judge is told is read before it is asked
        sp.fleet_context(dict(info, registry=dict(reg, scopes={**reg["scopes"], **s})))
os.unlink(P + "/loop")
del os.environ["ACCOUNTS_FILE"]; sp.common.config_lines = lines
here_mods = {d.name for d in __import__("pathlib").Path(sys.argv[1]).resolve().parents[2].iterdir() if (d / ".claude-plugin").is_dir()}
case("each module here is named to the judges as the owner's own tooling (D3)", [sorted(here_mods - set(sp.OWN_MODULES)), *(sp.OWN_TOOLING in c for c in (sp.JUDGE_CONTEXT, sp.UP_CONTEXT))], [[], True, True])
sp.common.nodes_here = real
sys.exit(bool(bad))
PY
HOME="$FH" CLAUDE_REPOS_JSON="$own" python3 "$T/files.py" "$S" "$FP" "$D/skills/aurora/sections"; check $? 0 "each case of S13's own, above"
python3 -c 'print("*" * 200000 + " x.md\n\n" + "\\" * 200000 + " x.md")' >> "$T/long.md"
check "$(HOME="$FH" CLAUDE_REPOS_JSON="$own" python3 "$T/long.py" "$S" "$T/long.md")" "1 read" "S7's long runs again, and one of stars or backslashes, over a listing: read to the end inside 60 s"

echo "check --judge --json — a brief leaving the node (confidential-reach S5)"
# The judge is the gate's scope.brief row, read from a table of the suite's own; `claude` is a stand-in
# that logs each call and answers leak when the text says Larkspur (a made-up client's city).
cat > "$T/models.json" <<'EOF'
{"defaults": {"claude": {"model": "opus"}},
 "sites": {"scope.brief": {"kind": "classify", "provider": "claude", "model": "sonnet"},
           "other.site": {"kind": "classify", "provider": "off", "when_off": "skip"}}}
EOF
cat > "$T/claude" <<'EOF'
#!/bin/sh
# as the gate calls it: `-p` and a `--json-schema` the reply follows, or the stand-in refuses as claude would
case " $* " in *" -p "*) ;; *) echo "claude stand-in: no -p" >&2; exit 2 ;; esac
case " $* " in *" --json-schema "*) ;; *) echo "claude stand-in: no --json-schema" >&2; exit 2 ;; esac
in=$(cat); echo call >> "$(dirname "$0")/claude.calls"; printf '%s\n' "$in" > "$(dirname "$0")/claude.prompt"
case "$in" in *Larkspur*) v=leak;; *) v=clean;; esac
printf '{"type": "result", "is_error": false, "total_cost_usd": 0.004, "modelUsage": {"claude-haiku-5-5": {}, "claude-sonnet-5-6": {}}, "structured_output": {"text": "%s"}}\n' "$v"
EOF
chmod +x "$T/claude"
export GATE_LOG="$T/gate.jsonl"
J() { GATE_TABLE="${TABLE:-$T/models.json}" CLAUDE_BIN="${CB:-$T/claude}" "$S" check node "$f" --judge --json 2> "$T/judge.err"; }
key() { python3 -c 'import json, sys; d = json.loads(sys.stdin.read().strip().splitlines()[-1]); print(" ".join(str(d.get(k)) for k in sys.argv[1:]))' "$@"; }
printf 'Task: add a retry to the uploader\nWhy: the nightly job drops a file now and then\n' > "$f"
out=$(J); check "$? $(echo "$out" | key scan judge site provider model)" "0 clean clean scope.brief claude sonnet" "a clean brief: the scan and the judge both clean, exit 0"
check "$(echo "$out" | key sha256)" "$(shasum -a 256 "$f" | cut -d' ' -f1)" "  the sha256 of the bytes judged"
check "$(echo "$out" | key model_served) $(tail -1 "$GATE_LOG" | key model model_served)" "['claude-sonnet-5-6'] sonnet ['claude-sonnet-5-6']" \
  "  asked by alias, the id that served in the verdict and in the gate's log, the CLI's own Haiku calls left out"
check "$(echo "$out" | key cost_usd) $(wc -l < "$T/claude.calls" | tr -d ' ')" "0.004 1" "  its cost, one judge call"
check "$(grep -c '"site": "scope.brief"' "$GATE_LOG")" 1 "  logged as the gate logs every classify"
grep -q 'owner who runs these agent sessions' "$T/claude.prompt"; check $? 1 "  no owner named where the config names none"
# the owner and the fleet are named to the judge from the config dir (fleet_context), a name of the node's left out
mkdir -p "$(cfg_own regatta)" "$(cfg_own lighthouse)"
printf 'Robin Avery\n' > "$(cfg_own regatta/owner)"
printf 'studio\nplumword-agent\n' > "$(cfg_own lighthouse/hosts)"
printf '{"accounts": [{"label": "acct-b", "home": "~acct-b/.claude"}, {"label": "plumword-seat"}]}\n' > "$T/fleet-accounts.json"
out=$(ACCOUNTS_FILE="$T/fleet-accounts.json" J); check "$? $(echo "$out" | key judge)" "0 clean" "a brief with an owner and a fleet configured: judged"
check "$(grep -c 'named Robin Avery\.' "$T/claude.prompt") $(grep -c 'host names: [a-z0-9., -]*studio' "$T/claude.prompt") $(grep -c 'logins are acct-b, ~acct-b/.claude\.' "$T/claude.prompt") $(grep -c "home folder is $HOME " "$T/claude.prompt")" "1 1 1 1" \
  "  the judge is told the owner's name, the fleet's hosts and logins and the home folder"
check "$(grep -ic 'plumword-agent\|plumword-seat' "$T/claude.prompt")" 0 "  never a host or login the scan's terms hit (a word of the node)"
grep -q 'not the confidential project.s client' "$T/claude.prompt"; check $? 0 "  and asked to read the owner's own tooling as clean (JUDGE_ASK)"
rm -f "$(cfg_own regatta/owner)" "$(cfg_own lighthouse/hosts)"
printf 'Task: add a retry to the uploader\nWhy: the Larkspur depot drops a file now and then\n' > "$f"
out=$(J); check "$? $(echo "$out" | key scan judge)" "1 clean leak" "a brief the scan passes and the judge calls a leak: exit 1"
grep -q 'judge (claude, sonnet): leak' "$T/judge.err"; check $? 0 "  said on stderr"
: > "$T/claude.calls"
printf 'Task: retry the uploader\nWhy: PLUMWORD asked\n' > "$f"
out=$(J); check "$? $(echo "$out" | key scan hits judge)" "1 hits 1 None" "a scan hit: exit 1, no judge"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" 0 "  the judge never sees what the scan refused"
check "$(echo "$out" | grep -c PLUMWORD) $(grep -c PLUMWORD "$T/judge.err")" "0 1" "  the verdict names no term (it goes into an open repo); stderr does"
printf 'Task: add a retry to the uploader\n' > "$f"
TABLE="$T/no-row.json"; printf '{"sites": {"other.site": {"kind": "classify", "provider": "off"}}}\n' > "$TABLE"
out=$(TABLE="$TABLE" J); check "$? $(echo "$out" | key scan judge)" "2 clean error" "no scope.brief row: exit 2, never a pass"
grep -q 'no row for scope.brief' "$T/judge.err"; check $? 0 "  naming the missing row"
printf '{"sites": {"scope.brief": {"kind": "classify", "provider": "off", "when_off": "skip"}}}\n' > "$TABLE"
out=$(TABLE="$TABLE" J); check "$? $(echo "$out" | key judge)" "2 error" "a row off with when_off skip: exit 2 — no judge is no pass"
unset TABLE   # the two cases below judge with the good table: each fails on the claude it names alone
printf '#!/bin/sh\necho "not json"\n' > "$T/bad-claude"; chmod +x "$T/bad-claude"
out=$(CB="$T/bad-claude" J); check "$? $(echo "$out" | key judge)" "2 error" "a judge that answers no JSON: exit 2"
grep -q 'no row for scope.brief\|row is off' "$T/judge.err"; check $? 1 "  by the reply, not the table"
out=$(CB="$T/no-such-claude" J); check "$? $(echo "$out" | key judge)" "2 error" "no claude at all: exit 2"
grep -q 'no row for scope.brief\|row is off' "$T/judge.err"; check $? 1 "  by the missing claude, not the table"
: > "$T/claude.calls"
printf 'Task: retry the uploader\nWhy: the Node asked\n' > "$f"
out=$(J); check "$? $(echo "$out" | key scan judge scope) $(wc -l < "$T/claude.calls" | tr -d ' ')" "0 clean clean node 1" "a brief naming the scope itself: scan clean, judged clean, scope named in --json (names-open S8)"
out=$("$S" check node "$f" --json 2>/dev/null); check "$? $(echo "$out" | key scan scope)" "0 clean node" "  without --judge: clean, scope named"
out=$(CLAUDE_BIN=/nonexistent "$S" check node "$f" --json --own-name 2>/dev/null); check "$? $(echo "$out" | key scan judge)" "0 clean None" "  --own-name: the scan alone, no judge asked"
printf 'Task: x\n' > "$f"
out=$(GATE_TABLE="$T/models.json" CLAUDE_BIN="$T/claude" "$S" check nw "$f" --judge --json 2>/dev/null); check "$? $(echo "$out" | key scan judge error)" "2 error None no-words" "  no word list: exit 2 with fixed error code before any judge"
out=$(TABLE="$T/no-row.json" J); check "$? $(echo "$out" | key scan judge error)" "2 clean error judge-error" "  off judge row: fixed judge-error code in JSON, detail on stderr"
grep -q 'row is off\|no row for scope.brief' "$T/judge.err"; check $? 0 "  stderr keeps full judge error diagnostic"
out=$("$S" check node "$f" --json 2>/dev/null); check "$? $(echo "$out" | key scan judge)" "0 clean None" "--json without --judge: the scan's verdict alone"

echo "the judge's reason, and the owner's fleet in its context (scope-judge-override)"
# a stand-in that answers {label, reason} per id when the schema asks for a reason, as claude -p does with
# --json-schema, and refuses a schema without one; Quince makes its reason name the node's word
cat > "$T/rclaude" <<'EOF'
#!/bin/sh
case " $* " in *'"reason"'*) ;; *) echo "rclaude: no reason in the schema" >&2; exit 2 ;; esac
in=$(cat); echo call >> "$(dirname "$0")/claude.calls"; printf '%s\n' "$in" > "$(dirname "$0")/claude.prompt"
case "$in" in
  *Larkspur*) v=leak; why="names the Larkspur depot, a client site" ;;
  *Quince*) v=leak; why="the Quince job is PLUMWORD's" ;;
  *Juniper*) v=clean; why="peerbox is the owner's host" ;;
  *Hazel*) v=clean; why="${RREASON:-a generic engineering task}" ;;
  *) v=clean; why="a generic engineering task" ;;
esac
printf '{"type": "result", "is_error": false, "total_cost_usd": 0.004, "structured_output": {"text": {"label": "%s", "reason": "%s"}}}\n' "$v" "$why"
EOF
chmod +x "$T/rclaude"
mkdir -p "$(cfg_own wharf-runs)"; printf 'peerbox:peerbox-claude\n' > "$(cfg_own wharf-runs/ssh)"
python3 - "$CLAUDE_REPOS_JSON" "$T/fleet-repos.json" "$P" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["repos"]["open"]["hosts"] = ["laptop-x", "plumword-box"]
d["repos"]["vmrepo"] = {"hosts": ["clientvm-c"]}   # a repo the confidential scope lists by its absolute path
d["scopes"]["node"]["repos"].append(sys.argv[3] + "/vmrepo")
d["scopes"]["pub"]["berths"] = ["runner-y"]
d["scopes"]["node"]["berths"] = ["clientvm-a"]   # a host only the confidential scope names
d["repos"]["sec"]["hosts"] = ["clientvm-b"]      # and one only its repo names
json.dump(d, open(sys.argv[2], "w"))
PY
RJ() { CLAUDE_REPOS_JSON="$T/fleet-repos.json" CB="$T/rclaude" J; }
printf 'Task: add the laptop to the berths lists\nWhy: the runner said: permission denied\n' > "$f"
out=$(RJ); check "$? $(echo "$out" | key judge reason)" "0 clean withheld" "a clean brief: outward JSON carries fixed reason code, never free text"
grep -q 'judge (claude, sonnet): clean — a generic engineering task' "$T/judge.err"; check $? 0 "  full reason said on stderr beside the label"
grep -q "go by these host names: .*laptop-x.*peerbox.*peerbox-claude.*runner-y" "$T/claude.prompt"; check $? 0 \
  "  the context names the owner's fleet: wharf-runs/ssh's peers and aliases, the registry's hosts and berths"
grep -q "$host" "$T/claude.prompt"; check $? 0 "  and this host's own name"
check "$(grep -ic plumword "$T/claude.prompt")" 0 "  a host name the node's scan refuses never reaches the judge as clean"
check "$(grep -c clientvm "$T/claude.prompt")" 0 "  nor one only a confidential scope or its repos list, a repo it names by path included (the landing review)"
grep -q "private network addresses" "$T/claude.prompt"; check $? 0 "  the question calls private addresses and tool errors clean"
# lighthouse/hosts and the accounts file never re-admit what only the confidential scope keeps (round 3's item 3)
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"]["node"]["login"] = "tenant-seat"; json.dump(d, open(sys.argv[2], "w"))' "$T/fleet-repos.json" "$T/fleet-repos-login.json"
mkdir -p "$(cfg_own lighthouse)"; printf 'studio\nclientvm-a\nclientvm-b\n' > "$(cfg_own lighthouse/hosts)"
printf '{"accounts": [{"label": "acct-b", "home": "~acct-b/.claude"}, {"label": "tenant-seat", "home": "~tseat/.claude"}]}\n' > "$T/fleet-accounts2.json"
out=$(CLAUDE_REPOS_JSON="$T/fleet-repos-login.json" ACCOUNTS_FILE="$T/fleet-accounts2.json" CB="$T/rclaude" J); check "$? $(echo "$out" | key judge)" "0 clean" "lighthouse/hosts and accounts naming the confidential scope's own hosts and login: judged"
check "$(grep -c 'host names: [a-z0-9., -]*studio' "$T/claude.prompt") $(grep -c 'clientvm' "$T/claude.prompt") $(grep -c 'tenant-seat\|tseat' "$T/claude.prompt") $(grep -c 'logins are acct-b' "$T/claude.prompt")" "1 0 0 1" \
  "  the judge is told studio and acct-b, never a host or login only the confidential scope keeps"
# nor the confidential scope's own node (the core's node folders: `<name>-agent`), nor a held name in another case (round 4's item 11)
mkdir -p "$(cfg_own wharf-runs/nodes/nodebox)"; printf 'node\n' > "$(cfg_own wharf-runs/nodes/nodebox/scope)"
printf 'nodebox\n' > "$(cfg_own wharf-runs/nodes/nodebox/name)"; printf 'nodebox-ssh\n' > "$(cfg_own wharf-runs/nodes/nodebox/ssh)"
printf 'studio\nNodebox-Agent\nClientVM-A\n' > "$(cfg_own lighthouse/hosts)"
out=$(CLAUDE_REPOS_JSON="$T/fleet-repos-login.json" ACCOUNTS_FILE="$T/fleet-accounts2.json" CB="$T/rclaude" J); check "$? $(echo "$out" | key judge)" "0 clean" "lighthouse/hosts naming the scope's own node and a held host in capitals: judged"
check "$(grep -c 'host names: [a-z0-9., -]*studio' "$T/claude.prompt") $(grep -ic 'nodebox\|clientvm' "$T/claude.prompt")" "1 0" "  neither told to the judge as the owner's"
rm -rf "$(cfg_own wharf-runs/nodes)"
rm -f "$(cfg_own lighthouse/hosts)"
# a stray file there: no node can be told, so the pass stops at `where`, before a session, and record says no verdict
mkdir -p "$(cfg_own wharf-runs/nodes)"; : > "$(cfg_own wharf-runs/nodes/notes.txt)"
"$S" where node > "$T/stray.out" 2>&1; rc=$?; check "$rc $(grep -c '^ready no — the nodes this host knows cannot be told' "$T/stray.out")" "1 1" "a stray file among the node folders: not ready"
"$S" record node > "$T/stray.out" 2>&1; rc=$?; check "$rc $(grep -c 'nodes this host knows' "$T/stray.out")" "2 1" "  record: exit 2, naming it"
rm -rf "$(cfg_own wharf-runs/nodes)"
"$S" where node | grep -q '^ready yes'; check $? 0 "  gone: ready again"
# nor a login lighthouse's tenancy gives a tenant other than the owner's, the vault's (the landing review)
printf 'my-vault\n' > "$(cfg_own lighthouse/vault)"
printf '{"accounts": [{"label": "acct-b", "home": "~acct-b/.claude"}, {"label": "acct-c"}, {"label": "acct-d"}]}\n' > "$T/fleet-accounts3.json"
printf '{"own": {"repos": ["my-vault", "tools-*"], "logins": ["acct-b"]}, "emp": {"repos": ["work-*"], "logins": ["acct-c"], "confined": {"acct-d": ["work-x"]}}}\n' > "$T/tenants.json"
out=$(TENANTS_FILE="$T/tenants.json" ACCOUNTS_FILE="$T/fleet-accounts3.json" CB="$T/rclaude" J); check "$? $(echo "$out" | key judge)" "0 clean" "a tenants file with another tenant's seats: judged"
check "$(grep -c 'logins are acct-b' "$T/claude.prompt") $(grep -c 'acct-c\|acct-d' "$T/claude.prompt")" "1 0" "  the owner tenant's login told, never another tenant's (its logins or its confined)"
printf '{"own": {"repos": ["tools-*"], "logins": ["acct-b"]}, "emp": {"repos": ["work-*"], "logins": ["acct-c"]}}\n' > "$T/tenants-noown.json"
out=$(TENANTS_FILE="$T/tenants-noown.json" ACCOUNTS_FILE="$T/fleet-accounts3.json" CB="$T/rclaude" J)
check "$(grep -c 'acct-b\|acct-c' "$T/claude.prompt") $(grep -c 'logins are acct-d' "$T/claude.prompt")" "0 1" "  no tenant holding the vault: every tenant's members held, a login in no tenant still told"
printf '{"own": ' > "$T/tenants-torn.json"
out=$(TENANTS_FILE="$T/tenants-torn.json" ACCOUNTS_FILE="$T/fleet-accounts3.json" CB="$T/rclaude" J); check "$? $(echo "$out" | key judge) $(grep -c "fleet's own logins" "$T/claude.prompt")" "0 clean 0" \
  "  a tenants file that will not read: no login told"
rm -f "$(cfg_own lighthouse/vault)"
# nor a home folder the scan's terms hit (a run's user named after the scope, on its own node: the landing review)
mkdir -p "$T/node"; for e in "$T/u"/* "$T/u"/.[!.]*; do [ -e "$e" ] && ln -s "$e" "$T/node/"; done   # the same projects, behind a home of that name
out=$(HOME="$T/node" ACCOUNTS_FILE="$T/fleet-accounts3.json" CB="$T/rclaude" J); check "$? $(echo "$out" | key judge) $(grep -c 'home folder is' "$T/claude.prompt")" "0 clean 0" \
  "a home folder holding the scope's name: never told the judge as the owner's"
printf 'Task: retry the Hazel job\n' > "$f"
hf=$HOME   # the home folder as the judge is told it (the gate reads a home path in the text, so never spelt with its slash)
out=$(RREASON="reads $hf" ACCOUNTS_FILE="$T/fleet-accounts2.json" RJ); check "$? $(echo "$out" | key reason | cut -c1-8) $(echo "$out" | grep -c "$hf")" "0 withheld 0" \
  "a reason naming the home folder the brief never held: withheld, as every name the judge was told"
out=$(RREASON="acct-b is the fleet's login" ACCOUNTS_FILE="$T/fleet-accounts2.json" RJ); check "$? $(echo "$out" | key reason | cut -c1-8)" "0 withheld" "  and a login"
printf 'Task: add a retry to the uploader\nWhy: the Larkspur depot drops a file now and then\n' > "$f"
out=$(RJ); check "$? $(echo "$out" | key judge reason)" "1 leak withheld" "a leak: exit 1, fixed reason code in outward JSON"
grep -q 'leak — names the Larkspur depot, a client site' "$T/judge.err"; check $? 0 "  and full reason on stderr"
printf 'Task: retry the Quince job\n' > "$f"
printf 'Task: retry the Juniper job\n' > "$f"
out=$(RJ); check "$? $(echo "$out" | key judge) $(echo "$out" | key reason | cut -c1-8) $(echo "$out" | grep -c peerbox)" "0 clean withheld 0" \
  "a reason naming a fleet host the brief never named: withheld from the verdict (the landing review)"
# the fleet an open repo with no lists inherits (the core's repo_host_policy; scope-hosts-readers): lighthouse/hosts and
# wharf-runs' node folders are still named once the open scopes' hosts and berths are gone, less a confidential scope's
# own node (`node-agent`, message_peers' rule), which is never called the owner's
mkdir -p "$(cfg_own lighthouse)" "$(cfg_own wharf-runs/nodes/yardx)"
printf 'listedbox\nnode-agent\nclientvm-a\n' > "$(cfg_own lighthouse/hosts)"
echo yardx-alias > "$(cfg_own wharf-runs/nodes/yardx/ssh)"
python3 - "$T/fleet-repos.json" "$T/bare-repos.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["repos"]["open"].pop("hosts", None)
d["scopes"]["pub"].pop("berths", None)
json.dump(d, open(sys.argv[2], "w"))
PY
printf 'Task: add the laptop to the berths lists\n' > "$f"
CLAUDE_REPOS_JSON="$T/bare-repos.json" CB="$T/rclaude" J > /dev/null
grep -q "go by these host names: .*listedbox.*peerbox.*yardx-agent" "$T/claude.prompt"; check $? 0 \
  "  the open lists gone: the context still names the fleet they inherit (lighthouse/hosts, a node folder's peer)"
check "$(grep -c 'node-agent' "$T/claude.prompt")" 0 "  never a confidential scope's own node, though lighthouse/hosts lists it"
check "$(grep -c clientvm "$T/claude.prompt")" 0 "  nor a host only the confidential scope names, though lighthouse/hosts lists it (the landing review)"
# The final judge context also names placement's ssh peers and this host independently of confidential_only:
# once the open lists go, a confidential scope's berths do not turn the owner's Macs into client-only hosts.
python3 - "$T/bare-repos.json" "$host" <<'PY'
import json, sys
p = sys.argv[1]
d = json.load(open(p))
d["scopes"]["node"]["berths"] += ["peerbox", sys.argv[2]]
json.dump(d, open(p, "w"))
PY
rm -f "$T/claude.prompt"   # the run above left one that would answer for this run's
CLAUDE_REPOS_JSON="$T/bare-repos.json" CB="$T/rclaude" J > /dev/null; check $? 0 "  owner hosts in confidential berths: judged"
grep -q "go by these host names: .*peerbox.*peerbox-claude" "$T/claude.prompt"; check $? 0 \
  "  a peer in confidential berths remains an owner host with no open hosts or berths lists"
grep -q "$host" "$T/claude.prompt"; check $? 0 "  this host in confidential berths remains in the final context too"
check "$(grep -c clientvm "$T/claude.prompt")" 0 "  the same context still excludes the confidential-only VM"
rm -f "$(cfg_own lighthouse/hosts)" "$(cfg_own wharf-runs/nodes/yardx/ssh)"; rmdir "$(cfg_own wharf-runs/nodes/yardx)"
printf 'Task: retry the Quince job\n' > "$f"
out=$(RJ); check "$? $(echo "$out" | key judge)" "1 leak" "a reason that names the node's word"
check "$(echo "$out" | grep -ic plumword) $(echo "$out" | key reason | cut -c1-8)" "0 withheld" "  is withheld from the verdict, which goes into an open repo"
check "$(grep -c PLUMWORD "$T/judge.err")" 1 "  and said on stderr, inside the node"
printf 'Task: retry the Hazel job\n' > "$f"; out=$(RREASON="it is docs/later.md" RJ); echo x > "$P/sec/docs/later.md"
check "$(echo "$out" | key reason) $(RREASON="it is docs/later.md" RJ | key reason) $(grep -c 'docs/later.md' "$T/judge.err")" "withheld withheld 1" "a reason quoting a file of the scope's: fixed withheld in JSON, preserved on local stderr"
rm -f "$P/sec/docs/later.md"
printf 'Why: the Larkspur depot\n' > "$f"
out=$(J); check "$? $(echo "$out" | key judge reason)" "1 leak None" "a judge that gives a bare label: still read, its reason None"
grep -q 'leak (it gave no reason)' "$T/judge.err"; check $? 0 "  said so on stderr"

echo "the way out (shared-queue-scopes S4): a seed's tail from a host named after the scope reaches the judge; the host's name is still a hit"
# pickup's tail as a seed out of this suite's scope `node` sends it from a host named node-agent: the host is `host`
# there (outbound_host: `node` is the scope's own name), so the scan passes it and the judge reads it
tail=$(printf '\nBranch: claude/host/2026-11-27-claim-order\nSeeded-By: confidential:0a1b2c3d/abcdef12 on host\n')
printf 'Task: change the claim order in the open repo queue\nWhy: an entry waited two days on the laptop, and the queue refused the other host its claim\n%s\n' "$tail" > "$f"
: > "$T/claude.calls"
out=$(RJ); check "$? $(echo "$out" | key scan judge) $(wc -l < "$T/claude.calls" | tr -d ' ')" "0 clean clean 1" "a brief about the sender's own queue, its tail naming the host \`host\`: the scan passes it to the judge"
grep -q "Seeded-By: confidential:0a1b2c3d/abcdef12 on host" "$T/claude.prompt"; check $? 0 "  the judge reads the tail as sent"
grep -q "the agents and runners on them" "$T/claude.prompt"; check $? 0 \
  "  beside main's clean list of the owner's own machines and tooling (the S4 probe: that list passes such a brief as it stands)"
printf 'Task: change the claim order\nWhy: an entry waited two days on the laptop while the Larkspur depot shipped 3,260 parcels\n%s\n' "$tail" > "$f"
out=$(RJ); check "$? $(echo "$out" | key judge)" "1 leak" "  a client figure planted among the tooling: still judged"
for h in node-agent Node-Agent; do
  : > "$T/claude.calls"
  printf 'Task: change the claim order\nWhy: an entry waited on the %s host\n' "$h" > "$f"
  out=$(RJ); check "$? $(echo "$out" | key scan judge) $(wc -l < "$T/claude.calls" | tr -d ' ')" "1 hits None 0" "a brief naming the host $h: a scan hit, no judge"
done
unset GATE_LOG

echo "record and proof"
# record judges a confidential scope's draft on the gate's scope.upstream row: the suite's table and
# its stand-in claude (leak on Larkspur); the anchor has an origin, so the records branch goes there
python3 -c 'import json, sys; t = json.load(open(sys.argv[1])); t["sites"]["scope.upstream"] = {"kind": "classify", "provider": "claude", "model": "sonnet"}; json.dump(t, open(sys.argv[1], "w"))' "$T/models.json"
export GATE_TABLE="$T/models.json" CLAUDE_BIN="$T/claude"
git init -q --bare "$T/node-origin.git"; git -C "$P/node-knowledge" remote add origin "$T/node-origin.git"
printf '#!/bin/sh\n[ "$(git symbolic-ref --short HEAD)" = main ] && { echo "pre-commit: no commits on main" >&2; exit 1; }\nexit 0\n' > "$P/node-knowledge/.git/hooks/pre-commit"
chmod +x "$P/node-knowledge/.git/hooks/pre-commit"   # as a pipeline's that refuses main: the old commit there failed outright
: > "$T/claude.calls"
inbox() {  # inbox <scope> <day> <lines…> — the session's draft, in the anchor
  local s=$1 d=$2; shift 2
  { printf '# Upstream — %s — %s (%d lines)\n\n' "$s" "$d" "$#"; local n=0 l; for l in "$@"; do n=$((n + 1)); printf 'U%d. %s — rules/x.md\n' "$n" "$l"; done; } > "$P/$s-knowledge/dreams/$d-upstream.md"
}
dream() { printf '# Dream — %s — %s\n\nP1. a change — AGENTS.md\n' "$1" "$2" > "$P/$1-knowledge/dreams/$2.md"; }
"$S" record node > /dev/null 2> "$T/err"; check "$? $(grep -c 'no dream at' "$T/err")" "1 1" "no dream yet: refused"
dream node "$day"
"$S" record node > /dev/null 2> "$T/err"; check "$? $(grep -c 'no draft' "$T/err")" "1 1" "no draft: refused (a quiet week writes one too)"
printf 'U1. x\n' > "$P/node-knowledge/dreams/$day-upstream.md"
"$S" record node > /dev/null 2> "$T/err"; check "$? $(grep -c "heading" "$T/err")" "1 1" "a draft without this pass's heading: refused"
inbox node "$day" "A check beats a rule" "Name the tier first"
out=$("$S" record node); check $? 0 "a clean pass: exit 0"
grep -q "weekly review is about to send these lines out" "$T/claude.prompt"; check $? 0 "  judged with scope.upstream's question (UP_CONTEXT), not the brief's"
grep -q "go by these host names\|owner's home folder is" "$T/claude.prompt"; check $? 1 "  without the brief's fleet context (the upstream judge's revision is unchanged)"
check "$(git -C "$P/node-knowledge" show "$rb:dreams/$day.md" | head -1)" "# Dream — node — $day" "  the dream on the anchor's records branch (kl-s5 D1-B), past a pre-commit that refuses main"
check "$(git -C "$P/node-knowledge" log -1 --format=%s "$rb") $(git -C "$P/node-knowledge" diff --name-only main "$rb" | tr '\n' ' ')" \
  "Dream: node $day (scope-pass record) dreams/$day-receipt.json dreams/$day.md " "  committed there, the dream and its receipt alone"
check "$(git -C "$T/node-origin.git" rev-parse -q --verify "refs/heads/$rb" | wc -l | tr -d ' ')" 1 "  on its origin"
check "$(cat "$T/pr.log")" "open $P/node-knowledge $rb main" "  its pull request opened and readied: the anchor's own merge lands it (kl-s5 D1-B)"
echo "$out" | grep -q '^pull request https://example.invalid/pr/1 ready'; check $? 0 "  said in record's output"
check "$(git -C "$P/node-knowledge" symbolic-ref --short HEAD) $(git -C "$P/node-knowledge" log -1 --format=%s main)" "main words" "  the checkout and its main untouched"
rm -f "$P/node-knowledge/.git/hooks/pre-commit"   # the cases below commit on the anchor's main by hand
check "$([ -e "$P/node-knowledge/dreams/$day.md" ] && echo left || echo gone)" gone "  the working-tree copy gone: an untracked one blocks the landing's fast-forward"
check "$(git -C "$V" show main:inbox/upstream/node.md | grep -c '^U')" 2 "  the draft, checked, as the inbox file on the vault's main"
check "$(git -C "$V" show main:inbox/upstream/node.md | head -1)" "# Upstream — $day" "  its heading export-safe, \`# Upstream — <day>\`: no scope, no count"
check "$(git -C "$V" show main:inbox/upstream/node.md | grep -ic node)" 0 "  nowhere else either"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" 1 "  judged once, on scope.upstream"
sha=$(git -C "$V" show main:inbox/upstream/node.md | shasum -a 256 | cut -d' ' -f1)
check "$(git -C "$P/node-knowledge" show "$rb:dreams/$day-receipt.json" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["receipt"], d["scope"], d["sha256"], d["scan"], d["judge"], d["site"], d["cycle"], d["records_ref"], len(d["judge_rev"]))')" \
  "complete $mark $sha clean clean scope.upstream $(date +%G-W%V) $rb 12" "  the receipt: complete, the bytes' sha256, scan and judge, the cycle, the records ref, the judge's revision; no term"
check "$("$S" receipt node | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["receipt"], d["verified"], d["cycle"])')" "complete True $(date +%G-W%V)" "  \`receipt\`: verified against the vault's file, for weekly-run and the barrier"
check "$(echo "$out" | tail -1)" "receipt complete sha256 $sha scan clean judge clean" "  said in record's last line, for the night's log"
check "$([ -e "$P/node-knowledge/dreams/$day-upstream.md" ] && echo left || echo gone)" gone "  the draft gone from the anchor"
check "$(git -C "$V" show main:log.md)" "- $day evolve --scope node: complete" "  one log.md line, a word, never a count (the log is pushed)"
check "$(cat "$T/kc.log")" "vlt -m Upstream: node $day inbox/upstream/node.md log.md" "  through knowledge-commit <vault-name>"
out=$("$S" proof node); check "$? $(echo "$out" | cut -d' ' -f1)" "5 WAITING" "proof before the anchor's merge: WAITING, exit 5 — never LAUNCHED off main"
echo "$out" | grep -q "pull request is ready, https://example.invalid/pr/1"; check $? 0 "  naming the ready pull request that lands it"
for s in none draft unknown; do echo $s > "$T/pr.state"
  out=$("$S" proof node); check "$? $(echo "$out" | cut -d' ' -f1)" "1 MISSING" "  a pull request $s (no token, no GitHub, none open): MISSING, exit 1 — never a WAITING nothing lands"
done

echo "a council's owner that died after its pass recorded (council-pass-redo S7, finding 6): recovery restores, moves and records nothing"
# proof's exit 1 once put the drafts of the week before back over a recorded pass. Here an unread pull request, then a later
# inbox heading, each make a recorded pass read MISSING, with drafts, an edit, a staged file and a staged deletion in the anchor
A="$P/node-knowledge"
state_of() { for r in "$A" "$V" "$T/node-origin.git"; do git -C "$r" for-each-ref
    [ "$(git -C "$r" rev-parse --is-bare-repository)" = true ] && continue
    git -C "$r" stash list
    git -C "$r" ls-files -s; git -C "$r" status --porcelain --ignored; (cd "$r" && find . -path ./.git -prune -o -type f -print | LC_ALL=C sort | tr '\n' '\0' | xargs -0 shasum -a 256); done; }
printf 'staged by hand\n' > "$A/staged.md"; git -C "$A" add staged.md
printf '# Dream — node — an earlier draft\n' > "$A/dreams/2026-01-04.md"; printf 'a draft over the recorded one\n' > "$A/dreams/$day.md"
cp "$A/.claude/words.txt" "$T/words.keep7"; printf '# edited by hand\n' >> "$A/.claude/words.txt"
for why in "an unread pull request" "a later inbox heading"; do
  case "$why" in
    an*) echo unknown > "$T/pr.state" ;;
    *) rm -f "$T/pr.state"; printf '# Upstream — 2099-01-04\n\nU1. later — rules/x.md\n' > "$V/inbox/upstream/node.md"
       git -C "$V" commit -qm later inbox/upstream/node.md ;;
  esac
  out=$("$S" proof node); check "$? $(echo "$out" | cut -d' ' -f1)" "1 MISSING" "$why: the recorded pass reads MISSING, exit 1"
  root=$(AURORA_OWNER_STATE="$T/owners" python3 "$D/tests/scope_recovery_cases.py" --mark node "$A"); check "$([ -f "$root/arms/1/paper.md" ] && echo left)" left "  a dead owner's mark and scratch"
  before=$(state_of)
  out=$(AURORA_OWNER_STATE="$T/owners" python3 "$D/lib/scope_recovery.py" recover node 2> "$T/err"); check "$? $out $(cat "$T/err")" "0 settled " "  recovered"
  check "$([ -e "$root" ] && echo left || echo gone) $(find "$T/owners" -name '*.json' | wc -l | tr -d ' ')" "gone 0" "  its scratch and its mark gone"
  rc=1; if [ "$(state_of)" = "$before" ]; then rc=0; fi
  check "$rc" 0 "  every file, draft, index entry, commit and ref of the anchor, its origin and the vault as they were"
  rmdir "$(dirname "$root")"
done
git -C "$V" reset -q --hard HEAD~1; echo unknown > "$T/pr.state"
git -C "$A" rm -q --cached staged.md; rm -f "$A/staged.md" "$A/dreams/2026-01-04.md" "$A/dreams/$day.md"; cp "$T/words.keep7" "$A/.claude/words.txt"

cp "$P/node-knowledge/.claude/words.txt" "$T/words.keep5"; printf 're:TKT-[0-9\n' >> "$P/node-knowledge/.claude/words.txt"
out=$("$S" proof node 2>&1); check "$? $(echo "$out" | grep -c 'words.txt line')" "2 1" \
  "  that MISSING on a list broken at load: exit 2, naming the list (weekly-run starts no session record would refuse)"
cp "$T/words.keep5" "$P/node-knowledge/.claude/words.txt"
rm -f "$T/pr.state"
git -C "$T/node-origin.git" update-ref refs/heads/main "refs/heads/$rb"   # the anchor's merge, on GitHub
out=$("$S" proof node); check "$? $(echo "$out" | cut -d' ' -f1)" "0 LAUNCHED" "proof once the dream is on the anchor's main (origin's, fetched): LAUNCHED"
echo "$out" | grep -q "on node-knowledge's origin/main;"; check $? 0 "  naming origin's main"
: > "$T/claude.calls"
CLAUDE_BIN="$T/no-such-claude" "$S" record node > /dev/null 2> "$T/err"; check "$? $(grep -c 'evolve --scope node' "$V/log.md")" "0 1" "record twice: exit 0, the log line once (the dream read from its branch)"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(grep -c 'not judged again' "$T/err")" "0 1" "  bytes a current complete receipt names: no second judge, a gate outage changes nothing"
git -C "$T/node-origin.git" update-ref -d "refs/heads/$rb"   # GitHub deletes a merged head; the tracking ref stays
git -C "$P/node-knowledge" fetch -q origin main; git -C "$P/node-knowledge" reset -q --keep origin/main   # sync.py's fast-forward
: > "$T/pr.log"
"$S" record node > /dev/null 2>&1; rc=$?
check "$(git -C "$P/node-knowledge" status --porcelain | wc -l | tr -d ' ') $(grep -c '^open' "$T/pr.log")" "0 0" "  the checkout fast-forwarded: its tracked copies kept, no pull request opened again"
check "$rc $(git -C "$T/node-origin.git" rev-parse -q --verify "refs/heads/$rb" | wc -l | tr -d ' ')" "0 0" "  after the landing, nothing new: the merged branch is not pushed back"
check "$(git -C "$P/node-knowledge" show "$rb:dreams/$day-receipt.json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["receipt"])')" complete "  the complete receipt kept"
dream node "$day"; printf 'P2. a second thought — TODO.md\n' >> "$P/node-knowledge/dreams/$day.md"; inbox node "$day" "A check beats a rule" "A second pass the same day"
"$S" record node > /dev/null 2> "$T/err"; check "$? $(git -C "$T/node-origin.git" rev-parse -q --verify "refs/heads/$rb" | wc -l | tr -d ' ')" "0 1" \
  "  a second pass after the landing: recorded, the branch pushed again from main past the stale tracking ref"
check "$(git -C "$P/node-knowledge" log --format=%s "origin/main..$rb" | wc -l | tr -d ' ') $(git -C "$P/node-knowledge" diff --name-only origin/main "$rb" | tr '\n' ' ')" \
  "1 dreams/$day-receipt.json dreams/$day.md " "    one commit on origin's main: its own change alone"
out=$("$S" proof node); check "$? $(echo "$out" | cut -d' ' -f1)" "5 WAITING" "    proof: WAITING for its own pull request, not LAUNCHED by the first one's"
c2=$(git -C "$P/node-knowledge" rev-parse "$rb")
inbox node "$day" "A third thought" "Before the second one merged"
"$S" record node > /dev/null 2> "$T/err"; rc=$?
git -C "$P/node-knowledge" merge-base --is-ancestor "$c2" "$rb"; check "$rc $? $(git -C "$P/node-knowledge" rev-list --count "origin/main..$rb")" "0 0 2" \
  "  a third pass before the second's pull request merged: built on it, never forced over it (the third review)"
today_vault=$(git -C "$V" rev-parse HEAD)

d2=2026-01-04
dream node "$d2"; inbox node "$d2" "Seen in sec/docs/x.md on Tuesday" "A clean line"
before=$(cat "$V/inbox/upstream/node.md" | head -1)
"$S" record node --day "$d2" > /dev/null 2> "$T/err"; check "$? $(grep -c 'held — 1 line' "$T/err")" "3 1" "a line naming a path of the scope: held, exit 3 (its own code: rewrite the draft)"
check "$(head -1 "$V/inbox/upstream/node.md") $(git -C "$V" status --porcelain inbox | wc -l | tr -d ' ')" "# Upstream — $day 0" "  the vault's inbox file untouched"
check "$([ -e "$P/node-knowledge/dreams/$d2-upstream.md" ] && echo left || echo gone)" gone "  the draft gone: its text is the held file"
check "$(git -C "$P/node-knowledge" show "claude/$host/$d2-scope-pass:dreams/$d2-upstream-held.md" | grep -c 'Seen in sec/docs/x.md')" 1 "  its text kept inside the anchor, committed on its records branch"
check "$(git -C "$V" show main:log.md | tail -1)" "- $d2 evolve --scope node: held" "  the log line: held, no count, no term"
check "$(git -C "$V" show main:log.md | grep -c 'sec')" 0 "  nothing of it on the vault's main"
out=$("$S" proof node --day "$d2"); check "$? $(echo "$out" | cut -d' ' -f1)" "3 HELD" "proof: HELD, exit 3"
inbox node "$d2" "A clean line"
"$S" record node --day "$d2" > /dev/null; check $? 0 "rewritten after a hold: recorded, exit 0"
check "$(git -C "$P/node-knowledge" show "claude/$host/$d2-scope-pass:dreams/$d2-receipt.json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["receipt"])')" complete "  the held receipt replaced by the complete one"
check "$(git -C "$V" show main:log.md | grep -c "$d2 evolve --scope node: held") $(git -C "$V" show main:log.md | grep -c "$d2 evolve --scope node: complete")" "0 1" \
  "  the held log line replaced by the clean one"
out=$("$S" proof node --day "$d2"); check "$? $(echo "$out" | cut -d' ' -f1)" "5 WAITING" "  proof: WAITING on its pull request, not HELD"
d4=2026-01-25; dream node "$d4"; inbox node "$d4" "A clean line" "The Larkspur depot drops a file"
"$S" record node --day "$d4" > /dev/null 2> "$T/err"; check "$? $(grep -c 'the judge found something' "$T/err")" "3 1" "a draft the scan passes and the judge calls a leak: held, exit 3"
check "$(git -C "$V" show main:log.md | grep "$d4")" "- $d4 evolve --scope node: held" "  the log line names no term"
check "$(git -C "$P/node-knowledge" show "claude/$host/$d4-scope-pass:dreams/$d4-receipt.json" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["receipt"], d["judge"])')" "held leak" "  its receipt: held, leak"
out=$("$S" proof node --day "$d4"); check "$? $(echo "$out" | cut -d' ' -f1)" "3 HELD" "  proof: HELD"
inbox node "$d4" "A clean line" "The Larkspur depot drops a file"   # the same bytes again, as a retry after a failed push finds them
CLAUDE_BIN="$T/no-such-claude" "$S" record node --day "$d4" > /dev/null 2> "$T/err"
check "$? $(grep -c 'held again, not judged' "$T/err")" "3 1" "  the same bytes again: held from the leak receipt, never judged a second time (the landing's scoped review)"
d5=2026-02-01; dream node "$d5"; inbox node "$d5" "A clean line"
CLAUDE_BIN="$T/no-such-claude" "$S" record node --day "$d5" > /dev/null 2> "$T/err"; check "$? $(grep -c 'the judge could not tell' "$T/err")" "1 1" "no judge: not recorded, exit 1 — a retry, never a hold; no judgment is no export"
check "$([ -e "$P/node-knowledge/dreams/$d5-upstream.md" ] && echo kept || echo gone) $(git -C "$V" show main:inbox/upstream/node.md | grep -c "$d5")" "kept 0" "  the draft kept for a retry, nothing in the vault"
out=$("$S" proof node --day "$d5"); check "$? $(echo "$out" | cut -d' ' -f1) $(echo "$out" | grep -c 'record retries it')" "1 MISSING 1" "  proof: MISSING, exit 1 (weekly-run's backstop records again), not HELD"
"$S" receipt node --day "$d5" > /dev/null; check $? 1 "  \`receipt\`: exit 1, not 3"
"$S" record node --day "$d5" > /dev/null; check "$? $("$S" proof node --day "$d5" | cut -d' ' -f1)" "0 WAITING" "  the retry with a judge: recorded, WAITING on its pull request"
rb5="claude/$host/$d5-scope-pass"; d5rc=$(git -C "$P/node-knowledge" show "$rb5:dreams/$d5-receipt.json")
sed -i.bak 's/^U1\. A clean line/U1. A cleaner line/' "$V/inbox/upstream/node.md" && rm -f "$V/inbox/upstream/node.md.bak"
git -C "$V" commit -qam "an edit after the judge, as a hand or a hook's sweep would make it"
out=$("$S" proof node --day "$d5"); check "$? $(echo "$out" | cut -d' ' -f1) $(echo "$out" | grep -c 'not the text judged')" "4 LEAKED 1" \
  "bytes changed after the judge, no name in them: LEAKED, exit 4 — the receipt binds the bytes"
git -C "$V" checkout -q HEAD~1 -- inbox/upstream/node.md; git -C "$V" commit -qam "the judged bytes again"
# A later run that holds, on the same day, never turns the judged file into a LEAKED (finding 6)
inbox node "$d5" "Seen in sec/docs/x.md"
"$S" record node --day "$d5" > /dev/null 2>&1; check $? 3 "a held re-record after a complete one the same day: held, exit 3"
check "$(git -C "$P/node-knowledge" show "$rb5:dreams/$d5-receipt.json")" "$d5rc" "  the complete receipt untouched"
check "$(git -C "$P/node-knowledge" show "$rb5:dreams/$d5-receipt-held.json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["receipt"])')" held "  the held one beside it"
out=$("$S" proof node --day "$d5"); check "$? $(echo "$out" | cut -d' ' -f1)" "5 WAITING" "  proof: the judged file still certified, never LEAKED"
# A receipt of another judge revision names these bytes: a stale receipt, MISSING, not a leak. The
# records branch gets that receipt by git's plumbing, as record writes it.
echo "$d5rc" | python3 -c 'import json,sys; d=json.load(sys.stdin); d["judge_rev"]="000000000000"; print(json.dumps(d))' > "$T/old-rc.json"
A="$P/node-knowledge"; blob=$(git -C "$A" hash-object -w "$T/old-rc.json")
GIT_INDEX_FILE="$T/idx" git -C "$A" read-tree "$rb5"
GIT_INDEX_FILE="$T/idx" git -C "$A" update-index --cacheinfo "100644,$blob,dreams/$d5-receipt.json"
c=$(git -C "$A" commit-tree "$(GIT_INDEX_FILE="$T/idx" git -C "$A" write-tree)" -p "$rb5" -m "a receipt of an older judge")
git -C "$A" update-ref "refs/heads/$rb5" "$c"; rm -f "$T/idx"
out=$("$S" proof node --day "$d5"); check "$? $(echo "$out" | cut -d' ' -f1-4)" "1 MISSING a current receipt" "a receipt of another judge revision: MISSING a current receipt, exit 1, not LEAKED"
d3=2026-01-11; dream node "$d3"; git -C "$P/node-knowledge" add -A; git -C "$P/node-knowledge" commit -qm "d3"
printf '# Upstream — node — %s (1 lines)\n\nU1. Seen in sec/docs/x.md — rules/x.md\n' "$d3" > "$V/inbox/upstream/node.md"
git -C "$V" commit -qam "a leak, as a hook's sweep would make it"
out=$("$S" proof node --day 2026-01-18); check "$? $(echo "$out" | cut -d' ' -f1)" "4 LEAKED" "a leak on the vault's main: LEAKED, exit 4, even with no dream that day"
out=$("$S" proof node --day "$d3"); check "$? $(echo "$out" | cut -d' ' -f1)" "4 LEAKED" "an inbox file on the vault's main naming the scope: LEAKED, exit 4"
cp "$P/node-knowledge/.claude/words.txt" "$T/words.keep2"; printf 're:TKT-[0-9\n' >> "$P/node-knowledge/.claude/words.txt"
out=$("$S" proof node --day "$d3" 2>/dev/null); check "$? $(echo "$out" | cut -d' ' -f1)" "4 LEAKED" "  a broken re: line in the list hides no LEAKED"
"$S" record node --day "$d3" > /dev/null 2> "$T/err"; check "$? $(grep -c 'not ready' "$T/err")" "2 1" "  record on that list: not ready, exit 2 (a retry never passes it)"
cp "$T/words.keep2" "$P/node-knowledge/.claude/words.txt"
"$S" record node --day "$d3" > /dev/null 2> "$T/err"; check "$? $(grep -c '^LEAKED' "$T/err") $(git -C "$V" show main:log.md | grep -c "$d3")" "4 1 0" \
  "  record over it: LEAKED, exit 4, never a 'nothing went upstream' log line"
git -C "$V" checkout -q "$today_vault" -- inbox/upstream/node.md; git -C "$V" commit -qam "undo the leak; today's file again"
# A day certified clean before the list held TKT ids; then the list gains them, and a broken line
# (refused at load) beside them: the fallback read still finds the TKT id, never a LAUNCHED
d6=2026-02-08; cp "$P/node-knowledge/.claude/words.txt" "$T/words.keep4"; aa=$(printf 'a%.0s' $(seq 1 40))
grep -v '^re:TKT' "$T/words.keep4" > "$P/node-knowledge/.claude/words.txt"
dream node "$d6"; inbox node "$d6" "Filed as TKT-12 @ noon, then $aa"
"$S" record node --day "$d6" > /dev/null 2>&1; rc=$?
cp "$T/words.keep4" "$P/node-knowledge/.claude/words.txt"; printf 're:(?=@)\n' >> "$P/node-knowledge/.claude/words.txt"
out=$("$S" proof node --day "$d6" 2>/dev/null); check "$rc $? $(echo "$out" | cut -d' ' -f1)" "0 4 LEAKED" \
  "a broken pattern hides no leak another pattern finds: LEAKED, exit 4, never LAUNCHED"
# one pattern that finds the id, then stalls on the a's past the clock: its hit before the stall counts
grep -v '^re:TKT' "$T/words.keep4" > "$P/node-knowledge/.claude/words.txt"; printf 're:TKT-[0-9]+|(a+)+b\n' >> "$P/node-knowledge/.claude/words.txt"
out=$(SCOPE_PASS_SCAN_SECONDS=1 "$S" proof node --day "$d6" 2>/dev/null); check "$? $(echo "$out" | cut -d' ' -f1)" "4 LEAKED" \
  "  a pattern's hit before it stalls is kept by the fallback read: LEAKED, never LAUNCHED"
cp "$T/words.keep4" "$P/node-knowledge/.claude/words.txt"
git -C "$V" checkout -q "$today_vault" -- inbox/upstream/node.md; git -C "$V" commit -qam "today's file again"
# names-open R13, the listing's half: bytes recorded clean whose path a repo of the scope gains later
d9=2026-02-14; dream node "$d9"; inbox node "$d9" "Keep docs/later.md short"
"$S" record node --day "$d9" > /dev/null 2>&1; rc=$?; was=$("$S" proof node --day "$d9"); echo x > "$P/sec/docs/later.md"
now=$("$S" proof node --day "$d9"); rc="$rc $?"
"$S" record node --day "$d9" > /dev/null 2> "$T/err"; rc="$rc $?"; rm -f "$P/sec/docs/later.md"
check "$rc $([ "$was" = "$now" ] && echo same) $(echo "$now" | cut -d' ' -f1) $(grep -c LEAKED "$T/err") $(git -C "$P/node-knowledge" show "${rb/$day/$d9}:dreams/$d9-upstream-held.md" 2>/dev/null | grep -c 'file docs/later.md (a file of sec)')" "0 5 3 same WAITING 0 1" \
  "recorded bytes whose path becomes a file of the scope's: proof unchanged; a second record holds them, exit 3, never 4"
# names-open R13: a day judged clean before the scan read these forms (here: before the scope held their repos) stays
# what it was, though check and record now hold each
python3 - "$forms" "$T/before.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["scopes"]["node"]["repos"] = ["node-knowledge"]; json.dump(d, open(sys.argv[2], "w"))
PY
d7=2026-02-15; dream node "$d7"; inbox node "$d7" "${new[@]}"
CLAUDE_REPOS_JSON="$T/before.json" "$S" record node --day "$d7" > /dev/null 2>&1; rc=$?
was=$(CLAUDE_REPOS_JSON="$T/before.json" "$S" proof node --day "$d7"); now=$(CLAUDE_REPOS_JSON="$forms" "$S" proof node --day "$d7"); rc="$rc $?"
check "$rc $([ "$was" = "$now" ] && echo same) $(echo "$now" | cut -d' ' -f1)" "0 5 same WAITING" "recorded bytes that write a path out in a form only this scan reads: proof unchanged, never LEAKED"
d8=2026-02-22; dream node "$d8"; inbox node "$d8" "${new[@]}"
CLAUDE_REPOS_JSON="$forms" "$S" record node --day "$d8" > /dev/null 2> "$T/err"
check "$? $(grep -c "held — ${#new[@]} line" "$T/err")" "3 1" "  a new draft with them: held whole, exit 3, never 4"
check "$(python3 - "$S" <<'PY'
import importlib.util, signal, sys
from importlib.machinery import SourceFileLoader
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_loader("scope_pass", SourceFileLoader("scope_pass", sys.argv[1]))
sp = importlib.util.module_from_spec(spec); spec.loader.exec_module(sp)
info = {"scope": "node", "confidential": True, "members": ["sec", "my_app", "kit-local"], "anchor-name": "node-knowledge", "words": None,
        "keys": ["node-knowledge", "sec", "my_app", "kit-local"],
        "match": lambda p: False, "repo-names": ["sec", "acme/sec", "my_app", "kit-local", "pkg/kit", "kit"]}
sp.terms = lambda *a: []   # as once the names are no terms: what the forms alone tell proof
print(*(int(sp.leak_hits(info, t)) for t in ("**sec**/docs/plan.md", "acme/sec:docs/a.md", "s&#101;c/docs/a.md", "pkg/kit/a.md", "-srv-x-my-app/1", "sec, docs/a.md", "ſec/docs/a.md")))
names = sp.form_reader(["_ops", "notes"])   # a name with an underscore of its own, and one that begins as an entity does
print(*(int(any(map(names, sp.tokens(t)))) for t in ("__ops_/docs/a.md", "_ops/docs/a.md", "x&&notes/bin/deploy", "ops/docs/a.md")))
signal.alarm(30)   # each name is looked for once a line: once a token took 8,000 of them half a minute
print(int(sp.leak_hits(info, " ".join("s&#101;c/docs/a%d.md" % i for i in range(20000)))), *(c for t in sp.tokens("sec/%1Bcdocs%C2%9B") for c in t if c < " " or "\x7f" <= c < "\xa0"))
PY
)" "1 1 0 0 0 0 1
1 1 1 0
0" "  proof's read counts a form by a name main's terms hold, plainly written, and no other"
git -C "$V" checkout -q "$today_vault" -- inbox/upstream/node.md; git -C "$V" commit -qam "today's file once more"
dream pub "$day"; inbox pub "$day" "open named, as an open scope may"
pubmain=$(git -C "$P/pub-knowledge" rev-parse main)
"$S" record pub > /dev/null; check "$? $("$S" proof pub | cut -d' ' -f1)" "0 MISSING" "an open scope: its names go up, the global dream reads it whole anyway"
check "$("$S" proof pub | grep -c 'has no origin, so nothing lands it')" 1 "  an anchor with no origin: MISSING, a hand merge named — never WAITING, nothing would land it"
check "$(git -C "$P/pub-knowledge" log -1 --format=%s "$rb")" "Dream: pub $day (scope-pass record)" "  committed in an anchor with no workflow.json, on a local branch (no origin)"
git -C "$P/pub-knowledge" merge -q --ff-only "$rb"   # the hand merge
check "$("$S" proof pub | cut -d' ' -f1)" "LAUNCHED" "  merged into its main: LAUNCHED"
printf '\nmore\n' >> "$P/pub-knowledge/dreams/$day.md"; inbox pub "$day" "open named, as an open scope may"
"$S" record pub > /dev/null 2>&1
check "$([ -e "$P/pub-knowledge/dreams/$day.md" ] && echo kept || echo gone) $(git -C "$P/pub-knowledge" diff --name-only main "$rb" | tr '\n' ' ')" "kept dreams/$day.md " \
  "  a re-record after the landing: the checkout's tracked dream kept (finding 11), the branch restarted from main"
git -C "$P/pub-knowledge" checkout -q -- "dreams/$day.md"
check "$(git -C "$V" show main:inbox/upstream/pub.md | head -1)" "# Upstream — $day" "  an open scope's heading the same safe form"
cp "$V/inbox/upstream/pub.md" "$T/pub.ok"
printf '# Upstream — pub — %s (1 lines)\n\nU1. open named, as an open scope may — rules/x.md\n' "$day" > "$V/inbox/upstream/pub.md"; git -C "$V" commit -qam "a legacy heading"
out=$("$S" proof pub); check "$? $(echo "$out" | cut -d' ' -f1)" "1 MISSING" "a legacy heading on the vault's main never certifies a pass: MISSING, not LAUNCHED"
{ printf '# Upstream — %s\n\n' "$day"; echo "U1. a line nobody judged — rules/x.md"; } > "$V/inbox/upstream/pub.md"; git -C "$V" commit -qam "bytes no receipt names"
out=$("$S" proof pub); check "$? $(echo "$out" | grep -c 'its sha256 differs from the receipt')" "1 1" "  the safe heading over other bytes: no receipt certifies it (an open scope: MISSING, exit 1)"
"$S" receipt pub > "$T/rcpt"; check "$? $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["verified"])' "$T/rcpt")" "1 False" "  \`receipt\`: not verified, exit 1"
cp "$T/pub.ok" "$V/inbox/upstream/pub.md"; git -C "$V" commit -qam "the certified bytes again"
check "$("$S" proof pub | cut -d' ' -f1)" "LAUNCHED" "  the certified bytes again: LAUNCHED"
git -C "$P/pub-knowledge" reset -q --hard "$pubmain"
"$S" proof node --day 2026-01-01 > /dev/null; check $? 1 "proof of a day with no pass: exit 1"

echo "weekly-run aurora --scope"
lg="$T/logs/$day-aurora-node.log"
out=$("$W" aurora --scope node --dry-run); check $? 0 "--dry-run: exit 0"
echo "$out" | grep -qF "$week has its pass: a real run ends at its proof (WEEKLY_AGAIN=1"; check $? 0 "  says the week has its pass (its first record is on main), and how to run a second one"
echo "$out" | grep -qE '^  2 dream +claude -p "/aurora dream --scope node" from '"$P/node-knowledge"' \(confidential: yes\)'; check $? 0 "  the session from the anchor"
"$W" aurora --scope node; check "$? $(grep -c 'already, before this run' "$lg")" "0 1" "a real run on a landed day: its proof, no session"
check "$("$W" aurora --scope node --dry-run | grep -c '^  1 login   the one this run starts on (the scope names none)$')" 1 "  a confidential scope with no login: does not walk open logins"
check "$("$W" aurora --scope pub --dry-run | grep -cF "  1 login   account pick --room fable --repo $P/pub-knowledge (open scope; the scope names none; allowed on scope repos, vault and layer)")" 1 "  an open scope with no login: walks account pick --room fable"
out=$("$W" aurora --scope np --dry-run); check "$? $(echo "$out" | grep -c 'refused: scope np is not ready — dreams/ is not in')" "1 1" "a scope not ready: refused in one line"
out=$("$W" aurora --scope 'x;y' 2>&1); check "$?" 2 "a scope name that is no name: exit 2"
out=$("$W" sextant --scope pub 2>&1); check "$?" 2 "--scope is aurora's alone"

# The stand-in session: writes what the section writes; $1 = record (the Record step) or stop (killed before it)
cat > "$T/fake-claude" <<EOF
#!/usr/bin/env bash
s=\${sections##* }; d=\$(date +%F); a="$P/\$s-knowledge"; [ "\$s" = seat ] && a="$P/node-knowledge"
mkdir -p "\$a/dreams"
printf '# Dream — %s — %s\n\nP1. x — AGENTS.md\nP2. y — TODO.md\n' "\$s" "\$d" > "\$a/dreams/\$d.md"
printf '# Upstream — %s — %s (1 lines)\n\nU1. %s — rules/x.md\n' "\$s" "\$d" "\${FAKE_LINE:-A generalised line}" > "\$a/dreams/\$d-upstream.md"
echo "CONFIG=\${CLAUDE_CONFIG_DIR:-default} SECTIONS=\$sections PWD=\$PWD" >> "$T/sessions.log"
[ -n "\${FAKE_EXTRA_LOG:-}" ] && { printf 'CONFIG=%s TOKEN=%s\n' "\${CLAUDE_CONFIG_DIR:-default}" "\${CLAUDE_CODE_OAUTH_TOKEN:-unset}" > "\$FAKE_EXTRA_LOG"; printf '%s\n' "\${WEEKLY_ALLOWED:-}" > "\$FAKE_EXTRA_LOG.allowed"; }
[ "\${FAKE_STEP:-record}" = record ] && "$S" record "\$s"
true
EOF
chmod +x "$T/fake-claude"
# evolve where's refusal, asked by weekly-run after the proof loop: no session, one bulletin line
out=$("$W" aurora --scope ne --dry-run); check "$? $(echo "$out" | grep -c "evolve refuses it: not ready — evolve/ not in the anchor's in_place")" "0 1" "weekly-run --dry-run on a scope evolve refuses: says so, from evolve where"
sl0=$(wc -l 2>/dev/null < "$T/sessions.log" || echo 0)
WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope ne > /dev/null 2>&1; rc=$?
check "$rc $(grep -c "^FAILED scope ne .*(evolve where ne says why) (evolve/ not in the anchor's in_place" "$T/logs/$day-aurora-ne.log")" "1 1" "weekly-run on a scope evolve refuses: exit 1, FAILED naming evolve's reason"
check "$(wc -l 2>/dev/null < "$T/sessions.log" || echo 0)" "$sl0" "  no session started"
check "$(grep -c "weekly-run aurora --scope ne $day: not ready (evolve where ne says why)\. Log: " "$V/bulletin.md")" 1 "  one bulletin line, a pointer: evolve's reason stays in the log"
WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope sealq > /dev/null 2>&1; rc=$?
check "$rc $(grep -c "^FAILED scope sealq .*evolve/ not in the anchor's in_place" "$T/logs/$day-aurora-sealq.log")" "1 1" "a confidential scope evolve refuses: exit 1, its reason in the log"
check "$(grep -c "weekly-run aurora --scope sealq $day: not ready (evolve where sealq says why)" "$V/bulletin.md") $(grep -c 'sealq-knowledge' "$V/bulletin.md")" "1 0" \
  "  its bulletin line a pointer that never names the anchor (evolve's reason holds its workflow.json path)"
# a recorded day ranks above evolve's refusal: proof's WAITING ends the run before evolve where is asked
git init -q --bare "$T/ne-origin.git"; git -C "$P/ne-knowledge" remote add origin "$T/ne-origin.git"
git -C "$T/ne-origin.git" fetch -q "$P/ne-knowledge" main:main
mkdir -p "$P/ne-knowledge/dreams"; dream ne "$day"; inbox ne "$day" "A line for upstream"
"$S" record ne > /dev/null 2>&1; check "$?" 0 "  ne's day recorded (its pull request ready)"
check "$("$S" proof ne --cycle "$week" | cut -d' ' -f1-3)" "HALF $day $week" "  the dream alone: half, with its day and cycle"
evolve_half "$P/ne-knowledge" "$day" ne "$week"
sedi '/--scope ne /d' "$V/bulletin.md"   # an earlier line today would hide a wrong post
b0=$(wc -l < "$V/bulletin.md"); rm -f "$T/logs/$day-aurora-ne.log"
WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope ne > /dev/null 2>&1; rc=$?
check "$rc $(grep -c 'already, before this run' "$T/logs/$day-aurora-ne.log") $(grep -c '^FAILED scope ne' "$T/logs/$day-aurora-ne.log")" "0 1 0" \
  "  weekly-run on that day: exit 0, its proof, no evolve refusal"
check "$(wc -l < "$V/bulletin.md") $(wc -l 2>/dev/null < "$T/sessions.log" || echo 0)" "$b0 $sl0" "  no bulletin line, no session"
unrecord "$P/ne-knowledge"; git -C "$T/ne-origin.git" update-ref -d "refs/heads/$rb"
git -C "$V" rm -q inbox/upstream/ne.md; : > "$V/log.md"; git -C "$V" commit -qam "undo ne's day"
for r in node pub; do unrecord "$P/$r-knowledge"; done; unlanded
git -C "$V" rm -q inbox/upstream/node.md inbox/upstream/pub.md; : > "$V/log.md"; git -C "$V" commit -qam "undo today"
rm -f "$lg"
WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope node; check $? 0 "the session records itself: exit 0"
grep -q "^WAITING dreams/$day.md on node-knowledge's $rb, pushed; its pull request is ready" "$lg"; check $? 0 "  WAITING in its own log: the dream's pull request is ready, the anchor's merge lands it"
grep -q '^FAILED' "$lg"; check $? 1 "  no FAILED line, nothing posted"
grep -q '^RECEIPT {"receipt": "complete", "verified": true' "$lg"; check $? 0 "  the verified receipt in the night's log, for the barrier"
check "$(tail -1 "$T/sessions.log")" "CONFIG=default SECTIONS=dream --scope node PWD=$P/node-knowledge" "  /aurora dream --scope node, from the anchor, on the login it started on"
lg="$T/logs/$day-aurora-pub.log"
FAKE_STEP=stop WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub; check $? 1 "a session that wrote its files and stopped, in an anchor nothing lands from: exit 1, said"
grep -q "^== the run left its files unrecorded — scope-pass record pub" "$lg"; check $? 0 "  the backstop recorded them"
grep -q "^MISSING dreams/$day.md on pub-knowledge's main: .* has no origin" "$lg"; check $? 0 "  proof: MISSING, no origin lands it"
unrecord "$P/node-knowledge"
git -C "$V" rm -q inbox/upstream/node.md; grep -v 'scope node:' "$V/log.md" > "$T/log.md"; cp "$T/log.md" "$V/log.md"; git -C "$V" commit -qam "undo today"
lg="$T/logs/$day-aurora-node.log"; rm -f "$lg"
FAKE_LINE="Seen in sec/docs/x.md" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope node; check $? 1 "a session whose inbox file names a path of the scope: exit 1"
grep -q "^FAILED scope node $day: its draft was held inside the anchor, nothing went upstream" "$lg"; check $? 0 "  FAILED, held"
check "$(grep -c 'Seen in sec/docs/x.md' "$V/bulletin.md" 2>/dev/null; true)" "0" "  the bulletin never quotes it"
check "$(grep -c 'node-knowledge' "$V/bulletin.md" 2>/dev/null; true)" "0" "  nor names the anchor (posted from the vault, never the anchor's cwd)"

aa=$(printf 'a%.0s' $(seq 1 40))
printf 'x %s y\n' "$aa" > "$V/inbox/upstream/node.md"; git -C "$V" add inbox/upstream/node.md; git -C "$V" commit -qm "a run of a's"
cp "$P/node-knowledge/.claude/words.txt" "$T/words.keep3"; printf 're:(a+)+b\n' >> "$P/node-knowledge/.claude/words.txt"
n0=$(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log"); rm -f "$lg"
SCOPE_PASS_SCAN_SECONDS=1 WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope node > /dev/null 2>&1; check $? 1 "a word list that cannot judge the vault's current file (a pattern past the clock on it): exit 1"
check "$(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log")" "$n0" "  no session started (it would end the same way)"
grep -q "^FAILED scope node $day: its anchor's .claude/words.txt cannot judge the text" "$lg"; check $? 0 "  FAILED, naming the word list"
check "$(SCOPE_PASS_SCAN_SECONDS=1 "$W" aurora --scope node --dry-run | grep -cF 'its word list cannot judge (scope-pass proof node says why): a real run stops at its proof, no session')" 1 \
  "  --dry-run says the real run stops at its proof"
git -C "$V" rm -q inbox/upstream/node.md; git -C "$V" commit -qm "undo the a's"
unrecord "$P/node-knowledge"; rm -f "$P/node-knowledge/dreams/$day"*   # a clean day: the held case above left its receipt
n0=$(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log"); rm -f "$lg"
SCOPE_PASS_SCAN_SECONDS=1 FAKE_LINE="mail them $aa" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope node > /dev/null 2>&1; check $? 1 "a list only this draft trips: exit 1"
check "$(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log")" "$((n0 + 1))" "  one session (nothing could tell before it)"
grep -q "^FAILED scope node $day: its anchor's .claude/words.txt cannot judge the text" "$lg"; check $? 0 "  FAILED from record's exit 2, never 'record retries it'"
# proof's own verdict stands over record's word-list stop: a copy of the module whose scope-pass is a
# stand-in answering proof from $T/sp.codes, one exit code per call (the real one for where)
mkdir -p "$T/mods"; cp -R "$D" "$T/mods/aurora"; ln -s "$D/../regatta" "$T/mods/regatta"
cat > "$T/mods/aurora/bin/scope-pass" <<EOF
#!/bin/sh
case "\$1" in
  where) exec "$S" "\$@" ;;
  proof) n=\$((\$(cat "$T/sp.n" 2>/dev/null || echo 0) + 1)); echo \$n > "$T/sp.n"
         c=\$(echo \$(cat "$T/sp.codes") | cut -d' ' -f\$n); c=\${c:-1}
         case \$c in 4) echo "LEAKED stand-in" ;; 2) echo "scope-pass proof: .claude/words.txt line 7: stand-in" ;; 5) echo "WAITING stand-in: no ready pull request lands it" ;; *) echo "MISSING stand-in" ;; esac
         exit \$c ;;
  land) exit \$(cat "$T/sp.land" 2>/dev/null || echo 0) ;;
  record) echo "scope-pass record: .claude/words.txt: a re: line matches an empty string in this text" >&2; exit 2 ;;
  *) exit 1 ;;
esac
EOF
chmod +x "$T/mods/aurora/bin/scope-pass"
rm -f "$T/sp.n" "$lg"; echo "1 1 4" > "$T/sp.codes"
FAKE_STEP=stop WEEKLY_CLAUDE="$T/fake-claude" "$T/mods/aurora/bin/weekly-run" aurora --scope node > /dev/null 2>&1; check $? 1 "proof LEAKED after the backstop's record stopped on the word list: exit 1"
grep -q "^FAILED scope node $day: LEAKED" "$lg"; check $? 0 "  FAILED LEAKED, never the word list's stop over it"
leaks() { echo "$(grep "why: Aurora's scope pass did not land" "$V/bulletin.md" | grep -c -- "--scope node $day:") $(grep "why: Aurora's scope pass leaked" "$V/bulletin.md" | grep -c -- "--scope node $day: LEAKED")"; }
check "$(leaks)" "1 1" "  its own bulletin line, beside the ordinary miss posted earlier today"
rm -f "$T/sp.n" "$lg"; echo "4" > "$T/sp.codes"; n0=$(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log")
WEEKLY_NOW=2026-01-02 WEEKLY_CLAUDE="$T/fake-claude" "$T/mods/aurora/bin/weekly-run" aurora --scope node > /dev/null 2>&1
check "$? $(grep -c "^FAILED scope node $day: LEAKED" "$lg") $(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log")" "1 1 $n0" \
  "  LEAKED before any session: LEAKED, and none starts"
check "$(leaks)" "1 1" "  the same leak again adds no line"
# land's own leak (what this host recorded, its working copy changed since), found before any session
sedi "/why: Aurora's scope pass leaked.*--scope node /d" "$V/bulletin.md"; echo 4 > "$T/sp.land"
for again in "a leak only land finds: LEAKED, no session, its own line beside the ordinary miss" "  found again: LEAKED in the log, no second line"; do
  rm -f "$T/sp.n" "$lg"; echo "1" > "$T/sp.codes"
  WEEKLY_CLAUDE="$T/fake-claude" "$T/mods/aurora/bin/weekly-run" aurora --scope node > /dev/null 2>&1
  check "$? $(grep -c "^FAILED scope node $day: LEAKED: .*nothing was sent" "$lg") $(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log") $(leaks)" "1 1 $n0 1 1" "$again"
done
rm -f "$T/sp.n" "$lg"; echo "5" > "$T/sp.codes"
WEEKLY_AGAIN=1 WEEKLY_CLAUDE="$T/fake-claude" "$T/mods/aurora/bin/weekly-run" aurora --scope node > /dev/null 2>&1
check "$? $(grep -c "^FAILED scope node $day: LEAKED: .*nothing was sent" "$lg") $(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log") $(leaks)" "1 1 $n0 1 1" "  found while the pass waits for its pull request, WEEKLY_AGAIN=1: LEAKED, no second pass"
rm -f "$T/sp.n" "$T/sp.land" "$lg"; echo "4" > "$T/sp.codes"
WEEKLY_CLAUDE="$T/fake-claude" "$T/mods/aurora/bin/weekly-run" aurora --scope node > /dev/null 2>&1
check "$? $(leaks) $(grep -c -- "--scope node $day: LEAKED: the inbox file on the vault's main" "$V/bulletin.md")" "1 1 2 1" "  then a leak on the vault's main the same day: its own line, never hidden by the unsent one"
rm -f "$T/sp.n" "$lg"; echo "4" > "$T/sp.codes"
WEEKLY_AGAIN=1 WEEKLY_CLAUDE="$T/fake-claude" "$T/mods/aurora/bin/weekly-run" aurora --scope node > /dev/null 2>&1
check "$? $(grep -c "^FAILED scope node $day: LEAKED" "$lg") $(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log")" "1 1 $n0" \
  "  WEEKLY_AGAIN=1 asks past a recorded pass, never past a LEAKED: no session"
rm -f "$T/sp.n" "$lg"; echo "7" > "$T/sp.codes"
WEEKLY_CLAUDE="$T/fake-claude" "$T/mods/aurora/bin/weekly-run" aurora --scope node > /dev/null 2>&1
check "$? $(grep -c "^FAILED scope node $day: whether $week has its pass cannot be told" "$lg") $(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log")" "1 1 $n0" \
  "  an origin that does not answer: FAILED, and no session"
rm -f "$P/node-knowledge/dreams/$day"*
cp "$T/words.keep3" "$P/node-knowledge/.claude/words.txt"; unrecord "$P/node-knowledge"
printf 're:TKT-[0-9\n' >> "$P/node-knowledge/.claude/words.txt"
out=$("$S" proof node 2>&1); check "$? $(echo "$out" | grep -c 'words.txt line')" "2 1" "proof on a list broken at load, no vault file to trip it: exit 2, naming the list"
# weekly-run through the real where on that list: proof decides, no session
lg="$T/logs/$day-aurora-node.log"; rm -f "$lg"; n0=$(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log")
WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope node > /dev/null 2>&1
check "$? $(grep -c "^FAILED scope node $day: its anchor's .claude/words.txt cannot judge" "$lg") $(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log")" "1 1 $n0" \
  "weekly-run on a list refused at load: FAILED naming the word list, no session"
check "$("$W" aurora --scope node --dry-run | grep -c 'a real run stops at its proof, no session')" 1 "  --dry-run says so"
printf '# Upstream — %s\n\nU1. Seen in sec — rules/x.md\n' "$day" > "$V/inbox/upstream/node.md"; git -C "$V" add inbox/upstream/node.md; git -C "$V" commit -qm "a leak"
rm -f "$lg"; WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope node > /dev/null 2>&1
check "$? $(grep -c "^FAILED scope node $day: LEAKED" "$lg") $(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log")" "1 1 $n0" \
  "  and a leak on the vault's main: LEAKED stands over the list refused at load, no session"
cp "$T/words.keep3" "$P/node-knowledge/.claude/words.txt"
# the node folders cannot be told: proof decides there too
mkdir -p "$(cfg_own wharf-runs/nodes)"; : > "$(cfg_own wharf-runs/nodes/notes.txt)"
check "$("$W" aurora --scope node --dry-run | grep -c "LEAKED on the vault's main")" 1 "a leak on the vault's main beside a stray node file: --dry-run says LEAKED"
rm -f "$lg"; WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope node > /dev/null 2>&1
check "$? $(grep -c "^FAILED scope node $day: LEAKED" "$lg") $(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log")" "1 1 $n0" "  a real run: LEAKED, no session"
git -C "$V" rm -q inbox/upstream/node.md; git -C "$V" commit -qm "undo the leak"
rm -f "$lg"; WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope node > /dev/null 2>&1
check "$? $(grep -c "^FAILED scope node $day: the nodes this host knows cannot be told" "$lg") $(grep -c 'SECTIONS=dream --scope node' "$T/sessions.log")" "1 1 $n0" \
  "  no leak: FAILED naming the nodes, no session"
check "$("$W" aurora --scope node --dry-run | grep -c 'the nodes this host knows cannot be told .*, no session')" 1 "  --dry-run says so"
rm -rf "$(cfg_own wharf-runs/nodes)"
chmod 000 "$P/node-knowledge/.claude/words.txt"
if [ -r "$P/node-knowledge/.claude/words.txt" ]; then echo "  skip  an unreadable word list (this user reads a mode-000 file)"; else
  printf 'nothing of the node\n' > "$f"; "$S" check node "$f" > /dev/null 2> "$T/err"; rc=$?
  check "$rc $(grep -c 'words.txt: cannot be read' "$T/err") $(grep -c Traceback "$T/err") $(wh node ready | grep -c 'cannot be read')" "2 1 0 1" \
    "an unreadable word list: exit 2, not ready, never a traceback"
fi
chmod 644 "$P/node-knowledge/.claude/words.txt"

echo "weekly-run --scope: a scope's login"
lg="$T/logs/$day-aurora-seat.log"
WEEKLY_ACCOUNT="$T/no-such-account" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope seat; check $? 1 "confidential, its login unproved: exit 1"
grep -q "^FAILED scope seat $day: confidential, and its login seat-login could not be proved here" "$lg"; check $? 0 "  not run on another seat"
check "$(grep -c 'SECTIONS=dream --scope seat' "$T/sessions.log")" 0 "  no session started"
printf '#!/bin/sh\necho "{\\"skipped\\": [[\\"seat-login\\", \\"week at 99%%\\"]]}"\nexit 3\n' > "$T/acct"; chmod +x "$T/acct"
WEEKLY_ACCOUNT="$T/acct" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope seat > /dev/null 2>&1; check $? 1 "its login has no room: exit 1"
grep -q "^FAILED scope seat $day: its login seat-login cannot run it now (seat-login: week at 99%)" "$lg"; check $? 0 "  saying why, never another seat"
check "$(grep "Aurora's scope pass did not run" "$V/bulletin.md" | grep -c -- '--scope seat ')" 1 "  retries keep one bulletin line for the scope tonight"
# the line cleared, so this refusal is the one that posts: what it leaves out is judged on its own line
sedi "/Aurora's scope pass did not run.*--scope seat /d" "$V/bulletin.md"
WEEKLY_ACCOUNT="$T/acct" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope seat > /dev/null 2>&1; check $? 1 "  the same refusal with no line yet today: exit 1"
check "$(grep "Aurora's scope pass did not run" "$V/bulletin.md" | grep -c -- '--scope seat ')" 1 "  it posts"
check "$(grep -c 'week at 99' "$V/bulletin.md")" 0 "  account's reasons in the log alone (they can name the anchor)"
printf '#!/bin/sh\necho "{\\"account\\": \\"primary\\", \\"env\\": {\\"CLAUDE_CONFIG_DIR\\": \\"%s/other-dir\\"}}"\n' "$T" > "$T/acct"; chmod +x "$T/acct"
WEEKLY_ACCOUNT="$T/acct" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope seat > /dev/null 2>&1; check $? 1 "account pick answers another login: exit 1"
grep -q "^FAILED scope seat $day: confidential, and its login seat-login could not be proved here — not run on another seat (account pick chose primary)" "$lg"; check $? 0 "  never on that seat"
check "$(grep -c 'other-dir' "$T/sessions.log")" 0 "  no session started there"
printf '{"account": "seat-login", "env": {"CLAUDE_CONFIG_DIR": "%s/seat-dir"}}\n' "$T" > "$T/.account-pick.last"
cat > "$T/acct" <<EOF
#!/bin/sh
echo "\$*" > "$T/acct.args"
echo "account: logins.json: Drive config read timed out after 20 s; using its last good local copy" >&2
cat "$T/.account-pick.last"
EOF
chmod +x "$T/acct"
python3 - "$CLAUDE_REPOS_JSON" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["scopes"]["seat"]["confidential"] = False
json.dump(d, open(p, "w"))
PY
CLAUDE_CONFIG_DIR="$T/caller-dir" WEEKLY_ACCOUNT="$T/acct" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope seat > /dev/null 2>&1
check "$(cat "$T/acct.args")" "pick --repo $P/node-knowledge --json" "account pick --repo <anchor> (named scope omits --room fable)"
check "$("$W" aurora --scope seat --dry-run | grep -cF "  1 login   seat-login, by account pick --repo $P/node-knowledge")" 1 "  named scope dry-run omits --room fable"
check "$(grep 'SECTIONS=dream --scope seat' "$T/sessions.log" | tail -1 | cut -d' ' -f1)" "CONFIG=$T/seat-dir" "  an open scope runs in the copy's picked login after a Drive timeout, never the caller's login"
grep -q '== account stderr: .*Drive config read timed out' "$lg"; check $? 0 "  the timeout warning stays in the log, outside the parsed JSON"

cp "$P/node-knowledge/.claude/words.txt" "$T/words.bak"; printf 'Before\n' >> "$P/node-knowledge/.claude/words.txt"
"$S" record node > /dev/null 2> "$T/err"; rc=$?
check "$([ "$rc" -ne 0 ] && echo refused || echo "passed $rc")" refused "bytes a complete receipt names, and a word added since: the scan still runs and refuses (the third review)"
cp "$T/words.bak" "$P/node-knowledge/.claude/words.txt"
echo "weekly-run --scope on a vendor (2026-12-18): aurora/scope-pass-harness names it, wharf-runs' harness runs it"
# The stand-in harness: `run` writes what the section writes, as fake-claude does, records it and answers a session
# id; `status` reads completed. Its words and what it was handed go to harness.log.
cat > "$T/fake-harness" <<EOF
#!/usr/bin/env bash
if [ "\$1" = run ]; then
  echo "ARGS \$*" >> "$T/harness.log"
  echo "ENV CONFIG=\${CLAUDE_CONFIG_DIR:-default} TOKEN=\${CLAUDE_CODE_OAUTH_TOKEN:-unset}" >> "$T/harness.log"
  echo "BY \${DISPATCH_LAUNCHED_BY-unset}" >> "$T/harness.log"
  if [ -n "\${FAKE_HARNESS_WAIT_ONCE:-}" ] && [ ! -e "\$FAKE_HARNESS_WAIT_ONCE" ]; then
    : > "\$FAKE_HARNESS_WAIT_ONCE"; echo "harness: 3 runs are busy of 3; the next step waits for a run to end" >&2; exit 2
  fi
  [ -n "\${FAKE_HARNESS_RC:-}" ] && { echo "\${FAKE_HARNESS_WORDS:-harness: a stand-in refusal}" >&2; exit "\$FAKE_HARNESS_RC"; }
  [ -n "\${FAKE_HARNESS_SLEEP:-}" ] && sleep "\$FAKE_HARNESS_SLEEP"   # a start that takes a while (agy's init wait)
  d=\$(date +%F); a="$P/pub-knowledge"; mkdir -p "\$a/dreams"
  printf '# Dream — pub — %s\n\nP1. x — AGENTS.md\n' "\$d" > "\$a/dreams/\$d.md"
  printf '# Upstream — pub — %s (1 lines)\n\nU1. A generalised line — rules/x.md\n' "\$d" > "\$a/dreams/\$d-upstream.md"
  "$S" record pub > /dev/null 2>&1
  echo '{"session_id": "conv-pass1", "harness": "agy"}'
elif [ "\$1" = status ]; then
  [ -n "\${FAKE_HARNESS_UNREAD:-}" ] && exit 1
  printf '{"session_id": "%s", "state": "completed"}\n' "\$2"
elif [ "\$1" = stop ]; then
  echo "STOP \$2" >> "$T/harness.log"
fi
EOF
chmod +x "$T/fake-harness"
unpub() {  # today's pub pass undone: its records branch, its dream, its vault inbox file and log line
  unrecord "$P/pub-knowledge"; rm -f "$P/pub-knowledge/dreams/$day"*
  git -C "$V" rm -q --ignore-unmatch inbox/upstream/pub.md
  grep -v 'scope pub:' "$V/log.md" > "$T/log.md"; cp "$T/log.md" "$V/log.md"; git -C "$V" commit -qam "undo pub" > /dev/null 2>&1; true
}
printf 'agy\n' > "$(cfg_own aurora/scope-pass-harness)"
printf 'gemini-4-neon-xhigh\n' > "$(cfg_own aurora/scope-pass-model)"
printf 'xhigh\n' > "$(cfg_own aurora/scope-pass-effort)"
printf 'acct-g\n' > "$(cfg_own aurora/scope-pass-account)"
lg="$T/logs/$day-aurora-pub.log"
out=$("$W" aurora --scope pub --dry-run); check $? 0 "--dry-run with a vendor named: exit 0"
echo "$out" | grep -qF "  1 login   acct-g, by aurora/scope-pass-account (agy)"; check $? 0 "  its login line names the login the key gives harness"
echo "$out" | grep -qF "  2 dream   agy, model gemini-4-neon-xhigh, effort xhigh, login acct-g: harness run --harness agy --mode pass from $P/pub-knowledge"
check $? 0 "  names the harness, the model, the effort and the login, and the road it starts"
unpub; rm -f "$lg" "$T/harness.log"; n0=$(grep -c 'scope pub' "$T/sessions.log")
printf '#!/bin/sh\necho "{\\"skipped\\": [[\\"acct-a\\", \\"week 100%% >= 90%%\\"]]}"\nexit 3\n' > "$T/acct-full"; chmod +x "$T/acct-full"
REGATTA_BUILD_AGENT= CODEX_THREAD_ID= CODEX_SESSION_ID= AGY_SESSION_ID= ANTIGRAVITY_CONVERSATION_ID= GEMINI_SESSION_ID= CLAUDE_CODE_SESSION_ID=typed \
  CLAUDE_CODE_OAUTH_TOKEN=tk WEEKLY_ACCOUNT="$T/acct-full" WEEKLY_HARNESS="$T/fake-harness" WEEKLY_PASS_POLL=0.2 WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1
check "$?" 1 "a pass on agy in an anchor nothing lands from: exit 1, as on Claude"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no Claude session started"
check "$(grep '^ARGS ' "$T/harness.log" | sed 's/--timeout [0-9]*/--timeout N/')" "ARGS run --harness agy --mode pass --cwd $P/pub-knowledge --prompt-file $T/logs/$day-aurora-pub.pass-prompt.md --name evolve-pub --json --timeout N --model gemini-4-neon-xhigh --effort xhigh --account acct-g --account-why aurora/scope-pass-account" \
  "  harness run --mode pass from the anchor, the prompt by file, the model, effort and login the keys name"
check "$(grep '^ENV ' "$T/harness.log")" "ENV CONFIG=default TOKEN=unset" "  the caller's token never reaches the vendor"
check "$(grep '^BY ' "$T/harness.log")" "BY claude-code:typed" "  the session that typed it named as its launcher"
grep -q "^== pass on agy: run conv-pass1 ended completed" "$lg"; check $? 0 "  waited for to its end, through harness status"
grep -q '^== record: {"session_id": "conv-pass1", "state": "completed"}' "$lg"; check $? 0 "  the run's record in the log"
grep -q "^MISSING dreams/$day.md on pub-knowledge's main: .* has no origin" "$lg"; check $? 0 "  then scope-pass proof, as after a Claude pass"
pf="$T/logs/$day-aurora-pub.pass-prompt.md"
check "$(head -1 "$pf")" "# Evolve pass: scope pub, $day" "  the prompt: the section for this scope and day"
check "$(grep -cE '<scope>|<date>' "$pf")" "0" "  its scope and date filled in"
grep -q "^## The section, followed to its end (sections/evolve-scope.md)" "$pf"; check $? 0 "  the aurora skill's evolve-scope section in it"
grep -q "^The vault ($V) is walled for you" "$pf"; check $? 0 "  telling the vendor the vault is walled, its reads recorded as not read"
unpub; rm -f "$lg" "$T/harness.log" "$T/wait-once"
FAKE_HARNESS_WAIT_ONCE="$T/wait-once" WEEKLY_HARNESS="$T/fake-harness" WEEKLY_PASS_POLL=0.2 "$W" aurora --scope pub > /dev/null 2>&1
grep -q "^== pass on agy: refused for now, again in 0.2s" "$lg"; check $? 0 "a pass the run cap holds: waited for, not FAILED"
check "$(grep -c '^ARGS ' "$T/harness.log")" "2" "  and started again once a run ended"
grep -q "^== pass on agy: run conv-pass1 ended completed" "$lg"; check $? 0 "  then waited for to its end"
unpub; rm -f "$lg"
FAKE_HARNESS_RC=2 FAKE_HARNESS_WORDS="harness: 3 runs are busy of 3; the next step waits for a run to end" WEEKLY_CAP=1 \
  WEEKLY_HARNESS="$T/fake-harness" WEEKLY_PASS_POLL=0.5 "$W" aurora --scope pub > /dev/null 2>&1
check "$?" 1 "a pass the run cap holds past the cap: exit 1"
grep -q "^FAILED scope pub $day: the agy pass did not start within the cap (harness run exit 2, refused for now)" "$lg"
check $? 0 "  FAILED as refused for now, never by rule"
unpub; rm -f "$lg" "$T/harness.log"
FAKE_HARNESS_UNREAD=1 WEEKLY_HARNESS="$T/fake-harness" WEEKLY_PASS_POLL=0.1 "$W" aurora --scope pub > /dev/null 2>&1
check "$?" 1 "a pass whose record never reads: exit 1"
grep -q "^STOP conv-pass1" "$T/harness.log"; check $? 0 "  stopped through harness stop"
grep -q "^FAILED scope pub $day: the agy pass conv-pass1 unread (harness status found no record three times), and harness stop did not end it: nothing recorded" "$lg"
check $? 0 "  and nothing recorded over a run not known to have ended"
unpub; rm -f "$lg" "$T/harness.log"
# a TERM while harness run is still starting the pass: bash runs the trap once the start returns, before the id is read
# (traps-portable); the trap reads it from the start's answer and stops that run (the landing review, 2026-12-18)
FAKE_HARNESS_SLEEP=2 WEEKLY_HARNESS="$T/fake-harness" WEEKLY_PASS_POLL=0.2 "$W" aurora --scope pub > /dev/null 2>&1 &
wpid=$!
# up to 30 s for the start: the road to the pass (evolve open, the snapshot, the login) took past 5 s on a Linux node,
# and a TERM before the start meets no pass to stop (the landing review, 2026-12-19)
for _ in $(seq 1 300); do grep -q '^ARGS ' "$T/harness.log" 2>/dev/null && break; sleep 0.1; done
kill -TERM "$wpid"; wait "$wpid"; rc=$?
check "$rc" 143 "a TERM while the pass is starting: weekly-run ends 143"
grep -q "^STOP conv-pass1" "$T/harness.log"; check $? 0 "  and stops the run its start answered, never leaves it running"
unpub; rm -f "$lg" "$T/harness.log"
# a start slower than the trap's grace (agy's can take 70 s): the trap runs at once, never after the start, and ends
# inside launchd's 20 s ExitTimeOut, stopping the run by its name (the landing review, 2026-12-19)
FAKE_HARNESS_SLEEP=40 WEEKLY_HARNESS="$T/fake-harness" WEEKLY_PASS_POLL=0.2 "$W" aurora --scope pub > /dev/null 2>&1 &
wpid=$!
for _ in $(seq 1 300); do grep -q '^ARGS ' "$T/harness.log" 2>/dev/null && break; sleep 0.1; done
t0=$SECONDS; kill -TERM "$wpid"; wait "$wpid"; rc=$?; dt=$((SECONDS - t0))
check "$rc" 143 "a TERM while a slow start runs: weekly-run ends 143"
ok=1; if [ "$dt" -lt 15 ]; then ok=0; fi; check "$ok" 0 "  inside launchd's ExitTimeOut, never waiting the start out (took ${dt}s)"
grep -q "^STOP evolve-pub" "$T/harness.log"; check $? 0 "  and stops the run by its name, its start having answered no id"
unpub; rm -f "$lg"
FAKE_HARNESS_RC=2 WEEKLY_HARNESS="$T/fake-harness" WEEKLY_PASS_POLL=0.2 "$W" aurora --scope pub > /dev/null 2>&1
check "$?" 1 "a pass the harness refuses: exit 1"
grep -q "^FAILED scope pub $day: the agy pass did not start (harness run exit 2, refused by rule)" "$lg"; check $? 0 "  FAILED, saying so"
grep -q "^== harness: harness: a stand-in refusal" "$lg"; check $? 0 "  the harness's own words in the log"
# a weekly-run started inside a weekly-run section (WEEKLY_RUN inherited): the session words that would refuse it at
# harness are dropped by weekly-run itself, so it refuses its own vendor road (the landing review, 2026-12-19)
rm -f "$T/harness.log"
out=$(WEEKLY_RUN=aurora WEEKLY_HARNESS="$T/fake-harness" "$W" aurora --scope pub --dry-run)
check "$? $(echo "$out" | grep -c "refused: scope pub's pass on agy: started inside weekly-run aurora (a nested run starts no vendor pass)")" "1 1" \
  "a nested weekly-run (WEEKLY_RUN set): its vendor pass refused in one line"
check "$(cat "$T/harness.log" 2>/dev/null | grep -c '^ARGS ')" "0" "  the harness never asked"
printf 'bogus\n' > "$(cfg_own aurora/scope-pass-harness)"
out=$("$W" aurora --scope pub --dry-run); check "$? $(echo "$out" | grep -c "refused: scope pub's pass: aurora/scope-pass-harness names 'bogus', not claude, agy or codex")" "1 1" \
  "a harness key naming no harness: refused in one line"
printf 'agy\ncodex\n' > "$(cfg_own aurora/scope-pass-harness)"
out=$("$W" aurora --scope pub --dry-run); check "$? $(echo "$out" | grep -c "aurora/scope-pass-harness holds 'agy codex', not one word")" "1 1" \
  "  a key of two words: refused"
printf 'codex\n' > "$(cfg_own aurora/scope-pass-harness)"; rm -f "$(cfg_own aurora/scope-pass-account)"
out=$("$W" aurora --scope pub --dry-run); echo "$out" | grep -qF "  2 dream   codex, model gemini-4-neon-xhigh, effort xhigh, login the pick of account: harness run --harness codex --mode pass"
check $? 0 "  codex, no login named: the pick names it"
printf 'claude\n' > "$(cfg_own aurora/scope-pass-harness)"
out=$("$W" aurora --scope pub --dry-run); echo "$out" | grep -qF '  2 dream   claude -p "/aurora dream --scope pub"'; check $? 0 "  claude: the claude -p pass, as before"
rm -f "$(cfg_own aurora/scope-pass-harness)" "$(cfg_own aurora/scope-pass-model)" "$(cfg_own aurora/scope-pass-effort)"
out=$("$W" aurora --scope pub --dry-run); echo "$out" | grep -qF '  2 dream   claude -p "/aurora dream --scope pub"'; check $? 0 "  no key: the claude -p pass"

echo "weekly-run --scope: open-scope login walk (evolve-any-node S3)"
# 1. Open scope walks account pick --room fable to a non-default login with room and verifies account allowed across
#    scope repos and vault; caller's exhausted dir and token are replaced, picked/skipped logins named in the log, and
#    the picked dir's skill tools are allowed.
cat > "$T/acct-walk" <<EOF
#!/bin/sh
case "\$1" in
  pick)
    echo "\$*" > "$T/acct-walk.args"
    printf '{"account": "acct-b", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-b-dir"}, "reason": "week 12%% < 90%%", "skipped": [["acct-a", "week 100%% >= 90%%"]]}\n' "$T"
    ;;
  allowed)
    echo "\${CLAUDE_CONFIG_DIR:-default} \$2" >> "$T/acct-walk.allowed"
    exit 0
    ;;
  *) exit 2 ;;
esac
EOF
chmod +x "$T/acct-walk"
unpub; rm -f "$lg" "$T/extra" "$T/extra.allowed" "$T/acct-walk.args" "$T/acct-walk.allowed"
CLAUDE_CONFIG_DIR="$T/caller-exhausted" CLAUDE_CODE_OAUTH_TOKEN=oldtk FAKE_EXTRA_LOG="$T/extra" \
  WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1
check "$(cat "$T/acct-walk.args")" "pick --room fable --repo $P/pub-knowledge --json" "open scope: calls account pick --room fable --repo <anchor> --json"
grep -qF "$T/acct-b-dir $V" "$T/acct-walk.allowed"; check $? 0 "  verifies account allowed on the vault under the picked dir"
grep -qF "$T/acct-b-dir $P/open" "$T/acct-walk.allowed"; check $? 0 "  verifies account allowed on non-anchor scope members"
check "$(cat "$T/extra")" "CONFIG=$T/acct-b-dir TOKEN=unset" "  runs on the picked login's dir and drops inherited token"
grep -qF "== account acct-b ($T/acct-b-dir): week 12% < 90%" "$lg"; check $? 0 "  log names the login taken and its reason"
grep -qF "== account skipped: acct-a: week 100% >= 90%" "$lg"; check $? 0 "  log notes the skipped login"
grep -qF "Bash($T/acct-b-dir/skills/aurora/../../bin/weekly-run where)" "$T/extra.allowed"; check $? 0 "  picked dir's weekly-run where is allowed"
grep -qF "Bash($T/acct-b-dir/skills/aurora/../../bin/memory-diff:*)" "$T/extra.allowed"; check $? 0 "  picked dir's memory-diff is allowed"

# 2. Pick returns default dir (env: {}): unsets caller's CLAUDE_CONFIG_DIR (for allowed check and session) and allows the default dir's skill tools
cat > "$T/acct-walk" <<EOF
#!/bin/sh
case "\$1" in
  pick) printf '{"account": "acct-a", "env": {}, "reason": "week 8%% < 95%%"}\n' ;;
  allowed) echo "\${CLAUDE_CONFIG_DIR:-default} \$2" >> "$T/acct-walk.allowed"; exit 0 ;;
  *) exit 2 ;;
esac
EOF
chmod +x "$T/acct-walk"
unpub; rm -f "$lg" "$T/extra" "$T/extra.allowed" "$T/acct-walk.allowed"
CLAUDE_CONFIG_DIR="$T/caller-other" CLAUDE_CODE_OAUTH_TOKEN=oldtk FAKE_EXTRA_LOG="$T/extra" \
  WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1
check "$(cat "$T/extra")" "CONFIG=default TOKEN=unset" "picked default row: unsets caller's CLAUDE_CONFIG_DIR and token"
grep -qF "default $V" "$T/acct-walk.allowed"; check $? 0 "  checks account allowed with CLAUDE_CONFIG_DIR unset for the default row"
grep -qF "== account acct-a: week 8% < 95%" "$lg"; check $? 0 "  log names the default login taken"
grep -qF "Bash($T/u/.claude/skills/aurora/../../bin/weekly-run where)" "$T/extra.allowed"; check $? 0 "  default dir's weekly-run where is allowed"

# 3. Pick returns a token login: reads token_file into CLAUDE_CODE_OAUTH_TOKEN (never logged); bad token file refuses
printf 'tk42\n' > "$T/tok-good"
tf="$T/tok-good"
cat > "$T/acct-walk" <<EOF
#!/bin/sh
case "\$1" in
  pick) printf '{"account": "acct-tok", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-tok-dir"}, "token_file": "%s", "reason": "week 5%% < 90%%"}\n' "$T" "$tf" ;;
  allowed) exit 0 ;;
  *) exit 2 ;;
esac
EOF
chmod +x "$T/acct-walk"
unpub; rm -f "$lg" "$T/extra"
FAKE_EXTRA_LOG="$T/extra" WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1
check "$(cat "$T/extra")" "CONFIG=$T/acct-tok-dir TOKEN=tk42" "picked token row: exports token from token_file"
check "$(grep -c 'tk42' "$lg")" 0 "  never prints the token in the log"
grep -qF "== account acct-tok ($T/acct-tok-dir): week 5% < 90%" "$lg"; check $? 0 "  log names the token login"
printf '   \n' > "$T/tok-good"
unpub; rm -f "$lg"; n0=$(grep -c 'scope pub' "$T/sessions.log")
WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "empty token file: exit 1"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started"
grep -qF "FAILED scope pub $day: its login acct-tok's token does not read" "$lg"; check $? 0 "  FAILED names the picked login"
printf 'tk42 extra\n' > "$T/tok-good"
unpub; rm -f "$lg"
WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "whitespace in token file: exit 1"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started on malformed token"

# 4. Exit 3 (no login with room): refuses, never borrows the clock session's login, keeps reasons out of bulletin
printf '#!/bin/sh\necho "{\\"account\\": null, \\"skipped\\": [[\\"acct-a\\", \\"week 100%% >= 90%%\\"], [\\"acct-b\\", \\"5h 100%% >= 80%%\\"]]}"\nexit 3\n' > "$T/acct-walk"
chmod +x "$T/acct-walk"
unpub; rm -f "$lg"; sedi "/Aurora's scope pass did not run.*--scope pub /d" "$V/bulletin.md"; n0=$(grep -c 'scope pub' "$T/sessions.log"); b0=$(wc -l < "$V/bulletin.md")
CLAUDE_CONFIG_DIR="$T/caller-exhausted" WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "exit 3 (all logins full): exit 1"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started on exhausted clock login"
grep -qF "FAILED scope pub $day: no account may run it now (acct-a: week 100% >= 90%; acct-b: 5h 100% >= 80%)" "$lg"; check $? 0 "  FAILED in log with each skipped reason"
check "$(( $(wc -l < "$V/bulletin.md") - b0 )) $(grep -c '5h 100%' "$V/bulletin.md")" "1 0" "  one bulletin line, skipped details kept in log alone"
check "$(grep "why: Aurora's scope pass did not land" "$V/bulletin.md" | grep -c -- "--scope pub $day:") $(grep "why: Aurora's scope pass did not run" "$V/bulletin.md" | grep -c -- "--scope pub $day:")" "1 1" "  different whys for the same scope and day keep separate lines"

# 4b. A login tenancy rejects is only a candidate: picked with --no-notes, and the accepted one picked again without it.
#     With no other login the refusal names the rejected one and account's warning, never its raw JSON.
cat > "$T/acct-walk" <<EOF
#!/bin/sh
case "\$1" in
  pick)
    echo "\$*" >> "$T/acct-walk.args"
    case "\$*" in
      *"--skip acct-emp"*)
        if [ -e "$T/acct-walk.only" ]; then
          echo "account: logins.json: Drive config read timed out" >&2
          echo '{"account": null, "skipped": [["acct-emp", "skipped (--skip)"]]}'; exit 3
        fi
        printf '{"account": "acct-b", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-b-dir"}}\n' "$T" ;;
      *) printf '{"account": "acct-emp", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-emp-dir"}}\n' "$T" ;;
    esac ;;
  allowed) case "\$CLAUDE_CONFIG_DIR" in *acct-emp-dir) echo "vault is off acct-emp: tenants"; exit 1 ;; esac ;;
  *) exit 2 ;;
esac
EOF
chmod +x "$T/acct-walk"
unpub; rm -f "$lg" "$T/extra" "$T/acct-walk.args" "$T/acct-walk.only"
FAKE_EXTRA_LOG="$T/extra" WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1
pick="pick --room fable --repo $P/pub-knowledge --json"
check "$(cat "$T/acct-walk.args")" "$(printf '%s\n' "$pick --no-notes" "$pick --no-notes --skip acct-emp" "$pick --skip acct-emp")" \
  "candidates are picked with --no-notes, the accepted login again without it"
check "$(cat "$T/extra")" "CONFIG=$T/acct-b-dir TOKEN=unset" "  runs on the accepted login"
: > "$T/acct-walk.only"; unpub; rm -f "$lg"
WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "every login rejected by tenancy: exit 1"
grep -qF "no account may run it now (acct-emp: vault is off acct-emp: tenants; account: logins.json: Drive config read timed out)" "$lg"
check $? 0 "  FAILED names the rejected login and the warning, no raw JSON"

# 4c. The second, noted pick answers another login (its own paths are checked, and it is the one used) or none (refused).
#     account's standing warnings are logged once, and a failure quotes the last stderr line, where the cause stands.
cat > "$T/acct-walk" <<EOF
#!/bin/sh
case "\$1" in
  pick)
    case "\$*" in
      *--no-notes*) printf '{"account": "acct-b", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-b-dir"}}\n' "$T" ;;
      *) [ ! -e "$T/acct-walk.full" ] || { echo '{"account": null, "skipped": [["acct-b", "week 91% >= 90%"]]}'; exit 3; }
         printf '{"account": "acct-c", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-c-dir"}}\n' "$T" ;;
    esac ;;
  allowed)
    echo "account: budgets.json names a login no row has" >&2
    echo "\$CLAUDE_CONFIG_DIR \$2" >> "$T/acct-walk.allowed"
    [ ! -e "$T/acct-walk.crash" ] || { echo "ImportError: the cause" >&2; exit 1; } ;;
  *) exit 2 ;;
esac
EOF
chmod +x "$T/acct-walk"
unpub; rm -f "$lg" "$T/extra" "$T/acct-walk.allowed" "$T/acct-walk.full" "$T/acct-walk.crash"
FAKE_EXTRA_LOG="$T/extra" WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1
check "$(cat "$T/extra")" "CONFIG=$T/acct-c-dir TOKEN=unset" "the noted pick answers another login: runs on that one"
grep -qF "$T/acct-c-dir $V" "$T/acct-walk.allowed"; check $? 0 "  its own paths were checked"
check "$(grep -c 'budgets.json names' "$lg")" 1 "  account allowed's standing warning is logged once"
: > "$T/acct-walk.full"; unpub; rm -f "$lg"; n0=$(grep -c 'scope pub' "$T/sessions.log")
WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "the noted pick finds no room: exit 1"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started"
rm -f "$T/acct-walk.full"; : > "$T/acct-walk.crash"; unpub; rm -f "$lg"
WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "account allowed crashes after a warning: exit 1"
grep -qF "account allowed failed for acct-b (ImportError: the cause)" "$lg"; check $? 0 "  FAILED quotes the cause, not the warning"

# 5. Exit 4 (no registry on this host): falls back to the login this run started on
printf '#!/bin/sh\necho "account: no registry at %s/no-accounts.json" >&2\nexit 4\n' "$T" > "$T/acct-walk"
chmod +x "$T/acct-walk"
unpub; rm -f "$lg" "$T/extra"
CLAUDE_CONFIG_DIR="$T/caller-start" FAKE_EXTRA_LOG="$T/extra" WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1
check "$(cat "$T/extra" | cut -d' ' -f1)" "CONFIG=$T/caller-start" "exit 4 (no registry): runs on the login it started on"
grep -qF "== account: no account registry here — the login this run was started with" "$lg"; check $? 0 "  log notes absent registry"

# 6. Crashed pick (exit 1 / torn registry / bad JSON) or crashed account allowed: refuses, never borrows clock login
printf '#!/bin/sh\necho "account: accounts.json is not valid JSON: bad" >&2\nexit 1\n' > "$T/acct-walk"
chmod +x "$T/acct-walk"
unpub; rm -f "$lg"; sedi "/Aurora's scope pass did not run.*--scope pub /d" "$V/bulletin.md"; n0=$(grep -c 'scope pub' "$T/sessions.log"); b0=$(wc -l < "$V/bulletin.md")
CLAUDE_CONFIG_DIR="$T/caller-start" WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "crashed account pick (exit 1): exit 1"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started"
grep -qF "FAILED scope pub $day: account pick failed — no login selected (account: accounts.json is not valid JSON: bad)" "$lg"; check $? 0 "  FAILED quotes stderr reason in log"
check "$(( $(wc -l < "$V/bulletin.md") - b0 )) $(grep -c 'not valid JSON' "$V/bulletin.md")" "1 0" "  one bulletin line, stderr kept in log alone"
printf '#!/bin/sh\necho "not json"\n' > "$T/acct-walk"; chmod +x "$T/acct-walk"
unpub; rm -f "$lg"
WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "malformed JSON from account pick: exit 1"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started on malformed JSON"
cat > "$T/acct-walk" <<EOF
#!/bin/sh
case "\$1" in
  pick) printf '{"account": "acct-b", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-b-dir"}}\n' "$T" ;;
  allowed) echo "account: tenants.json is not readable JSON" >&2; exit 1 ;;
  *) exit 2 ;;
esac
EOF
chmod +x "$T/acct-walk"
unpub; rm -f "$lg"
WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "crashed account allowed: exit 1 (fail closed)"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started when account allowed fails"
grep -qF "FAILED scope pub $day: account allowed failed for acct-b (account: tenants.json is not readable JSON)" "$lg"; check $? 0 "  FAILED quotes allowed error"

# 7. Optional lighthouse peer absent (aurora + regatta alone, no lighthouse beside them): falls back to caller's login
mkdir -p "$T/mods-nolh"; cp -R "$D" "$T/mods-nolh/aurora"; cp -R "$D/../regatta" "$T/mods-nolh/regatta"
unpub; rm -f "$lg" "$T/extra"
CLAUDE_CONFIG_DIR="$T/caller-peerless" FAKE_EXTRA_LOG="$T/extra" WEEKLY_CLAUDE="$T/fake-claude" "$T/mods-nolh/aurora/bin/weekly-run" aurora --scope pub > /dev/null 2>&1
check "$(cat "$T/extra" | cut -d' ' -f1)" "CONFIG=$T/caller-peerless" "lighthouse absent: runs on the login it started on"
grep -qF "== account: no account tool here — the login this run was started with" "$lg"; check $? 0 "  log notes absent account tool"

# 8. Confidential scope naming no login: still does not walk open logins
cat > "$T/acct-walk" <<EOF
#!/bin/sh
echo "called" > "$T/acct-node.called"
printf '{"account": "acct-b", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-b-dir"}}\n' "$T"
EOF
chmod +x "$T/acct-walk"
unrecord "$P/node-knowledge"; rm -f "$P/node-knowledge/dreams/$day"* "$T/acct-node.called" "$T/logs/$day-aurora-node.log"
git -C "$V" rm -q --ignore-unmatch inbox/upstream/node.md; git -C "$V" commit -qam "undo node for s3" > /dev/null 2>&1; true
CLAUDE_CONFIG_DIR="$T/caller-node" WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope node > /dev/null 2>&1
check "$([ -e "$T/acct-node.called" ] && echo called || echo skipped)" skipped "confidential scope naming no login: never walks account pick"
grep -qF "== account: the one this run started on (scope node names none)" "$T/logs/$day-aurora-node.log"; check $? 0 "  the run reached the login step"

# 9. Real lighthouse account tool end-to-end (--room fable): walks past non-Fable acct-pro and Fable-exhausted acct-fex
#    to acct-fok with Fable room (zero network)
mkdir -p "$T/real-pro" "$T/real-fex" "$T/real-fok"
python3 - "$T" <<'PY'
import json, os, sys, time
t = sys.argv[1]; now = time.time()
reg = {"accounts": [
    {"label": "acct-pro", "provider": "claude", "home": os.path.join(t, "real-pro"), "enabled": True, "rules": {"week_max": 90}},
    {"label": "acct-fex", "provider": "claude", "home": os.path.join(t, "real-fex"), "enabled": True, "rules": {"week_max": 90}},
    {"label": "acct-fok", "provider": "claude", "home": os.path.join(t, "real-fok"), "enabled": True, "rules": {"week_max": 90}},
]}
open(os.path.join(t, "real-accounts.json"), "w").write(json.dumps(reg))
rows = [
    ("real-pro", "11111111-1111-1111-1111-111111111111", "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", {"plan": "pro", "fable": False, "seven_day": 10, "five_hour": 5}),
    ("real-fex", "22222222-2222-2222-2222-222222222222", "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb", {"plan": "max", "fable": True, "seven_day": 20, "five_hour": 5, "fable_week": 100}),
    ("real-fok", "33333333-3333-3333-3333-333333333333", "cccccccc-cccc-cccc-cccc-cccccccccccc", {"plan": "max", "fable": True, "seven_day": 15, "five_hour": 5, "fable_week": 12}),
]
for name, uid, org, lim in rows:
    d = os.path.join(t, name)
    open(os.path.join(d, ".claude.json"), "w").write(json.dumps({"oauthAccount": {"accountUuid": uid, "organizationUuid": org}}))
    open(os.path.join(d, ".credentials.json"), "w").write(json.dumps({"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}}))
    open(os.path.join(d, "usage-probe.json"), "w").write(json.dumps({"at": now, "account": uid[:8], "org": org[:8], "limits": lim}))
PY
unpub; rm -f "$lg" "$T/extra"
ACCOUNTS_FILE="$T/real-accounts.json" ACCOUNT_CLAUDE=/bin/false CLAUDE_CONFIG_DIR="$T/real-pro" FAKE_EXTRA_LOG="$T/extra" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1
check "$(cat "$T/extra")" "CONFIG=$T/real-fok TOKEN=unset" "real account pick --room fable: walks past non-Fable acct-pro and Fable-exhausted acct-fex to acct-fok"
grep -qE "^== account acct-fok \($T/real-fok\): .*Fable's week 12%" "$lg"; check $? 0 "  log names acct-fok and its Fable headroom"
grep -qF "acct-pro: no Fable on its plan" "$lg"; check $? 0 "  log names skipped non-Fable acct-pro"
grep -qF "acct-fex: Fable's week 100%" "$lg"; check $? 0 "  log names skipped Fable-exhausted acct-fex"

# 10. Multi-tenant safety (real account + tenants.json): an un-tenanted open scope's anchor never lets an employer seat
#     run a Claude pass that reads the owner vault, layer, or tenanted member repos (registered, unregistered,
#     absolute-path, or space-containing).
mkdir -p "$T/mt-own" "$T/mt-emp" "$(cfg_own lighthouse)" "$P/my-vault" "$P/my-layer" "$P/emp-app" "$P/emp app"
printf 'my-vault\n' > "$(cfg_own lighthouse/vault)"
cat > "$T/mt-accounts.json.tenants" <<'EOF'
{
  "own": {"repos": ["my-vault", "my-layer"], "logins": ["acct-own"]},
  "emp": {"repos": ["emp-app", "emp app"], "logins": ["acct-emp"]}
}
EOF
mt_seed() {  # mt_seed <own_week> <emp_week> <order: own-first|emp-first>
  python3 - "$T" "$1" "$2" "$3" <<'PY'
import json, os, sys, time
t, ow, ew, order = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
now = time.time()
r_own = {"label": "acct-own", "provider": "claude", "home": os.path.join(t, "mt-own"), "enabled": True, "rules": {"week_max": 90}}
r_emp = {"label": "acct-emp", "provider": "claude", "home": os.path.join(t, "mt-emp"), "enabled": True, "rules": {"week_max": 90}}
reg = {"accounts": [r_emp, r_own] if order == "emp-first" else [r_own, r_emp]}
open(os.path.join(t, "mt-accounts.json"), "w").write(json.dumps(reg))
for name, uid, org, wk in (("mt-own", "44444444-4444-4444-4444-444444444444", "dddddddd-dddd-dddd-dddd-dddddddddddd", ow),
                           ("mt-emp", "55555555-5555-5555-5555-555555555555", "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee", ew)):
    d = os.path.join(t, name)
    open(os.path.join(d, ".claude.json"), "w").write(json.dumps({"oauthAccount": {"accountUuid": uid, "organizationUuid": org}}))
    open(os.path.join(d, ".credentials.json"), "w").write(json.dumps({"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}}))
    open(os.path.join(d, "usage-probe.json"), "w").write(json.dumps({"at": now, "account": uid[:8], "org": org[:8], "limits": {"plan": "max", "fable": True, "seven_day": wk, "five_hour": 5, "fable_week": wk}}))
PY
}
# 10a: acct-own exhausted (100%), acct-emp has room (10%): refuses rather than sending owner vault data to acct-emp
mt_seed 100 10 own-first
unpub; rm -f "$lg"; n0=$(grep -c 'scope pub' "$T/sessions.log")
ACCOUNTS_FILE="$T/mt-accounts.json" ACCOUNT_CLAUDE=/bin/false ATLAS_LAYER="$P/my-layer" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "multi-tenant: acct-own full and acct-emp free refuses pub (exit 1)"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started on employer seat acct-emp"
grep -qF "FAILED scope pub $day: no account may run it now" "$lg"; check $? 0 "  FAILED in log"
grep -qF "acct-emp: my-vault is off acct-emp" "$lg"; check $? 0 "  log records acct-emp refused on my-vault"

# 10b: acct-emp listed first (10%) and acct-own second (15%): skips acct-emp via account allowed + --skip, picks acct-own
mt_seed 15 10 emp-first
unpub; rm -f "$lg" "$T/extra"
ACCOUNTS_FILE="$T/mt-accounts.json" ACCOUNT_CLAUDE=/bin/false ATLAS_LAYER="$P/my-layer" FAKE_EXTRA_LOG="$T/extra" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1
check "$(cat "$T/extra")" "CONFIG=$T/mt-own TOKEN=unset" "multi-tenant: skips employer acct-emp and walks on to owner acct-own"
grep -qF "== account acct-own ($T/mt-own):" "$lg"; check $? 0 "  log names acct-own"
grep -qF "acct-emp: my-vault is off acct-emp" "$lg"; check $? 0 "  log records skipped acct-emp"

# 10c: scope has an employer non-anchor member repo (emp-app) beside owner vault: neither seat is allowed on all paths -> refuses
python3 - "$CLAUDE_REPOS_JSON" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["repos"]["emp-app"] = {}
d["scopes"]["pub"]["repos"] = ["pub-knowledge", "open", "emp-app"]
json.dump(d, open(p, "w"))
PY
mt_seed 15 10 own-first
unpub; rm -f "$lg"; n0=$(grep -c 'scope pub' "$T/sessions.log")
ACCOUNTS_FILE="$T/mt-accounts.json" ACCOUNT_CLAUDE=/bin/false ATLAS_LAYER="$P/my-layer" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "multi-tenant: scope mixing owner vault and employer member repo refuses (exit 1)"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started on either seat"
grep -qF "acct-own: emp-app is off acct-own" "$lg"; check $? 0 "  log records acct-own refused on emp-app"
grep -qF "acct-emp: my-vault is off acct-emp" "$lg"; check $? 0 "  log records acct-emp refused on my-vault"

# 10c2: the same member absent here and kept off this host by the clone policy: still refused, since week-digest reads its
#       sessions from the transcript mirror and the local archive
rmdir "$P/emp-app"
python3 - "$CLAUDE_REPOS_JSON" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["repos"]["emp-app"] = {"hosts": ["otherhost"]}
json.dump(d, open(p, "w"))
PY
unpub; rm -f "$lg" "$T/extra"
ACCOUNTS_FILE="$T/mt-accounts.json" ACCOUNT_CLAUDE=/bin/false ATLAS_LAYER="$P/my-layer" FAKE_EXTRA_LOG="$T/extra" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "multi-tenant: a member kept off this host is still checked (exit 1)"
check "$([ -e "$T/extra" ] && echo ran || echo refused)" refused "  no session started"
grep -qF "acct-own: emp-app is off acct-own" "$lg"; check $? 0 "  log records acct-own refused on absent emp-app"
mkdir -p "$P/emp-app"

# 10d: absolute-path employer member not registered in repos: still checked and refused
python3 - "$CLAUDE_REPOS_JSON" "$P/emp-app" <<'PY'
import json, sys
p, abs_emp = sys.argv[1], sys.argv[2]; d = json.load(open(p))
d["repos"].pop("emp-app", None)
d["scopes"]["pub"]["repos"] = ["pub-knowledge", "open", abs_emp]
json.dump(d, open(p, "w"))
PY
unpub; rm -f "$lg"; n0=$(grep -c 'scope pub' "$T/sessions.log")
ACCOUNTS_FILE="$T/mt-accounts.json" ACCOUNT_CLAUDE=/bin/false ATLAS_LAYER="$P/my-layer" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "multi-tenant: unregistered absolute-path member refuses (exit 1)"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started for unregistered absolute-path member"
grep -qF "acct-own: emp-app is off acct-own" "$lg"; check $? 0 "  log records acct-own refused on absolute-path emp-app"

# 10e: unregistered relative employer member key not in repos: still checked and refused
python3 - "$CLAUDE_REPOS_JSON" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["repos"].pop("emp-app", None)
d["scopes"]["pub"]["repos"] = ["pub-knowledge", "open", "emp-app"]
json.dump(d, open(p, "w"))
PY
unpub; rm -f "$lg"; n0=$(grep -c 'scope pub' "$T/sessions.log")
ACCOUNTS_FILE="$T/mt-accounts.json" ACCOUNT_CLAUDE=/bin/false ATLAS_LAYER="$P/my-layer" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "multi-tenant: unregistered relative member refuses (exit 1)"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started for unregistered relative member"
grep -qF "acct-own: emp-app is off acct-own" "$lg"; check $? 0 "  log records acct-own refused on unregistered emp-app"

# 10f: registered member key containing a space: NUL-delimited path keeps it intact and refuses
python3 - "$CLAUDE_REPOS_JSON" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["repos"]["emp app"] = {}
d["scopes"]["pub"]["repos"] = ["pub-knowledge", "open", "emp app"]
json.dump(d, open(p, "w"))
PY
unpub; rm -f "$lg"; n0=$(grep -c 'scope pub' "$T/sessions.log")
ACCOUNTS_FILE="$T/mt-accounts.json" ACCOUNT_CLAUDE=/bin/false ATLAS_LAYER="$P/my-layer" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 1 "multi-tenant: member key with space refuses (exit 1)"
check "$(grep -c 'scope pub' "$T/sessions.log")" "$n0" "  no session started for space-containing member"
grep -qF "acct-own: emp app is off acct-own" "$lg"; check $? 0 "  log records acct-own refused on space-containing emp app"

# 10g: named/confidential scope omits --room fable so real account runs on unread probe (unread_own) and team plan
mkdir -p "$T/mt-seat"
python3 - "$CLAUDE_REPOS_JSON" "$T" <<'PY'
import json, os, sys
rp, t = sys.argv[1], sys.argv[2]
d = json.load(open(rp))
d["scopes"]["seat"]["confidential"] = True
d["scopes"]["seat"]["login"] = "seat-a"
json.dump(d, open(rp, "w"))
reg = {"accounts": [{"label": "seat-a", "provider": "claude", "home": os.path.join(t, "mt-seat"), "enabled": True, "rules": {"week_max": 90}}]}
open(os.path.join(t, "seat-accounts.json"), "w").write(json.dumps(reg))
open(os.path.join(t, "seat-accounts.json.tenants"), "w").write(json.dumps({"cli": {"repos": ["node-knowledge"], "logins": ["seat-a"]}}))
sd = os.path.join(t, "mt-seat")
open(os.path.join(sd, ".claude.json"), "w").write(json.dumps({"oauthAccount": {"accountUuid": "66666666-6666-6666-6666-666666666666", "organizationUuid": "ffffffff-ffff-ffff-ffff-ffffffffffff"}}))
open(os.path.join(sd, ".credentials.json"), "w").write(json.dumps({"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}}))
PY
rm -f "$T/mt-seat/usage-probe.json" "$T/extra" "$T/logs/$day-aurora-seat.log"
unrecord "$P/node-knowledge"; rm -f "$P/node-knowledge/dreams/$day"*
git -C "$V" rm -q --ignore-unmatch inbox/upstream/seat.md; git -C "$V" commit -qam "undo seat for s3" > /dev/null 2>&1; true
ACCOUNTS_FILE="$T/seat-accounts.json" ACCOUNT_CLAUDE=/bin/false FAKE_EXTRA_LOG="$T/extra" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope seat > /dev/null 2>&1
check "$(cat "$T/extra")" "CONFIG=$T/mt-seat TOKEN=unset" "named confidential scope (unread probe): runs via unread_own without --room fable"
python3 - "$T/mt-seat/usage-probe.json" <<'PY'
import json, sys, time
open(sys.argv[1], "w").write(json.dumps({"at": time.time(), "account": "66666666", "org": "ffffffff",
    "limits": {"plan": "team", "fable": None, "seven_day": 15, "five_hour": 5}}))
PY
rm -f "$T/extra" "$T/logs/$day-aurora-seat.log"
unrecord "$P/node-knowledge"; rm -f "$P/node-knowledge/dreams/$day"*
git -C "$V" rm -q --ignore-unmatch inbox/upstream/seat.md; git -C "$V" commit -qam "undo seat2 for s3" > /dev/null 2>&1; true
ACCOUNTS_FILE="$T/seat-accounts.json" ACCOUNT_CLAUDE=/bin/false FAKE_EXTRA_LOG="$T/extra" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope seat > /dev/null 2>&1
check "$(cat "$T/extra")" "CONFIG=$T/mt-seat TOKEN=unset" "named confidential scope (team plan, fable=null): runs without --room fable"

# 10h: wildcard/overlapping open scope beside a confidential scope in another tenant skips fenced confidential members
#      and picks the owner seat, while still checking non-confidential employer members
newrepo "$P/all-knowledge" '["memory/", "dreams/", "evolve/"]' '["dreams/"]'
python3 - "$CLAUDE_REPOS_JSON" "$T" <<'PY'
import json, os, sys
rp, t = sys.argv[1], sys.argv[2]
d = json.load(open(rp))
d["repos"].pop("emp app", None)
d["repos"].pop("emp-app", None)
d["repos"]["all-knowledge"] = {}
d["scopes"]["all"] = {"file": "a", "repos": ["all-knowledge", "*"], "confidential": False}
json.dump(d, open(rp, "w"))
ten = {
    "own": {"repos": ["my-vault", "my-layer"], "logins": ["acct-own"]},
    "client": {"repos": ["node-knowledge", "sec"], "logins": ["acct-emp"]},
}
open(os.path.join(t, "mt-accounts.json.tenants"), "w").write(json.dumps(ten))
PY
mt_seed 15 10 own-first
rm -f "$T/extra" "$T/logs/$day-aurora-all.log"
ACCOUNTS_FILE="$T/mt-accounts.json" ACCOUNT_CLAUDE=/bin/false ATLAS_LAYER="$P/my-layer" FAKE_EXTRA_LOG="$T/extra" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope all > /dev/null 2>&1
check "$(cat "$T/extra")" "CONFIG=$T/mt-own TOKEN=unset" "multi-tenant wildcard open scope: skips confidential scope members in another tenant and runs on acct-own"
grep -qF "== account acct-own ($T/mt-own):" "$T/logs/$day-aurora-all.log"; check $? 0 "  log names acct-own for wildcard open scope"
# Adding a non-confidential employer repo under the same wildcard scope is still checked and refused
python3 - "$CLAUDE_REPOS_JSON" "$T" <<'PY'
import json, os, sys
rp, t = sys.argv[1], sys.argv[2]
d = json.load(open(rp))
d["repos"]["emp-app"] = {}
json.dump(d, open(rp, "w"))
ten = json.load(open(os.path.join(t, "mt-accounts.json.tenants")))
ten["emp"] = {"repos": ["emp-app"], "logins": ["acct-emp"]}
open(os.path.join(t, "mt-accounts.json.tenants"), "w").write(json.dumps(ten))
PY
unrecord "$P/all-knowledge"; rm -f "$P/all-knowledge/dreams/$day"* "$T/logs/$day-aurora-all.log"
git -C "$V" rm -q --ignore-unmatch inbox/upstream/all.md; git -C "$V" commit -qam "undo all for emp-app" > /dev/null 2>&1; true
n0=$(grep -c 'SECTIONS=dream --scope all' "$T/sessions.log")
ACCOUNTS_FILE="$T/mt-accounts.json" ACCOUNT_CLAUDE=/bin/false ATLAS_LAYER="$P/my-layer" \
  WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope all > /dev/null 2>&1
check "$? $(grep -c 'SECTIONS=dream --scope all' "$T/sessions.log")" "1 $n0" "  wildcard open scope with non-confidential employer repo still refuses"
grep -qF "acct-own: emp-app is off acct-own" "$T/logs/$day-aurora-all.log"; check $? 0 "  log records acct-own refused on non-confidential emp-app"

# Restore pub's members and drop multi-tenant files for the quiet case below
python3 - "$CLAUDE_REPOS_JSON" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["repos"].pop("emp app", None)
d["repos"].pop("emp-app", None)
d["repos"].pop("all-knowledge", None)
d["scopes"].pop("all", None)
d["scopes"]["pub"]["repos"] = ["pub-knowledge", "open"]
json.dump(d, open(p, "w"))
PY
git -C "$V" rm -q --ignore-unmatch inbox/upstream/all.md; git -C "$V" commit -qam "clean all" > /dev/null 2>&1; true
rm -f "$(cfg_own lighthouse/vault)" "$T/mt-accounts.json.tenants" "$T/seat-accounts.json" "$T/seat-accounts.json.tenants"

# 11. Quiet open scope earns $0 quiet receipt BEFORE scope_account runs (even when all Claude logins are full or pick fails)
unpub
git -C "$P/open" init -q -b main && git -C "$P/open" commit -q --allow-empty -m init
ql="$T/u/.local/state/regatta"; qnow=$(date -u +%Y-%m-%dT%H:%M:%SZ)
mkdir -p "$(cfg_own sextant)" "$ql"
printf '{"goals": [{"id": "g1"}]}\n' > "$(cfg_own sextant/north-star.json)"
printf '%s\tpub\tBash\n' "$qnow" > "$ql/fence.log"
printf '{"time": "%s"}\n' "$qnow" > "$ql/ops.jsonl"
printf '{"time": "%s"}\n' "$qnow" > "$ql/ops-verdicts.jsonl"
"$D/bin/evolve" open pub --day "$day" > /dev/null 2>&1
"$D/bin/evolve" coverage --scope pub --promote > /dev/null 2>&1
# as an earlier week's evolve record commits it: this week's receipt would be the proof, and end the run before evolve open
python3 "$D/tests/land_baseline.py" "$ql/aurora/evolve/manifests/pub.complete.json" "$P/pub-knowledge" 2026-01-05
printf '#!/bin/sh\necho "called" > "%s/quiet-acct.called"\necho "{\\"account\\": null, \\"skipped\\": [[\\"acct-a\\", \\"week 100%% >= 90%%\\"]]}"\nexit 3\n' "$T" > "$T/acct-quiet"
chmod +x "$T/acct-quiet"
sedi '/--scope pub /d' "$V/bulletin.md"   # an earlier line today would hide a wrong post
rm -f "$lg" "$T/quiet-acct.called"; n0=$(grep -c 'scope pub' "$T/sessions.log"); b0=$(wc -l < "$V/bulletin.md")
WEEKLY_ACCOUNT="$T/acct-quiet" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 0 "quiet open scope with all logins full (exit 3): exit 0"
grep -qF "RECEIPT quiet: evolve open pub --day $day earned it at zero cost, no session" "$lg"; check $? 0 "  earns quiet receipt at \$0"
check "$([ -e "$T/quiet-acct.called" ] && echo called || echo uncalled) $(grep -c 'scope pub' "$T/sessions.log") $(( $(wc -l < "$V/bulletin.md") - b0 ))" "uncalled $n0 0" \
  "  never calls account pick, starts no session, posts no bulletin alert"
printf '#!/bin/sh\necho "called" > "%s/quiet-acct.called"\necho "account: accounts.json is not valid JSON" >&2\nexit 1\n' "$T" > "$T/acct-quiet"
chmod +x "$T/acct-quiet"
rm -f "$lg" "$T/quiet-acct.called"
WEEKLY_ACCOUNT="$T/acct-quiet" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1; check $? 0 "quiet open scope with crashing account pick (exit 1): exit 0"
grep -qF "RECEIPT quiet: evolve open pub --day $day earned it at zero cost, no session" "$lg"; check $? 0 "  still earns quiet receipt at \$0"
check "$([ -e "$T/quiet-acct.called" ] && echo called || echo uncalled)" uncalled "  account pick still never called"

# 12. Sweep-style start (no session login behind it: CLAUDE_CONFIG_DIR and CLAUDE_CODE_OAUTH_TOKEN unset) walks to a
#     login with room, and refuses with its own line when none has room; an open scope that names a login keeps today's
#     unproved fallback to the start login (never walking) while still refusing exit 3.
cat > "$T/acct-walk" <<EOF
#!/bin/sh
case "\$1" in
  pick) printf '{"account": "acct-b", "env": {"CLAUDE_CONFIG_DIR": "%s/acct-b-dir"}, "reason": "week 10%% < 90%%"}\n' "$T" ;;
  allowed) exit 0 ;;
  *) exit 2 ;;
esac
EOF
chmod +x "$T/acct-walk"
unpub; rm -f "$lg" "$T/extra" "$P/pub-knowledge/dreams/$day"*
# make pub awake again (remove quiet markers created by case 11)
rm -f "$T/u/.local/state/regatta/fence.log" "$T/u/.local/state/regatta/ops.jsonl" "$T/u/.local/state/regatta/ops-verdicts.jsonl" "$(cfg_own sextant/north-star.json)"
env -u CLAUDE_CONFIG_DIR -u CLAUDE_CODE_OAUTH_TOKEN FAKE_EXTRA_LOG="$T/extra" \
  WEEKLY_ACCOUNT="$T/acct-walk" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope pub > /dev/null 2>&1
check "$(cat "$T/extra")" "CONFIG=$T/acct-b-dir TOKEN=unset" "sweep start (no session login): walks to acct-b and runs on it"
python3 - "$CLAUDE_REPOS_JSON" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["scopes"]["seat"]["confidential"] = False
d["scopes"]["seat"]["login"] = "seat-login"
json.dump(d, open(p, "w"))
PY
unrecord "$P/node-knowledge"; rm -f "$P/node-knowledge/dreams/$day"* "$T/extra" "$T/logs/$day-aurora-seat.log"
git -C "$V" rm -q --ignore-unmatch inbox/upstream/seat.md; git -C "$V" commit -qam "undo seat for open-named" > /dev/null 2>&1; true
printf '#!/bin/sh\necho "{\\"account\\": \\"acct-b\\", \\"env\\": {\\"CLAUDE_CONFIG_DIR\\": \\"%s/acct-b-dir\\"}}"\n' "$T" > "$T/acct-other"
chmod +x "$T/acct-other"
CLAUDE_CONFIG_DIR="$T/caller-open-named" FAKE_EXTRA_LOG="$T/extra" \
  WEEKLY_ACCOUNT="$T/acct-other" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope seat > /dev/null 2>&1
check "$(cat "$T/extra")" "CONFIG=$T/caller-open-named TOKEN=unset" "open scope naming a login (pick chose another): keeps start-login fallback, never walks"
grep -qF "== account: seat-login unproved (account pick chose acct-b) — the one this run started on, as an open scope may" "$T/logs/$day-aurora-seat.log"
check $? 0 "  log states the unproved fallback for an open named scope"
unrecord "$P/node-knowledge"; rm -f "$P/node-knowledge/dreams/$day"* "$T/logs/$day-aurora-seat.log"
git -C "$V" rm -q --ignore-unmatch inbox/upstream/seat.md; git -C "$V" commit -qam "undo seat for open-named-ex3" > /dev/null 2>&1; true
printf '#!/bin/sh\necho "{\\"skipped\\": [[\\"seat-login\\", \\"week 100%% >= 90%%\\"]]}"\nexit 3\n' > "$T/acct-other"
chmod +x "$T/acct-other"
n0=$(grep -c 'SECTIONS=dream --scope seat' "$T/sessions.log")
CLAUDE_CONFIG_DIR="$T/caller-open-named" WEEKLY_ACCOUNT="$T/acct-other" WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora --scope seat > /dev/null 2>&1
check "$? $(grep -c 'SECTIONS=dream --scope seat' "$T/sessions.log")" "1 $n0" "open scope naming a login (exit 3): refuses, no session"
grep -qF "FAILED scope seat $day: its login seat-login cannot run it now (seat-login: week 100% >= 90%)" "$T/logs/$day-aurora-seat.log"
check $? 0 "  log states named-login refusal"

echo; [ "$fails" -eq 0 ] && echo "scope-pass: all ok" || { echo "scope-pass: $fails failed"; exit 1; }
