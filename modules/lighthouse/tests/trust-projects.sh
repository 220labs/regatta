#!/usr/bin/env bash
# Tests for bin/trust-projects, against a scratch HOME and config dir — the real .claude.json is
# never read.
#   bash modules/lighthouse/tests/trust-projects.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
unset CLAUDE_CONFIG_DIR   # a session on another account's dir must not test against it (review 2026-10-03)
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export REGATTA_CONFIG="$T/config"; mkdir -p "$(cfg_own)"   # the projects folder: the default, under HOME
fails=0
run() { HOME="$T" TRUST_PROJECTS_SETTLE=0 python3 "$B/trust-projects" "$@"; }
has() { python3 -c "import json,sys; p=json.load(open(sys.argv[1])).get('projects',{}); print((p.get(sys.argv[2]) or {}).get('hasTrustDialogAccepted') is True)" "$T/.claude.json" "$1"; }   # broke: a predicate on one project, no case

P="$T/projects"
mkdir -p "$P/app/.git" "$P/studio/books/.git" "$P/studio/productions/kids/start/.git" \
         "$P/studio/plain" "$P/app/.claude/worktrees/w" "$P/.hidden/x/.git" "$P/app/sub/.git"
echo "gitdir: elsewhere" > "$P/app/.claude/worktrees/w/.git"
ln -s "$P/studio/books" "$P/books-link"
cat > "$T/.claude.json" <<EOF
{"oauthAccount": {"emailAddress": "x"}, "numStartups": 7,
 "projects": {"$P/app": {"allowedTools": ["Bash"], "hasTrustDialogAccepted": true},
              "$P/studio/books": {"hasTrustDialogAccepted": false},
              "$T/away/hand": {"hasTrustDialogAccepted": true},
              "$T/away/yes": {"hasTrustDialogAccepted": true, "hasClaudeMdExternalIncludesApproved": true},
              "$T/away/half": {"hasTrustDialogAccepted": true, "hasClaudeMdExternalIncludesApproved": false},
              "$T/away/shut": {"hasTrustDialogAccepted": false},
              "$T/away/slash/": {"hasTrustDialogAccepted": true}}}
EOF
chmod 600 "$T/.claude.json"

run --check > "$T/out"; rc=$?
check "$rc" 1 "--check exits 1 while anything is untrusted"
check "$(grep -c untrusted "$T/out")" 3 "--check lists projects, books and start"
check "$(grep -c "unanswered $P/app — the external-imports dialog" "$T/out")" 1 "an already-trusted repo is listed only for the imports dialog"
check "$(grep -c "unanswered $T/away/hand " "$T/out")" 1 "…so is an entry trusted elsewhere"
check "$(grep -c "away/yes" "$T/out")/$(grep -c "away/shut" "$T/out")" "0/0" "…a Yes and an untrusted entry are not listed"
check "$(grep -c "unanswered $T/away/half " "$T/out")" 1 "…a lone Approved false is"
check "$(tail -n 1 "$T/out")" "  1/7 trusted and answered, 3 of the rest owing only the external-imports answer (~/projects and every repo under it, and 3 entries elsewhere)" \
      "…the summary counts trust and the answer apart, and the entries outside the projects folder"

run > "$T/out"; rc=$?
check "$rc" 0 "a run exits 0"
check "$(grep -c "^  trusted  $P/studio/books$" "$T/out")/$(grep -c "^  answered $P/app$" "$T/out")" "1/1" "…saying trusted for a dir it trusted, answered for one that lacked only the answer"
check "$(has "$P")" True "the projects folder itself is trusted"
check "$(has "$P/studio/books")" True "an explicit false becomes true"
check "$(has "$P/studio/productions/kids/start")" True "a repo four levels down is found"
check "$(has "$P/studio/plain")" False "a plain folder gets no entry (the projects folder covers it)"
check "$(has "$P/app/.claude/worktrees/w")" False "a worktree gets no entry"
check "$(has "$P/app/sub")" False "nothing below a repo root"
check "$(has "$P/.hidden/x")" False "no dot-folders"
check "$(has "$P/books-link")" False "no symlinks"
check "$(python3 -c "import json;c=json.load(open('$T/.claude.json'));print(c['numStartups'], c['oauthAccount']['emailAddress'], c['projects']['$P/app']['allowedTools'])")" \
      "7 x ['Bash']" "every other key survives"
check "$(stat -c '%a' "$T/.claude.json" 2>/dev/null || stat -f '%Lp' "$T/.claude.json")" 600 "the file stays mode 600"
check "$(ls "$T" | grep -c trust-)" 0 "no temp file left behind"
# the imports dialog's No for every dir that ends trusted (a node's unattended runs stopped at it: regatta#1047)
noext() { python3 -c "import json,sys; e=(json.load(open(sys.argv[1])).get('projects',{}).get(sys.argv[2]) or {}); print(e.get('hasClaudeMdExternalIncludesWarningShown'), e.get('hasClaudeMdExternalIncludesApproved'), e.get('hasTrustDialogAccepted'))" "$T/.claude.json" "$1"; }
check "$(noext "$P")" "True False True" "the projects folder: trusted, and the imports dialog answered No"
check "$(noext "$P/studio/productions/kids/start")" "True False True" "…a repo it trusts, the same"
check "$(noext "$P/app")" "True False True" "…a repo trusted before, the same"
check "$(noext "$T/away/hand")" "True False True" "…an entry trusted by hand outside the projects folder gets the No"
check "$(noext "$T/away/yes")" "None True True" "…a person's Yes is kept"
check "$(noext "$T/away/half")" "True False True" "…a lone Approved false gets the shown flag (it alone still asks)"
check "$(noext "$T/away/shut")" "None None False" "…an untrusted entry gets nothing, trust included"
check "$(noext "$T")" "None None None" "…the home folder gets no entry on this road"
check "$(noext "$T/away/slash/")" "None None True" "…a key Path would respell is left alone"
check "$(noext "$T/away/slash")" "None None None" "…and no entry made under the respelt key"

run --check > /dev/null; check "$?" 0 "--check exits 0 afterwards"
check "$(run)" "  ok  all 7 trusted (~/projects and every repo under it, and 3 entries elsewhere)" "a second run changes nothing"

# --no-external-imports (an employer login's dir, 2026-10-18): the dialog's No, ahead, for home and every project
python3 -c "import json,sys; f=sys.argv[1]; c=json.load(open(f)); c['projects']['$T/elsewhere']={'hasClaudeMdExternalIncludesApproved': True}; json.dump(c, open(f,'w'))" "$T/.claude.json"
run --check --no-external-imports > /dev/null; check "$?" 1 "--no-external-imports: --check exits 1 while any entry lacks the No"
run --no-external-imports > /dev/null; check "$?" 0 "…a run exits 0"
check "$(noext "$P/app")" "True False True" "…a repo: trusted, and the No"
check "$(noext "$T/away/yes")" "True False True" "…a Yes is answered No on this road (the employer's)"
check "$(noext "$T")" "True False None" "…home itself: the No, never trust"
check "$(noext "$T/elsewhere")" "True False None" "…an approval elsewhere is answered No"
run --check --no-external-imports > /dev/null; check "$?" 0 "…--check exits 0 afterwards"
check "$(noext "$P/studio/books")" "True False True" "…every repo here gets it"
check "$(noext "$T/away/slash")" "True False None" "…a key Path respells gets the No under the spelling Claude Code reads, as before"

# a .claude.json Claude Code left empty: one line naming it, exit 1, the file untouched
mkdir -p "$T/torn"; : > "$T/torn/.claude.json"
out=$(HOME="$T/torn" TRUST_PROJECTS_SETTLE=0 python3 "$B/trust-projects" 2>&1); rc=$?
check "$rc/$(printf '%s\n' "$out" | wc -l | tr -d ' ')" "1/1" "an empty .claude.json: exit 1, one line"
check "$(printf '%s' "$out" | grep -c "does not parse")/$(wc -c < "$T/torn/.claude.json" | tr -d ' ')" "1/0" "…saying it does not parse, the file left as it was"
printf '{"projects": []}' > "$T/torn/.claude.json"
out=$(HOME="$T/torn" TRUST_PROJECTS_SETTLE=0 python3 "$B/trust-projects" 2>&1); rc=$?
check "$rc/$(printf '%s' "$out" | grep -c "projects is no JSON object")" "1/1" "a projects that is no object: the same one line, exit 1"
mkdir -p "$T/torn/projects"; printf '{"projects": {"%s": "x"}}' "$T/torn/projects" > "$T/torn/.claude.json"
HOME="$T/torn" TRUST_PROJECTS_SETTLE=0 python3 "$B/trust-projects" > /dev/null 2>&1
check "$(python3 -c 'import json,sys; e=json.load(open(sys.argv[1]))["projects"][sys.argv[2]]; print(e.get("hasTrustDialogAccepted"), e.get("hasClaudeMdExternalIncludesWarningShown"))' "$T/torn/.claude.json" "$T/torn/projects")" "True True" \
      "an entry that is no object is replaced by trust and the answer, no traceback"

echo; [ $fails -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
