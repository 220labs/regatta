#!/usr/bin/env bash
# evolve's S3 suite: the schemas, lenses.json, `evolve coverage` (the register, the surface diff, the collector
# manifest a quiet receipt needs) and `evolve conformance` (rules against transcripts), on synthetic scopes — a
# software, a film and a household one, a confidential one whose repos are not on this host, an orphan repo and
# a planted log area nothing reads. Scratch HOME, config dir, projects folder and log dir: nothing live is read
# or written. No network, no `claude`.
#   bash modules/aurora/tests/evolve-schemas.sh
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
D="$(cd "$(dirname "$0")/.." && pwd -P)"
E="$D/bin/evolve"
T="$(mktemp -d)"; T="$(cd "$T" && pwd -P)"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
berths=
trap '[ -z "$berths" ] || { kill "$berths"; wait "$berths"; } 2>/dev/null; [ -n "${KEEP:-}" ] || rm -rf "$T"' EXIT; [ -n "${KEEP:-}" ] && echo "scratch $T"
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(EVOLVE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset ACCOUNTS_FILE ASKS_STATE BEACON_CONFIG
CP="$T/h/.claude/projects"   # the login dir's transcripts (HOME moved here)
export HOME="$T/h" REGATTA_CONFIG="$T/config" GIT_CONFIG_GLOBAL="$T/gitconfig"
printf '[user]\n\tname = t\n\temail = t@example.invalid\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
P="$T/projects"; L="$T/log"; C="$(cfg_own)"
mkdir -p "$CP" "$C/regatta" "$C/aurora/scopes" "$C/sextant" "$C/helm" "$P" "$L"
printf '%s\n' "$P" > "$C/regatta/projects"; printf '%s\n' "$L" > "$C/regatta/log-dir"
export EVOLVE_STATE="$L/aurora/evolve" CLAUDE_REPOS_JSON="$C/repos.json"
export USAGE_DATA="$L" USAGE_CONFIG="$T/usage.json" USAGE_HOST=testhost
fails=0
# local check(): prints two-space ok and multi-line got/want (kept as variant of suite.sh)
check() {
  broke check "$@" && { fails=$((fails+1)); return; }
  if [ "$1" = "$2" ]; then echo "  ok  $3"; else echo "  FAIL $3"; echo "       got:  $1"; echo "       want: $2"; fails=$((fails + 1)); fi
}
# j EXPR: evaluate EXPR on the JSON on stdin as `d` (a file, so no quoted heredoc sits inside "$(…)": bash 3.2)
cat > "$T/j.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
cell = lambda s, src: next((c for sc in d["scopes"] if sc["scope"] == s for c in sc["cells"] if c["source"] == src), None)
scope = lambda s: next((sc for sc in d["scopes"] if sc["scope"] == s), None)
print(eval(sys.argv[1]))
PY
j() { python3 "$T/j.py" "$1"; }
now() { python3 -c 'import datetime as d, sys; print((d.datetime.now(d.timezone.utc) + d.timedelta(days=float(sys.argv[1]))).isoformat(timespec="seconds"))' "${1:-0}"; }
mkrepo() { mkdir -p "$P/$1"; git -C "$P/$1" init -q; printf '# %s\n' "$1" > "$P/$1/AGENTS.md"; git -C "$P/$1" add -A; git -C "$P/$1" commit -qm init; }

python3 "$D/tests/evolve-baselines.py" "$D" "$T" > "$T/berths.txt" 2>&1 & berths=$!   # its own fixture; judged at the end
# ---- the fixtures: four scopes, one orphan repo, one planted area ------------------------------------------
mkrepo soft-knowledge; mkrepo soft-app; mkrepo film-notes; mkrepo house-ops; mkrepo orphan
printf 'todo\n' > "$P/soft-app/TODO.md"
mkdir -p "$P/soft-knowledge/evolve" "$P/soft-knowledge/.claude" "$P/soft-knowledge/meetings"
printf 'pass\n' > "$P/soft-knowledge/.claude/scope-pass.md"; printf 'notes\n' > "$P/soft-knowledge/meetings/brief.md"
cat > "$C/repos.json" <<'J'
{"repos": {"soft-knowledge": {}, "soft-app": {}, "film-notes": {}, "house-ops": {}, "vault-knowledge": {}, "orphan": {}},
 "scopes": {"soft": {"repos": ["soft-knowledge", "soft-app"]},
            "film": {"repos": ["film-notes"]},
            "house": {"repos": ["house-ops"]},
            "group": {"repos": ["soft-*", "vault-*"]},
            "vault": {"repos": ["vault-knowledge"], "confidential": true}}}
J
# the pass's section (S5's evolve-scope.md) names each source it reads; meeting-notes is left out, to be `unread`
mkdir -p "$T/sections"; export EVOLVE_SECTIONS="$T/sections"
python3 - "$D/lenses.json" > "$T/sections/evolve-scope.md" <<'PY'
import json, sys
ids = [s["id"] for l in json.load(open(sys.argv[1]))["lenses"] for s in l["sources"]
       if s["id"] not in ("meeting-notes", "dispatch", "interruptions")]
print("the board, the trim, the meeting-notes and the health of things are prose here: never a read")
print("Run `x --flag` and then the meeting-notes and the dispatch, then `y`: prose between two spans")
print("```bash\n\"$regatta\" interruptions --scope <scope>\n```")   # a verb run in a fenced block is a read
print("\n".join("- `%s`" % i for i in ids + ["cut-feedback", "pipeline-check", "deploy-log", "misfires",
                                           "scheduler", "secretclient-ledger", "secretclient-tool"]))
PY
MARK="confidential:$(printf vault | python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.read().encode()).hexdigest()[:8])')"
# what every scope's required collectors read, fresh
printf '{"goals": []}\n' > "$C/sextant/north-star.json"
printf '{"time": "%s"}\n' "$(now)" > "$L/ops.jsonl"; printf '{"time": "%s", "repo": "soft-app"}\n' "$(now)" > "$L/ops-verdicts.jsonl"
printf '%s\tsoft\tBash\n' "$(now)" > "$L/fence.log"; printf 'people\n' > "$C/helm/people"
mkdir -p "$L/render-farm"; printf 'frame 1\n' > "$L/render-farm/queue.log"     # the planted area nothing reads
# the film scope declares its own sources; commercial does not apply; meetings excluded until a date ahead
mkdir -p "$P/film-notes/production" "$P/film-notes/cuts" "$L/film-pipeline"
mkdir -p "$P/film-notes/.claude"; printf 'Read `production-notes` first.\n' > "$P/film-notes/.claude/scope-pass.md"
printf 'day 1\n' > "$P/film-notes/production/day1.md"; printf '{"time": "%s"}\n' "$(now)" > "$P/film-notes/cuts/feedback.jsonl"
printf '{"time": "%s"}\n' "$(now -30)" > "$L/film-pipeline/check.jsonl"   # a fresh file whose newest record is 30 days old
cat > "$C/aurora/scopes/film.json" <<'J'
{"sources": [
  {"id": "production-notes", "lens": "product", "kind": "path", "at": "{anchor}/production", "fresh_days": 14, "reader": "pass"},
  {"id": "cut-feedback", "lens": "product", "kind": "path", "at": "{anchor}/cuts/feedback.jsonl", "fresh_days": 14, "reader": "pass"},
  {"id": "pipeline-check", "lens": "engineering", "kind": "path", "at": "{log}/film-pipeline/check.jsonl", "fresh_days": 7, "reader": "pass"}],
 "not_applicable": ["commercial"],
 "exclude": {"meeting-notes": {"reason": "no meetings in this production", "review": "2099-01-01"}}}
J
# the household: a deploy log and misfires, a verb that is not installed, an exclusion whose review has passed
mkdir -p "$L/house"; printf '{"time": "%s"}\n' "$(now)" > "$L/house/deploy.jsonl"
cat > "$C/aurora/scopes/house.json" <<'J'
{"sources": [
  {"id": "deploy-log", "lens": "reliability", "kind": "path", "at": "{log}/house/deploy.jsonl", "fresh_days": 7, "reader": "pass", "collector": "health"},
  {"id": "misfires", "lens": "reliability", "kind": "path", "at": "{log}/house/misfires.jsonl", "fresh_days": 7, "reader": "pass"},
  {"id": "meter-log", "lens": "reliability", "kind": "path", "at": "{log}/house/deploy.jsonl"},
  {"id": "scheduler", "lens": "process", "kind": "verb", "name": "no-such-verb", "reader": "pass"}],
 "exclude": {"principles": {"reason": "household, no principles yet", "review": "2020-01-01"}},
 "conformance": [{"id": "h-deploy", "when": "deploy-house"}]}
J
# the confidential scope's profile names a client: none of it may reach an output or a record
cat > "$C/aurora/scopes/vault.json" <<'J'
{"exclude": {"meeting-notes": {"reason": "SECRETCLIENT board", "review": "2099-01-01"}},
 "sources": [{"id": "secretclient-ledger", "lens": "money", "kind": "path", "at": "{anchor}/ledger.jsonl", "reader": "pass"},
             {"id": "secretclient-tool", "lens": "tools", "kind": "verb", "name": "secretclient-cli", "reader": "secretclient-reader"}],
 "conformance": [{"id": "secretclient-rule", "when": "never-said"}]}
J

echo "lenses.json — fourteen lenses, unique ids, readers that exist, the Ring 1 size"
cat > "$T/lenses.py" <<'PY'
import json, sys, glob, os
d = json.load(open(sys.argv[1]))
mods = os.path.dirname(os.path.dirname(sys.argv[1]))
ls = d["lenses"]
srcs = [s for l in ls for s in l["sources"]]
readers = {s.get("reader") for s in srcs} - {None, "pass", "evolve"}
missing = sorted(r for r in readers if not glob.glob(os.path.join(mods, "*", "bin", r)))
ids = [s["id"] for s in srcs]
cols = {x for c in d["collectors"] for x in c["sources"]}
print(len(ls), [l["n"] for l in ls] == list(range(1, 15)), len(ids) == len(set(ids)), missing, sorted(cols - set(ids)),
      sorted(d["outcome_classes"]) == sorted(set(d["outcome_classes"])), sum(1 for _ in open(sys.argv[1])) <= 300)
PY
check "$(python3 "$T/lenses.py" "$D/lenses.json")" "14 True True [] [] True True" "14 lenses numbered 1-14, source ids unique, every reader installed, every collector's source declared, ≤ 300 lines"
check "$(grep -c -E '"/|~/|@' "$D/lenses.json")" 0 "  no absolute path, home folder or address in it: every path under a placeholder"

echo "coverage — the register over every scope, from one registry read"
out=$("$E" coverage --json); rc=$?
echo "$out" > "$T/cov1.json"
check "$rc $(echo "$out" | j '[s["scope"] for s in d["scopes"]], d["skipped_confidential"]')" "1 (['film', 'group', 'house', 'soft'], 1)" "every scope walked, the confidential one counted and never opened (judged under its own --scope): exit 1 (blind spots)"
outv=$("$E" coverage --json --scope vault)
echo "$outv" > "$T/covv.json"
check "$(echo "$outv" | j '[s["scope"] for s in d["scopes"]], d["skipped_confidential"], scope("vault")["manifest"]["scope"]')" "(['vault'], 0, '$MARK')" "  its own run names the scope in display while keeping manifest scope on its marker"
check "$(echo "$out" | j 'cell("soft", "probes")["state"], cell("soft", "principles")["state"], cell("house", "meter-log")["state"], cell("house", "meter-log")["why"]')" \
  "('source_missing', 'source_missing', 'unread', 'nothing reads it yet')" "source_missing (nothing at the path) apart from unread (nothing reads it)"
check "$(echo "$out" | j '[(cell(s, "people")["state"], cell(s, "people")["reader"]) for s in ("soft", "house")]')" "[('observed', 'evolve'), ('observed', 'evolve')]" "the people lens is read: evolve people is its reader"
check "$(echo "$out" | j 'cell("film", "pipeline-check")["state"], cell("film", "pipeline-check")["age_days"] >= 29')" "('stale', True)" "stale: the newest record's own time, not the file's mtime"
check "$(echo "$outv" | j 'cell("vault", "todo")["state"], cell("vault", "todo")["why"]')" \
  "('inaccessible', 'declared, and its repo is not on this host')" "inaccessible: declared and not readable on this yard, apart from stale"
check "$(echo "$out" | j 'sorted({c["state"] for c in scope("film")["cells"] if c["lens"] == "commercial"}), cell("film", "meeting-notes")["state"], cell("film", "meeting-notes").get("overdue")')" \
  "(['not_applicable'], 'excluded', False)" "the film profile: commercial not applicable, meetings excluded until its review"
check "$(echo "$out" | j 'cell("film", "cut-feedback")["state"], cell("film", "production-notes")["state"]')" "('observed', 'observed')" "  its own sources read: cut feedback by the section, production notes by the anchor's own scope-pass.md"
check "$(echo "$out" | j 'cell("house", "scheduler")["state"], cell("house", "misfires")["state"], cell("house", "principles")["overdue"]')" \
  "('source_missing', 'source_missing', True)" "the household: a verb not installed, a log not there, an exclusion past its review"
check "$(echo "$out" | j 'cell("group", "repo-git")["state"], cell("group", "todo")["state"], cell("group", "agents-md")["state"]')" \
  "('observed', 'observed', 'observed')" "an open scope over a confidential repo (by glob): that member skipped, never judged (else inaccessible)"
check "$(echo "$out" | j 'cell("soft", "repo-git")["state"], cell("soft", "scope-pass-md")["state"]')" "('observed', 'observed')" "the anchor's and every member's sources observed"
check "$(echo "$out" | j 'cell("soft", "meeting-notes")["state"], cell("soft", "meeting-notes")["why"]')" \
  "('unread', 'the pass section (evolve-scope.md) does not read it yet')" "  a source the pass's section names only in prose: unread, though it is there"

echo "coverage — the surface diff names the planted area"
check "$(echo "$out" | j '"log:render-farm" in d["surface"]["unobserved"], "repo:orphan" in d["surface"]["unobserved"]')" "(True, True)" "the planted log area and the repo in no scope: named"
check "$(echo "$out" | j '[u for u in d["surface"]["unobserved"] if u.startswith(("log:ops", "log:fence", "log:film", "log:house", "config:aurora", "config:sextant/north", "repo:soft", "config:repos"))]')" "[]" "  what a source reads is not on it"
mkdir -p "$L/plumb/asks/golden"; for f in overrules.jsonl theme-merges.json theme-merges.jsonl golden/texts.jsonl; do printf '{}\n' > "$L/plumb/asks/$f"; done
check "$("$E" coverage --json --no-record | j '[u for u in d["surface"]["unobserved"] if u.startswith("log:plumb")]')" "[]" "  plumb's asks: its merge map and log and the golden text are ignored, never a blind spot"
: > "$C/sextant/north-star.json.before-link.t"
check "$("$E" coverage --json --no-record | j '[u for u in d["surface"]["unobserved"] if "before-link" in u]')" "[]" "  the plain copy the overlay's --config kept beside a link: no blind spot"
rm "$C/sextant/north-star.json.before-link.t"
rm -f "$L/plumb/asks/golden/texts.jsonl" "$L/plumb/asks/overrules.jsonl" "$L/plumb/asks/theme-merges.json" "$L/plumb/asks/theme-merges.jsonl"; rmdir "$L/plumb/asks/golden" "$L/plumb/asks" "$L/plumb"
SLUG=$(python3 -c 'import re, sys; print(re.sub(r"[^A-Za-z0-9]", "-", sys.argv[1]))' "$P/vault-knowledge")
mkdir -p "$L/$SLUG" "$L/${SLUG}-sub"; printf 'secret-inside\n' > "$L/$SLUG/x"; printf 'sub\n' > "$L/${SLUG}-sub/y"
ln -s "$L/$SLUG" "$L/${SLUG}-link"
out=$("$E" coverage --json --no-record)
echo "$out" > "$T/cov-slug.json"
check "$(echo "$out" | j '"log:'"$SLUG"'" in d["surface"]["unobserved"], [u for u in d["surface"]["unobserved"] if "-sub" in u or "-link" in u], d["surface"]["unobserved_unnamed"], d["surface"]["fenced"]')" "(True, [], 2, 2)" "  registered repo log slug named (never opened); descendant slug and symlink withheld in unobserved_unnamed"
check "$(echo "$out" | grep -c 'secret-inside')" 0 "  fenced log folder is never opened"
check "$("$E" validate coverage "$T/cov-slug.json" | tail -1)" "coverage: 1 record, all hold" "  coverage schema accepts optional unobserved_unnamed"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["surface"].pop("unobserved_unnamed", None); json.dump(d, open(sys.argv[2], "w"))' "$T/cov-slug.json" "$T/cov-nouu.json"
check "$("$E" validate coverage "$T/cov-nouu.json" | tail -1)" "coverage: 1 record, all hold" "  and accepts records without unobserved_unnamed"
# a linked checkout of the confidential repo: its folder's name is free text, so its log entry is only counted
WSLUG="${SLUG%vault-knowledge}larkspur-wt"; mkdir -p "$L/$WSLUG" "$T/aside"; mkrepo vault-knowledge
git -C "$P/vault-knowledge" worktree add -q -b wt-t "$P/larkspur-wt"
out=$("$E" coverage --json --no-record)
check "$(test -f "$P/larkspur-wt/.git" && echo linked) $(echo "$out" | grep -c larkspur) $(echo "$out" | j 'd["surface"]["unobserved_unnamed"], d["surface"]["fenced"]')" "linked 0 (3, 3)" "  a linked checkout's log entry: counted, never named"
rmdir "$L/$WSLUG"; mv "$P/vault-knowledge" "$P/larkspur-wt" "$T/aside/"   # absent here again, as the cases below want it
# an open scope's source that reads inside the fenced folder: read, not a blind spot
cp "$C/aurora/scopes/film.json" "$T/film.slug"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["sources"].append({"id": "slug-state", "lens": "money", "kind": "path", "at": "{log}/" + sys.argv[2] + "/x", "reader": "pass"}); json.dump(d, open(sys.argv[1], "w"))' "$C/aurora/scopes/film.json" "$SLUG"
check "$("$E" coverage --json --no-record | j '"log:'"$SLUG"'" in d["surface"]["unobserved"], d["surface"]["unobserved_unnamed"]')" "(False, 1)" "  a source inside a fenced log folder reads it, and the link to it"
cp "$T/film.slug" "$C/aurora/scopes/film.json"
# a registry key that is no path: listed, never the end of the report
cp "$C/repos.json" "$T/repos.nul.bak"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["/srv/a\0b"] = {}; json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
check "$("$E" coverage --json --no-record | j '"repo:/srv/a\0b" in d["surface"]["unobserved"], "repo:orphan" in d["surface"]["unobserved"]')" "(True, True)" "  a registry key that is no path: listed beside the others"
for conf in false true; do
  python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["/srv/a\0b"] = {}; d["scopes"]["nul-sc"] = {"repos": ["/srv/*"], "confidential": sys.argv[3] == "true"}; json.dump(d, open(sys.argv[2], "w"))' "$T/repos.nul.bak" "$C/repos.json" "$conf"
  check "$("$E" coverage --json --no-record | j '"repo:/srv/a\0b" in d["surface"]["unobserved"], "repo:orphan" in d["surface"]["unobserved"]')" "(True, True)" "    and where a scope takes it by a glob (confidential: $conf)"
done
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"]["soft"]["repos"].append("/srv/x\0y"); json.dump(d, open(sys.argv[2], "w"))' "$T/repos.nul.bak" "$C/repos.json"
check "$("$E" coverage --json --no-record --scope soft | j '[w for w in scope("soft")["manifest"]["why"] if "no path" in w], scope("soft")["manifest"]["quiet_ok"]')" "(['1 of its repos in the registry: no path'], False)" "  an entry that is no path: said, and the scope never quiet"
cp "$T/repos.nul.bak" "$C/repos.json"
rm -rf "${L:?}/$SLUG" "${L:?}/${SLUG}-sub" "${L:?}/${SLUG}-link"
# absolute anchor watches its repo; absolute glob watches none (names-open S8/S9)
mkdir -p "$P/abs-anchor"; git -C "$P/abs-anchor" init -q
cp "$C/repos.json" "$T/repos.abs.bak"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["abs-anchor"] = {}; d["scopes"]["abs-sc"] = {"repos": [sys.argv[2] + "/abs-anchor", sys.argv[2] + "/orph*"]}; json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json" "$P"
out=$("$E" coverage --json --no-record)
check "$(echo "$out" | j '"repo:abs-anchor" in d["surface"]["unobserved"], "repo:orphan" in d["surface"]["unobserved"]')" "(False, True)" "  an absolute anchor entry watches its repo; an absolute glob watches none"
cp "$T/repos.abs.bak" "$C/repos.json"; rm -rf "$P/abs-anchor"

echo "coverage — scope named in display, confidential profile internals still withheld"
cp "$C/aurora/scopes/vault.json" "$T/vault.orig"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["sources"].append({"id": "secretclient-books", "lens": "money", "kind": "path", "at": "{log}/secretclient/books.jsonl", "reader": "pass"}); json.dump(d, open(sys.argv[1], "w"))' "$C/aurora/scopes/vault.json"
mkdir -p "$L/secretclient"; printf '{}\n' > "$L/secretclient/books.jsonl"; printf 'x\n' > "$L/secretclient/board-notes.txt"
out=$("$E" coverage --json --no-record)
check "$(echo "$out" | grep -c -i secretclient) $(echo "$out" | j 'd["surface"]["fenced"], d["surface"]["unobserved_unnamed"]')" "0 (1, 0)" "a confidential profile's own {log} folder: counted in fenced (not unobserved_unnamed), never named, nor its siblings"
printf '{"sources": [' > "$C/aurora/scopes/vault.json"
out=$("$E" coverage --json --no-record)
check "$(echo "$out" | grep -c -i secretclient) $(echo "$out" | j '[u for u in d["surface"]["unobserved"] if not u.startswith("repo:")], d["surface"]["unobserved_unnamed"] >= 1')" "0 ([], True)" "  with its profile torn (its folders unknown), no log or config entry is named and unresolved ones count in unobserved_unnamed"
cp "$T/vault.orig" "$C/aurora/scopes/vault.json"; rm -rf "${L:?}/secretclient"
check "$(grep -c -i 'secretclient' "$T/cov1.json" "$T/covv.json" | tr '\n' ' ')" "$T/cov1.json:0 $T/covv.json:0 " "the JSON names none of the confidential profile's private words"
"$E" coverage --no-record > "$T/cov.txt"; "$E" coverage --no-record --scope vault > "$T/covv.txt"
check "$(grep -c -i 'secretclient' "$T/cov.txt" "$T/covv.txt" | tr '\n' ' ')$(grep -c "^scope vault:" "$T/covv.txt") $(grep -c "^1 confidential scope judged only inside it" "$T/cov.txt")" "$T/cov.txt:0 $T/covv.txt:0 1 1" "  text form names the scope in its own run and keeps profile words out"
check "$(echo "$(cat "$T/covv.json")" | j 'cell("vault", "profile-source-1")["state"]')" "inaccessible" "  its profile's own source is counted under a neutral id"
check "$(j 'cell("vault", "profile-source-2")["state"], cell("vault", "profile-source-2")["reader"], cell("vault", "profile-source-2")["why"]' < "$T/covv.json")" \
  "('source_missing', 'tool', 'nothing there')" "  its profile's verb and reader named by neither word: a neutral reader and why"
check "$(grep -c -i 'secretclient' "$EVOLVE_STATE/coverage.jsonl") $(ls "$EVOLVE_STATE/manifests" | grep -c -i vault)" "0 0" "  the record holds no private profile words and manifest filenames keep the marker"
check "$(j 'sorted(scope("vault")["manifest"]["hashes"])' < "$T/covv.json") $(j '"refs" in scope("soft")["manifest"]' < "$T/cov1.json")" "['lenses', 'north_star'] False" "  the global record: no hash of its entry or profile to confirm a guess against, and nobody's heads"

echo "coverage — the collector manifest a quiet receipt rests on, against the last complete pass"
q() { "$E" coverage --json --scope soft "$@" | j 'scope("soft")["manifest"]["quiet_ok"], scope("soft")["manifest"]["changed"], scope("soft")["manifest"]["changed_sources"]'; }
# a whole pass: its opening run (recorded), then --promote once its receipt is complete
land() { python3 "$D/tests/land_baseline.py" "$EVOLVE_STATE/manifests/soft.complete.json" "$P/soft-knowledge"; }   # as evolve record commits it
settle() { "$E" coverage --scope soft --open > /dev/null; "$E" coverage --scope soft --promote > /dev/null; land; }
check "$(j 'scope("soft")["manifest"]["quiet_ok"], scope("soft")["manifest"]["changed"]' < "$T/cov1.json")" "(False, ['no complete pass yet'])" "a first run: never quiet"
mkdir -p "$EVOLVE_STATE/receipts/soft"; printf '{"time": "%s"}\n' "$(now)" > "$EVOLVE_STATE/receipts/soft/week-digest.json"
check "$(q)" "(False, ['no complete pass yet'], [])" "a run that only looked moves no baseline: still not quiet"
settle
out=$("$E" coverage --json --scope soft)
check "$(echo "$out" | j 'scope("soft")["manifest"]["quiet_ok"], scope("soft")["manifest"]["why"], d["surface"]["items"]')" "(True, [], 0)" "after a complete pass, nothing changed, every required collector fresh: quiet allowed (--scope: no surface)"
check "$(echo "$out" | j '[c["id"] for c in scope("soft")["manifest"]["collectors"] if not c["fresh"]]')" "['research', 'carried']" "  a collector not required (the night's research, the findings an empty evolve/ lacks) may be missing"
mv "$EVOLVE_STATE/receipts/soft/week-digest.json" "$T/receipt"
check "$("$E" coverage --json --scope soft --no-record | j 'scope("soft")["manifest"]["why"]')" "['collector digest: week-digest no run receipt']" "an installed verb that never ran: no fresh collector"
mv "$T/receipt" "$EVOLVE_STATE/receipts/soft/week-digest.json"
printf '{"goals": ["g1"]}\n' > "$C/sextant/north-star.json"
check "$(q)" "(False, ['north_star'], ['north-star'])" "the North Star changed: not quiet"
check "$(q)" "(False, ['north_star'], ['north-star'])" "  and still not, however many runs look, until a complete pass"
settle; check "$(q)" "(True, [], [])" "  quiet once a complete pass has seen it (--promote)"
sleep 1; printf '{"time": "%s"}\n' "$(now)" >> "$L/ops.jsonl"
check "$(q)" "(True, [], [])" "a shared log's routine record does not wake the scope"
printf '{"time": "%s", "repo": "soft-app"}\n' "$(now)" >> "$L/ops-verdicts.jsonl"
check "$(q)" "(False, [], ['ops-verdicts'])" "  an ops verdict (a source marked wakes) does"
settle; sleep 1
printf 'more\n' >> "$P/soft-app/AGENTS.md"; git -C "$P/soft-app" commit -qam more
check "$(q --no-record)" "(False, ['git'], [])" "a commit in the second member, not only the anchor, wakes the scope (its heads, which judge a committed file)"
settle
printf 'old\n' > "$P/soft-app/old.txt"; git -C "$P/soft-app" add old.txt
GIT_COMMITTER_DATE="2020-01-01T00:00:00Z" GIT_AUTHOR_DATE="2020-01-01T00:00:00Z" git -C "$P/soft-app" commit -q -m old
check "$(q --no-record)" "(False, ['git'], [])" "  a branch head moved by a commit dated long before the cutoff (a fast-forward): the heads, read as values"
settle; git -C "$P/soft-app" switch -q -c side; printf 'w\n' > "$P/soft-app/w.txt"; git -C "$P/soft-app" add w.txt; git -C "$P/soft-app" commit -qm w; git -C "$P/soft-app" switch -q main
check "$(q --no-record)" "(False, ['git'], [])" "  a commit on another branch (a worktree's) too"
settle; sleep 1
# a whole pass: its opening run, then what it writes itself — the findings in place, its records branch, its session
"$E" coverage --scope soft --open > /dev/null
printf '{}\n' > "$P/soft-knowledge/evolve/2026-11-08.findings.json"
sleep 1; git -C "$P/soft-knowledge" switch -q -c claude/x/2026-11-08-scope-pass; mkdir -p "$P/soft-knowledge/dreams"; printf 'd\n' > "$P/soft-knowledge/dreams/2026-11-08.md"
git -C "$P/soft-knowledge" add dreams; git -C "$P/soft-knowledge" commit -qm dream; git -C "$P/soft-knowledge" switch -q main
git -C "$P/soft-knowledge" merge -q --ff-only claude/x/2026-11-08-scope-pass
KS="$CP/$(python3 -c 'import re, sys; print(re.sub(r"[^A-Za-z0-9]", "-", sys.argv[1]))' "$P/soft-knowledge")"; mkdir -p "$KS"; printf '{}\n' > "$KS/pass-1.jsonl"
"$E" coverage --scope soft --promote --session pass-1 > /dev/null; land
check "$(q --no-record)" "(True, [], [])" "the pass's own writes (its findings, its records branch and their merge, its session) are no change to it"
sleep 1; printf '{}\n' > "$KS/pass-2.jsonl"   # the next pass is running: its session started before its opening run
check "$("$E" coverage --json --scope soft --open --session pass-2 | j 'scope("soft")["manifest"]["quiet_ok"]')" "True" "  nor is the running pass's own session to its opening run (--open --session)"
"$E" coverage --scope soft --promote > /dev/null; land
check "$(q --no-record)" "(True, [], [])" "  and the baseline keeps it, promoted without naming it again"
printf '{"findings": [{"evidence_refs": 7}], "x": 1}\n' > "$P/soft-knowledge/evolve/2026-11-09.findings.json"
out=$("$E" coverage --json --no-record); rc=$?
check "$rc $(echo "$out" | j 'len(d["scopes"])')" "1 4" "a findings file of the wrong shape in an anchor: read past, every scope still judged, never a crash"
chmod 000 "$P/soft-knowledge/evolve"
"$E" coverage --json --no-record > /dev/null 2> "$T/err"; rc=$?
chmod 755 "$P/soft-knowledge/evolve"
check "$rc $(grep -c -E 'Errno|soft-knowledge' "$T/err")" "1 0" "  an anchor's findings folder not readable: no count, never a crash, no path on stderr"
printf '{"findings": 1}\n' > "$P/soft-knowledge/evolve/2026-11-09.findings.json"
"$E" coverage --scope soft --no-record > /dev/null; check "$?" 1 "  nor when its findings are no list"
rm -f "$P/soft-knowledge/evolve/2026-11-09.findings.json"
settle; sleep 1; printf '{"time": "%s", "repo": "soft-app"}\n' "$(now 30)" >> "$L/ops-verdicts.jsonl"
check "$(q)" "(False, [], ['ops-verdicts'])" "a record stamped ahead of the clock: a change once"
settle; check "$(q --no-record)" "(True, [], [])" "  then seen, never a wake every night until its date"
printf '{"sources": [{"id": "x-todo", "lens": "product", "kind": "path", "at": "{repo}/TODO.md", "need": null, "reader": "evolve"}]}\n' > "$C/aurora/scopes/soft.json"
check "$("$E" coverage --json --scope soft --no-record | j 'cell("soft", "x-todo")["state"]')" "observed" "a source whose need is null reads as any (one member has it), never as all"
rm -f "$C/aurora/scopes/soft.json"
printf '{"ignore": 5}\n' > "$C/aurora/surface.json"; "$E" coverage --no-record > /dev/null; check "$?" 1 "an ignore list of the wrong shape: read past, never a crash"; rm -f "$C/aurora/surface.json"
"$E" coverage --scope soft --open > /dev/null; sleep 1
printf '{"time": "%s", "repo": "soft-app"}\n' "$(now)" >> "$L/ops-verdicts.jsonl"
"$E" coverage > /dev/null; "$E" coverage --scope soft > /dev/null   # other runs, recorded, while the pass runs
"$E" coverage --scope soft --promote > /dev/null; land
check "$(q --no-record)" "(False, [], ['ops-verdicts'])" "--promote takes the opening run's manifest, whatever runs came between: the verdict is still a change"
sleep 1; before=$(now); sleep 1; settle
printf '{"time": "%s", "repo": "soft-app"}\n' "$before" >> "$L/ops-verdicts.jsonl"
check "$(q --no-record)" "(False, [], ['ops-verdicts'])" "a record stamped before the cutoff and written after it: still a change (past the newest row read)"
settle
settle; sleep 1
mkdir -p "$CP/$(python3 -c 'import re, sys; print(re.sub(r"[^A-Za-z0-9]", "-", sys.argv[1]))' "$P/soft-app")"
printf '{"type":"user","message":{"content":"Please fix the scope app"}}\n' > "$CP/$(python3 -c 'import re, sys; print(re.sub(r"[^A-Za-z0-9]", "-", sys.argv[1]))' "$P/soft-app")/new.jsonl"
check "$(q --no-record)" "(False, [], ['sessions'])" "a session of the scope since the baseline (a real owner prompt in its transcript): not quiet"
settle
check "$("$E" coverage --json --scope soft --no-record --since "$(now -1)" | j 'all(x in scope("soft")["manifest"]["changed_sources"] for x in ("sessions", "ops-verdicts"))')" "True" "--since still counts owner sessions and member verdicts older than the complete baseline"
cp "$C/repos.json" "$T/repos.before"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"]["soft"]["repos"].append("orphan"); json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
check "$(q --no-record)" "(False, ['registry', 'git'], [])" "the scope's registry entry changed (a member added, its refs with it): not quiet"
cp "$T/repos.before" "$C/repos.json"
"$E" coverage --scope soft --since last-week > /dev/null 2>&1; check "$?" 2 "an unreadable --since: exit 2, never a silent pass"
"$E" coverage --scope soft --since 2026-11-01 --no-record > /dev/null 2>&1; check "$?" 2 "  a bare date: exit 2 (the manifest's schema reads a time, and --promote would refuse what --open wrote)"
# a baseline with no heads to compare: git counts as changed, never as not judged
settle
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d.pop("refs", None); json.dump(d, open(sys.argv[1], "w"))' "$EVOLVE_STATE/manifests/soft.complete.json"; land
check "$(q --no-record | cut -c1-6)" "(False" "a baseline with no heads: not quiet (git is a change, never unjudged)"
settle
# a log written only when something happens: old is not stale, so a quiet week stays quiet
printf '2026-10-01T00:00:00+00:00\tsoft\tBash\n' > "$L/fence.log"
check "$(q --no-record) $("$E" coverage --json --scope soft --no-record | j 'cell("soft", "fence-log")["state"]')" "(True, [], []) observed" "  the fence log a month old: still observed, still quiet (it is written only on a denial)"
"$E" coverage --promote > /dev/null 2>&1; check "$?" 2 "--promote without --scope: exit 2"
"$E" coverage --scope soft --session s1 --no-record > /dev/null 2>&1; check "$?" 2 "  --session without --open or --promote (it would be lost): exit 2"
"$E" coverage --scope soft --promote --no-record > /dev/null 2>&1; check "$?" 2 "  --promote with --no-record (it writes the baseline): exit 2"
"$E" coverage --scope soft --open --no-record > /dev/null 2>&1; check "$?" 2 "  --open unrecorded: exit 2"
cp "$C/repos.json" "$T/repos.before"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["soft-app-x"] = {}; d["scopes"]["vault"]["repos"].append("soft-app-x"); d["scopes"]["odd"] = ["film-notes"]; d["scopes"]["odd2"] = {"repos": 5}; json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
settle; sleep 1; SX="$CP/$(python3 -c 'import re, sys; print(re.sub(r"[^A-Za-z0-9]", "-", sys.argv[1]))' "$P/soft-app-x")"; mkdir -p "$SX"; printf '{}\n' > "$SX/s.jsonl"
check "$(q --no-record)" "(True, [], [])" "a confidential repo whose name starts with a member's: its sessions are not the member's (never stat'ed for it)"
rm -rf "$SX"
"$E" coverage --scope odd --no-record > /dev/null 2>&1; check "$?" 2 "a scope entry that is no object: --scope refuses it, exit 2"
check "$("$E" coverage --json --no-record | j 'd["bad_scopes"]')" "2" "  a full run counts it and one whose repos is no list, a blind spot each, never a crash"
"$E" coverage --scope odd2 --no-record > /dev/null 2>&1; check "$?" 2 "  --scope on one whose repos is no list: exit 2"
"$E" conformance --no-record > /dev/null 2>&1; check "$?" 1 "  conformance skips them, never a crash"
cp "$T/repos.before" "$C/repos.json"
rm -f "$EVOLVE_STATE/manifests/film.opening.json"
mkrepo secret-k; mkdir -p "$P/secret-k/.claude"; printf 'Run `dispatch` here.\n' > "$P/secret-k/.claude/scope-pass.md"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["secret-k"] = {}; d["scopes"]["conf2"] = {"repos": ["secret-k"], "confidential": True}; d["scopes"]["umb"] = {"repos": ["secret-k", "soft-knowledge"]}; json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
check "$("$E" coverage --json --scope umb --no-record | j 'cell("umb", "dispatch")["state"]')" "unread" "an open scope whose anchor is a confidential repo: that repo's scope-pass.md is never read for it"
check "$("$E" coverage --json --scope conf2 --no-record | j 'cell(d["scopes"][0]["scope"], "dispatch")["state"]')" "observed" "  the confidential scope's own run reads it"
"$E" coverage --scope conf2 --open > /dev/null
check "$(cat "$EVOLVE_STATE"/manifests/confidential-*.json | grep -c 'secret-k')" "0" "  its manifest files, its repo on this host, name no repo: heads under hashed keys"
cp "$T/repos.before" "$C/repos.json"
"$E" coverage --scope film --promote > /dev/null 2>&1; check "$?" 2 "  --promote with no opening run's manifest: exit 2"
printf '{"lenses": [{"id": "a", "sources": [{"id": "x", "kind": "verb", "name": "week-digest", "reader": "evolve"}]}]}\n' > "$T/one-lens.json"
EVOLVE_LENSES="$T/one-lens.json" "$E" coverage --scope soft --no-record > /dev/null; rc1=$?
printf '{"sources": [' > "$C/aurora/scopes/soft.json"
EVOLVE_LENSES="$T/one-lens.json" "$E" coverage --scope soft --no-record > "$T/torn.txt"; rc2=$?
rm -f "$C/aurora/scopes/soft.json"
check "$rc1 $rc2 $(grep -c 'profile        unreadable' "$T/torn.txt")" "0 1 1" "every cell seen: exit 0; the same with the profile torn is a blind spot: exit 1"
"$E" coverage --scope house --open > /dev/null; "$E" coverage --scope house --promote > /dev/null; sleep 1; printf '{"time": "%s"}\n' "$(now)" >> "$L/house/misfires.jsonl"
check "$("$E" coverage --json --scope house --no-record | j 'scope("house")["manifest"]["changed_sources"]')" "['misfires']" "a household misfire (a log its own profile declares) wakes the household"
check "$("$E" coverage --json --scope house --no-record | j 'scope("house")["manifest"]["quiet_ok"], scope("house")["manifest"]["overdue"]')" "(False, ['principles'])" "an exclusion past its review: never quiet"
check "$("$E" coverage --json --scope house --no-record | j '[c["sources"] for c in scope("house")["manifest"]["collectors"] if c["id"] == "health"][0]')" "['fence-log', 'deploy-log']" "  a profile source joins the collector it names"
rm -f "$L/ops-verdicts.jsonl"
check "$("$E" coverage --json --scope soft --no-record | j 'scope("soft")["manifest"]["quiet_ok"], scope("soft")["manifest"]["why"][0]')" \
  "(False, 'collector ops: ops-verdicts source_missing')" "a required collector without its source: not quiet, named"
printf '{"time": "%s", "repo": "soft-app"}\n' "$(now)" > "$L/ops-verdicts.jsonl"
cp "$C/aurora/scopes/film.json" "$T/film.good"; printf '{"sources": [' > "$C/aurora/scopes/film.json"
check "$("$E" coverage --json --scope film --no-record | j 'scope("film")["manifest"]["quiet_ok"], "the profile cannot be read (JSONDecodeError)" in scope("film")["manifest"]["why"]')" \
  "(False, True)" "a torn profile: never quiet"
cp "$T/film.good" "$C/aurora/scopes/film.json"
if [ "$(id -u)" != 0 ]; then
  chmod 000 "$L/fence.log"
  check "$("$E" coverage --json --scope soft --no-record | j 'cell("soft", "fence-log")["state"]')" "inaccessible" "a file present and unreadable here: inaccessible"
  chmod 644 "$L/fence.log"
else
  echo "  note: running as root, so an unreadable file cannot be made; the absent-repo case above covers inaccessible"
fi

echo "coverage — the record and the manifests hold their schemas"
n=$(grep -c '' "$EVOLVE_STATE/coverage.jsonl")
check "$("$E" validate coverage "$EVOLVE_STATE/coverage.jsonl" | tail -1)" "coverage: $n records, all hold" "coverage.jsonl: a line a recorded run, each one a valid coverage record"
check "$("$E" validate manifest "$EVOLVE_STATE/manifests/soft.json" --quiet; "$E" validate manifest "$EVOLVE_STATE/manifests/soft.complete.json" --quiet; echo "rc=$?")" "rc=0" "  the manifest and the complete pass's baseline"
check "$(j '[(c["source"], c["required"]) for c in scope("soft")["cells"] if c["source"] in ("fence-log", "probes")]' < "$T/cov1.json")" "[('probes', False), ('fence-log', True)]" "  a cell is required when a required collector reads it"
cp "$C/aurora/scopes/house.json" "$T/house.good"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["sources"][0]["fresh_days"] = "two weeks"; json.dump(d, open(sys.argv[1], "w"))' "$C/aurora/scopes/house.json"
out=$("$E" coverage --json --no-record); rc=$?
check "$rc $(echo "$out" | j 'len(d["scopes"]), "the profile cannot be read (profile source 1: source deploy-log: fresh_days is no number)" in scope("house")["manifest"]["why"]')" \
  "1 (4, True)" "a profile value of the wrong type: that scope's profile error, every scope still judged, never a crash"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["sources"][0]["lens"] = ["reliability"]; d["not_applicable"] = [["x"]]; json.dump(d, open(sys.argv[1], "w"))' "$C/aurora/scopes/house.json"
out=$("$E" coverage --json --no-record); rc=$?
check "$rc $(echo "$out" | j 'len(d["scopes"]), scope("house")["manifest"]["quiet_ok"]')" "1 (4, False)" "  a lens or a not_applicable entry of the wrong shape: the same, never a TypeError"
cp "$T/house.good" "$C/aurora/scopes/house.json"
for typo in 'd["sources"][0]["collector"] = "helth"' 'd["sources"][0]["need"] = "some"'; do
  python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); exec(sys.argv[2]); json.dump(d, open(sys.argv[1], "w"))' "$C/aurora/scopes/house.json" "$typo"
  check "$("$E" coverage --json --scope house --no-record | j 'any("the profile cannot be read" in w for w in scope("house")["manifest"]["why"])')" "True" "  a typo ($typo) is a profile error, never a requirement silently dropped"
  cp "$T/house.good" "$C/aurora/scopes/house.json"
done

echo "coverage — freshness over presence: an output that stopped is never observed (Evolve 2026-12-19)"
verb_check() {   # VERB, then check's own words: trim and beacon are not public, so the published tree has neither verb
  local v=$1; shift
  if ls "$D"/../*/bin/"$v" > /dev/null 2>&1; then check "$@"; else echo "  SKIP $3 (the verb $v is not in this tree)"; fi
}
st() { "$E" coverage --json --scope soft --no-record | j 'cell("soft", "'"$1"'")["state"], cell("soft", "'"$1"'")["why"]'; }
mkdir -p "$T/soft-ev"; mv "$P/soft-knowledge/evolve/"*.findings.json "$T/soft-ev/"
check "$(st carried-findings)" "('source_missing', 'no findings in evolve/ and no records branch to read')" "an evolve/ with no findings and no records branch: source_missing, never observed"
day=$(now -2 | cut -c1-10); rb="claude/testhost/$day-scope-pass"
printf '{"findings": [{"id": "soft-one"}]}\n' > "$T/soft-f.json"
blob=$(git -C "$P/soft-knowledge" hash-object -w "$T/soft-f.json")
tree=$(printf '100644 blob %s\t%s.findings.json\n' "$blob" "$day" | git -C "$P/soft-knowledge" mktree)
tree=$(printf '040000 tree %s\tevolve\n' "$tree" | git -C "$P/soft-knowledge" mktree)
git -C "$P/soft-knowledge" update-ref "refs/heads/$rb" "$(git -C "$P/soft-knowledge" commit-tree "$tree" -m records)"
printf '{"receipt": "complete", "scope": "soft", "day": "%s", "records_ref": "%s"}\n' "$day" "$rb" > "$EVOLVE_STATE/receipts/soft/$day-receipt.json"
check "$(st carried-findings)" "('observed', None)" "  findings on the records branch a complete receipt names: observed"
python3 -c 'import os, sys, time; os.utime(sys.argv[1], (time.time() - 90 * 86400,) * 2)' "$P/soft-knowledge/evolve"
check "$(st carried-findings)" "('observed', None)" "  an evolve/ folder untouched for 90 days: the findings' own day grades them, never its mtime"
# one bad data file is one cell, never the run's end: a byte that is no UTF-8, JSON nested past the parser
python3 -c 'import sys; open(sys.argv[1], "wb").write(b"{\"findings\": [\"\xe9\"]}"); open(sys.argv[2], "w").write("[" * 200000)' "$T/bad-byte" "$T/bad-deep"
rec_at() {   # rec_at FILE: the records branch holds FILE as the day's findings
  local b t; b=$(git -C "$P/soft-knowledge" hash-object -w "$1")
  t=$(printf '100644 blob %s\t%s.findings.json\n' "$b" "$day" | git -C "$P/soft-knowledge" mktree)
  t=$(printf '040000 tree %s\tevolve\n' "$t" | git -C "$P/soft-knowledge" mktree)
  git -C "$P/soft-knowledge" update-ref "refs/heads/$rb" "$(git -C "$P/soft-knowledge" commit-tree "$t" -m records)"
}
for bad in bad-byte bad-deep; do
  rec_at "$T/$bad"
  check "$(st carried-findings)" "('source_missing', 'no findings in evolve/ and no records branch to read')" "  $bad findings on the records branch: that cell, never the whole run's end"
done
rec_at "$T/soft-f.json"
printf '[]\n' > "$P/soft-knowledge/evolve/$day.findings.json"
check "$(st carried-findings)" "('observed', None)" "  a leftover file of that day that is no findings record never hides the branch's"
rm -f "$P/soft-knowledge/evolve/$day.findings.json"
rmdir "$P/soft-knowledge/evolve"
check "$(st carried-findings)" "('observed', None)" "  with evolve/ itself gone, the records branch still counts (as reconcile_carried reads it)"
old=$(now -12 | cut -c1-10); mv "$EVOLVE_STATE/receipts/soft/$day-receipt.json" "$T/rc-day.json"
printf '{"receipt": "complete", "scope": "soft", "day": "%s", "records_ref": "%s"}\n' "$old" "$rb" > "$EVOLVE_STATE/receipts/soft/$old-receipt.json"
blob=$(git -C "$P/soft-knowledge" hash-object -w "$T/soft-f.json")
tree=$(printf '100644 blob %s\t%s.findings.json\n' "$blob" "$old" | git -C "$P/soft-knowledge" mktree)
tree=$(printf '040000 tree %s\tevolve\n' "$tree" | git -C "$P/soft-knowledge" mktree)
git -C "$P/soft-knowledge" update-ref "refs/heads/$rb" "$(git -C "$P/soft-knowledge" commit-tree "$tree" -m records)"
check "$("$E" coverage --json --scope soft --no-record | j 'cell("soft", "carried-findings")["state"], cell("soft", "carried-findings")["why"].endswith("days old, fresh within 8")')" "('stale', True)" "  a records branch 12 days old with evolve/ gone: aged by its day, stale"
rm -f "$EVOLVE_STATE/receipts/soft/$old-receipt.json"; mv "$T/rc-day.json" "$EVOLVE_STATE/receipts/soft/$day-receipt.json"
blob=$(git -C "$P/soft-knowledge" hash-object -w "$T/soft-f.json")
tree=$(printf '100644 blob %s\t%s.findings.json\n' "$blob" "$day" | git -C "$P/soft-knowledge" mktree)
tree=$(printf '040000 tree %s\tevolve\n' "$tree" | git -C "$P/soft-knowledge" mktree)
git -C "$P/soft-knowledge" update-ref "refs/heads/$rb" "$(git -C "$P/soft-knowledge" commit-tree "$tree" -m records)"
mkdir -p "$P/soft-knowledge/evolve"
git -C "$P/soft-knowledge" update-ref -d "refs/heads/$rb"
check "$(st carried-findings)" "('source_missing', 'no findings in evolve/ and no records branch to read')" "  that branch deleted with nothing merged: source_missing again, no error"
rm -f "$EVOLVE_STATE/receipts/soft/$day-receipt.json"
mv "$T/soft-ev/"*.findings.json "$P/soft-knowledge/evolve/"
check "$("$E" coverage --json --scope soft --no-record | j 'cell("soft", "carried-findings")["state"]')" "stale" "  old findings in an evolve/ touched just now (a clone, a checkout): stale by their own day"
cp "$T/soft-f.json" "$P/soft-knowledge/evolve/$day.findings.json"
check "$(st carried-findings)" "('observed', None)" "  a findings file of this week in evolve/: observed"
rm -f "$P/soft-knowledge/evolve/$day.findings.json"
# one bad file is one cell or one scope's profile error, never the run's end
printf '{"sources": %s\n' "$(cat "$T/bad-deep")" > "$C/aurora/scopes/soft.json"
check "$("$E" coverage --json --scope soft --no-record | j 'any("the profile cannot be read" in w for w in scope("soft")["manifest"]["why"])')" "True" "a profile nested past the parser: that scope's profile error"
printf '{"sources": [{"id": "v", "lens": "tools", "kind": "verb", "name": "helm", "config": "a\\u0000b"}]}\n' > "$C/aurora/scopes/soft.json"
out=$("$E" coverage --json --no-record); rc=$?
check "$rc $(echo "$out" | j 'any("the profile cannot be read" in w for w in scope("soft")["manifest"]["why"])')" "1 True" "  a verb's config holding a NUL: the same, every scope still judged"
rm -f "$C/aurora/scopes/soft.json"
cp "$T/bad-deep" "$C/aurora/surface.json"; "$E" coverage --no-record > /dev/null; check "$?" 1 "  an ignore list nested past the parser: read past"; rm -f "$C/aurora/surface.json"
mkdir -p "$P/soft-knowledge/.claude"; cp "$T/bad-byte" "$P/soft-knowledge/.claude/scope-pass.md"
check "$("$E" coverage --json --scope soft --no-record | j 'cell("soft", "beacon")["state"]')" "source_missing" "  an anchor's scope-pass.md that is no UTF-8: it names no source, the run goes on"
rm -f "$P/soft-knowledge/.claude/scope-pass.md"
cat > "$T/hard.py" <<'PY'
import os, subprocess, sys
sys.path.insert(0, sys.argv[1] + "/lib")
import find_core
sys.path.insert(0, find_core.hooks())
import common
ev = common.load_source("evolve_hard", sys.argv[1] + "/bin/evolve")
os.environ["TZ"] = "Asia/Tokyo"
ev.dt.datetime.now().astimezone()
print(ev.parse_time("0001-01-01T00:00:00"))
os.path.realpath = lambda p, **k: str(p)   # Apple's 3.9.6: a NUL is no ValueError
common.config_read = lambda k: (["a\0b"], None)
print(ev._trim_tuned([]))
def slow(*a, **k):
    raise subprocess.TimeoutExpired("git", 30)
subprocess.run, unread = slow, []
print(ev._git_json(".", "HEAD:evolve/x.findings.json", unread), unread)
PY
check "$(TZ=Asia/Tokyo python3 "$T/hard.py" "$D" | tr '\n' '|')" "None|(set(), 'a line is no path')|None ['HEAD:evolve/x.findings.json']|" \
  "a year-1 stamp is no time; a NUL is no path where realpath swallows it (3.9.6); a git read that times out is told apart from no file"
# trim: its last good output is the night's verdict of a member keeping a trim vertical (its ledger keyed by the
# vertical's own repo, a slash a `__`, else `repo`, and its `vertical`, else `coding`: trimlib's night_dir)
mkdir -p "$P/soft-app/trim" "$L/testhost/trim/soft__app/coding"; printf '{"repo": "soft/app"}\n' > "$P/soft-app/trim/coding.json"
verb_check trim "$(st trim)" "('observed', None)" "trim with a vertical in a repo the night does not tune (aurora/trim-repos absent: the core's checkout): not judged"
printf '%s\n' "$P/soft-app" > "$(cfg_own aurora/trim-repos)"
mv "$L/testhost" "$T/testhost"
verb_check trim "$(st trim)" "('source_missing', \"no trim ledger on this host (the night's host keeps it; usage-report's pull copies it)\")" "  tuned, with no host's ledger here: said so, never that no verdict was filed"
mv "$T/testhost" "$L/testhost"
verb_check trim "$(st trim)" "('source_missing', 'trim has filed no night verdict')" "  trim with a vertical and no night verdict: source_missing, never observed by its binary"
printf '{"at": "%s"}\n' "$(now -12)" > "$L/testhost/trim/soft__app/coding/verdict.json"
verb_check trim "$(st trim)" "('stale', \"trim's last verdict 12 days old, fresh within 7\")" "  a verdict 12 days old: stale"
printf '{"at": "%s"}\n' "$(now -1)" > "$L/testhost/trim/soft__app/coding/verdict.json"
verb_check trim "$(st trim)" "('observed', None)" "  a verdict a day old: observed"
mv "$P/soft-app/trim/coding.json" "$P/soft-app/trim/._x.json"
verb_check trim "$(st trim)" "('observed', None)" "  an AppleDouble copy alone (a dot-named ._x.json) is no vertical: not judged"
mv "$P/soft-app/trim/._x.json" "$P/soft-app/trim/coding.json"
printf '{"vertical": "pipeline"}\n' > "$P/soft-app/trim/coding.json"; mkdir -p "$L/testhost/trim/repo/pipeline"
mv "$L/testhost/trim/soft__app/coding/verdict.json" "$L/testhost/trim/repo/pipeline/verdict.json"
verb_check trim "$(st trim)" "('observed', None)" "  a vertical with no repo: its ledger under night_dir's own default (repo), never the registry key"
mkdir -p "$T/usage-elsewhere"
verb_check trim "$(USAGE_DATA="$T/usage-elsewhere" st trim)" "('observed', None)" "  a verdict in the core's log dir while usage data sits elsewhere: still read"
printf '\351\n' > "$(cfg_own aurora/trim-repos)"
verb_check trim "$(st trim)" "('inaccessible', 'aurora/trim-repos cannot be read: the night tunes no repo')" "  a trim-repos list that does not read: inaccessible"
printf '%s\n' "$P/soft-app" > "$(cfg_own aurora/trim-repos)"; cp "$T/bad-deep" "$P/soft-app/trim/coding.json"
verb_check trim "$(st trim)" "('inaccessible', 'a trim vertical does not read: soft-app/trim/coding.json')" "  a vertical that does not load (the night fails on it): inaccessible, never observed, never the run's end"
printf '{"repo": "soft/app"}\n' > "$P/soft-app/trim/coding.json"; printf 'a\0b\n' > "$(cfg_own aurora/trim-repos)"
verb_check trim "$(st trim)" "('inaccessible', 'aurora/trim-repos cannot be read: the night tunes no repo')" "  a trim-repos line that is no path (a NUL): that cell, never the run's end"
rm -rf "$P/soft-app/trim" "$L/testhost"; rm -f "$(cfg_own aurora/trim-repos)"
# the default (no aurora/trim-repos) is the core's own checkout: a pass run from its worktree judges that repo, as one run
# from the main checkout does (ev26: every pass of a day read `observed` with no age)
cp "$C/repos.json" "$T/repos.before"; CO="$P/core-repo"; mkrepo core-repo; mkdir -p "$CO/modules" "$CO/trim"
cp -R "$D/../regatta" "$D/../aurora" "$D/../plumb" "$CO/modules/"   # plumb: trim is its verb
printf '{"repo": "core"}\n' > "$CO/trim/coding.json"
git -C "$CO" config maintenance.auto false; git -C "$CO" config gc.auto 0; git -C "$CO" add -A; git -C "$CO" commit -qm core; git -C "$CO" worktree add -q "$T/core-wt" -b side
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["core-repo"] = {}; d["scopes"]["soft"]["repos"].append("core-repo"); json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
mkdir -p "$L/testhost/trim/core/coding"
co() { "$1/modules/aurora/bin/evolve" coverage --json --scope soft --no-record | j 'cell("soft", "trim")["state"], cell("soft", "trim")["why"], cell("soft", "trim")["age_days"]'; }
none="('source_missing', 'trim has filed no night verdict', None)"
verb_check trim "$(co "$CO")" "$none" "trim by its default, from the core's main checkout: no night verdict"
verb_check trim "$(co "$T/core-wt")" "$none" "  from a worktree of it: the same, never observed with no age"
printf '{"at": "%s"}\n' "$(now -12)" > "$L/testhost/trim/core/coding/verdict.json"
verb_check trim "$(co "$T/core-wt" | grep -c "^('stale', \"trim's last verdict 12 days old, fresh within 7\", 12")" 1 "  a verdict 12 days old, from the worktree: stale, with its age"
mkdir -p "$T/nogit"; printf '#!/bin/sh\ncase " $* " in (*" --git-common-dir "*) exit 128;; esac\nexec "%s" "$@"\n' "$(command -v git)" > "$T/nogit/git"; chmod +x "$T/nogit/git"
verb_check trim "$(PATH="$T/nogit:$PATH" co "$T/core-wt" | cut -c1-54)" "('inaccessible', 'git does not name the main checkout " "  git does not answer in the worktree: inaccessible, never observed"
# a worktree of a bare repository has no main checkout: listed by its own path, it is judged
git clone -q --bare "$CO" "$T/core.git"; mv "$CO" "$T/core-aside"; git -C "$T/core.git" worktree add -q "$CO" -b bare-side
verb_check trim "$(co "$CO" | cut -c1-8)" "('stale'" "  a bare repository's worktree the scope lists: judged by its verdict"
rm -rf "$CO"; git -C "$T/core-aside" worktree prune; git -C "$T/core-aside" worktree add -q "$CO" -b listed
verb_check trim "$(co "$CO" | cut -c1-8)" "('stale'" "  a listed worktree whose main checkout no scope lists: judged by its own path"
rm -rf "$CO"; mv "$T/core-aside" "$CO"
printf '%s\n' "$T/core-wt" > "$(cfg_own aurora/trim-repos)"
verb_check trim "$(co "$T/core-wt")" "('observed', None, None)" "  a configured aurora/trim-repos is taken as written: a worktree named there is no member"
rm -f "$(cfg_own aurora/trim-repos)"; rm -rf "$CO" "$T/core-wt" "$T/core.git" "$L/testhost"; cp "$T/repos.before" "$C/repos.json"
# beacon: a verb that needs its config, on a host without one
verb_check beacon "$(st beacon)" "('source_missing', 'beacon has no config here (beacon/config.json in the config dir)')" "a verb whose config this host lacks: source_missing"
printf '{}\n' > "$T/beacon-elsewhere.json"
verb_check beacon "$(BEACON_CONFIG="$T/beacon-elsewhere.json" st beacon)" "('observed', None)" "  its config named by \$BEACON_CONFIG, as the verb reads it first: observed"
verb_check beacon "$(BEACON_CONFIG='~no-such-user-here/b.json' st beacon)" "('inaccessible', \"beacon's config cannot be read here\")" "  \$BEACON_CONFIG under an unknown user: that cell, never the run's end"
verb_check beacon "$(BEACON_CONFIG="$T/none.json" st beacon)" "('source_missing', 'beacon has no config here (\$BEACON_CONFIG names no file)')" "  \$BEACON_CONFIG naming no file: source_missing, said so"
mkdir -p "$(cfg_own beacon)"; printf '{}\n' > "$(cfg_own beacon/config.json)"
verb_check beacon "$(st beacon)" "('observed', None)" "  with its config here: observed"
if [ "$(id -u)" != 0 ]; then
  chmod 000 "$(cfg_own beacon)"
  verb_check beacon "$(st beacon)" "('inaccessible', \"beacon's config cannot be read here\")" "  its config folder unreadable: inaccessible, never the whole run's end"
  chmod 755 "$(cfg_own beacon)"
fi
rm -f "$(cfg_own beacon/config.json)"
# ops-intake: each member's reconcile age in intake-state.json, not the shared intake log's write time
printf '{"time": "%s"}\n' "$(now)" > "$L/intake.jsonl"
cp "$T/bad-deep" "$L/intake.jsonl"
check "$(st ops-intake)" "('inaccessible', 'no dated row in it')" "an intake log nested past the parser: its cell, never the run's end"
printf '{"time": "%s"}\n' "$(now)" > "$L/intake.jsonl"
check "$(st ops-intake)" "('source_missing', 'no intake-state.json beside the intake log')" "ops-intake with a fresh log and no state file: source_missing, as ops' own check fails closed"
for bad in torn bad-byte bad-deep; do
  if [ "$bad" = torn ]; then printf '{"repos": {"soft-app"' > "$L/intake-state.json"; else cp "$T/$bad" "$L/intake-state.json"; fi
  check "$(st ops-intake)" "('inaccessible', 'intake-state.json does not read')" "  a state file that does not read ($bad): inaccessible, never observed by the log"
done
ep() { python3 -c 'import time, sys; print(int(time.time() - float(sys.argv[1]) * 86400))' "$1"; }
printf '{"repos": {"soft-knowledge": {"since": "x", "reconciled": %s}, "soft-app": {"since": "x", "reconciled": %s}}}\n' "$(ep 1)" "$(ep 2)" > "$L/intake-state.json"
check "$(st ops-intake)" "('observed', None)" "ops-intake with every member reconciled within its window: observed"
printf '{"repos": {"soft-knowledge": {"since": "x", "reconciled": %s}, "soft-app": {"since": "x", "reconciled": %s}}}\n' "$(ep 1)" "$(ep 52)" > "$L/intake-state.json"
check "$(st ops-intake)" "('stale', 'intake: soft-app reconciled 52 days ago')" "  one member reconciled 52 days ago, the log fresh: stale, named"
printf '{"repos": {"soft-knowledge": {"since": null, "reconciled": %s}, "soft-app": {"since": null, "skip": "unread"}}}\n' "$(ep 1)" > "$L/intake-state.json"
check "$(st ops-intake)" "('stale', 'intake: soft-app unread (since: None)')" "  a member never read (since: None), the other read and found empty: stale, the unread one named"
printf '{"repos": {"soft-knowledge": {"since": null}, "soft-app": {"since": null}}}\n' > "$L/intake-state.json"
check "$("$E" coverage --json --scope soft --no-record | j 'cell("soft", "ops-intake")["state"], cell("soft", "ops-intake")["age_days"]')" "('stale', None)" "  no member ever reconciled: stale with no age, never the shared log's"
check "$("$E" coverage --json --no-record | j '[u for u in d["surface"]["unobserved"] if u in ("config:beacon", "log:intake-state.json")]')" "[]" "  the state file and beacon's config are read, so the surface never lists them"
cp "$C/repos.json" "$T/repos.before-slug"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["soft-app"]["github"] = "acme/soft-app"; json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
printf '{"repos": {"soft-knowledge": {"since": "x", "reconciled": %s}}}\n' "$(ep 1)" > "$L/intake-state.json"
check "$(st ops-intake)" "('stale', 'intake: soft-app unread (since: None)')" "  a member ops reads (a GitHub slug) with no row at all: unread, as ops' own check says"
printf '{"repos": {"soft-knowledge": {"since": "x", "reconciled": %s}, "soft-app": {"since": "x"}}}\n' "$(ep 1)" > "$L/intake-state.json"
check "$(st ops-intake)" "('stale', 'intake: soft-app reconciled never')" "  a row with a cursor and no reconcile time: stale, reconciled never"
cp "$T/repos.before-slug" "$C/repos.json"
printf '{"repos": {"soft-knowledge": {"since": "x", "reconciled": %s000}, "soft-app": {"since": "x", "reconciled": NaN}}}\n' "$(ep 52)" > "$L/intake-state.json"
check "$(st ops-intake)" "('stale', 'intake: soft-knowledge reconciled 52 days ago; soft-app reconciled never')" "  a stamp in milliseconds is read, a NaN is none: judged, never a crash of the run"
rm -f "$L/intake.jsonl" "$L/intake-state.json"
# a confidential scope's rows stand in its own folder (lighthouse's ops_scopes), not in the desk's shared state
own() { python3 - "$E" "$T/own-intake" "$1" "${2:-conf}" "${3:-here}" <<'PY'
import datetime, importlib.machinery, importlib.util, json, sys, types
from pathlib import Path
loader = importlib.machinery.SourceFileLoader("evolve", sys.argv[1])
ev = importlib.util.module_from_spec(importlib.util.spec_from_loader("evolve", loader))
loader.exec_module(ev)
top, now = Path(sys.argv[2]), datetime.datetime.now(datetime.timezone.utc)
at = top / ".git" / "ops-desk"
at.mkdir(parents=True, exist_ok=True)
days, name, yard = sys.argv[3:6]
(at / "scope").write_text("conf\n")
row = {"since": "x", "reconciled": int(now.timestamp()) - int(days) * 86400} if days.isdigit() else None
(at / "intake-state.json").write_text(json.dumps({"repos": {ev.common.repo_key(top): row}}) if row else days)
pool = types.SimpleNamespace(refs=None, intake=lambda: ({"repos": {}}, None, None))
scope = types.SimpleNamespace(name=name, confidential=True, pool=pool, members=[top], reg={"repos": {ev.common.repo_key(top): {"github": "vlt/x"}}},
                              sc={"yard": ev.common.host_name() if yard == "here" else "elsewhere"})
got = ev._sense_intake(scope, lambda m: False, now, 14) or {}   # None: nothing to judge
print(got.get("state"), got.get("why"))
PY
}
check "$(own 2)" "None None" "a confidential scope's intake read two days ago, by its own folder: fresh"
check "$(own 40)" "stale intake: 1 member unread or past 14 days" "  40 days ago: stale"
check "$(own torn)" "inaccessible the scope's own intake-state.json does not read" "  a state that does not read: inaccessible, never fresh"
check "$(own 2 renamed)" "stale intake: the scope's issues are not read on its own yard" "  its folder marked for another name, as after a rename: stale, for ops reads none of it"
check "$(own 2 renamed away)" "None None" "  and off its yard, where ops never reads it: not judged"
# week-digest: a mirrored host's last whole pull
mkdir -p "$(cfg_own wharf/transcripts/hostb)" "$(cfg_own wharf/transcripts/oldhost)"
python3 -c 'import time; print(int(time.time()) - 30 * 3600)' > "$(cfg_own wharf/transcripts/oldhost.at)"
check "$(st week-digest)" "('observed', None)" "week-digest with no mirror list: not judged, whatever folders sit in the mirror"
printf 'hostb\n' > "$(cfg_own wharf/transcript-mirror)"
python3 -c 'import time; print(int(time.time()) - 3600)' > "$(cfg_own wharf/transcripts/hostb.at)"
check "$(st week-digest)" "('observed', None)" "week-digest with its mirror pulled an hour ago: observed, a host off the list (pulled 30 h ago) never judged"
check "$("$E" coverage --json --scope soft --no-record | j '[w for w in scope("soft")["manifest"]["why"] if "digest" in w]')" "[]" "  so a host dropped from the list never holds quiet (no digest reason)"
python3 -c 'import time; print(int(time.time()) - 25 * 3600)' > "$(cfg_own wharf/transcripts/hostb.at)"
check "$(st week-digest)" "('stale', 'transcript mirror: hostb pulled 25 h ago, fresh within 24 h')" "  pulled 25 hours ago: stale"
rm -f "$(cfg_own wharf/transcripts/hostb.at)"
check "$(st week-digest)" "('stale', 'transcript mirror: hostb never pulled whole, fresh within 24 h')" "  a mirrored host with no stamp: stale"
printf '99999999999999999999\n' > "$(cfg_own wharf/transcripts/hostb.at)"
check "$(st week-digest)" "('stale', 'transcript mirror: hostb never pulled whole, fresh within 24 h')" "  a stamp out of range reads as none, never a crash of the run"
# a host no line names pushes its copies here: judged by the same stamp while its folder holds one
at() { python3 -c 'import sys, time; print(int(time.time()) - int(sys.argv[1]) * 3600)' "$2" > "$(cfg_own "wharf/transcripts/$1.at")"; }
at hostb 1
PF="$(cfg_own wharf/transcripts/hostp)/.claude/projects/-Users-zed-projects-soft-app"; mkdir -p "$PF"
check "$(st week-digest)" "('observed', None)" "a pushed host whose folder holds no transcript (each pruned): not judged, though no stamp stands"
echo '{}' > "$T/elsewhere.jsonl"; ln -s "$T/elsewhere.jsonl" "$PF/l.jsonl"; mkdir "$PF/d.jsonl"
check "$(st week-digest)" "('observed', None)" "  nor one that holds a link and a folder by a transcript's name alone"
echo '{}' > "$PF/p.jsonl"
check "$(st week-digest)" "('stale', 'transcript mirror: hostp never pushed whole, fresh within 24 h')" "  with a copy held and no stamp: stale, said as pushed"
python3 -c 'import os, sys, time; t = time.time() - 9 * 86400; os.utime(sys.argv[1], (t, t))' "$PF/p.jsonl"
check "$(st week-digest)" "('observed', None)" "  its one copy nine days old, not yet pruned: aged out, not judged"
echo '{}' > "$PF/p.jsonl"
at hostp 1
check "$(st week-digest)" "('observed', None)" "  pushed an hour ago: observed"
at hostp 25
check "$(st week-digest)" "('stale', 'transcript mirror: hostp pushed 25 h ago, fresh within 24 h')" "  pushed 25 hours ago: stale"
at hostb 26
check "$(st week-digest)" "('stale', 'transcript mirror: hostb pulled 26 h ago; hostp pushed 25 h ago, fresh within 24 h')" "  beside a pulled host as old: each said its own way"
mv "$(cfg_own wharf/transcript-mirror)" "$T/mirror-key"
check "$(st week-digest)" "('stale', 'transcript mirror: hostp pushed 25 h ago, fresh within 24 h')" "  with no mirror list at all: the pushed host still judged"
ln -s "$T/no-such-mirror" "$(cfg_own wharf/transcript-mirror)"
check "$(st week-digest)" "('stale', 'transcript mirror: hostp pushed 25 h ago, fresh within 24 h')" "  a list that is a dangling link: read as none, the pushed host still judged"
mv "$(cfg_own wharf/transcript-mirror)" "$T/dangling-mirror"; mkdir "$(cfg_own wharf/transcript-mirror)"
check "$(st week-digest)" "('observed', None)" "  a list that does not read: none judged, as a pulled host cannot be told from a pushed one"
rmdir "$(cfg_own wharf/transcript-mirror)"
mv "$(cfg_own wharf/transcripts/hostp)" "$T/hostp-real"; ln -s "$T/hostp-real" "$(cfg_own wharf/transcripts/hostp)"
check "$(st week-digest)" "('observed', None)" "  a host's folder that is a link: not judged"
rm -f "$(cfg_own wharf/transcripts/hostp)"; mkdir -p "$(cfg_own wharf/transcripts/hostp)/projects"
mv "$T/hostp-real/.claude/projects" "$(cfg_own wharf/transcripts/hostp)/projects/transcripts"
check "$(st week-digest)" "('stale', 'transcript mirror: hostp pushed 25 h ago, fresh within 24 h')" "  a copy in its archive alone counts as held"
rm -rf "$(cfg_own wharf/transcripts/hostp)" "$(cfg_own wharf/transcripts/hostp.at)" "$T/hostp-real"
mv "$T/mirror-key" "$(cfg_own wharf/transcript-mirror)"
# wharf/transcript-senders: the Macs the owner types on, waited for whether or not a folder of theirs stands here
at hostb 1; printf 'maca\n' > "$(cfg_own wharf/transcript-senders)"
check "$(st week-digest)" "('source_missing', 'no whole copy here of the transcripts of maca')" "a named sender with no whole copy here: source_missing, named"
check "$("$E" coverage --json --scope soft --no-record | j 'scope("soft")["manifest"]["quiet_ok"], [w for w in scope("soft")["manifest"]["why"] if "digest" in w]')" \
  "(False, ['collector digest: week-digest source_missing'])" "  so no berth is quiet without it"
at maca 1; check "$(st week-digest)" "('observed', None)" "  pushed whole an hour ago: observed"
at maca 30; check "$(st week-digest)" "('stale', 'transcript mirror: maca pushed 30 h ago, fresh within 24 h')" "  30 hours ago: stale, no folder of its own needed"
rm -f "$(cfg_own wharf/transcripts/maca.at)"; mkdir -p "$(cfg_own wharf-runs)"; printf 'maca\n' > "$(cfg_own wharf-runs/host)"
check "$(st week-digest)" "('observed', None)" "  its own name is skipped: a sender reads its own transcripts"
rm -f "$(cfg_own wharf-runs/host)"; printf 'not a host\n' > "$(cfg_own wharf/transcript-senders)"
check "$(st week-digest | cut -c1-16)" "('inaccessible'," "  a line that names no host: no silent pass"
rm -f "$(cfg_own wharf/transcript-senders)"; ln -s "$T/no-such-senders" "$(cfg_own wharf/transcript-senders)"
check "$(st week-digest | cut -c1-16) $("$E" coverage --json --scope soft --no-record | j 'scope("soft")["manifest"]["quiet_ok"], "is a dangling link" in (cell("soft", "week-digest")["why"] or "")')" \
  "('inaccessible', (False, True)" "  a dangling symlink at transcript-senders: fails closed, never quiet"
rm -f "$(cfg_own wharf/transcript-senders)"
check "$(st week-digest)" "('observed', None)" "  no key: only the mirrored and pushed hosts are judged"
mv "$(cfg_own wharf/transcripts)" "$T/mirror-real"; ln -s "$T/mirror-real" "$(cfg_own wharf/transcripts)"
check "$(st week-digest)" "('observed', None)" "  a linked mirror folder (week-digest never reads through one): not judged"
rm -rf "$(cfg_own wharf)" "$T/mirror-real"

DQ=$(ls "$D"/../*/bin/dispatch-queue 2>/dev/null); UR=$(ls "$D"/../*/bin/usage-report 2>/dev/null)
if [ -n "$DQ" ] && [ -n "$UR" ]; then
echo "coverage — the hosts' records: each host's published copy, off a real queue home (evolve-any-node S8)"
unset USAGE_HOST   # each case is the host wharf-runs/host names
git init -q --bare "$T/queue.git"; mkdir -p "$(cfg_own lighthouse)" "$(cfg_own wharf-runs)"; printf 'deskhost\n' > "$(cfg_own lighthouse/ops-host)"; printf 'berthhost\n' > "$(cfg_own wharf-runs/host)"; printf '%s\n' "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
row() { printf '{"time": "%s", "repo": "%s"}\n' "$(now "$1")" "${2:-elsewhere}"; }
pub() { DISPATCH_HOST="$1" python3 "$DQ" records put --dir "$T/pub/$1" > /dev/null; }   # as `usage-report publish` hands it over
pull() { python3 "$UR" pull --refs > /dev/null; }
sources() { q --no-record | sed 's/.*\(\[[^]]*\]\))$/\1/'; }                              # the sources that wake, whatever else holds quiet
DH="$T/pub/deskhost"; YH="$T/pub/yardhost"; BH="$T/pub/berthhost"; mkdir -p "$DH/aurora/evolve" "$DH/calls" "$YH/aurora/evolve" "$YH/calls" "$BH"; today=$(date +%Y-%m-%d); YM=$(python3 -c 'import hashlib; print("x" + hashlib.sha256(b"host:yardhost").hexdigest()[:8])'); DM=$(python3 -c 'import hashlib; print("x" + hashlib.sha256(b"host:deskhost").hexdigest()[:8])')
check "$(st ops-log)" "('inaccessible', \"the hosts' records were never fetched here\")" "a queue home and no copy fetched: inaccessible, though this host's own log is fresh"
{ row -3; row -0.1; } > "$DH/ops.jsonl"; row -2 soft-app > "$DH/ops-verdicts.jsonl"; row -1 > "$DH/aurora/evolve/probes.jsonl"
whole='{"left_out": [], "held": false}'; echo "$whole" | tee "$DH/copy.json" "$YH/copy.json" > "$BH/copy.json"
row -0.2 > "$YH/fence.log"; row -5 > "$YH/aurora/evolve/probes.jsonl"
printf 'project,session,calls,last\nelsewhere,s1,1,%s\n' "$(now -0.1)" | tee "$DH/calls/$today.csv" > "$YH/calls/$today.csv"
pub deskhost; pub yardhost; pub berthhost; settle
grades() { "$E" coverage --json --scope soft --no-record | j '[cell("soft", x)["state"] for x in ("ops-log", "ops-verdicts", "probes", "fence-log")]'; }
check "$(grades)" "['observed', 'observed', 'observed', 'observed']" "a pass fetches them first: each class graded by the newest row of the hosts that write it"
check "$(sources)" "[]" "  and nothing wakes"
row -0.1 > "$DH/intake.jsonl"; pub deskhost; pull
check "$("$E" coverage --json --scope vault --no-record | j '(lambda c: (c["state"], c["why"]))(next(c for c in d["scopes"][0]["cells"] if c["source"] == "ops-intake"))')" "('inaccessible', \"the intake of a fenced repo never leaves the desk's host\")" "a confidential scope's intake off the desk's host: inaccessible, never the shared log's freshness"
printf '{"repos": {"soft-knowledge": {"since": "x", "reconciled": %s}, "soft-app": {"since": "x", "reconciled": %s}}}\n' "$(ep 1)" "$(ep 1)" > "$DH/intake-state.json"
printf '{"created": "%s", "seen": %s, "updated": %s, "repo": "elsewhere"}\n' "$(now -30)" "$(ep 0.1)" "$(ep 0.1)" > "$DH/intake.jsonl"; pub deskhost; pull
check "$("$E" coverage --json --scope house --no-record | j '(lambda c: (c["state"], c["why"]))(cell("house", "ops-intake"))')" "('observed', None)" "  an intake row whose created is 30 days old while seen/updated are fresh grades observed"
cp "$C/repos.json" "$T/repos.intake"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["soft-app"]["github"] = "o/soft-app"; json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
printf '{"repos": {}}\n' > "$DH/intake-state.json"; pub deskhost; pull
check "$(st ops-intake)" "('stale', 'intake: soft-app no intake in the last 14 days')" "  a repo the desk's copy has no row of: no intake in the days a copy holds, never said to be unread"
printf '{"repos": {"soft-knowledge": {"since": "x", "reconciled": %s}, "soft-app": {"since": "x", "reconciled": %s}}}\n' "$(ep 1)" "$(ep 1)" > "$DH/intake-state.json"; pub deskhost; pull
cp "$T/repos.intake" "$C/repos.json"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["open-vault-tool"] = {"github": "o/open-vault-tool"}; d["scopes"]["house"]["repos"].append("open-vault-tool"); json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
check "$("$E" coverage --json --scope house --no-record | j '(lambda c: (c["state"], c["why"]))(cell("house", "ops-intake"))')" "('inaccessible', \"the intake of a fenced repo never leaves the desk's host\")" "  an open scope member matching a confidential fence word grades ops-intake inaccessible off desk"
mv "$T/repos.intake" "$C/repos.json"
mv "$(cfg_own lighthouse/ops-host)" "$T/ops-host.bak"
check "$(st ops-intake)" "('observed', None)" "  with no desk host configured, Pool.intake reads another host's intake-state.json"
printf '{"left_out": ["intake-state.json"], "held": false}\n' > "$DH/copy.json"; pub deskhost; pull
check "$(st ops-intake)" "('inaccessible', \"$DM's copy goes without intake-state.json: it did not read there\")" "    and fails closed when any copy left intake-state.json out"
mv "$T/ops-host.bak" "$(cfg_own lighthouse/ops-host)"
check "$(st ops-intake)" "('inaccessible', \"deskhost's copy goes without intake-state.json: it did not read there\")" "  a stood-in intake state listed in left_out: inaccessible naming the desk host, never observed"
rm -f "$DH/intake-state.json"; pub deskhost; pull
check "$(st ops-intake)" "('inaccessible', \"deskhost's copy goes without intake-state.json: it did not read there\")" "  and one left out and absent: inaccessible, never source_missing"
echo "$whole" > "$DH/copy.json"
mv "$(cfg_own lighthouse/ops-host)" "$T/ops-host.bak"; pub deskhost; pull
check "$(st ops-intake)" "('source_missing', 'no intake-state.json beside the intake log')" "    with no desk host and no intake-state.json anywhere: source_missing"
mv "$T/ops-host.bak" "$(cfg_own lighthouse/ops-host)"
{ row -2 soft-app; row -0.5 soft-app; } > "$DH/ops-verdicts.jsonl"; pub deskhost; pull
check "$(sources)" "['ops-verdicts']" "a verdict stamped before that pass and published after it wakes the scope"
settle; row -0.3 > "$DH/ops-verdicts.jsonl"; pub deskhost; pull
check "$(sources)" "[]" "  one that left the window does not, nor does another scope's"
printf '{"left_out": [], "held": true}\n' > "$DH/copy.json"; pub deskhost; pull
check "$(sources)" "['ops-verdicts']" "a copy that holds rows back is unread for a wake"
printf '{"left_out": ["ops.jsonl"], "held": false}\n' > "$DH/copy.json"; pub deskhost; pull
check "$(st ops-log)" "('inaccessible', \"deskhost's copy goes without it: it did not read there\")" "  a class its host could not read is no silence"
rm "$DH/copy.json"; pub deskhost; pull
check "$(sources)" "['ops-verdicts']" "  a copy from before copy.json cannot say what it lacks: unread for a wake too"
echo "$whole" > "$DH/copy.json"; pub deskhost; rm "$YH/copy.json"; pub yardhost; pull
check "$(sources)" "[]" "  the copy of a host that writes no verdict is none of the verdicts' business"
printf '{"left_out": [], "held": true}\n' > "$YH/copy.json"; pub yardhost; pull
check "$(st fence-log)" "('inaccessible', \"$YM's copy holds rows back: a source did not read there\")" "a copy that holds rows of new sessions back is no whole fence log"
echo "$whole" > "$YH/copy.json"; pub yardhost
printf '{"left_out": [], "held": false, "torn": ["ops-verdicts.jsonl"]}\n' > "$DH/copy.json"; pub deskhost; pull
check "$(sources)" "['ops-verdicts']" "a torn line of the desk's verdicts wakes a scope on every host"
settle; check "$(sources)" "[]" "    once"
check "$("$E" coverage --json --scope group --no-record | j 'cell("group", "ops-verdicts")["state"]')" observed "a glob that also takes a confidential scope's repo is judged by its own members"
row 48 >> "$DH/ops-verdicts.jsonl"; { row -90; row 48; row -80; } > "$DH/ops.jsonl"; pub deskhost; pull
check "$(st ops-log)" "('stale', '80 days old, fresh within 2')" "a row stamped ahead of the clock keeps no dead log fresh"
{ row -90; printf '{"date": "%s"}\n' "$(python3 -c 'import datetime as d; print(d.date.today() + d.timedelta(days=1))')"; } > "$DH/ops.jsonl"; pub deskhost; pull
check "$(st ops-log)" "('observed', None)" "  but a date alone may be tomorrow's here: its writer's day has begun"
cat > "$T/held.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import find_core
sys.path.insert(0, find_core.hooks())
import evolve_pool as p
pool = p.Pool.__new__(p.Pool)
pool.now, pool.copies = 1, {"m": {"at": 1, "left_out": [], "unread": [], "held": True, "name": "h"}}
print(p.a_mark([1, {}, ["h"]]), p.a_mark([1, {}, [{}]]), [bool(pool.late("m", n, 2)) for n in ("branch-sessions.jsonl", "limit-changes.jsonl", "ops.jsonl")])
PY
check "$(python3 "$T/held.py" "$D/lib")" "True False [True, True, False]" "a mark with an odd row is none; a held copy is short of the dial and branch rows too, not of the ops log"
echo "$whole" > "$DH/copy.json"; row -0.3 > "$DH/ops-verdicts.jsonl"; : > "$DH/ops.jsonl"; pub deskhost; pull
check "$(st ops-log)" "('inaccessible', \"no dated row in deskhost's copy\")" "a copy with no row, its file new: inaccessible"
{ row -3; row -0.1; } > "$DH/ops.jsonl"; pub deskhost; pull
cat > "$T/age.py" <<'PY'
import datetime, json, sys   # age.py <stamp> <host or "fetch"> <hours>: that copy's push, or the fetch itself, so long ago
p, who, h = sys.argv[1], sys.argv[2], float(sys.argv[3]); d = json.load(open(p)); t = datetime.datetime.now().astimezone() - datetime.timedelta(hours=h)
if who == "fetch":
    d["at"] = t.isoformat()
else:
    import hashlib
    d["hosts"]["x" + hashlib.sha256(("host:" + who).encode()).hexdigest()[:8]]["at"] = int(t.timestamp())
json.dump(d, open(p, "w"))
PY
cat > "$T/thishost.py" <<'PY'
import importlib.machinery, importlib.util, sys   # the kernel's name for this host, which names its data folder
sys.dont_write_bytecode = True
ld = importlib.machinery.SourceFileLoader("ur", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("ur", ld)); ld.exec_module(m)
print(m.this_host())
PY
python3 "$T/age.py" "$L/refs/.fetched" deskhost 80
check "$(st ops-log) $(st probes)" "('stale', \"deskhost's copy is 3 days old, fresh within 2\") ('stale', \"deskhost's copy is 3 days old, fresh within 2\")" "one host late: stale, and it is named"
pull; python3 "$T/age.py" "$L/refs/.fetched" fetch 30
check "$(st fence-log)" "('inaccessible', \"the hosts' records were last fetched 30 h ago, fresh within 24\")" "no whole fetch in a day: inaccessible"
settle
check "$(python3 -c 'import json, sys; print(sum(k.startswith("off-yard-calls:") for k in json.load(open(sys.argv[1]))["source_hashes"]))' "$EVOLVE_STATE/manifests/soft.complete.json")" 3 \
  "a berth that holds every member still records each host's calls"
cp "$C/repos.json" "$T/repos.before"; mv "$P/soft-app" "$T/soft-app.away"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["soft-app"] = {"hosts": ["yardhost"]}; json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
check "$(sources)" "[]" "  so one that does not is judged by it: no call since, no wake"
printf 'soft-app,s2,1,%s\n' "$(now -0.05)" >> "$YH/calls/$today.csv"; pub yardhost; pull
check "$(sources)" "['off-yard-calls']" "  a call of the member it lacks, published by the host that made it, wakes it"
settle; check "$(sources)" "[]" "    once"
printf 'soft-app,s3,1,%s\n' "$(now -0.06)" >> "$YH/calls/$today.csv"; pub yardhost; pull
check "$(sources)" "['off-yard-calls']" "  one that reaches the day file late, its time older than a call already read, wakes it too"
settle
printf '{"left_out": [], "held": true}\n' > "$DH/copy.json"; pub deskhost; pull
check "$(sources)" "['ops-verdicts']" "  a held copy of a host that clones no such member is none of the calls' business"
echo "$whole" > "$DH/copy.json"; pub deskhost; pull
mv "$L/refs/$YM" "$T/ym.away"
check "$("$E" coverage --json --scope soft --no-record | j '[w for w in scope("soft")["manifest"]["why"] if "unseen" in w]')" "['off-yard calls unseen: no day file here from yardhost']" "  a stamped copy whose folder is gone is no host that made no call"
mv "$T/ym.away" "$L/refs/$YM"
unseen_now() { "$E" coverage --json --scope soft --no-record | j '[w for w in scope("soft")["manifest"]["why"] if "unseen" in w]'; }
cat > "$T/swapped.py" <<'PY'
import datetime as dt, importlib.machinery, importlib.util, sys   # swapped.py <aurora lib> <usage-report> <marks...>: each swapped as it is read
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import find_core
sys.path.insert(0, find_core.hooks())
import evolve_pool as p
ld = importlib.machinery.SourceFileLoader("ur", sys.argv[2]); ur = importlib.util.module_from_spec(importlib.util.spec_from_loader("ur", ld)); ld.exec_module(ur)
read = p.day_files
def swapping(folder):
    got = read(folder)
    for mark in sys.argv[3:]:
        (folder.parent.parent / mark / ".tip").write_text("0" * 40 + "\n")
    return got
p.day_files = swapping
when = lambda row: dt.datetime.fromisoformat(row["time"]) if row.get("time") else None
pool = p.Pool(frozenset(), ur, when, lambda path: False)
print(sys.argv[3] in pool.calls, pool.calls[pool.me], pool.unseen({"soft-app": {"yardhost"}}))
PY
BM=$(python3 -c 'import hashlib; print("x" + hashlib.sha256(b"host:berthhost").hexdigest()[:8])')
check "$(python3 "$T/swapped.py" "$D/lib" "$UR" "$YM" "$BM")" "False None no day file here from yardhost; this host's own copy is not here" \
  "  nor is one another fetch swaps while it is read, this host's own among them"
pull; check "$(unseen_now)" "[]" "    the next fetch brings them back"
cat > "$T/bounds.py" <<'PY'
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import find_core
sys.path.insert(0, find_core.hooks())
import evolve_pool as p
ld = importlib.machinery.SourceFileLoader("ur", sys.argv[2]); ur = importlib.util.module_from_spec(importlib.util.spec_from_loader("ur", ld)); ld.exec_module(ur)
print(p.FETCH_BOUND - 10 >= ur.REFS_LOCK_WAIT + ur.REFS_FETCH_WAIT + 10)
PY
check "$(python3 "$T/bounds.py" "$D/lib" "$UR")" True "a pass waits longer for the records than usage-report's own bounds"
cat > "$T/stalled.py" <<'PY'
import importlib.machinery, importlib.util, sys, types   # stalled.py <evolve>: two pools of other names over a share that hangs
sys.dont_write_bytecode = True
ld = importlib.machinery.SourceFileLoader("ev", sys.argv[1]); ev = importlib.util.module_from_spec(importlib.util.spec_from_loader("ev", ld)); ld.exec_module(ev)
asked = []
def hung(*_a, **_k):
    asked.append(1)
    raise TimeoutError("no answer")
ev.wakes.bounded = hung
doc = lambda *names: {"lenses": [{"sources": [{"at": "{pool}/" + n} for n in names]}]}
scope = types.SimpleNamespace(reg=None, profile={})
got = [ev.the_pool(scope, doc(*n)) for n in (("ops.jsonl",), ("ops.jsonl", "gate.jsonl"))]
print(len(asked), got[0].why == got[1].why and "no answer" in got[1].why, got[1].calls)
PY
check "$(python3 "$T/stalled.py" "$E")" "1 True {}" "a data share that hung once in a run is not waited for again, whatever records the next scope reads"
cat > "$T/shrunk.py" <<'PY'
import sys   # a day the copy still holds weighs what it holds now; one gone from it keeps its weight
sys.path.insert(0, sys.argv[1])
import find_core
sys.path.insert(0, find_core.hooks())
import evolve_pool as p
def look(old, days, **by):
    woke, marks = p.judge({"m": {"by": {"P": [5, by]} if by else {}, "odd": {}, "days": days}}, old, lambda o: True, lambda o: True)
    return woke, marks, marks["m"][1].get(p.owner_hash("P"))
_, m, a = look({}, ["d1", "d2"], d1=50, d2=3)
w1, m, b = look(m, ["d2"], d2=3)
w2, m, c = look(m, ["d1", "d2"], d1=20, d2=3)
w3, m, d = look(m, ["d1", "d2"], d1=45, d2=3)
w4, m, e = look(m, ["d1", "d2"], d2=3)
print(a == b, w1, c["d1"], w2, w3, d["d1"], w4, e)
def rows(old, *calls):
    got = p.Tally(1000)
    for sid, n in calls:
        got.add(["P"], 5, sid.encode(), n, "d1")
    woke, marks = p.judge({"m": dict(got.out(), days=["d1"])}, old, lambda o: True, lambda o: True)
    return woke, marks
_, m = rows({}, ("s1", 50), ("s2", 1))
import tempfile
from pathlib import Path
def day(*rows):
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "2026-12-30.csv"
        f.write_text("project,session,calls,last\n" + "".join("P,s1,%d,%d\n" % r for r in rows))
        return p.calls([f], lambda r: float(r["time"]), 1000)
wake = lambda new, old: p.judge({"m": new}, old, lambda o: True, lambda o: True)
_, k = wake(day((50, 9)), {})
print(wake(day((30, 7), (20, 9)), k)[0], wake(day((30, 7), (21, 9)), k)[0])
print(rows(m, ("s2", 1), ("s1", 50))[0], rows(m, ("s3", 30))[0], rows(m, ("s1", 50), ("s3", 1))[0], rows(m)[0], rows(rows(m)[1], ("s3", 1))[0])
PY
check "$(python3 "$T/shrunk.py" "$D/lib" | head -1)" "True False [20, None] True True [45, None] False {'d2': [3, None]}" "a day whose rows a later copy lost weighs what is left, so later calls of that day wake"
check "$(python3 "$T/shrunk.py" "$D/lib" | sed -n 2p)" "False True" "  a session's calls split into more rows are the same calls, and one more is not"
check "$(python3 "$T/shrunk.py" "$D/lib" | tail -1)" "False True True False True" "  the same rows in another order do not; others in a lost one's place do, of less weight or the same, and so does the first after none was left"
aged() { "$E" coverage --json --scope soft --no-record --since "$(python3 -c 'import datetime, sys; print((datetime.datetime.now().astimezone() - datetime.timedelta(days=float(sys.argv[1]))).isoformat())' "$1")" | j '[w for w in scope("soft")["manifest"]["why"] if "copy of the records" in w]'; }
check "$(aged 10.5) $(aged 11.5)" "[] [\"the last complete pass is older than the first day a host's copy of the records holds\"]" "a baseline older than a copy reaches back is never quiet, and says why"
printf '{"left_out": [], "held": false, "window": 7}\n' > "$YH/copy.json"; pub yardhost; pull
check "$(aged 3.5) $(aged 4.5)" "[] [\"the last complete pass is older than the first day a host's copy of the records holds\"]" "  a copy that says it holds 7 days reaches back less"
echo "$whole" > "$YH/copy.json"; pub yardhost
settle
python3 "$T/age.py" "$L/refs/.fetched" yardhost 80
check "$("$E" coverage --json --scope soft --no-record | j '[w for w in scope("soft")["manifest"]["why"] if "unseen" in w]')" "[\"off-yard calls unseen: yardhost's copy is 3 days old, fresh within 2\"]" "  and where that host is late they are unseen, by its name"
pull; python3 "$T/age.py" "$L/refs/.fetched" yardhost -240
check "$(unseen_now) $(st fence-log)" "[\"off-yard calls unseen: yardhost's copy is stamped 10 days ahead of this clock\"] ('inaccessible', \"$YM's copy is stamped 10 days ahead of this clock\")" "  and one stamped days ahead of this clock has no age to trust"
pull; cp "$YH/calls/$today.csv" "$T/yard.csv"; one() { printf 'project,session,calls,last\nsoft-app,%s,%s,%s\n' "$1" "$2" "$(now -0.05)" > "$YH/calls/$today.csv"; pub yardhost; }
one s1 50; settle; rm "$YH/calls/$today.csv"; pub yardhost; settle; one s2 30; pull
check "$(sources)" "['off-yard-calls']" "  a day file gone from a whole copy is a day of no call, so later ones of that day wake"
cp "$T/yard.csv" "$YH/calls/$today.csv"; pub yardhost; settle
d2=$(python3 -c 'import datetime as d; print((d.datetime.now(d.timezone.utc) - d.timedelta(days=2)).date())'); d0=$(date -u +%Y-%m-%d)
night() { printf 'project,session,calls,last\n'; printf 'soft-app,s8,%s,%s\n' "$@"; }
night 50 "${d2}T23:50:00+00:00" > "$YH/calls/$d2.csv"; pub yardhost; settle
night 60 "${d0}T00:00:01+00:00" > "$YH/calls/$d2.csv"; pub yardhost; settle
night 60 "${d0}T00:00:01+00:00" 30 "${d2}T23:00:00+00:00" > "$YH/calls/$d2.csv"; pub yardhost; pull
check "$(sources)" "['off-yard-calls']" "a late session of a day whose other one went on past midnight still wakes: a call's day is its file's"
printf 'myhost\n' > "$(cfg_own wharf-runs/host)"; RAW="$L/$(python3 "$T/thishost.py" "$UR")/calls"; MH="$T/pub/myhost"; mkdir -p "$RAW" "$MH/calls"; echo "$whole" > "$MH/copy.json"
mine() { printf 'project,session,calls,last\n'; printf "%s,s1,%s,$(now -0.1)\n" "$@"; }
mine soft-app 10 soft-app/web 5 > "$RAW/$today.csv"; mine soft-app 15 > "$MH/calls/$today.csv"; pub myhost; settle
printf 'berthhost\n' > "$(cfg_own wharf-runs/host)"; mv "$RAW" "$T/raw.away"; pull
check "$(sources)" "[]" "a pass's marks of its own host are what another host reads there: work in a subfolder wakes it no second time"
printf 'myhost\n' > "$(cfg_own wharf-runs/host)"; mv "$T/raw.away" "$RAW"; mine soft-app 30 soft-app/web 5 > "$RAW/$today.csv"; settle
printf 'berthhost\n' > "$(cfg_own wharf-runs/host)"; mv "$RAW" "$T/raw.away"; mine soft-app 25 > "$MH/calls/$today.csv"; pub myhost; pull
check "$(sources)" "['off-yard-calls']" "  and calls its fence held back hide no later one"
unseen() { "$E" coverage --json --scope soft --no-record | j '[w for w in scope("soft")["manifest"]["why"] if "unseen" in w]'; }
MM=$(python3 -c 'import hashlib; print("x" + hashlib.sha256(b"host:myhost").hexdigest()[:8])')
settle; printf 'myhost\n' > "$(cfg_own wharf-runs/host)"; mv "$T/raw.away" "$RAW"; mine soft-app 40 > "$RAW/$today.csv"; pull
base_mm=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["source_hashes"].get(sys.argv[2]))' "$EVOLVE_STATE/manifests/soft.complete.json" "off-yard-calls:$MM")
python3 "$T/age.py" "$L/refs/.fetched" myhost 80
check "$(unseen)" "[\"off-yard calls unseen: this host's own copy is 3 days old, fresh within 2\"]" "  this host's own copy, late with a newer raw day file: its calls are unseen, though it clones no such member"
after_mm=$("$E" coverage --json --scope soft | j 'scope("soft")["manifest"]["quiet_ok"]')
check "$after_mm $(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["source_hashes"].get(sys.argv[2]))' "$EVOLVE_STATE/manifests/soft.json" "off-yard-calls:$MM")" "False $base_mm" "    and its mark stays untouched"
printf '{"left_out": [], "held": true}\n' > "$MH/copy.json"; pub myhost; pull
check "$(unseen)" "[\"off-yard calls unseen: this host's own copy goes short of its calls\"]" "  and one that holds rows back"
printf '{"left_out": ["calls"], "held": false}\n' > "$MH/copy.json"; pub myhost; pull
check "$(unseen)" "[\"off-yard calls unseen: this host's own copy goes short of its calls\"]" "  or goes without calls"
echo "$whole" > "$MH/copy.json"; pub myhost; pull; printf '0000000000000000000000000000000000000000\n' > "$L/refs/$MM/.tip"
check "$(unseen)" "[\"off-yard calls unseen: this host's own copy is not here\"]" "  or was swapped since the stamp"
printf 'unpubhost\n' > "$(cfg_own wharf-runs/host)"; mine soft-app 30 > "$RAW/$today.csv"
mkdir -p "$L/hostz/calls"; mine soft-app 30 > "$L/hostz/calls/$today.csv"
UM=$(python3 -c 'import hashlib; print("x" + hashlib.sha256(b"host:unpubhost").hexdigest()[:8])')
ZM=$(python3 -c 'import hashlib; print("x" + hashlib.sha256(b"host:hostz").hexdigest()[:8])')
check "$(unseen)" "[\"off-yard calls unseen: this host's own copy is not here\"]" "  an unpublished host: its own copy is unseen, never raw day files"
check "$(USAGE_HOST=berthhost; export USAGE_HOST; unseen)" "[]" "  unless USAGE_HOST names the one its copy goes out under"
cp "$T/repos.before" "$C/repos.json"; mv "$T/soft-app.away" "$P/soft-app"
settle
check "$(python3 -c 'import json, sys; h = json.load(open(sys.argv[1]))["source_hashes"]; print(sys.argv[2] in h, sys.argv[3] in h)' "$EVOLVE_STATE/manifests/soft.complete.json" "off-yard-calls:$UM" "off-yard-calls:$ZM")" \
  "False False" "  under refs, raw local and ssh day files of unpublished hosts write no baseline marks"
mv "$P/soft-app" "$T/soft-app.away"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["soft-app"] = {"hosts": ["yardhost", "hostz"]}; json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
printf 'berthhost\n' > "$(cfg_own wharf-runs/host)"; rm -rf "${RAW%/calls}"
check "$("$E" coverage --json --scope soft --no-record | j '[w for w in scope("soft")["manifest"]["why"] if "unseen" in w]')" "[\"off-yard calls unseen: no copy of hostz's records here\"]" "a clone host that published nothing is unseen, whatever old ssh folder of it stands here"
UH="$T/pub/unpubhost"; ZH="$T/pub/hostz"; mkdir -p "$UH/calls" "$ZH/calls"; echo "$whole" | tee "$UH/copy.json" > "$ZH/copy.json"
mine soft-app 25 | tee "$UH/calls/$today.csv" > "$ZH/calls/$today.csv"; pub unpubhost; pub hostz; pull
check "$(sources)" "['off-yard-calls']" "  once unpublished hosts publish fenced copies (fewer calls than raw), an off-yard berth still wakes"
rm -rf "$L/hostz"
cp "$T/repos.before" "$C/repos.json"; mv "$T/soft-app.away" "$P/soft-app"
printf '%s\n' "$T/no-such.git" > "$(cfg_own wharf-runs/queue-repo)"
"$E" coverage --json --scope soft --open > "$T/down.json"
check "$(j '(lambda m: (m["quiet_ok"], sum("records not fetched" in w for w in m["why"])))(scope("soft")["manifest"])' < "$T/down.json")" "(False, 1)" "a pass whose fetch fails is never quiet, and says so"
cat > "$T/unopened.py" <<'PY'
import importlib.machinery, importlib.util, sys; from pathlib import Path   # unopened.py <evolve> <day>: what `record` with no opening manifest fetches first
sys.dont_write_bytecode = True
ld = importlib.machinery.SourceFileLoader("ev", sys.argv[1]); ev = importlib.util.module_from_spec(importlib.util.spec_from_loader("ev", ld)); ld.exec_module(ev)
class Stop(BaseException):
    pass
def read(sc, *_a):
    print("usage-report" in str(sc.unfetched) or "records" in str(sc.unfetched))
    raise Stop
ev.read_baseline, label = read, ev.label_file
ev.label_file = lambda sc, kind, *a: Path("/nonexistent/opening") if kind.startswith(".opening") else label(sc, kind, *a)
sys.argv = ["evolve", "record", "soft", "--day", sys.argv[2], "--quiet"]
try:
    ev.main()
except Stop:
    pass
PY
check "$(python3 "$T/unopened.py" "$E" "$today" 2>&1 | tail -1)" True "  and record with no opening manifest fetches them too"
printf '%s\n' "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
# Unicode line separator (\u2028) inside a fresh JSONL row: _newest splits on LF alone, never str.splitlines
python3 -c 'import json, sys; open(sys.argv[1], "w", encoding="utf-8").write(json.dumps({"time": sys.argv[2], "branch": "claude/h/a\u2028b"}, ensure_ascii=False) + "\n")' "$YH/review-gate.jsonl" "$(now -0.1)"
pub yardhost; pull
check "$(st review-gate)" "('observed', None)" "a fresh JSONL row holding U+2028 still grades observed"
# Tally.add two-pass future-stamped row: wakes once on pass 1 (t > now), never a second time on pass 2 (now >= t)
cat > "$T/future_tally.py" <<'PY'
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import find_core
sys.path.insert(0, find_core.hooks())
import evolve_pool as p
t0 = 1798650000
when = lambda r: r.get("ts") if isinstance(r, dict) and isinstance(r.get("ts"), (int, float)) else (
    t0 + 10 if isinstance(r, dict) and r.get("time") == "future" else None)
with tempfile.TemporaryDirectory() as td:
    vf = Path(td) / "ops-verdicts.jsonl"
    vf.write_text(json.dumps({"repo": "soft-app", "ts": t0 + 10}) + "\n", encoding="utf-8")
    w1, m1 = p.judge({"m": p.verdicts(vf, when, t0)}, {"m": [t0 - 60, {}, []]}, {"soft-app"}.__contains__, {"soft-app"}.__contains__)
    w2, _ = p.judge({"m": p.verdicts(vf, when, t0 + 20)}, m1, {"soft-app"}.__contains__, {"soft-app"}.__contains__)
    cf = Path(td) / "2026-12-30.csv"
    cf.write_text("project,session,calls,last\nsoft-app,s1,5,future\n", encoding="utf-8")
    c1, cm1 = p.judge({"m": p.calls([cf], when, t0)}, {"m": [t0 - 60, {}, []]}, {"soft-app"}.__contains__, {"soft-app"}.__contains__)
    c2, _ = p.judge({"m": p.calls([cf], when, t0 + 20)}, cm1, {"soft-app"}.__contains__, {"soft-app"}.__contains__)
    print(w1, w2, c1, c2)
PY
check "$(python3 "$T/future_tally.py" "$D/lib")" "True False True False" "a future-stamped row wakes once in both verdicts and calls, never a second time once the clock passes it"
# the desk's own host counts its verdicts off its published copy, as every other host does (D1)
vt=$(now -0.01); vrow() { for _ in $(seq "$1"); do printf '{"time": "%s", "repo": "%s"}\n' "$vt" "${2:-soft-app}"; done; }
as() { printf '%s\n' "$1" > "$(cfg_own wharf-runs/host)"; }; woke() { sources | grep -c ops-verdicts; }
vmark() { python3 -c 'import json, sys; print([sum(v[0] if isinstance(v, list) else v for v in d.values()) for d in json.load(open(sys.argv[1]))["source_hashes"]["ops-verdicts:" + sys.argv[2]][1].values()])' "$EVOLVE_STATE/manifests/$1.json" "$DM"; }
echo "$whole" > "$DH/copy.json"; cp "$L/ops-verdicts.jsonl" "$T/verdicts.live"; as deskhost
vrow 2 > "$L/ops-verdicts.jsonl"; vrow 1 > "$DH/ops-verdicts.jsonl"; pub deskhost; settle
check "$(vmark soft.complete) $(woke)" "[1] 0" "the desk's host marks its verdicts off its own copy, never its live log, where a row the fence holds back stands too"
as berthhost; vrow 2 > "$DH/ops-verdicts.jsonl"; pub deskhost; pull
check "$(woke)" 1 "  so a second verdict of that day wakes another host"
settle; as deskhost; vrow 5 > "$L/ops-verdicts.jsonl"; pull
check "$(woke)" 0 "  a verdict its copy does not hold yet wakes no pass of the desk's own"
vrow 3 > "$DH/ops-verdicts.jsonl"; pub deskhost; pull
check "$(woke)" 1 "    and wakes it once it is published"
settle; vrow 1 > "$DH/ops-verdicts.jsonl"; pub deskhost; settle
check "$(vmark soft.complete) $(woke)" "[1] 0" "  a day whose rows a later copy lost weighs what is left"
vrow 2 > "$DH/ops-verdicts.jsonl"; pub deskhost; as berthhost; pull
check "$(woke)" 1 "    so a later verdict of that day wakes, on any host"
as deskhost; settle; python3 "$T/age.py" "$L/refs/.fetched" deskhost 80
"$E" coverage --scope soft > /dev/null
check "$(woke) $(vmark soft)" "1 [2]" "  its own copy late: unread for a wake, its mark left as it was"
check "$("$E" coverage --json --scope soft --no-record | j '[w for w in scope("soft")["manifest"]["why"] if "verdicts" in w]')" "[\"the desk's verdicts unread: this host's own copy is 3 days old, fresh within 2\"]" "    and the reason is said, never new records"
printf '{"left_out": ["ops-verdicts.jsonl"], "held": false}\n' > "$DH/copy.json"; pub deskhost; pull
check "$(woke)" 1 "  or without the class"
echo "$whole" > "$DH/copy.json"; pub deskhost; pull; printf '0000000000000000000000000000000000000000\n' > "$L/refs/$DM/.tip"
check "$(woke)" 1 "  or not here"
rm "$DH/ops-verdicts.jsonl"; pub deskhost; pull
check "$(woke)" 0 "  a whole copy with no verdict at all is none, as another host reads it"
settle; vrow 1 > "$DH/ops-verdicts.jsonl"; pub deskhost; pull
check "$(woke)" 1 "    so the next one wakes, though that day held as many before"
settle; sed -i.bak 's/"repo"/"n": 2, "repo"/' "$DH/ops-verdicts.jsonl" && rm -f "$DH/ops-verdicts.jsonl.bak"; pub deskhost; pull
check "$(woke)" 1 "  one verdict in the place of another the same day wakes"
vrow 2 > "$DH/ops-verdicts.jsonl"; pub deskhost; cp "$C/repos.json" "$T/repos.hidden"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["open-vault-tool"] = {"github": "o/open-vault-tool"}; d["scopes"]["soft"]["repos"].append("open-vault-tool"); json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
settle; check "$(woke)" 0 "a scope with a fenced repo, whose verdicts no copy holds, is judged on the desk's host by its own log"
vrow 1 open-vault-tool >> "$L/ops-verdicts.jsonl"
check "$(woke)" 1 "  so a verdict on that repo still wakes it there"
settle; kept=$(vmark soft.complete); as berthhost; settle; as deskhost
check "$(vmark soft.complete) $(woke)" "$kept 0" "  and a pass on another host, which cannot see it, leaves the desk's mark of it"
mkrepo ../by-path; mkrepo orphan/nested   # the second inside a repo registered by its key: published rows name its owner
for at in "$T/by-path" "$P/orphan/nested"; do
  as deskhost; cp "$T/repos.hidden" "$C/repos.json"
  python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"][sys.argv[2]] = {}; d["scopes"]["soft"]["repos"].append(sys.argv[2]); json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json" "$at"
  settle; vrow 1 "$at" >> "$L/ops-verdicts.jsonl"
  check "$(woke)" 1 "a repo registered by its path (${at##*/}), which no published row names: its verdicts too are the desk's own log's"
  as berthhost; check "$(st ops-verdicts)" "('inaccessible', \"the verdicts on a repo registered by its path never leave the desk's host\")" "  and elsewhere cannot be told"
  mv "$at" "$T/off-yard.${at##*/}"   # cloned on another host alone: its calls are as unnamed
  python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"]["soft"]["berths"] = ["yardhost"]; json.dump(d, open(sys.argv[1], "w"))' "$C/repos.json"
  check "$(unseen | grep -c "no copy holds the calls of a repo registered by its path")" 1 "    nor its calls, where it is not cloned"
done
as deskhost; cp "$T/repos.hidden" "$C/repos.json"; printf '{"left_out": ["ops-verdicts.jsonl"], "held": false}\n' > "$DH/copy.json"; pub deskhost; pull
own_said() { "$E" coverage --json --scope "$1" --no-record | j '[w for w in scope("'"$1"'")["manifest"]["why"] if "own copy" in w]'; }
check "$(own_said soft)" "[\"the desk's verdicts unread: this host's own copy goes short of its verdicts\"]" "a short copy on the desk's host is said for a scope that reads the verdicts"
cp "$C/aurora/scopes/soft.json" "$T/soft.profile" 2>/dev/null
printf '{"exclude": {"ops-verdicts": {"reason": "n", "review": "2099-01-01"}}}\n' > "$(cfg_own aurora/scopes/soft.json)"
check "$(own_said soft)" "[]" "  and is no matter of one that excludes them"
if [ -f "$T/soft.profile" ]; then mv "$T/soft.profile" "$(cfg_own aurora/scopes/soft.json)"; else rm -f "$(cfg_own aurora/scopes/soft.json)"; fi
echo "$whole" > "$DH/copy.json"; pub deskhost; pull
mv "$T/repos.hidden" "$C/repos.json"; mv "$T/verdicts.live" "$L/ops-verdicts.jsonl"; as berthhost
# Pool.home fails closed when a role is closed or its fallback config key is malformed/unreadable/dangling
printf 'deskhost\n' > "$(cfg_own lighthouse/ops-host)"; pub deskhost; settle
base_dm=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["source_hashes"].get(sys.argv[2]))' "$EVOLVE_STATE/manifests/soft.complete.json" "ops-verdicts:$DM")
printf 'deskhost\nextra\n' > "$(cfg_own lighthouse/ops-host)"
check "$("$E" coverage --json --scope soft | j '(cell("soft", "ops-log")["state"], cell("soft", "ops-verdicts")["state"], cell("soft", "ops-intake")["state"], "2 lines" in (cell("soft", "ops-log")["why"] or ""), scope("soft")["manifest"]["quiet_ok"], "ops-verdicts" in scope("soft")["manifest"]["changed_sources"])')" \
  "('inaccessible', 'inaccessible', 'inaccessible', True, False, True)" "a multi-line ops-host fails closed on ops-log, ops-verdicts and ops-intake, never pooling all hosts"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["source_hashes"].get(sys.argv[2]))' "$EVOLVE_STATE/manifests/soft.json" "ops-verdicts:$DM")" "$base_dm" "  and leaves existing verdict marks untouched"
rm -f "$(cfg_own lighthouse/ops-host)"; ln -s "$T/no-such-ops-host" "$(cfg_own lighthouse/ops-host)"
check "$("$E" coverage --json --scope soft --no-record | j '(cell("soft", "ops-log")["state"], cell("soft", "ops-verdicts")["state"], cell("soft", "ops-intake")["state"], "dangling link" in (cell("soft", "ops-log")["why"] or ""), scope("soft")["manifest"]["quiet_ok"])')" \
  "('inaccessible', 'inaccessible', 'inaccessible', True, False)" "a dangling symlink at ops-host fails closed on desk sources"
rm -f "$(cfg_own lighthouse/ops-host)"; printf 'deskhost\n' > "$(cfg_own lighthouse/ops-host)"
if [ "$(id -u)" != 0 ]; then
  chmod 000 "$(cfg_own lighthouse/ops-host)"
  check "$("$E" coverage --json --scope soft --no-record | j '(cell("soft", "ops-log")["state"], cell("soft", "ops-verdicts")["state"], cell("soft", "ops-intake")["state"], "cannot be read" in (cell("soft", "ops-log")["why"] or ""), scope("soft")["manifest"]["quiet_ok"])')" \
    "('inaccessible', 'inaccessible', 'inaccessible', True, False)" "an unreadable ops-host fails closed on desk sources"
  chmod 644 "$(cfg_own lighthouse/ops-host)"
fi
# closed role: tracked repos.json whose origin/main moved roles.desk before this checkout fast-forwarded
mkdir -p "$T/role-origin.git" "$T/role-cfg"; git init -q --bare "$T/role-origin.git"
git -C "$T/role-cfg" init -q -b main; git -C "$T/role-cfg" remote add origin "$T/role-origin.git"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["roles"] = {"desk": ["deskhost"]}; json.dump(d, open(sys.argv[2], "w"))' "$C/repos.json" "$T/role-cfg/repos.json"
git -C "$T/role-cfg" add repos.json && git -C "$T/role-cfg" commit -qm "deskhost" && git -C "$T/role-cfg" push -q origin main
git -C "$T/role-cfg" clone -q "$T/role-origin.git" "$T/role-other"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["roles"] = {"desk": ["newdesk"]}; json.dump(d, open(sys.argv[1], "w"))' "$T/role-other/repos.json"
git -C "$T/role-other" commit -qam "move desk" && git -C "$T/role-other" push -q origin main
git -C "$T/role-cfg" fetch -q origin
mv "$C/repos.json" "$T/repos.untracked"; ln -s "$T/role-cfg/repos.json" "$(cfg_own repos.json)"
check "$("$E" coverage --json --scope soft --no-record | j '(cell("soft", "ops-log")["state"], cell("soft", "ops-verdicts")["state"], cell("soft", "ops-intake")["state"], "closed" in (cell("soft", "ops-log")["why"] or ""), scope("soft")["manifest"]["quiet_ok"], "ops-verdicts" in scope("soft")["manifest"]["changed_sources"])')" \
  "('inaccessible', 'inaccessible', 'inaccessible', True, False, True)" "a closed desk role (origin/main moved it) fails closed on ops sources instead of pooling old hosts"
rm -f "$(cfg_own repos.json)"; mv "$T/repos.untracked" "$C/repos.json"; rm -rf "$T/role-origin.git" "$T/role-cfg" "$T/role-other"
rm -rf "$(cfg_own wharf-runs)" "$(cfg_own lighthouse)" "$L/refs" "$T/pub"; settle
else echo "  SKIP the hosts' records (dispatch-queue or usage-report is not in this tree)"; fi

echo "coverage — refusals"
cp "$C/repos.json" "$T/repos.good"; head -c 30 "$T/repos.good" > "$C/repos.json"
out=$("$E" coverage 2>&1); rc=$?
check "$rc $(echo "$out" | grep -c 'cannot be read') $(echo "$out" | grep -c '^scope ')" "2 1 0" "a torn registry: exit 2, nothing judged, no scope named"
cp "$T/repos.good" "$C/repos.json"
"$E" coverage --scope nosuch > /dev/null 2>&1; check "$?" 2 "an unknown scope: exit 2"
EVOLVE_LENSES="$T/no-lenses.json" "$E" coverage > /dev/null 2>&1; check "$?" 2 "no lenses.json: exit 2"
printf '{"lenses": [{"id": "a", "sources": [{"id": "x", "kind": "verb", "name": "x"}]}], "collectors": [{"id": "c", "sources": ["y"]}]}\n' > "$T/bad-lenses.json"
check "$(EVOLVE_LENSES="$T/bad-lenses.json" "$E" coverage 2>&1; echo " rc=$?")" "evolve coverage: lenses.json cannot be read (collector 'c' names no declared source ['y'])
 rc=2" "  a collector naming no declared source: exit 2, named"
printf '{"lenses": [{"id": "a", "sources": [{"id": "x", "kind": "path"}, {"kind": "verb"}]}]}\n' > "$T/bad-lenses.json"
check "$(EVOLVE_LENSES="$T/bad-lenses.json" "$E" coverage 2>&1; echo " rc=$?")" "evolve coverage: lenses.json cannot be read (lens a: source x: its \`at\` starts with none of {pool}, {log}, {config}, {anchor}, {repo})
 rc=2" "  a path source with no root (it would be judged against the cwd): exit 2"
printf '{"lenses": [{"id": "a", "sources": [{"kind": "verb", "name": "x"}]}]}\n' > "$T/bad-lenses.json"
check "$(EVOLVE_LENSES="$T/bad-lenses.json" "$E" coverage 2>&1; echo " rc=$?")" "evolve coverage: lenses.json cannot be read (lens a: a source with no id)
 rc=2" "  a source with no id: exit 2, named, never a crash"

echo "conformance — rules against the transcripts' tool calls"
cat > "$C/aurora/conformance.json" <<'J'  # cq: sed-i fixture data: the rule set's own breach example
{"rules": [
  {"id": "no-bare-stash", "ref": "rules/git.md", "when": "git stash", "breach": "git stash( pop)?\\s*$"},
  {"id": "no-amend", "when": "git commit", "breach": "--amend"},
  {"id": "sed-portable", "when": "sed -i", "breach": "sed -i ''"},
  {"id": "never-touched", "when": "rm -rf /nowhere"},
  {"id": "push-names-ref", "when": "git push", "breach": "git push\\s*$"},
  {"id": "never-measured", "breach": "never-ran-x"}]}
J
cat > "$T/tx.py" <<'PY'
import json, sys, datetime as d
out, sess, days = sys.argv[1], sys.argv[2], float(sys.argv[3])
calls = sys.argv[4:]
t = (d.datetime.now(d.timezone.utc) + d.timedelta(days=days)).isoformat()
with open(out, "a") as fh:
    for i, c in enumerate(calls):
        cmd, _, res = c.partition("=>")
        uid = "%s-%s-%d-%s" % (out.rsplit("/", 1)[-1], sess, i, abs(hash(c)))
        fh.write(json.dumps({"type": "assistant", "sessionId": sess, "timestamp": t,
                             "message": {"content": [{"type": "tool_use", "id": uid, "name": "Bash", "input": {"command": cmd}}]}}) + "\n")
        err = res in ("fail", "deny", "perm", "perm2", "auto", "noverdict")
        # the guards' own shapes, as transcripts hold them; "okhook" succeeded though its output talks of a denial
        body = {"deny": "PreToolUse:Bash hook error: \u26d4 An agent may stash only by its tag",
                "perm": "Permission to use Bash with command git stash pop\nand a second line has been denied.",
                "perm2": "Permission for this command was denied by a built-in Claude Code safety check, not by the user.",
                "auto": "Permission for this action was denied by the Claude Code auto mode classifier. Reason: x",
                "noverdict": "The server-side auto mode classifier gave no verdict (error)",
                "okhook": "grep: the hook denied it earlier", "fail": "boom"}.get(res, "ok")
        if res == "none":
            continue   # a call with no result: the session was killed mid-call
        fh.write(json.dumps({"type": "user", "sessionId": sess, "timestamp": t,
                             "message": {"content": [{"type": "tool_result", "tool_use_id": uid, "is_error": err, "content": body}]}}) + "\n")
PY
tx() { python3 "$T/tx.py" "$@"; }
slug() { python3 -c 'import re, sys; print(re.sub(r"[^A-Za-z0-9]", "-", sys.argv[1]))' "$1"; }
S1="$CP/$(slug "$P/soft-app")"; S2="$CP/$(slug "$P/soft-knowledge")"
V="$CP/$(slug "$P/vault-knowledge")"; H="$CP/$(slug "$P/house-ops")"
mkdir -p "$S1/a/subagents" "$S2" "$V" "$H"
tx "$S1/a.jsonl" a 0 "git stash push -m x=>ok" "git stash=>deny" "git stash pop=>perm" "git stash=>perm2" "git stash=>auto" "never-ran-x=>noverdict" "never-ran-x=>none" "git commit --amend -m y=>ok" "git commit --amend -m z=>okhook" "sed -i '' s/a/b/ f=>ok" "git push -u origin claude/x=>ok"  # cq: sed-i transcript text the case feeds, never run
cp "$S1/a.jsonl" "$S1/a-resumed.jsonl"   # a resumed session's file carries the same calls, the same ids
grep '"type": "assistant"' "$S1/a.jsonl" > "$S1/0-fork.jsonl"   # a fork that sorts first and holds the calls, not their results
tx "$S2/b.jsonl" b 0 "never-ran-x=>noverdict"
mkdir -p "$T/h/acct-two"; ln -s "$CP" "$T/h/acct-two/projects"   # a second login dir that links the same projects folder
printf '{"accounts": [{"label": "acct-two", "home": "%s"}]}\n' "$T/h/acct-two" > "$T/accounts.json"; export ACCOUNTS_FILE="$T/accounts.json"
tx "$S1/a/subagents/agent-1.jsonl" a 0 "sed -i '' s/c/d/ f=>ok"   # cq: sed-i transcript text, never run; a worker's call: its session's subagent transcript
tx "$S2/b.jsonl" b 0 "sed -i '' s/e/f/ g=>ok" "sed -i.bak s/e/f/ g=>ok" "echo deploy-house=>ok"  # cq: sed-i transcript text the case feeds, never run
tx "$S2/b.jsonl" b -30 "rm -rf /nowhere=>ok"
tx "$V/c.jsonl" c 0 "git push=>ok" "never-said=>ok"
out=$("$E" conformance --json); rc=$?
echo "$out" > "$T/conf.json"
cat > "$T/rule.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
r = {x["rule"]: x for x in d["rules"]}
print(eval(sys.argv[1]))
PY
rule() { python3 "$T/rule.py" "$1"; }
check "$rc $(echo "$out" | rule 'd["transcripts"], d["fenced"]')" "1 (8, 1)" "the confidential scope's transcript fenced before any open; eight read (a subagent's, a resumed copy, a fork, the coverage cases'), each once though two login dirs link them: exit 1"
check "$(echo "$out" | rule 'r["no-bare-stash"]["class"], r["no-bare-stash"]["blocked"], r["no-bare-stash"]["unknown"], r["no-bare-stash"]["applied"]')" "('holds', 4, 0, 5)" "breaches a hook, the permission system (a multi-line command), a safety check and the classifier refused: holds"
check "$(echo "$out" | rule 'r["no-amend"]["class"], r["no-amend"]["breached_ok"], r["no-amend"]["blocked"]')" "('violated', 2, 0)" "breaches that succeeded (one whose output talks of a denial): violated, never blocked; a resumed file's copies counted once, a fork's resultless copy never over the outcome"
check "$(echo "$out" | rule 'r["never-measured"]["class"], r["never-measured"]["unknown"]')" "('unknown', 3)" "breaches with no verdict or no result at all: unknown, neither ok nor failed, and the rule unknown, never holds"
check "$(echo "$out" | rule 'r["sed-portable"]["class"], r["sed-portable"]["breached_ok"], r["sed-portable"]["sessions"]')" "('worked_around', 3, 2)" "three successful breaches in two sessions: a workaround that keeps succeeding"
check "$(echo "$out" | rule 'r["never-touched"]["class"]')" "dead" "a rule whose only use is outside the window: dead"
check "$(echo "$out" | rule 'r["push-names-ref"]["class"], r["push-names-ref"]["breached_ok"]')" "('holds', 0)" "  the confidential transcript's bare push counted nowhere"
check "$(echo "$out" | rule 'r["house/h-deploy"]["class"]')" "dead" "a scope's profile rule reads that scope's transcripts only"
check "$(echo "$out" | rule 'd["skipped_confidential"], [k for k in r if k.startswith("confidential")]')" "(1, [])" "a confidential scope's rules: not judged where its transcripts are fenced (never a false dead)"
out=$("$E" conformance --json --no-record --scope vault); echo "$out" > "$T/conf-vault.json"
check "$(echo "$out" | rule 'd["transcripts"], d["fenced"], d["scope"], r["vault/rule-1"]["class"], r["vault/rule-1"]["ref"]')" "(1, 0, 'vault', 'holds', None)" "  judged inside it (--scope): scope named, rule id neutral, no ref"
check "$(grep -c -i 'secretclient' "$T/conf.json" "$T/conf-vault.json" "$EVOLVE_STATE/conformance.jsonl" | tr '\n' ' ')" "$T/conf.json:0 $T/conf-vault.json:0 $EVOLVE_STATE/conformance.jsonl:0 " "  none of its profile's private words anywhere"
check "$(grep -c 'git stash\|sed -i' "$EVOLVE_STATE/conformance.jsonl")" 0 "the record holds ids and counts, never a command's text"
cat > "$T/rows.py" <<'PY'
import json, sys
for line in open(sys.argv[1]):
    for r in json.loads(line)["rules"]:
        print(json.dumps(r))
PY
python3 "$T/rows.py" "$EVOLVE_STATE/conformance.jsonl" > "$T/rows.jsonl"
check "$("$E" validate conformance "$T/rows.jsonl" | tail -1)" "conformance: 7 records, all hold" "  each row a valid conformance row"
SX="$CP/$(python3 -c 'import re, sys; print(re.sub(r"[^A-Za-z0-9]", "-", sys.argv[1]))' "$P/soft-app-x")"; mkdir -p "$SX"
tx "$SX/z.jsonl" z 0 "git commit --amend -m q=>ok"   # a sibling repo whose name starts with a member's
out=$("$E" conformance --json --no-record --scope soft); rm -rf "$SX"
check "$(echo "$out" | rule 'r["no-amend"]["breached_ok"]')" "2" "--scope soft: a sibling repo sharing a member's prefix is not the scope's (its calls never counted for it)"
check "$(echo "$out" | rule 'd["transcripts"], d["fenced"], sorted(r)')" \
  "(8, 1, ['never-measured', 'never-touched', 'no-amend', 'no-bare-stash', 'push-names-ref', 'sed-portable'])" "--scope soft: its eight transcripts, the global rules only"
# the transcript mirror: another host's sessions, under another username, by the repo their folder names
MP="$(cfg_own wharf/transcripts/peer-a)/.claude/projects"
mkdir -p "$MP/-Users-zed-projects-soft-app" "$MP/-Users-zed-projects-vault-knowledge" "$MP/-Users-zed-projects-house-ops"
tx "$MP/-Users-zed-projects-soft-app/m.jsonl" m 0 "git commit --amend -m far=>ok"
tx "$MP/-Users-zed-projects-vault-knowledge/mv.jsonl" mv 0 "git commit --amend -m sealed=>ok"
tx "$MP/-Users-zed-projects-house-ops/mh.jsonl" mh 0 "deploy-house now=>ok"
mkdir -p "$MP/-private-tmp-c-501--Users-zed-projects-soft-app--claude-worktrees-t-id-scratch-p"
tx "$MP/-private-tmp-c-501--Users-zed-projects-soft-app--claude-worktrees-t-id-scratch-p/mp.jsonl" mp 0 "ls=>ok"
out=$("$E" conformance --json --no-record)
check "$(echo "$out" | rule 'd["transcripts"], d["mirrored"], d["fenced"], r["no-amend"]["breached_ok"], r["house/h-deploy"]["applied"]')" "(11, 3, 2, 3, 1)" \
  "mirror: another username's sessions counted by the repo their folder names, a scope's rule on its own; the confidential scope's never read"
check "$("$E" conformance --no-record | grep -c "3 of them from other hosts' mirror")" 1 "  and the text says how many, naming no host"
out=$("$E" conformance --json --no-record --scope soft)
check "$(echo "$out" | rule 'd["mirrored"], r["no-amend"]["breached_ok"]')" "(1, 3)" "  --scope soft: its own mirrored session alone, a scratch folder's not"
out=$("$E" conformance --json --no-record --scope vault)
check "$(echo "$out" | rule 'd["mirrored"], d["transcripts"]')" "(0, 1)" "  --scope on the confidential scope: its mirror still never read"
# a session in a member's subfolder, ended: its live folder names no repo, its archived copy's cwd does, so the scope's
# rule reads one way with --scope and without; and a line nested past the parser's depth is one line lost
MA="$(cfg_own wharf/transcripts/peer-a)/projects/transcripts/house-ops"; mkdir -p "$MA" "$MP/-Users-zed-projects-house-ops-docs"
tx "$MP/-Users-zed-projects-house-ops-docs/sub.jsonl" sub 0 "deploy-house sub=>ok"
{ printf '{"cwd": "%s/zed/projects/house-ops/docs"}\n' /Users; cat "$MP/-Users-zed-projects-house-ops-docs/sub.jsonl"; } > "$MA/2026-01-01-sub.jsonl"
python3 -c 'print("{\"tool_use\": " + "[" * 200000)' >> "$MP/-Users-zed-projects-house-ops/mh.jsonl"
both=$("$E" conformance --json --no-record | rule 'r["house/h-deploy"]["applied"]')
check "$both $("$E" conformance --json --no-record --scope house | rule 'r["house/h-deploy"]["applied"]')" "2 2" \
  "  a subfolder's ended session is its repo's by the archived copy, with --scope and without; a line too deep to parse costs that line"
# the same session in this host's login dir too, read first; and a call whose result only a copy in no scope holds
SD="$CP/$(python3 -c 'import re, sys; print(re.sub(r"[^A-Za-z0-9]", "-", sys.argv[1]))' "$P/house-ops-docs")"; mkdir -p "$SD"
cp "$MP/-Users-zed-projects-house-ops-docs/sub.jsonl" "$SD/sub.jsonl"
tx "$MP/-Users-zed-projects-house-ops-docs/late.jsonl" late 0 "deploy-house late=>ok"
grep -v tool_result "$MP/-Users-zed-projects-house-ops-docs/late.jsonl" > "$MP/-Users-zed-projects-house-ops/cut.jsonl"
both=$("$E" conformance --json --no-record | rule 'r["house/h-deploy"]["applied"]')
check "$both $("$E" conformance --json --no-record --scope house | rule 'r["house/h-deploy"]["applied"]')" "3 3" \
  "  …nor does this host's own copy, read first, or a copy in no scope that alone holds a call's result, take it from the scope"
rm -rf "$SD" "$(cfg_own wharf/transcripts)"
# a pushed copy is cut by its sender: only lines with a cwd (and forked-from ones) leave, so its title line never does, a
# result's line may not, and a session still being written stops short
PC="$(cfg_own wharf/transcripts/peer-p)/.claude/projects/-Users-zed-projects-soft-app"; mkdir -p "$PC"
UH=/Users   # apart from the name after it: whole, the publish gate reads a machine path
base=$("$E" conformance --json --no-record | rule 'd["transcripts"], r["no-amend"]["breached_ok"], r["no-amend"]["unknown"], r["no-amend"]["blocked"]')
check "$base" "(8, 2, 0, 0)" "before a pushed copy: this host's own eight"
tx "$T/whole.jsonl" pc 0 "git commit --amend -m kept=>ok" "git commit --amend -m lost=>ok" "git commit --amend -m refused=>deny" "git commit --amend -m last=>ok"
cat > "$T/cut.py" <<'PY'
import json, sys
src, out, cwd = sys.argv[1:4]
rows = [dict(json.loads(line), cwd=cwd) for line in open(src)]
title = {"type": "ai-title", "aiTitle": "no cwd on this line", "sessionId": "pc"}
if out.endswith("whole.jsonl"):
    rows = [title] + rows
else:
    del rows[7], rows[3]   # the last call's result, not yet written, and the second's, cut by the sender
with open(out, "w") as fh:
    fh.write("".join(json.dumps(r) + "\n" for r in rows))
PY
python3 "$T/cut.py" "$T/whole.jsonl" "$PC/pc.jsonl" "$UH/zed/projects/soft-app"
out=$("$E" conformance --json --no-record); rc=$?
check "$rc $(echo "$out" | rule 'd["transcripts"], d["mirrored"], r["no-amend"]["breached_ok"], r["no-amend"]["unknown"], r["no-amend"]["blocked"]')" "1 (9, 1, 3, 2, 1)" \
  "a pushed copy with no title line, one result cut and the last not yet sent: its calls counted, a missing result unknown, never ok nor blocked"
python3 "$T/cut.py" "$T/whole.jsonl" "$S1/whole.jsonl" "$UH/zed/projects/soft-app"
check "$("$E" conformance --json --no-record | rule 'd["transcripts"], r["no-amend"]["breached_ok"], r["no-amend"]["unknown"], r["no-amend"]["blocked"]')" "(10, 5, 0, 1)" \
  "  beside the whole session: each call once, by the outcome the whole one knows"
rm -f "$S1/whole.jsonl"
head -c 40 "$PC/pc.jsonl" > "$PC/torn.jsonl"; : > "$PC/empty.jsonl"
check "$("$E" conformance --json --no-record | rule 'd["mirrored"], r["no-amend"]["breached_ok"], r["no-amend"]["unknown"]')" "(3, 3, 2)" \
  "  a copy cut inside its first line, and an empty one: read, no call of either, never a crash"
rm -rf "$(cfg_own wharf/transcripts)"
cp "$C/aurora/scopes/vault.json" "$T/vault.good"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["conformance"][0]["when"] = "("; json.dump(d, open(sys.argv[1], "w"))' "$C/aurora/scopes/vault.json"
"$E" conformance --no-record --scope vault > /dev/null 2> "$T/err"; rc=$?
check "$rc $(grep -c 'rule 1: a pattern does not compile' "$T/err") $(grep -c -i 'secretclient' "$T/err")" "2 1 0" "  its bad rule named by its place, never its id: exit 2"
cp "$T/vault.good" "$C/aurora/scopes/vault.json"
printf '{"sources": [' > "$C/aurora/scopes/film.json"
out=$("$E" conformance --json --no-record); rc=$?
check "$rc $(echo "$out" | rule 'd["unreadable_profiles"], len(r)')" "1 (1, 7)" "another scope's torn profile: counted, every other rule still judged"
"$E" conformance --no-record --scope film > /dev/null 2>&1; check "$?" 2 "  asked for by name: exit 2"
cp "$T/film.good" "$C/aurora/scopes/film.json"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["conformance"] = [{"id": "f1", "when": "(", "breach": "x"}]; json.dump(d, open(sys.argv[1], "w"))' "$C/aurora/scopes/film.json"
out=$("$E" conformance --json --no-record); rc=$?
check "$rc $(echo "$out" | rule 'd["unreadable_profiles"], len(r)')" "1 (1, 7)" "  another scope's rule that does not compile: counted as its unreadable profile, every other rule still judged"
cp "$T/film.good" "$C/aurora/scopes/film.json"
printf '{"rules": [' > "$C/aurora/conformance.json"
"$E" conformance --no-record > /dev/null 2>&1; check "$?" 2 "a torn rule file: exit 2"
printf '{"rules": [{"id": "x", "when": "("}]}\n' > "$C/aurora/conformance.json"
check "$("$E" conformance --no-record 2>&1 | grep -c 'does not compile'; echo "rc=${PIPESTATUS[0]}")" "1
rc=2" "  a pattern that does not compile: exit 2, named"
rm -f "$C/aurora/conformance.json" "$C"/aurora/scopes/*.json
check "$("$E" conformance --no-record | tail -1; echo "rc=${PIPESTATUS[0]}")" "conformance: no rules declared
rc=1" "no rules anywhere: said, exit 1 (unmeasured is never healthy)"

echo "schemas — the finding, its lifecycle, action_id"
cat > "$T/finding.py" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
import evolve_schema as s
f = {"id": "soft-probes-links", "theme_id": None, "scope": "soft", "cycle": "2026-W45", "date": "2026-11-08",
     "need": "course links that open nothing", "process_revision": "evolve-scope@1",
     "kind": "gap", "level": "UX", "lens": "product", "goal_ref": None,
     "evidence_refs": [{"source": "probes", "count": 4}], "source_freshness": {"probes": 0.5},
     "observation": "4 of 6 links opened nothing", "hypothesis": "unknown", "counterevidence": None, "p_success": 0.6,
     "intervention": "a link stage", "alternatives": ["none"], "smallest_test": "one doc", "acceptance_check": "evolve probes exit 0",
     "benefit_check": {"check": "asks on links fall", "due": "2026-12-06"}, "observation_window": 28, "outcome_class": "code",
     "reversible": True, "auto_constructible": True, "auto_activatable": False, "size": "s", "est_list_usd": 4.0,
     "owner_minutes": 2, "maintenance_cost": None, "proposed_route": "build", "privacy_class": "open", "cooldown": 14,
     "prior_ids": [], "supersedes": None, "found_by": "pass", "also_found_by": ["challenger.codex"],
     "status": {"proposal": "proposed", "execution": None, "outcome": None}, "action_version": 1, "target_scope": "soft"}
f["action_id"] = s.action_id(f["id"], 1, "soft")
json.dump(f, open(sys.argv[2] + "/good.json", "w"))
bad = dict(f, action_id="0" * 16, kind="strength", status={"proposal": "proposed", "execution": None, "outcome": "benefit_observed"},
           also_found_by=["pass"], outcome_class="vibes")
del bad["level"], bad["cooldown"]
json.dump(bad, open(sys.argv[2] + "/bad.json", "w"))
json.dump(dict(f, id="soft-w45-links", action_id=s.action_id("soft-w45-links", 1, "soft")), open(sys.argv[2] + "/cyc.json", "w"))
json.dump(dict(f, id="2026-11-08-links", action_id=s.action_id("2026-11-08-links", 1, "soft")), open(sys.argv[2] + "/dated.json", "w"))
json.dump(dict(f, id="soft-w45-links", cycle="2026-W46", action_id=s.action_id("soft-w45-links", 1, "soft")), open(sys.argv[2] + "/sunday.json", "w"))
json.dump(dict(f, id="build-w64-installer-20251231", action_id=s.action_id("build-w64-installer-20251231", 1, "soft")), open(sys.argv[2] + "/w64.json", "w"))
open(sys.argv[2] + "/nan.json", "w").write(json.dumps(dict(f, p_success=float("nan"), est_list_usd=float("inf"))))
json.dump({"version": 1, "scope": "soft", "cycle": "2026-W45", "cutoff": "2026-11-08T21:00:00+00:00", "findings": [f] * 6},
          open(sys.argv[2] + "/six.json", "w"))
PY
python3 "$T/finding.py" "$D/lib" "$T"
check "$("$E" validate finding "$T/good.json"; echo "rc=$?")" "finding: 1 record, all hold
rc=0" "a whole finding holds"
"$E" validate finding "$T/bad.json" > "$T/bad.txt"; rc=$?
check "$rc $(grep -c '' "$T/bad.txt")" "1 8" "a finding with six faults: exit 1, a line each and the summary"
for w in "level: missing" "action_id: not hash" "capitalize_as: a strength" "wake_when | cooldown" "status.outcome: 'benefit_observed' before anything shipped" \
         "also_found_by: holds found_by" "outcome_class: 'vibes' is no class"; do
  check "$(grep -c -F "$w" "$T/bad.txt")" 1 "  names: $w"
done
check "$("$E" validate findings "$T/six.json" | grep -c "^findings: 6 above the scope's findings cap 5 (the default")" 1 "a pass proposes at most its scope's cap: five by default"
check "$("$E" validate finding "$T/cyc.json" | grep -c '^id: holds a cycle')" 1 "a finding id that names its cycle: refused (next week's retry would be a new action)"
check "$("$E" validate finding "$T/dated.json" | grep -c '^id: holds a cycle')" 1 "  or its date"
check "$("$E" validate finding "$T/sunday.json" | grep -c '^id: holds a cycle')" 1 "  or, on a Sunday pass named by the next week, the Sunday's own week"
check "$("$E" validate finding "$T/w64.json" --quiet; echo "rc=$?")" "rc=0" "  another week's number or a build's 8 digits is no cycle"
check "$("$E" validate finding "$T/nan.json" | grep -c 'is no num')" 2 "a NaN or an infinite number is no number"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d.update(also_found_by=5, outcome_class=["code"], est_list_usd=10 ** 400); json.dump(d, open(sys.argv[2], "w"))' "$T/good.json" "$T/odd.json"
"$E" validate finding "$T/odd.json" > "$T/odd.txt"; rc=$?
check "$rc $(grep -c 'also_found_by: 5 is no list\|outcome_class: .list. is no str\|est_list_usd: .* is no num' "$T/odd.txt")" "1 3" "fields of the wrong type: refused and named (exit 1), never a crash (exit 2)"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import evolve_schema as s; print(s.read_time("2026-11-01T10:00:00+0100").utcoffset(), s._is_time("2026-11-01"), s._is_time("20261101T1000"))' "$D/lib")" \
  "1:00:00 False False" "a time read the same on every Python: a +HHMM offset read, a bare or compact date no time"
EVOLVE_LENSES="$T/no-lenses.json" "$E" validate finding "$T/good.json" > /dev/null 2>&1; check "$?" 2 "  no lenses.json to judge its outcome class by: exit 2, never a pass"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["acceptance_check"] = ""; d["lens"] = "nonsense"; json.dump(d, open(sys.argv[2], "w"))' "$T/good.json" "$T/empty.json"
"$E" validate finding "$T/empty.json" > "$T/empty.txt"; rc=$?
check "$rc $(grep -c '^acceptance_check: length 0 below 1' "$T/empty.txt") $(grep -c "^lens: 'nonsense' is no lens lenses.json declares" "$T/empty.txt")" "1 1 1" "an empty acceptance check and a lens lenses.json never declared: refused"
a1=$("$E" action-id soft-probes-links 1 soft); a2=$("$E" action-id soft-probes-links 2 soft); a3=$("$E" action-id soft-probes-links 1 film)
want=$(python3 -c 'import hashlib, json; print(hashlib.sha256(json.dumps(["soft-probes-links", 1, "soft"], separators=(",", ":")).encode()).hexdigest()[:16])')
check "$a1 $([ "$a1" != "$a2" ] && [ "$a1" != "$a3" ] && echo distinct)" "$want distinct" "action_id = hash(finding id, action version, target scope), no cycle: a revision or another scope is a new action"

echo "schemas — the receipt and the ledgers"
printf '{"receipt": "complete", "scope": "soft", "day": "2026-11-08", "cycle": "2026-W45", "records_ref": "claude/x/2026-11-08-scope-pass", "sha256": "%s", "judge_rev": null, "time": "2026-11-08T21:00:00+00:00"}\n' "$(printf x | python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())')" > "$T/rc.json"
check "$("$E" validate receipt "$T/rc.json" --quiet; echo "rc=$?")" "rc=0" "a receipt as scope-pass writes it holds"
sed 's/21:00:00+00:00/21:00:00.5Z/' "$T/rc.json" > "$T/rc-frac.json"
check "$("$E" validate receipt "$T/rc-frac.json" --quiet; echo "rc=$?")" "rc=0" "  a time with a one-digit fraction holds on every Python (3.9 reads 3 or 6 digits alone)"
printf '{"receipt": "done", "scope": "soft", "cycle": "2026-45"}\n' > "$T/rc-bad.json"
check "$("$E" validate receipt "$T/rc-bad.json" --quiet | tr '\n' '|')" "receipt: 'done' is not one of complete | quiet | held | failed | not_due|cycle: '2026-45' does not read as \d{4}-W\d{2}|" "  a receipt word outside the five, a cycle that is no ISO week"
printf '{"id": "a1", "date": "2026-11-01", "ts": "2026-11-01T10:00:00Z", "week": "2026-W44", "project": "soft-app", "session": "abcd1234", "sieve": "ask", "target": "system", "match": {"label": "anticipated", "finding": "soft-probes-links", "lead_days": 3}}\n{"id": "a2", "date": "2026-11-01", "ts": "2026-11-01T10:00:00Z", "week": "2026-W44", "project": null, "session": "abcd1234", "sieve": "ask", "match": {"label": "M9"}}\n' > "$T/asks.jsonl"
check "$("$E" validate ask "$T/asks.jsonl" | tr '\n' '|')" "line 2: match.label: 'M9' is not one of anticipated | M1 | M2 | M3 | M4 | M5 | M6 | M7 | J | unknown|ask: 2 records, 1 refused|" "the asks ledger as plumb's matcher writes it: a cause outside M1–M7 and J refused"
printf '{"t1": {"level": "UX", "kind": "bug", "sessions": {"s": "2026-11-01"}, "first": {"session": "s", "date": "2026-11-01"}, "shipped": null}}\n' > "$T/themes.json"
check "$("$E" validate theme "$T/themes.json" --quiet; echo "rc=$?")" "rc=0" "  the themes file: one theme a key"
printf '{"action_id": "%s", "cycle": "2026-W45", "provider": "codex", "arm": "challenger.codex", "forecast_usd": 2.5, "actual_usd": null, "at": "2026-11-09T09:00:00+00:00", "state": "held"}\n' "$a1" > "$T/res.jsonl"
check "$("$E" validate reservation "$T/res.jsonl" --quiet; echo "rc=$?")" "rc=0" "  a reservation row keyed by action_id"
"$E" validate nosuch "$T/res.jsonl" > /dev/null 2>&1; check "$?" 2 "an unknown schema: exit 2"
check "$("$E" schema | tr '\n' ' ')" "ask cell conformance coverage finding findings manifest overrule receipt reservation start theme " "evolve schema lists every schema"

wait "$berths"; rc=$?; berths=; cat "$T/berths.txt"; check "$rc" 0 "one scope's baseline over two berths (evolve-baselines.py)"

echo; [ "$fails" -eq 0 ] && echo "evolve-schemas: all ok" || { echo "evolve-schemas: $fails failed"; exit 1; }
