#!/usr/bin/env bash
# Tests for bin/list-merge — the merge driver for TODO.md and CHANGELOG.md: real rebases and merges in
# scratch repos, with the driver named as `merge.union.driver` the way `list-merge install` names it.
#   bash modules/wharf/tests/test_list_merge.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
LM="$B/list-merge"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
# git's identity in a file of the suite's own (a moved or bare runner has none; AGENTS.md's Traps); the
# driver is configured per command (-c), so the machine's own config is never read or written
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
# the driver line `install` writes, never one of the suite's own (the landing review: a quoted %P passed here
# and broke every real merge)
drvline() { python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; print(L("lm", sys.argv[1]).load_module().driver_line(sys.argv[2], traps=len(sys.argv) > 3))' "$LM" "$@"; }
DRV="$(drvline "$LM")"
DRVT="$(drvline "$LM" traps)"   # the traps driver's line: its fallback is git's plain merge, never union
g() { git -C "$R" -c merge.union.driver="$DRV" -c merge.traps.driver="$DRVT" "$@"; }
# A citation written in a fixture is spelled through $C, so this file holds none the repo's lint judges.
C="TODO.md"

# setup <dir> <file> <base text>: a repo on main with the union line and <file> committed
setup() {
  R="$1"; git init -q "$R"
  printf 'TODO.md merge=union\nCHANGELOG.md merge=union\nnotes.txt merge=union\ndocs/**/*.md merge=keel\n.claude/rules/traps-*.md merge=traps\ndocs/traps/traps-*.md merge=traps\n' > "$R/.gitattributes"
  mkdir -p "$(dirname "$R/$2")"
  printf '%s' "$3" > "$R/$2"
  git -C "$R" add -A && git -C "$R" commit -qm base
}
# side <branch> <file> <text>: commit <text> as <file> on <branch>, from base
side() { git -C "$R" checkout -q -B "$1" "$BASE"; printf '%s' "$3" > "$R/$2"; git -C "$R" commit -qam "$1"; }
flat() { tr '\n' '|' < "$R/$1"; }

TODO_BASE='# TODO

- [alpha] **Alpha** — a.
  Alpha'"'"'s second line.
- [beta] **Beta** — b.
- [gamma] **Gamma** — c.
'

echo "== TODO.md: the shapes union merged wrong"
setup "$T/a" TODO.md "$TODO_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md "$TODO_BASE- [delta] **Delta** — d.
"
side work TODO.md '# TODO

- [alpha] **Alpha** — a.
  Alpha'"'"'s second line.
- [beta] **Beta** — b.
'
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a branch that did the last item rebases onto a main that appended"
check "$(flat TODO.md)" "# TODO||- [alpha] **Alpha** — a.|  Alpha's second line.|- [beta] **Beta** — b.|- [delta] **Delta** — d.|" \
  "  gamma stays done, delta is kept"
setup "$T/a-union" TODO.md "$TODO_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md "$TODO_BASE- [delta] **Delta** — d.
"
side work TODO.md '# TODO

- [alpha] **Alpha** — a.
  Alpha'"'"'s second line.
- [beta] **Beta** — b.
'
git -C "$R" rebase -q main >/dev/null 2>&1
grep -q '\[gamma\]' "$R/TODO.md"; check "$?" 0 "  (without the driver, union brings gamma back: the case is real)"

setup "$T/b" TODO.md "$TODO_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md "$TODO_BASE- [delta] **Delta** — d.
"
side work TODO.md "$TODO_BASE  Gamma's new line.
"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a line added under the last item rebases onto a main that appended"
check "$(flat TODO.md | sed 's/.*- \[beta\] \*\*Beta\*\* — b\.|//')" "- [gamma] **Gamma** — c.|  Gamma's new line.|- [delta] **Delta** — d.|" \
  "  it stays under gamma, never under delta"

setup "$T/c" TODO.md "$TODO_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md "$TODO_BASE- [delta] **Delta** — d.
"
side work TODO.md "$TODO_BASE- [eps] **Eps** — e.
"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "two appends rebase clean"
check "$(tail -2 "$R/TODO.md" | tr '\n' '|')" "- [delta] **Delta** — d.|- [eps] **Eps** — e.|" "  main's first, then the branch's"
git -C "$R" checkout -q -B m2 "$(git -C "$R" rev-parse main)"; g merge -q --no-edit work >/dev/null 2>&1
check "$(grep -c '^- \[' "$R/TODO.md")" "5" "  and a merge of the same takes each item once"

setup "$T/d" TODO.md "$TODO_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md "$(printf '%s' "$TODO_BASE" | sed 's/Beta\*\* — b\./Beta** — b, said by main./')
"
side work TODO.md "$(printf '%s' "$TODO_BASE" | sed 's/Beta\*\* — b\./Beta** — b, said by the branch./')
"
g rebase -q main >/dev/null 2>&1; check "$?" 1 "both sides rewording one item stop the rebase"
grep -c -E '^(<<<<<<< ours|=======|>>>>>>> theirs)$' "$R/TODO.md" | grep -q '^3$'; check "$?" 0 "  with one conflict around that item alone"
git -C "$R" rebase --abort >/dev/null 2>&1

setup "$T/e" TODO.md "$TODO_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md "$(printf '%s' "$TODO_BASE" | sed '/\[beta\]/d')
"
side work TODO.md "$(printf '%s' "$TODO_BASE" | sed 's/Beta\*\* — b\./Beta** — b, still open: more found./')
"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a done on main and an edit on the branch rebase"
grep -q 'still open: more found' "$R/TODO.md"; check "$?" 0 "  the edited item is kept, not lost"

echo "== CHANGELOG.md: the release a branch's line must not land under"
CL_BASE='# Changelog

## Unreleased

- Old one.

## 0.1.0 — 2026-10-01

- First.
'
CL_CUT='# Changelog

## Unreleased

- Main'"'"'s new line.

## 0.2.0 — 2026-11-02

- Old one.

## 0.1.0 — 2026-10-01

- First.
'
CL_BRANCH='# Changelog

## Unreleased

- The branch'"'"'s line,
  on two lines.
- Old one.

## 0.1.0 — 2026-10-01

- First.
'
setup "$T/f" CHANGELOG.md "$CL_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md "$CL_CUT"; side work CHANGELOG.md "$CL_BRANCH"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a branch's line rebases onto a main that cut a release"
check "$(sed -n '/^## Unreleased/,/^## 0.2.0/p' "$R/CHANGELOG.md" | grep -c '^- ')" "2" "  both new lines sit under Unreleased"
check "$(sed -n '/^## 0.2.0/,/^## 0.1.0/p' "$R/CHANGELOG.md" | grep '^- ' | tr '\n' '|')" "- Old one.|" "  and the release holds only what it shipped"
grep -q "^  on two lines.$" "$R/CHANGELOG.md"; check "$?" 0 "  a line's continuation goes with it"
setup "$T/g" CHANGELOG.md "$CL_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md "$CL_CUT"; side work CHANGELOG.md "$CL_BRANCH"
g merge -q --no-edit main >/dev/null 2>&1; check "$?" 0 "main merged into the branch, the other way round"
check "$(sed -n '/^## 0.2.0/,/^## 0.1.0/p' "$R/CHANGELOG.md" | grep '^- ' | tr '\n' '|')" "- Old one.|" "  the moved line follows the release, the branch's stays Unreleased"
check "$(sed -n '/^## Unreleased/,/^## 0.2.0/p' "$R/CHANGELOG.md" | grep -c '^- ')" "2" "  beside main's new one"

setup "$T/h" CHANGELOG.md "$CL_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md "$(printf '%s' "$CL_BASE" | sed 's/^- Old one\.$/- Main first.\n- Old one./')
"
side work CHANGELOG.md "$(printf '%s' "$CL_BASE" | sed 's/^- Old one\.$/- Branch first.\n- Old one./')
"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "two lines added at the top of Unreleased rebase clean"
check "$(sed -n '/^## Unreleased/,/^## 0.1.0/p' "$R/CHANGELOG.md" | grep -c '^- ')" "3" "  all three lines kept"

echo "== the landing review's shapes (each reproduced a wrong merge)"
HELM_BASE='# Changelog — helm

## Unreleased

- Old.
'
setup "$T/rn" CHANGELOG.md "$HELM_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md '# Changelog — helm

## 0.2.0 — 2026-11-02

- Old.
'
side work CHANGELOG.md "$HELM_BASE- New.
"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a release cut by renaming Unreleased (helm's style) rebases"
check "$(flat CHANGELOG.md)" "# Changelog — helm||## Unreleased||- New.||## 0.2.0 — 2026-11-02||- Old.|" \
  "  the branch's line gets an Unreleased of its own, the release keeps what it shipped"
KAC_BASE='# Changelog

## [Unreleased]

### Added

- x

## [0.1.0]

### Added

- y
'
setup "$T/kac" CHANGELOG.md "$KAC_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md '# Changelog

## [Unreleased]

### Added

## [0.2.0]

### Added

- x

## [0.1.0]

### Added

- y
'
side work CHANGELOG.md "$(printf '%s' "$KAC_BASE" | sed 's/^- x$/- x\n- z/')
"
g merge -q --no-edit main >/dev/null 2>&1; check "$?" 0 "Keep a Changelog: each release's ### Added is its own section"
check "$(sed -n '/^## \[Unreleased\]/,/^## \[0.2.0\]/p' "$R/CHANGELOG.md" | grep '^- ' | tr '\n' '|')" "- z|" "  the new line stays Unreleased"
check "$(sed -n '/^## \[0.2.0\]/,/^## \[0.1.0\]/p' "$R/CHANGELOG.md" | grep '^- ' | tr '\n' '|')" "- x|" "  the shipped one stays 0.2.0's"
STAR='# Changelog

* foo
* bar
'
setup "$T/star" CHANGELOG.md "$STAR"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md '# Changelog

* new A
* foo
* bar
'
side work CHANGELOG.md '# Changelog

* new B
* foo
* bar
'
g rebase -q main >/dev/null 2>&1; check "$?" 0 "\`* \` bullets are items"
check "$(grep -c '^\* ' "$R/CHANGELOG.md")|$(grep -c '^\* foo$' "$R/CHANGELOG.md")" "4|1" "  four lines, none doubled"
BOX='# TODO

- [x] A done
- [x] B done
'
setup "$T/box" TODO.md "$BOX"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md '# TODO

- [x] Z newly done
- [x] A done
- [x] B done
'
side work TODO.md '# TODO

- [x] A done
- [x] B done, with a note
'
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a [x] checkbox is no id: ticked tasks merge by their own lines"
check "$(flat TODO.md)" "# TODO||- [x] Z newly done|- [x] A done|- [x] B done, with a note|" "  each once, the edit kept"
EDIT='# Changelog

## Unreleased

- one
  cont
'
setup "$T/edit" CHANGELOG.md "$EDIT"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md "$(printf '%s' "$EDIT" | sed 's/^- one$/- one, reworded/')
"
side work CHANGELOG.md "$(printf '%s' "$EDIT" | sed 's/^  cont$/  cont, extended/')
"
g rebase -q main >/dev/null 2>&1; check "$?" 1 "a first-line edit and a continuation edit of one entry: a conflict, never the entry twice"
git -C "$R" rebase --abort >/dev/null 2>&1
TIGHT='# TODO

- [alpha] **Alpha** — a.

- [beta] **Beta** — b.

- [gamma] **Gamma** — c.
'
setup "$T/blank" TODO.md "$TIGHT"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md '# TODO

- [alpha] **Alpha** — a.

- [beta] **Beta** — b.
'
side work TODO.md "$(printf '%s' "$TIGHT" | sed 's/Beta\*\* — b\./Beta** — b, reworded./')
"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a blank line that moved with a done is no edit: no conflict with a rewording"
check "$(grep -c 'gamma\|reworded' "$R/TODO.md")" "1" "  gamma done, beta reworded"
printf '# TODO\r\n\r\n- [alpha] **A** — a.\r\n' > "$T/co"; printf '# TODO\r\n\r\n- [alpha] **A** — a.\r\n- [beta] **B** — b.\r\n' > "$T/ca"
printf '# TODO\r\n\r\n- [alpha] **A** — a.\r\n- [gamma] **G** — g.\r\n' > "$T/cb"
python3 "$LM" "$T/co" "$T/ca" "$T/cb" TODO.md; check "$?|$(grep -c $'\r$' "$T/ca")|$(wc -l < "$T/ca" | tr -d ' ')" "0|5|5" "a CRLF file keeps its line ends"

echo "== the second review's shapes"
DUP='# Changelog

## Unreleased

- Fix.
- Other.
- Fix.
'
setup "$T/dup1" CHANGELOG.md "$DUP"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md '# Changelog

## Unreleased

- Other.
- Fix.
'
side work CHANGELOG.md '# Changelog

## Unreleased

- Fix.
- Other.
- Fix, reworded.
'
g rebase -q main >/dev/null 2>&1; rc=$?
check "$rc|$(grep -c '^- Fix' "$R/CHANGELOG.md" 2>/dev/null)" "0|$(printf '%s' "$DUP" > "$T/u-o"; printf '# Changelog\n\n## Unreleased\n\n- Other.\n- Fix.\n' > "$T/u-a"; printf '# Changelog\n\n## Unreleased\n\n- Fix.\n- Other.\n- Fix, reworded.\n' > "$T/u-b"; git merge-file --union -p "$T/u-a" "$T/u-o" "$T/u-b" | grep -c '^- Fix')" \
  "duplicate lines: a delete of one and an edit of the other merge as union would, never a revival"
setup "$T/dup2" CHANGELOG.md "$DUP"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md '# Changelog

## Unreleased

- Other.
- Fix.
'
side work CHANGELOG.md "$DUP- Fix.
"
g rebase -q main >/dev/null 2>&1
check "$(grep -c '^- Fix\.$' "$R/CHANGELOG.md")" "2" "  a delete of one duplicate and an add of another: two, as both sides imply"
FEN='# TODO

- [alpha] **Alpha** — a.
  ~~~
  ```
  ~~~
- [beta] **Beta** — b.
'
setup "$T/fence" TODO.md "$FEN"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md "$FEN- [gamma] **Gamma** — c.
"
side work TODO.md "$(printf '%s' "$FEN" | sed 's/Alpha\*\* — a\./Alpha** — a, edited./')
"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a fence closes only on its own marker: ~~~ around \`\`\` is no whole-file conflict"
check "$(grep -c 'a, edited\|\[gamma\]' "$R/TODO.md")" "2" "  the edit and the append both kept"
LATER='# TODO

## Now

- [alpha] **Alpha** — a.

## Later

- [beta] **Beta** — b.
'
setup "$T/later" TODO.md "$LATER"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md "$(printf '%s' "$LATER" | sed 's/^## Later$/## Someday/')
"
side work TODO.md "$LATER- [zeta] **Zeta** — z.
"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a TODO section renamed on one side"
check "$(sed -n '/^## Someday/,$p' "$R/TODO.md" | grep -c '^- \[')|$(grep -c '^## ' "$R/TODO.md")" "2|2" \
  "  the other side's new item follows it there, and no old heading comes back"
F="$T/fake-crash"; printf '#!/bin/sh\necho crashed >&2\nexit 1\n' > "$F"; chmod +x "$F"
setup "$T/crash" TODO.md "$TODO_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md "$TODO_BASE- [delta] **Delta** — d.
"; side work TODO.md "$TODO_BASE- [eps] **Eps** — e.
"
git -C "$R" -c merge.union.driver="$(drvline "$F")" rebase -q main >/dev/null 2>&1
check "$?|$(grep -c '^- \[' "$R/TODO.md")" "0|5" "a driver that crashes (exit 1) merges as union: never a conflict holding ours alone"

echo "== round two's shapes"
G4='# Changelog

## Unreleased

- X: the old entry.
- Y: another.
'
setup "$T/g4" CHANGELOG.md "$G4"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md '# Changelog

## 0.2.0 — 2026-11-02

- X: the old entry.
- Y: another.
'
side work CHANGELOG.md '# Changelog

## Unreleased

- NEW: the branch entry.
- X: the old entry, typo fixed.
- Y: another.
'
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a new entry on top of an edited one, against a release cut"
check "$(sed -n '/^## Unreleased/,/^## 0.2.0/p' "$R/CHANGELOG.md" | grep '^- ' | tr '\n' '|')" "- NEW: the branch entry.|" \
  "  the new entry is Unreleased, never paired as the edit"
check "$(sed -n '/^## 0.2.0/,$p' "$R/CHANGELOG.md" | grep -c '^- X')" "1" "  and the shipped entry stays in the release"
R1='# TODO

## Now

- [alpha] **Alpha** — a.

## Later

- [beta] **Beta** — b.
'
setup "$T/r1" TODO.md "$R1"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md '# TODO

## Now

- [alpha] **Alpha** — a.
- [delta] **Delta** — d.

## Someday plans

- [beta] **Beta** — b.
'
side work TODO.md "$R1- [zeta] **Zeta** — z.
"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a section renamed past recognition on one side"
check "$(grep -c '^## Later' "$R/TODO.md")|$(sed -n '/^## Someday/,$p' "$R/TODO.md" | grep -c 'zeta')" "0|1" \
  "  never comes back above the others: the new item follows it, as union keeps it"
MV='# TODO

- [aa] **A** — a.
- [bb] **B** — b.
- [cc] **C** — c.
'
setup "$T/mv" TODO.md "$MV"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md "$MV- [dd] **D** — d.
"
side work TODO.md '# TODO

- [cc] **C** — c.
- [aa] **A** — a.
- [bb] **B** — b.
'
g rebase -q main >/dev/null 2>&1
check "$(grep -n '^- \[cc\]' "$R/TODO.md" | head -1 | cut -d: -f1)" "3" "a move on one side is never dropped silently (union keeps it; the lint names a double)"

echo "== round three's shapes"
SW='# TODO

- [aa] **A** — a.
- [bb] **B** — b.
- [cc] **C** — c.
- [dd] **D** — d.
'
setup "$T/swap" TODO.md "$SW"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md '# TODO

- [bb] **B** — b.
- [aa] **A** — a.
- [cc] **C** — c.
- [dd] **D** — d.
'
side work TODO.md '# TODO

- [aa] **A** — a.
- [bb] **B** — b.
- [dd] **D** — d.
- [cc] **C** — c.
'
g rebase -q main >/dev/null 2>&1
ids=$(grep -o '^- \[[a-z]*\]' "$R/TODO.md" | tr -d '\n')
case "$ids" in "- [bb]- [aa]"*"- [dd]"*"- [cc]") r=kept ;; *) r="lost: $ids" ;; esac
check "$r" "kept" "a move on each side goes to union: neither move dropped (a doubled id is the lint's to name)"
SUB='# Changelog

## Unreleased

### Added

- X.

## 0.1.0

### Added

- Y.
'
setup "$T/sub" CHANGELOG.md "$SUB"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md "$(printf '%s' "$SUB" | sed 's/^## Unreleased$/## 0.2.0/')
"
side work CHANGELOG.md "$(printf '%s' "$SUB" | sed 's/^- X\.$/- NEW.\n- X./')
"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a cut that renames Unreleased, with Keep a Changelog's ### Added"
check "$(sed -n '/^## Unreleased/,/^## 0.2.0/p' "$R/CHANGELOG.md" | grep '^- \|^### ' | tr '\n' '|')" "### Added|- NEW.|" \
  "  the new line gets its Unreleased and its ### Added back"
check "$(sed -n '/^## 0.2.0/,/^## 0.1.0/p' "$R/CHANGELOG.md" | grep '^- ' | tr '\n' '|')" "- X.|" "  the release keeps what it shipped"

RN='# Changelog

## Unreleased

### Added

- a.
- b.
'
setup "$T/rn4" CHANGELOG.md "$RN"; BASE=$(git -C "$R" rev-parse HEAD)
side main CHANGELOG.md "$(printf '%s' "$RN" | sed 's/^### Added$/### New features/')
"
side work CHANGELOG.md "$RN- NEW.
"
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a subsection renamed under a standing Unreleased (no cut)"
check "$(grep -c '^### Added' "$R/CHANGELOG.md")|$(sed -n '/^### New features/,$p' "$R/CHANGELOG.md" | grep -c 'NEW')" "0|1" \
  "  is never remade: the line stays under the renamed one, as union keeps it"

echo "== traps prose: item merges, uncertainty takes git's plain merge"
TRAPS='# Traps

- Keep the first rule.
- Keep the last rule.
'
for folder in .claude/rules docs/traps; do
  p="$folder/traps-example.md"
  setup "$T/prose-${folder##*/}" "$p" "$TRAPS"; BASE=$(git -C "$R" rev-parse HEAD)
  side main "$p" "${TRAPS}- Main added a rule.
  Its continuation.
"
  side work "$p" "${TRAPS}- Branch added a rule.
"
  g rebase -q main >"$T/prose.out" 2>&1
  check "$?" 0 "$folder: two new bullets at one spot rebase cleanly"
  check "$(tail -4 "$R/$p" | tr '\n' '|')" '- Keep the last rule.|- Main added a rule.|  Its continuation.|- Branch added a rule.|' \
    "  both bullets kept with the continuation under its own rule"
  side main "$p" "${TRAPS/first rule/first rule as main revised it}"
  side work "$p" "${TRAPS/first rule/first rule as the branch revised it}"
  g rebase -q main >"$T/prose.out" 2>&1
  check "$?" 1 "$folder: two edits of one bullet conflict"
  check "$(grep -c '^<<<<<<< ours' "$R/$p")" 1 "  conflict markers keep both edited versions"
  git -C "$R" rebase --abort >/dev/null 2>&1
done
# where list-merge cannot answer for a traps file, git's plain merge runs, never union: a traps driver line whose
# file is not executable, and a clone with no traps driver at all (git text-merges an unconfigured driver name)
p=.claude/rules/traps-example.md
setup "$T/prose-noexec" "$p" "$TRAPS"; BASE=$(git -C "$R" rev-parse HEAD)
side main "$p" "${TRAPS/first rule/first rule as main revised it}"
side work "$p" "${TRAPS/first rule/first rule as the branch revised it}"
cp "$LM" "$T/lm-traps-noexec"; chmod -x "$T/lm-traps-noexec"
git -C "$R" -c merge.traps.driver="$(drvline "$T/lm-traps-noexec" traps)" rebase -q main >/dev/null 2>&1
check "$?" 1 "a traps driver that cannot run conflicts on two edits of one rule"
check "$(grep -c 'revised it' "$R/$p")|$(grep -c '^<<<<<<<' "$R/$p")" "2|1" "  both edits inside markers, never joined"
git -C "$R" rebase --abort >/dev/null 2>&1
git -C "$R" -c merge.union.driver="$DRV" rebase -q main >/dev/null 2>&1
check "$?" 1 "a clone with no traps driver conflicts too: the text merge, never built-in union"
git -C "$R" rebase --abort >/dev/null 2>&1
prosemerge() {
  printf '%s' "$1" > "$T/po"; printf '%s' "$2" > "$T/pa"; printf '%s' "$3" > "$T/pb"
  python3 "$LM" "$T/po" "$T/pa" "$T/pb" .claude/rules/traps-example.md 2>"$T/prose.err"
}
prosemerge "$TRAPS" "$TRAPS" '# Traps

- A wholly unrelated replacement instruction.
- Keep the last rule.
'
check "$?" 0 "an unpaired prose rewrite only one side made merges as git's plain merge does"
grep -q 'rewrite cannot be paired' "$T/prose.err"; check "$?" 0 "  names the unpaired rewrite"
grep -q 'merged as git.s plain merge' "$T/prose.err"; check "$?" 0 "  and the road it took"
grep -q 'wholly unrelated replacement' "$T/pa"; check "$?" 0 "  the rewrite kept, never union's both"
prosemerge "$TRAPS" '# Traps

- Keep the first rule, as ours rewrote it entirely.
- Keep the last rule.
' '# Traps

- A wholly unrelated replacement instruction.
- Keep the last rule.
'
check "$?" 3 "two rewrites of one rule conflict"
grep -q '^<<<<<<<' "$T/pa"; check "$?" 0 "  markers local to the hunk"
RETIRED='# Traps

- Keep the last rule.
'
REWORDED="${TRAPS/first rule./first rule, unless the branch says otherwise.}"
prosemerge "$TRAPS" "$RETIRED" "$REWORDED"
check "$?" 3 "a rule ours retired and theirs reworded conflicts, as git's plain merge does"
grep -q 'deleted on one side, changed on the other' "$T/prose.err"; check "$?" 0 "  and says why it left the item merge"
prosemerge "$TRAPS" "$REWORDED" "$RETIRED"
check "$?" 3 "  and so does one ours reworded and theirs retired"
grep -q '^<<<<<<<' "$T/pa"; check "$?" 0 "  with markers, never the reworded rule kept silently"
SIX='# Traps

- Alpha rule.

- Beta rule.

- Gamma rule.

- Delta rule.

- Epsilon rule.

- Zeta rule.
'
NOALPHA="${SIX/- Alpha rule.

/}"
prosemerge "$SIX" "${NOALPHA}
- Zeta-new, an unrelated rule.
" "${SIX/Delta rule/Delta rule, edited}"
check "$?" 0 "a retired rule and an unrelated addition on one side, an edit far off on the other: clean, as plain merge"
check "$(grep -c 'Alpha\|Zeta-new\|Delta rule, edited' "$T/pa")" 2 "  Alpha gone, the addition and the edit kept"
grep -q '^<<<<<<<' "$T/pa"; check "$?" 1 "  no markers"
printf '# Traps\n\n- Rule.\n' > "$T/po"; printf '# Traps\n\n- Rule as ours put it.\n' > "$T/pa"
printf '# Traps\n\n- Rule as th\351irs put it.\n' > "$T/pb"
python3 "$LM" "$T/po" "$T/pa" "$T/pb" docs/traps/traps-example.md 2>"$T/prose.err"
check "$?" 3 "a side that is not UTF-8 takes git's plain merge, a conflict here"
grep -q '^<<<<<<<' "$T/pa"; check "$?" 0 "  with markers, never ours alone"
prosemerge '# Traps

- Duplicated rule.
- Duplicated rule.
' '# Traps

- Duplicated rule.
' '# Traps

- Duplicated rule.
- Duplicated rule with an edit.
'
check "$?" 3 "Unsure about repeated blocks takes git's plain merge, a conflict here, never union"
grep -q 'merged as git.s plain merge' "$T/prose.err"; check "$?" 0 "  says why it left the item merge"
grep -q '^<<<<<<<' "$T/pa"; check "$?" 0 "  writes markers instead of silently keeping ours"
# Exercise both guards independently of the parser: neither may turn uncertainty into union for prose.
python3 - "$LM" "$T" <<'PY'
import importlib.machinery, importlib.util, pathlib, sys
loader = importlib.machinery.SourceFileLoader("lm_prose", sys.argv[1])
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
t = pathlib.Path(sys.argv[2])
for guard in ("lost_additions", "miscounted"):
    files = [t / (guard + s) for s in ("o", "a", "b")]
    # two appends at one spot: the item merge is clean, union too; git's plain merge conflicts
    for f, extra in zip(files, ("", "- Ours.\n", "- Theirs.\n")):
        f.write_text("# Traps\n\n- Rule.\n" + extra)
    original = getattr(m, guard)
    setattr(m, guard, lambda *a: ["guard fixture"])
    assert m.run_merge(*(str(f) for f in files), "docs/traps/traps-example.md") == m.CONFLICT
    assert "\n<<<<<<< " in "\n" + files[1].read_text()   # merge-file labels a side by its path
    setattr(m, guard, original)
long = ("- **A tool changes its input between releases.** Version two hands a hook `call.name` where version one "
        "sent `tool_name`; a hook reading one key denies every call. The shared reader takes both; a stand-in in "
        "the suite sends each shape")
o = "# Traps\n\n" + long + "\n\n- Short rule.\n"
x = o.replace(" its input ", " its arguments ")   # 0.10 alike with difflib's autojunk, 0.97 without
m.merge(o, x, o, "prose")   # a one-word edit of a long bullet pairs: no Unsure (autojunk off for prose)
assert m.kind_of("docs/other/traps-example.md") is None
assert m.kind_of("docs/traps/not-traps.md") is None
PY
check "$?" 0 "prose keeps both line guards and limits its kind to the two traps folders"

echo "== the fallback"
setup "$T/i" notes.txt 'a
b
'; BASE=$(git -C "$R" rev-parse HEAD)
side main notes.txt 'a
b
main
'; side work notes.txt 'a
b
work
'
g rebase -q main >/dev/null 2>&1; check "$?" 0 "another union file merges as union"
check "$(flat notes.txt)" "a|b|main|work|" "  both lines kept"
printf 'pre\n' > "$T/fo"; printf 'pre A\n' > "$T/fa"; printf 'pre B\n' > "$T/fb"
python3 "$LM" "$T/fo" "$T/fa" "$T/fb" TODO.md 2>"$T/err"; check "$?" 0 "a file it cannot judge (both changed the preamble) falls back to union"
grep -q 'merged as union' "$T/err"; check "$?" 0 "  and says so"
check "$(tr '\n' '|' < "$T/fa")" "pre A|pre B|" "  union's result"

echo "== the publish gate's allowlist: merged as a set (restack-clean-overlap)"
setmerge() { printf "$1" > "$T/so"; printf "$2" > "$T/sa"; printf "$3" > "$T/sb"
  python3 "$LM" "$T/so" "$T/sa" "$T/sb" .helloworld/allowlist.txt; echo "rc=$?"; tr '\n' '|' < "$T/sa"; }
check "$(setmerge 'a\nx\nz\n' 'a\nz\n' 'a\nx\ny\nz\n')" "rc=0
a|y|z|" "a path ours took off stays off while theirs listed one beside it (union brought it back)"
check "$(setmerge 'a\nz\n' 'a\nc\nz\n' 'a\nc\ny\nz\n')" "rc=0
a|c|y|z|" "a path both sides listed: once"
check "$(setmerge 'a\nz\n' 'a\nfoo\nz\n' 'a\nfoo \nz\n')" "rc=0
a|foo|z|" "  the same path with a trailing space: once, as the gate reads it"
check "$(setmerge '# h\na\nz\n' '# h\na\nb\nz\n' '# h\na\nz\n')" "rc=0
# h|a|b|z|" "ours' addition kept, the header kept"
check "$(setmerge 'a\nb\nz\n' 'a\nb\nz\n' 'a\nz\n')" "rc=0
a|z|" "theirs' deletion holds"
check "$(setmerge '# head\nb.txt\n' '# head 2\nb.txt\n' '# head\na.txt\nb.txt\n')" "rc=0
# head 2|a.txt|b.txt|" "  an entry whose predecessor is gone goes below the header, never above it"
check "$(setmerge '# p\na\n# --\nb\n# --\nz\n' '# p\na\n# --\nb\n# --\nz\nc\n' '# p\na\n# --\nb\n# --\nd\nz\n')" "rc=0
# p|a|# --|b|# --|d|z|c|" "  a comment ours holds twice stays twice (the landing review)"
setup "$T/s" sub.txt 'x
'; mkdir -p "$R/.helloworld"; printf 'a\nx\nz\n' > "$R/.helloworld/allowlist.txt"
printf '.helloworld/allowlist.txt merge=union\n' >> "$R/.gitattributes"; git -C "$R" add -A; git -C "$R" commit -qm allow
BASE=$(git -C "$R" rev-parse HEAD)
side main .helloworld/allowlist.txt 'a
z
'; side work .helloworld/allowlist.txt 'a
x
y
z
'
g rebase -q main >/dev/null 2>&1; check "$?" 0 "a rebase through the driver: clean"
check "$(flat .helloworld/allowlist.txt)" "a|y|z|" "  x stays off"

echo "== install"
R="$T/inst"; git init -q "$R"
python3 "$LM" install "$R" --check --here >/dev/null; check "$?" 1 "install --check in a repo without it: 1"
python3 "$LM" install "$R" --here >/dev/null; check "$?" 0 "install --here sets it, in the repo's own config"
git -C "$R" config --local --get merge.union.driver | grep -q "list-merge.* %O %A %B %P; s=\$?; .*\[ \$r = 129 \] && exec git merge-file --union %A %O %B; .*exit \$r$"
check "$?" 0 "  this file through its shebang, falling back to union"
check "$(git config --global --get merge.union.driver)" "" "  and never the global config"
python3 "$LM" install "$R" --check --here; check "$?" 0 "  and --check passes after"
git -C "$R" config --get merge.keel.driver | grep -q 'list-merge.* keel %O %A %B %P %L;'
check "$?" 0 "  the same install registers keel header merging"
git -C "$R" config --local --get merge.traps.driver | grep -q "list-merge.* %O %A %B %P; s=\$?; .*\[ \$r = 129 \] && exec git merge-file %A %O %B; .*exit \$r$"
check "$?" 0 "  and the traps driver, falling back to git's plain merge"
git -C "$R" config --local --get merge.traps.driver | grep -q -- '--union'; check "$?" 1 "  never to union"
git -C "$R" config --unset merge.traps.driver
python3 "$LM" install "$R" --check --here --union-only >/dev/null; check "$?" 1 "  union-only (restack's probe) requires the traps driver too"
python3 "$LM" install "$R" --here --union-only >/dev/null
python3 "$LM" install "$R" --check --here --union-only >/dev/null; check "$?" 0 "  and union-only install sets it"
git -C "$R" config --unset merge.keel.driver
python3 "$LM" install "$R" --check --here >/dev/null; check "$?" 1 "  --check notices a missing keel driver too"
python3 "$LM" install "$R" --here >/dev/null
git -C "$R" config merge.keel.driver 'my-plan-driver %O %A %B'
python3 "$LM" install "$R" --here >/dev/null
check "$(git -C "$R" config --get merge.keel.driver)" 'my-plan-driver %O %A %B' "  a custom keel driver is left alone"
python3 "$LM" install "$R" --check --here >/dev/null; check "$?" 1 "  --check reports that custom driver"
python3 "$LM" install "$R" --check --here --union-only >/dev/null; check "$?" 0 "  a union-only consumer accepts the custom keel driver"
git -C "$R" config --unset merge.union.driver
python3 "$LM" install "$R" --check --here --union-only >/dev/null; check "$?" 1 "  union-only still requires the union driver"
python3 "$LM" install "$R" --here --union-only >/dev/null
check "$(git -C "$R" config --get merge.keel.driver)" 'my-plan-driver %O %A %B' "  union-only install leaves keel alone"
python3 "$LM" install "$R" --force --here >/dev/null
python3 "$LM" install "$R" --check --here >/dev/null; check "$?" 0 "  --force replaces it"
R="$T/foreign"; git init -q "$R"; git -C "$R" config merge.union.driver "my-own %O %A %B"
python3 "$LM" install "$R" --here >/dev/null; check "$(git -C "$R" config --get merge.union.driver)" "my-own %O %A %B" \
  "a repo's own union driver is left alone"
python3 "$LM" install "$R" --here --force >/dev/null; git -C "$R" config --get merge.union.driver | grep -q list-merge; check $? 0 "  --force replaces it"
R="$T/glob"; git init -q "$R"; G3="$T/glob.gitconfig"; printf '[merge "union"]\n\tdriver = owners-own %%O %%A %%B\n' > "$G3"
GIT_CONFIG_GLOBAL="$G3" python3 "$LM" install "$R" --here >/dev/null
check "$(git -C "$R" config --local --get merge.union.driver)" "" "  and so is one the owner set globally"
cp "$LM" "$T/lm-noexec"; chmod -x "$T/lm-noexec"; R="$T/noexec"; git init -q "$R"
python3 "$T/lm-noexec" install "$R" --here --check >/dev/null; check "$?" 1 "a list-merge that is not executable fails --check"
python3 "$T/lm-noexec" install "$R" --here >/dev/null 2>&1; check "$?|$(git -C "$R" config --get merge.union.driver)" "2|" "  and is never installed"
setup "$T/gone" TODO.md "$TODO_BASE"; BASE=$(git -C "$R" rev-parse HEAD)
side main TODO.md "$TODO_BASE- [delta] **Delta** — d.
"; side work TODO.md "$TODO_BASE- [eps] **Eps** — e.
"
cp "$LM" "$T/lm-moved"; chmod +x "$T/lm-moved"; python3 "$T/lm-moved" install "$R" --here >/dev/null; rm -f "$T/lm-moved"
git -C "$R" rebase -q main >/dev/null 2>&1; check "$?" 0 "a driver whose file is gone merges as union, never jams"
check "$(grep -c '^- \[' "$R/TODO.md")" "5" "  every item kept"
# a copy in a linked worktree names the main checkout's, never its own: /finish removes a worktree
R="$T/wt"; git init -q "$R"; mkdir -p "$R/bin"; cp "$LM" "$R/bin/list-merge"; git -C "$R" add -A; git -C "$R" commit -qm m
git -C "$R" worktree add -q "$T/wt-linked" -b side
python3 "$T/wt-linked/bin/list-merge" install "$T/wt-linked" >/dev/null
check "$(git -C "$R" config --local --get merge.union.driver | grep -o '/[^ ]*list-merge' | head -1 | sed "s|$(cd "$T" && pwd -P)||;s|$T||")" "/wt/bin/list-merge" \
  "install from a worktree names the main checkout's copy"
python3 "$LM" >/dev/null 2>&1; check "$?" 2 "no arguments: usage, exit 2"

echo "== info/attributes (ships-default S2, R10) and merge=keel header probe"
# First: the attributes probe with merge=keel after list-merge install on a scratch clone with NO committed .gitattributes
R="$T/keel-probe"; git init -q "$R"
mkdir -p "$R/docs/sub"
PLAN='# Plan
Status: answered — 0 of 0 decisions answered · action plan: 0 of 2 steps done
Routed: 2026-01-01T00:00:00Z · page base · claude/test/base

## Action plan

- **S1 — First** · session `worker` · after: — · status: not started

- **S2 — Second** · session `worker` · after: S1 · status: not started
'
printf '%s' "$PLAN" > "$R/docs/plan-2026-01-01.md"
printf '%s' "$PLAN" > "$R/docs/sub/plan-2026-01-01.md"
git -C "$R" add -A && git -C "$R" commit -qm base
BASE=$(git -C "$R" rev-parse HEAD)
git -C "$R" checkout -q -b seed "$BASE"
sed -i.bak 's/page base · claude\/test\/base/page seed · claude\/test\/seed/' "$R/docs/plan-2026-01-01.md" "$R/docs/sub/plan-2026-01-01.md" && rm -f "$R/docs/plan-2026-01-01.md.bak" "$R/docs/sub/plan-2026-01-01.md.bak"
git -C "$R" commit -qam "Seed: routed"
git -C "$R" checkout -q main
sed -i.bak -e 's/Status: answered/Status: building/' -e 's/0 of 2 steps done/1 of 2 steps done/' \
  -e 's/after: — · status: not started/after: — · status: done 2026-01-02 claude\/test\/s1/' \
  "$R/docs/plan-2026-01-01.md" "$R/docs/sub/plan-2026-01-01.md" && rm -f "$R/docs/plan-2026-01-01.md.bak" "$R/docs/sub/plan-2026-01-01.md.bak"
git -C "$R" commit -qam "S1 landed"
git -C "$R" checkout -q seed
check "$([ -e "$R/.gitattributes" ] && echo yes || echo no)" "no" "keel probe: no committed .gitattributes"
python3 "$LM" install "$R" --check --here > "$T/ca.out"; check "$?" 1 "  --check fails before install (missing drivers and info/attributes)"
grep -q "info/attributes misses TODO.md, CHANGELOG.md, docs/\*\*/\*.md" "$T/ca.out"; check "$?" 0 "  --check names the missing info/attributes lines"
python3 "$LM" install "$R" --here > "$T/ca.out"; check "$?" 0 "  install --here succeeds"
grep -q "info/attributes (TODO.md, CHANGELOG.md, docs/\*\*/\*.md)" "$T/ca.out"; check "$?" 0 "  says what it added to info/attributes"
check "$(tr '\n' '|' < "$R/.git/info/attributes")" "TODO.md merge=union|CHANGELOG.md merge=union|docs/**/*.md merge=keel|" \
  "  writes exactly the R10 lines (never .helloworld/allowlist.txt)"
check "$(git -C "$R" check-attr merge -- docs/plan-2026-01-01.md docs/sub/plan-2026-01-01.md TODO.md CHANGELOG.md .helloworld/allowlist.txt | awk -F ': ' '{print $3}' | tr '\n' ' ')" \
  "keel keel union union unspecified " "  git check-attr resolves keel/union and leaves allowlist unspecified"
python3 "$LM" install "$R" --here > "$T/ca2.out"; check "$?|$(wc -c < "$T/ca2.out" | tr -d ' ')" "0|0" "  second install is quiet and idempotent"
python3 "$LM" install "$R" --check --here >/dev/null; check "$?" 0 "  --check passes after install"
git -C "$R" merge -q --no-edit main >/dev/null 2>&1; check "$?" 0 "  merge=keel via info/attributes settles Routed/Status header conflict cleanly"
grep -q "Status: building — 0 of 0 decisions answered · action plan: 1 of 2 steps done" "$R/docs/plan-2026-01-01.md"; check "$?" 0 "    top-level doc keeps main Status"
grep -q "page seed · claude/test/seed" "$R/docs/plan-2026-01-01.md"; check "$?" 0 "    and seed Routed"
grep -q "Status: building — 0 of 0 decisions answered · action plan: 1 of 2 steps done" "$R/docs/sub/plan-2026-01-01.md"; check "$?" 0 "    nested doc keeps main Status"
grep -q "page seed · claude/test/seed" "$R/docs/sub/plan-2026-01-01.md"; check "$?" 0 "    and seed Routed"
rm -f "$R/.git/info/attributes"
python3 "$LM" install "$R" --check --here > "$T/ca3.out"; check "$?" 1 "  removing info/attributes fails --check even with drivers set"
grep -q "info/attributes misses" "$T/ca3.out"; check "$?" 0 "  --check names the clone without info/attributes"

# Committed .gitattributes is never overridden (even with --force), and .helloworld/allowlist.txt is never written
R="$T/comm"; git init -q "$R"
printf 'TODO.md merge=custom\nCHANGELOG.md -merge\n' > "$R/.gitattributes"
mkdir -p "$R/docs"; printf '*.md merge=text\n' > "$R/docs/.gitattributes"
git -C "$R" add -A && git -C "$R" commit -qm attrs
python3 "$LM" install "$R" --here --force >/dev/null; check "$?" 0 "committed .gitattributes: install --force succeeds"
check "$([ -e "$R/.git/info/attributes" ] && cat "$R/.git/info/attributes" || echo none)" "none" \
  "  never writes a path committed .gitattributes sets (root or docs/.gitattributes)"
python3 "$LM" install "$R" --check --here >/dev/null; check "$?" 0 "  and --check passes without demanding info/attributes for them"

# Partial committed .gitattributes: only missing R10 lines written
R="$T/part"; git init -q "$R"
printf 'TODO.md merge=union\n' > "$R/.gitattributes"
git -C "$R" add -A && git -C "$R" commit -qm partial
python3 "$LM" install "$R" --here >/dev/null; check "$?" 0 "partial committed .gitattributes: install succeeds"
check "$(tr '\n' '|' < "$R/.git/info/attributes")" "CHANGELOG.md merge=union|docs/**/*.md merge=keel|" \
  "  writes only the paths committed .gitattributes did not set"
grep -q "allowlist" "$R/.git/info/attributes"; check "$?" 1 "  never writes .helloworld/allowlist.txt"

# --union-only writes only TODO.md and CHANGELOG.md, never docs/**/*.md
R="$T/uonly"; git init -q "$R"
python3 "$LM" install "$R" --here --union-only >/dev/null; check "$?" 0 "--union-only install succeeds"
check "$(tr '\n' '|' < "$R/.git/info/attributes")" "TODO.md merge=union|CHANGELOG.md merge=union|" \
  "  writes only TODO.md and CHANGELOG.md"
python3 "$LM" install "$R" --check --here --union-only >/dev/null; check "$?" 0 "  --check --union-only passes"
python3 "$LM" install "$R" --check --here >/dev/null; check "$?" 1 "  full --check still reports missing docs/**/*.md and keel driver"

# Owner's own info/attributes rule is left alone without --force, reported by --check, replaced with --force
R="$T/ownattr"; git init -q "$R"
mkdir -p "$R/.git/info"; printf 'TODO.md merge=mine\n' > "$R/.git/info/attributes"
python3 "$LM" install "$R" --here >/dev/null; check "$?" 0 "custom info/attributes: install leaves owner rule alone"
grep -q '^TODO\.md merge=mine$' "$R/.git/info/attributes"; check "$?" 0 "  owner's TODO.md merge=mine kept"
python3 "$LM" install "$R" --check --here > "$T/oa.out"; check "$?" 1 "  --check reports custom info/attributes"
grep -q "TODO.md merge=mine" "$T/oa.out"; check "$?" 0 "  naming it"
python3 "$LM" install "$R" --here --force >/dev/null; check "$?" 0 "  --force replaces it"
grep -q '^TODO\.md merge=union$' "$R/.git/info/attributes"; check "$?" 0 "  now TODO.md merge=union"
python3 "$LM" install "$R" --check --here >/dev/null; check "$?" 0 "  and --check passes"

# --force over a broader owner rule below ours: the later line wins in git, so ours goes last
printf '*.md merge=mine\n' > "$R/.git/info/attributes"
python3 "$LM" install "$R" --here --force >/dev/null; check "$?" 0 "  --force over a broader rule (*.md merge=mine): succeeds"
check "$(git -C "$R" check-attr merge -- TODO.md | awk -F ': ' '{print $3}')" "union" "  and TODO.md merges by union, as git reads it"
python3 "$LM" install "$R" --check --here >/dev/null; check "$?" 0 "  and --check passes"
python3 "$LM" install "$R" --here --force >/dev/null
check "$(grep -c '^TODO\.md merge=union$' "$R/.git/info/attributes")" "1" "  a second --force adds no second line"

# A git that fails while the committed .gitattributes is read writes nothing: it cannot say none is committed
R="$T/unread"; git init -q "$R"; echo 'TODO.md merge=binary' > "$R/.gitattributes"; git -C "$R" add -A && git -C "$R" commit -qm init
mkdir -p "$T/badgit"; realgit=$(command -v git)
for bad in ls-tree cat-file; do
  printf '#!/bin/sh\ncase " $* " in *" %s "*) exit 128;; esac\nexec %s "$@"\n' "$bad" "$realgit" > "$T/badgit/git"; chmod +x "$T/badgit/git"
  rm -f "$R/.git/info/attributes"
  ( PATH="$T/badgit:$PATH"; python3 "$LM" install "$R" --here ) > "$T/unread.out" 2>&1
  grep -q "the committed .gitattributes did not read" "$T/unread.out"; check "$?" 0 "git failing at $bad: said"
  check "$([ -s "$R/.git/info/attributes" ] && echo written || echo none)" "none" "  and nothing written over a rule it could not read"
done

# Linked worktree writes to the clone's common info/attributes, shared by every worktree
R="$T/wtattr"; git init -q "$R"; echo hi > "$R/f"; git -C "$R" add -A && git -C "$R" commit -qm init
git -C "$R" worktree add -q "$T/wtattr-link" -b side
python3 "$LM" install "$T/wtattr-link" --here >/dev/null; check "$?" 0 "linked worktree: install writes common info/attributes"
check "$(git -C "$R" check-attr merge -- docs/x.md TODO.md | awk -F ': ' '{print $3}' | tr '\n' ' ')" "keel union " \
  "  primary checkout sees keel and union"
check "$(git -C "$T/wtattr-link" check-attr merge -- docs/x.md TODO.md | awk -F ': ' '{print $3}' | tr '\n' ' ')" "keel union " \
  "  linked worktree sees keel and union"

# Round 1's review: a root rule aimed at a sub-path is the committed file's too; an owner's bytes stay as written;
# pr restack's driver probe asks the driver alone; a line this tool wrote goes once a committed rule takes the path
R="$T/wtsub"; git init -q "$R"; mkdir -p "$R/docs/legal" "$R/modules/x"
printf 'docs/legal/*.md -merge\nmodules/*/CHANGELOG.md merge=text\n' > "$R/.gitattributes"
echo a > "$R/docs/legal/a.md"; echo c > "$R/modules/x/CHANGELOG.md"; echo t > "$R/TODO.md"
git -C "$R" add -A && git -C "$R" commit -qm init
python3 "$LM" install "$R" --here >/dev/null; check "$?" 0 "root rules aimed at sub-paths: install succeeds"
check "$(tr '\n' '|' < "$R/.git/info/attributes")" "TODO.md merge=union|" "  writes only the pattern no committed rule sets"
check "$(git -C "$R" check-attr merge -- docs/legal/a.md modules/x/CHANGELOG.md | awk -F ': ' '{print $3}' | tr '\n' ' ')" \
  "unset text " "  the committed rules still decide their paths"
R="$T/wtbytes"; git init -q "$R"; echo hi > "$R/f"; git -C "$R" add -A && git -C "$R" commit -qm init
printf 'caf\351.txt -diff\r\n' > "$R/.git/info/attributes"
python3 "$LM" install "$R" --here >/dev/null; check "$?" 0 "an owner's non-UTF-8 CRLF line: install succeeds"
check "$(tail -1 "$R/.git/info/attributes" | od -An -tx1 | tr -d ' \n')" "636166e92e747874202d646966660d0a" "  its bytes kept as written"
check "$(head -1 "$R/.git/info/attributes")" "TODO.md merge=union" "  the new lines above it, so an owner's line keeps winning"
# round 2's review: an owner's narrower info/attributes rule keeps its paths
R="$T/wtowner"; git init -q "$R"; mkdir -p "$R/docs/legal"; echo a > "$R/docs/legal/a.md"; git -C "$R" add -A && git -C "$R" commit -qm init
printf 'docs/legal/*.md -merge\n' > "$R/.git/info/attributes"
python3 "$LM" install "$R" --here >/dev/null; check "$?" 0 "an owner's narrower info/attributes rule: install succeeds"
check "$(git -C "$R" check-attr merge -- docs/legal/a.md docs/x.md | awk -F ': ' '{print $3}' | tr '\n' ' ')" \
  "unset keel " "  the owner's rule keeps docs/legal; keel takes the rest of docs"
# round 2's review: info/attributes is shared, so a worktree's own branch rule never flips it; origin's main decides
R="$T/wtflip"; O="$T/wtflip.git"; git init -q --bare "$O"; git init -q "$R"; echo t > "$R/TODO.md"; mkdir -p "$R/docs/legal"; echo a > "$R/docs/legal/a.md"
git -C "$R" add -A && git -C "$R" commit -qm init && git -C "$R" branch -M main && git -C "$R" remote add origin "$O" && git -C "$R" push -q origin main && git -C "$R" fetch -q origin
git -C "$R" worktree add -q -b side "$T/wtflip-side" main
printf 'docs/legal/*.md -merge\n' > "$T/wtflip-side/.gitattributes"; git -C "$T/wtflip-side" add -A && git -C "$T/wtflip-side" commit -qm side
python3 "$LM" install "$R" --here >/dev/null; a1=$(md5 -q "$R/.git/info/attributes" 2>/dev/null || md5sum < "$R/.git/info/attributes")
python3 "$LM" install "$T/wtflip-side" --here >/dev/null; a2=$(md5 -q "$R/.git/info/attributes" 2>/dev/null || md5sum < "$R/.git/info/attributes")
python3 "$LM" install "$R" --here >/dev/null; a3=$(md5 -q "$R/.git/info/attributes" 2>/dev/null || md5sum < "$R/.git/info/attributes")
check "$([ "$a1" = "$a2" ] && [ "$a2" = "$a3" ] && echo same || echo flipped)" "same" "  installs from two worktrees leave the shared file as it is"
printf 'docs/legal/*.md -merge\n' > "$R/.gitattributes"; git -C "$R" add -A && git -C "$R" commit -qm legal && git -C "$R" push -q origin main && git -C "$R" fetch -q origin
git -C "$T/wtflip-side" reset -q --hard HEAD~1
python3 "$LM" install "$T/wtflip-side" --here >/dev/null
check "$(grep -c 'docs/\*\*/\*.md merge=keel' "$R/.git/info/attributes")" "0" "  a rule origin's main took drops the line, from a worktree whose HEAD predates it"
check "$(git -C "$R" check-attr merge -- docs/legal/a.md | awk -F ': ' '{print $3}')" "unset" "  main's rule decides its paths"
# the landing review (2026-12-11): main committing the same driver keeps the line for a branch seeded before it
R="$T/wtsame"; O="$T/wtsame.git"; git init -q --bare "$O"; git init -q "$R"; echo t > "$R/TODO.md"
git -C "$R" add -A && git -C "$R" commit -qm init && git -C "$R" branch -M main && git -C "$R" remote add origin "$O" && git -C "$R" push -q origin main && git -C "$R" fetch -q origin
git -C "$R" worktree add -q -b side "$T/wtsame-side" main
echo 'docs/**/*.md merge=keel' > "$R/.gitattributes"; git -C "$R" add -A && git -C "$R" commit -qm keel && git -C "$R" push -q origin main && git -C "$R" fetch -q origin
python3 "$LM" install "$T/wtsame-side" --here >/dev/null; check "$?" 0 "main commits the same keel rule: install from an older branch succeeds"
check "$(grep -c '^docs/\*\*/\*\.md merge=keel$' "$R/.git/info/attributes")" "1" "  the info line stays, so the older branch still merges docs by keel"
check "$(git -C "$T/wtsame-side" check-attr merge -- docs/x.md | awk -F ': ' '{print $3}')" "keel" "  the older branch sees keel"
R="$T/wtprobe"; git init -q "$R"; echo t > "$R/TODO.md"; echo 'TODO.md merge=union' > "$R/.gitattributes"
git -C "$R" add -A && git -C "$R" commit -qm init
python3 "$LM" install "$R" --here --union-only >/dev/null; rm -f "$R/.git/info/attributes"
python3 "$LM" install "$R" --check --here --union-only >/dev/null; check "$?" 0 "pr restack's probe (--check --union-only): the driver alone, no attributes asked"
R="$T/wtstale"; git init -q "$R"; echo t > "$R/TODO.md"; git -C "$R" add -A && git -C "$R" commit -qm init
python3 "$LM" install "$R" --here >/dev/null
echo 'TODO.md merge=binary' > "$R/.gitattributes"; git -C "$R" add -A && git -C "$R" commit -qm "own rule"
python3 "$LM" install "$R" --check --here >/dev/null; check "$?" 1 "a committed rule now sets TODO.md: --check names the line it overrides"
python3 "$LM" install "$R" --here >/dev/null; check "$?" 0 "  install succeeds"
grep -q '^TODO\.md merge=union$' "$R/.git/info/attributes"; check "$?" 1 "  and drops the line this tool wrote"
check "$(git -C "$R" check-attr merge -- TODO.md | awk -F ': ' '{print $3}')" "binary" "  the committed rule decides"

[ "$fails" -eq 0 ] && echo "list-merge: all passed" || echo "list-merge: $fails failed"
[ "$fails" -eq 0 ]
