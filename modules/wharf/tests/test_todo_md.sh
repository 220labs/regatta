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
  ASK_GH_API="$STUB" ASK_GH_WRITE_GAP=0 GH_STUB_STATE="$T/gh.json" GH_STUB_CALLS="$T/calls" REGATTA_BUG_OUTBOX="$T/outbox" BEACON_CONFIG="$T/beacon.json"
unset XDG_STATE_HOME CLAUDE_PROJECT_DIR GH_TOKEN GITHUB_TOKEN CLAUDECODE CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR \
  CODEX_THREAD_ID CODEX_SESSION_ID CODEX_CI AGY_SESSION_ID AGY_CLI GEMINI_SESSION_ID GEMINI_CLI GEMINI_CLI_HOME \
  PLAN_HARNESS CLAUDE_UNATTENDED REGATTA_UNATTENDED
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
  : > "$T/calls"; rm -rf "$T/outbox" "$H/.local/state/regatta/bug-loops"
}
issues_of() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["repos"][sys.argv[2]]["issues"]; print(len(d))' "$T/gh.json" "${1:-synthetic/logbook}"; }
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
setst 'i=d["repos"]["synthetic/logbook"]["issues"]["2"]; i["created_at"]=i["updated_at"]="2026-11-01T00:00:00Z"'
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
fi

echo "== S4: every follow-up writer routes through todo-md route"
M="$(cd "$B/.." && pwd)"; ROOT="$(cd "$M/../.." && pwd)"
for sk in "$M/skills/todo/SKILL.md" "$M/skills/finish/SKILL.md" "$M/skills/evacuate/SKILL.md"; do
  grep -q 'todo-md route' "$sk" && grep -q 'todo-md file' "$sk"; check "$?" 0 "$(basename "$(dirname "$sk")") routes through todo-md route and todo-md file"
done
grep -q '^Issue:' "$M/skills/todo/SKILL.md"; check "$?" 0 "  /todo handoff names the brief's Issue: line"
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

"$TM" frob >/dev/null 2>&1; check "$?" 2 "an unknown verb: exit 2"

[ "$fails" -eq 0 ] && echo "todo-md: all passed" || echo "todo-md: $fails failed"
[ "$fails" -eq 0 ]
