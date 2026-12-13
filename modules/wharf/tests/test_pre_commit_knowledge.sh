#!/usr/bin/env bash
# Tests for templates/code/git-hooks/pre-commit-knowledge — the notes repo's idea notes reach git only
# redacted (docs/sextant/idea-redaction-2026-10-04.md E4; moved from the overlay's hooks suite, 2026-11-28).
# A scratch repo with the template linked as its pre-commit, as the overlay's bootstrap.sh --hooks links it.
# Fixture secrets are built from parts, so this file's own text holds none the publish gate would read.
#   bash modules/wharf/tests/test_pre_commit_knowledge.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
M="$(cd "$(dirname "$0")/.." && pwd)"
PCK="$M/templates/code/git-hooks/pre-commit-knowledge"
SPARKS="$M/../sextant/bin/sparks"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
# git's identity in a file of the suite's own (a moved or bare runner has none; AGENTS.md's Traps), and
# no caller's core.hooksPath, which would bypass the linked hook
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
unset REDACTIONS_RELEASE

at=@; num="495""1234""567"; tok="gh""p_abcdefghijklmnop"; phone="+7 916 ""123-45-67"
edit() { python3 - "$@" <<'PY'
import re, sys
p, pat, rep = sys.argv[1:4]
s = open(p).read(); open(p, "w").write(re.sub(pat, rep, s, flags=re.M))
PY
}

echo "== the template"
check "$(if [ -x "$PCK" ]; then echo yes; fi)" yes "executable (git skips a hook that is not, and the installer links it, never chmods it)"
check "$(git -C "$M" ls-files -s -- templates/code/git-hooks/pre-commit-knowledge | cut -c1-6)" "100755" "  committed 100755"
python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' "$PCK"; check $? 0 "  parses"

# pc [VAR=value…]: stage everything and commit; a refused commit is rolled back so the next case starts clean
PC="$T/pc"
pc() { (cd "$PC" && git add -A && env "$@" git commit -qm t >"$T/pc.out" 2>&1); r=$?; [ $r -eq 0 ] || git -C "$PC" reset -q --hard; return $r; }
NOTE_HEAD='---\nsource: ideas\nrecorded: 2026-10-05 16:42\naudio: archive/2026-10-05-1642-31415926.m4a\nsize: 1.2 MB\nredactions: pending\n---\n'

echo "== before redaction is live (no note at HEAD carries redactions:)"
mkdir -p "$PC/ideas"; git init -q "$PC"
printf -- '---\nstatus: new\n---\n# Old\nfiled before redaction, call %s\n' "$num" > "$PC/ideas/2026-10-05-old.md"
printf '# Ideas\n' > "$PC/ideas/README.md"
git -C "$PC" add -A && git -C "$PC" commit -qm base
ln -s "$PCK" "$PC/.git/hooks/pre-commit"
printf -- '---\nstatus: new\n---\n# Unstamped\n' > "$PC/ideas/2026-10-05-unstamped.md"; pc
check $? 0 "a new note without redactions: passes while no config redacts (E6 not yet)"
printf -- '---\nsource: ideas\nrecorded: 2026-10-07 22:30\naudio: archive/Recording 27 vm-%s.m4a\n---\n# Voice\nlaunch in 2026-2027, 1500000 users\n' "$num" > "$PC/ideas/2026-10-05-voice.md"; pc
check $? 0 "  nor its added lines: sparks wraps nothing before E6, and its own audio: line is the inbox name"
mkdir -p "$PC/ideas/archive"; echo '{}' > "$PC/ideas/archive/early.redactions.json"; pc
check "$? $(grep -c 'a redaction sidecar' "$T/pc.out")" "1 1" "  a sidecar is refused all the same"

echo "== once redaction is live"
printf -- '---\nstatus: new\nredactions: pending\n---\n# Stamped\n' > "$PC/ideas/2026-10-05-stamped.md"; pc
check $? 0 "the first stamped note passes"
printf 'more %s\n' "$num" >> "$PC/ideas/2026-10-05-unstamped.md"; pc
check "$? $(grep -c 'ideas/2026-10-05-unstamped.md:5: a run of 7+ digits' "$T/pc.out")" "1 1" "an added line is judged now, in an unstamped note too"
printf 'call %s\n' "$num" > "$PC/notes.txt"; pc;      check $? 0 "a path outside ideas/ is not judged (R4)"
printf -- "$NOTE_HEAD"'# New\nThe market is 1 000 000 people, since 2026-10-05. [redacted: health · r7f3ak]\n' > "$PC/ideas/2026-10-05-new.md"
pc; check $? 0 "a note as sparks writes it — date-time, archived audio name, a round number, a marker — passes"
printf -- '---\nstatus: new\n---\n# Bare\n' > "$PC/ideas/2026-10-05-bare.md"; pc
check "$? $(grep -c 'ideas/2026-10-05-bare.md: a new idea note without' "$T/pc.out")" "1 1" "a new note without redactions: is refused, by name"
printf -- '---\nstatus: new\n---\n# Bare\n' > "$PC/ideas/2026-10-05-bare.md"; pc GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=color.ui GIT_CONFIG_VALUE_0=always
check "$? $(grep -c 'a new idea note without' "$T/pc.out")" "1 1" "  under color.ui=always too (a coloured git grep would read redaction as not live)"
printf -- "$NOTE_HEAD"'# Phone\nok\nring %s tonight\n' "$phone" > "$PC/ideas/2026-10-05-phone.md"; pc
check "$? $(grep -c 'ideas/2026-10-05-phone.md:10: a run of 7+ digits' "$T/pc.out")" "1 1" "an added phone number is refused, naming file and line"
check "$(grep -c '916' "$T/pc.out")" 0 "  and the refusal never prints the matched text"
edit "$PC/ideas/2026-10-05-old.md" '^status: new$' 'status: kept'; pc
check $? 0 "an old note without redactions: may still be edited (the nightly's status change)"
printf 'write to someone%sexample.com\n' "$at" >> "$PC/ideas/2026-10-05-old.md"; pc
check "$? $(grep -c 'an e-mail address' "$T/pc.out")" "1 1" "  but a line it adds is still judged"
printf '%s\n' "$tok" >> "$PC/ideas/2026-10-05-old.md"; pc
check "$? $(grep -c 'a key-shaped token' "$T/pc.out")" "1 1" "  a key-shaped token too"
git -C "$PC" mv ideas/2026-10-05-old.md ideas/2026-10-05-old-renamed.md; pc; check $? 0 "renaming an old note is not adding one"
edit "$PC/ideas/2026-10-05-stamped.md" '^redactions:.*\n' ''; pc
check "$? $(grep -c 'ideas/2026-10-05-stamped.md: its `redactions:` line was removed' "$T/pc.out")" "1 1" "dropping a note's redactions: line is refused"
mkdir -p "$PC/ideas/archive"; echo '{}' > "$PC/ideas/archive/x.redactions.json"; pc
check "$? $(grep -c 'a redaction sidecar' "$T/pc.out")" "1 1" "a sidecar is refused"
mkdir -p "$PC/ideas/archive"; echo '{}' > "$PC/ideas/archive/x.redactions.json"; pc REDACTIONS_RELEASE=1
check $? 1 "  even during a release"
mkdir -p "$PC/ideas/archive"; echo '{}' > "$PC/ideas/archive/y.m4a.redactions.json.tmp"; pc
check "$? $(grep -c 'a redaction sidecar' "$T/pc.out")" "1 1" "  and the .tmp a crashed sidecar write leaves"
printf 'released: %s\n' "$num" >> "$PC/ideas/2026-10-05-new.md"; pc REDACTIONS_RELEASE=1
check $? 0 "a release may put a number back (sextant's redactions sets REDACTIONS_RELEASE)"
printf 'more\n' >> "$PC/ideas/README.md"; pc; check $? 0 "README.md is not an idea note"
printf -- '- 2026-10-08-1642-%s.md — kept, 9 days\n' "$num" > "$PC/ideas/triage.md"; pc
check $? 0 "triage.md's added lines are not judged (it quotes note names; /sextant rewrites it weekly)"
printf -- '# Triage\n- %s\n' "$num" > "$PC/ideas/triage-2026-12-13.md"; pc
check $? 0 "  nor a session's dated triage file, new and unstamped: only names sparks files are notes"
mkdir -p "$PC/ideas/research" "$PC/ideas/proposals"
printf '# Research\nsee 2019-2024 figures, %s rows\n' "$num" > "$PC/ideas/research/x.md"
printf '# Proposal\nbudget %s\n' "$num" > "$PC/ideas/proposals/y.md"; pc
check $? 0 "  nor research/ or proposals/: only the notes sparks files"
git -C "$PC" rm -q ideas/2026-10-05-new.md; pc; check $? 0 "deleting a note passes"
check "$(cd "$T" && GIT_CEILING_DIRECTORIES="$T" python3 "$PCK" </dev/null 2>&1; echo "rc=$?")" "rc=0" "outside a repo: silent, exit 0"

echo "== drift against sparks' regex layer"
if [ -f "$SPARKS" ]; then
  # read from the source text (ast), never imported: no core to load, no bytecode written beside either file
  check "$(python3 - "$SPARKS" "$PCK" <<'PY'
import ast, sys
def patterns(path, name):
    tree = ast.parse(open(path).read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return [c.args[0].value for c in ast.walk(node.value)
                    if isinstance(c, ast.Call) and getattr(c.func, "attr", None) == "compile"]
    return None
sp, pc = sys.argv[1], sys.argv[2]
s, p = patterns(sp, "SECRET_RES"), patterns(pc, "SECRET_RES")
print(bool(s) and len(p) == 3 and s[:3] == p and patterns(sp, "NOT_SECRET") == patterns(pc, "NOT_SECRET"))
PY
)" True "its patterns are sparks' SECRET_RES[:3] and NOT_SECRET, unchanged"
  # redactions judges a release's notes as this hook would, to keep the exemption off an owner's own line
  check "$(python3 - "$M/../sextant/bin/redactions" "$PCK" <<'PY'
import ast, sys
def patterns(path, name):
    tree = ast.parse(open(path).read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return [c.args[0].value for c in ast.walk(node.value)
                    if isinstance(c, ast.Call) and getattr(c.func, "attr", None) == "compile"]
    return None
m = patterns(sys.argv[2], "MASKS")
print(bool(m) and patterns(sys.argv[1], "HOOK_MASKS") == m)
PY
)" True "redactions' HOOK_MASKS are its MASKS, unchanged"
elif [ -d "$M/../sextant" ]; then
  check "missing" "present" "sextant is here but its bin/sparks is not: the drift case has nothing to compare"
else
  echo "  skip  sextant is not in this checkout"
fi

[ "$fails" -eq 0 ] && echo "test_pre_commit_knowledge: all passed" || { echo "test_pre_commit_knowledge: $fails failed"; exit 1; }
