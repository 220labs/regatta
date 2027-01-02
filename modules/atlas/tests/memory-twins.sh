#!/usr/bin/env bash
# shellcheck disable=SC2319 # a case reads the test it just ran: its status is the verdict checked
# knowledge-home where open repos share a folder name: the home named by path, what waits until the folder
# they shared is split, `split` itself, a twin that comes later or goes, and a path name another repo has.
# Fixtures only, in a scratch home, projects folder, registry, vault and login dirs. No network.
#   bash modules/atlas/tests/memory-twins.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
T=$(mktemp -d) && [ -n "$T" ] || exit 2
T=$(cd "$T" && pwd -P); trap 'rm -rf "$T"' EXIT   # physical: the tool reports resolved paths
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(ATLAS[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset XDG_DATA_HOME
export HOME="$T/u" REGATTA_CONFIG="$T/cfg" ACCOUNTS_FILE="$T/accounts.json"; P="$T/u/projects"; mkdir -p "$P" "$T/cfg/wharf-runs"
echo h1 > "$T/cfg/wharf-runs/host"; echo '{"accounts": []}' > "$ACCOUNTS_FILE"
fails=0
S="$T/root"; mkdir -p "$S/modules"; cp -R "$ROOT/modules/regatta" "$ROOT/modules/atlas" "$S/modules/"
KH="python3 $S/modules/atlas/bin/knowledge-home"

slug() { python3 -c "import re,sys;print(re.sub('[^A-Za-z0-9]','-',sys.argv[1]))" "$1"; }
memof() { echo "$1/projects/$(slug "$P/$2")/memory"; }                       # login dir, key
plain() { local m; m=$(memof "$1" "$2"); mkdir -p "$m"; echo "$4" > "$m/$3"; }   # login dir, key, file, text
linked() { local m; m=$(memof "$1" "$2"); mkdir -p "$(dirname "$m")"; ln -s "$3" "$m"; }
to() { readlink "$(memof "$1" "$2")" 2>/dev/null || echo none; }
# a case's own registry, vault and login dir: use <name> <key>…, each key an open repo checked out here
use() {
  local k r=""; V="$T/$1-v"; L="$T/$1-l"; mkdir -p "$V/memory" "$L/projects"; export ATLAS_VAULT="$V" CLAUDE_REPOS_JSON="$T/$1.json"; shift
  for k in "$@"; do r="$r${r:+, }\"$k\": {}"; [ -d "$P/$k" ] || { mkdir -p "$P/$k"; git -C "$P/$k" init -q -b main; }; done
  echo "{\"repos\": {$r}, \"scopes\": {}}" > "$CLAUDE_REPOS_JSON"
}
tree() { (cd "$1" && find . -print | LC_ALL=C sort && find . -type f -print | LC_ALL=C sort | while IFS= read -r f; do echo "$f"; cat "$f"; done) | shasum; }
names() { LC_ALL=C ls "$1" | tr '\n' ' '; }   # by bytes, whatever the locale

echo "no shared folder: each twin's home is its key with / as -, a repo with no twin keeps its name"
use a x/film oss/film x/loner tools
for k in x/film:x-film oss/film:oss-film x/loner:loner tools:tools; do
  check "$($KH where "$P/${k%:*}" | cut -f1)" "$V/memory/${k#*:}" "where ${k%:*}"
done
plain "$L" x/film x.md x; plain "$L" oss/film o.md o; plain "$L" x/loner l.md l
$KH adopt --all --config-dir "$L" >/dev/null; check $? 0 "adopt --all: exit 0"
check "$(cat "$V/memory/x-film/x.md" "$V/memory/oss-film/o.md" "$V/memory/loner/l.md" | tr '\n' ' ')" "x o l " "  each one's notes in its own home"
check "$(to "$L" x/film) $(to "$L" oss/film)" "$V/memory/x-film $V/memory/oss-film" "  and linked there"
b=$(tree "$V"); check "$($KH adopt --all --quiet --config-dir "$L" 2>&1)|$([ "$b" = "$(tree "$V")" ]; echo $?)" "|0" "  a second run says and changes nothing"
$KH check --config-dir "$L" >/dev/null; check $? 0 "  check is clean"

check "$(cat "$V/memory/film/MEMORY.md")" "- [oss/film's notes](../oss-film/MEMORY.md) — has its memory there: another repo is named film too
- [x/film's notes](../x-film/MEMORY.md) — has its memory there: another repo is named film too" "  the plain name leads to both, for every host"
use a1 poly oss/poly; plain "$L" poly p.md p; plain "$L" oss/poly o.md o; L2="$T/a1-l2"; plain "$L2" poly q.md q
check "$($KH adopt --all --dry-run --config-dir "$L" | grep -c 'would lead\|would merge .*memory/poly ')|$(names "$V/memory")" "2|" "one at the projects folder's top: the dry run says the same, and writes nothing"
$KH adopt --all --quiet --config-dir "$L" >/dev/null; b=$(tree "$V")
check "$($KH adopt --all --quiet --config-dir "$L" 2>&1)|$([ "$b" = "$(tree "$V")" ]; echo $?)|$(to "$L" poly)|$(to "$L" oss/poly)" "|0|$V/memory/poly|$V/memory/oss-poly" "  linked, and a second run is silent: its own notes are no shared folder"
$KH adopt --all --quiet --config-dir "$L2" >/dev/null; check "$?|$(cat "$V/memory/poly/q.md")|$(to "$L2" oss/poly)" "0|q|$V/memory/oss-poly" "  a login dir that comes later: merged and linked"
out=$($KH check --config-dir "$L" --config-dir "$L2"); check "$?|$(echo "$out" | grep -c 'split poly')" "0|0" "  check is clean, no split asked for"
use a1 oss/poly; check "$($KH where "$P/oss/poly" | cut -f1)" "$V/memory/oss-poly" "  the top one gone from the registry: the other keeps its home"
use a2 y/lone; mkdir -p "$V/memory/y-lone"; echo z > "$V/memory/y-lone/z.md"
check "$($KH where "$P/y/lone" | cut -f1)" "$V/memory/lone" "a repo that never had a twin: its own name, whatever folder has its path name"

echo "a folder both wrote: nothing is linked, moved or merged until it is split"
use b x/film oss/film; F="$V/memory/film"; mkdir -p "$F" "$V/memory/oss-film"
printf -- '- [Export](export.md) — the export\n- [Both](both.md) — two\n  a line under it\n- [Cut](cut.md) — cut\n- [Plain](plain.md) — see [Export](export.md)\nA line of prose on [the export](export.md).\n' > "$F/MEMORY.md"
printf 'oss/film exports by [the cut](cut.md) and [plain](plain.md)\n' > "$F/export.md"
printf 'x/film and oss/film differ\n' > "$F/both.md"
printf 'in projects/x/film, see [export](export.md)\n' > "$F/cut.md"
printf 'the film repo, [export](export.md)\n' > "$F/plain.md"
printf 'an older oss-film note\n' > "$V/memory/oss-film/export.md"; printf -- '- [Mine](export.md) — older\n' > "$V/memory/oss-film/MEMORY.md"
linked "$L" x/film "$F"; plain "$L" oss/film new.md "a new one"
b=$(tree "$V"); out=$($KH adopt --all --config-dir "$L"); rc=$?
check "$rc|$(echo "$out" | grep -c 'shares the vault.s memory/film with .*split film')" "0|2" "adopt --all: both passed by, the verb named"
check "$($KH adopt --all --quiet --config-dir "$L" 2>&1)" "" "  --quiet, the hook's form: silent"
check "$([ "$b" = "$(tree "$V")" ]; echo $?)|$(to "$L" x/film)|$(cat "$(memof "$L" oss/film)/new.md")" "0|$F|a new one" "  the vault, the link and the plain folder as they were"
$KH adopt "$P/oss/film" --config-dir "$L" >/dev/null 2>&1; check "$?|$(cat "$(memof "$L" oss/film)/new.md")" "1|a new one" "  adopt by hand: refused alike"
out=$($KH check --config-dir "$L"); check "$?|$(echo "$out" | grep -c 'split film')" "0|2" "  check: two notes, no fault"

echo "split: a dry run first, then only what names one repo alone"
out=$($KH split film); check "$?|$([ "$b" = "$(tree "$V")" ]; echo $?)" "0|0" "without --apply: exit 0, nothing written"
check "$(echo "$out" | grep -c 'would move .*cut.md')|$(echo "$out" | grep -c 'would keep both.*export.md .* .*oss-film/export.from-film.md')|$(echo "$out" | grep -c '  left ')|$(echo "$out" | grep -c 'left .*MEMORY.md — 1 lines of its own')" "1|1|3|1" \
  "  it names the move, the second version, the two left and the index's own line"
check "$(echo "$out" | grep -c 'names x/film: in projects/x/film, see')" 1 "  and the words it goes by"
$KH split film --apply --dry-run >/dev/null; check "$([ "$b" = "$(tree "$V")" ]; echo $?)" 0 "  --dry-run wins over --apply"
$KH split film --apply >/dev/null; check $? 0 "--apply: exit 0"
check "$(names "$F")|$(names "$V/memory/x-film")|$(names "$V/memory/oss-film")" \
  "MEMORY.md both.md plain.md |MEMORY.md cut.md |MEMORY.md export.from-film.md export.md " "  the two versions side by side, the undecided notes left"
check "$(cat "$V/memory/oss-film/export.md")" "an older oss-film note" "  the home's own version untouched"
check "$(cat "$V/memory/oss-film/export.from-film.md")" "oss/film exports by [the cut](../x-film/cut.md) and [plain](../film/plain.md)" "  a moved note's links follow what moved and what stayed"
check "$(cat "$V/memory/x-film/cut.md")|$(cat "$F/plain.md")" \
  "in projects/x/film, see [export](../oss-film/export.from-film.md)|the film repo, [export](../oss-film/export.from-film.md)" "  and the other notes' links to it"
check "$(cat "$F/MEMORY.md")" "- [Both](both.md) — two
  a line under it
- [Plain](plain.md) — see [Export](../oss-film/export.from-film.md)
A line of prose on [the export](../oss-film/export.from-film.md).
- [oss/film's notes](../oss-film/MEMORY.md) — has its memory there: another repo is named film too
- [x/film's notes](../x-film/MEMORY.md) — has its memory there: another repo is named film too" "  the old index keeps what stayed and leads to both homes"
check "$(grep -c '(export.from-film.md)' "$V/memory/oss-film/MEMORY.md")|$(grep -c '(export.md) — older' "$V/memory/oss-film/MEMORY.md")|$(grep -c '(../film/MEMORY.md)' "$V/memory/oss-film/MEMORY.md")" "1|1|1" \
  "  a home's index holds its line, the note's, and where the undecided are"
b=$(tree "$V"); out=$($KH split film --apply); check "$?|$([ "$b" = "$(tree "$V")" ]; echo $?)|$(echo "$out" | grep -c '  left ')" "0|0|3" "a second run changes nothing and lists the same again"
out=$($KH check --config-dir "$L"); check "$(echo "$out" | grep -c 're-points it to')" 1 "check: the link to the old folder is adopt's to re-point"
$KH adopt --all --quiet --config-dir "$L" >/dev/null; check "$?|$(to "$L" x/film)|$(to "$L" oss/film)" "0|$V/memory/x-film|$V/memory/oss-film" "adopt --all, on any host once the vault is there: both linked to their own home"
check "$(cat "$V/memory/oss-film/new.md")|$(names "$F")" "a new one|MEMORY.md both.md plain.md " "  the plain folder merged into its own, the old folder not touched"
b=$(tree "$V"); check "$($KH adopt --all --quiet --config-dir "$L" 2>&1)|$([ "$b" = "$(tree "$V")" ]; echo $?)" "|0" "  a second run says and changes nothing"
out=$($KH check --config-dir "$L"); check "$?|$(echo "$out" | grep -c 'memory/film still holds notes .*split film')" "0|1" "  check: no fault, the undecided noted once"
check "$($KH split film --rest x/film --apply >/dev/null; echo $?)|$(names "$F")|$([ -f "$V/memory/x-film/both.md" ]; echo $?)" "0|MEMORY.md |0" "--rest: a person gives the undecided to one repo"
check "$(grep -c 'A line of prose on \[the export\](../oss-film/export.from-film.md)' "$V/memory/x-film/MEMORY.md")|$(grep -vc 'has its memory there' "$F/MEMORY.md")" "1|0" "  the index's own line with them, its link followed"
b=$(tree "$V"); $KH split film --rest x/film --apply >/dev/null; check "$([ "$b" = "$(tree "$V")" ]; echo $?)|$($KH check --config-dir "$L" | grep -c 'split film')" "0|0" "  again: nothing changes, and check is clean"

echo "what a session writes through the old link after the split"
use h x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/a.md"; linked "$L" x/film "$F"
$KH split film --apply >/dev/null; echo late > "$F/late.md"
out=$($KH adopt --all --config-dir "$L"); check "$(echo "$out" | grep -c 'a link only; .*memory/film still holds notes')|$(to "$L" x/film)|$(grep -c '(../film/MEMORY.md)' "$V/memory/x-film/MEMORY.md")" "1|$V/memory/x-film|1" "adopt says so, and the home's index leads back to it"
check "$($KH check --config-dir "$L" | grep -c 'memory/film still holds notes')" 1 "  check names it until it is placed"

echo "an index as people write them"
use i x/solo oss/solo; F="$V/memory/solo"; mkdir -p "$F/sub"
for n in "my note.md" "v(1).md" a.md b.md; do echo "x/solo" > "$F/$n"; done; echo s > "$F/sub/s.md"; echo "oss/solo" > "$F/o.md"; ln -s o.md "$F/l.md"
printf -- '# Solo\n\nAlways ship by make.\n- [Mine](my note.md)\n- [V](v(1).md)\n- [A](a.md) — a\n  not on Linux\n- [B](b.md) — b\n  not on Linux\n- [Sub](sub/s.md) — s\n' > "$F/MEMORY.md"
$KH split solo --rest x/solo --apply >/dev/null; check "$?|$(names "$F")|$(names "$V/memory/x-solo")" "0|MEMORY.md |MEMORY.md a.md b.md l.md my note.md sub v(1).md " "names with a space or a parenthesis, a folder, a link: all given to the repo"
x="$V/memory/x-solo/MEMORY.md"; check "$(grep -c '(my note.md)\|(v(1).md)\|(sub/s.md)\|Always ship by make' "$x")|$(grep -c 'not on Linux' "$x")" "4|2" "  each with its index line, two like lines both kept"
check "$(cat "$V/memory/x-solo/l.md")" "oss/solo" "  the link still reads the note that went to the other home"

echo "a twin at the projects folder's top: the shared folder is its home"
use c poly oss/poly; F="$V/memory/poly"; mkdir -p "$F"
echo "only oss/poly here" > "$F/a.md"; echo "poly, not oss/poly" > "$F/b.md"; echo "in projects/poly" > "$F/c.md"; echo "nothing said" > "$F/d.md"
linked "$L" poly "$F"; linked "$L" oss/poly "$F"
out=$($KH split poly --apply); check "$?|$(echo "$out" | grep -c '  left ')|$(echo "$out" | grep -c 'left .*b.md .*poly, which may be any of them')" "0|2|1" "its bare name beside the other's key is a doubt"
check "$(names "$F")|$(names "$V/memory/oss-poly")" "MEMORY.md b.md c.md d.md |MEMORY.md a.md " "  only the other's note moved"
$KH adopt --all --quiet --config-dir "$L" >/dev/null; check "$?|$(to "$L" poly)|$(to "$L" oss/poly)" "0|$F|$V/memory/oss-poly" "  the first stays linked, the other is re-pointed"
check "$(python3 -B - "$S/modules/atlas/bin/knowledge-home" "$V" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(kh)
print([f.name for k in ("oss/poly", "poly") for f in kh.vault_folders(k, sys.argv[2], *kh.registry())])
PY
)" "['oss-poly', 'poly']" "  a reader of one repo's memory is not given the other's"
$KH check --config-dir "$L" >/dev/null; check $? 0 "  check is clean"

echo "a twin that comes later, and one that goes"
use d x/solo; plain "$L" x/solo s.md "says no name"; $KH adopt --all --quiet --config-dir "$L" >/dev/null; check "$(to "$L" x/solo)" "$V/memory/solo" "alone: its folder name"
use d x/solo oss/solo; plain "$L" oss/solo o.md o; b=$(tree "$V")
$KH adopt --all --quiet --config-dir "$L" >/dev/null; check "$?|$(to "$L" x/solo)|$(to "$L" oss/solo)|$([ "$b" = "$(tree "$V")" ]; echo $?)" "0|$V/memory/solo|none|0" "the twin registered: both wait, the first one's link and notes as they were"
$KH split solo --rest x/solo --apply >/dev/null; $KH adopt --all --quiet --config-dir "$L" >/dev/null
check "$(to "$L" x/solo)|$(cat "$V/memory/x-solo/s.md")|$(to "$L" oss/solo)" "$V/memory/x-solo|says no name|$V/memory/oss-solo" "split --rest gives the folder to the one that was there"
use d x/solo; $KH adopt --all --quiet --config-dir "$L" >/dev/null; check "$?|$($KH where "$P/x/solo" | cut -f1)|$(to "$L" x/solo)" "0|$V/memory/x-solo|$V/memory/x-solo" "the twin gone: the home it has stays"

echo "refused: a path name another repo has, a confidential repo of the name, a wrong word"
use e x/film oss/film x-film; plain "$L" x/film x.md x; plain "$L" x-film y.md y; plain "$L" oss/film o.md o
rm -rf "$P/x-film"   # on another host only: here it would share x/film's login folder too, refused before this
out=$($KH adopt --all --config-dir "$L"); check "$?|$(echo "$out" | grep -c 'memory/x-film, is also x-film.s — rename a checkout')|$(names "$V/memory")" "0|1|film oss-film " "x/film beside a repo x-film: not linked, its twin is"
check "$(grep -c "x-film" "$V/memory/film/MEMORY.md")" 0 "  the plain name leads to no home of another repo"
out=$($KH check --config-dir "$L"); check "$?|$(echo "$out" | grep -c 'rename a checkout')" "0|1" "  check notes it"
$KH where "$P/x/film" >/dev/null 2>&1; check $? 1 "  where names no home"
mkdir -p "$V/memory/film"; echo n > "$V/memory/film/n.md"; $KH split film --apply >/dev/null 2>&1; check "$?|$(names "$V/memory/film")" "1|MEMORY.md n.md " "  split refuses, nothing moved"
use f x/film oss/film conf-knowledge conf/film; mkdir -p "$V/memory/film"; echo "oss/film" > "$V/memory/film/n.md"
echo '{"repos": {"x/film": {}, "oss/film": {}, "conf-knowledge": {}, "conf/film": {}}, "scopes": {"conf": {"repos": ["conf-knowledge", "conf/film"], "confidential": true}}}' > "$CLAUDE_REPOS_JSON"
out=$($KH split film --apply 2>&1); check "$?|$(echo "$out" | grep -c conf/film)|$(names "$V/memory")" "1|0|film " "a confidential repo of the name: split refuses, not naming it"
use j x/film oss/film; plain "$L" x/film x.md x; $KH adopt --all --quiet --config-dir "$L" >/dev/null
use j x/film y/x-film; plain "$L" y/x-film y.md y; $KH adopt --all --quiet --config-dir "$L" >/dev/null
check "$?|$(names "$V/memory/x-film")|$($KH where "$P/x/film" 2>/dev/null)" "0|x.md |" "a repo named like a home another kept after its twin went: never merged into it"
echo '{"repos": {"y/x-film": {}, "conf-knowledge": {}, "x/film": {}}, "scopes": {"conf": {"repos": ["conf-knowledge", "x/film"], "confidential": true}}}' > "$CLAUDE_REPOS_JSON"
rm -rf "$P/conf-knowledge"; $KH adopt --all --quiet --config-dir "$L" >/dev/null 2>&1; check "$(to "$L" y/x-film)" none "  nor linked to it once that one is confidential"
use b x/film oss/film; $KH split film --rest tools >/dev/null 2>&1; check $? 1 "--rest a repo of another name: refused"
$KH split nope >/dev/null 2>&1; check $? 1 "a name no two repos share: refused"

echo "a former twin turned confidential: its notes leave the vault, on the next host from its history"
use k x/film oss/film conf-knowledge; git init -q -b main "$V"; mkdir -p "$P/conf-knowledge/memory"
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
plain "$L" x/film x.md secret; $KH adopt --all --quiet --config-dir "$L" >/dev/null; mkdir -p "$L/projects/$(slug "$P/old/film")"; ln -s "$V/memory/x-film" "$L/projects/$(slug "$P/old/film")/memory"
git -C "$V" add -A; git -C "$V" commit -qm one; git -C "$V" clone -q . "$T/k-v2"; L2="$T/k-l2"; linked "$L2" x/film "$T/k-v2/memory/x-film"; L3="$T/k-l3"; linked "$L3" x/film "$T/k-v2/memory/film"
echo '{"repos": {"x/film": {}, "oss/film": {}, "conf-knowledge": {}}, "scopes": {"conf": {"repos": ["conf-knowledge", "x/film"], "confidential": true}}}' > "$CLAUDE_REPOS_JSON"
N="$P/conf-knowledge/memory/film"; $KH adopt "$P/x/film" --config-dir "$L" >/dev/null
check "$?|$(cat "$N/x.md")|$([ -e "$V/memory/x-film" ]; echo $?)|$(to "$L" x/film)" "0|secret|1|$N" "moved into the node from its path name, a stale login link no bar"
rm -rf "$N"; git -C "$T/k-v2" rm -qr memory/x-film; git -C "$T/k-v2" commit -qm gone
$KH adopt "$P/x/film" --config-dir "$L2" --config-dir "$L3" --vault "$T/k-v2" >/dev/null
check "$?|$(cat "$N/x.md" 2>/dev/null)|$(to "$L2" x/film)|$(to "$L3" x/film)" "0|secret|$N|$N" "  another host: restored and linked, from the home or the folder once shared"

echo "a move that fails part-way: the index follows what moved, and the folder still counts as shared"
use g x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/a.md"; echo "oss/film" > "$F/b.md"; printf -- '- [A](a.md) — a\n- [B](b.md) — b\n' > "$F/MEMORY.md"
cat > "$T/fail.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(kh)
real = kh.move
def move(a, b):
    if a.name == "b.md":
        raise OSError(28, "No space left on device")
    real(a, b)
kh.move = move
sys.exit(kh.main(["split", "film", "--apply"]))
PY
python3 -B "$T/fail.py" "$S/modules/atlas/bin/knowledge-home" >/dev/null 2>&1; rc=$?
check "$rc|$(names "$F")|$(cat "$F/MEMORY.md")|$(cat "$V/memory/x-film/a.md")" "1|MEMORY.md b.md |- [B](b.md) — b|x/film" "exit 1, no line to a note that moved, none lost"
check "$($KH adopt --all --config-dir "$L" | grep -c 'split film')" 2 "  both still wait"
$KH split film --apply >/dev/null; check "$?|$(names "$V/memory/oss-film")|$(grep -c '(b.md)' "$V/memory/oss-film/MEMORY.md")" "0|MEMORY.md b.md |1" "  the next run ends it, its line once"

use g2 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film, [b](b.md)" > "$F/a.md"; echo "oss/film, [a](a.md)" > "$F/b.md"; printf -- '- [A](a.md) — a\n- [B](b.md) — b\n' > "$F/MEMORY.md"
sed 's/^    real(a, b)$/    real(a, b); __import__("os")._exit(9)/; s/if a.name == "b.md"/if False/' "$T/fail.py" > "$T/kill.py"
python3 -B "$T/kill.py" "$S/modules/atlas/bin/knowledge-home" >/dev/null 2>&1; check "$?|$(names "$F")" "9|MEMORY.md b.md " "killed right after a move"
$KH split film --apply >/dev/null; check "$?|$(names "$F")|$(grep -c '(a.md)' "$F/MEMORY.md")|$(cat "$V/memory/x-film/a.md")|$(cat "$V/memory/oss-film/b.md")" \
  "0|MEMORY.md |0|x/film, [b](../oss-film/b.md)|oss/film, [a](../x-film/a.md)" "  the next run finishes it, index and links"
cat > "$T/live.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(kh)
real, index, once = kh.write_whole, kh.Path(sys.argv[2]), []
def write(path, *a):
    if path == index and not once:   # a session adds its line between the read and the replace
        once.append(1)
        with open(index, "a") as f:
            f.write("- [Live](live.md) — just now\n")
    return real(path, *a)
kh.write_whole = write
sys.exit(kh.main(["split", "film", "--apply"]))
PY
use g3 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/a.md"; printf -- '- [A](a.md) — a\n' > "$F/MEMORY.md"
python3 -B "$T/live.py" "$S/modules/atlas/bin/knowledge-home" "$F/MEMORY.md" >/dev/null; check "$?|$(grep -c 'Live' "$F/MEMORY.md")|$(grep -c '(a.md)' "$F/MEMORY.md")" "0|1|0" "a line a session writes during the split is kept"

echo "whose home a folder is: its own record, whatever becomes of the index line"
# reg <conf keys, comma-separated> <open key>…: the registry again, the named keys now a confidential scope's beside its node
reg() {
  local k r='"conf-knowledge": {}' c="" x; x=$1; shift
  for k in $(echo "$x" | tr ',' ' '); do r="$r, \"$k\": {}"; c="$c, \"$k\""; done
  for k in "$@"; do r="$r, \"$k\": {}"; done
  for k in $(echo "$x" | tr ',' ' ') conf-knowledge; do [ -d "$P/$k" ] || { mkdir -p "$P/$k"; git -C "$P/$k" init -q -b main; }; done
  rm -rf "$P/conf-knowledge/memory"; mkdir -p "$P/conf-knowledge/memory"
  echo "{\"repos\": {$r}, \"scopes\": {\"conf\": {\"repos\": [\"conf-knowledge\"$c], \"confidential\": true}}}" > "$CLAUDE_REPOS_JSON"
}
all() { $KH adopt --all --show-confidential --config-dir "$L" 2>&1; }
N="$P/conf-knowledge/memory"
use m1 poly oss/poly; plain "$L" poly p.md "in projects/poly"; plain "$L" oss/poly o.md o; all >/dev/null
check "$(cat "$V/memory/poly/.home" "$V/memory/oss-poly/.home" | tr '\n' ' ')" "poly oss/poly " "each home names its repo"
printf -- '- [oss/poly notes](../oss-poly/MEMORY.md) — the other repo\n' > "$V/memory/poly/MEMORY.md"; L="$T/m1-l2"; plain "$L" oss/poly n.md n
check "$(all | grep -c 'shares the vault')|$(to "$L" oss/poly)|$(grep -c oss-poly "$V/memory/poly/MEMORY.md")" "0|$V/memory/oss-poly|1" "the line reworded: a later login dir is linked, no second line"
rm "$V/memory/poly/MEMORY.md"; L="$T/m1-l3"; plain "$L" oss/poly m.md m; all >/dev/null
check "$(to "$L" oss/poly)|$(grep -c oss-poly "$V/memory/poly/MEMORY.md")" "$V/memory/oss-poly|1" "  dropped: linked all the same, and the line is back"
use m2 "x/film(1)" "oss/film(1)"; F="$V/memory/film(1)"; mkdir -p "$F"; echo "x/film(1) here" > "$F/a.md"; $KH split "film(1)" --rest "x/film(1)" --apply >/dev/null
check "$(all | grep -c 'split film')|$(to "$L" "x/film(1)")|$($KH split "film(1)" | grep -c would)" "0|$V/memory/x-film(1)|0" "a name with a parenthesis settles too"
use m3 poly oss/poly; plain "$L" poly p.md p; plain "$L" oss/poly o.md o; all >/dev/null
where_of() { python3 -B - "$S/modules/atlas/bin/knowledge-home" "$V" "$1" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(kh)
print(*(f.name for f in kh.vault_folders(sys.argv[3], sys.argv[2], *kh.registry())))
PY
}
use m3 oss/poly; check "$(where_of oss/poly)" "oss-poly" "the top one gone from the registry: a reader of the other is not given its folder"
reg poly oss/poly; check "$(where_of oss/poly)" "oss-poly" "  nor once it is confidential"
out=$(all); check "$?|$(to "$L" poly)|$(cat "$N/poly/p.md")|$([ -e "$V/memory/poly" ]; echo $?)|$([ -e "$N/poly/.home" ]; echo $?)" "0|$N/poly|p|1|1" "the top one confidential: it leaves the vault by itself, its twin has a home"
check "$($KH where "$P/oss/poly" | cut -f1)|$(all | grep -c '✗')|$($KH check --config-dir "$L" | grep -c poly)" "$V/memory/oss-poly|0|0" "  and the other keeps its own, with the folder and its line gone"

echo "a shared folder's leftovers: only what may be the repo's"
use n1 poly oss/poly; F="$V/memory/poly"; mkdir -p "$F"; echo "only oss/poly here" > "$F/a.md"; echo "in projects/poly" > "$F/c.md"; linked "$L" poly "$F"; linked "$L" oss/poly "$F"
$KH split poly --apply >/dev/null; out=$(all); check "$(echo "$out" | grep -c 'still holds')|$(grep -c 'Older notes' "$V/memory/oss-poly/MEMORY.md")|$($KH check --config-dir "$L" | grep -c 'still holds')" "0|0|0" "the folder is the other's home by now: its notes are no leftovers"
echo "oss/poly late" > "$F/late.md"; check "$($KH check --config-dir "$L" | grep -c 'memory/poly still holds notes .*split poly')" 1 "  a late one that names this repo is"
$KH split poly --apply >/dev/null; check "$(names "$V/memory/oss-poly")|$($KH check --config-dir "$L" | grep -c 'still holds')" "MEMORY.md a.md late.md |0" "  and split takes it over"
use n2 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/x.md"; echo "says nothing" > "$F/secret.md"; linked "$L" x/film "$F"; $KH split film --apply >/dev/null
use n2 x/film; check "$($KH split film >/dev/null; echo $?)|$($KH split film --rest x/film | grep -c 'would move .*secret.md')" "0|1" "a twin gone from the registry: split still sorts what it left"
reg x/film oss/film; out=$(all); check "$?|$(echo "$out" | grep -c '✗ .*memory/film, which film once shared')|$(to "$L" x/film)|$(cat "$N/film/x.md")|$(grep -c 'Older notes' "$N/film/MEMORY.md")" "1|1|$N/film|x/film|0" \
  "a former twin turned confidential: linked to its node, what may be its named, no line that leads to itself"
out=$($KH check --config-dir "$L"); check "$?|$(echo "$out" | grep -c "✗ .*memory/film still holds notes that may be x/film's")" "1|1" "  check faults it until a person sorts them"
mv "$F/secret.md" "$N/film/"; check "$($KH check --config-dir "$L" | grep -c 'memory/film still')" 0 "  and then no more"

echo "a folder that only leads elsewhere is no one's memory"
use o1 x/film oss/film; plain "$L" x/film x.md x; all >/dev/null; reg conf/film x/film oss/film; linked "$L" conf/film "$V/memory/film"
out=$(all); check "$?|$(to "$L" conf/film)|$([ -f "$V/memory/film/MEMORY.md" ]; echo $?)" "0|$N/film|0" "a confidential repo's link to it goes to the node, the lines stay"
use o2 poly oss/poly; mkdir -p "$V/memory/polyold"; echo old > "$V/memory/polyold/p.md"; linked "$L" poly "$V/memory/polyold"
check "$($KH adopt --all --dry-run --config-dir "$L" | grep -c 'would rehome .*memory/poly ')" 1 "an old link of the top one: the dry run says rehome"
out=$(all); check "$?|$(cat "$V/memory/poly/p.md")|$(grep -c oss-poly "$V/memory/poly/MEMORY.md")|$(to "$L" poly)|$([ -e "$V/memory/polyold" ]; echo $?)" "0|old|1|$V/memory/poly|1" "  and the real run does it, the line to its twin kept"
use o3 x/film oss/film; all >/dev/null; mkdir -p "$P/z/film"; git -C "$P/z/film" init -q -b main; plain "$L" z/film z.md z
$KH adopt "$P/z/film" --config-dir "$L" >/dev/null; check "$?|$(cat "$V/memory/film/z.md")|$(to "$L" z/film)" "0|z|$V/memory/film" "a repo the registry lacks moves into it"

echo "a confidential repo that may own the folder, or a home the notes would go to"
use p1 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/s.md"; reg film x/film oss/film; b=$(tree "$V")
out=$($KH split film --rest x/film --apply 2>&1); check "$?|$([ "$b" = "$(tree "$V")" ]; echo $?)|$(echo "$out" | grep -c '1 confidential repo ')" "1|0|1" "its whole key is the folder's name: refused, counted"
use p2 x/film oss/film; F="$V/memory/film"; mkdir -p "$F" "$V/memory/x-film"; echo "x/film" > "$F/a.md"; echo secret > "$V/memory/x-film/s.md"; reg conf/x-film x/film oss/film; b=$(tree "$V")
out=$($KH split film --apply 2>&1); check "$?|$([ "$b" = "$(tree "$V")" ]; echo $?)|$(echo "$out" | grep -c x-film)" "1|0|0" "its name is a twin's path name: refused, nothing written, not named"
rm "$F/a.md"; plain "$L" oss/film o.md o; all >/dev/null; check "$(grep -c x-film "$F/MEMORY.md")|$(to "$L" oss/film)|$([ -e "$V/memory/x-film/.home" ]; echo $?)" "0|$V/memory/oss-film|1" "  nor does adopt lead there or call that folder a twin's"

echo "--rest: the index's own text goes as one block"
use q1 x/solo oss/solo; F="$V/memory/solo"; mkdir -p "$F"; echo "x/solo" > "$F/a.md"; echo "oss/solo" > "$F/o.md"
printf -- '# Solo\n\n- Staging:\n  - ask before a deploy\n- Production:\n  - ask before a deploy\n\n## Never do\n```\nforce push\n```\nmake ship\n```\n- [O](o.md) — o\n## Notes\n- [A](a.md) — a\n' > "$F/MEMORY.md"
grep -v '(o.md)' "$F/MEMORY.md" > "$T/q1"; $KH split solo --rest x/solo --apply >/dev/null
check "$(cat "$V/memory/x-solo/MEMORY.md")" "$(cat "$T/q1")" "headings, fences, repeats and its notes' lines in their order"
check "$(grep -vc 'has its memory there' "$F/MEMORY.md")|$(cat "$V/memory/oss-solo/MEMORY.md")" "0|- [O](o.md) — o" "  nothing of it left behind, the other's line with the other"
use q2 x/solo oss/solo; F="$V/memory/solo"; mkdir -p "$F" "$V/memory/oss-solo"; echo "oss/solo" > "$F/cut, final.md"; echo own > "$V/memory/oss-solo/cut, final.md"; echo "oss/solo" > "$F/a.md"; ln -s a.md "$F/l.md"
printf -- '- [Cut](cut,%%20final.md) — cut\n' > "$F/MEMORY.md"; $KH split solo --apply >/dev/null
check "$(head -1 "$V/memory/oss-solo/MEMORY.md")|$(grep -c Cut "$F/MEMORY.md")" "- [Cut](cut%2C%20final.from-solo.md) — cut|0" "a pointer only partly encoded goes with its note, and follows its second name"
check "$(cat "$F/l.md")" "oss/solo" "a link that stays still reads the note that moved"
$KH split solo --rest x/solo --apply >/dev/null; check "$(cat "$V/memory/x-solo/l.md")" "oss/solo" "  and once it moves too"

echo "a run cut short is finished from its own record alone"
use r1 x/film oss/film; F="$V/memory/film"; mkdir -p "$F" "$V/memory/oss-film" "$V/memory/x-film"; echo "x/film" > "$F/k.md"; printf -- '- [Style](style.md) — x/film: tabs, always\n' > "$F/MEMORY.md"
echo "tabs never" > "$V/memory/oss-film/style.md"; echo "[style](style.md)" > "$V/memory/x-film/n.md"; $KH split film --apply >/dev/null
check "$(grep -c Style "$V/memory/oss-film/MEMORY.md")|$(cat "$V/memory/x-film/n.md")|$(grep -c Style "$F/MEMORY.md")" "0|[style](style.md)|1" "a home's own note of a like name is no moved one"
use r2 x/film oss/film; F="$V/memory/film"; mkdir -p "$F" "$V/memory/oss-film"; echo "x/film, [b](b.md)" > "$F/a.md"; echo "oss/film, [a](a.md)" > "$F/b.md"; printf -- '- [A](a.md) — a\n- [B](b.md) — b\n' > "$F/MEMORY.md"; echo mine > "$V/memory/oss-film/a.md"
python3 -B "$T/kill.py" "$S/modules/atlas/bin/knowledge-home" >/dev/null 2>&1; out=$($KH split film)
check "$(echo "$out" | grep -c 'would line .*\[A\](a.md)')|$(all | grep -c 'shares the vault')" "1|2" "killed after a move: the dry run names the line it owes, and both still wait"
$KH split film --apply >/dev/null; check "$?|$(cat "$V/memory/oss-film/b.md")|$(cat "$V/memory/x-film/a.md")|$(grep -c '(a.md)' "$F/MEMORY.md")|$(LC_ALL=C ls -A "$F" | tr '\n' ' ')" \
  "0|oss/film, [a](../x-film/a.md)|x/film, [b](../oss-film/b.md)|0|MEMORY.md " "  the next run ends it, the other home's own a.md left out of it"
use r3 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/a.md"; echo "oss/film, [a](a.md)" > "$F/b.md"
python3 -B "$T/fail.py" "$S/modules/atlas/bin/knowledge-home" >/dev/null 2>&1; check "$?|$(cat "$F/b.md")" "1|oss/film, [a](../x-film/a.md)" "stopped by a full disk, a link already followed"
$KH split film --apply >/dev/null; check "$(names "$V/memory/oss-film")" "MEMORY.md b.md " "  the link's own words are no doubt: the next run moves it"
use r4 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film, [p](p.md)" > "$F/a.md"; echo plain > "$F/p.md"; $KH split film --apply >/dev/null; $KH split film --rest oss/film --apply >/dev/null
check "$(cat "$V/memory/x-film/a.md")" "x/film, [p](../oss-film/p.md)" "a note moved by a later split: what moved before it still finds it"

echo "the build review's round of 2026-12-28: a line, a home or a link that is another's"
use s1 poly oss/poly regatta; F="$V/memory/poly"; mkdir -p "$F" "$V/memory/regatta"; echo r > "$V/memory/regatta/r.md"; echo "the key rotates on Mondays" > "$F/d.md"
printf -- '- [Fleet rules](../regatta/MEMORY.md) — read first\n- [D](d.md) — d\n' > "$F/MEMORY.md"; linked "$L" poly "$F"; linked "$L" oss/poly "$F"; b=$(tree "$V/memory/poly")
$KH adopt --all --quiet --config-dir "$L" >/dev/null; check "$(to "$L" oss/poly)|$([ "$b" = "$(tree "$V/memory/poly")" ]; echo $?)|$($KH check --config-dir "$L" | grep -c 'split poly')" "$F|0|2" "a line to another project's index is no sign of a split: both wait"
check "$($KH split poly | grep -c '1 lines of its own')" 1 "  split counts it as the index's own"
$KH split poly --rest oss/poly --apply >/dev/null; check "$(cat "$V/memory/oss-poly/MEMORY.md")" "- [Fleet rules](../regatta/MEMORY.md) — read first
- [D](d.md) — d" "  and --rest takes it along"
use s2 x/film; F="$V/memory/film"; mkdir -p "$F"; echo '- [Fleet rules](../regatta/MEMORY.md) — ask first' > "$F/MEMORY.md"; linked "$L" x/film "$F"; reg x/film; all >/dev/null
check "$(grep -c 'ask first' "$N/film/MEMORY.md")|$([ -e "$F" ]; echo $?)" "1|1" "a confidential repo's index of such lines alone leaves the vault"
use s3 x/film oss/film; plain "$L" x/film x.md x; all >/dev/null; rm -rf "$P/y"; use s3 y/x-film; L="$T/s3-l2"; plain "$L" y/x-film y.md y
out=$(all); check "$?|$(LC_ALL=C ls "$V/memory/x-film" | grep -c md)|$(echo "$out" | grep -c "is also x/film's — register x/film again")" "0|1|1" "a home that names a repo the registry lacks: no other is merged into it"
$KH where "$P/y/x-film" >/dev/null 2>&1; check $? 1 "  where names no home"
use s4 x/film oss/film; plain "$L" x/film x.md secret; all >/dev/null; for r in reg use; do
  if [ $r = reg ]; then reg x/film oss/film foo; else use s4 foo oss/film; fi
  mkdir -p "$P/foo"; [ -d "$P/foo/.git" ] || git -C "$P/foo" init -q -b main; L="$T/s4-$r"; linked "$L" foo "$V/memory/x-film"; $KH adopt "$P/foo" --config-dir "$L" >/dev/null 2>&1
  check "$(cat "$V/memory/x-film/x.md")|$([ -e "$V/memory/foo/x.md" ]; echo $?)" "secret|1" "a link to the home of a repo since confidential, or gone, is no old home ($r)"
done
use s5 x/film oss/film; mkdir -p "$V/memory/x-film" "$V/memory/film"; echo secret > "$V/memory/x-film/s.md"; reg conf/x-film x/film oss/film; check "$(where_of x/film)" "film" "a reader is not given a home a confidential repo may own"
use s5 x/film oss/film y/x-film; check "$(where_of x/film)" "film" "  nor one that is another open repo's"
use s6 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo s > "$F/s.md"; linked "$L" x/film "$F"; reg conf/film x/film oss/film
out=$($KH check --config-dir "$L"); check "$?|$(echo "$out" | grep -c "✗ .*memory/film, which may hold the memory of confidential conf/film")|$(echo "$out" | grep -c 'until .knowledge-home split')" "1|1|0" "an open repo's link into a folder a confidential one may own is a fault, twin or not, and no split is advised"

echo "  what is left for a person is named"
use t1 x/poly; F="$V/memory/poly"; mkdir -p "$F"; echo "says nothing" > "$F/s.md"; linked "$L" x/poly "$F"; use t1 x/poly poly
$KH split poly --apply >/dev/null; out=$(all); check "$(echo "$out" | grep -c 'rehome .*memory/poly still holds notes')|$(grep -c 'Older notes' "$V/memory/x-poly/MEMORY.md")|$(to "$L" x/poly)" "1|1|$V/memory/x-poly" \
  "a twin at the top, notes that name no repo: said as the link is re-pointed, and the new home leads back"
check "$(all | grep -c 'still holds')|$($KH check --config-dir "$L" | grep -c 'still holds')" "0|0" "  once: the folder is the top one's home"
use t2 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/a.md"; : > "$F/.gitkeep"; echo t > "$F/.knowledge-home-tmp-9"; $KH split film --apply >/dev/null; all >/dev/null
check "$($KH split film | grep -c left)|$($KH check --config-dir "$L" | grep -c 'still holds')" "0|0" "a dot file is no note"
use t3 x/film oss/film; plain "$L" x/film x.md x; all >/dev/null; use t3 y/film; F="$V/memory/film"; plain "$L" y/film y.md y; all >/dev/null; check "$(to "$L" y/film)|$(cat "$F/y.md")" "$F|y" "a third repo of the name works from the folder once the twins are gone"
use t3 x/film y/film; all >/dev/null; check "$(to "$L" y/film)|$(to "$L" x/film)|$([ -e "$V/memory/y-film/.home" ]; echo $?)|$($KH check --config-dir "$L" | grep -c 'y/film shares .*split film')" "$F|$V/memory/x-film|1|1" "  one registered again: it keeps its link until the split"
$KH split film --rest y/film --apply >/dev/null; all >/dev/null; check "$(to "$L" y/film)|$(cat "$V/memory/y-film/y.md")" "$V/memory/y-film|y" "  which gives it its home"
use t4 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; for n in a b c; do echo "x/film" > "$F/$n.md"; done; printf -- '- **[B](b.md)** — b\n  under it\n1. [A](a.md) — a\n- [C](c.md) — c\n' > "$F/MEMORY.md"; cp "$F/MEMORY.md" "$T/t4"
$KH split film --apply >/dev/null; check "$(LC_ALL=C sort "$V/memory/x-film/MEMORY.md")" "$(LC_ALL=C sort "$T/t4")" "a numbered line, or one with its link in bold, goes with its note"

echo "  a run cut short, or a session writing meanwhile"
use u1 poly oss/poly; mkdir -p "$V/memory/polyold"; for n in a b c; do echo $n > "$V/memory/polyold/$n.md"; done; linked "$L" poly "$V/memory/polyold"
sed 's/^sys.exit.*/sys.exit(kh.main(["adopt", "--all", "--config-dir", sys.argv[2]]))/' "$T/fail.py" > "$T/fail2.py"; python3 -B "$T/fail2.py" "$S/modules/atlas/bin/knowledge-home" "$L" >/dev/null 2>&1; rc=$?
all >/dev/null; check "$rc|$?|$(names "$V/memory/poly")|$(to "$L" poly)" "1|0|MEMORY.md a.md b.md c.md |$V/memory/poly" "a merge into a home of lines alone, stopped by a full disk: the next run ends it"
use u2 x/film oss/film; F="$V/memory/film"; mkdir -p "$F" "$V/memory/x-film"; echo "x/film, see [b](b.md)" > "$F/a.md"; echo nothing > "$F/b.md"
sed 's/^real = kh.move$/real = kh.os.unlink/; s/^def move(a, b):$/def cut(a):/; s/a.name == "b.md"/str(a).endswith("film\/a.md")/; s/raise OSError.*/__import__("os")._exit(9)/; s/    real(a, b)/    real(a)/; s/^kh.move = move/kh.os.unlink = cut/' "$T/fail.py" > "$T/cut.py"
python3 -B "$T/cut.py" "$S/modules/atlas/bin/knowledge-home" >/dev/null 2>&1; check "$?|$([ "$F/a.md" -ef "$V/memory/x-film/a.md" ]; echo $?)" "9|0" "killed between a move's link and its unlink"
$KH split film --apply >/dev/null; check "$(cat "$V/memory/x-film/a.md")|$(names "$F")" "x/film, see [b](../film/b.md)|MEMORY.md b.md " "  the next run ends the move, its links followed"
cat > "$T/meanwhile.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(kh)
real, film = kh.take, kh.Path(sys.argv[2])
def take(e, *a):   # a session writes right before the entry is taken
    if e.name == "same.md":
        e.write_text(e.read_text() + "a new line\n")
    else:
        (film / "MEMORY.md").write_text("- [A](a.md) — a, and never on Fridays\n")
    return real(e, *a)
kh.take = take
sys.exit(kh.main(["split", "film", "--apply"]))
PY
use u3 x/film oss/film; F="$V/memory/film"; mkdir -p "$F" "$V/memory/x-film"; echo "x/film" | tee "$F/same.md" > "$V/memory/x-film/same.md"; echo "x/film" > "$F/a.md"; echo '- [A](a.md) — a' > "$F/MEMORY.md"
python3 -B "$T/meanwhile.py" "$S/modules/atlas/bin/knowledge-home" "$F" >/dev/null; check "$(grep -c 'a new line' "$F/same.md")|$(grep -c Fridays "$V/memory/x-film/MEMORY.md")|$(grep -c Fridays "$F/MEMORY.md")" "1|1|0" "a note edited since it was found the same stays, a line reworded goes with its note as it reads"

echo "the build review's second round"
use v1 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film and oss/film: differ" > "$F/both.md"; $KH split film --apply >/dev/null; all >/dev/null
reg "" x/film oss/film film; mkdir -p "$P/film"; [ -d "$P/film/.git" ] || git -C "$P/film" init -q -b main; plain "$L" film f.md f; all >/dev/null
check "$([ -e "$F/f.md" ]; echo $?)|$(cat "$(memof "$L" film)/f.md")|$($KH check --config-dir "$L" | grep -c ' film shares .*split film')" "1|f|1" "a repo at the top that comes after the split waits: the notes left there are not its own"
use v2 x/film oss/film; plain "$L" x/film x.md x; all >/dev/null; mkdir -p "$P/z/x-film"; git -C "$P/z/x-film" init -q -b main
for how in none empty; do
  [ $how = none ] || mkdir -p "$(memof "$L" z/x-film)"
  $KH adopt "$P/z/x-film" --config-dir "$L" > "$T/v2" 2>&1; check "$?|$(to "$L" z/x-film)|$(grep -c "also the memory of x/film" "$T/v2")" "1|none|1" "a checkout the registry lacks is not linked into a repo's own home ($how)"
done
use v3 poly oss/poly; F="$V/memory/poly"; mkdir -p "$F"; python3 - "$F" <<'PY'
import sys
names = [f"note-number-{i}.md" for i in range(400)]
for n in names:
    open(f"{sys.argv[1]}/{n}", "w").write("projects/poly\n")
open(f"{sys.argv[1]}/MEMORY.md", "w").write("".join(f"- [{n}]({n}) — a note\n" for n in names))
PY
$KH split poly --apply >/dev/null; all >/dev/null
check "$(python3 - "$KH" "$L" <<'PY'
import resource, shlex, subprocess, sys
subprocess.run([*shlex.split(sys.argv[1]), "adopt", "--all", "--quiet", "--config-dir", sys.argv[2]], check=True, stdout=subprocess.DEVNULL)
u = resource.getrusage(resource.RUSAGE_CHILDREN)
print("quick" if u.ru_utime + u.ru_stime < 8 else f"{u.ru_utime + u.ru_stime:.0f} s of CPU")
PY
)" quick "a settled home of 400 notes costs a session start little"
use v4 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/a.md"; echo "oss/film" > "$F/b.md"; echo '- [A](a.md), [B](b.md) — both' > "$F/MEMORY.md"; $KH split film --apply >/dev/null
check "$(cat "$V/memory/x-film/MEMORY.md")|$(cat "$V/memory/oss-film/MEMORY.md")" "- [A](a.md), [B](../oss-film/b.md) — both|- [A](../x-film/a.md), [B](b.md) — both" "a line about two notes goes with each"
use v5 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "oss/film" > "$F/b.md"; ln -s b.md "$F/l.md"
sed 's/^real = kh.move$/real = kh.heal/; s/^def move(a, b):$/def heal(*a):/; s/^    if .*/    if True:/; s/raise OSError.*/__import__("os")._exit(9)/; s/^    real(a, b)/    real(*a)/; s/^kh.move = move/kh.heal = heal/; s/\["split", "film", "--apply"\]/["split", "film", "--rest", "x\/film", "--apply"]/' "$T/fail.py" > "$T/heal.py"
python3 -B "$T/heal.py" "$S/modules/atlas/bin/knowledge-home" >/dev/null 2>&1; rc=$?; $KH split film --rest x/film --apply >/dev/null; check "$rc|$(cat "$V/memory/x-film/l.md")" "9|oss/film" "killed between a symlink's move and its re-pointing: the next run re-points it"
use v6 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo s > "$F/s.md"; echo t > "$F/t.md"; $KH split film --apply >/dev/null; n=$(cat "$V/memory/"*-film/MEMORY.md | grep -c 'Older notes')
mv "$F/s.md" "$V/memory/x-film/"; $KH split film --rest oss/film --apply >/dev/null; check "$n|$(cat "$V/memory/"*-film/MEMORY.md | grep -c 'Older notes')" "2|0" "once every note is told apart no index sends its repo to the old folder"
use v6b x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo s > "$F/s.md"; $KH split film --apply >/dev/null; mv "$F/s.md" "$V/memory/x-film/"; $KH split film --apply >/dev/null
check "$(cat "$V/memory/"*-film/MEMORY.md | grep -c 'Older notes')|$($KH split film --apply)" "0|  ok      memory/film: nothing to move" "  nor where a person moved the last by hand; and a split with nothing to do says so"
use v7 x/Film oss/film; all >/dev/null; all >/dev/null; check "$(cd "$V/memory" && LC_ALL=C ls -d [Ff]ilm | wc -l | tr -d ' ')" 1 "names that differ in case alone: one folder leads to both homes"
use v8 x/film oss/film; plain "$L" x/film x.md x; all >/dev/null; use v8 y/film; F="$V/memory/film"; plain "$L" y/film y.md y; all >/dev/null; use v8 x/film y/film; A=$L; L="$T/v8-other"; mkdir -p "$L/projects"
all >/dev/null; b=$([ -e "$V/memory/y-film/.home" ]; echo $?); L=$A; all >/dev/null; check "$b|$(to "$L" y/film)" "1|$F" "a host with no link to the old folder does not settle it for the one that works from there"
use v9 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/a.md"; printf -- '- [A](a.md) - a\r\n  under it\r\nprose one\r\n' > "$F/MEMORY.md"; $KH split film --rest x/film --apply >/dev/null; check "$(grep -c 'under it' "$V/memory/x-film/MEMORY.md")" 1 "Windows line ends: an entry of two lines is written once"
use v10 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/a.md"; printf '["a.md", "x-fi' > "$F/.knowledge-home-split"
sed 's/a.name == "b.md"/a.name == "a.md"/; s/raise OSError.*/(real(a, b), __import__("os")._exit(9))/' "$T/fail.py" > "$T/row.py"; python3 -B "$T/row.py" "$S/modules/atlas/bin/knowledge-home" >/dev/null 2>&1
check "$?|$(tail -n 1 "$F/.knowledge-home-split")" '9|["a.md", "x-film", "a.md", "move"]' "a journal row cut short does not swallow the next"

echo "the build review's third round: a repo that joins twins already settled"
use w1 poly oss/poly; plain "$L" poly p.md p; plain "$L" oss/poly o.md o; all >/dev/null; use w1 poly oss/poly x/poly; plain "$L" x/poly x.md secret; all >/dev/null
check "$(cat "$V/memory/x-poly/.home")|$(grep -c '(../x-poly/MEMORY.md)' "$V/memory/poly/MEMORY.md")|$($KH split poly | grep -c would)" "x/poly|1|0" "a third one beside a top-level repo with notes: its home names it, and is led to"
use w1 x/poly; check "$($KH where "$P/x/poly" | cut -f1)|$(all | grep -c '✗')" "$V/memory/x-poly|0" "  the other two gone: it keeps that home"
reg x/poly y/x-poly; L2=$L; L="$T/w1-l2"; mkdir -p "$L/projects"; $KH adopt "$P/y/x-poly" --config-dir "$L" >/dev/null 2>&1; check "$(to "$L" y/x-poly)" none "  confidential since: an open repo named as its path is not linked to it"
L=$L2; $KH adopt "$P/x/poly" --config-dir "$L" >/dev/null; check "$?|$(cat "$N/poly/x.md")|$([ -e "$V/memory/x-poly" ]; echo $?)" "0|secret|1" "  and its notes leave the vault"
use w2 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film and oss/film" > "$F/both.md"; $KH split film --apply >/dev/null
use w2 x/film oss/film z/film; plain "$L" z/film z.md z; all >/dev/null; check "$(cat "$V/memory/z-film/.home")|$(grep -c '(../z-film/MEMORY.md)' "$F/MEMORY.md")" "z/film|1" "a third one beside a split's leftovers: the same"
use w2 z/film; check "$($KH where "$P/z/film" | cut -f1)|$(all | grep -c '✗')" "$V/memory/z-film|0" "  the other two gone: it keeps that home"
use w3 x/film oss/film; all >/dev/null; F="$V/memory/film"; A=$L; reg "" x/film oss/film film; plain "$L" film f.md f; L2="$T/w3-l2"; plain "$L2" film g.md g; L3="$T/w3-l3"; mkdir -p "$L3/projects"
all >/dev/null; check "$(cat "$F/.home")|$(all | grep -c 'split film')" "film|0" "a top-level one with notes of its own: the folder is its home from the first run"
for L in "$L2" "$L3"; do all >/dev/null; done; check "$(to "$L2" film)|$(cat "$F/f.md" "$F/g.md" | tr '\n' ' ')|$(to "$L3" film)" "$F|f g |$F" "  a second login dir's notes merged, a fresh one linked"
L=$A; use w4 x/Film oss/film; git init -q -b main "$V"; plain "$L" x/Film x.md x; plain "$L" oss/film o.md secret; all >/dev/null; git -C "$V" add -A; git -C "$V" commit -qm one
L2="$T/w4-l2"; linked "$L2" oss/film "$V/memory/oss-film"; git -C "$V" rm -qr memory/oss-film; git -C "$V" commit -qm gone; reg oss/film x/Film
$KH adopt "$P/oss/film" --config-dir "$L2" >/dev/null; check "$?|$(cat "$N/film/o.md" 2>/dev/null)|$(to "$L2" oss/film)" "0|secret|$N/film" "names that differ in case alone: the line in the other spelling's folder is found, the home restored from history"

echo "the build review of 2026-12-29: a home in use, one that may be another's, and who comes first"
use x1 x/Film; plain "$L" x/Film x.md "names no repo"; all >/dev/null; use x1 x/Film oss/film; plain "$L" oss/film o.md secret; all >/dev/null; L2="$T/x1-l2"; mkdir -p "$L2/projects"; $KH adopt --all --config-dir "$L2" >/dev/null 2>&1
check "$(cat "$(memof "$L" oss/film)/o.md")|$(to "$L" x/Film)|$(to "$L2" x/Film)|$(to "$L2" oss/film)" "secret|$V/memory/Film|none|none" "names that differ in case alone wait for the split alike, on Linux too"
use x2 x/Film; plain "$L" x/Film x.md "names no repo"; all >/dev/null; reg "" x/Film film; mkdir -p "$P/film"; plain "$L" film f.md f; b=$(tree "$V"); all >/dev/null; check "$([ "$b" = "$(tree "$V")" ]; echo $?)|$(to "$L" x/Film)" "0|$V/memory/Film" "  a top-level one that joins too: nothing is settled over the first one's notes"
use x3 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film and oss/film" > "$F/both.md"; $KH split film --apply >/dev/null; use x3 x/film oss/film z/film; all >/dev/null; echo secret > "$(memof "$L" z/film)/s.md"
b=$([ -e "$V/memory/z-film/.home" ]; echo $?); reg z/film x/film oss/film; $KH adopt "$P/z/film" --config-dir "$L" >/dev/null; check "$b|$?|$(cat "$N/film/s.md")|$([ -e "$V/memory/z-film" ]; echo $?)" "1|1|secret|1" "a home known by its link alone: confidential since, its notes leave the vault (exit 1: both.md may be its too)"
rm -rf "$P/x-film"; use x4 y/x-film; plain "$L" y/x-film old.md "another project"; all >/dev/null; use x4 x/film oss/film; plain "$L" x/film x.md x; plain "$L" oss/film o.md o; L2="$T/x4-l2"; mkdir -p "$L2/projects"; out=$(all); rc=$?
check "$rc|$(LC_ALL=C ls -A "$V/memory/x-film" | tr '\n' ' ')|$(echo "$out" | grep -c 'x/film: waits: its home, the vault.s memory/x-film, holds notes that say no owner')|$(to "$L" oss/film)" "0|old.md |1|$V/memory/oss-film" "a home that holds notes of no known owner is no twin's: it waits, the other goes on"
check "$($KH check --config-dir "$L2" | grep -c 'x/film waits: its home')|$($KH check --config-dir "$L" | grep -c 'x/film waits: its home')" "1|1" "  check says so, with memory of its own here or none"
echo x/film > "$V/memory/x-film/.home"; all >/dev/null; check "$(to "$L" x/film)|$(names "$V/memory/x-film")" "$V/memory/x-film|old.md x.md " "  and the word it asks for ends it"
use x5 x/film oss/film conf/film; plain "$L" x/film x.md x; L2="$T/x5-l2"; F="$V/memory/film"; mkdir -p "$F"; $KH adopt --all --config-dir "$L" >/dev/null; linked "$L2" x/film "$F"; echo late > "$F/late.md"; reg conf/film x/film oss/film
out=$($KH adopt "$P/x/film" --config-dir "$L2"); check "$(to "$L2" x/film)|$(grep -c 'Older notes' "$V/memory/x-film/MEMORY.md" 2>/dev/null)|$(echo "$out" | grep -c 'split film')|$(echo "$out" | grep -c 'sort them by hand')" "$V/memory/x-film||0|1" "a folder a confidential repo may own: no index sends an open repo there, no split is advised"
for how in all hand; do
  use x6$how z/film; all >/dev/null; reg "" z/film film; mkdir -p "$P/film"; plain "$L" film a.md a; dry=$($KH adopt --all --dry-run --config-dir "$L" | grep -c 'would rehome .*z-film/memory\|would m[a-z]* .*film/memory .*memory/film ')
  if [ $how = hand ]; then $KH adopt "$P/film" --config-dir "$L" > "$T/x6" 2>&1; check "$?|$(grep -c 'waits for z/film, still linked' "$T/x6")|$([ -e "$V/memory/film/a.md" ]; echo $?)" "1|1|1" "  by hand: refused while the twin is still linked there"; fi
  all >/dev/null; check "$dry|$(to "$L" z/film)|$(to "$L" film)|$(cat "$V/memory/film/a.md")" "2|$V/memory/z-film|$V/memory/film|a" "a top-level repo joins a twin that wrote nothing: the twin leaves its folder first ($how)"
done
use x7 x/film oss/film; all >/dev/null; use x7 y/film z/y-film; plain "$L" y/film y.md y; $KH adopt "$P/y/film" --config-dir "$L" >/dev/null 2>&1; use x7 x/film oss/film y/film z/y-film
check "$($KH split film 2>&1 | grep -c "y/film: its home, the vault's memory/y-film, is also z/y-film's — rename a checkout")" 1 "split says why it refuses a path name another repo has"
use x8 x/film oss/film tools; F="$V/memory/film"; mkdir -p "$F"; printf -- '- [S](.././MEMORY.md)\n- [L](../%0300d/MEMORY.md)\n' 0 > "$F/MEMORY.md"; plain "$L" tools t.md t; all > "$T/x8" 2>&1; check "$?|$(grep -c Traceback "$T/x8")|$(to "$L" tools)" "0|0|$V/memory/tools" "an odd link in a shared index ends no run"
use x9 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; for n in a t; do echo "x/film" > "$F/$n.md"; done; echo "says nothing" > "$F/b.md"; echo "x/film" > "$F/c.md"
printf -- '- Export rule: [export](a.md) — always by make\n| [t](t.md) | table |\n- [C](c.md), [B](b.md) — both\n' > "$F/MEMORY.md"; $KH split film --apply >/dev/null
check "$(grep -c 'export](a.md)\|t](t.md)' "$V/memory/x-film/MEMORY.md")|$(grep -c '\[C\](../x-film/c.md), \[B\](b.md)' "$F/MEMORY.md")" "2|1" "a note named in no entry line keeps its line, and a line about a note that stays stays too"
echo "oss/film" >> "$F/b.md"; $KH split film --apply >/dev/null; check "$(grep -c '\[C\](../x-film/c.md), \[B\](b.md)' "$V/memory/oss-film/MEMORY.md")|$(grep -c '\[C\]' "$F/MEMORY.md")" "1|0" "  it goes with that note, once"

echo "  its narrow round"
use y1 x/Film oss/film; F="$V/memory/Film"; mkdir -p "$F"; echo "x/Film and oss/film" > "$F/both.md"; $KH split film --apply >/dev/null; all >/dev/null; reg oss/film x/Film; out=$(all); rc=$?
check "$rc|$(echo "$out" | grep -ci '✗ .*memory/Film, which film once shared')|$(cat "$N/film/MEMORY.md" 2>/dev/null | grep -c 'Older notes')|$($KH check --config-dir "$L" | grep -ci "✗ .*memory/Film still holds notes that may be oss/film's")" "1|1|0|1" "leftovers in the other spelling's folder are named as a repo turns confidential"
use y2 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/c.md"; echo b > "$F/b.md"; echo d > "$F/d.md"; echo '- [C](c.md), [B](b.md), [D](d.md) — all three' > "$F/MEMORY.md"; $KH split film --apply >/dev/null; echo "oss/film" >> "$F/b.md"; $KH split film --apply >/dev/null
check "$(grep -c '\[D\](d.md)' "$F/MEMORY.md")|$(grep -c '\[B\](b.md)' "$V/memory/oss-film/MEMORY.md")" "1|1" "a line about three notes stays while one of them does"
for how in rest named; do
  use y3$how x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/plain.md"; echo e > "$F/export.md"; printf -- '- [Plain](plain.md) — see [Export](export.md)\n- [Export](export.md) — the export\n' > "$F/MEMORY.md"; $KH split film --apply >/dev/null
  if [ $how = rest ]; then $KH split film --rest oss/film --apply >/dev/null; else echo "oss/film" >> "$F/export.md"; $KH split film --apply >/dev/null; fi
  check "$(grep -vc 'has its memory there' "$F/MEMORY.md")|$($KH check --config-dir "$L" | grep -c 'still holds')" "0|0" "a line that only refers to a note that stays goes with its own ($how)"
done
use y4 z/film; all >/dev/null; L2="$T/u/.claude"; linked "$L2" z/film "$V/memory/film"; use y4 z/film film; plain "$L" film a.md a   # the default login dir, always read
dry=$($KH adopt --all --dry-run --config-dir "$L" | grep -c 'film: waits for z/film'); wet=$($KH adopt --all --config-dir "$L" | grep -c 'film: waits for z/film'); check "$dry|$wet" "1|1" "a twin linked there from a login dir not named: the dry run says the wait the real run does"
rm -rf "$T/u/.claude"
rm -rf "$P/x-film"; use y5 y/x-film; plain "$L" y/x-film old.md "another project"; all >/dev/null; use y5 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film" > "$F/x.md"
check "$($KH split film | grep -c "note .*memory/x-film already holds notes that say no owner")" 1 "split names a home's notes of no known owner first"
rm -rf "$F"; mkdir -p "$(memof "$L" x/film)"; check "$($KH check --config-dir "$L" | grep -c 'x/film waits: its home')" 1 "  check names that home beside an empty memory folder too"
use y6 x/film oss/film; F="$V/memory/Film"; mkdir -p "$F"; echo "says nothing" > "$F/x.md"; $KH split film --rest x/film --apply >/dev/null; all >/dev/null; check "$(cat "$V/memory/x-film/x.md")|$(to "$L" x/film)|$(to "$L" oss/film)" "says nothing|$V/memory/x-film|$V/memory/oss-film" "a shared folder spelled as no key has it: split finds it"
use y7 x/film oss/film; F="$V/memory/film"; mkdir -p "$F"; echo "x/film and oss/film" > "$F/both.md"; $KH split film --apply >/dev/null; use y7 x/film oss/film z/film; all >/dev/null; echo s > "$(memof "$L" z/film)/s.md"; use y7 z/film; all >/dev/null
check "$(cat "$V/memory/z-film/.home")" "z/film" "a home in use names its repo though its twins have gone since"

echo "what names a repo beyond doubt"
cat > "$T/names.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("kh", sys.argv[1])
kh = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(kh)
keys = ["x/film", "x/film/sub", "poly"]
yes = [("x/film", t) for t in ("x/film", "in x/film.", "x/film's cut", "`x/film/src/a.py`", "/srv/a/projects/x/film/b", "../projects/x/film")] + [("poly", "../projects/poly/a")]
no = [("x/film", t) for t in ("x/films", "x/film-old", "x/film.md", "ax/film", "example.org/x/film", "git@" + "example.org:x/film", "my-projects/x/film", "x/film/sub", "x/film/sub/a")]
no += [("poly", "poly"), ("poly", "projects/oss/poly"), ("poly", "projects/polyp")]
print([t for k, t in yes if not kh.names_repo(t, k, keys)], [t for k, t in no if kh.names_repo(t, k, keys)])
kh.common.PROJECTS = kh.Path("/srv/a/projects")
group = ["oss/film", "x/film"]
print(*(kh.note_owner(t, g, g)[0] for t, g in (("film: ship from here only. Its public copy is oss/film.", group), ("oss/film alone", group), ("poly, not oss/poly", ["/srv/b/projects/poly", "oss/poly"]), ("projects/poly is poly", ["oss/poly", "poly"]))))
print(kh.path_name("/srv/b/projects/x/film"), kh.path_name("/ext/film"), kh.path_name("a/b/film"))
PY
check "$(python3 -B "$T/names.py" "$S/modules/atlas/bin/knowledge-home" | tr '\n' ' ')" "[] [] None oss/film None poly x-film ext-film a-b-film " "its key or its path, whole, and no bare name that may mean the other; another host's path to a checkout gives the same name"

echo
[ "$fails" = 0 ] && echo "memory-twins: all ok" || echo "memory-twins: $fails FAILED"
[ "$fails" = 0 ]
