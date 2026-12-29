#!/usr/bin/env bash
# Tests for bin/docs-index — a scratch repo with a map, records, a chart and live files that name
# them. Nothing outside the scratch folder is read or written. The nested-set cases need keel
# (an optional peer, G19): without it they are skipped, said in one line; tests/atlas.sh holds
# the case with keel absent.
#   bash modules/atlas/tests/docs-index.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
# BSD and GNU sed disagree on `-i ''` (GNU takes '' as the script and the real script as a file name); `-i.bak` and a rm work on both.
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: has [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }
DI() { python3 "$B/docs-index" "$@" --repo "$R"; }

R="$T/layer"; O="$T/other"
git init -q -b main "$R"; git -C "$R" config user.email t@t; git -C "$R" config user.name t
mkdir -p "$R/docs" "$R/bin" "$R/docs/handoff" "$R/sextant"
cat > "$R/docs/README.md" <<'EOF'
# docs — the map

mode: dry

| Topic | Chart | Records | Code |
| --- | --- | --- | --- |
| pickup | [pickup.md](pickup.md) | [pickup-a-2026-09-29.md](pickup-a-2026-09-29.md) · [pickup-b-2026-09-25.md](pickup-b-2026-09-25.md) | `bin/pickup` |
| memos | — | [memo-2026-09-20.md](memo-2026-09-20.md) | `bin/memo` |
EOF
printf '# Pickup\n\nWhat exists.\n\nRecords: [pickup-a-2026-09-29.md](pickup-a-2026-09-29.md) · [pickup-b-2026-09-25.md](pickup-b-2026-09-25.md)\n' > "$R/docs/pickup.md"
printf '# Pickup A\n\nBody of A, see [the chart](pickup.md), [B](pickup-b-2026-09-25.md) and [agents](../AGENTS.md).\n' > "$R/docs/pickup-a-2026-09-29.md"
printf '# Pickup B\n\nBody of B links [A](pickup-a-2026-09-29.md).\n' > "$R/docs/pickup-b-2026-09-25.md"
printf '# Memo\n\nBody.\n' > "$R/docs/memo-2026-09-20.md"
printf '#!/bin/sh\n# design: docs/pickup-a-2026-09-29.md (D2), not docs/pickup-a-2026-09-29.mdx\necho\n' > "$R/bin/pickup"
printf '# memo\n' > "$R/bin/memo"
printf '# Agents\n\nThe memo design: docs/memo-2026-09-20.md.\n' > "$R/AGENTS.md"
printf -- '- 2026-09-29 docs/pickup-a-2026-09-29.md launched\n' > "$R/log.md"
printf 'old entry names docs/pickup-a-2026-09-29.md\n' > "$R/sextant/2026-09-28.md"
printf 'brief: [A](../pickup-a-2026-09-29.md), kept: [here](./x.md)\n' > "$R/docs/handoff/2026-10-01-x.md"
git -C "$R" add -A; git -C "$R" commit -qm init

echo "mode and check"
check "$(DI mode)" dry "mode: the map's mode line"
check "$(python3 "$B/docs-index" mode --repo "$T")" none "  no map: none"
DI check > "$T/c1"; check $? 0 "check, not strict: exit 0"
has "$T/c1" "ok    3 records in 2 topics, 1 charts cross-linked, mode dry" "  a good map: ok, with its counts"
has "$T/c1" "3 record(s) without a banner" "  unbannered records: a note, not an error"
printf '# New\n\nx\n' > "$R/docs/new-2026-10-01.md"
DI check --strict > "$T/c2"; check $? 0 "a new record in docs/ without a row: --strict still passes"
has "$T/c2" "1 new record(s) not mapped yet (the next charts run maps them): new-2026-10-01.md" "  a note: the run maps it"
mkdir -p "$R/docs/record"; mv "$R/docs/new-2026-10-01.md" "$R/docs/record/"
DI check --strict > "$T/c2"; check $? 1 "an unmapped record in docs/record/: --strict exits 1"
has "$T/c2" "ERROR docs/record/new-2026-10-01.md has no row in docs/README.md" "  and names it"
rm -r "$R/docs/record"
sedi 's/ · \[pickup-b-2026-09-25.md\](pickup-b-2026-09-25.md)$//' "$R/docs/pickup.md"
DI check --strict > "$T/c3"; check $? 1 "a chart whose Records: lacks one of its row's: exit 1"
has "$T/c3" "Records: lacks pickup-b-2026-09-25.md" "  names the missing record"
git -C "$R" checkout -q docs/pickup.md

echo "banner"
DI banner pickup-a-2026-09-29.md pickup.md > /dev/null
check "$(sed -n 3p "$R/docs/pickup-a-2026-09-29.md")" "> **Record.** Current state: [docs/pickup.md](pickup.md). Below are the design and the decisions as they were made; an open item here is stale unless the chart says otherwise." "banner on line 3, pointing at its chart"
check "$(sed -n 4p "$R/docs/pickup-a-2026-09-29.md")" "" "  a blank line after it ends the quote"
check "$(DI banner pickup-a-2026-09-29.md pickup.md)" "unchanged docs/pickup-a-2026-09-29.md" "  again: unchanged (idempotent)"
check "$(git -C "$R" diff --numstat docs/pickup-a-2026-09-29.md | cut -f1,2)" "2	0" "  the diff is the banner and its blank line, nothing else"
DI banner memo-2026-09-20.md none > /dev/null
has "$R/docs/memo-2026-09-20.md" "> **Record.** No chart yet — the map [docs/README.md](README.md)" "no chart: the map variant"
DI banner pickup-b-2026-09-25.md none > /dev/null
DI check --strict > "$T/c4"; check $? 1 "a banner that disagrees with its row: exit 1"
has "$T/c4" "banner points at no chart, its row at docs/pickup.md" "  says which"
DI banner pickup-b-2026-09-25.md pickup.md > /dev/null
DI check --strict > /dev/null; check $? 0 "  rewritten in place: check passes"
git -C "$R" add -A; git -C "$R" commit -qm banners

printf '# Odd\ntext right under the title\n' > "$R/docs/odd-2026-09-21.md"
DI banner odd-2026-09-21.md none > /dev/null
check "$(sed -n 1p "$R/docs/odd-2026-09-21.md")|$(sed -n 3p "$R/docs/odd-2026-09-21.md" | cut -c1-13)|$(sed -n 5p "$R/docs/odd-2026-09-21.md")" "# Odd|> **Record.**|text right under the title" "a title with text under it: the banner goes below the title, never above"
printf '# Odd\n\n<!-- kn1 a b -->\n\n**Owner, 2026-09-22:** a note on the title\n\n> **Record.** Old words.\n\ntext\n\n## One\n' > "$R/docs/odd-2026-09-21.md"
DI banner odd-2026-09-21.md none > /dev/null
check "$(grep -c '^> \*\*Record' "$R/docs/odd-2026-09-21.md")|$(sed -n 7p "$R/docs/odd-2026-09-21.md" | cut -c1-28)" "1|> **Record.** No chart yet —" "a banner under a note on the title is rewritten, never doubled"
rm "$R/docs/odd-2026-09-21.md"

echo "move"
git -C "$R" branch -q claude/laptop/2026-10-01-busy
git -C "$R" switch -q claude/laptop/2026-10-01-busy
echo "edit" >> "$R/docs/memo-2026-09-20.md"; git -C "$R" commit -qam busy
git -C "$R" switch -q main
check "$(DI skips | cut -f1)" "docs/memo-2026-09-20.md" "skips: a record an unmerged branch edits"
DI banner memo-2026-09-20.md none > "$T/b1"; check $? 1 "banner on a record a branch edits: refused (R2)"
has "$T/b1" "refused docs/memo-2026-09-20.md: skipped — claude/laptop/2026-10-01-busy edits it" "  and says which branch"
git -C "$R" branch -q claude/laptop/2026-10-01-old-raw claude/laptop/2026-10-01-busy
check "$(DI skips | cut -f2)" "claude/laptop/2026-10-01-busy" "  a -raw backup (/finish's) is not a holder"
printf 'new, not committed: [A](pickup-a-2026-09-29.md)\n' > "$R/docs/extra.md"
DI move pickup-a-2026-09-29.md pickup-b-2026-09-25.md memo-2026-09-20.md > "$T/m1"
has "$R/docs/extra.md" "[A](record/pickup-a-2026-09-29.md)" "an untracked file's link: re-pointed too (the first build's map was one)"
rm "$R/docs/extra.md"
has "$T/m1" "refused memo-2026-09-20.md: skipped — claude/laptop/2026-10-01-busy edits it" "a record in the skip set: refused, with the branch"
[ -f "$R/docs/record/pickup-a-2026-09-29.md" ] && [ ! -e "$R/docs/pickup-a-2026-09-29.md" ]; check $? 0 "the others: moved to docs/record/"
check "$(git -C "$R" diff --cached -M --name-status | grep -c '^R.*docs/pickup-a-2026-09-29.md.*docs/record/pickup-a-2026-09-29.md')" 1 "  as a git mv (a staged rename)"
has "$R/bin/pickup" "design: docs/record/pickup-a-2026-09-29.md (D2)" "a live file's docs/<name>: rewritten"
has "$R/bin/pickup" "not docs/pickup-a-2026-09-29.mdx" "  a longer name that only starts the same: untouched"
has "$R/docs/README.md" "[pickup-a-2026-09-29.md](record/pickup-a-2026-09-29.md)" "the map's link: re-pointed"
has "$R/docs/pickup.md" "(record/pickup-b-2026-09-25.md)" "the chart's Records: link: re-pointed"
has "$R/docs/handoff/2026-10-01-x.md" "[A](../record/pickup-a-2026-09-29.md)" "a relative link from another folder: re-pointed"
has "$R/docs/handoff/2026-10-01-x.md" "[here](./x.md)" "  an unrelated link: left exactly as written"
has "$R/docs/record/pickup-a-2026-09-29.md" "[the chart](../pickup.md), [B](pickup-b-2026-09-25.md) and [agents](../../AGENTS.md)" "the moved record's own links: re-based"
has "$R/docs/record/pickup-a-2026-09-29.md" "Current state: [docs/pickup.md](../pickup.md)" "  its banner too"
has "$R/log.md" "docs/pickup-a-2026-09-29.md launched" "log.md: never rewritten (a record of its day)"
has "$R/sextant/2026-09-28.md" "names docs/pickup-a-2026-09-29.md" "sextant/: never rewritten"
DI check --strict > "$T/c5"; check $? 0 "after the move: check passes"
has "$T/c5" "1 mapped record(s) still in docs/" "  the skipped one: a note"
git -C "$R" add -A; git -C "$R" commit -qm moved
printf 'launched late: docs/pickup-b-2026-09-25.md and [B](../docs/pickup-b-2026-09-25.md)\n' > "$R/bin/late"
DI check --strict > "$T/c6"; check $? 1 "a live file naming a moved record by its old path: exit 1"
has "$T/c6" "ERROR bin/late names a record by the path it left" "  names the file"
check "$(DI relink)" "rewrote bin/late" "relink fixes it"
has "$R/bin/late" "docs/record/pickup-b-2026-09-25.md and [B](../docs/record/pickup-b-2026-09-25.md)" "  the path and the link"
rm "$R/bin/late"
mkdir -p "$R/docs/probe-2026-10-02/out" "$R/modules/wharf-runs/bin" "$R/modules/sextant/libexec"
printf '// grants: docs/pickup-b-2026-09-25.md\n' > "$R/bin/claude-host.c"
printf '// grants: docs/pickup-b-2026-09-25.md\n' > "$R/bin/sextant-host.c"
printf '// grants: docs/pickup-b-2026-09-25.md\n' > "$R/modules/wharf-runs/bin/claude-host.c"
printf '// grants: docs/pickup-b-2026-09-25.md\n' > "$R/modules/sextant/libexec/sextant-host.c"
printf 'evidence: docs/pickup-b-2026-09-25.md and [B](../../pickup-b-2026-09-25.md)\n' > "$R/docs/probe-2026-10-02/out/deps.txt"
cp "$R/bin/claude-host.c" "$T/host.before"; cp "$R/docs/probe-2026-10-02/out/deps.txt" "$T/deps.before"
DI check --strict > "$T/c7"; check $? 0 "the stamped hosts and a dated evidence folder naming a moved record: no ERROR"
check "$(DI relink)" "" "  relink rewrites none of them"
cmp -s "$R/bin/claude-host.c" "$T/host.before" && cmp -s "$R/bin/sextant-host.c" "$T/host.before"; check $? 0 "  bin/claude-host.c and bin/sextant-host.c: byte for byte as written"
cmp -s "$R/modules/wharf-runs/bin/claude-host.c" "$T/host.before" && cmp -s "$R/modules/sextant/libexec/sextant-host.c" "$T/host.before"; check $? 0 "  modules/ copies of claude-host.c and sextant-host.c: byte for byte as written (coding-scope S2)"
mkdir -p "$R/modules/wharf/templates/code" "$R/docs/sextant" "$R/modules/sextant/bin" "$R/modules/keel/tests"
printf '# from docs/pickup-b-2026-09-25.md\n' > "$R/modules/wharf/templates/code/pre-push"
printf ': > "$GN/docs/pickup-b-2026-09-25.md"\n' > "$R/modules/keel/tests/keel.sh"
printf 'memo: docs/pickup-b-2026-09-25.md\n' > "$R/docs/sextant/memos.md"
printf '# docs/pickup-b-2026-09-25.md\n' > "$R/modules/sextant/bin/tool"
check "$(DI relink)" "rewrote modules/sextant/bin/tool" "regatta's layout: a module's bin/ is relinked (coding-scope S7)"
has "$R/modules/wharf/templates/code/pre-push" "# from docs/pickup-b-2026-09-25.md" "  a module's templates/ (byte-compared where installed) stays as written"
has "$R/docs/sextant/memos.md" "memo: docs/pickup-b-2026-09-25.md" "  docs/sextant/'s moved-in records stay as written"
has "$R/modules/keel/tests/keel.sh" ': > "$GN/docs/pickup-b-2026-09-25.md"' "  a module's tests/ (a fixture's own docs/ folder) stays as written"
rm -rf "$R/modules/wharf/templates" "$R/docs/sextant" "$R/modules/sextant/bin" "$R/modules/keel"
cmp -s "$R/docs/probe-2026-10-02/out/deps.txt" "$T/deps.before"; check $? 0 "  docs/<topic>-<date>/: byte for byte as written"
printf 'undated: docs/pickup-b-2026-09-25.md\n' > "$R/docs/handoff/plain.txt"
check "$(DI relink)" "rewrote docs/handoff/plain.txt" "  an undated docs/ folder is still live"
rm -r "$R/bin/claude-host.c" "$R/bin/sextant-host.c" "$R/modules" "$R/docs/probe-2026-10-02" "$R/docs/handoff/plain.txt"
mkdir -p "$R/.claude" "$R/evolve" "$R/notes"
printf '{"in_place": ["evolve/", "notes", "page.md", "gone/", "docs/"], "records": ["docs/", "TODO.md"]}\n' > "$R/.claude/workflow.json"
printf '{"goal_ref": "docs/pickup-b-2026-09-25.md, docs/memo-2026-09-20.md"}\n' > "$R/evolve/f.json"
printf 'then: docs/pickup-b-2026-09-25.md\n' > "$R/notes/n.md"
DI check --strict > "$T/c8"; check $? 0 "the repo's own in_place folders naming a moved record: no ERROR, the entry with or without its slash (S14 D7)"
check "$(DI relink)" "" "  relink rewrites none of them"
printf 'page: docs/pickup-b-2026-09-25.md\n' > "$R/page.md"; printf 'x: docs/pickup-b-2026-09-25.md\n' > "$R/evolve.txt"
printf 'brief: docs/pickup-b-2026-09-25.md\n' > "$R/docs/handoff/plain.txt"
check "$(DI relink | tr '\n' ' ')" "rewrote docs/handoff/plain.txt rewrote evolve.txt rewrote page.md " \
      "  a file on in_place, a file beside the folder and docs/ on either list are still live"
printf '["evolve/"]\n' > "$R/.claude/workflow.json"
DI check --strict > "$T/c9" 2>&1; check $? 1 "a workflow.json that is no object: every folder is live, no crash"
has "$T/c9" "ERROR evolve/f.json names a record by the path it left" "  names the file"
printf '{"in_place": ["evolve/"]}\n' > "$R/.claude/workflow.json"; rm -r "$R/notes" "$R/page.md" "$R/evolve.txt" "$R/docs/handoff/plain.txt"
check "$(DI move pickup-a-2026-09-29.md; echo "rc=$?")" "refused pickup-a-2026-09-29.md: already in docs/record/
rc=1" "moving one already moved: refused, exit 1"

echo "move --section and --also"
git -C "$R" branch -q -D claude/laptop/2026-10-01-busy
git init -q -b main "$O"; git -C "$O" config user.email t@t; git -C "$O" config user.name t
printf 'see projects/layer/docs/memo-2026-09-20.md\nand (`layer` docs/memo-2026-09-20.md), (layer docs/memo-2026-09-20.md), layer `docs/memo-2026-09-20.md`\n' > "$O/index.md"
printf 'only prose: (`layer` docs/memo-2026-09-20.md)\n' > "$O/prose.md"
mkdir -p "$O/memory" "$O/.claude" "$O/modules/wharf-runs/bin"; printf 'then: projects/layer/docs/memo-2026-09-20.md\n' > "$O/memory/n.md"
printf '// projects/layer/docs/memo-2026-09-20.md\n' > "$O/modules/wharf-runs/bin/claude-host.c"
cp "$O/modules/wharf-runs/bin/claude-host.c" "$T/also-host.before"
printf '{"in_place": ["memory/"]}\n' > "$O/.claude/workflow.json"; git -C "$O" add -A; git -C "$O" commit -qm o
DI move memo-2026-09-20.md --section --also "$O" > "$T/m2"
has "$T/m2" "refused memo-2026-09-20.md: named in AGENTS.md, evolve/f.json, other/index.md, other/prose.md — moves at /embark" "--section: a record a live file outside docs/ or another repo names is refused — a prose-only form and an in_place folder included"
[ -f "$R/docs/memo-2026-09-20.md" ]; check $? 0 "  and stays where it is"
printf 'an earlier batch re-based: [m](../memo-2026-09-20.md)\n' >> "$R/docs/record/pickup-b-2026-09-25.md"
DI move memo-2026-09-20.md --also "$O" > /dev/null
has "$R/docs/record/pickup-b-2026-09-25.md" "[m](memo-2026-09-20.md)" "a moved record's ../ link to the record now beside it: set back"
has "$R/AGENTS.md" "docs/record/memo-2026-09-20.md" "the build's form: AGENTS.md rewritten"
has "$R/evolve/f.json" "docs/record/memo-2026-09-20.md" "  and a file already in its own in_place folder"
rm -r "$R/evolve" "$R/.claude"
has "$O/index.md" "layer/docs/record/memo-2026-09-20.md" "  and --also's repo"
has "$O/index.md" 'and (`layer` docs/record/memo-2026-09-20.md), (layer docs/record/memo-2026-09-20.md), layer `docs/record/memo-2026-09-20.md`' "  in its prose forms too"
has "$O/memory/n.md" "then: projects/layer/docs/memo-2026-09-20.md" "  but never that repo's records (in_place)"
cmp -s "$O/modules/wharf-runs/bin/claude-host.c" "$T/also-host.before"; check $? 0 "  nor a stamped launcher source in --also's repo"

echo "due"
git -C "$R" add -A; git -C "$R" commit -qm memo
echo "change" >> "$R/bin/memo"; git -C "$R" commit -qam "memo change"
check "$(DI due --since '1 hour ago' | grep '^pick')" "pick: memos, pickup" "due: the topics whose code changed, newest first"
check "$(DI due --since '1 hour ago' --max 1 | tail -1)" "skip: pickup (over the cap of 1)" "  over the cap: listed as skipped"
check "$(DI due --since '1 hour ago' --max 1 | grep '^pick')" "pick: memos" "  …and not picked again as the extra chartless slot"
check "$(DI due | head -1)" "since: 7 days ago" "since, before any charts run: 7 days"
git -C "$R" commit -q --allow-empty -m "Charts: 2026-09-27 — dry run"
check "$(DI due | head -1)" "since: 2026-09-27 00:00" "  after one: the run's own day from its subject, from midnight"
printf '# Late\n\nsee [b](../pickup-b-2026-09-25.md)\n' > "$R/docs/record/late-2026-09-30.md"
sedi 's#^| memos | — | #| memos | — | [late-2026-09-30.md](record/late-2026-09-30.md) · #' "$R/docs/README.md"
DI check --strict > "$T/c7"; check $? 1 "a moved record's link that resolves nowhere, its target in docs/record/: exit 1"
has "$T/c7" "docs/record/late-2026-09-30.md: link ../pickup-b-2026-09-25.md is broken" "  names the link"

echo "a nested set is one record row, and the Status line gives a review word (entry S5)"
if ! python3 "$B/../../regatta/bin/regatta" which keel >/dev/null 2>&1; then
  echo "  skip keel is not installed here — no set is known without it (G19; tests/atlas.sh covers that)"
else
S="$T/setrepo"; git init -q -b main "$S"; git -C "$S" config user.email t@t; git -C "$S" config user.name t
mkdir -p "$S/docs"
cat > "$S/docs/README.md" <<'EOF'
# docs — the map

mode: dry

| Topic | Chart | Records | Code |
| --- | --- | --- | --- |
| course | [course.md](course.md) | [course-2026-10-14.md](course-2026-10-14.md) | `bin/keel` |
EOF
printf '# Course\n\nWhat exists.\n\nRecords: [course-2026-10-14.md](course-2026-10-14.md) · [course-part-2026-10-14.md](course-part-2026-10-14.md)\n' > "$S/docs/course.md"
printf '# Course entry\n\nStatus: building — 2 of 2 decisions answered · action plan: 1 of 2 steps done · handed over 2026-10-14\n\n[part](course-part-2026-10-14.md)\n\n## Action plan\n\n- **S1 — a** · session `worker` · after: — · status: done 2026-10-14\n- **S2 — b** · session `worker` · after: S1 · status: not started\n' > "$S/docs/course-2026-10-14.md"
printf '# Course part\n\nStatus: building — 1 of 3 decisions answered · built by entry S1 (1 of 1 done) · handed over 2026-10-14\n' > "$S/docs/course-part-2026-10-14.md"
git -C "$S" add -A; git -C "$S" commit -qm init
python3 "$B/docs-index" check --repo "$S" > "$T/s1"
hasnt "$T/s1" "course-part-2026-10-14.md" "a component of a mapped entry: no note of its own, and the chart may name it"
has "$T/s1" "ok    1 records in 1 topics" "…the set counts as one record row"
python3 "$B/docs-index" reviews --write --repo "$S" > /dev/null
has "$S/docs/README.md" "[course-2026-10-14.md](course-2026-10-14.md) *reviewed*" "no banner tail: the map cell shows the Status line's word (every decision answered)"
sedi 's/2 of 2 decisions answered/1 of 2 decisions answered/' "$S/docs/course-2026-10-14.md"
python3 "$B/docs-index" reviews --write --repo "$S" > /dev/null
has "$S/docs/README.md" "(course-2026-10-14.md) *partial*" "…and follows the count"
sedi 's/^| course |.*$/| course | [course.md](course.md) | [course-2026-10-14.md](course-2026-10-14.md) · [course-part-2026-10-14.md](course-part-2026-10-14.md) | `bin\/keel` |/' "$S/docs/README.md"
sedi 's/^Records: .*$/Records: [course-2026-10-14.md](course-2026-10-14.md)/' "$S/docs/course.md"
python3 "$B/docs-index" check --strict --repo "$S" > "$T/s2"; check $? 1 "a component listed in the row itself still has to be in its chart (the old way is unchanged)"
has "$T/s2" "Records: lacks course-part-2026-10-14.md" "  and says so"
fi

echo "reads"
TD="$T/transcripts"; mkdir -p "$TD"
rd() { printf '{"type":"assistant","message":{"content":[{"type":"tool_use","id":"%s","name":"Read","input":{"file_path":"/x/layer/docs/%s"}}]}}\n{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"%s","content":"%s"}]}}\n' "$1" "$2" "$1" "$3"; }
{ rd a record/x-2026-09-01.md 'l1\nl2\nl3'; rd b pickup.md 'l1'; } > "$TD/2026-09-28-aaaa1111.jsonl"
rd c y-2026-09-02.md 'l1\nl2' > "$TD/2026-09-29-bbbb2222.jsonl"
rd d y-2026-09-02.md 'l1' > "$TD/2026-09-20-cccc3333.jsonl"
DI reads --since 2026-09-27 --dir "$TD" > "$T/r1"
has "$T/r1" "record      2 reads        5 lines    2 sessions" "reads: records in the window, lines from the tool result"
has "$T/r1" "chart       1 reads        1 lines    1 sessions" "  a chart read"
has "$T/r1" "sessions reading a record but no map or chart: 1" "  the session that read only a record (R3's count)"

echo "the skip set against the original walk; its callers and a keel stamp at 2,000 refs"
python3 "$B/../tests/test_skip_set.py" "$T" || fails=$((fails+1))

[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; exit 1; }
