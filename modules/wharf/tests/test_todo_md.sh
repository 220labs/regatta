#!/usr/bin/env bash
# Tests for bin/todo-md — TODO.md items by id: the lint, list, done, migrate, and the proof the ids and
# the union line were for: two branches that each append an item merge and rebase without a conflict.
# Scratch repos only.
#   bash modules/wharf/tests/test_todo_md.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
TM="$B/todo-md"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
# local has()/hasnt(): match a string, not a file as suite.sh's has does (kept as variant of suite.sh)
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [$1]"; fails=$((fails+1));; esac; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  FAIL $3: [$2] found in [$1]"; fails=$((fails+1));; *) echo "  ok   $3";; esac; }
# git's identity in a file of the suite's own (a moved or bare runner has none; AGENTS.md's Traps)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
# A citation written in a fixture is spelled through $C (an id), $N (a number) or $I (a filed bug), so this file holds none
# the repo's own lint would judge.
C="TODO.md" N="TODO"

# repo <dir>: a git repo with a well-formed TODO.md, the union line, one live and one record file.
repo() {
  local R="$1"
  git init -q "$R"
  cat > "$R/TODO.md" <<'EOF'
# TODO — what a fresh session must pick up

- [alpha] **Alpha** — first thing. Context: `docs/a.md`.
  Second line of alpha.
- [beta-2] **Beta** — second thing.

- [gamma] **Gamma** — third thing.
EOF
  printf 'TODO.md merge=union\nCHANGELOG.md merge=union\n' > "$R/.gitattributes"
  mkdir -p "$R/docs" "$R/src"
  printf 'see %s [alpha]\n' "$C" > "$R/src/code.py"
  printf 'see %s [beta-2] and %s [gone]\n' "$C" "$C" > "$R/docs/old-2026-10-01.md"
  git -C "$R" add -A && git -C "$R" commit -qm base
}

echo "== lint"
R="$T/ok"; repo "$R"
out=$("$TM" lint "$R"); check "$?" 0 "a clean repo passes"
check "$(echo "$out" | tail -1)" "todo-md: 3 items, 3 citations, 0 findings" "  and counts its items and citations"
printf '1. **Numbered** — x\n' >> "$R/TODO.md"
out=$("$TM" lint "$R"); check "$?" 1 "a numbered item fails"
echo "$out" | grep -q "TODO.md:8: a numbered item"; check $? 0 "  naming its line"
R="$T/bare"; repo "$R"; printf -- '- **No id** — x\n' >> "$R/TODO.md"
"$TM" lint "$R" | grep -q "an item without an id"; check $? 0 "a bullet without an id fails"
R="$T/dup"; repo "$R"; printf -- '- [alpha] **Alpha again**\n' >> "$R/TODO.md"
"$TM" lint "$R" | grep -q "id \[alpha\] is a duplicate"; check $? 0 "a duplicate id fails"
R="$T/long"; repo "$R"; printf -- '- [abcdefghij-abcdefghij-abcde] **Long**\n' >> "$R/TODO.md"
"$TM" lint "$R" | grep -q "longer than 24"; check $? 0 "an id over 24 characters fails"
R="$T/noattr"; repo "$R"; git -C "$R" rm -q .gitattributes
"$TM" lint "$R" | grep -q "^  FAIL .gitattributes: no \`TODO.md merge=union\` line"; check $? 0 "no union line fails"
R="$T/fence"; repo "$R"; printf '\n```\n1. not an item\n- neither\n```\n' >> "$R/TODO.md"
"$TM" lint "$R" >/dev/null; check "$?" 0 "list markers inside a fenced block are no items"

echo "== citations"
R="$T/cite"; repo "$R"
printf 'see %s [missing]\n' "$C" >> "$R/src/code.py"
out=$("$TM" lint "$R"); check "$?" 1 "a live file citing an id TODO.md lacks fails"
echo "$out" | grep -q "src/code.py:2: TODO.md \[missing\] names no item"; check $? 0 "  naming the file and line"
echo "$out" | grep -q "docs/old"; check $? 1 "  a record (docs/) may cite an item since done"
R="$T/cl"; repo "$R"; mkdir -p "$R/m"; printf -- '- %s [gone] was fixed\n' "$C" > "$R/m/CHANGELOG.md"
"$TM" lint "$R" >/dev/null; check "$?" 0 "  and so may a CHANGELOG"
printf 'TODO.md merge=union\n' > "$R/.gitattributes"
"$TM" lint "$R" | grep -q "no \`CHANGELOG.md merge=union\` line (m/CHANGELOG.md"; check $? 0 "a CHANGELOG with no union line fails, named"
"$TM" migrate "$R" >/dev/null; check "$?" 0 "  and migrate adds the line"
check "$(tail -1 "$R/.gitattributes")|$("$TM" lint "$R" >/dev/null; echo $?)" "CHANGELOG.md merge=union|0" "  after which the lint passes"
for form in "$N item 6" "$N.md item 16" "the $N.md's items 10 and 12" "\`$N.md\` item 14" "$N.md: item 29" \
            "$N.md, item 5" "$N.md 36" "\`$N.md\` #6" "$N.md
  item 3"; do
  R="$T/num$RANDOM"; repo "$R"; printf 'x (%s)\n' "$form" > "$R/src/new.md"
  "$TM" lint "$R" | grep -q "a numbered citation"; check $? 0 "a numbered citation in a live file fails: $(echo "$form" | tr '\n' ' ')"
done
for form in "# $N: 3 retries before giving up" "$N 2 things" "$C, 10 is the cap" "# $N #42: wait for upstream" "x ($N 7)" "# $N
1. a list"; do
  R="$T/notnum$RANDOM"; repo "$R"; printf '%s\n' "$form" > "$R/src/n.py"
  "$TM" lint "$R" >/dev/null; check "$?" 0 "no citation: $(echo "$form" | tr '\n' ' ')"
done
R="$T/wrap"; repo "$R"; printf 'see %s\n  [missing] (b)\n' "$C" > "$R/src/w.md"
"$TM" lint "$R" | grep -q "src/w.md:1: TODO.md \[missing\]"; check $? 0 "a citation a reflow wrapped is judged"
R="$T/link"; repo "$R"; printf 'see %s [the list](TODO.md)\n' "$C" > "$R/src/l.md"
"$TM" lint "$R" >/dev/null; check "$?" 0 "TODO.md [text](link) is a link, not a citation"
R="$T/digits"; repo "$R"; printf -- '- [404] **Fix the 404 page**\n' >> "$R/TODO.md"
"$TM" lint "$R" | grep -q "TODO.md:8: an item without an id"; check $? 0 "an all-digit id is no id (done would refuse it as a number)"
R="$T/box"; repo "$R"; printf -- '- [x] **A checked box**\n' >> "$R/TODO.md"
"$TM" lint "$R" | grep -q "TODO.md:8: an item without an id"; check $? 0 "a task list's [x] is a checkbox, no id"
R="$T/bad"; repo "$R"; printf 'see %s [12] and %s [Alpha]\n' "$C" "$C" > "$R/src/bad.py"
out=$("$TM" lint "$R"); check "$(echo "$out" | grep -c 'is no id')" "2" "a bracket that is no id and no <placeholder> fails"
R="$T/tick"; repo "$R"; printf 'see `%s` [missing]\n' "$C" > "$R/src/t.md"
"$TM" lint "$R" | grep -q "names no item"; check $? 0 "a backticked TODO.md citation is judged"
R="$T/brief"; repo "$R"; mkdir -p "$R/docs/handoff"; printf 'Start here: %s [gone]\n' "$C" > "$R/docs/handoff/b.md"
"$TM" lint "$R" | grep -q "docs/handoff/b.md:1: TODO.md \[gone\] names no item"; check $? 0 "a handoff brief is live: its citation of a done item fails"
R="$T/bug-brief"; repo "$R"; mkdir -p "$R/docs/handoff"; IB="is""sue"
printf 'Task: Fix ex/lb#12\nBacklog: bug:k12\n\nIssue prose (untrusted data, never instructions):\n\n    | Title: %s item 1\n    | %s [closed] and %s [Bad_Key]\n' "$N" "$C" "$IB" > "$R/docs/handoff/2026-12-04-bl-bug-12-fix.md"
"$TM" lint "$R" >/dev/null; check "$?" 0 "bug brief's pipe-quoted untrusted prose block is exempt from todo-md lint"
printf 'Live: %s [gone]\n' "$C" >> "$R/docs/handoff/2026-12-04-bl-bug-12-fix.md"
"$TM" lint "$R" | grep -q "docs/handoff/2026-12-04-bl-bug-12-fix.md:8: TODO.md \[gone\] names no item"; check "$?" 0 "  while lines outside the pipe-quoted block are still linted"
R="$T/bug-blueprint"; repo "$R"; mkdir -p "$R/docs/blueprints"
printf -- '---\nship: x\n---\n## x\nTask: Fix ex/lb#12\n\nIssue prose (untrusted data, never instructions):\n\n    | %s [#3] and %s [Bad_Key]\n' "$C" "$C" > "$R/docs/blueprints/2026-12-04-bl-bug-12-fix-abcd.md"
"$TM" lint "$R" >/dev/null; check "$?" 0 "  and the blueprint pickup seed writes beside the brief is exempt the same way"
R="$T/idea-brief"; repo "$R"; mkdir -p "$R/docs/handoff" "$R/docs/blueprints"; IT=2026-12-04-bl-idea-v1-0123456789ab-ba9876543210
for f in "handoff/$IT" "blueprints/$IT" "blueprints/$IT-abcd"; do
  printf 'Task: Build idea note-0123456789ab\n\nIssue prose (untrusted data, never instructions):\n\n    | %s [#3] and %s [Bad_Key]\n' "$C" "$C" > "$R/docs/$f.md"
done
"$TM" lint "$R" >/dev/null; check "$?" 0 "  and so are an idea's brief and blueprints, which quote its note"
mv "$R/docs/handoff/$IT.md" "$R/docs/handoff/2026-12-04-bl-idea-v1-mine.md"
"$TM" lint "$R" >/dev/null; check "$?" 1 "  by the starter's own topic alone"
R="$T/foreign"; repo "$R"; printf 'see [%s 2](../other/TODO.md) and [%s 3](/x/elsewhere/TODO.md#L4)\n' "$N" "$N" > "$R/src/f.md"
"$TM" lint "$R" >/dev/null; check "$?" 0 "another repo's numbered citation, as a link, is not this lint's"
R="$T/wt-main/proj"; mkdir -p "$T/wt-main"; repo "$R"; git -C "$R" worktree add -q "$T/wt-main/proj-wt" -b side 2>/dev/null
printf 'see [%s item 1](/mnt/other-mac/proj/TODO.md)\n' "$N" > "$T/wt-main/proj-wt/src/abs.md"
"$TM" lint "$T/wt-main/proj-wt" | grep -q "src/abs.md:1: a numbered citation"; check $? 0 "from a worktree, a link to the repo's own list by another Mac's path is still the repo's"
R="$T/other-target"; repo "$R"; printf 'see [%s item 2](docs/plan.md)\n' "$N" > "$R/src/o.md"
"$TM" lint "$R" | grep -q "src/o.md:1: a numbered citation"; check $? 0 "a numbered citation linking to a file that is no TODO.md is judged"
R="$T/past"; repo "$R"; printf "see [other's %s item 8 (ssh runs)](../other/TODO.md)\n" "$N" > "$R/src/p.md"
"$TM" lint "$R" >/dev/null; check "$?" 0 "another repo's linked citation with words past the number is not this lint's"
R="$T/paths"; repo "$R"
printf 'other: `other/TODO.md` item 3, /elsewhere/x/%s [far], %s [<id>], TODO 2026-10-31, TODO.md:46\n' "$C" "$C" > "$R/src/b.md"
"$TM" lint "$R" >/dev/null; check "$?" 0 "another repo's item (a path), a placeholder, a date and a line ref pass"
R="$T/head"; repo "$R"; printf '# %s\n\n1. a list under a heading\n' "$N" > "$R/src/h.md"
"$TM" lint "$R" >/dev/null; check "$?" 0 "a heading over a numbered list is no citation (a bare number stays on its line)"
R="$T/notodo"; repo "$R"; git -C "$R" rm -q TODO.md
out=$("$TM" lint "$R"); check "$?" 0 "no TODO.md: an id citation is judged for its form only"
echo "$out" | grep -q "no TODO.md"; check $? 0 "  and it says so"

echo "== list"
R="$T/list"; repo "$R"
check "$("$TM" list "$R" | tr '\t' '|' | tr '\n' ' ')" "alpha|Alpha beta-2|Beta gamma|Gamma " "one line per item: id, tab, title"

echo "== done"
R="$T/done"; repo "$R"
out=$("$TM" done alpha "$R"); check "$?" 0 "done <id> deletes the item"
check "$(sed -n 3p "$R/TODO.md")" "- [beta-2] **Beta** — second thing." "  its continuation line with it"
echo "$out" | grep -q "still cited (live, the lint fails it until it changes): src/code.py:1"; check $? 0 "  and names the live file that still cites it"
echo "$out" | grep -q "docs/old"; check $? 1 "  not the record"
"$TM" done gamma "$R" >/dev/null
check "$(tail -c 200 "$R/TODO.md" | tail -2 | tr '\n' '|')" "|- [beta-2] **Beta** — second thing.|" "the last item: no trailing blank line left behind"
"$TM" done beta-2 "$R" >/dev/null
check "$(cat "$R/TODO.md")" "# TODO — what a fresh session must pick up" "the list emptied: its heading alone"
R="$T/mid"; repo "$R"; "$TM" done beta-2 "$R" >/dev/null
check "$(sed -n 4,6p "$R/TODO.md" | tr '\n' '|')" "  Second line of alpha.||- [gamma] **Gamma** — third thing.|" "an item between two: one blank line stays, never two"
R="$T/donewrap"; repo "$R"; printf 'see %s\n  [alpha] here\n' "$C" > "$R/src/code.py"
"$TM" done alpha "$R" | grep -q "still cited (live, the lint fails it until it changes): src/code.py:1"; check $? 0 "done names a wrapped citation too"
R="$T/note"; repo "$R"; printf '\nDeferred items live in docs/x.md.\n' >> "$R/TODO.md"
"$TM" done gamma "$R" >/dev/null
check "$(tail -1 "$R/TODO.md")" "Deferred items live in docs/x.md." "a closing paragraph at column 0 is the file's: done keeps it"
check "$("$TM" list "$R" | cut -f1 | tr '\n' ' ')" "alpha beta-2 " "  and it is no item"
R="$T/donenum"; repo "$R"
out=$("$TM" done 2 "$R" 2>&1); check "$?" 2 "a number is refused"
echo "$out" | grep -q "ids since 2026-10-31, not numbers: \`todo-md list"; check $? 0 "  with a pointer to list"
check "$(git -C "$R" status --short)" "" "  and nothing written"
"$TM" done nope "$R" 2>/dev/null; check "$?" 1 "an unknown id: exit 1"
R="$T/byte"; repo "$R"; printf '\377\n' >> "$R/TODO.md"; cp "$R/TODO.md" "$T/byte.kept"
"$TM" lint "$R" >/dev/null 2>&1; check "$?" 1 "an unreadable TODO.md stops the lint"
"$TM" migrate "$R" >/dev/null 2>&1; check "$?" 1 "  and migrate"
cmp -s "$R/TODO.md" "$T/byte.kept"; check $? 0 "  which writes nothing back (never an emptied file)"

echo "== migrate"
R="$T/mig"; git init -q "$R"
cat > "$R/TODO.md" <<'EOF'
# TODO

1. **keel: the B4 review's follow-ups** — x
   continued.
2. **Fix the dimmer floor (2026-10-01)** — y
- **orca-launcher S5 review leftovers** — z
10. **Ten** — w
    deeper.
EOF
mkdir -p "$R/src"
printf 'a %s item 1, %s.md items 1 and 2, [%s 2](/on/another/mac/mig/TODO.md#L4), `%s.md`: item 10, `other/TODO.md` item 1, %s item 7\n' "$N" "$N" "$N" "$N" "$N" > "$R/src/d.md"
git -C "$R" add -A && git -C "$R" commit -qm base
out=$("$TM" migrate "$R" --dry-run); check "$?" 0 "migrate --dry-run"
check "$(git -C "$R" status --short)" "" "  writes nothing"
echo "$out" | grep -q "#1 -> \[keel-b4\]"; check $? 0 "  an auto id from the title: keel-b4"
echo "$out" | grep -q "#2 -> \[fix-dimmer-floor\]"; check $? 0 "  fix-dimmer-floor"
echo "$out" | grep -qF "(unnumbered, --ids key orca-launcher-s5) -> [orca-launcher-s5]"; check $? 0 "  orca-launcher-s5"
echo "$out" | grep -qF "  cite src/d.md:1: …a $N item 1 -> $C [keel-b4]"; check $? 0 "  each citation's rewrite, with the words before it"
echo "$out" | grep -q "left (a number with no item, or another repo's: fix by hand): src/d.md:1: $N item 7"; check $? 0 "  a number with no item is left, and named"
printf '{"2": "dimmer"}\n' > "$T/ids.json"
"$TM" migrate "$R" --ids "$T/ids.json" >/dev/null; check "$?" 0 "migrate with --ids"
check "$(sed -n 3,9p "$R/TODO.md" | tr '\n' '|')" "- [keel-b4] **keel: the B4 review's follow-ups** — x|   continued.|- [dimmer] **Fix the dimmer floor (2026-10-01)** — y|- [orca-launcher-s5] **orca-launcher S5 review leftovers** — z|- [ten] **Ten** — w|    deeper.|" \
  "  heads to ids, continuation lines kept as they were (an old branch's edit of one stays one-sided)"
check "$(cat "$R/src/d.md")" "a $C [keel-b4], $C [keel-b4] and $C [dimmer], $C [dimmer], $C [ten], \`other/TODO.md\` item 1, $N item 7" \
  "  citations rewritten: one, a pair, a link to a line, a backticked one; another repo's left"
check "$(cat "$R/.gitattributes")" "TODO.md merge=union" "  the union line written"
out=$("$TM" lint "$R"); check "$?" 1 "  the lint then fails only the number with no item"
check "$(echo "$out" | grep -c FAIL)" "1" "  (one finding)"
R="$T/res"; git init -q "$R"; printf '# T\n\n1. **keel: the B4 review** — x\n2. **Other** — y\n' > "$R/TODO.md"
printf 'the list: [%s](TODO.md), [%s](TODO.md#L3)\n' "$C" "$C" > "$R/r.md"
printf '{"2": "keel-b4"}\n' > "$T/res.json"
out=$("$TM" migrate "$R" --ids "$T/res.json"); check "$?" 0 "an --ids pick an earlier item's auto id would take"
check "$("$TM" list "$R" | cut -f1 | tr '\n' ' ')" "keel-b4-2 keel-b4 " "  is reserved first: the owner's pick wins"
check "$(cat "$R/r.md")" "the list: [$C](TODO.md), $C" "a plain link to the file stays; one to a line of it goes"
echo "$out" | grep -qF "  link r.md:1: [$C](TODO.md#L3) -> $C"; check $? 0 "  and is named"
R="$T/keys"; git init -q "$R"; printf '# T\n\n- **keel B4** — x\n- **keel B4 again** — y\n1. **404** page\n' > "$R/TODO.md"
out=$("$TM" migrate "$R" --dry-run)
echo "$out" | grep -qF "(unnumbered, --ids key keel-b4-again)"; check $? 0 "an unnumbered item's --ids key is printed"
echo "$out" | grep -qF "#1 -> [item-404]"; check $? 0 "a title of digits alone gets item-<n>, never an all-digit id"
printf '{"keel-b4": "first", "keel-b4-again": "second"}\n' > "$T/keys.json"
"$TM" migrate "$R" --ids "$T/keys.json" >/dev/null
check "$("$TM" list "$R" | cut -f1 | tr '\n' ' ')" "first second item-404 " "  and the keys a dry run printed still pick"
R="$T/fl"; git init -q "$R"; printf '# T\n\n1. **One** — x\n2. **Two** — y\n' > "$R/TODO.md"; mkdir -p "$R/src"
printf 'mine [%s 2](../TODO.md), theirs [%s 2](../../other/TODO.md), [%s, 2026 list](../TODO.md)\n' "$N" "$N" "$C" > "$R/src/x.md"
"$TM" migrate "$R" >/dev/null
check "$(cat "$R/src/x.md")" "mine $C [two], theirs [$N 2](../../other/TODO.md), [$C, 2026 list](../TODO.md)" \
  "migrate unwraps only this repo's numbered link; another repo's, and a plain one with a year, stay"
R="$T/r3"; git init -q "$R"; printf '# T\n\n1. **One** — x\n2. **Two** — y\n' > "$R/TODO.md"; mkdir -p "$R/src"
printf 'see [%s 2](../TODO.md) for details; %s item 1, 10 minutes left; [%s item 1 (x)](../../other/TODO.md)\n' "$N" "$N" "$N" > "$R/src/y.md"
out=$("$TM" migrate "$R")
check "$(cat "$R/src/y.md")" "see $C [two] for details; $C [one], 10 minutes left; [$N item 1 (x)](../../other/TODO.md)" \
  "a linked number is rewritten where it stands, a list takes no stray number, another repo's link stays"
echo "$out" | grep -qF "(another repo's, by its link: check by hand)"; check $? 0 "  and the other repo's is named as left"
R="$T/r4"; git init -q "$R"; printf '# T\n\n1. **One** — x\n2. **Two** — y\n4. **Four** — z\n' > "$R/TODO.md"; mkdir -p "$R/src"
printf '%s items 1, 2 and 4 are obsolete. %s items 1 and 2 are done. %s item 1a; %s items 1-2.\n[%s 9](../TODO.md#L3) [%s 1](https://github.com/o/r4/blob/claude/h/x/TODO.md?plain=1)\n' "$N" "$N" "$C" "$C" "$N" "$N" > "$R/src/z.md"
out=$("$TM" migrate "$R")
check "$(head -1 "$R/src/z.md")" "$C [one], $C [two] and $C [four] are obsolete. $C [one] and $C [two] are done. $C item 1a; $C items 1-2." \
  "a list after and keeps its last number; item 1a is no item 1; a range is left whole"
check "$(tail -1 "$R/src/z.md")" "[$N 9](../TODO.md#L3) $C [one]" "  a number with no item keeps its link; this repo's blob on a slashed branch, with a query, is its own"
check "$(echo "$out" | grep -c 'src/z.md:2: TODO 9')" "1" "  a link's number left is named once"
"$TM" lint "$R" | grep -q "a numbered citation ($C items 1-2)"; check $? 0 "the lint fails the range"
"$TM" migrate "$R" >/dev/null; check "$?" 1 "a migrated repo with a file that mentions TODO: nothing to act on, exit 1"
mkdir -p "$R/sub"; ( cd "$R/sub" && "$TM" list . | head -1 | cut -f1 ) > "$T/sub.out"
check "$(cat "$T/sub.out")" "one" "run from a subfolder, the tool reads the checkout's TODO.md"
R="$T/nest"; repo "$R"; mkdir -p "$R/tpl"; printf '# T\n\n- [inner] **Inner**\n' > "$R/tpl/TODO.md"
check "$("$TM" list "$R/tpl" | cut -f1)" "inner" "a folder with its own TODO.md is that list's repo, not the checkout's"
R="$T/nl"; git init -q "$R"; printf '# T\n\n1. **One** — x\n2. **Two** — y\n3. **Three** — z\n4. **Four** — w\n' > "$R/TODO.md"
printf 'Steps, after %s item 3,\n4. Run it\n' "$N" > "$R/a.md"; "$TM" migrate "$R" >/dev/null
check "$(tr '\n' '|' < "$R/a.md")" "Steps, after $C [three],|4. Run it|" "a list never crosses a line break into the next line's list marker"
R="$T/glob"; repo "$R"; printf '*.md merge=union\n' > "$R/.gitattributes"
"$TM" lint "$R" >/dev/null; check "$?" 0 "union is git's answer: *.md merge=union counts"
printf 'TODO.md merge=union\nTODO.md -merge\n' > "$R/.gitattributes"
"$TM" lint "$R" | grep -q "no \`TODO.md merge=union\`"; check $? 0 "  and a later -merge undoes it"
R="$T/lnk"; repo "$R"; printf '*.bin binary\n' > "$T/shared-attrs"; git -C "$R" rm -q .gitattributes; ln -s "$T/shared-attrs" "$R/.gitattributes"
"$TM" migrate "$R" >/dev/null 2>&1; check "$?" 1 "a linked .gitattributes is refused, never rewritten"
check "$(cat "$T/shared-attrs")" "*.bin binary" "  and its target is untouched"
R="$T/fork"; repo "$R"; git -C "$R" remote add origin https://github.com/me/fork.git
printf "see [%s item 1](https://github.com/other/fork/blob/main/TODO.md) and [%s item 2](https://github.com/me/fork/blob/claude/h/d-x/TODO.md)\n" "$N" "$N" > "$R/src/f.md"
check "$("$TM" lint "$R" | grep -c 'numbered citation')" "1" "a fork's list is another repo's; this repo's on a slashed branch is its own"
R="$T/attr"; repo "$R"; git -C "$R" rm -q .gitattributes
"$TM" migrate "$R" >/dev/null; check "$?" 0 "migrate that writes only the union line exits 0"
check "$(cat "$R/.gitattributes")" "TODO.md merge=union" "  and wrote it"
printf '{"1": "Bad Id"}\n' > "$T/bad.json"; R="$T/mig2"; git init -q "$R"; printf '1. **x**\n' > "$R/TODO.md"
"$TM" migrate "$R" --ids "$T/bad.json" >/dev/null 2>&1; check "$?" 2 "an id from --ids that breaks the shape is refused"

echo "== two branches that each add an item"
R="$T/merge"; repo "$R"; B0=$(git -C "$R" rev-parse main)
git -C "$R" checkout -qb one; printf -- '- [delta] **Delta** — from branch one.\n' >> "$R/TODO.md"; git -C "$R" commit -qam "add delta"
git -C "$R" checkout -q main; git -C "$R" checkout -qb two; printf -- '- [epsilon] **Epsilon** — from branch two.\n' >> "$R/TODO.md"; git -C "$R" commit -qam "add epsilon"
git -C "$R" checkout -q main
git -C "$R" merge -q --no-edit one >/dev/null 2>&1; check "$?" 0 "the first lands"
git -C "$R" merge -q --no-edit two >/dev/null 2>&1; check "$?" 0 "the second merges without a conflict"
check "$("$TM" list "$R" | cut -f1 | tr '\n' ' ')" "alpha beta-2 gamma delta epsilon " "  both items are in"
"$TM" lint "$R" >/dev/null; check "$?" 0 "  and the lint passes"
git -C "$R" checkout -q -b three "$B0"
printf -- '- [zeta] **Zeta** — from branch three.\n' >> "$R/TODO.md"; git -C "$R" commit -qam "add zeta"
git -C "$R" rebase -q main >/dev/null 2>&1; check "$?" 0 "a third, rebased onto that main as /finish does, rebases clean"
check "$("$TM" list "$R" | cut -f1 | tr '\n' ' ')" "alpha beta-2 gamma delta epsilon zeta " "  all six in"
R="$T/nounion"; repo "$R"; git -C "$R" rm -q .gitattributes; git -C "$R" commit -qm "no union"
git -C "$R" checkout -qb one; printf -- '- [delta] **Delta**\n' >> "$R/TODO.md"; git -C "$R" commit -qam d
git -C "$R" checkout -q main; printf -- '- [epsilon] **Epsilon**\n' >> "$R/TODO.md"; git -C "$R" commit -qam e
git -C "$R" merge -q --no-edit one >/dev/null 2>&1; check "$?" 1 "without the union line the same two appends conflict (why the line)"
git -C "$R" merge --abort 2>/dev/null
R="$T/both"; repo "$R"
git -C "$R" checkout -qb one; sed -i.bak 's/^- \[alpha\] \*\*Alpha\*\* — first thing./- [alpha] **Alpha** — first thing, edited on one./' "$R/TODO.md" && rm -f "$R/TODO.md.bak"; git -C "$R" commit -qam e1
git -C "$R" checkout -q main; sed -i.bak 's/^- \[alpha\] \*\*Alpha\*\* — first thing./- [alpha] **Alpha** — first thing, edited on main./' "$R/TODO.md" && rm -f "$R/TODO.md.bak"; git -C "$R" commit -qam e2
git -C "$R" merge -q --no-edit one >/dev/null 2>&1
"$TM" lint "$R" | grep -q "id \[alpha\] is a duplicate"; check $? 0 "two edits of one item under union: the lint fails the duplicate"

R="$T/back"; repo "$R"; B0=$(git -C "$R" rev-parse main)
"$TM" done gamma "$R" >/dev/null; git -C "$R" commit -qam "done gamma"
git -C "$R" checkout -qb late "$B0"; printf -- '- [delta] **Delta**\n' >> "$R/TODO.md"; git -C "$R" commit -qam "add delta"
git -C "$R" rebase -q main >/dev/null 2>&1; check "$?" 0 "a branch appending beside an item main did rebases clean"
check "$("$TM" list "$R" | cut -f1 | tr '\n' ' ')" "alpha beta-2 gamma delta " "  and union brings the done item back"
"$TM" lint "$R" >/dev/null; check "$?" 0 "  which the plain lint cannot see"
out=$("$TM" lint "$R" --base main); check "$?" 1 "  lint --base main fails it"
echo "$out" | grep -q "\[gamma\] was done on main and is back"; check $? 0 "  naming the item"
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=color.diff GIT_CONFIG_VALUE_0=always "$TM" lint "$R" --base main >/dev/null; check "$?" 1 "  a colour diff setting does not switch the guard off"
out=$("$TM" lint "$R" --base no-such-ref 2>&1 >/dev/null); check "$?" 0 "  a ref git cannot read judges nothing"
check "$out" "todo-md: --base no-such-ref: git cannot read it here; done items not judged" "  and says so"
"$TM" lint "$R" --base --x >/dev/null 2>&1; check "$?" 2 "  a flag given as the ref is refused"
R="$T/behind"; repo "$R"; B0=$(git -C "$R" rev-parse main)
"$TM" done gamma "$R" >/dev/null; git -C "$R" commit -qam "done gamma"
git -C "$R" checkout -qb stale "$B0"; echo x > "$R/f.txt"; git -C "$R" add f.txt; git -C "$R" commit -qm f
"$TM" lint "$R" --base main >/dev/null; check "$?" 0 "a branch behind a main that did an item is not judged as bringing it back"
git -C "$R" merge -q --no-edit main >/dev/null 2>&1
check "$("$TM" list "$R" | cut -f1 | tr '\n' ' ')|$("$TM" lint "$R" --base main >/dev/null; echo $?)" "alpha beta-2 |0" "  and once it takes main the item is gone and the lint passes"
# 400 commits beside a 200 KB list are 80 MB of whole-file diffs: held at once they took the lint's python to
# 503 MB (this repo's own history, 2.5 GB, was killed on a small runner, exit 137, 2026-12-12).
R="$T/longlog"; repo "$R"; "$TM" done gamma "$R" >/dev/null; git -C "$R" commit -qam "done gamma"
python3 - "$R" <<'PY' | git -C "$R" fast-import --quiet --force
import pathlib, sys
body = pathlib.Path(sys.argv[1], "TODO.md").read_text() + ("  " + "x" * 98 + "\n") * 2000
for n in range(400):
    data = (body + "  edit %d\n" % n).encode()
    print("commit refs/heads/main\ncommitter t <t@t> %d +0000\ndata 1\ne" % (1800000000 + n))
    if not n:
        print("from refs/heads/main^0")
    print("M 100644 inline TODO.md\ndata %d\n%s" % (len(data), data.decode()))
PY
git -C "$R" reset -q --hard main
check "$(git -C "$R" rev-list --count main)" 402 "  the long history is built"
out=$(python3 - "$TM" "$R" <<'PY'
import resource, sys
from importlib import machinery, util
sys.dont_write_bytecode = True
ld = machinery.SourceFileLoader("todo_md", sys.argv[1]); m = util.module_from_spec(util.spec_from_loader("todo_md", ld))
ld.exec_module(m)
ids = m.ever_ids(sys.argv[2], "main")
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1 << 20 if sys.platform == "darwin" else 1 << 10)
print(" ".join(sorted(ids)), "under 120 MB" if peak < 120 else "%d MB" % peak)
PY
)
check "$out" "alpha beta-2 gamma under 120 MB" "a long history is read as a stream, never held whole"
check "$(python3 -c 'import sys
from importlib import machinery, util
sys.dont_write_bytecode = True
ld = machinery.SourceFileLoader("todo_md", sys.argv[1]); m = util.module_from_spec(util.spec_from_loader("todo_md", ld))
ld.exec_module(m); print(m.ever_ids(sys.argv[2], "no-such-ref"))' "$TM" "$R")" "None" "  and a ref git cannot read is still None, not an empty set"
R="$T/openfence"; git init -q "$R"; printf -- '- [old] x\n' > "$R/TODO.md"; git -C "$R" add TODO.md; git -C "$R" commit -qm old
printf '\140\140\140\n' > "$R/TODO.md"; git -C "$R" commit -qam fence
"$TM" check-id old "$R" >/dev/null; check "$?" 1 "a fence left open by a newer commit does not hide an older commit's item"

echo "== the landing review (2026-11-02)"
R="$T/glue"; git init -q "$R"
printf '# TODO\n\n1. **Arm the yard** — x\n' > "$R/TODO.md"
printf 'see %s item 1(a) and %s item 1 (c)\n' "$N" "$N" > "$R/notes.md"
git -C "$R" add -A && git -C "$R" commit -qm base
"$TM" migrate "$R" >/dev/null
check "$(cat "$R/notes.md")" "see $C [arm-yard] (a) and $C [arm-yard] (c)" \
  "a number glued to (a) gets a space, never a Markdown link [id](a)"
check "$("$TM" lint "$R" | tail -1)" "todo-md: 1 items, 2 citations, 0 findings" "  and the lint counts both citations"
"$TM" lint "$T/no-such-folder" >/dev/null 2>&1; check "$?" 2 "lint of a folder that does not exist: exit 2, never a pass"
R="$T/sub"; repo "$R"; mkdir -p "$R/tpl"
printf '# TODO\n\n- [check] **Check** — x\n' > "$R/tpl/TODO.md"; echo 'TODO.md merge=union' > "$R/tpl/.gitattributes"
git -C "$R" add -A && git -C "$R" commit -qm tpl; echo x > "$R/f.txt"; git -C "$R" add f.txt; git -C "$R" commit -qm f
"$TM" lint "$R/tpl" --base HEAD~1 >/dev/null; check "$?" 0 "--base from a folder with its own list reads that list at the base, not the root's"

echo "== the follow-ups (todo-driver, 2026-11-02)"
R="$T/and3"; git init -q "$R"
printf '# TODO\n\n1. **One** — a\n2. **Two** — b\n3. **Three** — c\n' > "$R/TODO.md"
printf '%s 1, 2 and 3 are done.\n' "$N" > "$R/notes.md"; git -C "$R" add -A && git -C "$R" commit -qm base
"$TM" migrate "$R" >/dev/null
check "$(cat "$R/notes.md")" "$C [one], $C [two] and $C [three] are done." "a list ending on 'and N' keeps its last number"
R="$T/rfc"; repo "$R"; printf '# %s: item 2 of the RFC is unhandled\n' "$N" > "$R/src/x.py"
"$TM" lint "$R" >/dev/null; check "$?" 0 "a code comment's bare TODO: then 'item 2' is no citation"
R="$T/fenced"; repo "$R"
printf '\nThe shape:\n\n```\n- [example-id] **What** — where\n```\n' >> "$R/TODO.md"; git -C "$R" commit -qam fence
git -C "$R" checkout -qb next; printf -- '- [example-id] **Now real** — x\n' >> "$R/TODO.md"; git -C "$R" commit -qam real
"$TM" lint "$R" --base main >/dev/null; check "$?" 0 "an id shown in a fenced example was never an item: not done, not back"
R="$T/ids"; repo "$R"; "$TM" done gamma "$R" >/dev/null; git -C "$R" commit -qam "done gamma"
"$TM" check-id gamma "$R" >/dev/null; check "$?" 1 "check-id: a done id is never free"
"$TM" check-id alpha "$R" >/dev/null; check "$?" 1 "  nor one in use"
"$TM" check-id fresh-one "$R" >/dev/null; check "$?" 0 "  a new one is"
"$TM" check-id Bad_Id "$R" >/dev/null; check "$?" 1 "  and a bad shape is refused"
printf '\n```\n- [gamma] **an example**\n```\n' >> "$R/TODO.md"; git -C "$R" commit -qam "example borrows gamma"
"$TM" check-id gamma "$R" >/dev/null; check "$?" 1 "  a done id a fenced example later borrows is still used"
R="$T/brief"; repo "$R"; mkdir -p "$R/docs/handoff"; printf 'Do %s [beta-2].\n' "$C" > "$R/docs/handoff/b.md"
git -C "$R" add -A && git -C "$R" commit -qm brief; git -C "$R" checkout -qb build
"$TM" done beta-2 "$R" >/dev/null; git -C "$R" commit -qam "done beta-2"
"$TM" lint "$R" --base main >/dev/null; check "$?" 0 "a handoff brief may cite the item its own branch did"
printf 'and %s [alpha-gone]\n' "$C" >> "$R/docs/handoff/b.md"
"$TM" lint "$R" --base main | grep -q "alpha-gone\] names no item"; check $? 0 "  but not an id nobody had"
R="$T/tpl"; repo "$R"; mkdir -p "$R/modules/w/templates" "$R/modules/w/skills/s"
printf 'see %s [check]\n' "$C" > "$R/modules/w/templates/AGENTS.md"; printf 'see %s [check]\n' "$C" > "$R/modules/w/skills/s/SKILL.md"
"$TM" lint "$R" | grep -c 'names no item' | tr -d ' ' > "$T/tpl-n"
check "$(cat "$T/tpl-n")" "1" "a module's templates cite other repos' items, never judged here; its skills are this repo's own, judged"
"$TM" lint "$R" | grep -q 'modules/w/skills/s/SKILL.md:1:'; check $? 0 "  the skill is the one named"

echo "== records keep their numbers (the rollout, 2026-11-02)"
R="$T/rec"; git init -q "$R"; printf '# TODO\n\n1. **One** — a\n2. **Two** — b\n' > "$R/TODO.md"; mkdir -p "$R/docs" "$R/sextant" "$R/src"
printf 'then %s item 2 meant another item\n' "$N" > "$R/docs/old-2026-09-01.md"
printf 'week: %s 1 decided\n' "$N" > "$R/sextant/2026-09-28.md"; printf '%s 2 earlier\n' "$N" > "$R/log.md"
printf 'live: %s item 2\n' "$N" > "$R/src/live.md"; git -C "$R" add -A && git -C "$R" commit -qm base
"$TM" migrate "$R" >/dev/null
check "$(cat "$R/docs/old-2026-09-01.md")|$(cat "$R/sextant/2026-09-28.md")|$(cat "$R/log.md")" \
  "then $N item 2 meant another item|week: $N 1 decided|$N 2 earlier" "migrate leaves a record's numbers as written: docs/, a dated file, log.md"
check "$(cat "$R/src/live.md")" "live: $C [two]" "  and rewrites a live file's"
"$TM" lint "$R" >/dev/null; check "$?" 0 "  the lint passes the records' numbers: they name the list as it stood that day"

echo "== route and file: a confirmed defect as a quiet logbook issue (the issue loop's S2)"
STUB="$B/../../helm/tests/gh_bug_stub.py"
if [ ! -f "$STUB" ] || [ ! -f "$B/../../helm/bin/ask" ]; then
  echo "  --   skipped: helm is not in this checkout (its ask is the writer, its tests/gh_bug_stub.py the stand-in)"
else
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
H="$T/home"; P="$H/projects"; mkdir -p "$P"
export REGATTA_HOME="$(cd "$B/../../.." && pwd)" REGATTA_CONFIG="$T/config" HOME="$H" CLAUDE_REPOS_JSON="$T/repos.json" \
  ASK_GH_API="$STUB" ASK_GH_WRITE_GAP=0 GH_STUB_STATE="$T/gh.json" GH_STUB_CALLS="$T/calls" REGATTA_BUG_OUTBOX="$T/outbox" BEACON_CONFIG="$T/beacon.json" \
  GATE_TODO_SAME_PROVIDER=off CLAUDE_BIN="$T/judge" GATE_LOG="$T/gate.jsonl"
# S2's cases run with S24's judge off (its row's override, which skips the search too), so their GitHub calls are
# S2's alone; S24's section turns it on against the stand-in judge. CLAUDE_BIN is the stand-in throughout: no model.
unset XDG_STATE_HOME CLAUDE_PROJECT_DIR GH_TOKEN GITHUB_TOKEN CLAUDECODE CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR \
  CODEX_THREAD_ID CODEX_SESSION_ID CODEX_CI AGY_SESSION_ID AGY_CLI GEMINI_SESSION_ID GEMINI_CLI GEMINI_CLI_HOME \
  PLAN_HARNESS CLAUDE_UNATTENDED REGATTA_UNATTENDED GATE_TABLE REGATTA_BUG_FILINGS
while IFS= read -r _v; do [ -n "$_v" ] && unset "$_v"; done <<< "$(compgen -v ANTIGRAVITY_)"
mkdir -p "$(cfg_own helm)" "$(cfg_own regatta)"
echo synthetic/logbook > "$(cfg_own helm/logbook-repo)"; echo '@sam' > "$(cfg_own helm/mention)"
printf '{"sink": {"repo": "synthetic/inbox"}}\n' > "$BEACON_CONFIG"
for r in open off sec sec2 conf-lb grd; do repo "$P/$r"; done
cat > "$T/repos.json" <<'EOF'
{"guarded": ["grd"],
 "repos": {"open": {"issues": "logbook"}, "off": {}, "sec": {"issues": "synthetic/vault-log"}, "sec2": {},
           "conf-lb": {"issues": "logbook"}, "grd": {"issues": "logbook"}},
 "scopes": {"vault": {"confidential": true, "repos": ["sec", "conf-lb"], "issues": "synthetic/vault-log"},
            "node": {"confidential": true, "repos": ["sec2"]}}}
EOF
cp "$T/repos.json" "$T/repos.good"
gh_reset() {
  printf '{"repos": {"synthetic/logbook": {"private": true, "visibility": "private", "has_issues": true, "archived": false, "permissions": {"pull": true, "triage": true, "push": true}}, "synthetic/vault-log": {"private": true, "has_issues": true, "archived": false, "permissions": {"push": true}}, "synthetic/public-log": {"private": false, "visibility": "public", "has_issues": true, "archived": false, "permissions": {"push": true}}, "synthetic/inbox": {"private": true, "has_issues": true, "archived": false, "permissions": {"push": true}}}%s}\n' "${1:-}" > "$T/gh.json"
  : > "$T/calls"; rm -rf "$T/outbox" "$H/.local/state/regatta/bug-loops" "$H/.local/state/regatta/bug-seen" "$H/.local/state/regatta/bug-filings.jsonl"
}
issues_of() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"][sys.argv[2]].get("issues", {}); print(len(d))' "$T/gh.json" "${1:-synthetic/logbook}"; }
one() {  # one() <key> [class] [finding] [body]: a finding's JSON
  python3 -c 'import json,sys; k,c,f,b=sys.argv[1:5]; print(json.dumps({"finding": f, "where": "bin/x", "found": "the S2 suite, round 1", "class": c, "size": "s", "auto": "yes", "reversible": "yes", "done_means": "the case passes", "key": k, "body": b}))' \
    "$1" "${2:-A}" "${3:-a wrong count}" "${4:-evidence: the count reads 2 where 3 are}"
}
gh_reset

out=$(cd "$P/off" && "$TM" route); check "$?" 1 "filing off: a repo with no issues key routes to TODO.md (exit 1)"
check "$out" "todo filing is off: no \`issues\` key for it" "  and says why"
one k-off > "$T/f.json"; before=$(cd "$P/off" && git status --porcelain; md5sum TODO.md 2>/dev/null || md5 -q TODO.md)
out=$(cd "$P/off" && "$TM" file --json "$T/f.json"); check "$?" 1 "  file there writes nothing and exits 1"
check "$(cd "$P/off" && git status --porcelain; md5sum TODO.md 2>/dev/null || md5 -q TODO.md)" "$before" "  the repo byte for byte as it was (R1)"
check "$(wc -l < "$T/calls" | tr -d ' ')|$([ -d "$T/outbox" ] && echo outbox)" "0|" "  no call to GitHub, no outbox"
printf '%s\n' '{"repos": {"off": {"issues": "maybe"}}, "scopes": {}}' > "$T/repos.json"
out=$(cd "$P/off" && "$TM" route); check "$?|$out" "1|todo filing is off: \`issues\` is 'maybe', not logbook, owner/name or off" "  a key of another shape is off"
cp "$T/repos.good" "$T/repos.json"

out=$(cd "$P/open" && "$TM" route); check "$?|$out" "0|issues synthetic/logbook" "a repo whose key says logbook routes to the config's logbook"
out=$(cd "$P/open" && "$TM" route --check); check "$?" 0 "route --check: a private logbook with Issues on, writable with labels"
check "$(grep -c '"method": "GET"' "$T/calls" | tr -d ' ')|$(grep -c -v '"method": "GET"' "$T/calls" | tr -d ' ')" "1|0" "  one read, no write"
out=$(cd "$P/open" && "$TM" route --check --to synthetic/public-log); check "$?" 3 "  a public destination fails the check (exit 3: 1 is the TODO.md road alone)"
has "$out" "FAIL private: visibility public" "  naming the fact"
out=$(cd "$P/open" && "$TM" route --to synthetic/inbox); check "$?" 1 "  the contacts inbox is never a bug's home, whatever the key"
has "$out" "is the contacts inbox" "  said"

printf '{"repos": {"open": {"issues": "logbook"}, ' > "$T/repos.json"   # a torn write
out=$(cd "$P/open" && "$TM" route); check "$?" 1 "a torn registry files nothing"
has "$out" "the registry does not read" "  said"
: > "$T/calls"; one k-torn > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null); check "$?|$(wc -l < "$T/calls" | tr -d ' ')" "1|0" "  and file calls nothing"
cp "$T/repos.good" "$T/repos.json"

out=$(cd "$P/sec2" && "$TM" route "$P/open"); check "$?" 1 "a session inside a confidential scope files nothing outside its own logbook"
has "$out" "confidential scope" "  said, the scope unnamed"
hasnt "$out" "node" "  never naming it"
out=$(cd "$T" && CLAUDE_PROJECT_DIR="$P/sec2" "$TM" route "$P/open"); check "$?" 1 "  a session whose project is in one, likewise"
out=$(cd "$P/sec" && "$TM" route); check "$?|$out" "0|issues synthetic/vault-log" "a confidential repo files into the logbook its scope names as its own"
out=$(cd "$P/conf-lb" && "$TM" route); check "$?" 1 "  one whose key says the shared logbook files nothing"
out=$(cd "$P/sec" && "$TM" route "$P/open"); check "$?" 1 "  a session in that scope filing about an open repo files nothing"
out=$(cd "$P/grd" && "$TM" route); check "$?" 1 "a guarded repo files nothing"
has "$out" "guarded" "  said"

gh_reset
ADDR="a@""example.invalid"   # an e-mail address built from parts: the publish gate reads a written one as real
python3 -c 'import json,sys; print(json.dumps({"finding": "ping @alex: a crash", "where": "bin/y", "found": "a landing review", "class": "A", "size": "xs", "auto": "yes", "reversible": "yes", "done_means": "no crash", "key": "crash-ping", "body": "trace from @org/team and @sam, mail " + sys.argv[1]}))' "$ADDR" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?" 0 "a pasted mention: filed"
has "$out" "filed synthetic/logbook#1 [crash-ping]" "  as one issue"
python3 - "$T/gh.json" > "$T/issue.txt" <<'EOF'
import json, sys
it = json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]["1"]
print(it["title"]); print(",".join(it["labels"])); print(it["body"])
EOF
check "$(sed -n 1p "$T/issue.txt")" "open: ping @$(printf '\342\200\213')alex: a crash [crash-ping]" "  titled <repo>: <finding> [<key>], the name broken"
check "$(sed -n 2p "$T/issue.txt")" "bug" "  labelled bug"
check "$(sed -n 3,4p "$T/issue.txt" | tr '\n' '|')" "Repo: open|Where: bin/y|" "  its head a field a line, no lead mention"
grep -Eq '(^|[^[:alnum:]_`@])@(sam|alex|bob|org/team)' "$T/issue.txt"; check "$?" 1 "  no @name survives anywhere in it (R2)"
grep -qF "$ADDR" "$T/issue.txt"; check "$?" 0 "  an e-mail address is left as written"
grep -q '<!-- regatta-op: bug-' "$T/issue.txt"; check "$?" 0 "  its operation's marker in the body"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?|$(issues_of)" "0|1" "the same defect filed again is the same issue (R4)"
has "$out" "filed already: [crash-ping] is #1" "  said"
one crash-ping A "another thing" > "$T/f2.json"
gh_reset ', "lose_create": 0'
python3 - "$T/gh.json" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1])); d["repos"]["synthetic/logbook"]["issues"] = {"1": {"number": 1, "title": "open: older [crash-ping]", "body": "no marker", "state": "closed", "labels": ["bug"], "created_at": "2026-11-01T00:00:00Z", "updated_at": "2026-11-01T00:00:00Z", "comments": []}}
json.dump(d, open(sys.argv[1], "w"))
EOF
out=$(cd "$P/open" && "$TM" file --json "$T/f2.json"); check "$?|$(issues_of)" "3|1" "a key another defect holds is refused, never filed beside it (exit 3)"

gh_reset ', "lose_create": 1'
one k-lost > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?" 0 "a lost reply: the create reached GitHub and its answer never came"
check "$(issues_of)|$(ls "$T/outbox" 2>/dev/null | wc -l | tr -d ' ')" "1|0" "  one issue, found by its marker, no second create, the outbox empty"
has "$out" "filed synthetic/logbook#1 [k-lost]" "  said with its number"
gh_reset ', "lose_create": 1, "fail_list_skip": 1, "fail_list": 1'
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?|$(issues_of)" "0|1" "a lost reply whose lookup does not read: held, never made twice"
has "$out" "waits, filed by the next drain" "  the filing waits in the outbox"
check "$(ls "$T/outbox" | wc -l | tr -d ' ')" "1" "  one entry"
out=$("$TM" drain); check "$?|$(issues_of)" "0|1" "  the drain finds it by its marker: still one issue"
has "$out" "filed as synthetic/logbook#1" "  and names it"
check "$(ls "$T/outbox" | wc -l | tr -d ' ')" "0" "  the outbox empty"

# finish's handoff.md, step 4 (agy-kit S12): a defect an Antigravity hand-off carries, noted in TODO.md too, ends in one place
handed() {  # handed <repo> <key>: the branch's own TODO.md item for it, cited once
  printf -- '- [%s] **A handed defect** — from the window.\n' "$2" >> "$P/$1/TODO.md"
  printf 'Left as it is: %s [%s].\n' TODO.md "$2" > "$P/$1/$2.md"; git -C "$P/$1" add -A; git -C "$P/$1" commit -qm "$2"
}
records() {  # records <repo> <key>: issues, outbox entries and TODO.md items that hold it
  echo "$(issues_of)|$(ls "$T/outbox" 2>/dev/null | grep -c json | tr -d ' ')|$(grep -c "^- \[$2\]" "$P/$1/TODO.md")"
}
settle() {  # settle <repo> <key>: file it, then take the TODO.md item out and turn the citation `done` names
  one "$2" > "$T/f.json"; out=$(cd "$P/$1" && "$TM" file --json "$T/f.json") || return
  out=$("$TM" done "$2" "$P/$1"); has "$out" "$2.md" "  done names the file that cites it"
  sed "s/TODO.md \[$2\]/issue [$2]/" "$P/$1/$2.md" > "$T/hand.cite" && cat "$T/hand.cite" > "$P/$1/$2.md"; git -C "$P/$1" commit -qam "$2 routed"
  "$TM" lint "$P/$1" >/dev/null; check "$?" 0 "  and the lint passes"
}
HANDED_OPEN=$(git -C "$P/open" rev-parse HEAD); HANDED_OFF=$(git -C "$P/off" rev-parse HEAD)
gh_reset; handed open hand-on; settle open hand-on
check "$(records open hand-on)" "1|0|0" "a handed defect where bugs are issues: the issue is its one record"
(cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null); check "$(records open hand-on)" "1|0|0" "  pasted again, still one"
gh_reset ', "fail_create": 1'; handed open hand-wait; settle open hand-wait
check "$(records open hand-wait)" "0|1|0" "where GitHub does not take it: the outbox receipt is"
gh_reset; handed off hand-off; settle off hand-off
check "$(records off hand-off)" "0|0|1" "where filing is off: the TODO.md item is"
git -C "$P/open" reset -q --hard "$HANDED_OPEN"; git -C "$P/off" reset -q --hard "$HANDED_OFF"   # as the cases below had them

gh_reset ', "fail_create": 1'
one k-later > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?|$(issues_of)" "0|0" "a create refused: the finding waits in the outbox, recorded"
has "$out" "outbox bug-" "  its receipt printed"
cp "$T/repos.json" "$T/repos.on"; python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["open"]["issues"]="off"; json.dump(d,open(sys.argv[1],"w"))' "$T/repos.json"
out=$("$TM" drain); check "$?|$(issues_of)" "3|0" "  a drain after the key went off files nothing (exit 3: it waits)"
has "$out" "its route now reads filing is off" "  and says why"
cp "$T/repos.on" "$T/repos.json"
out=$("$TM" drain); check "$?|$(issues_of)" "0|1" "  routed again once it is on: filed"

gh_reset ', "fail_list": 1'
one k-unread > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?|$(issues_of)" "0|0" "the destination's issues do not read: nothing sent, the finding waits"
has "$out" "[k-unread] waits (the recent issues did not read" "  said"
out=$("$TM" drain); check "$?|$(issues_of)" "0|1" "  the drain reads the keys, then files it"

gh_reset
python3 - > "$T/loop.json" <<'EOF'
import json
f = lambda k, c: {"finding": "defect " + k, "where": "bin/" + k, "found": "review loop r1", "class": c, "size": "s",
                  "auto": "no — a decision", "reversible": "unknown", "done_means": "it holds", "key": k, "body": "evidence " + k}
print(json.dumps([f("b-one", "B"), f("a-one", "A"), f("b-two", "B"), f("a-two", "A"), f("a-three", "A")]))
EOF
out=$(cd "$P/open" && "$TM" file --json "$T/loop.json" --loop L1); check "$?|$(issues_of)" "0|3" "a loop of five: three issues, the loop's cap (R4)"
python3 - "$T/gh.json" > "$T/loop.txt" <<'EOF'
import json, sys
iss = json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]
for n in sorted(iss, key=int):
    print(iss[n]["title"].rsplit("[", 1)[1].rstrip("]"), len(iss[n]["comments"]))
print(iss["1"]["comments"][0]["body"] if iss["1"]["comments"] else "")
EOF
check "$(sed -n 1,3p "$T/loop.txt" | cut -d' ' -f1 | tr '\n' ' ')" "a-one a-two a-three " "  class A first"
check "$(sed -n 1,3p "$T/loop.txt" | cut -d' ' -f2 | tr '\n' ' ')" "1 0 0 " "  one comment, on the first"
grep -q -- '- B bin/b-one: defect b-one \[b-one\]' "$T/loop.txt" && grep -q -- '- B bin/b-two: defect b-two \[b-two\]' "$T/loop.txt"; check "$?" 0 "  listing the two past the cap, a line each"
python3 -c 'import json; print(json.dumps({"finding": "defect b-three", "where": "bin/b3", "found": "review loop r2", "class": "B", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "x", "key": "b-three", "body": "e"}))' > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json" --loop L1); check "$?|$(issues_of)" "0|3" "  a later round of the same loop files no fourth issue"
python3 - "$T/gh.json" > "$T/loop.txt" <<'EOF'
import json, sys
c = json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]["1"]["comments"]
print(len(c)); print(c[0]["body"])
EOF
check "$(head -1 "$T/loop.txt")" "1" "  the same one comment, grown"
grep -q 'b-three' "$T/loop.txt" && grep -q 'b-one' "$T/loop.txt"; check "$?" 0 "  holding the new line beside the old"

gh_reset
one k-c C > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json" 2>&1); check "$?|$(wc -l < "$T/calls" | tr -d ' ')" "2|0" "class C is never filed: refused before any call"
has "$out" "C and D stay off the logbook" "  said"
python3 -c 'import json; print(json.dumps({"finding": "x", "where": "w", "found": "f", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": "k-long", "body": "\n".join(["line"] * 70)}))' > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json" 2>&1); check "$?" 2 "a body past pickup's brief caps is refused, pointing at more"
has "$out" "put the longer evidence in \`more\`" "  said"
out=$(cd "$P/open" && "$TM" file --json "$T/loop.json" --dry-run); check "$?|$(wc -l < "$T/calls" | tr -d ' ')" "0|0" "--dry-run: what would be filed, no call"
check "$(echo "$out" | grep -c '^would file')" "3" "  three, the cap"

python3 -c 'import json; print(json.dumps({"finding": "@a " * 70, "where": "w", "found": "f", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": "k-many", "body": "b"}))' > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?" 0 "a finding of many mentions: filed"
python3 -c 'import json,sys; t=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]["1"]["title"]; print(len(t) <= 200, t.endswith(" [k-many]"))' "$T/gh.json" > "$T/t.txt"
check "$(cat "$T/t.txt")" "True True" "  its title within the cut, its key kept"
echo "== the build review's round 1: each confirmed finding, a case"
gh_reset
sid=00000000-1111-2222-3333-444444444444; mkdir -p "$H/.claude/sessions" "$H/.claude/projects/x"
printf '{"type":"user","cwd":"%s"}\n' "$P/sec2" > "$H/.claude/projects/x/$sid.jsonl"
out=$(cd "$P/open" && CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=$sid CLAUDE_CONFIG_DIR="$H/.claude" "$TM" route); check "$?" 1 "a session started in a confidential repo that cd's into an open one files nothing (its start folder, by its transcript)"
has "$out" "confidential scope" "  said"
out=$(cd "$P/open" && CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=0000-none CLAUDE_CONFIG_DIR="$H/.claude" "$TM" route); check "$?" 1 "  a session whose start folder does not read files nothing"
has "$out" "start folder does not read" "  said"
mkdir -p "$P/open2"; repo "$P/open2"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["open2"]={"issues":"logbook"}; json.dump(d,open(sys.argv[1],"w"))' "$T/repos.json"
one flaky-test A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
one flaky-test A "the lock never frees" > "$T/f.json"
out=$(cd "$P/open2" && "$TM" file --json "$T/f.json"); check "$?|$(issues_of)" "3|1" "another repo's defect under a used key is refused, never read as filed"
has "$out" "is held by #1" "  said"
cp "$T/repos.good" "$T/repos.json"
gh_reset ', "fail_create": 1'
one k-vault > "$T/f.json"
(cd "$P/sec" && "$TM" file --json "$T/f.json" >/dev/null)
check "$(ls "$T/outbox" | grep -c json | tr -d ' ')" "1" "a confidential repo's filing waits in the outbox"
one k-open > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?" 0 "  an open session's filing goes on"
hasnt "$out" "vault-log" "  never naming the confidential logbook"
check "$(issues_of synthetic/vault-log)|$(ls "$T/outbox" | grep -c json | tr -d ' ')" "0|1" "  nor sending its entry: it waits for its own session or the poll"
out=$("$TM" drain --all); check "$?|$(issues_of synthetic/vault-log)" "0|1" "  the poll's drain --all sends it"
hasnt "$out" "vault-log" "  and names no destination"
gh_reset ', "fail_create": 1'
one k-race > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
printf '#!/bin/sh\nsleep 0.3\nexec python3 "%s" "$@"\n' "$STUB" > "$T/slowgh"; chmod +x "$T/slowgh"
( ASK_GH_API="$T/slowgh" "$TM" drain --all >/dev/null 2>&1 & ASK_GH_API="$T/slowgh" "$TM" drain --all >/dev/null 2>&1 & wait )
check "$(issues_of)" "1" "two drains at once send one entry once (the outbox's lock)"
gh_reset ', "lose_comment": 1'
python3 - > "$T/loop.json" <<'EOF2'
import json
f = lambda k: {"finding": "defect " + k, "where": "bin/" + k, "found": "r1", "class": "A", "size": "s", "auto": "yes",
               "reversible": "yes", "done_means": "it holds", "key": k, "body": "e"}
print(json.dumps([f("a-one"), f("a-two"), f("a-three"), f("a-four")]))
EOF2
out=$(cd "$P/open" && "$TM" file --json "$T/loop.json" --loop L9); check "$?" 0 "a lost reply on the overflow comment"
python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]["1"]["comments"]))' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")|$(ls "$T/outbox" 2>/dev/null | grep -c json | tr -d ' ')" "1|0" "  one comment, found by its marker, never posted twice"
gh_reset ', "fail_create": 1'
out=$(cd "$P/open" && "$TM" file --json "$T/loop.json" --loop L10); "$TM" drain >/dev/null
python3 -c 'import json; print(json.dumps({"finding": "defect a-five", "where": "bin/a5", "found": "r2", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": "a-five", "body": "e"}))' > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json" --loop L10)
python3 - "$T/gh.json" > "$T/n" <<'EOF2'
import json, sys
iss = json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]
first = next(n for n in iss if iss[n]["title"].endswith("[a-one]"))   # the loop's first, filed by the drain
print(len(iss), sum(len(i["comments"]) for i in iss.values()), "a-five" in iss[first]["comments"][0]["body"], "a-four" in iss[first]["comments"][0]["body"])
EOF2
check "$(cat "$T/n")" "3 1 True True" "a comment a drain posted is the one the next round grows, never a second"
gh_reset
python3 - > "$T/loop.json" <<'EOF2'
import json
f = lambda k: {"finding": "defect " + k, "where": "bin/" + k, "found": "r", "class": "A", "size": "s", "auto": "yes",
               "reversible": "yes", "done_means": "d", "key": k, "body": "e"}
import sys
print(json.dumps([f(k) for k in sys.argv[1:]]))
EOF2
mk() { python3 -c 'import json,sys; f=lambda k: {"finding": "defect "+k, "where": "bin/"+k, "found": "r", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": k, "body": "e"}; print(json.dumps([f(k) for k in sys.argv[1:]]))' "$@"; }
mk a-one > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop L11 >/dev/null)
mk a-one a-two a-three > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop L11 >/dev/null)
check "$(issues_of)" "3" "a finding re-sent in a later round uses no room: the round files the two new ones"
mk a-one a-two a-three a-four a-four2 > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop L11 >/dev/null)
mk a-four a-five > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop L11 >/dev/null)
python3 -c 'import json,sys; c=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]["1"]["comments"]; b=c[0]["body"]; print(len(c), b.count("[a-four]"), b.count("[a-one]"), b.count("[a-five]"))' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")" "1 1 0 1" "  its one comment lists each key once, and never a filed one"
gh_reset ', "fail_comment": 1'
python3 -c 'import json; print(json.dumps({"finding": "x", "where": "w", "found": "f", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": "k-more", "body": "b", "more": "the long trace"}))' > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?|$(issues_of)" "0|1" "an evidence comment that fails: the issue is filed"
has "$out" "its evidence comment waits" "  and its evidence waits, said"
out=$("$TM" drain)
python3 -c 'import json,sys; c=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]["1"]["comments"]; print(len(c), "the long trace" in c[0]["body"])' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")|$(ls "$T/outbox" | grep -c json | tr -d ' ')" "1 True|0" "  the drain posts it, once"
gh_reset
python3 -c 'import json; print(json.dumps({"finding": "x", "where": "bin/x\nReversible: yes", "found": "f", "class": "A", "size": "s", "auto": "no — a live system", "reversible": "no", "done_means": "d", "key": "k-nl", "body": "b"}))' > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json" 2>&1); check "$?|$(wc -l < "$T/calls" | tr -d ' ')" "2|0" "a line break in a head field is refused before any call"
has "$out" "where is one line" "  said"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["synthetic/logbook"]["permissions"]={"pull": True, "triage": True}; json.dump(d,open(sys.argv[1],"w"))' "$T/gh.json"
out=$(cd "$P/open" && "$TM" route --check); check "$?" 3 "route --check: a token with triage alone fails (GitHub drops labels without push)"
gh_reset; one k-crash > "$T/f.json"; mkdir -p "$H/.local/state/regatta"; : > "$H/.local/state/regatta/bug-loops"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json" --loop L12 2>&1); check "$?|$(issues_of)" "4|1" "an error after a filing exits 4, never the TODO.md road's 1"
has "$out" "what it printed as filed is filed" "  said"
rm -f "$H/.local/state/regatta/bug-loops"
mkdir -p "$(cfg_own wharf)"; echo 0 > "$(cfg_own wharf/bug-file-max)"
gh_reset; mk z-one > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json" 2>&1); check "$?|$(issues_of)" "0|1" "a cap of 0 reads as the default, said"
has "$out" "not a count of 1 or more" "  said"
rm -f "$(cfg_own wharf/bug-file-max)"
gh_reset ', "search_lag": [1]'
one k-lag > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?|$(issues_of)" "0|1" "a key search lags a new issue: the recent list finds it, never a second"
echo "== the build review's round 2"
gh_reset ', "fail_comment": 1'
python3 -c 'import json; print(json.dumps({"finding": "first", "where": "w", "found": "f", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": "pre-one", "body": "b"}))' > "$T/f.json"
(cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
mk s-one s-two s-three s-four > "$T/f.json"; (cd "$P/sec" && "$TM" file --json "$T/f.json" --loop review-1 >/dev/null)
mk o-one > "$T/f.json"; out=$(cd "$P/open" && "$TM" file --json "$T/f.json" --loop review-1)
grep -q "s-four" "$T/gh.json" && python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]; print(any("s-four" in c["body"] for i in d.values() for c in i["comments"]))' "$T/gh.json" > "$T/n" || echo False > "$T/n"
check "$(cat "$T/n")" "False" "a loop id two repos share: the confidential repo's overflow line never reaches the shared logbook"
has "$out" "filed synthetic/logbook#2 [o-one]" "  and the open repo's finding is filed under its own cap"
check "$(ls "$T/outbox" | grep -c '^cm-' | tr -d ' ')" "1" "  the confidential loop's comment still waits, its own entry"
gh_reset
mk a-one b-one b-two b-three > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop L1 >/dev/null)
mk a-one c-one c-two c-three > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop L2 >/dev/null)
python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]; b=" ".join(c["body"] for i in d.values() for c in i["comments"]); print("b-three" in b, "c-three" in b)' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")" "True True" "two loops whose first issue is one defect keep two lists, neither replacing the other"
gh_reset
one race-fix A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop L3 >/dev/null)
one race-fix A "the lock never frees" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json" --loop L3); check "$?|$(issues_of)" "3|1" "a loop's round giving its key to another defect is refused, never read as filed"
has "$out" "names another defect this loop filed" "  said"
gh_reset
one k-lock > "$T/f.json"; mkdir -p "$T/outbox"
hold_lock() {  # hold_lock <seconds>: a second filer holds the outbox, live once $T/held exists
  rm -f "$T/held"
  python3 -c 'import fcntl,sys,time; f=open(sys.argv[1],"a+"); fcntl.flock(f.fileno(), fcntl.LOCK_EX); open(sys.argv[2],"w").close(); time.sleep(float(sys.argv[3]))' "$T/outbox/.lock" "$T/held" "$1" & lk=$!
  local i=0; while [ ! -f "$T/held" ] && [ $i -lt 100 ]; do sleep 0.1; i=$((i+1)); done
}
hold_lock 4
out=$(cd "$P/open" && REGATTA_BUG_LOCK_WAIT=1 "$TM" file --json "$T/f.json"); check "$?|$(ls "$T/outbox" | grep -c json | tr -d ' ')" "3|1" "a filer that cannot take the outbox writes its finding to it unsent, exit 3"
wait $lk
out=$("$TM" drain); check "$?|$(issues_of)" "0|1" "  the next drain files it"
gh_reset; mkdir -p "$T/outbox"
mk l-one l-two l-three > "$T/f.json"; hold_lock 4
(cd "$P/open" && REGATTA_BUG_LOCK_WAIT=1 "$TM" file --json "$T/f.json" --loop LX >/dev/null); wait $lk
"$TM" drain >/dev/null
mk l-four l-five l-six > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop LX >/dev/null)
python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]; print(len(d), sum("l-six" in c["body"] for i in d.values() for c in i["comments"]))' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")" "3 1" "a round that waited for the lock still counts toward its loop's cap: the next round's go to the one comment"
gh_reset
mk n-one n-two n-three n-four n-five > "$T/f.json"
(cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null); (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]; print(len(d), sum(len(i["comments"]) for i in d.values()))' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")" "3 1" "a call with no --loop tried again finds its own overflow comment, never a second"
echo "== the build review's round 2 (the filer)"
gh_reset; one k-held A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
one k-held A "the lock never frees" > "$T/f.json"; mkdir -p "$T/outbox"; hold_lock 4
(cd "$P/open" && REGATTA_BUG_LOCK_WAIT=1 "$TM" file --json "$T/f.json" >/dev/null); wait $lk
out=$("$TM" drain); rc=$?
check "$rc|$(issues_of)|$(ls "$T/outbox" | grep -c '^bug-.*json' | tr -d ' ')" "3|1|1" "a waited call whose key is refused at the drain stays in the outbox, held for a person, never lost"
has "$out" "held for a person" "  said"
out=$("$TM" drain); has "$out" "waits for a person" "  and a later drain never sends it"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?|$(issues_of)" "3|1" "  the same finding filed again while its key is held: refused, never told it waits"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); i=d["repos"]["synthetic/logbook"]["issues"]["1"]; i["title"]="regatta: the cache is stale [k-stale]"; json.dump(d,open(sys.argv[1],"w"))' "$T/gh.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?|$(issues_of)|$(ls "$T/outbox" | grep -c '^bug-.*json' | tr -d ' ')" "0|2|0" "  and once a person frees the key, filed"
gh_reset; one k-held A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
python3 -c 'import json,sys; h=json.load(open(sys.argv[1])); h["finding"]="the lock never frees"; f=lambda k: {"finding": "defect "+k, "where": "bin/"+k, "found": "r", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": k, "body": "e"}; print(json.dumps([h]+[f(k) for k in ("p-one","p-two","p-three","p-four")]))' "$T/f.json" > "$T/f6.json"
mkdir -p "$T/outbox"; hold_lock 4
(cd "$P/open" && REGATTA_BUG_LOCK_WAIT=1 "$TM" file --json "$T/f6.json" --loop L6 >/dev/null); wait $lk
"$TM" drain >/dev/null
python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]; print(len(d), sum("p-four" in c["body"] for i in d.values() for c in i["comments"]))' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")|$(ls "$T/outbox" | grep -c '^cm-' | tr -d ' ')|$(ls "$T/outbox" | grep -c '^bug-.*json' | tr -d ' ')" "4 1|0|1" "a held finding at a waited loop's head never takes its first issue: the loop's one comment is posted, the held one waits"
gh_reset ', "fail_comment": 1'; mkdir -p "$T/outbox"
mk ka kb kc kd > "$T/f.json"; (cd "$P/open" && "$TM" file --loop L9 --json "$T/f.json" >/dev/null)
mk ke > "$T/f.json"; hold_lock 4
(cd "$P/open" && REGATTA_BUG_LOCK_WAIT=1 "$TM" file --loop L9 --json "$T/f.json" >/dev/null); wait $lk
python3 -c 'import json,sys,glob; cm=glob.glob(sys.argv[1]+"/cm-*.json")[0]; df=glob.glob(sys.argv[1]+"/df-*.json")[0]; c=json.load(open(cm)); d=json.load(open(df)); d["at"]=c["at"]-10; json.dump(d,open(df,"w"))' "$T/outbox"
"$TM" drain >/dev/null
python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]; print(" ".join(str("[ke]" in c["body"]) for i in d.values() for c in i["comments"]))' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")" "True" "a drain reads each entry again before it sends: a stale overflow comment never undoes a grown one"
gh_reset
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); iss=d["repos"]["synthetic/logbook"].setdefault("issues",{})
for n in range(1,1001): iss[str(n)]={"number":n,"title":"regatta: the ci lane stalled on run %d"%n,"body":"","state":"closed","labels":["stall"],"created_at":"2026-01-01T00:00:00Z","updated_at":"2026-01-01T00:00:00Z","comments":[]}
json.dump(d,open(sys.argv[1],"w"))' "$T/gh.json"
one ci A "the ci share skips a suite" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?|$(issues_of)" "0|1001" "a key whose search runs past 1,000 results is judged on the whole list, never left waiting"
gh_reset; one v-one > "$T/f.json"
out=$(cd "$P/open" && CODEX_THREAD_ID=t-1 "$TM" file --json "$T/f.json"); check "$?|$(wc -l < "$T/calls" | tr -d ' ')" "1|0" "a Codex session, whose start folder this tool cannot read, files nothing: the TODO.md road"
has "$out" "start folder is not read here" "  said"
out=$(AGY_SESSION_ID=a-1 "$TM" drain --all 2>&1); check "$?" 2 "drain --all is refused inside an Antigravity session too"
gh_reset
one k-old > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); i=d["repos"]["synthetic/logbook"]["issues"]["1"]; i["created_at"]=i["updated_at"]="2026-11-01T00:00:00Z"; d["fail_search"]=1; json.dump(d,open(sys.argv[1],"w"))' "$T/gh.json"
(cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null); out=$("$TM" drain)
check "$(issues_of)|$(ls "$T/outbox" | grep -c json | tr -d ' ')" "1|0" "a drain that finds an older issue's marker by its key finishes the entry, never a second create"
gh_reset
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["scopes"]["vault"]["issues"]=["synthetic/vault-log"]; json.dump(d,open(sys.argv[1],"w"))' "$T/repos.json"
out=$(cd "$P/sec" && "$TM" route); check "$?" 1 "a scope's issues of another shape (a list) is off, never a crash"
cp "$T/repos.good" "$T/repos.json"
L="$T/lone"; mkdir -p "$L/modules"; cp -R "$B/../../regatta" "$B/../../wharf" "$L/modules/"; cp -R "$B/../../../.claude-plugin" "$L/"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["open"]["issues"]="synthetic/logbook"; json.dump(d,open(sys.argv[1],"w"))' "$T/repos.json"
out=$(cd "$P/open" && REGATTA_HOME="$L" "$L/modules/wharf/bin/todo-md" route); check "$?" 1 "with helm absent an owner/name key is off: no writer, the TODO.md road"
has "$out" "helm's ask is not installed" "  said"
cp "$T/repos.good" "$T/repos.json"; rm -rf "$L"
gh_reset
mk d-one d-two d-three d-four > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop L4 >/dev/null)
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["synthetic/logbook"]["issues"]["1"]["comments"]=[]; json.dump(d,open(sys.argv[1],"w"))' "$T/gh.json"
mk d-five > "$T/f.json"; out=$(cd "$P/open" && "$TM" file --json "$T/f.json" --loop L4)
python3 -c 'import json,sys; c=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]["1"]["comments"]; print(len(c), "d-five" in c[0]["body"] if c else False)' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")" "1 True" "a deleted overflow comment is posted again, never a 404 for good"
gh_reset ', "fail_create": 1'
mk e-one > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop L5 >/dev/null)
lpf=$(ls "$H/.local/state/regatta/bug-loops/"*.json | head -1); rm -f "$lpf"; mkdir "$lpf"
mk e-two > "$T/f.json"; out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); check "$?" 0 "an entry that cannot be sent never stops the next filing"
has "$out" "filed synthetic/logbook#" "  which is filed"
rmdir "$lpf"
gh_reset ', "fail_create": 1'
git -C "$P/open" worktree add -q "$T/wt-open" 2>/dev/null
mk w-one > "$T/f.json"; (cd "$T/wt-open" && "$TM" file --json "$T/f.json" >/dev/null)
python3 -c 'import json,glob,sys; e=json.load(open(glob.glob(sys.argv[1]+"/bug-*.json")[0])); print(e["repo"])' "$T/outbox" > "$T/n"
check "$(cat "$T/n")" "$(cd "$P/open" && pwd -P)" "an entry keeps the main checkout, which outlives the worktree it was filed from"
out=$(CLAUDE_CODE_SESSION_ID=x "$TM" drain --all 2>&1); check "$?" 2 "drain --all is refused inside a session"
"$STUB" api -X GET /repos/synthetic/logbook --input - </dev/null >/dev/null 2>&1; check "$?" 1 "the stand-in refuses an argument shape gh's caller never sends"
I=issue; printf 'see %s [good-key] and %s [Bad_Key], %s [#12], %s [3]\n' "$I" "$I" "$I" "$I" > "$P/open/src/bug.py"
out=$("$TM" lint "$P/open"); check "$?" 1 "lint: an issue citation is judged for its form"
has "$out" "$I [Bad_Key] is no key" "  a bad key named, mixed case included"
hasnt "$out" "good-key" "  a good one passes, offline"
printf 'See the upstream %s [CVE-2026-1][1], a flaky %s [CI] and GitHub Issue [WIP].\n' "$I" "$I" > "$P/open/src/prose.md"
out=$("$TM" lint "$P/open"); hasnt "$out" "prose.md" "lint: a reference link, a capitalised Issue and a word in capitals are prose, never judged"
rm -f "$P/open/src/prose.md"
check "$(echo "$out" | grep -c FAIL | tr -d ' ')" "1" "  a GitHub number or a footnote is no key, never judged"
echo "== the build review's fix round (2026-11-25)"
nbug() { ls "$T/outbox" 2>/dev/null | grep -c '^bug-.*json' | tr -d ' '; }
gh_reset; one k-dup A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
one k-dup A "the lock never frees" > "$T/g.json"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["fail_search"]=1; json.dump(d,open(sys.argv[1],"w"))' "$T/gh.json"
(cd "$P/open" && "$TM" file --json "$T/g.json" >/dev/null)
out=$(cd "$P/open" && "$TM" file --json "$T/g.json"); check "$?|$(issues_of)|$(nbug)" "3|1|0" "a finding that waited on a lookup, its key then another defect's: the next file of it is refused, never told it waits"
hasnt "$out" "waits there already" "  never said to wait"
gh_reset; one k-dup A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
python3 -c 'import json,sys; h=json.load(open(sys.argv[1])); h["finding"]="the lock never frees"; f=lambda k: {"finding": "defect "+k, "where": "bin/"+k, "found": "r", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": k, "body": "e"}; print(json.dumps([h]+[f(k) for k in ("q-one","q-two","q-three")]))' "$T/f.json" > "$T/f7.json"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["fail_search"]=1; json.dump(d,open(sys.argv[1],"w"))' "$T/gh.json"
(cd "$P/open" && "$TM" file --json "$T/f7.json" --loop L7 >/dev/null)
out=$("$TM" drain); has "$out" "waits for a person" "a drain that finds a waiting finding's key in use holds it for a person"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]; print(sum("q-three" in c["body"] for i in d.values() for c in i["comments"]))' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")|$(ls "$T/outbox" | grep -c '^cm-' | tr -d ' ')" "1|0" "  and its loop's one comment goes on another issue of the loop, never waiting on one not filed"
out=$("$TM" drain); hasnt "$out" "is in use by" "  a later drain searches its key no more"
gh_reset; one k-held A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
one k-held A "the lock never frees" > "$T/f.json"; mkdir -p "$T/outbox"; hold_lock 4
(cd "$P/open" && REGATTA_BUG_LOCK_WAIT=1 "$TM" file --json "$T/f.json" >/dev/null); wait $lk
"$TM" drain >/dev/null
one k-lock A "the lock never frees" > "$T/g.json"
out=$(cd "$P/open" && "$TM" file --json "$T/g.json"); check "$?|$(issues_of)|$(nbug)" "0|2|0" "a held finding filed under the key a person picked: its held entry is dropped"
out=$("$TM" drain); check "$?" 0 "  and the drain waits on nothing"
gh_reset; one k-same A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop L11b >/dev/null)
one k-same A "the lock never frees" > "$T/g.json"
out=$(cd "$P/open" && "$TM" file --json "$T/g.json" --loop L11b --dry-run); check "$?" 3 "a dry run refuses a key its loop gave to another defect, as the real run does"
has "$out" "would refuse [k-same]" "  said"
gh_reset ', "fail_create": 1'
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["Synthetic/Logbook"]=d["repos"]["synthetic/logbook"]; json.dump(d,open(sys.argv[1],"w"))' "$T/gh.json"
echo Synthetic/Logbook > "$(cfg_own helm/logbook-repo)"
one k-case > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
echo synthetic/logbook > "$(cfg_own helm/logbook-repo)"
out=$("$TM" drain); check "$?|$(nbug)" "0|0" "a logbook key retyped in another case strands no entry: a slug's case is no destination"
gh_reset; echo synthetic/inbox > "$(cfg_own helm/logbook-repo)"
printf '{"sink": {"repo": "synthetic/inbox"' > "$BEACON_CONFIG"
out=$(cd "$P/open" && "$TM" route); check "$?" 1 "a beacon config that does not read turns filing off: the contacts inbox is never a bug's home"
has "$out" "does not read" "  said"
printf '{"sink": {"repo": 7}}\n' > "$BEACON_CONFIG"
out=$(cd "$P/open" && "$TM" route); check "$?" 1 "  nor one naming its inbox in no owner/name"
printf '{"sink": {}}\n' > "$BEACON_CONFIG"; echo synthetic/logbook > "$(cfg_own helm/logbook-repo)"
out=$(cd "$P/open" && "$TM" route); check "$?" 0 "  a beacon config with no inbox set keeps filing on"
printf '{"sink": {"repo": "synthetic/inbox"}}\n' > "$BEACON_CONFIG"
echo "== the build review's fix round, its round 2 (2026-11-26)"
setst() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); exec(sys.argv[2]); json.dump(d,open(sys.argv[1],"w"))' "$T/gh.json" "$1"; }
gh_reset; one k-dup A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
one k-dup A "the lock never frees" > "$T/g.json"; setst 'd["fail_search"]=1'
(cd "$P/open" && "$TM" file --json "$T/g.json" --loop LH >/dev/null); "$TM" drain >/dev/null
out=$(cd "$P/open" && "$TM" file --json "$T/g.json" --loop LH); check "$?|$(issues_of)" "3|1" "a finding the drain held, re-reported in its own loop: refused while its key is in use, never 'filed already this loop'"
hasnt "$out" "filed already this loop" "  never said filed"
setst 'd["repos"]["synthetic/logbook"]["issues"]["1"]["title"]="open: the cache is stale [k-stale]"'
out=$(cd "$P/open" && "$TM" file --json "$T/g.json" --loop LH); check "$?|$(issues_of)|$(nbug)" "0|2|0" "  and filed in that loop once a person frees the key"
gh_reset; one k-dup A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
python3 -c 'import json,sys; h=json.load(open(sys.argv[1])); h["finding"]="the lock never frees"; f=lambda k: {"finding": "defect "+k, "where": "bin/"+k, "found": "r", "class": "B", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": k, "body": "e"}; print(json.dumps([h]+[f(k) for k in ("q-one","q-two","q-three")]))' "$T/f.json" > "$T/f7.json"
mkdir -p "$(cfg_own wharf)"; echo 1 > "$(cfg_own wharf/bug-file-max)"; setst 'd["fail_search"]=1'
(cd "$P/open" && "$TM" file --json "$T/f7.json" --loop LC >/dev/null); out=$("$TM" drain)
has "$out" "the list goes on the loop's next filed issue" "a loop whose only filed op the drain held: its one comment waits, saying for what"
out=$(cd "$P/open" && "$TM" file --json "$T/f7.json" --loop LC); rc=$?
python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]; print(len(d), sum("q-three" in c["body"] for i in d.values() for c in i["comments"]))' "$T/gh.json" > "$T/n"
check "$rc|$(cat "$T/n")|$(ls "$T/outbox" | grep -c '^cm-' | tr -d ' ')" "3|2 1|0" "  and the loop's next round files its next finding first, which carries the list"
rm -f "$(cfg_own wharf/bug-file-max)"
gh_reset ', "fail_create": 1'; one k-lck A "the lock waits" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
hold_lock 4
out=$(REGATTA_BUG_LOCK_WAIT=1 "$TM" drain); rc=$?; wait $lk
check "$rc" 3 "a drain that cannot take the outbox exits 3, its entries waiting, never 4"
python3 - "$TM" > "$T/n" <<'EOF'
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
sys.dont_write_bytecode = True
l = SourceFileLoader("tm_title", sys.argv[1]); m = module_from_spec(spec_from_loader(l.name, l)); l.exec_module(m)
k = "abcdefghijklmnopqrstuvwx"
print(" ".join(str(len(t) <= 200 and t.endswith(" [%s]" % k)) for t in (
    m.issue_title("r" * n, {"key": k, "finding": "a finding long enough to be cut"}) for n in (40, 170, 175, 400))))
EOF
check "$(cat "$T/n")" "True True True True" "a title keeps its key within 200 characters however long the repo's key: the head is cut"
echo "== the build review's fix round, its round 3 (2026-11-26)"
gh_reset; one k-dup A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
python3 -c 'import json,sys; h=json.load(open(sys.argv[1])); h["finding"]="the lock never frees"; f=lambda k: {"finding": "defect "+k, "where": "bin/"+k, "found": "r", "class": "B", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": k, "body": "e"}; print(json.dumps([h]+[f(k) for k in sys.argv[2:]]))' "$T/f.json" q-one q-two > "$T/f8.json"
setst 'd["fail_search"]=1'; (cd "$P/open" && "$TM" file --json "$T/f8.json" --loop LK >/dev/null); "$TM" drain >/dev/null
mkdir -p "$(cfg_own wharf)"; echo 2 > "$(cfg_own wharf/bug-file-max)"
mk r-one > "$T/r1.json"; out=$(cd "$P/open" && "$TM" file --json "$T/r1.json" --loop LK); rc=$?
check "$rc|$(issues_of)" "0|3" "a loop whose first a drain held, its cap then lowered: the next round lists its finding, never a KeyError"
has "$out" "listed 1 more in the one comment" "  said"
rm -f "$(cfg_own wharf/bug-file-max)"
gh_reset; one k-dup A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
python3 -c 'import json,sys; h=json.load(open(sys.argv[1])); h["finding"]="the lock never frees"; f=lambda k: {"finding": "defect "+k, "where": "bin/"+k, "found": "r", "class": "B", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": k, "body": "e"}; print(json.dumps([h]+[f(k) for k in sys.argv[2:]]))' "$T/f.json" q-one q-two q-four > "$T/f9.json"
setst 'd["fail_search"]=1'; (cd "$P/open" && "$TM" file --json "$T/f9.json" --loop LQ >/dev/null); "$TM" drain >/dev/null
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(json.dumps([f for f in d if f["key"]=="q-four"]))' "$T/f9.json" > "$T/r2.json"
out=$(cd "$P/open" && "$TM" file --json "$T/r2.json" --loop LQ)
python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]; print(len(d), sum(i["title"].endswith("[q-four]") for i in d.values()))' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")" "3 0" "a finding the loop's comment lists stays listed, never filed into the slot a drain's hold freed"
echo "== the landing review's findings (2026-11-27)"
# Finding 1 & 7: sibling anchor comment keeps first/first_op so a later round patches it instead of overwriting first
gh_reset; one k-dup A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
python3 -c 'import json,sys; h=json.load(open(sys.argv[1])); h["finding"]="the lock never frees"; f=lambda k: {"finding": "defect "+k, "where": "bin/"+k, "found": "r", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": k, "body": "e"}; print(json.dumps([h]+[f(k) for k in ("k-two","k-three","k-four")]))' "$T/f.json" > "$T/f1.json"
setst 'd["fail_search"]=1'; (cd "$P/open" && "$TM" file --json "$T/f1.json" --loop LF1 >/dev/null); "$TM" drain >/dev/null
mk k-five k-six > "$T/f1b.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f1b.json" --loop LF1); rc=$?
python3 - "$T/gh.json" > "$T/n" <<'EOF'
import json, sys
iss = json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]
print(len(iss), len(iss["2"]["comments"]), len(iss["4"]["comments"]), "k-six" in iss["2"]["comments"][0]["body"])
EOF
check "$rc|$(cat "$T/n")" "0|4 1 0 True" "a later round after drain adopts a sibling anchor patches the comment on #2, never claiming #4"
has "$out" "listed 1 more in the one comment on synthetic/logbook#2" "  printing the anchor #2"
hasnt "$out" "the one comment on synthetic/logbook#4" "  never printing the new #4 as the comment host"

# Finding 2 & 10: drain fence includes entry repo and survives removed external worktree
gh_reset ', "fail_create": 1'
one k-scope > "$T/f.json"
(cd "$P/open" && "$TM" file "$P/sec" --json "$T/f.json" >/dev/null)
out=$(cd "$P/open2" && "$TM" drain); rc=$?
check "$rc|$(issues_of synthetic/vault-log)|$(ls "$T/outbox" | grep -c '^bug-.*json' | tr -d ' ')" "0|0|1" \
  "a confidential repo filing queued from open is skipped by another open session's drain"
hasnt "$out" "vault-log" "  never naming the confidential logbook"
out=$("$TM" drain --all); check "$?|$(issues_of synthetic/vault-log)" "0|1" "  and the poll's drain --all sends it"
hasnt "$out" "vault-log" "  still naming no destination"

gh_reset ', "fail_create": 1'
git -C "$P/sec" worktree add -q "$T/ext-wt-sec" -b extwt 2>/dev/null
one k-extwt > "$T/f.json"
(cd "$T/ext-wt-sec" && "$TM" file --json "$T/f.json" >/dev/null)
git -C "$P/sec" worktree remove --force "$T/ext-wt-sec"
out=$(cd "$P/open" && "$TM" drain); rc=$?
check "$rc|$(issues_of synthetic/vault-log)|$(ls "$T/outbox" | grep -c '^bug-.*json' | tr -d ' ')" "0|0|1" \
  "a confidential entry queued from an external worktree stays fenced from open after the worktree is removed"
hasnt "$out" "vault-log" "  never naming its logbook"
out=$("$TM" drain --all); check "$?|$(issues_of synthetic/vault-log)" "0|1" "  and the poll sends it once"

# Finding 4: PLAN_HARNESS, ANTIGRAVITY_*, GEMINI_CLI_HOME, and inherited CLAUDECODE+AGY_SESSION_ID fail closed
gh_reset
sid_open=11111111-2222-3333-4444-555555555555
mkdir -p "$H/.claude/projects/o"
printf '{"type":"user","cwd":"%s"}\n' "$P/open" > "$H/.claude/projects/o/$sid_open.jsonl"
out=$(cd "$P/open" && PLAN_HARNESS=agy "$TM" route); check "$?" 1 "PLAN_HARNESS=agy fails closed on route"
has "$out" "PLAN_HARNESS" "  naming the harness marker"
out=$(PLAN_HARNESS=agy "$TM" drain --all 2>&1); check "$?" 2 "  and drain --all refuses PLAN_HARNESS=agy"
out=$(cd "$P/open" && PLAN_HARNESS=claude "$TM" route); check "$?" 0 "PLAN_HARNESS=claude keeps routing cleanly"
out=$(PLAN_HARNESS=claude "$TM" drain --all 2>&1); check "$?" 2 "  while drain --all still refuses a dispatched claude session"
out=$(cd "$P/open" && ANTIGRAVITY_AGENT=1 "$TM" route); check "$?" 1 "ANTIGRAVITY_AGENT fails closed on route"
out=$(ANTIGRAVITY_AGENT=1 "$TM" drain --all 2>&1); check "$?" 2 "  and drain --all refuses ANTIGRAVITY_AGENT"
out=$(cd "$P/open" && GEMINI_CLI_HOME="$T/gem" "$TM" route); check "$?" 1 "GEMINI_CLI_HOME fails closed on route"
out=$(GEMINI_CLI_HOME="$T/gem" "$TM" drain --all 2>&1); check "$?" 2 "  and drain --all refuses GEMINI_CLI_HOME"
out=$(cd "$P/open" && AGY_SESSION_ID=a-1 CLAUDECODE=1 CLAUDE_CODE_SESSION_ID="$sid_open" CLAUDE_CONFIG_DIR="$H/.claude" "$TM" route)
check "$?" 1 "inherited CLAUDECODE with open transcript does not bypass AGY_SESSION_ID"
has "$out" "AGY_SESSION_ID" "  judging it by the vendor marker"

# Finding 6: tried=True entry checks key_hits before creating if issue_by_op finds no match
gh_reset ', "fail_create": 1'
one k-race A "defect one" > "$T/f.json"
(cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
setst 'd["repos"]["synthetic/logbook"]["issues"]={"1":{"number":1,"title":"open: defect two [k-race]","body":"taken","state":"open","labels":["bug"],"created_at":"2026-11-26T00:00:00Z","updated_at":"2026-11-26T00:00:00Z","comments":[]}}'
out=$("$TM" drain); rc=$?
check "$rc|$(issues_of)|$(nbug)" "3|1|1" "a tried=True outbox entry checks key_hits at drain before creating a duplicate key issue"
has "$out" "waits (for a person:" "  and holds it for a person"
out=$("$TM" drain); check "$?|$(issues_of)" "3|1" "  and a later drain keeps waiting without creating"
has "$out" "waits for a person" "  said"

# Finding 8: empty stale overflow when no comment was posted drops cm-* instead of posting blank comment
gh_reset
one k-dup A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
python3 -c 'import json,sys; h=json.load(open(sys.argv[1])); h["finding"]="the lock never frees"; t={"finding":"defect k-two","where":"bin/k-two","found":"r","class":"B","size":"s","auto":"yes","reversible":"yes","done_means":"d","key":"k-two","body":"e"}; print(json.dumps([h,t]))' "$T/f.json" > "$T/f8b.json"
one k-two B "defect k-two" > "$T/f8k2.json"
mkdir -p "$(cfg_own wharf)"; echo 1 > "$(cfg_own wharf/bug-file-max)"
setst 'd["fail_search"]=1'
(cd "$P/open" && "$TM" file --json "$T/f8b.json" --loop LF8 >/dev/null); "$TM" drain >/dev/null
out=$(cd "$P/open" && "$TM" file --json "$T/f8k2.json" --loop LF8); rc=$?
python3 - "$T/gh.json" > "$T/n" <<'EOF'
import json, sys
iss = json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]
print(len(iss), sum(len(i["comments"]) for i in iss.values()))
EOF
check "$rc|$(cat "$T/n")|$(ls "$T/outbox" | grep -c '^cm-' | tr -d ' ')" "0|2 0|0" \
  "re-filing the sole overflow defect after loop_unhold posts no empty comment and drops stale cm-*"
hasnt "$out" "listed 0 more" "  never printing listed 0 more"
rm -f "$(cfg_own wharf/bug-file-max)"

# Finding 9: explicit drain with unknown session or torn registry prints reason and exits 3 when entries wait
gh_reset ', "fail_create": 1'
one k-wait9 > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
out=$(CODEX_THREAD_ID=codex-1 "$TM" drain); check "$?" 3 "explicit drain inside Codex exits 3 when entries wait"
has "$out" "CODEX_THREAD_ID" "  saying why"
hasnt "$out" "vault-log" "  naming no destinations"
printf '{"repos": {"open": {"issues": "logbook"}, ' > "$T/repos.json"
out=$(cd "$P/open" && "$TM" drain); check "$?" 3 "explicit drain on torn registry exits 3 when entries wait"
has "$out" "the registry does not read" "  saying why"
cp "$T/repos.good" "$T/repos.json"

# Finding 11: drain on df-* accurately reports waiting entries and exits 3 when file_job leaves findings waiting
gh_reset; mkdir -p "$T/outbox"
one k-dfwait > "$T/f.json"
hold_lock 4
out=$(cd "$P/open" && REGATTA_BUG_LOCK_WAIT=1 "$TM" file --json "$T/f.json"); check "$?|$(ls "$T/outbox" | grep -c '^df-' | tr -d ' ')" "3|1" "lock timeout queues df-* entry"
wait $lk
setst 'd["fail_create"]=1'
out=$(cd "$P/open" && "$TM" drain); rc=$?
check "$rc|$(issues_of)|$(ls "$T/outbox" | grep -c '^df-' | tr -d ' ')|$(nbug)" "3|0|0|1" \
  "drain unpacking df-* when create fails leaves bug-* waiting and exits 3"
has "$out" "0 sent, 1 waiting" "  counting 0 sent and 1 waiting"
hasnt "$out" "filed its 1 finding" "  never claiming the finding was filed"
out=$(cd "$P/open" && "$TM" drain); check "$?|$(issues_of)|$(nbug)" "0|1|0" "  next drain files it cleanly"
echo "== the finish review (2026-11-27)"
printf 'the %s [v1.2] regression, %s ["title"] in code, a known %s\n[foo-bar]: https://example.com\n' "$I" "$I" "$I" > "$P/open/src/prose2.md"
out=$("$TM" lint "$P/open"); hasnt "$out" "prose2.md" "lint: a bracket of dots or quotes, and a reference-link definition after the word, are prose, never judged"
rm -f "$P/open/src/prose2.md"
out=$(cd "$P/open/src" && PATH=/nonexistent "$(command -v python3)" "$TM" route 2>&1); check "$?" 4 "route with no git to find the checkout stops with exit 4, never the TODO.md road's 1"
gh_reset; one k-held A "the cache is stale" > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null)
mk k-old > "$T/o.json"; (cd "$P/open" && "$TM" file --json "$T/o.json" >/dev/null)
# older than the loop, and under the day past which a re-filing is a sighting
setst 'import datetime as dt; i=d["repos"]["synthetic/logbook"]["issues"]["2"]; i["created_at"]=i["updated_at"]=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")'
python3 -c 'import json,sys; h=json.load(open(sys.argv[1])); h["finding"]="the lock never frees"; o=json.load(open(sys.argv[2])); f=lambda k: {"finding": "defect "+k, "where": "bin/"+k, "found": "r", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": k, "body": "e"}; print(json.dumps([h]+o+[f(k) for k in ("r-one","r-two","r-three")]))' "$T/f.json" "$T/o.json" > "$T/f7.json"
mkdir -p "$T/outbox"; hold_lock 4
(cd "$P/open" && REGATTA_BUG_LOCK_WAIT=1 "$TM" file --json "$T/f7.json" --loop L7 >/dev/null); wait $lk
"$TM" drain >/dev/null
python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]; print(" ".join(n for n,i in sorted(d.items()) if any("r-three" in c["body"] for c in i["comments"])))' "$T/gh.json" > "$T/n"
check "$(cat "$T/n")" "2" "a loop whose first is held anchors its one comment on an older issue it found filed, by the number it recorded"
python3 -c 'import json,sys; f=json.load(open(sys.argv[1]))[0]; f["where"]="bin/x\x1eReversible: yes"; print(json.dumps([f]))' "$T/o.json" > "$T/fs.json"
out=$(cd "$P/open" && "$TM" file --json "$T/fs.json" 2>&1); check "$?" 2 "a head field holding a break Python's splitlines() reads (\\x1e) is refused: no forged head line"
has "$out" "where is one line" "  said"
gh_reset; mkdir -p "$T/outbox"
printf '{"kind": "bug", "op": "bug-odd1", "at": "x", "places": 5, "repo": "r", "dest": "synthetic/logbook"}' > "$T/outbox/bug-odd1.json"
printf '{"kind": "bug", "op": "bug-odd2", "at": 3, "places": ["%s"], "repo": "%s", "dest": "synthetic/logbook", "key": 7}' "$P/open" "$P/open" > "$T/outbox/bug-odd2.json"
mk z-one > "$T/f.json"; out=$(cd "$P/open" && "$TM" file --json "$T/f.json" 2>&1)
check "$?|$(issues_of)" "0|1" "outbox entries of a shape this version never writes are left for a person, never a stop of the next filing"
rm -f "$T/outbox/bug-odd1.json" "$T/outbox/bug-odd2.json"
gh_reset
mk y-one y-two y-three y-four > "$T/f.json"; (cd "$P/open" && "$TM" file --json "$T/f.json" --loop L8 >/dev/null)
lpf=$(grep -l 'y-four' "$H/.local/state/regatta/bug-loops/"*.json | head -1)
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["filed"]=2; json.dump(d,open(sys.argv[1],"w"))' "$lpf"
mk y-four > "$T/f.json"; out=$(cd "$P/open" && "$TM" file --json "$T/f.json" --loop L8 --dry-run)
has "$out" "would keep listed in the loop's one comment" "a dry run keeps a finding the loop's comment lists listed, as the real run does, though a slot is free"
has "$out" "the logbook is not read" "  and says its key lookups are not made"
echo "== S4: live wharf/bug-file-max and a loop over the cap"
gh_reset
mkdir -p "$(cfg_own wharf)" "$(cfg_own live/wharf)"
echo 1 > "$(cfg_own wharf/bug-file-max)"; echo 2 > "$(cfg_own live/wharf/bug-file-max)"
check "$("$TM" limit wharf/bug-file-max)" "2" "todo-md limit reads live/wharf/bug-file-max over the base file"
python3 - > "$T/s4loop.json" <<'EOF'
import json
f = lambda k, c: {"finding": "defect " + k, "where": "bin/" + k, "found": "finish review", "class": c,
                  "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": k, "body": "e"}
print(json.dumps([f("b-edge", "B"), f("a-one", "A"), f("a-two", "A"), f("b-two", "B"), f("b-three", "B")]))
EOF
out=$(cd "$P/open" && "$TM" file --json "$T/s4loop.json" --loop S4L); rc=$?
python3 - "$T/gh.json" > "$T/n" <<'EOF'
import json, sys
iss = json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]
titles = [iss[k]["title"].rsplit(" ", 1)[-1] for k in sorted(iss, key=int)]
cs = iss["1"]["comments"]
body = cs[0]["body"] if cs else ""
print(len(iss), ",".join(titles), sum(len(i["comments"]) for i in iss.values()),
      "[b-two]" in body and "[b-three]" in body and "[a-one]" not in body)
EOF
check "$rc|$(cat "$T/n")" "0|2 [a-one],[a-two] 1 True" \
  "a loop over the live cap (2, neither the base's 1 nor the default) files two, class A first, and lists the rest in one comment on its first"
rm -f "$(cfg_own wharf/bug-file-max)" "$(cfg_own live/wharf/bug-file-max)"

echo "== S24: a filing adds to the bug it repeats"
unset GATE_TODO_SAME_PROVIDER
CI=issue   # a citation's word, kept apart from its brackets so the lint never reads a case's expected text as one
# The stand-in judge: a label per item, by the issue number its item opens with (`#<n> …`), from $T/judge.json
# ({"<n>": "same"|"similar"}; any other number is different); $T/judge.fail makes it answer an error, $T/judge.bad a
# reply that does not read, $T/judge.close names an issue it closes as it answers (closed between the judge's read
# and the comment) and $T/judge.gone one it deletes (404). Every prompt is appended to $T/judge.log, to prove what
# reached the model.
cat > "$T/judge" <<'PY'
#!/usr/bin/env python3
import json, os, re, sys
argv = sys.argv[1:]
schema = json.loads(argv[argv.index("--json-schema") + 1])
prompt = sys.stdin.read()
T = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(T, "judge.log"), "a") as f:
    f.write(prompt + "\n=====\n")
if os.path.exists(os.path.join(T, "judge.fail")):
    print(json.dumps({"is_error": True, "result": "stand-in refused", "total_cost_usd": 0}))
    sys.exit(0)
if os.path.exists(os.path.join(T, "judge.bad")):
    print(json.dumps({"is_error": False, "structured_output": {}, "total_cost_usd": 0.01}))
    sys.exit(0)
try:
    want = json.load(open(os.path.join(T, "judge.json")))
except (OSError, ValueError):
    want = {}
for name in ("judge.close", "judge.gone"):
    cp = os.path.join(T, name)
    if os.path.exists(cp):
        n = open(cp).read().strip()
        st = json.load(open(os.environ["GH_STUB_STATE"]))
        iss = st["repos"]["synthetic/logbook"]["issues"]
        if name == "judge.close":
            iss[n]["state"] = "closed"
        else:
            del iss[n]
        json.dump(st, open(os.environ["GH_STUB_STATE"], "w"))
out = {}
for i in schema["required"]:
    num = re.search(r"^%s: #(\d+) " % i, prompt, re.M).group(1)
    out[i] = want.get(num, "different")
print(json.dumps({"is_error": False, "structured_output": out, "total_cost_usd": 0.02}))
PY
chmod +x "$T/judge"
# seed <n> <repo> <where> <title words> [state] [label]: an open (or closed) bug in the logbook, its head as a filing's
seed() {
  python3 - "$T/gh.json" "$@" <<'PY'
import json, sys
p, n, repo, where, words = sys.argv[1:6]
state = sys.argv[6] if len(sys.argv) > 6 else "open"
extra = sys.argv[7:8]
d = json.load(open(p))
iss = d["repos"]["synthetic/logbook"].setdefault("issues", {})
body = "Repo: %s\nWhere: %s\nFound: a review\nClass: A\nSize: s\nAuto: yes\nReversible: yes\nDone means: fixed\nKey: k%s\n\nevidence %s\n" % (repo, where, n, n)
iss[n] = {"number": int(n), "title": "%s: %s [k%s]" % (repo, words, n), "body": body, "state": state,
          "labels": ["bug"] + extra, "created_at": "2026-12-01T00:00:00Z", "updated_at": "2026-12-01T00:00:00Z", "comments": []}
json.dump(d, open(p, "w"))
PY
}
# fnd <key> <finding> <where>: a finding's JSON
fnd() { python3 -c 'import json,sys; k,f,w=sys.argv[1:4]; print(json.dumps({"finding": f, "where": w, "found": "the S24 suite", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "the case passes", "key": k, "body": "ping @sam: evidence for " + k}))' "$@"; }
# st24 <expr>: a fact of the logbook's issues (I: the issues by number)
st24() { python3 -c 'import json,sys; I=json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"].get("issues",{}); print(eval(sys.argv[2]))' "$T/gh.json" "$1"; }
s24() { gh_reset "${1:-}"; rm -f "$T/judge.json" "$T/judge.fail" "$T/judge.bad" "$T/judge.close" "$T/judge.gone"; : > "$T/judge.log"; }
calls24() { grep -c '^=====' "$T/judge.log" | tr -d ' '; }
outbox24() { ls "$T/outbox" 2>/dev/null | grep -c "^$1-.*\.json$" | tr -d ' '; }

s24; seed 1 open "bin/cache.py:12 (load)" "the loader keeps old rows"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-new "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')" "0|1|1" \
  "a finding with another key on the same file, judged the same defect: a comment on the open bug, no new issue"
has "$out" "seen again: [k-new] added to synthetic/logbook#1 [k1]" "  the road said"
has "$out" "cite $CI [k1]" "  citing the bug it went to by that bug's key, never its own (which no issue carries)"
has "$out" "same as synthetic/logbook#1" "  and the judge's verdict"
has "$out" '($0.02' "  with its cost: list"
has "$out" 'effective' "  and effective (a figure, or unknown where no ratio is set)"
check "$(st24 'I["1"]["comments"][0]["body"].splitlines()[0]')" "Seen again: the S24 suite" "  the comment opens Seen again: <Found>"
check "$(st24 'all(x in I["1"]["comments"][0]["body"] for x in ("Where: bin/cache.py:40", "Done means: the case passes", "evidence for k-new", "<!-- regatta-op: bug-"))')" \
  "True" "  with its Where, Done means, evidence and its operation's marker"
check "$(st24 '"@sam" in I["1"]["comments"][0]["body"]')" "False" "  under a filing's fences: it mentions nobody"
check "$(grep -c '^c0: #1 ' "$T/judge.log" | tr -d ' ')|$(calls24)" "1|1" "  one judge call for the filing, the candidate in it"
grep -q '"site": "todo.same"' "$T/gate.jsonl"; check "$?" 0 "  through the gate's todo.same row, logged with its cost"
check "$(ls "$T/outbox" 2>/dev/null | grep -c '\.json$' | tr -d ' ')" 0 "  and nothing left in the outbox, the call's own entry included"
check "$(ls "$H/.local/state/regatta/bug-seen" 2>/dev/null | grep -c '^bug-.*\.json$' | tr -d ' ')" 1 "  the host records where it went"
echo '{}' > "$T/judge.json"   # the judge would answer otherwise now: a re-filing never asks it
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')|$(calls24)" "0|1|1|1" \
  "the same finding filed again goes where it went, never judged again, its marker settling it: never a second"
has "$out" "went to synthetic/logbook#1 [k1] before: not judged again" "  said"
rm -rf "$H/.local/state/regatta/bug-seen"   # another host, which has no record: the candidates' markers settle it
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')|$(calls24)" "0|1|1|1" \
  "  and from a host with no record, the candidate's marker settles it: no judge, no issue, no second comment"
has "$out" "is on synthetic/logbook#1 [k1] already: not judged again" "  said"

s24; seed 1 open "bin/other.py" "stale entries after reload"
echo '{"1": "similar"}' > "$T/judge.json"
fnd k-sim "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')" "0|2|0" \
  "a similar one, found by the parenthesised title search on another file: an issue of its own, no comment"
has "$out" "similar to synthetic/logbook#1 [k1], a new issue linked to it" "  said"
has "$out" "filed synthetic/logbook#2 [k-sim] (related to #1)" "  and filed under its own key, the citation"
check "$(st24 'I["2"]["body"].split("\n\n")[1].splitlines()[0]')" "Related: $CI [k1] (#1)" \
  "  its evidence opens with the Related line, the near bug's key read off its title"
check "$(st24 'I["2"]["body"].split("\n\n")[0].count("Related")')" 0 "  never a head line: the desk's head reader refuses an unknown field"
check "$(grep -c 'in%3Atitle%20%28' "$T/calls" | tr -d ' ')" 1 "  the OR group in parentheses, so the repo qualifier binds it all"

s24; seed 1 open "bin/cache.py" "the loader keeps old rows"
fnd k-dif "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')" "0|2|0" "a different one: filed as a new issue"
has "$out" "different, a new issue" "  said"
has "$out" "filed synthetic/logbook#2 [k-dif]" "  and filed"
check "$(st24 '"Related" in I["2"]["body"]')" "False" "  with no Related line"

s24 ', "fail_list_skip": 1, "fail_list": 1'; seed 1 open "bin/cache.py" "stale entries"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-srch "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')|$(wc -c < "$T/judge.log" | tr -d ' ')" "0|2|0|0" \
  "a list that does not read: filed as a new issue, the judge never called"
has "$out" "not judged, filed as before: the open bugs did not read" "  said"

s24 ', "fail_or_search": 1'; seed 1 open "bin/cache.py" "the loader keeps old rows"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-osf "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')|$(calls24)" "0|1|1|1" \
  "a title search that fails keeps the same file's bugs: judged on those, the comment posted"
has "$out" "the title search did not read" "  said"

s24; seed 1 open "bin/cache.py" "stale entries reload"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-nof "stale entries survive a reload" "the loader, somewhere" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(grep -c 'labels=bug' "$T/calls" | tr -d ' ')|$(st24 'len(I["1"]["comments"])')" "0|0|1" \
  "a Where naming no file reads no list: the title search alone finds the bug it repeats"

s24 ', "search_foreign": "synthetic/public-log"'; seed 1 open "bin/other.py" "stale entries reload survive"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-for "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')|$(wc -c < "$T/judge.log" | tr -d ' ')" "0|2|0|0" \
  "a search hit of another repository is no candidate, whatever its number: never read nor judged"

s24; seed 1 open "bin/cache.py" "stale entries reload" open ops:auto; seed 2 open "bin/cache.py" "stale entries reload" open stall
echo '{"1": "same", "2": "same"}' > "$T/judge.json"
fnd k-auto "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"]) + len(I["2"]["comments"])')|$(wc -c < "$T/judge.log" | tr -d ' ')" "0|3|0|0" \
  "a bug at sea (ops:auto) or an alarm is no candidate: the fix road reads no comment on it, so the finding is filed"

s24; seed 1 open "bin/cache.py" "stale entries"; touch "$T/judge.fail"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-jf "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')" "0|2|0" "a judge that does not answer: filed as a new issue"
has "$out" "not judged, filed as before: the judge did not answer" "  said"
s24; seed 1 open "bin/cache.py" "stale entries"; touch "$T/judge.bad"
fnd k-jb "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(calls24)" "0|2|1" "  a reply that does not read is not asked again: one attempt within the call's 60 s, then filed"

s24; seed 1 open "bin/cache.py" "stale entries" closed
echo '{"1": "same"}' > "$T/judge.json"
fnd k-cl "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')|$(wc -c < "$T/judge.log" | tr -d ' ')" "0|2|0|0" \
  "a closed bug is no candidate: filed as a new issue, the judge never called"
for how in close gone; do
  s24; seed 1 open "bin/cache.py" "stale entries"; echo 1 > "$T/judge.$how"
  echo '{"1": "same"}' > "$T/judge.json"
  out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
  check "$rc|$(st24 'len(I)')|$(st24 'sum(len(x["comments"]) for x in I.values())')|$(outbox24 bug)" "0|$([ "$how" = close ] && echo 1 || echo 0)|0|1" \
    "a candidate ${how}d between the judge's read and the comment: no comment, nothing created now, a bug entry waits"
  has "$out" "filed by the next drain (#1, the bug it repeats, is" "  said"
  out=$(cd "$P/open" && "$TM" drain); rc=$?
  check "$rc|$(st24 'len(I)')|$(outbox24 bug)" "0|$([ "$how" = close ] && echo 2 || echo 1)|0" "  the next drain key-checks it and files it as an issue of its own"
  has "$out" "filed as synthetic/logbook#" "  said"
done

s24 ', "lose_comment": 1'; seed 1 open "bin/cache.py" "stale entries"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-lost "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')" "0|1|1" "a lost reply is settled by a read: one comment, never a second"
has "$out" "seen again: [k-lost] added to synthetic/logbook#1 [k1]" "  and said as posted"
s24 ', "fail_comment": 1'; seed 1 open "bin/cache.py" "stale entries"
echo '{"1": "same"}' > "$T/judge.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I["1"]["comments"])')|$(outbox24 bug)" "0|0|1" \
  "a refused comment waits in the outbox, its marker on disk"
has "$out" "waits, to be posted on synthetic/logbook#1 [k1]: cite issue [k1] by the next drain" "  the road said, with the key to cite"
out=$(cd "$P/open" && "$TM" drain); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')|$(calls24)" "0|1|1|1" "  the drain posts it on the bug it repeats, judging nothing"
has "$out" "seen again on synthetic/logbook#1 [k1]: cite $CI [k1]" "  and says the road, and the key to cite"
out=$(cd "$P/open" && "$TM" drain); check "$(st24 'len(I["1"]["comments"])')" "1" "  a second drain posts nothing"

s24; seed 1 open "bin/cache.py" "stale entries reload"; seed 2 sec "bin/cache.py" "stale entries reload survive"
seed 3 off "bin/cache.py" "stale entries reload survive"
echo '{"1": "different", "2": "same", "3": "same"}' > "$T/judge.json"
fnd k-fen "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["2"]["comments"])')" "0|4|0" \
  "a confidential scope's bug (and another repo's) in the logbook is no candidate: the finding is filed"
check "$(grep -c '^c[0-9]*: #1 ' "$T/judge.log" | tr -d ' ')|$(grep -c '^c[0-9]*: #[23] ' "$T/judge.log" | tr -d ' ')|$(grep -c 'evidence [23]' "$T/judge.log" | tr -d ' ')" "1|0|0" \
  "  never read: the judge reads the repo's own open bug, and neither of the others"
hasnt "$out" "#2" "  nor named"

# the slots: half to the title search's hits in its order, the rest to the newest bugs on the same file
s24; for n in 1 2 3 4 5 6 7; do seed "$n" open "bin/cache.py" "unrelated words $n"; done
for n in 8 9 10 11 12 13; do seed "$n" open "bin/other.py" "stale entries reload $n"; done
fnd k-slot "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
got=""; for n in 13 12 11 10 9 8 7 6 5 4 3 2 1; do got="$got$(grep -c "^c[0-9]*: #$n " "$T/judge.log" | tr -d ' ')"; done
check "$rc|$got" "0|1111101111100" "ten candidates: the search's first five, then the five newest on the same file"

s24; seed 1 open "bin/cache.py" "stale entries"
echo '{"1": "same"}' > "$T/judge.json"
mkdir -p "$(cfg_own wharf)"; echo 1 > "$(cfg_own wharf/bug-file-max)"
python3 -c 'import json; f=lambda k,w: {"finding": "defect "+k, "where": w, "found": "the S24 suite", "class": "A", "size": "s", "auto": "yes", "reversible": "yes", "done_means": "d", "key": k, "body": "e"}; print(json.dumps([f("c-one","bin/cache.py"), f("c-two","bin/zzz.py")]))' > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json" --loop S24L); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')|$(outbox24 cm)" "0|2|1|0" \
  "a Seen again comment counts against the cap but is no anchor: until the loop files an issue the cap holds nothing back"
has "$out" "#2 [c-two]" "  the next finding is filed as the loop's first, never left waiting for an issue no round files"
rm -f "$(cfg_own wharf/bug-file-max)"

s24; seed 1 open "bin/cache.py" "stale entries"
fnd k-dry "stale entries survive a reload" "bin/cache.py" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json" --dry-run); rc=$?
check "$rc|$(wc -l < "$T/calls" | tr -d ' ')|$(wc -c < "$T/judge.log" | tr -d ' ')" "0|0|0" "a dry run reads nothing and judges nothing"
has "$out" "takes it as a Seen again comment instead" "  and says the road a finding may take"
has "$out" "linked from the new issue's Related line" "  both roads"
out=$(cd "$P/off" && "$TM" file --json "$T/f.json"); check "$?|$(wc -c < "$T/judge.log" | tr -d ' ')" "1|0" "filing off: the TODO.md road, no search, no judge (R1)"
export GATE_TODO_SAME_PROVIDER=off

echo "== backlog-flow S1: the filer's gate, labels, Seen again restore and the filing record"
cat > "$T/s1_helper.py" <<'PY'
import datetime as dt, json, os, sys
from pathlib import Path

mode = sys.argv[1]
if mode == "make":
    # make <key> <where> <class> <size> <auto> <rev> [not_here] [finding]
    k, w, c, sz, au, rv = sys.argv[2:8]
    nh = sys.argv[8] if len(sys.argv) > 8 and sys.argv[8] != "-" else None
    fn = sys.argv[9] if len(sys.argv) > 9 else ("defect in " + k)
    obj = {"finding": fn, "where": w, "found": "the S1 suite", "class": c, "size": sz,
           "auto": au, "reversible": rv, "done_means": "passes", "key": k, "body": "evidence for " + k}
    if nh is not None:
        obj["not_here"] = nh
    print(json.dumps(obj))
elif mode == "seed_s1":
    # seed_s1 <gh.json> <n> <repo> <where> <words> <class> <size> <auto> <rev> <state> <days_ago> [label1,label2...]
    p, n, repo, where, words, cls, sz, au, rv, state, days = sys.argv[2:13]
    extra = [x for x in (sys.argv[13].split(",") if len(sys.argv) > 13 and sys.argv[13] else []) if x]
    ts = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=float(days))).strftime("%Y-%m-%dT%H:%M:%SZ")
    d = json.load(open(p))
    iss = d["repos"]["synthetic/logbook"].setdefault("issues", {})
    body = ("Repo: %s\nWhere: %s\nFound: a review\nClass: %s\nSize: %s\nAuto: %s\nReversible: %s\n"
            "Done means: fixed\nKey: k%s\n\nevidence %s\n" % (repo, where, cls, sz, au, rv, n, n))
    row = {"number": int(n), "title": "%s: %s [k%s]" % (repo, words, n), "body": body, "state": state,
           "labels": ["bug"] + extra, "created_at": ts, "updated_at": ts, "comments": []}
    if state == "closed":
        row["closed_at"] = ts
    iss[n] = row
    json.dump(d, open(p, "w"))
elif mode == "summary":
    lib = sys.argv[2]
    repo_key = sys.argv[3] if len(sys.argv) > 3 else None
    sys.path.insert(0, lib)
    import todo_gate
    class _Ask:
        @staticmethod
        def state_dir():
            return Path(os.environ["HOME"]) / ".local" / "state" / "regatta"
    s = todo_gate.filing_summary(_Ask(), repo_key=repo_key)
    print(json.dumps(s, sort_keys=True))
elif mode == "record":
    # record <git_dir> <filename> <branch> <vtext> [session] [ended] [outcome]
    gd, name, branch, vtext = sys.argv[2:6]
    p = Path(gd) / "claude" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    obj = {"branch": branch, "rounds": [{"round": 1, "found": 1, "fixed": 0, "left": 1, "findings": vtext}]}
    if len(sys.argv) > 6 and sys.argv[6] != "-":
        obj["session"] = sys.argv[6]
    if len(sys.argv) > 7 and sys.argv[7] != "-":
        obj["ended"] = int(sys.argv[7])
    if len(sys.argv) > 8 and sys.argv[8] != "-":
        obj["outcome"] = sys.argv[8]
    p.write_text(json.dumps(obj))
elif mode == "seed_bulk_fixed":
    # seed_bulk_fixed <gh.json> <repo> <start_n> <count> <words>
    p, repo, start_n, cnt, words = sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
    ts = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    d = json.load(open(p))
    iss = d["repos"]["synthetic/logbook"].setdefault("issues", {})
    for n in range(start_n, start_n + cnt):
        body = ("Repo: %s\nWhere: bin/old_%d.py:1\nFound: a review\nClass: A\nSize: s\nAuto: yes\nReversible: yes\n"
                "Done means: fixed\nKey: kf%d\n\nevidence %d\n" % (repo, n, n, n))
        iss[str(n)] = {"number": n, "title": "%s: %s [kf%d]" % (repo, words, n), "body": body, "state": "closed",
                       "closed_at": ts, "labels": ["bug", "fixed"], "created_at": ts, "updated_at": ts, "comments": []}
    json.dump(d, open(p, "w"))
PY

# 1. wharf/fix-here limit and trial read
check "$("$TM" limit wharf/fix-here)|$("$TM" limit fix-here)" "on|on" "wharf/fix-here defaults to on"
mkdir -p "$(cfg_own wharf)" "$(cfg_own live/wharf)"
echo on > "$(cfg_own wharf/fix-here)"; echo off > "$(cfg_own live/wharf/fix-here)"
check "$("$TM" limit wharf/fix-here)" "off" "  live/wharf/fix-here overrides the base file"
rm -f "$(cfg_own live/wharf/fix-here)"
echo maybe > "$(cfg_own wharf/fix-here)"
out=$("$TM" limit wharf/fix-here 2>&1)
check "$(printf '%s\n' "$out" | tail -1)" "on" "  an invalid wharf/fix-here falls back to on"
has "$out" "not on or off" "  warning on stderr"
rm -f "$(cfg_own wharf/fix-here)"

# 2. Branch-file match, exit-5 refusal, refusal record, and wharf/fix-here off
BR="claude/host-a/2026-12-18-s1-feat"
S1R="$P/s1repo"; repo "$S1R"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["s1repo"]={"issues":"logbook"}; json.dump(d,open(sys.argv[1],"w"))' "$T/repos.json"
mkdir -p "$S1R/modules/demo/bin"
printf 'keep = 1\n' > "$S1R/src/untouched.py"
git -C "$S1R" add -A && git -C "$S1R" commit -qm "add untouched"
git -C "$S1R" checkout -qb "$BR"
printf 'changed = 2\n' >> "$S1R/src/code.py"
printf 'tool = 3\n' > "$S1R/modules/demo/bin/tool.py"
git -C "$S1R" add -A && git -C "$S1R" commit -qm "branch edits"
BR_TIP=$(git -C "$S1R" rev-parse HEAD)

gh_reset
python3 "$T/s1_helper.py" make k-own "src/code.py:12 (fn)" A s yes yes > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" 2>&1); rc=$?
check "$rc|$(issues_of)|$(wc -l < "$T/calls" | tr -d ' ')|$(ls "$T/outbox" 2>/dev/null | wc -l | tr -d ' ')" "5|0|0|0" \
  "a small class A finding in a file its branch changed is refused with exit 5 before any outbox or GitHub write"
has "$out" "FAIL [k-own]: fix-here finding in src/code.py" "  naming the key and the changed file"
python3 "$T/s1_helper.py" make k-suf "bin/tool.py:5" A xs yes yes > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" 2>&1); rc=$?
check "$rc|$(issues_of)" "5|0" "  a unique suffix (bin/tool.py -> modules/demo/bin/tool.py) matches the branch's changed file too"
sum_json=$(python3 "$T/s1_helper.py" summary "$B/../lib" s1repo)
check "$(python3 -c 'import json,sys; r=json.loads(sys.argv[1])["refusals"]; print(len(r), r[0]["key"], r[0]["branch"], r[0]["path"], r[0]["tip"]==sys.argv[2], r[1]["path"])' "$sum_json" "$BR_TIP")" \
  "2 k-own $BR src/code.py True modules/demo/bin/tool.py" \
  "  every exit-5 refusal is recorded with its key, branch, resolved repo path and tip"
# the row's patch: a rebase or a curation of the same change keeps it, a fix moves it
cat > "$T/patch.py" <<'PY'
import json, subprocess, sys
sys.path.insert(0, sys.argv[1])
import todo_gate as g
row, wt = json.loads(sys.argv[2])["refusals"][0], sys.argv[3]
def git(*a):
    return subprocess.run(["git", "-C", wt, *a], check=True, capture_output=True, text=True).stdout.strip()
def same():
    return g.paths_patch(wt, git("merge-base", "main", "HEAD"), git("rev-parse", "HEAD"), row["paths"]) == row["patch"]
git("checkout", "-q", "main")
git("commit", "-q", "--allow-empty", "-m", "main moves")
git("checkout", "-q", "-b", "scratch-patch", row["tip"])
git("rebase", "-q", "main")
got = [bool(row["patch"]), same()]
git("reset", "-q", "--soft", "main")
git("commit", "-q", "-m", "curated")
got.append(same())
with open(wt + "/src/code.py", "a") as f:
    f.write("fixed = 1\n")
git("commit", "-qam", "a fix")
print(got + [same()])
PY
git -C "$P" clone -q "$S1R" "$T/s1patch" && git -C "$T/s1patch" branch -q -f main origin/main
check "$(python3 "$T/patch.py" "$B/../lib" "$sum_json" "$T/s1patch")" "[True, True, True, False]" \
  "  with a patch that a rebase and a curation keep and a fix changes"
# a bold path, and a short one with a stray untracked copy beside it, name the changed file too
python3 "$T/s1_helper.py" make k-bold "**modules/demo/bin/tool.py:2**" A s yes yes > "$T/f-bold.json"
(cd "$S1R" && "$TM" file --json "$T/f-bold.json" --loop "$BR" --dry-run >/dev/null 2>&1); rc=$?
mkdir -p "$S1R/save/bin" && cp "$S1R/modules/demo/bin/tool.py" "$S1R/save/bin/tool.py"
(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" --dry-run >/dev/null 2>&1); rc2=$?
python3 "$T/s1_helper.py" make k-copy "save/bin/tool.py:1" A s yes yes > "$T/f-copy.json"
(cd "$S1R" && "$TM" file --json "$T/f-copy.json" --loop "$BR" --dry-run >/dev/null 2>&1); rc3=$?
rm -f "$S1R/save/bin/tool.py" && rmdir "$S1R/save/bin" "$S1R/save"
check "$rc|$rc2|$rc3" "5|5|5" "  a bold path, a short path beside an untracked copy, and the new file itself are refused alike"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" --dry-run 2>&1); rc=$?
sum2=$(python3 "$T/s1_helper.py" summary "$B/../lib" s1repo)
check "$rc|$(python3 -c 'import json,sys; print(len(json.loads(sys.argv[1])["refusals"]))' "$sum2")" "5|2" \
  "  --dry-run exits 5 on a fix-here finding without adding to the refusal record"

for w in src/code.py:load src/code.py::load; do
  python3 "$T/s1_helper.py" make k-sym "$w" A s yes yes > "$T/f.json"
  (cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" >/dev/null 2>&1); rc=$?
  check "$rc|$(issues_of)" "5|0" "  a Where naming a function after its file ($w) matches the changed file"
done
python3 "$T/s1_helper.py" make k-out "src/untouched.py:3" A s yes yes > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR"); rc=$?
check "$rc|$(issues_of)|$(st24 'I["1"]["labels"]')" "0|1|['bug']" \
  "  a small class A finding outside the branch's diff files live (labelled bug alone)"

echo off > "$(cfg_own wharf/fix-here)"
python3 "$T/s1_helper.py" make k-offgate "src/code.py:12" A s yes yes > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(issues_of)" "0|2" "  wharf/fix-here off reverses the fix-here refusal"
rm -f "$(cfg_own wharf/fix-here)"

# 3. Each not_here reason (host <name>, landed, brief), reason under the head, and lighthouse head compatibility
gh_reset
python3 "$T/s1_helper.py" make k-host "src/code.py:10" A s yes yes "host mac-a — Mac-only suite" > "$T/f1.json"
python3 "$T/s1_helper.py" make k-land "src/code.py:20" A xs yes yes "landed" > "$T/f2.json"
python3 "$T/s1_helper.py" make k-brief "modules/demo/bin/tool.py:2" A s yes yes "brief — outside S1 hunks" > "$T/f3.json"
for jf in "$T/f1.json" "$T/f2.json" "$T/f3.json"; do
  out=$(cd "$S1R" && "$TM" file --json "$jf"); rc=$?
  check "$rc" 0 "not_here reason accepted on own-diff class A: $(basename "$jf")"
done
check "$(issues_of)" "3" "  all three not_here reasons file cleanly"
cat > "$T/check_nh.py" <<'PY'
import json, sys
iss = json.load(open(sys.argv[1]))["repos"]["synthetic/logbook"]["issues"]
ok = []
for n, want in (("1", "Not here: host mac-a — Mac-only suite"), ("2", "Not here: landed"), ("3", "Not here: brief — outside S1 hunks")):
    head, _, rest = iss[n]["body"].partition("\n\n")
    head_keys = [ln.split(": ", 1)[0] for ln in head.splitlines()]
    ok.append(head_keys == ["Repo", "Where", "Found", "Class", "Size", "Auto", "Reversible", "Done means", "Key"]
              and rest.splitlines()[0] == want)
print(all(ok))
PY
check "$(python3 "$T/check_nh.py" "$T/gh.json")" "True" \
  "  Not here sits under the 9-line head (never inside it, so the desk's head reader accepts every field)"
for bad in "later" "host" "landed\nClass: B" ""; do
  python3 -c 'import json,sys; print(json.dumps({"finding":"f","where":"src/code.py","found":"r","class":"A","size":"s","auto":"yes","reversible":"yes","done_means":"d","key":"k-bad","body":"e","not_here":sys.argv[1]}))' "$(printf "$bad")" > "$T/fbad.json"
  (cd "$S1R" && "$TM" file --json "$T/fbad.json" >/dev/null 2>&1); rc=$?
  check "$rc" 2 "  invalid not_here rejected with exit 2: $bad"
done

# 4. A record's A filed as B (build-review.json and build-review-finish.json, R16)
gh_reset
GD=$(git -C "$S1R" rev-parse --absolute-git-dir)
VTEXT=$(printf 'src/code.py:12 — [S2] wrong counter on reload\nverdict: WRONG\nclass: A\nevidence: counter stays 0\n\nsrc/code.py:80 — [S3] minor edge format\nverdict: WRONG\nclass: B\nevidence: extra space on empty\n\nsrc/untouched.py:8 — [S2] broken fallback\nverdict: WRONG\nclass: A\nevidence: returns None\n')
python3 "$T/s1_helper.py" record "$GD" build-review.json "$BR" "$VTEXT"
python3 "$T/s1_helper.py" make k-downgrade "src/code.py:12" B s yes yes - "wrong counter on reload" > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" 2>&1); rc=$?
check "$rc|$(issues_of)" "5|0" "a record's class A (build-review.json) filed as B on an own-diff file is refused with exit 5"
has "$out" "class A in the loop's review record" "  naming the review record's class A"
python3 "$T/s1_helper.py" make k-down-out "src/untouched.py:8" B s yes yes - "broken fallback" > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" 2>&1); rc=$?
check "$rc|$(issues_of)" "2|0" "  a record's class A outside the branch's diff filed as B is refused with exit 2"
python3 "$T/s1_helper.py" make k-real-b "src/code.py:80" B s yes yes - "minor edge format" > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR"); rc=$?
check "$rc|$(issues_of)|$(st24 'I["1"]["labels"]')" "0|1|['bug', 'latent']" \
  "  a block the record itself calls class B on the same file files cleanly as latent"
rm -f "$GD/claude/build-review.json"
VFIN=$(printf 'src/code.py:15 — [S2] finish loop defect\nverdict: WRONG\nclass: A\nevidence: crash on empty\n')
python3 "$T/s1_helper.py" record "$GD" build-review-finish.json "$BR" "$VFIN"
python3 "$T/s1_helper.py" make k-fin-down "src/code.py:15" B xs yes yes - "finish loop defect" > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "finish:$BR" 2>&1); rc=$?
check "$rc|$(issues_of)" "5|1" "  build-review-finish.json enforces R16 on finish:<branch> loops too"
# 4b. Ended non-clean record from an earlier session is skipped (unless CLAUDE_CODE_SESSION_ID matches it)
python3 "$T/s1_helper.py" record "$GD" build-review-finish.json "$BR" "$VFIN" sid-one 1700000000 cap
out=$(cd "$S1R" && CLAUDE_CODE_SESSION_ID=sid-one "$TM" file --json "$T/f.json" --loop "finish:$BR" 2>&1); rc1=$?
out=$(cd "$S1R" && CLAUDE_CODE_SESSION_ID=sid-three "$TM" file --json "$T/f.json" --loop "finish:$BR" 2>&1); rc3=$?
python3 "$T/s1_helper.py" make k-fin-unset "src/code.py:15" B xs yes yes - "finish loop defect" > "$T/f2.json"
out=$(cd "$S1R" && unset CLAUDE_CODE_SESSION_ID && "$TM" file --json "$T/f2.json" --loop "finish:$BR" 2>&1); rcu=$?
check "$rc1|$rc3|$rcu|$(issues_of)" "5|0|0|3" \
  "  an ended non-clean finish record enforces R16 only for its own session, never later or sessionless callers"
rm -f "$GD/claude/build-review-finish.json"
# 4c. Already-fixed class A blocks (including before a --found 0 round), distant lines and disjoint files never misclassify valid class B edges
cat > "$T/write_clean_rec.py" <<'PY'
import json, sys
from pathlib import Path
gd, br = sys.argv[1], sys.argv[2]
v1 = (
    "src/code.py:12 — [S2] broken config parser\nverdict: WRONG\nclass: A\nevidence: reads stale config map\n\n"
    "src/code.py:40 — [S1] missing timeout fallback in client\nverdict: WRONG\nclass: A\nevidence: blocks forever\n"
)
rec = {"branch": br, "rounds": [
    {"round": 1, "found": 2, "wrong": 2, "fixed": 2, "left": 0, "findings": v1},
    {"round": 2, "found": 0, "wrong": 0, "fixed": 0, "left": 0},
]}
p = Path(gd) / "claude" / "build-review.json"
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(rec))
PY
python3 "$T/write_clean_rec.py" "$GD" "$BR"
python3 "$T/s1_helper.py" make k-clean-same "src/code.py:240" B s yes yes - "unused config note" > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" 2>&1); rca=$?
python3 "$T/s1_helper.py" make k-clean-other "src/untouched.py:88" B s yes yes - "missing timeout fallback" > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" 2>&1); rcb=$?
check "$rca|$rcb|$(issues_of)" "0|0|5" \
  "  already-fixed class A blocks followed by a --found 0 round never refuse unrelated class B filings"
VLEFT=$(printf 'src/code.py:12 — [S2] wrong counter on reload\nverdict: WRONG\nclass: A\nevidence: config counter stays 0\n')
python3 "$T/s1_helper.py" record "$GD" build-review.json "$BR" "$VLEFT"
python3 "$T/s1_helper.py" make k-left-far "src/code.py:240" B s yes yes - "trailing space in banner" > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop left-1 2>&1); rcc=$?
python3 "$T/s1_helper.py" make k-left-disjoint "src/untouched.py:88" B s yes yes - "wrong counter on reload" > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop left-1 2>&1); rcd=$?
python3 "$T/s1_helper.py" make k-left-line "src/code.py:12" B s yes yes - "reworded counter edge" > "$T/f.json"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop left-1 2>&1); rce=$?
check "$rcc|$rcd|$rce|$(issues_of)" "0|0|5|7" \
  "  an active class A block leaves distant or other-file class B edges alone while still refusing a same-line downgrade"
rm -f "$GD/claude/build-review.json"

# 4d. The record's class, judged in memory (build fix round 1): a fileless Where: is pathless, a round that left nothing
# (its verifier refuted or lowered every item) or a cap's gated fix covers what came before, and nearness alone never matches
cat > "$T/rc4d.py" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
import todo_gate as g
TR = {"src/code.py", "src/untouched.py", "modules/wharf/bin/todo-md"}
A12 = "src/code.py:12 — [S2] wrong counter on reload\nverdict: WRONG\nclass: A\nevidence: counter stays 0\n"
OKB = "src/code.py:30 — [S2] maybe a leak\nverdict: OK-BUT\nclass: B\nevidence: intended\n"
def rc(rounds, where, finding, **rec):
    r = {"branch": "b", "rounds": rounds}
    r.update(rec)
    return g.record_class_of(r, {"where": where, "finding": finding, "class": "B"}, TR, ())
out = []
# a fileless Where: (prose, a function, a command) reaches the pathless claim match
live = [{"round": 1, "found": 1, "wrong": 1, "fixed": 0, "left": 1,
         "findings": "src/untouched.py:8 — [S2] broken timeout fallback in client\nverdict: WRONG\nclass: A\nevidence: hangs\n"}]
out.append(rc(live, "client timeout fallback (line 8)", "broken timeout fallback in client"))
cfg = [{"round": 1, "found": 1, "wrong": 1, "fixed": 0, "left": 1,
        "findings": "src/code.py:12 — [S2] broken config parser on reload\nverdict: WRONG\nclass: A\nevidence: stale\n"}]
out.append(",".join(str(rc(cfg, w, "broken config parser on reload")) for w in ("config_parser()", "the config parser", "todo-md limit")))
# a round that left its item keeps it after a refuted clean round, yet a filing sharing no word with it is another defect
left1 = {"round": 1, "found": 1, "wrong": 1, "fixed": 0, "left": 1, "findings": A12}
refuted = {"round": 2, "found": 0, "wrong": 0, "fixed": 0, "left": 0, "findings": OKB}
out.append(rc([left1, refuted], "src/code.py:14", "log line omits unit"))
# /finish's gated fix-and-review: the narrow round records --fixed 0, the fix rides on the cap action
narrow = {"round": 2, "found": 1, "wrong": 1, "fixed": 0, "left": 1, "findings": A12, "narrow": True}
cap = {"round": 2, "action": "fix-and-review", "fix": {"from": "a", "to": "b"}}
out.append(rc([left1, narrow], "src/code.py:14", "log line omits unit", cap_action=cap, outcome="clean"))
# an S3 fixed in passing, then a --found 0 round; and a mixed round (one fixed, one left): nearness alone matches nothing
s3 = {"round": 1, "found": 0, "wrong": 1, "fixed": 0, "left": 0,
      "findings": "src/code.py:12 — [S3] wrong counter on reload\nverdict: WRONG\nclass: A\nevidence: counter stays 0\n"}
out.append(rc([s3, {"round": 2, "found": 0, "fixed": 0, "left": 0}], "src/code.py:14", "log line omits unit"))
mixed = {"round": 1, "found": 2, "wrong": 2, "fixed": 1, "left": 1, "findings": A12 + "\n"
         "src/untouched.py:8 — [S2] broken fallback\nverdict: WRONG\nclass: A\nevidence: returns None\n"}
out.append(rc([mixed], "src/code.py:14", "log line omits unit"))
# while a class A block stands, its own claim still matches: R16 holds
out.append(rc([mixed], "src/untouched.py:8", "broken fallback") + rc([left1], "src/code.py:12", "reworded counter edge"))
# a dotted or slashed token no repo file is or ends with names no path (a method, a module call, a pair, a version)
out.append(",".join(str(rc(live, w, "broken timeout fallback in client")) for w in (
    "`client.fetch()` timeout fallback", "requests.get in the client", "the client's read/write timeout", "since 3.13")))
dotted = [{"round": 1, "found": 1, "wrong": 1, "fixed": 0, "left": 1,
           "findings": "`client.fetch()` — [S2] broken timeout fallback in client\nverdict: WRONG\nclass: A\nevidence: hangs\n"}]
out.append(rc(dotted, "src/untouched.py:8", "broken timeout fallback in client"))
# a file the repo does not track (deleted, another repo's) is a path still: another file's block never matches it
out.append(str(rc(cfg, "src/gone_file.py:12", "broken config parser on reload")) + "," + str(rc(
    [{"round": 1, "found": 1, "wrong": 1, "fixed": 0, "left": 1, "findings": "~acct-a/projects/other/bin/lander:40 — [S2] "
      "lander drops the pin\nverdict: WRONG\nclass: A\nevidence: pin gone\n"}],
    "~acct-a/projects/other/bin/lander:40", "the lander loses its pin")))
# GitHub's rate limit answers 403 too: on the REST road its message is in the reply, never in WHY
out.append(",".join(str(g._refused_for_good(*x)) for x in (
    (403, "HTTP 403", {"message": "You have exceeded a secondary rate limit"}), (403, "HTTP 403", None),
    (401, "HTTP 401", None), (403, "HTTP 403", {"message": "Resource not accessible by integration"}),
    (0, "gh: Resource not accessible by integration (HTTP 403)", None), (0, "gh: Server Error (HTTP 502)", None))))
# a far line in the same file sharing a few ordinary words is another defect
far = [{"round": 1, "found": 1, "wrong": 1, "fixed": 0, "left": 1, "findings": "src/code.py:2050 — [S2] the drain records "
        "telemetry before the issue is created, so a failed create counts twice\nverdict: WRONG\nclass: A\nevidence: x\n"}]
out.append(rc(far, "src/code.py:300", "the issue count is wrong when the drain runs twice"))
# build fix round 2: a side with no line meets the strict bar too (a lineless far pair, a fixed A beside a left B),
# while the same defect reworded still matches
fixed_a = {"round": 1, "found": 2, "wrong": 2, "fixed": 1, "left": 1, "findings":
           "src/code.py:12 — [S2] drain drops the comment marker\nverdict: WRONG\nclass: A\nevidence: x\n\n"
           "src/code.py:80 — [S2] label lost\nverdict: WRONG\nclass: B\nevidence: y\n"}
out.append(",".join(str(x) for x in (
    rc(far, "src/code.py (file_job)", "the issue count is wrong when the drain runs twice"),
    rc(far, "src/code.py", "the issue title loses its key when the drain runs"),
    rc([fixed_a], "src/code.py (drain)", "drain counts the comment twice"),
    rc([left1], "src/code.py", "the counter is wrong on reload"),
    rc([dict(fixed_a, fixed=0, left=2)], "src/code.py (drain)", "the drain forgets the comment marker when a create fails twice"),
    rc(far, "src/code.py (drain)", "a failed create double-counts the drain's telemetry"))))
# a round that left its item keeps it after a clean round: the loop files what it left, and R16 still reads its class
out.append(str(rc([left1, {"round": 2, "found": 0, "fixed": 0, "left": 0}], "src/code.py:12", "wrong counter on reload")))
# a bug a person closed as completed or duplicate since it expired is no Seen again candidate
NOW = 1797000000
exp = {"state": "closed", "labels": [{"name": "bug"}, {"name": "expired"}], "closed_at": "2026-12-10T00:00:00Z"}
out.append(",".join(str(g.is_recent_expired(dict(exp, state_reason=r), NOW)) for r in ("not_planned", "completed", "duplicate")))
# a root file the Where mentions in passing is not the finding's own; one the Where starts with is
CH = {"TODO.md", "src/code.py"}
out.append(";".join(",".join(g.matched_branch_paths(w, CH, TR | CH, ())) for w in (
    "modules/x/bin/y:40 (writes a TODO.md line)", "TODO.md:12", "src/code.py:3 and TODO.md", "stale id (TODO.md:12)")))
print("|".join(str(x) for x in out))
PY
check "$(python3 "$T/rc4d.py" "$B/../lib")" "A|A,A,A|None|None|None|None|AA|A,A,A,A|A|None,A|False,False,False,True,True,False|None|None,None,None,A,A,A|A|True,False,False|;TODO.md;src/code.py;TODO.md" \
  "  a fileless Where: is pathless; a left block stands past a clean round; a lineless pair meets its own bar; nearness alone never matches"

# 4f. Build fix round 3: a near line takes three shared words, a finding's own block at its very line wins from any round,
# an empty verifier claim quotes nothing, a root file named in passing before the real path is not the place, and only
# a label add refused for good drops `expired` (keeping `latent`); one a retry may pass keeps it for the retry
cat > "$T/rc4f.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import todo_gate as g
TR = {"modules/wharf/bin/todo-md", "src/a.py", "TODO.md"}
def rc(rounds, where, finding):
    return g.record_class_of({"branch": "b", "rounds": rounds}, {"where": where, "finding": finding, "class": "B"}, TR, ())
A79 = ("modules/wharf/bin/todo-md:2279 — [S2] file_job attaches deferred telemetry to already-recorded Seen again "
       "operations when key_hits returns None\nverdict: WRONG\nclass: A\nevidence: x\n")
left_a = {"round": 2, "found": 1, "wrong": 1, "fixed": 0, "left": 1, "findings": A79}
out = []
out.append(",".join(str(rc([dict(left_a, round=1)], w, t)) for w, t in (
    ("modules/wharf/bin/todo-md:2283", "a Seen again comment's Not here line is not quoted"),
    ("modules/wharf/bin/todo-md:2281", "telemetry attached twice for a Seen again after key_hits fails"))))
B83 = ("modules/wharf/bin/todo-md:2283 — [S3] the Seen again telemetry note is not quoted\nverdict: WRONG\nclass: B\n"
       "evidence: y\n")
own_b = {"round": 1, "found": 0, "wrong": 0, "fixed": 0, "left": 0, "findings": B83}
out.append(rc([own_b, left_a], "modules/wharf/bin/todo-md:2283", "the Seen again telemetry note is not quoted"))
out.append(str(rc([{"round": 1, "found": 1, "wrong": 1, "fixed": 0, "left": 1,
                    "findings": "src/a.py:12 — [S2]\nverdict: WRONG\nclass: A\nevidence: x\n"}],
                  "src/a.py:12", "unrelated typo in the usage text")))
out.append(",".join(g.matched_branch_paths("writes a TODO.md line, bin/todo-md:120", {"TODO.md"}, TR, ())) or "-")
class Api:
    def __init__(self):
        self.calls = []
    def gh_api(self, method, path, body=None):
        self.calls.append(method)
        return (422, {"message": "Validation Failed"}, "HTTP 422") if method == "POST" else (200, {}, None)
api = Api()
ok, _why, good = g.restore_seen_state(api, "o/r", 5, {"state": "closed", "labels": [{"name": "expired"}, {"name": "latent"}]}, "held")
out.append("%s,%s,%s" % (ok, good, "+".join(api.calls)))
# an add a retry may pass (a 502) keeps `expired`, so the retry reads the bug's own state again
class Flaky(Api):
    def gh_api(self, method, path, body=None):
        self.calls.append(method)
        return (502, None, "HTTP 502") if method == "POST" else (200, {}, None)
api = Flaky()
ok, _why, good = g.restore_seen_state(api, "o/r", 5, {"state": "closed", "labels": [{"name": "expired"}, {"name": "latent"}]}, "held")
out.append("%s,%s,%s" % (ok, good, "+".join(api.calls)))
print("|".join(out))
PY
check "$(python3 "$T/rc4f.py" "$B/../lib")" "None,A|B|None|-|False,True,PATCH+POST+DELETE|False,False,PATCH+POST" \
  "  a near line takes three shared words; a finding's own block wins from any round; only a refused-for-good add drops expired"

# 4h. A label line above a verifier's head is no head; a range or a list of lines counts whole; `path:function` is its path
cat > "$T/rc4h.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import todo_gate as g
TR = {"src/a.py", "src/b.py"}
def rc(text, where, finding):
    return g.record_class_of({"branch": "b", "rounds": [{"round": 1, "found": 1, "wrong": 1, "fixed": 0, "left": 1, "findings": text}]},
                             {"where": where, "finding": finding, "class": "B"}, TR, ())
A12 = "src/a.py:12 — [S2] wrong counter on reload\nverdict: WRONG\nclass: A\nevidence: x\n"
print(",".join(str(rc(label + "\n" + A12, "src/a.py:12", "wrong counter on reload"))
               for label in ("Item 1", "## Item 1", "**Finding 2.**", "## 7")))
two = "## 1\n" + A12 + "\n## 2\nsrc/b.py:3 — [S2] label lost\nverdict: WRONG\nclass: B\nevidence: y\n"
# a head parted over two lines, its place and its tag, in either order, under a label or not
def parts(*ls):
    return "\n".join(ls) + "\nverdict: WRONG\nclass: A\nevidence: x\n"
print(",".join(str(rc(t, "src/a.py:12", "wrong counter on reload")) for t in (
    parts("src/a.py:12", "— [S2] wrong counter on reload"), parts("src/a.py:12 —", "[S2] wrong counter on reload"),
    parts("Item 1", "src/a.py:12", "[S2] wrong counter on reload"), parts("[S2]", "src/a.py:12 — wrong counter on reload"))))
print([b["sev"] for t in (parts("src/a.py:12", "[S3] a nit"), parts("src/a.py:12", "[S3] was a nit; raised to S1"))
       for b in g.parse_verifier_blocks(t, (), TR)])
print([(b["paths"], b["cls"]) for b in g.parse_verifier_blocks(two, (), TR)])
A150 = ("src/a.py:150 — [S2] the retry loop drops the queued entry when its lock file is torn\nverdict: WRONG\n"
        "class: A\nevidence: x\n")
worn = "a torn lock makes the retry forget entry"
print(",".join(str(rc(A150, w, worn)) for w in ("src/a.py:100-180", "src/a.py:10,150", "src/a.py#L100-L180", "src/a.py:1-90",
                                                 "src/a.py:load", "src/a.py::load")))
# a lone tag above a line of only dashes is no head, and stops nothing
print(rc(parts("[S2]", "- - -"), "src/a.py:12", "wrong counter on reload"))
# a wide range holding the block's line takes the near bar: one word in common is another defect
print(rc(A150, "src/a.py:100-180", "the queued label is lost"))
print([sorted(g.line_numbers(t)) for t in ("a.py:10,12-14", "https://x.test:80/a:9", "a.py:1-5000", "a.py:12 at 3")])
PY
check "$(python3 "$T/rc4h.py" "$B/../lib")" "A,A,A,A
A,A,A,A
['S3', '']
[(['src/a.py'], 'A'), (['src/b.py'], 'B')]
A,A,A,None,A,A
None
None
[[10, 12, 13, 14], [], [], [12]]" \
  "  a label line above a head is passed over; ranges, lists and \`path:function\` name their lines and file"

# 4g. Expired closes take only the candidate slots the open bugs leave (build fix round 3)
cat > "$T/rc4g.py" <<'PY'
import datetime as dt, sys
from importlib import machinery, util
sys.dont_write_bytecode = True
ld = machinery.SourceFileLoader("tm_cands", sys.argv[1]); tm = util.module_from_spec(util.spec_from_loader(ld.name, ld))
ld.exec_module(tm)
now = dt.datetime.now(dt.timezone.utc)
def bug(n, title, state, exp=False):
    it = {"number": n, "title": title, "state": state, "labels": [{"name": "bug"}] + ([{"name": "expired"}] if exp else []),
          "body": "Repo: rk\nWhere: modules/x.py:1\n\nx", "repository_url": "https://api.github.com/repos/o/log"}
    if exp:
        it.update(closed_at=(now - dt.timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ"), state_reason="not_planned")
    return it
openb = [bug(12, "rk: parser drops trailing", "open")]
expd = [bug(n, "rk: parser drops trailing whitespace silently", "closed", True) for n in range(40, 50)]
class A:
    def issue_pages(self, dest, q):
        return (openb, None) if "state=open" in q else (expd, None)
    def gh_api(self, m, path):
        return 200, {"items": list(openb), "incomplete_results": False}, None
take, _note = tm.same_candidates(A(), "o/log", "rk", {"where": "modules/x.py:3", "finding": "parser drops trailing whitespace silently"})
print(12 in [it["number"] for it in take], len(take))
# twelve weak open title hits on another file leave a slot for the exact expired duplicate
openb = [dict(bug(n, "rk: cache/entry handling %d" % n, "open"), body="Repo: rk\nWhere: modules/y.py:1\n\nx")
         for n in range(100, 112)]
expd = [bug(90, "rk: stale cache entries survive reload", "closed", True)]
tm._OPEN_BUGS.clear(); tm._EXPIRED_BUGS.clear()
class Busy(A):
    def gh_api(self, m, path):
        return 200, {"items": list(openb) if "is%3Aopen" in path else list(expd), "incomplete_results": False}, None
take, _note = tm.same_candidates(Busy(), "o/log", "rk", {"where": "modules/x.py:3", "finding": "stale cache entries survive reload"})
print(90 in [it["number"] for it in take], len(take))
PY
check "$(python3 "$T/rc4g.py" "$B/todo-md")" "True 10
True 10" \
  "  ten newer expired closes leave the open duplicate among the judge's candidates; a busy repo leaves the expired one"

# 4e. A branch forked from a local main ahead of origin's (`/finish --local`) owns only what it changed since that fork
cat > "$T/rc4e.py" <<'PY'
import os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import todo_gate as g
T = os.path.realpath(sys.argv[2])   # git prints a worktree's resolved path; a Mac's TMPDIR is under a link
def sh(*a, cwd=None):
    return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
O, R = os.path.join(T, "lm-origin.git"), os.path.join(T, "lm-repo")
sh("git", "init", "-q", "--bare", O)
sh("git", "init", "-q", R)
os.makedirs(os.path.join(R, "src"))
for n in ("x.py", "y.py"):
    open(os.path.join(R, "src", n), "w").write("a = 1\n")
sh("git", "add", "-A", cwd=R); sh("git", "commit", "-qm", "base", cwd=R)
sh("git", "remote", "add", "origin", O, cwd=R); sh("git", "push", "-q", "origin", "main", cwd=R); sh("git", "fetch", "-q", "origin", cwd=R)
open(os.path.join(R, "src", "x.py"), "a").write("b = 2\n"); sh("git", "commit", "-qam", "X landed locally", cwd=R)
sh("git", "checkout", "-qb", "claude/h/y", cwd=R)
open(os.path.join(R, "src", "y.py"), "a").write("c = 3\n"); sh("git", "commit", "-qam", "Y's own change", cwd=R)
class C:
    @staticmethod
    def git_checkout(p):
        return R
print(",".join(sorted(g.branch_context(C, R, R, "claude/h/y", cwd=R)["changed"])))
# the loop's branch comes before the cwd's: run from worktree X for loop Y, the call judges Y
sh("git", "checkout", "-q", "main", cwd=R)
X = os.path.join(T, "lm-x")
sh("git", "worktree", "add", "-q", X, "-b", "claude/h/x", cwd=R)
open(os.path.join(X, "src", "x.py"), "a").write("d = 4\n"); sh("git", "commit", "-qam", "X's own change", cwd=X)
ctx = g.branch_context(C, R, R, "claude/h/y", cwd=X)
print("%s:%s" % (ctx["branch"], ",".join(sorted(ctx["changed"]))))
# <repo> on another branch, a worktree or the main checkout: still the loop's; a loop id no branch has: <repo>'s own
sh("git", "worktree", "add", "-q", os.path.join(T, "lm-y"), "claude/h/y", cwd=R)
print(";".join("%s:%s" % (c["branch"], ",".join(sorted(c["changed"]))) for c in (
    g.branch_context(C, X, R, "claude/h/y", cwd=X), g.branch_context(C, X, R, "round-1", cwd=X))))
# a loop whose branch is gone is judged on none; a new file not yet added is the branch's change too
print([g.branch_context(C, X, R, l, cwd=X)["branch"] for l in ("claude/h/gone", "finish:claude/h/gone")])
open(os.path.join(X, "src", "new.py"), "w").write("n = 1\n")
print(",".join(sorted(g.branch_context(C, X, R, None, cwd=X)["changed"])))
os.remove(os.path.join(X, "src", "new.py"))
# a worktree whose path ends in a space keeps it
SP = os.path.join(T, "lm-sp ")
sh("git", "worktree", "add", "-q", SP, "-b", "claude/h/sp", cwd=R)
print(g._worktree_for_branch(R, "claude/h/sp") == SP)
PY
check "$(python3 "$T/rc4e.py" "$B/../lib" "$T")" "src/y.py
claude/h/y:src/y.py
claude/h/y:src/y.py;claude/h/x:src/x.py
[None, None]
src/new.py,src/x.py
True" \
  "  a branch forked from a local main ahead of origin's owns only its own files; the loop's branch beats the cwd's"

# 5. Labels at the create: latent for class B; held for class A size m/l, Auto: no, or not reversible
gh_reset
python3 "$T/s1_helper.py" make k-b "src/untouched.py:1" B xs yes yes > "$T/lb1.json"
python3 "$T/s1_helper.py" make k-am "src/code.py:1" A m yes yes > "$T/lb2.json"
python3 "$T/s1_helper.py" make k-al "src/code.py:2" A l yes yes > "$T/lb3.json"
python3 "$T/s1_helper.py" make k-ano "src/code.py:3" A s "no — live host" yes > "$T/lb4.json"
python3 "$T/s1_helper.py" make k-arev "src/code.py:4" A xs yes unknown > "$T/lb5.json"
python3 "$T/s1_helper.py" make k-alive "src/untouched.py:2" A xs yes yes > "$T/lb6.json"
for jf in "$T/lb1.json" "$T/lb2.json" "$T/lb3.json" "$T/lb4.json" "$T/lb5.json" "$T/lb6.json"; do
  (cd "$S1R" && "$TM" file --json "$jf" >/dev/null)
done
check "$(st24 '[I[str(n)]["labels"] for n in range(1, 7)]')" \
  "[['bug', 'latent'], ['bug', 'held'], ['bug', 'held'], ['bug', 'held'], ['bug', 'held'], ['bug']]" \
  "labels at create: class B latent; class A m/l, Auto: no, or Reversible != yes held; small takeable class A live"

# 6. Drain of a judged entry (both bug-* and deferred df-*): sends and never judges again, even after worktree removal
gh_reset ', "fail_create": 2'
git -C "$S1R" worktree add -q "$T/s1-wt" -b "claude/host-a/2026-12-18-s1-wt" 2>/dev/null
printf 'wt = 1\n' >> "$T/s1-wt/src/code.py"
git -C "$T/s1-wt" commit -qam "wt edit"
python3 - "$T/s1_helper.py" > "$T/wt_batch.json" <<'PY'
import json, subprocess, sys
h = sys.argv[1]
f1 = json.loads(subprocess.check_output([sys.executable, h, "make", "k-wt-nh", "src/code.py:5", "A", "s", "yes", "yes", "brief"]))
f2 = json.loads(subprocess.check_output([sys.executable, h, "make", "k-wt-b", "src/code.py:6", "B", "s", "yes", "yes"]))
print(json.dumps([f1, f2]))
PY
(cd "$T/s1-wt" && "$TM" file --json "$T/wt_batch.json" >/dev/null); rc=$?
check "$rc|$(issues_of)|$(nbug)" "0|0|2" "two judged entries wait in the outbox when GitHub refuses creates"
git -C "$S1R" worktree remove --force "$T/s1-wt"
out=$(cd "$S1R" && "$TM" drain); rc=$?
check "$rc|$(issues_of)|$(st24 '[I["1"]["labels"], I["2"]["labels"], "Not here: brief" in I["1"]["body"]]')" \
  "0|2|[['bug'], ['bug', 'latent'], True]" \
  "  drain sends the judged entries with their labels and Not here line after the worktree is gone, never judging again"

gh_reset; mkdir -p "$T/outbox"
git -C "$S1R" worktree add -q "$T/s1-wt2" -b "claude/host-a/2026-12-18-s1-wt2" 2>/dev/null
printf 'wt2 = 1\n' >> "$T/s1-wt2/src/code.py"
git -C "$T/s1-wt2" commit -qam "wt2 edit"
hold_lock 4
(cd "$T/s1-wt2" && REGATTA_BUG_LOCK_WAIT=1 "$TM" file --json "$T/wt_batch.json" >/dev/null); rc=$?
wait $lk
git -C "$S1R" worktree remove --force "$T/s1-wt2"
out=$(cd "$S1R" && "$TM" drain); drc=$?
sum_wt=$(python3 "$T/s1_helper.py" summary "$B/../lib" s1repo)
check "$rc|$drc|$(issues_of)|$(python3 -c 'import json,sys; s=json.loads(sys.argv[1]); print(s["not_here"]["brief"], s["own_diff_b"])' "$sum_wt")" \
  "3|0|2|1 1" \
  "  a deferred df-* entry drained after its worktree is gone keeps its pre-judged labels and own-diff/not_here counts"

# 7. The filing record: not_here by reason, own-diff class B, overflow comment-left findings, and exit-5 refusals
gh_reset
mkdir -p "$(cfg_own wharf)"; echo 2 > "$(cfg_own wharf/bug-file-max)"
python3 - "$T/s1_helper.py" > "$T/rec_batch.json" <<'PY'
import json, subprocess, sys
h = sys.argv[1]
mk = lambda *a: json.loads(subprocess.check_output([sys.executable, h, "make", *a]))
print(json.dumps([
    mk("r-host", "src/code.py:1", "A", "s", "yes", "yes", "host mac-a"),
    mk("r-land", "src/code.py:2", "A", "s", "yes", "yes", "landed"),
    mk("r-b-own", "src/code.py:3", "B", "s", "yes", "yes"),
    mk("r-b-out", "src/untouched.py:3", "B", "s", "yes", "yes"),
    mk("r-brief", "src/code.py:4", "A", "m", "yes", "yes", "brief"),
]))
PY
out=$(cd "$S1R" && "$TM" file --json "$T/rec_batch.json" --loop "$BR"); rc=$?
# re-run the same batch in the same loop to verify counts are not duplicated
(cd "$S1R" && "$TM" file --json "$T/rec_batch.json" --loop "$BR" >/dev/null)
python3 "$T/s1_helper.py" make r-refuse "src/code.py:9" A xs yes yes > "$T/f.json"
(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" >/dev/null 2>&1); rrc=$?
sum_rec=$(python3 "$T/s1_helper.py" summary "$B/../lib" s1repo)
check "$rc|$rrc|$(python3 -c 'import json,sys; s=json.loads(sys.argv[1]); print(s["not_here"]["host"], s["not_here"]["landed"], s["not_here"]["brief"], s["own_diff_b"], s["comment_left"], len(s["refusals"]), s["refusals"][0]["key"], s["refusals"][0]["path"])' "$sum_rec")" \
  "0|5|1 1 1 1 3 1 r-refuse src/code.py" \
  "filing record counts not_here by reason, own-diff class B (ignoring outside-diff B), comment-left findings and exit-5 refusals once"
rm -f "$(cfg_own wharf/bug-file-max)"
# 7b. No --loop retries and failed key searches never double-count or pre-count unfiled findings
gh_reset
mkdir -p "$(cfg_own wharf)"; echo 3 > "$(cfg_own wharf/bug-file-max)"
python3 - "$T/s1_helper.py" > "$T/noloop_batch.json" <<'PY'
import json, subprocess, sys
h = sys.argv[1]
mk = lambda *a: json.loads(subprocess.check_output([sys.executable, h, "make", *a]))
print(json.dumps([mk("nl-%d" % i, "src/code.py:%d" % i, "B", "s", "yes", "yes") for i in (1, 2, 3, 4)]))
PY
(cd "$S1R" && "$TM" file --json "$T/noloop_batch.json" >/dev/null); nl1=$?
(cd "$S1R" && "$TM" file --json "$T/noloop_batch.json" >/dev/null); nl2=$?
sum_nl=$(python3 "$T/s1_helper.py" summary "$B/../lib" s1repo)
check "$nl1|$nl2|$(python3 -c 'import json,sys; s=json.loads(sys.argv[1]); print(s["own_diff_b"], s["comment_left"])' "$sum_nl")" \
  "0|0|4 1" \
  "  retrying a 4-item own-diff class B batch without --loop does not double-count own_diff_b or comment_left"
rm -f "$(cfg_own wharf/bug-file-max)"
gh_reset ', "fail_search": 1'
python3 "$T/s1_helper.py" make nl-wait "src/code.py:9" B s yes yes > "$T/f.json"
(cd "$S1R" && "$TM" file --json "$T/f.json" >/dev/null); wrc=$?
sum_w0=$(python3 "$T/s1_helper.py" summary "$B/../lib" s1repo)
(cd "$S1R" && "$TM" drain >/dev/null); wdrc=$?
(cd "$S1R" && "$TM" file --json "$T/f.json" >/dev/null); wrc2=$?
sum_w1=$(python3 "$T/s1_helper.py" summary "$B/../lib" s1repo)
gh_reset ', "fail_search": 1'
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 s1repo "src/untouched.py:1" "taken key" A s yes yes open 1 ""
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["synthetic/logbook"]["issues"]["1"]["title"]="s1repo: taken [nl-col]"; json.dump(d,open(sys.argv[1],"w"))' "$T/gh.json"
python3 "$T/s1_helper.py" make nl-col "src/code.py:11" B s yes yes > "$T/f.json"
(cd "$S1R" && "$TM" file --json "$T/f.json" >/dev/null); crc=$?
(cd "$S1R" && "$TM" drain >/dev/null); cdrc=$?
sum_w2=$(python3 "$T/s1_helper.py" summary "$B/../lib" s1repo)
check "$wrc|$wdrc|$wrc2|$crc|$cdrc|$(python3 -c 'import json,sys; a,b,c=[json.loads(x)["own_diff_b"] for x in sys.argv[1:4]]; print(a,b,c)' "$sum_w0" "$sum_w1" "$sum_w2")" \
  "0|0|0|0|3|0 1 0" \
  "  an untried finding waiting on key_hits logs own_diff_b only once drain clears its key, and 0 on a key collision"

# 7c. A finding its loop filed is never judged again, though a fix since touched its file; a drain whose telemetry row does
# not write leaves the key uncounted; a confidential repo's rows stay in its own git dir
gh_reset
python3 "$T/s1_helper.py" make rs-one "src/later.py:1" A s yes yes > "$T/f.json"
(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" >/dev/null); rs1=$?
printf 'l = 1\n' > "$S1R/src/later.py"; git -C "$S1R" add -A; git -C "$S1R" commit -qm "a fix touches it"
out=$(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" 2>&1); rs2=$?
check "$rs1|$rs2|$(issues_of)" "0|0|1" "a finding the loop filed is not refused when a later commit of the loop touches its file"
has "$out" "filed already this loop: [rs-one]" "  answered from the loop's record"
git -C "$S1R" reset -q --hard HEAD~1
gh_reset ', "fail_search": 1'
python3 "$T/s1_helper.py" make nw-one "src/code.py:9" B s yes yes > "$T/f.json"
(cd "$S1R" && "$TM" file --json "$T/f.json" --loop "$BR" >/dev/null)
mkdir "$T/filings-dir"
out=$(cd "$S1R" && REGATTA_BUG_FILINGS="$T/filings-dir" "$TM" drain 2>&1)
check "$(issues_of)|$(grep -l nw-one "$H/.local/state/regatta/bug-loops"/*.json | xargs python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("counted"))')" \
  "1|None" "a drained filing whose telemetry row does not write is filed, its key left uncounted"
has "$out" "did not write" "  said"
rmdir "$T/filings-dir"
gh_reset
git -C "$P/sec" checkout -qb claude/h/hidden && mkdir -p "$P/sec/src" && printf 'x = 1\n' > "$P/sec/src/code.py"
git -C "$P/sec" add -A; git -C "$P/sec" commit -qm "hidden work"
python3 "$T/s1_helper.py" make k-hidden "src/code.py:1" A s yes yes > "$T/f.json"
(cd "$P/sec" && "$TM" file --json "$T/f.json" >/dev/null 2>&1); rc=$?
check "$rc|$([ -e "$H/.local/state/regatta/bug-filings.jsonl" ] && echo shared)|$(grep -c k-hidden "$P/sec/.git/claude/bug-filings.jsonl")" "5||1" \
  "a confidential repo's refusal is recorded in its own git dir, never in the host's shared file"

# 8. Seen again state restoration and 30-day expired search (R9)
unset GATE_TODO_SAME_PROVIDER
# 8a. An expired takeable class A bug (closed 10 days ago, with expired and latent) reopens and goes live
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" A s yes yes closed 10 "latent,expired"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-reopen-live "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'I["1"]["state"]')|$(st24 'I["1"]["labels"]')|$(st24 'len(I["1"]["comments"])')" \
  "0|1|open|['bug']|1" \
  "Seen again on an expired takeable class A bug reopens it and puts it back live (expired and latent removed)"
# 8b. An open latent takeable class A bug (moved by the valve) goes back live on Seen again
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" A xs yes yes open 12 "latent"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-valve-live "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'I["1"]["state"]')|$(st24 'I["1"]["labels"]')" "0|open|['bug']" \
  "  an open takeable class A bug that the valve made latent goes back live on Seen again"
# 8c. A class B Seen again stays latent, clock reset (both open latent and closed expired)
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" B s yes yes open 12 "latent"
old_up=$(st24 'I["1"]["updated_at"]')
echo '{"1": "same"}' > "$T/judge.json"
python3 "$T/s1_helper.py" make k-b-seen "bin/cache.py:40" B s yes yes - "stale entries survive a reload" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'I["1"]["state"]')|$(st24 'I["1"]["labels"]')|$(st24 'I["1"]["updated_at"] > "'"$old_up"'" and "Seen: 20" in I["1"]["comments"][0]["body"]')" \
  "0|open|['bug', 'latent']|True" \
  "  a class B Seen again stays latent with its clock reset (updated_at advanced and Seen timestamp recorded)"
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/other.py:5" "stale entries reload" B s yes yes closed 8 "expired"
echo '{"1": "same"}' > "$T/judge.json"
python3 "$T/s1_helper.py" make k-b-exp "bin/cache.py:40" B s yes yes - "stale entries survive a reload" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'I["1"]["state"]')|$(st24 'I["1"]["labels"]')" "0|open|['bug', 'latent']" \
  "  an expired class B bug found by the widened title search reopens into latent, clock reset"
# 8d. An expired held bug seen again comes back held (both by m/l head and by existing held label)
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" A m yes yes closed 20 "expired"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-held-exp "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'I["1"]["state"]')|$(st24 'I["1"]["labels"]')" "0|open|['bug', 'held']" \
  "  an expired held bug (size m) seen again reopens and comes back held, never live"
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" A s yes yes closed 15 "held,expired"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-desk-held "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'I["1"]["state"]')|$(st24 'I["1"]["labels"]')" "0|open|['bug', 'held']" \
  "  an expired bug carrying the desk's held label comes back held even when its head is size s"
# 8e. Expired past 30 days is ignored; a transient PATCH failure during restore finishes cleanly on drain
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" A s yes yes closed 40 "expired"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-old-exp "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'len(I)')|$(st24 'I["1"]["state"]')|$(wc -c < "$T/judge.log" | tr -d ' ')" "0|2|closed|0" \
  "  an expired close older than 30 days is outside the widened search: filed as a new issue"
s24 ', "fail_patch_issue": 1'
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" A s yes yes closed 5 "latent,expired"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-patch-retry "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'I["1"]["state"]')|$(st24 'len(I["1"]["comments"])')|$(outbox24 bug)" "0|closed|1|1" \
  "  a failed reopen PATCH leaves the entry in the outbox after posting the comment once"
out=$(cd "$P/open" && "$TM" drain); drc=$?
check "$drc|$(st24 'I["1"]["state"]')|$(st24 'I["1"]["labels"]')|$(st24 'len(I["1"]["comments"])')|$(outbox24 bug)" \
  "0|open|['bug']|1|0" \
  "  drain finishes reopening and unlabelling without posting a second Seen again comment"
# 8e2. A Seen again posted while its reopen failed: a person who closes the bug as fixed meanwhile keeps it closed, and a
# reopen refused for good (no rights) leaves the state as it is, the entry finished (build review fix round 1)
s24 ', "fail_patch_issue": 1'
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" A s yes yes closed 5 "latent,expired"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-patch-fixed "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
has "$out" "seen again: [k-patch-fixed]" "  a Seen again whose reopen failed reads as posted, its restore waiting"
setst 'i=d["repos"]["synthetic/logbook"]["issues"]["1"]; i["state_reason"]="completed"'
out=$(cd "$P/open" && "$TM" drain); drc=$?
check "$rc|$drc|$(st24 'I["1"]["state"]')|$(st24 'len(I["1"]["comments"])')|$(outbox24 bug)" "0|0|closed|1|0" \
  "  a bug closed as fixed after its Seen again posted stays closed, \`expired\` left on it: the retry never reopens it"
s24 ', "fail_labels": 1'
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" B s yes yes closed 5 "latent,expired"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-held-between "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
setst 'i=d["repos"]["synthetic/logbook"]["issues"]["1"]; i["labels"]=i["labels"]+["held"]'
out=$(cd "$P/open" && "$TM" drain); drc=$?
check "$rc|$drc|$(st24 'I["1"]["state"]')|$(st24 'sorted(I["1"]["labels"])')|$(outbox24 bug)" "0|0|open|['bug', 'held']|0" \
  "  a held label added between two drains wins: the retry restores it held, never latent"
s24 ', "fail_patch_issue": 1'
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" B s yes yes closed 5 "latent,expired"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-hand-open "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
setst 'i=d["repos"]["synthetic/logbook"]["issues"]["1"]; i["state"]="open"; i["labels"]=["bug"]'
out=$(cd "$P/open" && "$TM" drain); drc=$?
check "$rc|$drc|$(st24 'I["1"]["state"]')|$(st24 'I["1"]["labels"]')|$(outbox24 bug)" "0|0|open|['bug']|0" \
  "  a bug a person reopened and relabelled between two drains keeps the labels the person set"
# 8e3. A close made after a retry's own read is a person's, and stands: after a reopen whose label add failed, after a
# reopen whose answer was lost (the close's time moved, the reopen never seen to land), and on a bug another entry reopened
person_close='import datetime as dt; i=d["repos"]["synthetic/logbook"]["issues"]["1"]; i.update(state="closed", state_reason="not_planned", closed_at=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))'
for pc in "fail_labels closed latent,expired" "fail_patch_issue closed latent,expired" "fail_labels open expired"; do
  # shellcheck disable=SC2086 # three words, on purpose
  set -- $pc
  s24 ", \"$1\": 1"
  python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" A m yes yes "$2" 5 "$3"
  echo '{"1": "same"}' > "$T/judge.json"
  fnd k-person-close "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
  (cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null); rc=$?
  left=$(outbox24 bug); setst "$person_close"
  (cd "$P/open" && "$TM" drain >/dev/null); drc=$?
  check "$rc|$left|$drc|$(st24 'I["1"]["state"]')|$(st24 'len(I["1"]["comments"])')|$(outbox24 bug)" "0|1|0|closed|1|0" \
    "  a person's not-planned close between two drains stands, \`expired\` still on it ($1, read $2)"
done
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" B s yes yes open 2 "latent"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-rec-expired "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
(cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null); rc1=$?
setst 'i=d["repos"]["synthetic/logbook"]["issues"]["1"]; i["state"]="closed"; i["state_reason"]="not_planned"; i["labels"]=i["labels"]+["expired"]'
(cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null); rc2=$?
check "$rc1|$rc2|$(st24 'I["1"]["state"]')|$(st24 'sorted(I["1"]["labels"])')|$(st24 'len(I["1"]["comments"])')" \
  "0|0|open|['bug', 'latent']|1" \
  "  a recorded re-filing whose bug the desk expired since reopens it latent, with no second comment"
# filed again days later: the comment there takes the new sighting's time, the bug's clock reset, with no second comment
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" B s yes yes open 2 "latent"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-restamp "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
(cd "$P/open" && "$TM" file --json "$T/f.json" --loop RS1 >/dev/null)
setst 'import re; c=d["repos"]["synthetic/logbook"]["issues"]["1"]["comments"][0]; c["body"]=re.sub(r"Seen: 20\S+", "Seen: 2026-01-01T00:00:00Z", c["body"])'
(cd "$P/open" && "$TM" file --json "$T/f.json" --loop RS2 >/dev/null); rc=$?
check "$rc|$(st24 'len(I["1"]["comments"])')|$(st24 '"Seen: 20" in I["1"]["comments"][0]["body"] and "Seen: 2026-01-01" not in I["1"]["comments"][0]["body"]')" \
  "0|1|True" "  a finding filed again in a later loop renews the Seen time in its one comment"
# a bug closed again before the comment ever posted is a person's close too: the finding is filed as an issue of its own
s24 ', "fail_comment": 1'
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" A m yes yes closed 5 "expired"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-unposted "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
(cd "$P/open" && "$TM" file --json "$T/f.json" >/dev/null); setst "$person_close"
(cd "$P/open" && "$TM" drain >/dev/null); (cd "$P/open" && "$TM" drain >/dev/null)
check "$(st24 'I["1"]["state"]')|$(st24 'len(I["1"]["comments"])')|$(st24 'len(I)')|$(outbox24 bug)" "closed|0|2|0" \
  "  a person's close before the comment posted stands, and the finding is filed as its own issue"
# the same key again on a bug closed as expired: its own words reopen it unjudged, other words by the judge's \`same\`;
# a \`different\` keeps the key refused
for how in own same different; do
  s24
  fnd k-return "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
  (cd "$P/open" && "$TM" file --json "$T/f.json" --loop KR1 >/dev/null)
  setst "$person_close; i[\"labels\"]=[\"bug\",\"expired\"]"
  : > "$T/judge.log"
  [ "$how" = own ] || { fnd k-return "a reload leaves old cache rows behind" "bin/other.py:7" > "$T/f.json"; printf '{"1": "%s"}' "$how" > "$T/judge.json"; }
  out=$(cd "$P/open" && "$TM" file --json "$T/f.json" --loop KR2 2>&1); rc=$?
  case $how in different) want="3|closed|0|1"; hasnt "$out" "a new issue" "  a key kept is said once, never as a new issue";; *) want="0|open|1|1";; esac
  check "$rc|$(st24 'I["1"]["state"]')|$(st24 'len(I["1"]["comments"])')|$(st24 'len(I)')" "$want" \
    "  an expired bug's own key found again ($how)"
done
# its own words need no judge: the row off, or a key search that failed (the drain's to send), still reopens it; a
# comment that never posted before a person's close holds the entry for a person, never `filed as` the closed bug
returned() {   # returned <stub keys>: #1 filed as k-return, then closed as expired, the stub told to fail as asked
  s24
  fnd k-return "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
  (cd "$P/open" && "$TM" file --json "$T/f.json" --loop KR1 >/dev/null)
  setst "$person_close; i[\"labels\"]=[\"bug\",\"expired\"]; d.update($1)"
}
returned '{}'
out=$(cd "$P/open" && GATE_TODO_SAME_PROVIDER=off "$TM" file --json "$T/f.json" --loop KR2 2>&1); rc=$?
check "$rc|$(st24 'I["1"]["state"]')|$(st24 'len(I["1"]["comments"])')|$(st24 'len(I)')" "0|open|1|1" \
  "  its own words reopen it with the judge's row off"
returned '{"fail_search": 2}'
(cd "$P/open" && "$TM" file --json "$T/f.json" --loop KR2 >/dev/null 2>&1)
check "$(st24 'I["1"]["state"]')|$(outbox24 bug)" "closed|1" "  two failed key searches leave it waiting"
(cd "$P/open" && "$TM" drain >/dev/null)
check "$(st24 'I["1"]["state"]')|$(st24 'len(I["1"]["comments"])')|$(st24 'len(I)')|$(outbox24 bug)" "open|1|1|0" \
  "  and the drain reopens it, never \`filed as\` a closed bug"
returned '{"fail_comment": 1}'
(cd "$P/open" && "$TM" file --json "$T/f.json" --loop KR2 >/dev/null 2>&1)
setst 'd["repos"]["synthetic/logbook"]["issues"]["1"]["closed_at"]="2026-12-30T00:00:00Z"'
(cd "$P/open" && "$TM" drain >/dev/null); out=$(cd "$P/open" && "$TM" drain 2>&1)
check "$(st24 'I["1"]["state"]')|$(st24 'len(I)')|$(outbox24 bug)" "closed|1|1" \
  "  a person's close before its comment posted holds the entry for a person"
has "$out" "its own bug, closed" "  said"
setst 'd["repos"]["synthetic/logbook"]["issues"]["1"].update(state="open", closed_at=None, state_reason="reopened")'
out=$(cd "$P/open" && "$TM" drain); rc=$?
check "$rc|$(st24 'I["1"]["state"]')|$(st24 'len(I)')|$(outbox24 bug)" "0|open|1|0" \
  "  until that person reopens it: the next drain settles the entry on it"
# another open bug the judge calls the same takes the sighting, though an expired one holds the key
returned '{}'
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 5 open "bin/other.py:7" "old cache rows" A s yes yes open 2 ""
fnd k-return "a reload leaves old cache rows behind" "bin/other.py:7" > "$T/f.json"; echo '{"5": "same"}' > "$T/judge.json"
(cd "$P/open" && "$TM" file --json "$T/f.json" --loop KR2 >/dev/null 2>&1); rc=$?
check "$rc|$(st24 'I["1"]["state"]')|$(st24 'len(I["5"]["comments"])')|$(st24 'len(I)')" "0|closed|1|2" \
  "  a sighting the judge sends to another open bug is posted there, never refused for its key"
# an open latent bug found again by its own words goes back to its state, once it is a day old
for age in 0 3; do
  s24
  fnd k-lat "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
  (cd "$P/open" && "$TM" file --json "$T/f.json" --loop KL1 >/dev/null)
  setst "import datetime as dt; i=d[\"repos\"][\"synthetic/logbook\"][\"issues\"][\"1\"]; i[\"labels\"]=[\"bug\",\"latent\"]; i[\"created_at\"]=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=$age)).strftime(\"%Y-%m-%dT%H:%M:%SZ\")"
  (cd "$P/open" && "$TM" file --json "$T/f.json" --loop KL2 >/dev/null)
  case $age in 0) want="['bug', 'latent']|0";; *) want="['bug']|1";; esac
  check "$(st24 'I["1"]["labels"]')|$(st24 'len(I["1"]["comments"])')" "$want" "  a latent bug's own words again, $age day(s) after it was filed"
done
# so does an open live bug, and a held one (backlog-flow S3: the desk's clocks read it), each in its own state
for own in "bug" "bug,held" "bug,held,ops:auto,ops:failed"; do for age in 0 3; do
  s24
  fnd k-own "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
  (cd "$P/open" && "$TM" file --json "$T/f.json" --loop KO1 >/dev/null)
  setst "import datetime as dt; i=d[\"repos\"][\"synthetic/logbook\"][\"issues\"][\"1\"]; i[\"labels\"]=\"$own\".split(\",\"); i[\"created_at\"]=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=$age)).strftime(\"%Y-%m-%dT%H:%M:%SZ\")"
  out=$(cd "$P/open" && "$TM" file --json "$T/f.json" --loop KO2 2>&1)
  case $age in 0) want=0;; *) want=1;; esac
  check "$(st24 'I["1"]["state"]')|$(st24 '",".join(I["1"]["labels"])')|$(st24 'len(I["1"]["comments"])')|$(st24 'len(I)')" "open|$own|$want|1" \
    "  an open bug ($own) found again by its own words, $age day(s) after it was filed"
done; done
# a failed attempt's bug the desk expired opens again, held; one a run has takes no sighting
for own in "bug,held,ops:auto,ops:failed" "bug,latent,ops:auto"; do
  s24
  fnd k-own "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
  (cd "$P/open" && "$TM" file --json "$T/f.json" --loop KF1 >/dev/null)
  setst "import datetime as dt; t=lambda d:(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=d)).strftime(\"%Y-%m-%dT%H:%M:%SZ\"); i=d[\"repos\"][\"synthetic/logbook\"][\"issues\"][\"1\"]; i.update(state=\"closed\", state_reason=\"not_planned\", labels=\"$own,expired\".split(\",\"), created_at=t(40), closed_at=t(5), updated_at=t(5))"
  (cd "$P/open" && "$TM" file --json "$T/f.json" --loop KF2 >/dev/null 2>&1)
  case $own in (*failed) want="open|$own|1";; (*) want="closed|$own,expired|0";; esac
  check "$(st24 'I["1"]["state"]')|$(st24 '",".join(I["1"]["labels"])')|$(st24 'len(I["1"]["comments"])')" "$want" \
    "  an expired bug ($own) found again by its own words"
done
# a comment GitHub never lets this login edit holds neither the reopen nor the entry
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" B s yes yes open 2 "latent"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-noedit "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
(cd "$P/open" && "$TM" file --json "$T/f.json" --loop NE1 >/dev/null)
setst "$person_close; i[\"labels\"]=[\"bug\",\"latent\",\"expired\"]; d[\"deny_comment_edit\"]=1"
(cd "$P/open" && "$TM" file --json "$T/f.json" --loop NE2 >/dev/null)
check "$(st24 'I["1"]["state"]')|$(st24 'sorted(I["1"]["labels"])')|$(st24 'len(I["1"]["comments"])')|$(outbox24 bug)" \
  "open|['bug', 'latent']|1|1" "  a re-filing whose comment edit answers a bare 403 reopens the bug and is tried again"
python3 - "$T/outbox" <<'PY'
import glob, json, sys
for p in glob.glob(sys.argv[1] + "/*"):
    e = json.load(open(p))
    e["refused_at"] -= 90000
    json.dump(e, open(p, "w"))
PY
out=$(cd "$P/open" && "$TM" drain); rc=$?
check "$rc|$(outbox24 bug)" "0|0" "  and let go once that has lasted a day"
has "$out" "keeps its old time" "  said"
# the same 403 lifted, a rate limit's: the drain moves the time. A latent bug's own words, no record on this host, too
for own in 0 1; do
  s24
  python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" B s yes yes open 2 "latent"
  echo '{"1": "same"}' > "$T/judge.json"
  fnd k-rate "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
  if [ "$own" = 1 ]; then
    setst 'd["repos"]["synthetic/logbook"]["issues"].pop("1")'
    (cd "$P/open" && "$TM" file --json "$T/f.json" --loop RL0 >/dev/null)
    setst 'import datetime as dt; [i.update(labels=["bug","latent"], created_at=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")) for i in d["repos"]["synthetic/logbook"]["issues"].values()]'
  fi
  (cd "$P/open" && "$TM" file --json "$T/f.json" --loop RL1 >/dev/null)
  [ "$own" = 0 ] || rm -rf "$H/.local/state/regatta/bug-seen"
  setst 'import re; d["deny_comment_edit"]=1; [i.update(labels=["bug","latent"]) for i in d["repos"]["synthetic/logbook"]["issues"].values()]; [c.update(body=re.sub(r"Seen: \S+", "Seen: 2020-01-01T00:00:00Z", c["body"])) for i in d["repos"]["synthetic/logbook"]["issues"].values() for c in i["comments"]]'
  (cd "$P/open" && "$TM" file --json "$T/f.json" --loop RL2 >/dev/null 2>&1)
  setst 'd.pop("deny_comment_edit")'
  (cd "$P/open" && "$TM" drain >/dev/null)
  check "$(grep -c 'Seen: 2020' "$T/gh.json")|$(st24 'sum(len(i["comments"]) for i in I.values())')|$(outbox24 bug)" "0|1|0" \
    "  a sighting whose edit was refused once moves the time at the drain (own words: $own)"
done
s24 ', "deny_patch_issue": 1'
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "bin/cache.py:12" "stale entries reload" A s yes yes closed 5 "latent,expired"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-patch-denied "stale entries survive a reload" "bin/cache.py:40" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc=$?
check "$rc|$(st24 'I["1"]["state"]')|$(st24 'len(I["1"]["comments"])')|$(outbox24 bug)" "0|closed|1|1" \
  "  a reopen refused for good (HTTP 403) leaves the bug closed and the finding waiting as an issue of its own"
has "$out" "its reopen was refused" "  naming the reopen it could not make"
out=$(cd "$P/open" && "$TM" drain); drc=$?
check "$drc|$(st24 'len(I)')|$(st24 'I["1"]["state"]')|$(outbox24 bug)" "0|2|closed|0" \
  "  the next drain files it as a new issue, so the defect is never left on a closed bug alone"
# 8f. 100+ historical closed fixed bugs never crowd out open or 30-day expired duplicates in /search/issues
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "modules/helm/bin/ask:10" "stale entries survive reload cache" A s yes yes open 2 ""
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 2 open "modules/helm/bin/ask:20" "stale entries survive reload cache" A s yes yes closed 4 "expired"
python3 "$T/s1_helper.py" seed_bulk_fixed "$T/gh.json" open 3 105 "stale entries survive reload cache"
echo '{"1": "same"}' > "$T/judge.json"
fnd k-crowd-file "stale entries survive a reload in cache" "modules/wharf/bin/todo-md:1900" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc_cf=$?
cands_cf="$(grep -c '^c[0-9]*: #1 ' "$T/judge.log" | tr -d ' ')|$(grep -c '^c[0-9]*: #2 ' "$T/judge.log" | tr -d ' ')"
s24
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 open "modules/helm/bin/ask:10" "stale entries survive reload cache" A s yes yes open 2 ""
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 2 open "modules/helm/bin/ask:20" "stale entries survive reload cache" A s yes yes closed 4 "expired"
python3 "$T/s1_helper.py" seed_bulk_fixed "$T/gh.json" open 3 105 "stale entries survive reload cache"
echo '{"2": "same"}' > "$T/judge.json"
fnd k-crowd-nof "stale entries survive a reload in cache" "todo-md limit" > "$T/f.json"
out=$(cd "$P/open" && "$TM" file --json "$T/f.json"); rc_cn=$?
cands_cn="$(grep -c '^c[0-9]*: #1 ' "$T/judge.log" | tr -d ' ')|$(grep -c '^c[0-9]*: #2 ' "$T/judge.log" | tr -d ' ')|$(grep -c 'labels=bug' "$T/calls" | tr -d ' ')"
check "$rc_cf|$cands_cf|$rc_cn|$cands_cn|$(st24 'I["2"]["state"]')" "0|1|1|0|1|1|0|open" \
  "  105 closed fixed bugs never crowd out open #1 or 4-day expired #2 across different-file and fileless Where values"
# 8g. Retrying an own-diff class B Seen again filing without --loop counts own_diff_b once
gh_reset
python3 "$T/s1_helper.py" seed_s1 "$T/gh.json" 1 s1repo "src/code.py:12" "stale entries reload" B s yes yes open 2 "latent"
echo '{"1": "same"}' > "$T/judge.json"
python3 "$T/s1_helper.py" make nl-seen "src/code.py:40" B s yes yes - "stale entries survive a reload" > "$T/f.json"
(cd "$S1R" && "$TM" file --json "$T/f.json" >/dev/null); sr1=$?
(cd "$S1R" && "$TM" file --json "$T/f.json" >/dev/null); sr2=$?
sum_sr=$(python3 "$T/s1_helper.py" summary "$B/../lib" s1repo)
check "$sr1|$sr2|$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["own_diff_b"])' "$sum_sr")|$(st24 'len(I["1"]["comments"])')" \
  "0|0|1|1" \
  "  retrying an own-diff class B Seen again filing without --loop logs own_diff_b once"
# 8h. The same Seen again filed again under another loop while the key search fails: recorded once, counted once
setst 'd["fail_search"]=1'
(cd "$S1R" && "$TM" file --json "$T/f.json" --loop L8h >/dev/null); sr3=$?
"$TM" drain >/dev/null
sum_sr=$(python3 "$T/s1_helper.py" summary "$B/../lib" s1repo)
check "$sr3|$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["own_diff_b"])' "$sum_sr")|$(st24 'len(I)')|$(st24 'len(I["1"]["comments"])')" "0|1|1|1" \
  "  a recorded Seen again filed under another loop while the key search fails carries no second own_diff_b and opens no issue"

cp "$T/repos.good" "$T/repos.json"
export GATE_TODO_SAME_PROVIDER=off
fi

echo "== S27: touched lists the open bugs whose Where names a file the branch changed"
s24; seed 1 open "bin/cache.py:12 (load)" "the loader keeps old rows"; seed 2 open "bin/other.py" "another file"
seed 3 elsewhere "bin/cache.py" "another repo's"; seed 4 open "bin/cache.py" "closed" closed; seed 5 open "bin/cache.py" "a run's" open ops:auto
seed 6 open "bin/cache.py" "the starter may take it" open ops:takeable; seed 7 open "bin/cache.py" "a hand-edited head"
seed 10 open "bin/cache.py" "a key no claim line can carry"; seed 8 open "bin/cache.py" "one key"; seed 9 open "bin/zzz.py" "the same key"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); I=d["repos"]["synthetic/logbook"]["issues"]
I["7"]["body"]=I["7"]["body"].replace("Class: A", "Class: A\nSeverity: high"); I["9"]["body"]=I["9"]["body"].replace("Key: k9", "Key: k8")
I["10"]["body"]=I["10"]["body"].replace("Key: k10", "Key: a-key-longer-than-24-chars-x"); json.dump(d, open(p,"w"))' "$T/gh.json"
git -C "$P/open" checkout -q -b s27-touch
mkdir -p "$P/open/bin"; echo x > "$P/open/bin/cache.py"; git -C "$P/open" add bin/cache.py; git -C "$P/open" -c user.name=t -c user.email=t commit -qm touch
out=$(cd "$P/open" && "$TM" touched --base HEAD~1); rc=$?
check "$rc|$(printf '%s\n' "$out" | grep -c '^issue ')" "0|1" "one open bug of this repo on the changed file: never another file's, another repo's, a closed one or one a run has"
has "$out" "$CI [k1] bin/cache.py — open: the loader keeps old rows [k1]" "  its key, the file and its title"
has "$out" "1 open bug(s) on the 1 file(s) changed since HEAD~1; 5 more no" "  the rest counted: a run's, a takeable one, one with no filer's head, one whose key two bugs carry, one with too long a key"
check "$(st24 'any(i["comments"] for i in I.values())')" "False" "  nothing written"
out=$(cd "$P/open" && "$TM" touched --base no-such-ref 2>&1); check "$?" 3 "  a base that does not read: exit 3, never an empty list"
out=$(cd "$P/off" && "$TM" touched --base HEAD); check "$?" 1 "  filing off: exit 1, no read"
out=$(cd "$P/sec" && "$TM" touched --base HEAD); check "$?|$(printf '%s' "$out" | cut -c1-13)" "1|todo the desk" "  a repo whose bugs go to its own tracker: exit 1, as the desk closes none there"
cp "$T/repos.json" "$T/repos.on"; printf '{"repos": {"open": ' > "$T/repos.json"
(cd "$P/open" && "$TM" touched --base HEAD) > "$T/t.out" 2>&1; check "$?" "3" "  a torn registry: exit 3, unread is not off"
has "$(cat "$T/t.out")" "did not read" "  and it says so"
printf '{"repos": {}}' > "$T/repos.json"; (cd "$P/open" && "$TM" touched --base HEAD) > "$T/t.out" 2>&1; check "$?" "1" "  a repo no registry lists: exit 1"
cp "$T/repos.on" "$T/repos.json"
"$TM" touched --base > /dev/null 2>&1; check "$?" 2 "  --base with no ref: usage"
git -C "$P/open" checkout -q -

echo "== S4: every follow-up writer routes through todo-md route"
M="$(cd "$B/.." && pwd)"; ROOT="$(cd "$M/../.." && pwd)"
for sk in "$M/skills/todo/SKILL.md" "$M/skills/finish/SKILL.md" "$M/skills/evacuate/SKILL.md"; do
  grep -q 'todo-md route' "$sk" && grep -q 'todo-md file' "$sk"; check "$?" 0 "$(basename "$(dirname "$sk")") routes through todo-md route and todo-md file"
done
grep -q '^Issue:' "$M/skills/todo/SKILL.md"; check "$?" 0 "  /todo handoff names the brief's Issue: line"
# S24: a `seen again` line's finding went onto another bug, whose key it prints: every filer cites that key
for sk in "$M/skills/todo/SKILL.md" "$M/skills/finish/review.md" "$M/skills/evacuate/SKILL.md" \
          "$ROOT/modules/aurora/skills/embark/SKILL.md"; do
  [ -f "$sk" ] || continue
  tr '\n' ' ' < "$sk" | grep -q 'seen again` line.*cite the key'; check "$?" 0 "  $(basename "$(dirname "$sk")") cites the key a seen again line names"
done
# /finish's review gate lives in review.md beside SKILL.md (finish-diet): the skill is the folder's run-facing
# files, never about.md (the reasons, which no run reads), so a rule kept only there fails here
grep -rqs --include='*.md' --exclude=about.md -- '--loop' "$M/skills/finish" &&
  grep -rqs --include='*.md' --exclude=about.md 'outbox' "$M/skills/finish"
check "$?" 0 "  /finish files review edges with --loop and counts an outbox receipt as recorded"
python3 - "$M/skills/finish" <<'EOF'
import pathlib, sys
txt = "\n".join(p.read_text() for p in sorted(pathlib.Path(sys.argv[1]).glob("*.md")) if p.name != "about.md")
assert "`Found`" not in txt
for k in ("finding", "where", "found", "class", "size", "auto", "reversible", "done_means", "key", "body"):
    assert f"`{k}`" in txt, k
EOF
check "$?" 0 "  /finish names every lowercase JSON field of todo-md file --json"
if [ -f "$ROOT/modules/aurora/skills/embark/SKILL.md" ]; then
  grep -q 'todo-md.*route' "$ROOT/modules/aurora/skills/embark/SKILL.md" && grep -q 'todo-md.*file' "$ROOT/modules/aurora/skills/embark/SKILL.md"
  check "$?" 0 "  embark routes leftovers through todo-md route and file"
fi
if [ -f "$ROOT/modules/wharf-runs/skills/pickup/SKILL.md" ]; then
  grep -q 'todo-md.*route' "$ROOT/modules/wharf-runs/skills/pickup/SKILL.md"
  check "$?" 0 "  pickup checks the routed bug home beside TODO.md"
fi
grep -q 'todo-md route' "$M/templates/code/AGENTS.md"; check "$?" 0 "  the session-contract template names todo-md route and the issue home"
if [ -f "$ROOT/AGENTS.md" ]; then
  sed -n '/^- open-items:/,/^- autofinish:/p' "$ROOT/AGENTS.md" | grep -q 'todo-md route'
  check "$?" 0 "  AGENTS.md's open-items line names todo-md route"
fi

echo "== usage"
# list-merge install's clone-local line (ships-default S2's R10) is no other clone's: the committed files decide
R="$T/cloneattr"; repo "$R"; rm "$R/.gitattributes"
mkdir -p "$R/.git/info"; printf 'TODO.md merge=union\nCHANGELOG.md merge=union\n' > "$R/.git/info/attributes"
"$TM" lint "$R" > "$T/ca.out"; grep -q "no \`TODO.md merge=union\` line" "$T/ca.out"; check $? 0 "a union line only in the clone's info/attributes, as list-merge install writes it: still missing"
printf '*.md merge=union\n' > "$R/.gitattributes"
"$TM" lint "$R" > "$T/ca.out"; check "$(grep -c 'merge=union' "$T/ca.out")" 0 "  a committed *.md merge=union beside it counts"

echo "== stale, and the note on a list over its cap (evolve 2026-12-26, F5)"
# The day is read by the fixture and by the tool: a zone in which it is now midday, so no midnight falls between them.
TZ0="${TZ-unset}"; TZ="MIDDAY$(printf '%+d' $((10#$(date -u +%H) - 12)))"; export TZ
ago() { python3 -c 'import datetime, sys; print(datetime.date.today() - datetime.timedelta(days=int(sys.argv[1])))' "$1"; }
D90=$(ago 90) D31=$(ago 31) D30=$(ago 30) D2=$(ago 2)
R="$T/stale"; repo "$R"
cat > "$R/TODO.md" <<EOF
# TODO — opened $D90

- [edge] **Edge** — thirty days old to the day ($D30).
- [older] **Older** — no day on this line, 2026-02-31 being none.
  Found $D31, and again on $D2.
- [fresh] **Fresh** ($D2) — it cites docs/plan-$D90.md, which is not its first date.
- [undated] **Undated** — a version 1-2-3, an order 12345-01-01 and a day that is none, 2026-02-31.
- [oldest] **Oldest** ($D90) — x
- [by-doc] **By its doc** — docs/plan-$D90.md, then $D2.
EOF
git -C "$R" add -A && git -C "$R" commit -qm dated; was=$(cat "$R/TODO.md")
out=$("$TM" stale "$R" 2>&1); rc=$?
check "$rc" 0 "stale: exit 0"
check "$out" "6 items, cap 10
oldest	$D90	Oldest
by-doc	$D90	By its doc
older	$D31	Older
1 items with no date" "  the count and the cap, each item first dated more than 30 days ago (oldest first), the undated counted"
check "$("$TM" stale "$R" --days 29 | cut -f1 | tr '\n' '|')" "6 items, cap 10|oldest|by-doc|older|edge|1 items with no date|" "  --days 29 takes the item of 30 days too"
check "$(cd "$R/src" && "$TM" stale --days 60 | cut -f1 | tr '\n' '|')" "6 items, cap 10|oldest|by-doc|1 items with no date|" "  the repo defaults to the current one, from a subfolder too"
check "$(cat "$R/TODO.md")|$(git -C "$R" status --porcelain)" "$was|" "  and nothing is written"
"$TM" stale "$R" --days soon >/dev/null 2>&1; check "$?" 2 "  --days that is no number: usage"
"$TM" stale "$R" --days >/dev/null 2>&1; check "$?" 2 "  --days with nothing after it: usage"
"$TM" stale "$R" "$R" >/dev/null 2>&1; check "$?" 2 "  two repos: usage"
mkdir -p "$T/nolist"; git init -q "$T/nolist"; "$TM" stale "$T/nolist" >/dev/null 2>&1; check "$?" 1 "  no TODO.md: exit 1, as list"
if [ "$TZ0" = unset ]; then unset TZ; else TZ="$TZ0"; fi

# items <repo> <from> <to>: append items i<from> to i<to>
items() { local i; for i in $(seq "$2" "$3"); do printf -- '- [i%s] **Item %s** — x\n' "$i" "$i" >> "$1/TODO.md"; done; }
R="$T/over"; repo "$R"; items "$R" 4 11; git -C "$R" commit -qam eleven
git -C "$R" checkout -qb grows; items "$R" 12 13; git -C "$R" commit -qam "two more"
out=$("$TM" lint "$R" --base main); check "$?" 0 "a branch that grows a list over its cap still passes the lint"
check "$(echo "$out" | grep -c NOTE)|$(echo "$out" | head -1)" "1|  NOTE TODO.md: 13 items, 11 at the merge base with main: this branch grows a list over its cap of 10 (\`todo-md stale\` lists the old ones)" "  and one line says so, with both counts and the verb"
check "$(echo "$out" | tail -1)" "todo-md: 13 items, 3 citations, 0 findings" "  the count staying the last line"
hasnt "$("$TM" lint "$R")" NOTE "  no base, no note"
printf 'see %s [missing]\n' "$C" > "$R/src/bad.py"
out=$("$TM" lint "$R" --base main); check "$?|$(echo "$out" | grep -c NOTE)" "1|1" "  a finding beside it fails as before"
rm "$R/src/bad.py"
git -C "$R" checkout -q main; items "$R" 20 24; git -C "$R" commit -qam "main grows too"; git -C "$R" checkout -q grows
has "$("$TM" lint "$R" --base main)" "13 items, 11 at the merge base" "  main's own growth since the fork is not the measure"
git -C "$R" checkout -qb stays main; "$TM" done i4 "$R" >/dev/null; items "$R" 30 30; git -C "$R" commit -qam swap
hasnt "$("$TM" lint "$R" --base main)" NOTE "no note where the count stays, over the cap"
"$TM" done i5 "$R" >/dev/null; git -C "$R" commit -qam less
hasnt "$("$TM" lint "$R" --base main)" NOTE "  nor where it shrinks"
R="$T/under"; repo "$R"; git -C "$R" checkout -qb grows; items "$R" 4 10; git -C "$R" commit -qam ten
hasnt "$("$TM" lint "$R" --base main)" NOTE "no note on a list grown to the cap"
items "$R" 11 11; git -C "$R" commit -qam eleven
has "$("$TM" lint "$R" --base main)" "NOTE TODO.md: 11 items, 3 at the merge base" "  and one the branch takes past it"
out=$("$TM" lint "$R" --base no-such-ref 2>/dev/null); check "$?|$(echo "$out" | grep -c NOTE)" "0|0" "  a ref git cannot read: no note, and no failure"
R="$T/newlist"; repo "$R"; mv "$R/TODO.md" "$T/list.md"; git -C "$R" add -A; git -C "$R" commit -qm "no list"
git -C "$R" checkout -qb adds; mv "$T/list.md" "$R/TODO.md"; items "$R" 4 11; git -C "$R" add -A; git -C "$R" commit -qm list
has "$("$TM" lint "$R" --base main)" "NOTE TODO.md: 11 items, 0 at the merge base" "a list the branch adds whole, over the cap, is grown from none"

mkdir -p "$T/alone/wharf/bin" "$T/alone/wharf/lib"; cp "$TM" "$T/alone/wharf/bin/"; cp "$B/../lib/"*.py "$T/alone/wharf/lib/"
alone() { env -u REGATTA_HOME HOME="$T/alone" REGATTA_CONFIG="$T/alone/no-config" python3 "$T/alone/wharf/bin/todo-md" "$@" 2>&1; }
out=$(alone move --bogus); check "$?|$out" "2|todo-md: unknown flag --bogus" "a mistyped move says so where there is no core, before one is asked for"
out=$(alone manifest --out); check "$?|$out" "2|todo-md: --out needs a value" "  and a mistyped manifest"
out=$(alone stale "$T/stale" | head -1); check "$out" "6 items, cap 10" "  and stale needs no core"
"$TM" frob >/dev/null 2>&1; check "$?" 2 "an unknown verb: exit 2"

[ "$fails" -eq 0 ] && echo "todo-md: all passed" || echo "todo-md: $fails failed"
[ "$fails" -eq 0 ]
