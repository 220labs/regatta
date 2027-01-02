#!/usr/bin/env bash
# Tests for a confidential scope's own document, `helm board --scope NAME` (bin/scope_doc.py; docs/scope-console-2026-11-14.md
# S1): its refusals, through the CLI; then, in one process (scope_doc_cases.py), a board pass over a fixture's cards from
# confidential scopes, an open repo and an umbrella `*` scope listed first, with a real ship and session folders: the four
# deployed files the same with and without the scopes' documents and free of every confidential scope's name and
# scope_marker; each document's cards (its own, whole, a ship's from its private copy, a session's judged by its folder;
# a repo two scopes take in neither, counted), its decisions grouped under their doc, typed host and cost fields, mode 0600
# files and key, and `shared_key` naming the shared page's placeholder, the tied pair included; placeholders.py's keyed
# match. No network, no model.
#   bash modules/helm/tests/test_scope_doc.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
TD="$(cd "$(dirname "$0")" && pwd)"
R="$(cd "$TD/../../.." && pwd)"
export REGATTA_HOME="$R"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
. "$TD/config_fixture.sh"; fixture_config "$T/config"
H="$T/h"; P="$H/projects"   # the moved home and its projects folder, spelled from $T (the publish gate reads a fixture home's text)
export PLANS_DIR="$T/plans" PLAN_HOST=testhost PLAN_PROJECTS_DIR="$T/projects" PLAN_CACHE_DIR="$T/cache" HOME="$H" \
  PLAN_NO_GH=1 PLAN_NO_DEPLOY=1 SURFACES_FILE="$T/surfaces.json" ASK_SESSIONS_DIR="$T/sess" ASK_CACHE_DIR="$T/askcache" \
  COST_RATIO="$T/ratio.json" PLAN_NO_MEMO=1 PLAN_PROJECTS_ROOT="$T/projects-root" \
  STALLS_PEERS= STALLS_REPOS= STALLS_ORCA=0 STALLS_CANARY=0 PLAN_NO_WHARF=1 PLAN_NO_HOSTS=1   # test_board.sh's guards
unset CLAUDE_CONFIG_DIR CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS HELM_BOARD_POLL
printf %s '{"providers": {"anthropic": {"ratio": 0.0166, "week_ending": "2026-11-01"}}}' > "$T/ratio.json"
mkdir -p "$P" "$PLANS_DIR" "$PLAN_PROJECTS_DIR"
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig"
# outer is a repo, and finch's anchor a plain folder inside it: that folder must not read as outer's clone
for r in plain kestrel-notes kestrel-app osprey-notes duo-lib heron-app wren-app finch-app outer acme-notes clients/kestrel-app; do git init -q "$P/$r"; done
mkdir -p "$P/outer/finch-notes" "$P/kestrel-app/src" "$P/osprey-notes/kestrel-app"
# an open umbrella first: a fence judged by the first scope listed would read every repo as open (the design's Risks);
# acme's glob over keys it holds must not reach another scope's repos by their names
cat > "$T/repos.json" <<'JSON'
{"repos": {"plain": {}, "kestrel-notes": {}, "kestrel-app": {}, "osprey-notes": {}, "duo-lib": {}, "heron-notes": {}, "heron-app": {},
           "wren-app": {}, "outer/finch-notes": {}, "finch-app": {}, "acme-notes": {}},
 "scopes": {"everything": {"repos": ["*"]},
            "kestrel": {"confidential": true, "login": "acct-k", "repos": ["kestrel-notes", "kestrel-app"]},
            "osprey": {"confidential": true, "repos": ["osprey-notes", "duo-lib"]},
            "heron": {"confidential": true, "repos": ["heron-notes", "heron-app", "duo-lib"]},
            "wren": {"confidential": true, "repos": ["duo-lib", "wren-app"]},
            "finch": {"confidential": true, "repos": ["outer/finch-notes", "finch-app"]},
            "acme": {"confidential": true, "repos": ["acme-notes", "clients/*"]},
            "plainscope": {"repos": ["plain"]}}}
JSON
printf '{"repos": {' > "$T/torn.json"
export CLAUDE_REPOS_JSON="$T/repos.json"
fails=0
HELM="$B/../libexec/helm"
refused() {   # refused <dir> <scope> [env…]: the exit code, and whether the refusal names the suite's folder
  local d="$1" s="$2"; shift 2
  (cd "$d" && env "$@" python3 "$HELM" board --scope "$s" >"$T/out" 2>"$T/err"); local rc=$?
  echo "$rc $(grep -c "$T" "$T/err")"
}

echo "the refusals: exit 3, naming no path"
check "$(refused "$T" kestrel)" "3 0" "a folder outside every scope"
check "$(refused "$P/plain" kestrel)" "3 0" "an open repo's folder"
check "$(refused "$P/osprey-notes" kestrel)" "3 0" "another confidential scope's folder"
check "$(refused "$P/plain" plainscope)" "3 0" "an open scope"
check "$(refused "$P/kestrel-app" nosuch)" "3 0" "a scope the registry lacks"
check "$(refused "$P/kestrel-app" kestrel CLAUDE_REPOS_JSON="$T/torn.json")" "3 0" "a registry that does not read"
check "$(refused "$P/duo-lib" osprey)" "3 0" "a folder two confidential scopes take"
check "$(refused "$P/heron-app" heron)" "3 0" "no clone of the scope's anchor on this host"
check "$(grep -c "no clone" "$T/err")" "1" "  … and it says so"
check "$(refused "$P/finch-app" finch)" "3 0" "an anchor that is a plain folder inside another repo is no clone of it"
check "$(grep -c "no clone" "$T/err")" "1" "  … and it says so"
check "$(refused "$P/wren-app" wren)" "3 0" "an anchor another confidential scope also takes"
check "$(grep -c "another confidential scope" "$T/err")" "1" "  … and it says so"
check "$(ls -A "$P/duo-lib/.git" "$P/outer/.git" | grep -c '^console$')" "0" "no refusal wrote a document, in the shared anchor or the repo around a plain one"
(cd "$P/kestrel-app" && python3 "$HELM" board --scope kestrel --deploy >/dev/null 2>"$T/err"); check "$? $(grep -c "document only" "$T/err")" "3 1" \
  "--scope with --deploy is refused: the scope's document is never deployed by this pass"
check "$(ls -A "$P/kestrel-notes/.git" | grep -c '^console$')" "0" "no refusal wrote a document"
(cd "$P/kestrel-app" && python3 "$HELM" board --scope kestrel >"$T/out" 2>"$T/err"); rc=$?
check "$rc $(grep -c kestrel "$T/out") $(grep -c 'confidential:' "$T/out")" "0 0 1" \
  "from inside the scope it writes the document, its line naming the scope by its marker"

echo "the document and the shared files"
# a real ship of the scope's: the shared pass sees only public()'s copy of it (its repo `guarded`)
python3 "$HELM" ship kwork --id k1 --repo "$P/kestrel-app" >/dev/null \
  && python3 "$HELM" task k1 shipit --title "kestrel-app: ship it" --repo "$P/kestrel-app" >/dev/null \
  && python3 "$HELM" report k1 --task shipit --status running --cost 1.5 >/dev/null \
  && python3 "$HELM" task k1 later --title "kestrel-app: later" --repo "$P/kestrel-app" >/dev/null \
  && python3 "$HELM" report k1 --task later --status planned --cost 0.5 >/dev/null \
  && python3 "$HELM" task k1 decide --title "kestrel-notes: decide" --repo "$P/kestrel-notes" --branch claude/kd >/dev/null \
  && python3 "$HELM" report k1 --task decide --status waiting --ask "docs/d.md#D1" >/dev/null \
  && python3 "$HELM" task k1 tax-return --title "osprey-notes: cross" --repo "$P/osprey-notes" >/dev/null \
  && python3 "$HELM" report k1 --task tax-return --status running >/dev/null \
  && python3 "$HELM" dep k1 shipit --on tax-return >/dev/null || { echo "  FAIL the ship fixture"; fails=$((fails+1)); }
# two ships of other scopes in folders named like kestrel's repo: a plain folder of osprey's, a clone acme's glob takes
for x in "o1 osprey-notes/kestrel-app" "a1 clients/kestrel-app"; do set -- $x
  python3 "$HELM" ship "w$1" --id "$1" --repo "$P/$2" >/dev/null && python3 "$HELM" task "$1" t --title "a secret of $1" --repo "$P/$2" >/dev/null \
    && python3 "$HELM" report "$1" --task t --status running >/dev/null || { echo "  FAIL the $1 ship fixture"; fails=$((fails+1)); }
done
python3 "$TD/scope_doc_cases.py" "$B" "$R/docs/scope-console-2026-11-14/probes/placeholders.py" "$T" > "$T/cases.out" 2>"$T/cases.err"
grep -E '^  (ok|FAIL|skip)' "$T/cases.out"
n=$(sed -n 's/^FAILS //p' "$T/cases.out")
[ -n "$n" ] || { echo "  FAIL the in-process cases did not finish:"; tail -20 "$T/cases.err"; n=1; }
fails=$((fails+n))
python3 "$TD/scope_report_cases.py" "$B" "$T" || fails=$((fails+1))

echo
[ "$fails" = 0 ] && echo "test_scope_doc: all passed" || { echo "test_scope_doc: $fails failed"; exit 1; }
