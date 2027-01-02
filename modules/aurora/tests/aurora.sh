#!/usr/bin/env bash
# aurora's suite: weekly-run under a scratch HOME and config dir, every name made up. `where` from
# atlas's keys and their overrides; the refusals (no core, no vault, no aurora/host beside an
# overlay); how weekly-run treats the core's host-rule verdicts; tonight's plan; a night whose wharf is missing (the tend and
# the classify fail their own steps, the dream still runs and lands); the unattended skills'
# commands held to the allowlist; the embark step's memo (it parses, carries its context, lands on
# a branch of its own); a plain launchd environment; install.sh against a scratch launchd.
# No network, no `claude` (WEEKLY_CLAUDE stands in), no real repo touched.
#   bash modules/aurora/tests/aurora.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
D="$(cd "$(dirname "$0")/.." && pwd -P)"
R="$(cd "$D/../.." && pwd -P)"
W="$D/bin/weekly-run"
T="$(mktemp -d)"; T="$(cd "$T" && pwd -P)"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap 'rm -rf "$T"' EXIT
export HOME="$T/home" REGATTA_CONFIG="$T/config" WEEKLY_LOG_DIR="$T/logs"
# a recursive delete under HOME goes through rm_own: only under this suite's own $T, so a block of the
# suite run outside it (its HOME the real one; F2, 2026-10-25) deletes nothing (the core's check, home_rm)
# The moved HOME drops check.yml's git identity, and the code under test commits (the embark memo,
# the dream): an ubuntu runner cannot guess one from its hostname as a Mac does (the twin's CI,
# 2026-10-25). The file replaces check.yml's, so it carries that one's init.defaultBranch too.
export GIT_CONFIG_GLOBAL="$T/gitconfig"
git config --global user.name t; git config --global user.email t@example.invalid; git config --global init.defaultBranch main
# The embark step ends every sextant job: a scratch checkout, `keel embark` and `keel line` stood in,
# so no rehearsal adds a worktree to this repo or deploys a page (the embark block sets its own)
export WEEKLY_EMBARK_REPO="$T/no-embark-repo" WEEKLY_KEEL_EMBARK="$T/no-keel-embark.json" WEEKLY_KEEL_LINE=echo
# the nightly probes (Evolve S2) stood in: their own suite is evolve.sh; one case below runs the real one
export WEEKLY_PROBES=true
unset REGATTA_HOME REGATTA_LEGACY ATLAS_LAYER ATLAS_VAULT ATLAS_RECORDS CLAUDE_CONFIG_DIR WEEKLY_ANY_HOST AURORA_SECTIONS \
      WEEKLY_TEND WEEKLY_CLASSIFY WEEKLY_COMMIT WEEKLY_PR WEEKLY_CLAUDE AURORA_TODAY AURORA_HOUR CLAUDE_BULLETIN \
      WEEKLY_TRIM WEEKLY_ASKS TRIM_NOW CLAUDE_REPOS_JSON WEEKLY_CLOCK WEEKLY_SLEEP STUB_TRIM_COLLECT STUB_TRIM_VERDICT STUB_TRIM_ADVISE STUB_TRIM_QUIET STUB_TRIM_SLEEP STUB_TRIM_TORN STUB_PR_URL LANDS WEEKLY_CAP WEEKLY_CAP_GRACE PLAN_CACHE_DIR
# The slow dream readers never reach real peers in a rehearsal; the bounded-read cases below replace these stubs.
printf '#!/bin/sh\necho "  demo-app         ok — rebase only, delete on merge"\n' > "$T/dream-repos"; chmod +x "$T/dream-repos"
export WEEKLY_KNOWLEDGE_NUMBERS=echo WEEKLY_INTERRUPTIONS=echo WEEKLY_DREAM_REPOS="$T/dream-repos"
unset WEEKLY_DREAM_READS WEEKLY_DREAM_READ_CAP
fails=0
# local check(): prints two-space ok and multi-line got/want (kept as variant of suite.sh)
check() {
  broke check "$@" && { fails=$((fails+1)); return; }
  if [ "$1" = "$2" ]; then echo "  ok  $3"; else echo "  FAIL $3"; echo "       got:  $1"; echo "       want: $2"; fails=$((fails + 1)); fi
}
mkdir -p "$HOME" "$(cfg_own atlas)" "$(cfg_own aurora)"
L="$T/layer"; V="$T/vault"
for r in "$L" "$V"; do
  mkdir -p "$r"; git -C "$r" init -q -b main; git -C "$r" -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m init
done
printf 'lay\n%s\n' "$L" > "$(cfg_own atlas/layer)"
printf 'vlt\n%s\nSUITE_VAULT\n' "$V" > "$(cfg_own atlas/vault)"
# The host the weekly jobs run on: this one, as the core names it (aurora/host; the host rule below).
host=$(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$R/modules/regatta/hooks")
echo "$host" > "$(cfg_own aurora/host)"
wh() { "$W" where | sed -n "s/^$1 //p"; }

echo "where: atlas's keys, their overrides, the core beside the module"
check "$(wh regatta)" "$R/modules/regatta/bin/regatta" "the core's CLI is the checkout's own"
check "$(wh layer) $(wh layer-name)" "$L lay" "the layer and its name from atlas/layer"
check "$(wh vault) $(wh vault-name)" "$V vlt" "the vault and its name from atlas/vault"
check "$(wh records)" "$L" "no atlas/records: the records' checkout is the layer (coding-scope S7)"
printf '%s\n' "$T/recs-key" > "$(cfg_own atlas/records)"
check "$(wh records)" "$T/recs-key" "  atlas/records names it"
check "$(ATLAS_RECORDS=/x/r wh records)" "/x/r" "  ATLAS_RECORDS over the key"
rm "$(cfg_own atlas/records)"
heldroad() { "$W" aurora "$V" --dry-run 2>/dev/null | grep -c 'charts.*held for /embark'; }
check "$(ATLAS_RECORDS="$L/" heldroad)$(ATLAS_RECORDS="$V" heldroad)" "01" "  the layer by another spelling (a trailing slash) keeps the layer's road; another checkout's charts PR is held"
check "$(ATLAS_RECORDS="$L/" wh records)" "$L" "  and where names the layer by one spelling, so the charts section takes the road weekly-run took"
check "$(SUITE_VAULT=/x/v wh vault)" "/x/v" "  the variable the key's third line names overrides the path"
check "$(SUITE_VAULT=/x/v ATLAS_VAULT=/y/v wh vault)" "/y/v" "  ATLAS_VAULT over both"
check "$(wh module)" "$D" "the module, physically"
check "$(wh logs)" "$T/logs" "the logs from WEEKLY_LOG_DIR"
check "$(wh dream-reads)" none "  a hand-typed section has no cached report prefix"
check "$(WEEKLY_DREAM_READS="$T/logs/2000-01-01-dream" wh dream-reads)" "$T/logs/2000-01-01-dream" "  the runner's start date is kept when where runs on a later day"
check "$(wh owner)" "the owner" "no regatta/owner: the feedback heading's name is \"the owner\""
mkdir -p "$(cfg_own regatta)"; echo Sam > "$(cfg_own regatta/owner)"
check "$(wh owner)" "Sam" "  the core's regatta/owner when set"
rm "$(cfg_own regatta/owner)"
"$W" where >/dev/null; check $? 0 "  exit 0 when the core and the vault are found"
mv "$(cfg_own atlas)" "$(cfg_own atlas.off)"
check "$(wh vault)" "$HOME/.local/share/atlas" "no key and no overlay: atlas's default vault"
check "$(wh layer)" "MISSING" "  and no layer"
mkdir -p "$(cfg_own regatta)"; touch "$(cfg_own regatta/overlay)"
# Beside an overlay the core loads only with its five keys (common.OVERLAY_KEYS), made up here.
for k in owner guarded orca-deny log-dir projects; do echo "$T/$k" > "$(cfg_own "regatta/$k")"; done
check "$(wh vault)" "MISSING" "no key beside an overlay: no vault, never a guess"
"$W" where >/dev/null; check $? 1 "  exit 1"
out=$("$W" aurora "$T" --dry-run); check $? 1 "a run then refuses"
echo "$out" | grep -q "refused: atlas's vault is not configured"; check $? 0 "  and says which key"
mv "$(cfg_own atlas.off)" "$(cfg_own atlas)"

echo "the core present but not loading (a core key missing beside an overlay)"
mv "$(cfg_own regatta/owner)" "$T/owner.off"
out=$("$W" aurora "$T" --dry-run); check $? 1 "refused, never a night without its peers (B10 review)"
echo "$out" | grep -q "refused: the regatta core does not load — .*regatta/owner missing"; check $? 0 "  naming the missing key"
mv "$T/owner.off" "$(cfg_own regatta/owner)"

echo "the host rule: weekly-run asks the core's (common.weekly_host; its branches are the core's suite's)"
# The overlay is installed here (its marker and five keys, above). Each case writes the keys it reads.
AH="$(cfg_own aurora/host)"; SKH="$(cfg_own aurora/skip-hosts)"
posts() { local n; n=$(grep -c -- "$1" "$V/bulletin.md" 2>/dev/null); echo "${n:-0}"; }  # bulletin lines matching $1
"$W" aurora "$T" --dry-run | grep "the night's order" >/dev/null; check $? 0 "aurora/host names this host: the night plans"
echo host-a > "$AH"
out=$("$W" aurora "$T" --dry-run); check $? 0 "a skip: exit 0"
check "$(echo "$out" | grep -c "^..:.. skipped: aurora does not run on $host (aurora/host names host-a; aurora install.sh --schedule refuses here, --remove unloads")" 1 "  the core's line, said once after the time"
check "$(echo "$out" | grep -c "the night's order")" 0 "  and nothing planned"
# A sandbox may put an empty .git above T: the role's freshness reader must find this fixture's own checkout.
ROLE_REGISTRY="$T/role-config/roles.json"; git init -q "$T/role-config"
printf '{"repos": {}, "roles": {"night": ["%s"]}}\n' "$host" > "$ROLE_REGISTRY"
out=$(CLAUDE_REPOS_JSON="$ROLE_REGISTRY" "$W" aurora "$T" --dry-run)
check "$(printf '%s\n' "$out" | grep -c "the night's order")" 1 "  the registry's role night names this host, aurora/host another: the night plans"
printf '{"repos": {}, "roles": {"night": []}}\n' > "$ROLE_REGISTRY"
CLAUDE_REPOS_JSON="$ROLE_REGISTRY" "$W" aurora "$T"; check "$? $(posts 'the unattended aurora refused to run')" "1 1" "  a closed role: exit 1, one bulletin line"
sedi '/the unattended aurora refused to run/d' "$V/bulletin.md"
echo '{"repos": {' > "$ROLE_REGISTRY"; CLAUDE_REPOS_JSON="$ROLE_REGISTRY" "$W" aurora "$T"; check "$? $(posts 'the unattended aurora refused to run')" "1 1" "  a torn registry: closed too, one bulletin line"
sedi '/the unattended aurora refused to run/d' "$V/bulletin.md"
RCK="$T/role-clone"; git init -q "$RCK"; git -C "$RCK" remote add origin "$T/no-such-origin"
printf '{"repos": {}, "roles": {"night": ["host-a", "%s"]}}\n' "$host" > "$RCK/repos.json"
git -C "$RCK" add repos.json; git -C "$RCK" -c user.name=t -c user.email=t commit -q -m roles
CLAUDE_REPOS_JSON="$RCK/repos.json" "$W" aurora "$T"; check "$? $(posts 'the unattended aurora refused to run')" "1 0" "  closed on a standby (its checkout never fetched): nothing posted, the home says it"
printf '{"repos": {}, "roles": {"night": ["%s"]}}\n' "$host" > "$RCK/repos.json"
CLAUDE_REPOS_JSON="$RCK/repos.json" "$W" aurora "$T"; check "$? $(posts 'the unattended aurora refused to run')" "1 1" "  and on the home: posted"
sedi '/the unattended aurora refused to run/d' "$V/bulletin.md"
"$W" aurora "$T" --due >/dev/null; check $? 3 "  --due on a skipped host: exit 3, the clock's precheck starts no session"
"$W" sextant "$T" --dry-run | grep "skipped: sextant does not run on $host (aurora/host names host-a; sextant install.sh" >/dev/null; check $? 0 "  weekly-run sextant asks for its own job (its hint)"
check "$("$W" embark --dry-run 2>&1 | grep -c 'skipped:')" 0 "  weekly-run embark runs on any host: the rule is not asked"
"$W" aurora "$T"; check "$(grep -c "skipped: aurora does not run on $host" "$T/logs/$(date +%F)-aurora.log")" 1 "  a real run logs it and starts nothing"
check "$(posts 'refused to run')" 0 "  and posts nothing (a skip is no failure)"
rm "$AH"; echo host-a > "$SKH"
out=$("$W" aurora "$T" --dry-run)
check "$(echo "$out" | grep -c '^..:.. note: aurora/skip-hosts is deprecated: write aurora/host')" 1 "a note from the core: said in its own line"
echo "$out" | grep -q "the night's order"; check $? 0 "  and the night plans"
rm "$SKH"
out=$("$W" aurora "$T" --dry-run); check $? 1 "a refusal (neither key beside an overlay): exit 1"
echo "$out" | grep -q "^..:.. refused: no .*aurora/host"; check $? 0 "  the core's line"
"$W" aurora "$T" --due >/dev/null; check $? 0 "  --due on a refusal: exit 0, so the run Orca starts logs and posts it (a failed precheck is a silent skip)"
"$W" aurora "$T"; check "$? $(posts 'the unattended aurora refused to run')" "1 1" "  a real run: exit 1, one bulletin line"
out=$(WEEKLY_ANY_HOST=1 "$W" aurora "$T" --dry-run)
check "${out:0:6}" "aurora" "  WEEKLY_ANY_HOST runs anyway"
rm "$(cfg_own regatta/overlay)"
"$W" aurora "$T" --dry-run | grep "the night's order" >/dev/null; check $? 0 "neither key and no overlay: the night plans (an install on one machine)"

echo "the host rule for a scope's pass: weekly-run passes the scope"
# A registry of its own; the pass stops at scope-pass where (no anchor cloned here), which is after the rule.
export CLAUDE_REPOS_JSON="$T/hr-repos.json"
printf '{"repos": {"y-knowledge": {}, "n-knowledge": {}},\n "scopes": {"yd": {"file": "y", "repos": ["y-knowledge"], "yard": "%s"},\n  "far": {"file": "f", "repos": ["y-knowledge"], "yard": "host-b"},\n  "ny": {"file": "n", "repos": ["n-knowledge"]}}}\n' "$host" > "$CLAUDE_REPOS_JSON"
echo host-a > "$AH"
out=$("$W" aurora --scope yd --dry-run); check "$(echo "$out" | grep -c 'skipped:')" 0 "a scope whose yard is this host: not skipped, though aurora/host names another"
echo "$out" | grep -q "scope yd is not ready"; check $? 0 "  it reaches the pass (here: not ready, no anchor cloned)"
lg="$T/logs/$(date +%F)-aurora-far.log"; rm -f "$lg"
"$W" aurora --scope far; check "$? $(grep -c '^..:.. skipped: scope far runs on its yard host-b' "$lg")" "0 1" "a yard on another host: skipped, logged in the scope's log, exit 0"
check "$(posts 'did not run')" 0 "  no failure post"
rm "$AH"; touch "$(cfg_own regatta/overlay)"
"$W" aurora --scope ny; check "$? $(posts "Aurora's scope pass did not run")" "1 1" "no yard, neither key beside an overlay: exit 1, the scope's bulletin line"
echo "$host" > "$AH"; rm "$(cfg_own regatta/overlay)"
printf '{"repos": {"y-knowledge": {}},\n<<<<<<< ours\n' > "$CLAUDE_REPOS_JSON"
lg="$T/logs/$(date +%F)-aurora-yd.log"; rm -f "$lg"
"$W" aurora --scope yd; check "$? $(grep -c 'refused: the registry .* cannot be read, so scope yd has no known yard' "$lg")" "1 1" "a torn registry (closed): logged, exit 1"
check "$(posts 'did not run')" 2 "  posted to the bulletin naming the scope (names-open S8)"
grep -q -- '--scope yd ' "$V/bulletin.md"; check $? 0 "  the bulletin line names scope yd"
check "$(grep -- '--scope yd ' "$V/bulletin.md" | grep -c 'known yard\|closed on')" 0 "  and leaves the core's reason, which can name this host, in the log"
printf '{"repos": {}, "scopes": {"nr": {"file": "n", "repos": []}}, "roles": {"night": ["host-a", "%s"]}}\n' "$host" > "$RCK/repos.json"; mv "$AH" "$T/ah.off"
lg="$T/logs/$(date +%F)-aurora-nr.log"; rm -f "$lg"
CLAUDE_REPOS_JSON="$RCK/repos.json" "$W" aurora --scope nr
check "$? $(grep -c 'refused: role night is closed' "$lg") $(grep -c -- '--scope nr ' "$V/bulletin.md")" "1 1 0" "  closed on a standby, a scope with no yard: logged, nothing posted, the home says it"
mv "$T/ah.off" "$AH"
out=$("$W" aurora "$T" --dry-run); check "$? $(echo "$out" | grep -c 'refused: role night is closed') $(echo "$out" | grep -c "the night's order")" "1 1 0" "  the whole night: closed too, nothing planned"
unset CLAUDE_REPOS_JSON

echo "failure bulletin lines: one per scope, day and why, keeping the first reason"
export CLAUDE_BULLETIN="$T/retry-bulletin.md" CLAUDE_REPOS_JSON="$T/retry-repos.json"
printf '{"repos": {}, "scopes": {"retry-a": {"repos": []}, "retry-b": {"repos": []}}}\n' > "$CLAUDE_REPOS_JSON"
touch "$(cfg_own regatta/overlay)"; rm "$AH"
"$W" aurora --scope retry-a; check $? 1 "the first failure refuses the scope"
first_post=$(cat "$CLAUDE_BULLETIN")
check "$(grep -c -- '--scope retry-a ' "$CLAUDE_BULLETIN")" 1 "  its first reason is posted"
"$W" aurora --scope retry-a; check $? 1 "the same scope fails again"
check "$(cat "$CLAUDE_BULLETIN")" "$first_post" "  the retry adds no line"
printf 'host-a\nhost-b\n' > "$AH"
"$W" aurora --scope retry-a; check $? 1 "the next try fails for another reason"
check "$(cat "$CLAUDE_BULLETIN")" "$first_post" "  the first reason stays on the bulletin"
grep -qF 'aurora/host names one host, and it has 2 lines' "$T/logs/$(date +%F)-aurora-retry-a.log"
check $? 0 "  the later reason is still in the run's log"
"$W" aurora --scope retry-b; check $? 1 "another scope fails"
check "$(grep -c '^- ' "$CLAUDE_BULLETIN") $(grep -c -- '--scope retry-b ' "$CLAUDE_BULLETIN")" "2 1" "  the second scope gets its own line"
# Move only weekly-run's run day; Atlas still reads today's bulletin, so the prefix must distinguish it.
date_bin=$(command -v date); mkdir "$T/bulletin-date"
cat > "$T/bulletin-date/date" <<EOF
#!/bin/sh
if [ "\$1" = +%Y-%m-%d ]; then echo 2001-02-03; else exec "$date_bin" "\$@"; fi
EOF
chmod +x "$T/bulletin-date/date"
PATH="$T/bulletin-date:$PATH" "$W" aurora --scope retry-a; check $? 1 "the scope fails on another run day"
check "$(grep -c '^- ' "$CLAUDE_BULLETIN") $(grep -c -- '--scope retry-a 2001-02-03:' "$CLAUDE_BULLETIN")" "3 1" "  another day gets its own line"
echo "$host" > "$AH"; rm "$(cfg_own regatta/overlay)"
unset CLAUDE_BULLETIN CLAUDE_REPOS_JSON

echo "the host rule crashed: no verdict is a refusal, with the rule's last stderr line"
# A copy of the core whose weekly_host raises: the one way to reach the empty verdict
CC="$T/crashcore"; mkdir -p "$CC/modules"; cp -R "$R/modules/regatta" "$CC/modules/"
python3 - "$CC/modules/regatta/hooks/common.py" <<'PY'
import sys
s = open(sys.argv[1]).read()
a = "def weekly_host(job, scope=None, claimed=False):\n"
assert s.count(a) == 1
open(sys.argv[1], "w").write(s.replace(a, a + "    raise RuntimeError(\"boom: the rule crashed\")\n"))
PY
mkdir -p "$T/crash/bin"; cp "$W" "$T/crash/bin/weekly-run"
out=$(REGATTA_HOME="$CC" "$T/crash/bin/weekly-run" aurora "$T" --dry-run); check $? 1 "refused, exit 1"
echo "$out" | grep -q "refused: the host rule could not be read (the core gave no verdict: RuntimeError: boom: the rule crashed)"; check $? 0 "  naming the crash"
check "$(echo "$out" | grep -c "the night's order")" 0 "  and nothing planned"
check "$(REGATTA_HOME="$CC" WEEKLY_ANY_HOST=1 "$T/crash/bin/weekly-run" aurora "$T" --dry-run | grep -c "the night's order")" 1 "  WEEKLY_ANY_HOST asks no rule: it plans"
echo "a core that stops at import: does not load, whatever it raises"
EC="$T/exitcore/modules/regatta/hooks"; mkdir -p "$EC" "$T/exitcore/modules/regatta/bin"; cp "$R/modules/regatta/bin/regatta" "$T/exitcore/modules/regatta/bin/"
printf 'import sys\nsys.exit("regatta: core refuses")\n' > "$EC/common.py"
out=$(REGATTA_HOME="$T/exitcore" "$T/crash/bin/weekly-run" aurora "$T" --dry-run); check $? 1 "sys.exit at import: refused"
echo "$out" | grep -q "refused: the regatta core does not load — SystemExit: regatta: core refuses"; check $? 0 "  as a core that does not load, never as no verdict"
printf 'raise ImportError("regatta: config broken\\n\\n")\n' > "$EC/common.py"
out=$(REGATTA_HOME="$T/exitcore" "$T/crash/bin/weekly-run" aurora "$T" --dry-run); check $? 1 "an import error whose message ends in blank lines: refused"
echo "$out" | grep -q "refused: the regatta core does not load — ImportError: regatta: config broken"; check $? 0 "  its last non-blank line kept"
check "$(REGATTA_HOME="$T/exitcore" WEEKLY_ANY_HOST=1 "$T/crash/bin/weekly-run" aurora "$T" --dry-run | grep -c 'core does not load')" 1 "  WEEKLY_ANY_HOST skips the rule, never the import"

echo "the core missing"
mkdir -p "$T/lone/bin"; cp "$W" "$T/lone/bin/weekly-run"
out=$("$T/lone/bin/weekly-run" aurora "$T" --dry-run); check $? 1 "no core beside it, no REGATTA_HOME, no home file: refused"
echo "$out" | grep -q "refused: the regatta core is missing"; check $? 0 "  in one line"
echo "$R" > "$(cfg_own home)"
check "$("$T/lone/bin/weekly-run" where | sed -n 's/^regatta //p')" "$R/modules/regatta/bin/regatta" "  the config dir's home file finds it"
rm "$(cfg_own home)"
check "$(REGATTA_HOME="$R" "$T/lone/bin/weekly-run" where | sed -n 's/^regatta //p')" "$R/modules/regatta/bin/regatta" "  and REGATTA_HOME"

echo "tonight's plan (--dry-run)"
out=$(AURORA_TODAY=2026-10-18 AURORA_HOUR=21 "$W" aurora "$V" --dry-run)
echo "$out" | head -1 | grep -q "^aurora 2026-10-18 21h — the night's order"; check $? 0 "a Sunday night: the header"
check "$(echo "$out" | grep -cE '^  [0-9] ')" 7 "  seven steps, in order"
echo "$out" | grep -qE '^  2 classify +due '; check $? 0 "  classify due"
echo "$out" | grep -qE '^  5 dream +due .* must be on vlt main'; check $? 0 "  dream due, its proof named by the vault's name"
out=$(AURORA_TODAY=2026-10-18 AURORA_HOUR=12 "$W" aurora "$V" --dry-run)
echo "$out" | grep -q "nothing due tonight"; check $? 0 "a Sunday before 20:00: nothing due"
check "$(ls "$T/logs" | grep -c tried)" 0 "  a dry run records nothing"
echo "the clock's precheck (--due, knowledge-layers S7)"
AURORA_TODAY=2026-10-18 AURORA_HOUR=21 "$W" aurora "$V" --due >/dev/null; check $? 0 "a night with a section due: exit 0, the run starts"
AURORA_TODAY=2026-10-18 AURORA_HOUR=12 "$W" aurora "$V" --due >/dev/null; check $? 3 "nothing due: exit 3, Orca records skipped_precheck"
check "$(ls "$T/logs" | grep -c tried)" 0 "  the precheck records nothing"
"$W" sextant "$V" --due >/dev/null; check $? 0 "sextant: no plan of its own, always due when it fires"

echo "a night without wharf: the tend and the classify fail their steps, the dream lands"
# The stand-in session writes the dream and commits it, as the section would.
cat > "$T/fake-claude" <<EOF
#!/usr/bin/env bash
mkdir -p "$V/dreams" && echo "# Dream" > "$V/dreams/\$(date +%F).md"
git -C "$V" add -A && git -C "$V" -c user.name=t -c user.email=t@example.invalid commit -qm "Dream: \$(date +%F)"
EOF
chmod +x "$T/fake-claude"
day=$(date +%F); rm -f "$T/logs/$day-aurora.log"
AURORA_SECTIONS=dream WEEKLY_CLAUDE="$T/fake-claude" "$W" aurora "$V"; check $? 0 "the run exits 0"
lg="$T/logs/$day-aurora.log"
if ! python3 "$R/modules/regatta/bin/regatta" which tend >/dev/null 2>&1; then
  grep -q "^FAILED tend $day: wharf's tend is not installed" "$lg"; check $? 0 "  FAILED tend, naming wharf"
else
  echo "  skip  wharf's tend is in this checkout: the missing-wharf case needs a checkout without it"
fi
grep -q "^LAUNCHED [0-9a-f]* dreams/$day.md" "$lg"; check $? 0 "  the dream LAUNCHED on the vault's main"
check "$(cat "$T/logs/aurora-dream-tried")" "$day" "  its attempt recorded"
grep -q '^== probes at ' "$lg"; check $? 0 "  the answer surface's probes ran with the tend (Evolve S2)"

echo "the dream reads four bounded reports, failures included, before its session"
# Exercise peer formatters with synthetic collections and Git replies, never their live readers.
DREAM_INTERRUPTION_TOOL=$(python3 "$R/modules/regatta/bin/regatta" which interruptions 2>/dev/null) || DREAM_INTERRUPTION_TOOL=""
DREAM_REPOS_TOOL=$(python3 "$R/modules/regatta/bin/regatta" which repos 2>/dev/null) || DREAM_REPOS_TOOL=""
export DREAM_INTERRUPTION_TOOL DREAM_REPOS_TOOL DREAM_FETCH_REPO="$T/fetch-demo"
git init -q "$DREAM_FETCH_REPO"
cat > "$T/dream-reader" <<'PY'
#!/usr/bin/env python3
import base64, json, os, runpy, subprocess, sys, time
from pathlib import Path
from unittest import mock
args = sys.argv[1:]
if args == ["--no-interruptions"]:
    name = "knowledge-numbers"
elif args[:6] == ["--days", "7", "--json", "--list", "all", "--timeout"]:
    assert 0 < float(args[6]) < float(os.environ["WEEKLY_DREAM_READ_CAP"])
    name = "interruptions"
elif args == ["--branches", "--fetch"]:
    name = "branches"
elif args == ["--github"]:
    name = "github"
else:
    raise SystemExit("unexpected reader args: " + repr(args))
with open(os.environ["DREAM_CALLS"], "a") as f:
    f.write(name + "\n")
mode = os.environ.get("DREAM_MODE", "")
if mode == name:
    print("before timeout")   # no flush, as repos prints: the runner keeps what a stopped read had said
    time.sleep(30)
elif mode == "failures" and name == "knowledge-numbers":
    sys.exit(0)   # an empty success must be a failed reading
elif mode == "failures" and name == "branches":
    print("fetch failed", file=sys.stderr)
    sys.exit(7)
if name == "interruptions":
    tool = os.environ.get("DREAM_INTERRUPTION_TOOL")
    if tool and mode in ("summary", "failures"):
        g = runpy.run_path(tool, run_name="dream_interruptions")
        rows = [g["row"]("ask", time.time(), "demo-app", "demo-session", "pick?", "recommended", answer="A")
                for _ in range(3)] if mode == "failures" else []
        result = {"rows": rows, "trust": {"acct-a": ["demo-a", "demo-b"]},
                  "missing": ["memo"] if mode == "failures" else [], "timed_out": mode == "failures"}
        with mock.patch.dict(g["main"].__globals__, {"bounded_collect": lambda *a: result}):
            sys.exit(g["main"](args))
    if mode == "memo-lost":   # the tool's own words, which the runner reads
        lost = "interruptions: memo channel unavailable: "
        assert not tool or lost in Path(tool).read_text(encoding="utf-8")
        print(lost + "KeyError", file=sys.stderr)
    print(json.dumps({"rows": [], "total": 0, "trust_waiting": {"acct-a": ["demo-a", "demo-b"]},
                      "partial": mode == "failures"}))
    sys.exit(4 if mode == "failures" else 0)
if name == "branches" and mode in ("fetch-report", "fetch-ok", "queue-report"):
    tool = os.environ.get("DREAM_REPOS_TOOL")
    if tool:
        g = runpy.run_path(tool, run_name="dream_repos")
        repo = Path(os.environ["DREAM_FETCH_REPO"])
        calls = []
        def git(path, *a, **kw):
            calls.append(a)
            rc = int(mode == "fetch-report" and a == ("fetch", "-q", "--prune", "origin"))
            return subprocess.CompletedProcess([], rc, "", "fixture fetch error" if rc else "")
        with mock.patch.dict(g["main"].__globals__, {"PROJECTS": repo.parent, "git": git,
                             "queue_reader": lambda: (None, "fixture queue unavailable" if mode == "queue-report" else None),
                             "autofinish_groups": lambda _: []}), \
             mock.patch.object(g["common"], "repos_json", return_value=repo / "fixture.json"), \
             mock.patch.object(g["common"], "read_registry", return_value=({"repos": {repo.name: {}}}, False)), \
             mock.patch.object(g["branches"], "open_prs", return_value={}), \
             mock.patch.object(g["branches"], "survey", return_value=([], [], [])), \
             mock.patch.object(g["branches"], "report", return_value="kept branch evidence"), \
             mock.patch.object(sys, "argv", ["repos", *args]):
            assert g["main"]() is None   # the existing CLI succeeds even when fetch failed
        assert calls.count(("fetch", "-q", "--prune", "origin")) == 1, calls
        sys.exit(0)
    print("fetched 0 of 1 clone(s) in 0.0 s, 1 failed, up to 8 at a time" if mode == "fetch-report"
          else "fetched 1 of 1 clone(s) in 0.0 s, up to 8 at a time")
    print("kept branch evidence")
    if mode == "queue-report":
        print("parked branches may be missing above: fixture queue unavailable")
    sys.exit(0)
if name == "github" and mode.startswith("policy-"):
    tool = os.environ.get("DREAM_REPOS_TOOL")
    if tool:
        g = runpy.run_path(tool, run_name="dream_github")
        repos = {"demo-app": {"github": "org/demo"}} if mode != "policy-none" else {"demo-app": {}}
        if mode in ("policy-zero-unread", "policy-plan-exempt", "policy-empty-exempt"):
            repos["demo-app"]["knowledge"] = True   # reported, never counted: repos exits 0 over the unread row
        if mode == "policy-read-fail":
            repos["other-app"] = {"github": "org/other"}
        def api(method, path, **kw):
            assert method == "GET", (method, path)
            if path == "/repos/org/demo":
                return 200, dict(g["MERGE_POLICY"], default_branch="main",
                                 **({} if mode in ("policy-zero-unread", "policy-plan-exempt", "policy-empty-exempt") else {"allow_squash_merge": True}))
            if path == "/repos/org/other":
                return 503, {}
            if path == "/repos/org/demo/collaborators/acct-m/permission":
                return (503, {}) if mode == "policy-collab-fail" else ((404, {}) if mode == "policy-collab-absent"
                                                                       else (200, {"permission": "write"}))
            if path == "/repos/org/demo/invitations":
                return (503, {}) if mode == "policy-collab-fail" else (200, [])
            prefix = "/repos/org/demo/contents/"
            if path.startswith(prefix):
                file = path[len(prefix):].split("?", 1)[0]
                if file == g["common"].CHECK_YML and mode == "policy-check-fail":
                    return 503, {}
                if file == g["common"].CHECK_YML and mode == "policy-check-absent":
                    return 404, {}
                files = {g["common"].AUTOMERGE_YML: "automerge fixture",
                         g["common"].REPO_SETTINGS: json.dumps({"allow_auto_merge": True}),
                         g["common"].MAIN_PROTECTION: json.dumps({"required_status_checks": {"contexts": ["check"]}}),
                         g["common"].CHECK_YML: "jobs:\n  check:\n    runs-on: ubuntu-latest\n"}
                if mode == "policy-plan-in-place":
                    files[".claude/workflow.json"] = json.dumps({"in_place": ["docs/**"]})
                text = files.get(file)
                return ((200, {"encoding": "base64", "content": base64.b64encode(text.encode()).decode()})
                        if text is not None else (404, {}))
            if path == "/repos/org/demo/labels/hold":
                return 200, {}
            if path == "/repos/org/demo/branches/main" and mode in ("policy-empty-repo", "policy-empty-exempt"):
                return 404, {}
            if path == "/repos/org/demo/branches/main" and mode == "policy-hazard-weak-token":
                return 200, {"protected": True, "protection": {"enabled": True}}
            assert path == "/repos/org/demo/branches/main/protection", path
            if mode in ("policy-plan", "policy-plan-automerge", "policy-plan-exempt", "policy-plan-in-place"):
                return 403, {"message": "Upgrade to GitHub Pro or make this repository public to enable this feature."}
            if mode == "policy-refused":
                return 403, {"message": "Resource not accessible by personal access token"}
            if mode == "policy-hazard":
                return 200, {"required_pull_request_reviews": {}}
            if mode in ("policy-hazard-weak-token", "policy-zero-unread", "policy-empty-repo", "policy-empty-exempt"):
                return (503 if mode == "policy-zero-unread" else 404), {}
            return 200, {"required_status_checks": {"contexts": ["check"]}}
        class Reader:
            status = 404
            def __call__(self, path):
                self.status = 503 if mode == "policy-contents-fail" and path == g["common"].AUTOMERGE_YML else 404
                return None
        contents_reader = g["common"].contents_reader
        def reader(*a):
            return contents_reader(*a) if mode in ("policy-check-fail", "policy-check-absent", "policy-ci-drift",
                    "policy-hazard", "policy-hazard-weak-token", "policy-plan-automerge",
                    "policy-plan-in-place") else Reader()
        with mock.patch.dict(g["main"].__globals__, {"load": lambda: repos,
                             "MACHINE_HOSTS": ["buildbox"] if mode.startswith("policy-collab-") else [],
                             "machine_account": lambda: "acct-m", "clones_here": lambda *a: True}), \
             mock.patch.object(g["common"], "token", return_value="stub"), \
             mock.patch.object(g["common"], "api", side_effect=api), \
             mock.patch.object(g["common"], "contents_reader", side_effect=reader), \
             mock.patch.object(sys, "argv", ["repos", *args]):
            try:
                g["main"]()
            except SystemExit as result:
                assert result.code == int(mode not in ("policy-zero-unread", "policy-plan-exempt", "policy-empty-exempt",
                                                       "policy-none")), result.code
                sys.exit(result.code)   # real policy drift and unreadable reports both exit 1
        raise AssertionError("repos --github did not return its policy verdict")
    line = "  demo-app         DIFFERS: allow_squash_merge=True — repos --github --apply"
    if mode in ("policy-check-fail", "policy-check-absent"):
        line += " · ci settings NOT set: no check.yml on main: protection and allow_auto_merge not applicable"
    elif mode == "policy-ci-drift":
        line += " · ci settings DIFFER: allow_auto_merge=None — repos --github --apply"
    elif mode in ("policy-hazard", "policy-hazard-weak-token"):
        why = "main requires no check" if mode == "policy-hazard" else "main unprotected"
        line += (" · ci settings HAZARD: main requires no check while automerge.yml is on main — a ready claude/* PR "
                 "launches unchecked; label open ones `hold` · DIFFER: " + why + " — repos --github --apply"
                 + ("" if mode == "policy-hazard" else " · main protected (its rules need an admin token to read)"))
    elif mode in ("policy-plan", "policy-plan-automerge", "policy-refused"):
        if mode == "policy-plan-automerge":
            line += " · ci settings DIFFER: protection unreadable (HTTP 403) — repos --github --apply"
        line += (" · main protection refused (HTTP 403: " + ("Resource not accessible by personal access token"
                 if mode == "policy-refused" else "Upgrade to GitHub Pro or make this repository public to enable this feature.")
                 + ") — the pre-push guard is its only protection")
    elif mode == "policy-empty-repo":
        line += " · main not found on GitHub (HTTP 404) — nothing to protect"
    elif mode in ("policy-zero-unread", "policy-plan-exempt", "policy-empty-exempt"):
        print("  demo-app         ok — rebase only, delete on merge · main %s — knowledge repo, D2: not applied"
              % {"policy-zero-unread": "protection unread (HTTP 503)", "policy-empty-exempt": "not found on GitHub"}
              .get(mode, "protection unread (HTTP 403)"))
        sys.exit(0)
    elif mode == "policy-plan-in-place":
        line += (" · ci settings DIFFER: protection unreadable (HTTP 403) — repos --github --apply"
                 " · main protection unread (HTTP 403) — writes main in place (workflow.json in_place): not applied")
    elif mode == "policy-none":
        sys.exit(0)
    elif mode in ("policy-collab-fail", "policy-collab-absent"):
        line += " · acct-m has no push — repos --github --apply invites it"
    print(line + (" · ci automerge.yml unread (HTTP 503)" if mode == "policy-contents-fail" else ""))
    if mode == "policy-read-fail":
        print("  other-app        unreadable (HTTP 503)")
    sys.exit(1)
print("  demo-app         ok — rebase only, delete on merge" if name == "github" else name + " report")
PY
chmod +x "$T/dream-reader"
cat > "$T/dream-session" <<'PY'
#!/usr/bin/env python3
import json, os, subprocess
from pathlib import Path
where = subprocess.run([os.environ["DREAM_RUNNER"], "where"], capture_output=True, text=True, check=True, timeout=10)
prefix = dict(line.split(" ", 1) for line in where.stdout.splitlines())["dream-reads"]
assert prefix == os.environ["WEEKLY_DREAM_READS"]
for name in ("knowledge-numbers", "interruptions", "branches", "github"):
    text = Path(prefix + "-" + name + ".txt").read_text()
    assert text.strip(), name
    if name == "interruptions" and os.environ["DREAM_MODE"] == "summary":
        data = json.loads(text)
        assert data["rows"] == [] and data["total"] == 0
        assert sum(len(v) for v in data["trust_waiting"].values()) == 2
with open(os.environ["DREAM_CALLS"], "a") as f:
    f.write("dream\n")
PY
chmod +x "$T/dream-session"
dreamnight() {
  local read_cap=10
  # one cap serves all four readers: long enough for a loaded runner to start the three that answer at once
  case "$1" in knowledge-numbers|interruptions|branches|github) read_cap=5 ;; esac
  rm -f "$lg" "$T/dream-calls"
  AURORA_SECTIONS=dream WEEKLY_TEND=true WEEKLY_PROBES=true WEEKLY_CLAUDE="$T/dream-session" \
    WEEKLY_KNOWLEDGE_NUMBERS="$T/dream-reader" WEEKLY_INTERRUPTIONS="$T/dream-reader" WEEKLY_DREAM_REPOS="$T/dream-reader" \
    WEEKLY_DREAM_READ_CAP=$read_cap WEEKLY_CAP_GRACE=0 DREAM_CALLS="$T/dream-calls" DREAM_MODE="$1" DREAM_RUNNER="$W" "$W" aurora "$V" >/dev/null 2>&1
}
dreamnight failures
check "$(tr '\n' ' ' < "$T/dream-calls")" "knowledge-numbers interruptions branches github dream " "  each read runs before the dream, even after failures"
check "$(grep -c '^FAILED dream-' "$lg")" 3 "  empty success, partial timeout and failed fetch each log FAILED"
if [ -n "$DREAM_INTERRUPTION_TOOL" ]; then
  python3 - "$T/logs/$day-dream-interruptions.txt" <<'PY'
import json, pathlib, sys
text = pathlib.Path(sys.argv[1]).read_text()
data = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
assert data["partial"] and data["timed_out"] and len(data["rows"]) == data["total"] == 3, data
assert "FAILED dream-interruptions" in text, text
PY
  check $? 0 "  actual formatter's partial summary and rows survive with their failure marker"
else
  echo "  skip: interruptions formatter is not installed; the JSON stand-in still checks its arguments"
fi
dreamnight memo-lost
check "$(grep -c '^FAILED dream-interruptions' "$lg") $(grep -c "^FAILED dream-interruptions $day: the D-item channel" "$T/logs/$day-dream-interruptions.txt") $(tail -1 "$T/dream-calls")" \
  "1 1 dream" "  a D-item channel that crashed at exit 0 is a failed read, never a count of 0"
grep -q '"total": 0' "$T/logs/$day-dream-interruptions.txt"; check $? 0 "    and what it did read is kept"
dreamnight summary
check "$(tail -1 "$T/dream-calls") $(grep -c '^FAILED dream-' "$lg")" "dream 0" "  waiting trust dialogs survive an empty row list and reach the session"
for mode in fetch-report fetch-ok queue-report; do
  dreamnight "$mode"
  if [ "$mode" = fetch-ok ]; then want=0; else want=1; fi
  check "$(grep -c '^FAILED dream-branches' "$lg") $(tail -1 "$T/dream-calls")" "$want dream" "  $mode: zero-exit partial reports fail and later reads still run"
  check "$(grep -c 'FAILED dream-branches' "$T/logs/$day-dream-branches.txt")" "$want" "    incomplete branch evidence retains a failure marker"
  check "$(grep -c 'kept branch evidence' "$T/logs/$day-dream-branches.txt")" 1 "    branch evidence retained"
done
for mode in policy-drift policy-ci-drift policy-read-fail policy-contents-fail policy-check-fail policy-check-absent \
            policy-collab-fail policy-collab-absent policy-collab-ok policy-plan policy-plan-automerge policy-refused \
            policy-hazard policy-hazard-weak-token policy-zero-unread policy-plan-exempt policy-plan-in-place policy-empty-repo \
            policy-empty-exempt policy-none; do
  dreamnight "$mode"
  case "$mode" in policy-drift|policy-ci-drift|policy-collab-ok|policy-plan|policy-plan-automerge|policy-hazard|policy-plan-exempt|policy-plan-in-place|policy-empty-repo|policy-empty-exempt|policy-none) want=0 ;; *) want=1 ;; esac
  check "$(grep -c '^FAILED dream-github' "$lg") $(tail -1 "$T/dream-calls")" "$want dream" "  $mode: complete drift is evidence; failed reads still fail and the dream runs"
  case "$mode" in policy-zero-unread) row='main protection unread (HTTP 503)' ;; policy-plan-exempt) row='main protection unread (HTTP 403)' ;;
    policy-empty-exempt) row='main not found on GitHub — knowledge repo' ;; policy-none) row='nothing to check' ;; *) row='DIFFERS: allow_squash_merge=True' ;; esac
  check "$(grep -cF "$row" "$T/logs/$day-dream-github.txt")" 1 "    policy evidence retained for its P-item"
  check "$(grep -c 'no complete reading' "$T/logs/$day-dream-github.txt")" "$want" "    completeness marker agrees with read status"
done
for reader in knowledge-numbers interruptions branches github; do
  printf 'STALE\n' > "$T/logs/$day-dream-$reader.txt"
  dreamnight "$reader"
  check "$(grep -c "^FAILED dream-$reader $day: timed out after 5 s" "$T/logs/$day-dream-$reader.txt") $(grep -c 'before timeout' "$T/logs/$day-dream-$reader.txt") $(grep -c STALE "$T/logs/$day-dream-$reader.txt")" "1 1 0" "  $reader has its own time bound, keeps what it had printed and overwrites stale output"
  check "$(tail -1 "$T/dream-calls") $(grep -c '^FAILED dream-' "$lg")" "dream 1" "    the next read and dream still run"
done
caps() { rm -f "$lg"; AURORA_SECTIONS=dream WEEKLY_CLAUDE=true "$W" aurora "$V" >/dev/null 2>&1; sed -nE 's/^== dream-([a-z-]+) at .*\(cap ([0-9]+)s\)$/\1=\2/p' "$lg" | tr '\n' ' '; }
check "$(caps)" "knowledge-numbers=300 interruptions=900 branches=300 github=300 " "  interruptions, the slow one, has the longer cap"
python3 - "$D/bin/embark-memo" "$T/quoted-failure" <<'PY'
import importlib.machinery, importlib.util, pathlib, sys
l = importlib.machinery.SourceFileLoader("em_reads", sys.argv[1])
em = importlib.util.module_from_spec(importlib.util.spec_from_loader("em_reads", l)); l.exec_module(em)
logs = pathlib.Path(sys.argv[2]); logs.mkdir()
(logs / "n.log").write_text("FAILED dream-github 2000-01-02: bounded read exit 1 (report: x)\n")
quote = "`FAILED dream-github 2000-01-02: exit 1, empty output or an unread input; no complete reading.`"
rows = em.failed_lines(logs, ["n.log"], [("dreams/x.md", quote)])
assert [r[:2] for r in rows] == [("dream-github", "2000-01-02")], rows
for step, owner in (("dream-knowledge-numbers", "plumb"), ("dream-interruptions", "plumb"),
                    ("dream-branches", "wharf"), ("dream-github", "wharf")):
    assert "The step is %s's" % owner in em.failed_item(1, step, "2000-01-02", "w", "n.log", []), step
PY
check $? 0 "  the embark memo names a failed read once, and the module that owns its tool"
printf '#!/bin/sh\necho "  FAIL render   1 shown as text"\nexit 1\n' > "$T/probes-fail"; chmod +x "$T/probes-fail"
rm -f "$lg"; CLAUDE_CODE_SESSION_ID=typed REGATTA_BUILD_AGENT= CODEX_THREAD_ID= CODEX_SESSION_ID= AGY_SESSION_ID= ANTIGRAVITY_CONVERSATION_ID= GEMINI_SESSION_ID= \
  SESSIONPIPE_LAUNCHED_BY=codex:stale AURORA_SECTIONS=dream WEEKLY_CLAUDE="echo \"\$SESSIONPIPE_LAUNCHED_BY|\$CLAUDE_CODE_SESSION_ID\" > '$T/by'" "$W" aurora "$V" >/dev/null 2>&1
check "$(cat "$T/by" 2>/dev/null)" "claude-code:typed|" "  a typed run's launcher is the session that typed it, never that session's own launcher"
rm -f "$lg"; env -u CLAUDE_CODE_SESSION_ID -u CODEX_THREAD_ID -u CODEX_SESSION_ID -u AGY_SESSION_ID -u ANTIGRAVITY_CONVERSATION_ID -u GEMINI_SESSION_ID \
  SESSIONPIPE_LAUNCHED_BY=codex:stale AURORA_SECTIONS=dream WEEKLY_CLAUDE="echo \"\${SESSIONPIPE_LAUNCHED_BY-none}\" > '$T/by'" "$W" aurora "$V" >/dev/null 2>&1
check "$(cat "$T/by" 2>/dev/null)" "none" "  and with no session around it (launchd), no launcher"
rm -f "$lg"; AURORA_SECTIONS=dream WEEKLY_CLAUDE=true WEEKLY_PROBES="$T/probes-fail" "$W" aurora "$V" >/dev/null 2>&1
grep -q "^FAILED probes $day: bin/evolve probes exit 1 — render   1 shown as text$" "$lg"; check $? 0 "  a broken stage: one FAILED probes line, naming it"
grep -q '^LAUNCHED' "$lg"; check $? 0 "    and the night goes on"
rm -f "$lg"; AURORA_SECTIONS=dream WEEKLY_CLAUDE=true WEEKLY_PROBES= "$W" aurora "$V" >/dev/null 2>&1
grep -q '^probes: every stage holds$' "$lg"; check $? 0 "  the real probes, on evolve's fixture: every stage holds"
grep -q '^  ok   board_fresh no published board configured$' "$lg"; check $? 0 "    and no published board configured here"
cat > "$T/published-reader" <<'PY'
import json, sys, time
assert sys.argv[1:] == ["board", "--published"]
print(json.dumps(dict(configured=True, at=time.time() - 3 * 3600, role="primary")))
PY
rm -f "$lg"; AURORA_SECTIONS=dream WEEKLY_CLAUDE=true WEEKLY_PROBES= EVOLVE_HELM="$T/published-reader" "$W" aurora "$V" >/dev/null 2>&1
grep -q "^FAILED probes $day: bin/evolve probes exit 1 — board_fresh the board was last published 3.0 h ago, at least 180 min$" "$lg"
check $? 0 "  a board stopped for three hours gives the night's FAILED probes line"
printf '#!/bin/sh\nfor i in 1 2 3 4 5; do echo "  FAIL link     $i.md: dead"; done\nexit 1\n' > "$T/probes-many"; chmod +x "$T/probes-many"
rm -f "$lg"; AURORA_SECTIONS=dream WEEKLY_CLAUDE=true WEEKLY_PROBES="$T/probes-many" "$W" aurora "$V" >/dev/null 2>&1
grep -q "^FAILED probes $day: bin/evolve probes exit 1 — link     1.md: dead;link     2.md: dead;link     3.md: dead; and 2 more$" "$lg"; check $? 0 "  more than three broken stages: the rest counted"
printf '#!/bin/sh\necho "evolve probes: could not finish (Boom)"\nexit 2\n' > "$T/probes-many"
rm -f "$lg"; AURORA_SECTIONS=dream WEEKLY_CLAUDE=true WEEKLY_PROBES="$T/probes-many" "$W" aurora "$V" >/dev/null 2>&1
grep -q "^FAILED probes $day: bin/evolve probes exit 2 — evolve probes: could not finish (Boom)$" "$lg"; check $? 0 "  a run that did not finish: its last line says why"
mkdir -p "$T/argnight/bin"; cp "$W" "$T/argnight/bin/weekly-run"
printf '#!/bin/sh\nprintf "evolve got: %%s\\n" "$*"\n' > "$T/argnight/bin/evolve"; chmod +x "$T/argnight/bin/evolve"
pargs() { rm -f "$lg"; REGATTA_HOME="$R" AURORA_SECTIONS=dream WEEKLY_CLAUDE=true WEEKLY_PROBES= "$T/argnight/bin/weekly-run" aurora "$V" >/dev/null 2>&1; sed -n 's/^evolve got: \(probes.*\)/\1/p' "$lg"; }
check "$(pargs)" "probes --board --limit 10" "  the night probes the real docs and the board, ten at most"
check "$(WEEKLY_ANY_HOST=1 pargs)" "probes" "  under WEEKLY_ANY_HOST (a test, a by-hand rehearsal): evolve's fixture alone"
check "$("$W" aurora "$V" --dry-run | grep -c "the published board$") $(WEEKLY_ANY_HOST=1 "$W" aurora "$V" --dry-run | grep -c 'probes, on its own fixture$')" "1 1" "  and the dry run says which"
rm -f "$lg"
AURORA_SECTIONS=dream WEEKLY_CLAUDE=true "$W" aurora "$V"
check "$(grep -c '^LAUNCHED' "$lg")" 1 "  a second run that day finds the first one's dream on main"

echo "charts in the records' own checkout (coding-scope S7): its worktree, a PR held for /embark"
RC="$T/records"; mkdir -p "$RC/docs"; git -C "$RC" init -q -b main
printf '# map\n\nmode: dry\n' > "$RC/docs/README.md"; printf '.claude/worktrees/\n' > "$RC/.gitignore"
git -C "$RC" add -A && git -C "$RC" -c user.name=t -c user.email=t@example.invalid commit -qm map
git init -q --bare "$T/rc-origin.git" && git -C "$RC" remote add origin "$T/rc-origin.git"
printf '%s\n' "$RC" > "$(cfg_own atlas/records)"
printf '#!/bin/sh\necho "$*" > "%s/pr-args"\necho "${STUB_PR_URL:-https://github.com/o/rc/pull/9}"\n' "$T" > "$T/prstub"; chmod +x "$T/prstub"
rm -f "$lg"
AURORA_SECTIONS=charts WEEKLY_PR="$T/prstub" WEEKLY_CLAUDE="pwd -P > '$T/charts-cwd'; echo chart > docs/x.md; echo 'P-items: none' > '$T/logs/charts-$day.md'" "$W" aurora "$V" >/dev/null 2>&1
check "$(cat "$T/charts-cwd" 2>/dev/null)" "$RC/.claude/worktrees/charts-$day" "the session starts in the worktree weekly-run opened"
check "$(tail -1 "$lg")" "DRY https://github.com/o/rc/pull/9" "  the log ends DRY <url>"
check "$(git -C "$T/rc-origin.git" log -1 --format=%s "claude/$host/$day-charts-$day" 2>/dev/null)" "Charts: $day — dry run" "  committed and pushed on the host's branch"
check "$(cat "$T/pr-args" 2>/dev/null)" "ready --hold --title Aurora charts $day — dry run --body-file $T/logs/charts-$day.md" "  readied labelled hold, so the repo's own landing waits for /embark"
check "$(git -C "$L" worktree list | grep -c charts)" 0 "  the layer gets no worktree"
git -C "$RC" worktree remove --force "$RC/.claude/worktrees/charts-$day"; rm -f "$lg" "$T/charts-cwd"
d0=$(posts "Aurora's charts dry run")
STUB_PR_URL=https://github.com/o/rc/pull/10 AURORA_SECTIONS=charts WEEKLY_PR="$T/prstub" WEEKLY_CLAUDE="pwd -P > '$T/charts-cwd'" "$W" aurora "$V" >/dev/null 2>&1
check "$(cat "$T/charts-cwd" 2>/dev/null)" "$RC/.claude/worktrees/charts-$day" "  the day's branch left without its worktree: reopened on it, never a FAILED night"
check "$(posts "Aurora's charts dry run") $(posts 'https://github.com/o/rc/pull/10')" "$((d0 + 1)) 1" "  the successful rebuild still posts its new link"
git -C "$RC" worktree remove --force "$RC/.claude/worktrees/charts-$day"; git -C "$RC" branch -q -D "claude/$host/$day-charts-$day"
git -C "$T/rc-origin.git" branch -q -D "claude/$host/$day-charts-$day"
PF="$RC/.claude/worktrees/charts-$day"; mkdir -p "$PF"; echo stray > "$PF/x.md"; m0=$(git -C "$RC" rev-parse main)
rm -f "$lg"; AURORA_SECTIONS=charts WEEKLY_PR="$T/prstub" WEEKLY_CLAUDE="touch '$T/charts-ran-plain'" "$W" aurora "$V" >/dev/null 2>&1
check "$(grep -c "^FAILED charts $day: weekly-run could not open a charts worktree in $RC" "$lg")$([ -e "$T/charts-ran-plain" ] && echo ran)$([ "$(git -C "$RC" rev-parse main)" = "$m0" ] && echo same)" "1same" "  a charts-<day> folder that is no worktree: one FAILED line, no session, the checkout's main untouched"
rm -r "$PF"
printf '# map\n\nmode: live\n'> "$RC/docs/README.md"; git -C "$RC" -c user.name=t -c user.email=t@example.invalid commit -qam live
rm -f "$lg"; p0=$(posts "Aurora's charts PR waits for /embark"); d0=$(posts "Aurora's charts dry run")
AURORA_SECTIONS=charts WEEKLY_PR="$T/prstub" WEEKLY_CLAUDE="echo chart > docs/x.md; echo 'P-items: none' > '$T/logs/charts-$day.md'" "$W" aurora "$V" >/dev/null 2>&1
check "$(tail -1 "$lg")" "HELD https://github.com/o/rc/pull/9" "  a live map: the same PR road, its log line HELD <url>, never DRY"
check "$(git -C "$T/rc-origin.git" log -1 --format=%s "claude/$host/$day-charts-$day" 2>/dev/null)" "Charts: $day" "    its commit and title say no dry run"
check "$(cat "$T/pr-args" 2>/dev/null)" "ready --hold --title Aurora charts $day --body-file $T/logs/charts-$day.md" "    still readied labelled hold"
check "$(posts "Aurora's charts PR waits for /embark")$(posts "Aurora's charts dry run")" "$((p0 + 1))$d0" "    one bulletin line, naming no dry run"
NG="$T/records-nogit"; mkdir -p "$NG/docs"; printf '# map\n\nmode: dry\n' > "$NG/docs/README.md"; printf '%s\n' "$NG" > "$(cfg_own atlas/records)"
rm -f "$lg"; AURORA_SECTIONS=charts WEEKLY_PR="$T/prstub" WEEKLY_CLAUDE="touch '$T/charts-ran'" "$W" aurora "$V" >/dev/null 2>&1
check "$(grep -c "^FAILED charts $day: weekly-run could not open a charts worktree in $NG" "$lg")$(grep -c 'left no worktree' "$lg")$([ -e "$T/charts-ran" ] && echo ran)" "10" "  no worktree opens (no repo there): one FAILED line saying so, no session, never \"the run left no worktree\""
rm "$(cfg_own atlas/records)"

echo "branches: a quiet report still carries the previous set-aside list"
printf '#!/bin/sh\nprintf "nothing to classify\\n"\n' > "$T/quiet-classify"
printf '#!/bin/sh\necho called >> "%s"\n' "$T/branches-called" > "$T/branches-session"
chmod +x "$T/quiet-classify" "$T/branches-session"
brun() { AURORA_SECTIONS=branches WEEKLY_TEND=true WEEKLY_CLASSIFY="$T/quiet-classify" \
  WEEKLY_COMMIT=true WEEKLY_CLAUDE="$T/branches-session" "$W" aurora "$V" >/dev/null 2>&1; }
check "$(python3 "$D/bin/embark-memo" --vault "$V" --set-aside-count)" 0 "  no earlier branches file: no set-aside rows"
brun
check "$([ -f "$T/branches-called" ] && cat "$T/branches-called")" "" "  an empty report and no earlier list: no session"
cat > "$V/dreams/2000-01-01-branches.md" <<'MD'
## Set aside — archive would refuse
- demo · `claude/laptop/2000-01-01-old` — C6 abandoned: set aside — archive would refuse
MD
git -C "$V" add dreams/2000-01-01-branches.md && git -C "$V" commit -qm "Earlier set-aside list"
rm "$V/dreams/2000-01-01-branches.md"
check "$(python3 "$D/bin/embark-memo" --vault "$V" --set-aside-count)" 1 "  the earlier list is read on main even when the checkout lacks it"
brun
check "$(cat "$T/branches-called")" called "  a quiet report with an earlier set-aside list still starts the section"
# Only a committed newer list can settle the older one.
printf '## Set aside — archive would refuse\n- none\n' > "$V/dreams/2000-01-02-branches.md"
printf '## Set aside — archive would refuse\n- future branch\n' > "$V/dreams/9999-01-01-branches.md"
check "$(python3 "$D/bin/embark-memo" --vault "$V" --set-aside-count)" 1 "  a newer uncommitted empty list cannot hide the retained list on main"
git -C "$V" update-ref refs/remotes/origin/main main
git -C "$V" add dreams/2000-01-02-branches.md dreams/9999-01-01-branches.md && git -C "$V" commit -qm "Newer empty list"
check "$(python3 "$D/bin/embark-memo" --vault "$V" --set-aside-count)" 1 "  origin/main supplies both the file names and their content, without mixing local main"
git -C "$V" update-ref refs/remotes/origin/main main
check "$(python3 "$D/bin/embark-memo" --vault "$V" --set-aside-count)" 0 "  the newest committed empty list settles the older list; future checkout files are ignored"
rm "$V/dreams/2000-01-02-branches.md" "$V/dreams/9999-01-01-branches.md"
git -C "$V" update-ref -d refs/remotes/origin/main
# An unborn repo has no committed ref, so its checkout is the fallback.
mkdir -p "$T/unborn/dreams"; git -C "$T/unborn" init -q -b main
git -C "$V" show main:dreams/2000-01-01-branches.md > "$T/unborn/dreams/2000-01-01-branches.md"
check "$(python3 "$D/bin/embark-memo" --vault "$T/unborn" --set-aside-count)" 1 "  with no committed ref, the checkout remains usable"
mkdir -p "$T/variants/dreams"; git -C "$T/variants" init -q -b main
cat > "$T/variants/dreams/2000-01-01-branches.md" <<'EOF'
## P — one per branch
P1. demo · `claude/h/2000-01-01-quoted` — C3 carried: in `claude/h/x`, open; set aside — archive would refuse
    per classify, wrapped onto a second line
    ➤ Answer: pick up
P2. demo · `claude/h/2000-01-01-asked` — C6 abandoned: old work
    ➤ Answer: set aside — archive would refuse

## Set aside — archive would refuse
- (none)
- Nothing else set aside this week
- demo · `claude/h/2000-01-01-row` — C6 abandoned: x — set aside — archive would refuse
  - demo · `claude/h/2000-01-01-row` — a sub-bullet of facts
EOF
check "$(python3 "$D/bin/embark-memo" --vault "$T/variants" --set-aside-count)" 2 "  only template rows and set-aside answers count; a quoted fact, a note and a sub-bullet do not"
mkdir -p "$T/count-errors/dreams"; git -C "$T/count-errors" init -q -b main
cp "$T/unborn/dreams/2000-01-01-branches.md" "$T/count-errors/dreams/"
git -C "$T/count-errors" add -A && git -C "$T/count-errors" commit -qm "Retained list"
printf '## Set aside — archive would refuse\n- none\n' > "$T/count-errors/dreams/2000-01-02-branches.md"
count_errors=$(python3 - "$D/bin/embark-memo" "$T/count-errors" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, subprocess, sys
from unittest import mock
loader = importlib.machinery.SourceFileLoader("memo_count_errors", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader)); loader.exec_module(m)
real_run = subprocess.run
for operation, failure in ((None, None), ("rev-parse", "timeout"), ("rev-parse", "error"),
                           ("ls-tree", "timeout"), ("show", "timeout"),
                           ("ls-tree", "error"), ("show", "error")):
    def run(argv, **kwargs):
        if argv[0] == "git" and argv[3] == operation:
            if failure == "timeout":
                raise subprocess.TimeoutExpired(argv, 60)
            return subprocess.CompletedProcess(argv, 128, "", "fixture failure")
        return real_run(argv, **kwargs)
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(m.subprocess, "run", run), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = m.main(["--vault", sys.argv[2], "--set-aside-count"])
    if operation is None:
        print("control", rc == 0, out.getvalue() == "1\n")
    else:
        print(operation, failure, rc != 0, out.getvalue() == "", "cannot count set-aside" in err.getvalue())
out, err = io.StringIO(), io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
    rc = m.main(["--vault", sys.argv[2] + "-missing", "--set-aside-count"])
print("missing-vault", rc != 0, out.getvalue() == "", "cannot count set-aside" in err.getvalue())
PY
)
check "$count_errors" "control True True
rev-parse timeout True True True
rev-parse error True True True
ls-tree timeout True True True
show timeout True True True
ls-tree error True True True
show error True True True
missing-vault True True True" "  failed ref lookups, listings and reads report errors without falling back to the checkout"

echo "the trim section (self-tuning S5): plumb's trim, zero tokens, last"
# A tuned repo of the suite's own (the key names it, so the checkout's own trim/ is never run), and a
# stand-in trim that logs each call and exits as STUB_TRIM_<verb> says.
# where the core puts things under the suite's config: its projects folder (the fence keys a repo by it), its log dir
core() { python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.$1)" "$R/modules/regatta/hooks"; }
TR="$(core PROJECTS)/harbor"; mkdir -p "$TR/trim" && git -C "$TR" init -q && echo '[]' > "$T/no-prs.json"
printf '{"vertical": "coding", "repo": "harbor", "since": "2026-10-01", "sources": {"prs": "%s"}, "jobs": {"builder": {"incumbent": "opus:high"}}}\n' "$T/no-prs.json" > "$TR/trim/coding.json"
echo "$TR" > "$(cfg_own aurora/trim-repos)"
cat > "$T/stub-trim" <<STUB
#!/usr/bin/env bash
echo "\$*" >> "$T/trim-calls"
case "\$1" in collect) rc=\${STUB_TRIM_COLLECT:-0} ;; report) rc=\${STUB_TRIM_REPORT:-0} ;; verdict) rc=\${STUB_TRIM_VERDICT:-0} ;; advise) rc=\${STUB_TRIM_ADVISE:-0} ;; *) rc=0 ;; esac
case "\$1" in
  collect) cat "$T/logs/aurora-trim-tried" > "$T/trim-stamp-at-start" 2>/dev/null || true
           [ -n "\${STUB_TRIM_SLEEP:-}" ] && sleep "\$STUB_TRIM_SLEEP"
           [ "\$rc" = 3 ] && [ -n "\${STUB_TRIM_TORN:-}" ] && { echo "trim collect: refused — the repo registry cannot be read (a torn write?): nothing collected, nothing written" >&2; exit 3; }
           [ "\$rc" = 3 ] && { echo "trim collect: refused — scope vault is confidential: its rows never leave it" >&2; exit 3; }
           [ "\$rc" = 4 ] && { echo "trim collect: could not tell — GitHub did not answer the PR search (status 502)" >&2; exit 4; }
           echo "trim collect: 0 rows ({})" ;;
  verdict) if [ "\$rc" = 3 ]; then echo "trim verdict: wrote $T/verdict.json — refused — floor breached by 1 outcome(s): harbor#5"
           else echo "trim verdict: wrote $T/verdict.json — builder sonnet:high no move"; fi ;;
  advise)  [ "\$rc" = 3 ] && { echo "trim advise: refused — scope vault is confidential: its rows never leave it" >&2; exit 3; }
           [ -n "\${STUB_TRIM_QUIET:-}" ] && { printf '%s\n' "## Advice (0 of at most the night's max)" "" "> trim: no dial to move; trim advise says why"; exit 0; }
           printf '%s\n' "# trim advise — coding" "" "## Advice (1 of at most the night's max)" "" "1. **align** · x" "" \
             "> trim: align build-review-rounds — reads 2 where the owner set it" ;;
esac
exit "\$rc"
STUB
chmod +x "$T/stub-trim"
# the plan's trim line is due only where trim is installed: the stand-in counts as installed
sun() { AURORA_TODAY=2026-10-18 AURORA_HOUR=21 WEEKLY_TRIM="$T/stub-trim" "$W" aurora "$V" --dry-run; }
out=$(sun)
echo "$out" | grep -qE '^  7 trim +due .*in 1 repo\(s\), no session'; check $? 0 "a Sunday night: trim due, last (seventh), in the one tuned repo"
echo "$out" | grep -q '^NOTE aurora/trim-repos'; check $? 1 "  a configured repo with a vertical needs no empty-list note"
echo "$T/elsewhere" > "$(cfg_own aurora/trim-repos)"
out=$(sun)
echo "$out" | grep -qE '^  7 trim +not due '; check $? 0 "  no repo with a vertical file: not due"
echo "$out" | grep -q '^NOTE aurora/trim-repos names no repo with trim/<vertical>.json'; check $? 0 "  the empty effective list is named in the dry run"
printf '\357\273\277%s\r\n' "$TR" > "$(cfg_own aurora/trim-repos)"
out=$(sun)
echo "$out" | grep -qE '^  7 trim +due .*in 1 repo\(s\)'; check $? 0 "  the key read as the core reads it: a BOM and CRLF still name the repo"
: > "$(cfg_own aurora/trim-repos)"
out=$(sun)
echo "$out" | grep -qE '^  7 trim +not due '; check $? 0 "  the key written empty: no repo, never the default"
echo "$out" | grep -q '^NOTE aurora/trim-repos is empty: no repo is tuned; framework overhead will not refresh'; check $? 0 "  an explicit empty key cannot be a silent no-op"
rm -f "$(cfg_own aurora/trim-repos)"
# the default is the core checkout's own trim/, which the public twin never gets: a copy of the suite's holding one
WT="$T/withtrim"; mkdir -p "$WT/modules" "$WT/trim"; cp -R "$R/modules/regatta" "$R/modules/aurora" "$WT/modules/"
cp "$TR/trim/coding.json" "$WT/trim/"
out=$(AURORA_TODAY=2026-10-18 AURORA_HOUR=21 WEEKLY_TRIM="$T/stub-trim" "$WT/modules/aurora/bin/weekly-run" aurora "$V" --dry-run)
echo "$out" | grep -q '^NOTE aurora/trim-repos is absent: using the core checkout default'; check $? 0 "  the absent key explains its default"
rm_own "$WT"
mkdir "$(cfg_own aurora/trim-repos)"
out=$(sun)
echo "$out" | grep -q '^NOTE aurora/trim-repos cannot be read (.*): no repo is tuned; framework overhead will not refresh'; check $? 0 "  an unreadable key is named in the dry run"
rmdir "$(cfg_own aurora/trim-repos)"
echo "$TR" > "$(cfg_own aurora/trim-repos)"
echo "$day" > "$T/logs/aurora-trim-tried"
out=$(AURORA_TODAY="$day" AURORA_HOUR=21 WEEKLY_TRIM="$T/stub-trim" "$W" aurora "$V" --dry-run)
echo "$out" | grep -qE '^  7 trim +not due '; check $? 0 "  tried this week: not due again"
rm -f "$T/logs/aurora-trim-tried"
# without plumb (a copy of the core and aurora alone, as on a stranger's install): never due, the plan says why
NP="$T/notrim"; mkdir -p "$NP/modules"; cp -R "$R/modules/regatta" "$R/modules/aurora" "$NP/modules/"
out=$(AURORA_TODAY=2026-10-18 AURORA_HOUR=21 "$NP/modules/aurora/bin/weekly-run" aurora "$V" --dry-run)
echo "$out" | grep -qE "^  7 trim +not due +plumb's trim is not installed"; check $? 0 "  plumb's trim not installed: not due, though a repo is tuned"
rm -f "$(cfg_own aurora/trim-repos)"
out=$(AURORA_TODAY=2026-10-18 AURORA_HOUR=21 "$NP/modules/aurora/bin/weekly-run" aurora "$V" --dry-run)
echo "$out" | grep -q '^NOTE aurora/trim-repos'; check $? 1 "    and emits no trim-repos note when trim itself is not installed"
out=$(AURORA_TODAY=2026-10-18 AURORA_HOUR=21 WEEKLY_TRIM="$T/stub-trim" "$NP/modules/aurora/bin/weekly-run" aurora "$V" --dry-run)
check "$(echo "$out" | grep -c '^NOTE aurora/trim-repos')" 1 "  absent key on a checkout with no trim/<vertical>.json: one single note"
echo "$out" | grep -q '^NOTE aurora/trim-repos is absent and the core checkout has no trim/<vertical>.json: no repo is tuned; framework overhead will not refresh'; check $? 0 "    naming both the absent key and the missing vertical"
echo "$TR" > "$(cfg_own aurora/trim-repos)"
rm_own "$NP"

# asks (evolve S1): plumb's asks run, the sixth step, last but trim; due once a week, after the dream, no session
cat > "$T/stub-asks" <<'STUB'
#!/usr/bin/env bash
echo "$*" >> "$STUB_ASKS_CALLS"
[ -n "${STUB_ASKS_RC:-}" ] && { echo "asks: boom"; exit "$STUB_ASKS_RC"; }
echo "asks: 9 new owner prompts (1 machine, 0 confidential sessions not opened), 2 improvement asks in 2 session-themes, labelled by model; gate \$0.10"
STUB
chmod +x "$T/stub-asks"
export STUB_ASKS_CALLS="$T/asks-calls"
rm -f "$T/logs/aurora-asks-tried"
out=$(AURORA_TODAY=2026-10-18 AURORA_HOUR=21 WEEKLY_ASKS="$T/stub-asks" "$W" aurora "$V" --dry-run)
echo "$out" | grep -qE '^  6 asks +due .*no session'; check $? 0 "asks: a Sunday night, due, sixth (after the dream, before trim)"
echo "$day" > "$T/logs/aurora-asks-tried"
out=$(AURORA_TODAY="$day" AURORA_HOUR=21 WEEKLY_ASKS="$T/stub-asks" "$W" aurora "$V" --dry-run)
echo "$out" | grep -qE '^  6 asks +not due '; check $? 0 "  tried this week: not due again"
rm -f "$T/logs/aurora-asks-tried"
NA="$T/noasks"; mkdir -p "$NA/modules"; cp -R "$R/modules/regatta" "$R/modules/aurora" "$NA/modules/"
out=$(AURORA_TODAY=2026-10-18 AURORA_HOUR=21 "$NA/modules/aurora/bin/weekly-run" aurora "$V" --dry-run)
echo "$out" | grep -qE "^  6 asks +not due +plumb's asks is not installed"; check $? 0 "  plumb's asks not installed: not due, the plan says why"
rm_own "$NA"
asksnight() { rm -f "$lg" "$T/asks-calls"; AURORA_SECTIONS="asks dream" WEEKLY_ASKS="$T/stub-asks" WEEKLY_CLAUDE=true "$W" aurora "$V"; }
a0=$(posts "asks step failed")
asksnight; check $? 0 "a night with asks: exit 0"
check "$(cat "$T/asks-calls")" "run" "  asks run, nothing else"
grep -q "^ASKS $day: asks: 9 new owner prompts" "$lg"; check $? 0 "  its summary line in the log"
check "$(cat "$T/logs/aurora-asks-tried")" "$day" "  its attempt recorded"
awk '/^== dream in /{d=NR} /^== asks at /{a=NR} END{exit !(d && a && d < a)}' "$lg" < /dev/null; check $? 0 "  after the dream's session"
STUB_ASKS_RC=3 asksnight; check $? 0 "a crash (exit 3): the night still exits 0"
grep -q "^FAILED asks $day: asks run exit 3: asks: boom$" "$lg"; check $? 0 "  one FAILED line naming the exit and the last line"
check "$(posts "asks step failed")" "$((a0 + 1))" "  one bulletin post"

trimnight() { rm -f "$lg" "$T/trim-calls" "$T/logs/aurora-trim-tried"; AURORA_SECTIONS="trim dream" WEEKLY_TRIM="$T/stub-trim" WEEKLY_CLAUDE=true "$W" aurora "$V"; }
p0=$(posts "trim step failed")
trimnight; check $? 0 "a night with trim: exit 0"
check "$(cut -d' ' -f1 "$T/trim-calls" | tr '\n' ' ')" "collect report verdict advise " "  collect, then report, then verdict, then advise"
check "$(grep -c -- "--repo $TR --vertical coding --night" "$T/trim-calls")" 4 "  each over the tuned repo's vertical, on the night's ledger"
grep -qE -- "^advise .*--night --write --timeout [0-9]+$" "$T/trim-calls"; check $? 0 "  the advice filed (--write), bounded by what is left of the cap"
grep -q "^ADVISE harbor coding $day: trim: align build-review-rounds — reads 2 where the owner set it$" "$lg"; check $? 0 "  its owner line in the log, for embark-memo"
grep -qE -- "^collect .*--night --timeout [0-9]+$" "$T/trim-calls"; check $? 0 "  the collect is bounded by what is left of the step's cap, not trim's own default"
grep -q -- "^report .*--write" "$T/trim-calls" && grep -q -- "^verdict .*--write" "$T/trim-calls"; check $? 0 "  report and verdict written (--write)"
grep -q "^TRIM harbor coding $day: builder sonnet:high no move$" "$lg"; check $? 0 "  the verdict's state in the log"
check "$(cat "$T/trim-stamp-at-start")" "" "  no success stamp before collect starts"
check "$(cat "$T/logs/aurora-trim-tried")" "$day" "  its success recorded"
awk '/^== dream in /{d=NR} /^== trim at /{t=NR} /^LAUNCHED .*dreams/{l=NR} END{exit !(d && t && l && d < t && t < l)}' "$lg" < /dev/null; check $? 0 "  after the dream's session, before its proof, which still lands"
STUB_TRIM_COLLECT=3 trimnight; check $? 0 "a refusal (exit 3): the night still exits 0"
check "$(cut -d' ' -f1 "$T/trim-calls" | tr '\n' ' ')" "collect " "  nothing reported or judged after it"
grep -q "^REFUSED trim harbor coding $day: trim's fence (a confidential scope's repo)$" "$lg"; check $? 0 "  one REFUSED line naming the repo with its fence suffix"
check "$(grep -c '^FAILED trim' "$lg")$(posts "trim step failed")" "0$p0" "  never a FAILED line, never a bulletin post"
check "$(cat "$T/logs/aurora-trim-tried")" "$day" "  a deliberate fence no-op completes the week"
grep -q "^LAUNCHED .*dreams/$day.md" "$lg"; check $? 0 "  and the dream still runs"
STUB_TRIM_VERDICT=3 trimnight
grep -q "^TRIM harbor coding $day: refused — floor breached" "$lg" && ! grep -q '^FAILED trim' "$lg"; check $? 0 "the verdict's own exit 3 (a floor breach) is its state, refused kept, not a failure"
check "$(cat "$T/logs/aurora-trim-tried")" "$day" "  a filed floor breach completes the week"
! grep -q "vault is confidential" <(grep '^REFUSED trim' "$lg"); check $? 0 "  a REFUSED line names the repo, never trim's words or the scope"
STUB_TRIM_ADVISE=3 trimnight
grep -q "^REFUSED trim harbor coding $day: trim's fence (a confidential scope's repo)$" "$lg" && ! grep -q '^FAILED trim\|^ADVISE' "$lg" \
  && ! grep -q 'is confidential' "$lg"; check $? 0 "advise refused (exit 3, a scope turned confidential after the fence check): REFUSED naming repo, never trim's words, no ADVISE line"
STUB_TRIM_QUIET=1 trimnight
! grep -q '^ADVISE' "$lg" && ! grep -q '^FAILED trim' "$lg"; check $? 0 "a night with no line to take: no ADVISE line for the memo"
STUB_TRIM_COLLECT=4 trimnight
grep -q "^FAILED trim $day: trim collect in harbor (coding) exit 4: .*GitHub did not answer" "$lg"; check $? 0 "could not tell (exit 4): the step fails, saying why"
check "$(posts "trim step failed")" "$((p0 + 1))" "  and posts one bulletin line (so the refusal's none above is a real none)"
grep -q "^LAUNCHED .*dreams/$day.md" "$lg"; check $? 0 "  and the dream still runs"
check "$([ -e "$T/logs/aurora-trim-tried" ] && echo stamped || echo due)" due "  failed collect leaves no success stamp"
out=$(AURORA_TODAY=2026-10-19 AURORA_HOUR=21 WEEKLY_TRIM="$T/stub-trim" "$W" aurora "$V" --dry-run)
echo "$out" | grep -qE '^  7 trim +due '; check $? 0 "  the following night still plans trim"
trimnight
check "$(cat "$T/logs/aurora-trim-tried")" "$day" "  a successful retry records completion"
# A later vertical succeeding must not hide the earlier one's failure.
cp "$TR/trim/coding.json" "$TR/trim/later.json"
cat > "$T/mixed-trim" <<STUB
#!/usr/bin/env bash
case "\$*" in *"--vertical coding"*) exit 4 ;; esac
exec "$T/stub-trim" "\$@"
STUB
chmod +x "$T/mixed-trim"
rm -f "$T/logs/aurora-trim-tried" "$T/trim-calls"
AURORA_SECTIONS=trim WEEKLY_TRIM="$T/mixed-trim" "$W" aurora "$V"
check "$([ -e "$T/logs/aurora-trim-tried" ] && echo stamped || echo due)" due "  a later successful vertical cannot stamp over a failed one"
grep -q -- '^advise .*--vertical later ' "$T/trim-calls"; check $? 0 "  the later vertical still completes"
# Both fail in one night: two failures, a line each; the same night again adds none. trim's words hold the bulletin's separator.
printf '#!/bin/sh\necho "could not tell · stand-in"; exit 4\n' > "$T/both-trim"; chmod +x "$T/both-trim"
sedi '/trim step failed/d' "$V/bulletin.md"
for again in "two verticals failing in one night: a line each, a quoted separator and all" "  the same night again: no more lines"; do
  AURORA_SECTIONS=trim WEEKLY_TRIM="$T/both-trim" "$W" aurora "$V"
  check "$(posts "trim step failed") $(posts "aurora trim in harbor (coding) $day: .*could not tell - stand-in") $(posts "aurora trim in harbor (later) $day: .*could not tell - stand-in")" "2 1 1" "$again"
done
rm -f "$TR/trim/later.json"
# advise runs after a failed verdict: two failures of one vertical, a line each.
sedi '/trim step failed/d' "$V/bulletin.md"
for again in "a verdict and then its advice failing: a line each" "  the same night again: no more lines"; do
  STUB_TRIM_VERDICT=1 STUB_TRIM_ADVISE=1 trimnight
  check "$(posts "trim step failed") $(posts "aurora trim in harbor (coding) $day: trim verdict ") $(posts "aurora trim in harbor (coding) advise $day: trim advise ")" "2 1 1" "$again"
done
for verb in REPORT VERDICT ADVISE; do
  case "$verb" in REPORT) STUB_TRIM_REPORT=1 trimnight ;; VERDICT) STUB_TRIM_VERDICT=1 trimnight ;; ADVISE) STUB_TRIM_ADVISE=1 trimnight ;; esac
  check "$([ -e "$T/logs/aurora-trim-tried" ] && echo stamped || echo due)" due "  $verb failed: no success stamp"
done
# A failed new week preserves the last completed week's stamp.
echo 2026-10-11 > "$T/logs/aurora-trim-tried"
AURORA_SECTIONS=trim STUB_TRIM_COLLECT=4 WEEKLY_TRIM="$T/stub-trim" "$W" aurora "$V"
check "$(cat "$T/logs/aurora-trim-tried")" 2026-10-11 "  an older completion stamp survives a failed new night"
: > "$(cfg_own aurora/trim-repos)"
trimnight
check "$(cat "$T/logs/aurora-trim-tried")" "$day" "  an explicitly empty repo list deliberately completes the week"
printf '%s\n' "$TR" > "$(cfg_own aurora/trim-repos)"

# A torn registry is not the fence: every repo would refuse. Said as torn, failed and posted, the step stopped.
echo '{"repos": {"harbor": ' > "$T/torn-repos.json"
sedi '/trim step failed/d' "$V/bulletin.md"
CLAUDE_REPOS_JSON="$T/torn-repos.json" WEEKLY_ANY_HOST=1 STUB_TRIM_COLLECT=3 trimnight; check $? 0 "a registry torn past the host rule: the night still exits 0"
grep -q "^FAILED trim $day: the repo registry cannot be read (a torn write?)" "$lg" && ! grep -q '^REFUSED trim' "$lg"; check $? 0 "  FAILED, said as torn, never the fence's REFUSED"
check "$(posts "trim step failed")" 1 "  one bulletin line"
check "$([ -e "$T/logs/aurora-trim-tried" ] && echo stamped || echo due)" due "  a torn registry leaves trim due"
STUB_TRIM_COLLECT=3 STUB_TRIM_TORN=1 trimnight
grep -q "^FAILED trim $day: the repo registry cannot be read" "$lg"; check $? 0 "  trim's own word for it counts too (torn while it read, whole again after)"
check "$(posts "trim step failed")" 1 "  a second trim failure tonight adds no line"
# The cap: trim's calls share WEEKLY_CAP, so a stalled GitHub page fails the step, never holds the night.
t0=$SECONDS
WEEKLY_CAP=3 WEEKLY_CAP_GRACE=1 STUB_TRIM_SLEEP=60 trimnight; check $? 0 "a collect that hangs: the night exits 0"
check "$([ $((SECONDS - t0)) -lt 30 ] && echo bounded || echo "$((SECONDS - t0)) s")" bounded "  killed at the cap, not after the stall"
grep -q "^FAILED trim $day: trim collect in harbor (coding) killed at the step's .*cap (WEEKLY_CAP)" "$lg"; check $? 0 "  FAILED, naming the cap"
check "$([ -e "$T/logs/aurora-trim-tried" ] && echo stamped || echo due)" due "  a capped collect leaves trim due"
check "$(cut -d' ' -f1 "$T/trim-calls" | tr '\n' ' ')" "collect " "  nothing reported or judged after it"
grep -q "^LAUNCHED .*dreams/$day.md" "$lg"; check $? 0 "  and the dream still lands"
# A dropped repo's verdict leaves the daily report: renamed verdict.retired.json; a tuned one stays.
NV="$(core LOG_DIR)/$(core 'host_name()')/trim"
mkdir -p "$NV/gone/coding" "$NV/harbor/coding"
echo '{"key": "gone", "repo": "/x/gone", "vertical": "coding", "at": "2026-10-01T00:00", "refused": []}' > "$NV/gone/coding/verdict.json"
echo '{"key": "harbor", "repo": "/x/harbor", "vertical": "other", "at": "2026-10-01T00:00", "refused": []}' > "$NV/harbor/coding/old.json"
python3 -c 'import json, sys; json.dump({"key": sys.argv[1], "repo": sys.argv[2], "vertical": "coding", "refused": []}, open(sys.argv[3], "w"))' \
  "$(core "repo_key('$TR')")" "$TR" "$NV/harbor/coding/verdict.json"
mkdir "$(cfg_own aurora/trim-repos.d)" && mv "$(cfg_own aurora/trim-repos)" "$(cfg_own aurora/trim-repos.keep)" \
  && mv "$(cfg_own aurora/trim-repos.d)" "$(cfg_own aurora/trim-repos)"
trimnight
check "$(ls "$NV/gone/coding" | tr '\n' ' ')" "verdict.json " "an unreadable key (a folder here): no repo tuned, and nothing retired"
check "$([ -e "$T/logs/aurora-trim-tried" ] && echo stamped || echo due)" due "  an unreadable repo list is no deliberate no-op"
rmdir "$(cfg_own aurora/trim-repos)"; mv "$(cfg_own aurora/trim-repos.keep)" "$(cfg_own aurora/trim-repos)"
trimnight
check "$(ls "$NV/gone/coding" | tr '\n' ' ')" "verdict.retired.json " "a verdict of a repo the night no longer tunes: retired"
check "$(ls "$NV/harbor/coding" | tr '\n' ' ')" "old.json verdict.json " "  the tuned repo's verdict kept"
grep -q "^RETIRED trim $day: 1 verdict(s) of a repo or vertical the night no longer tunes" "$lg" && ! grep -q "^RETIRED.*gone" "$lg"; check $? 0 "  one RETIRED line, counting, naming no repo"
# The vertical as trim names it: a file whose own "vertical" differs from its name keeps that night's verdict.
cp "$TR/trim/coding.json" "$T/coding.json.keep"
python3 -c 'import json, sys; json.dump({"vertical": "code"}, open(sys.argv[1], "w"))' "$TR/trim/coding.json"
mkdir -p "$NV/harbor/code"
python3 -c 'import json, sys; json.dump({"key": sys.argv[1], "repo": sys.argv[2], "vertical": "code", "refused": []}, open(sys.argv[3], "w"))' \
  "$(core "repo_key('$TR')")" "$TR" "$NV/harbor/code/verdict.json"
trimnight
check "$(ls "$NV/harbor/code" | tr '\n' ' ')" "verdict.json " "  a vertical file naming its own vertical: its verdict kept"
cp "$T/coding.json.keep" "$TR/trim/coding.json"
# A listed repo not there tonight (an unmounted disk): nothing retired.
printf '%s\n%s\n' "$TR" "$T/unmounted" > "$(cfg_own aurora/trim-repos)"
rm -f "$NV/gone/coding/verdict.retired.json"; echo '{"key": "gone", "vertical": "coding"}' > "$NV/gone/coding/verdict.json"
trimnight
check "$(ls "$NV/gone/coding" | tr '\n' ' ')" "verdict.json " "  a listed repo missing tonight: nothing retired"
check "$([ -e "$T/logs/aurora-trim-tried" ] && echo stamped || echo due)" due "  a partial repo list leaves trim due"
printf '%s\n' "$TR" > "$(cfg_own aurora/trim-repos)"
rm_own "$NV/gone" "$NV/harbor"
# A dotfile in trim/ (an AppleDouble copy) is no vertical: a repo holding only one is not tuned.
DR="$T/dotrepo"; mkdir -p "$DR/trim"; echo '{}' > "$DR/trim/._web.json"
printf '%s\n' "$DR" > "$(cfg_own aurora/trim-repos)"
out=$(sun)
echo "$out" | grep -qE '^  7 trim +not due '; check $? 0 "  a repo whose only vertical file is a dotfile: not due"
printf '%s\n' "$TR" > "$(cfg_own aurora/trim-repos)"; rm_own "$DR"
# Another Mac's push: each Mac collects a day after it ends (about 00:10). A Sunday night waits until 00:30
# for every host's collect after Sunday; a host whose files were all written before then is not in.
# WEEKLY_CLOCK, WEEKLY_SLEEP.
FH="$(core LOG_DIR)/far/calls"; mkdir -p "$FH"
echo day > "$FH/2026-10-24.csv"; echo day > "$FH/2026-10-25.csv"
touch -t 202610250010 "$FH/2026-10-24.csv"; touch -t 202610251800 "$FH/2026-10-25.csv"
cat > "$T/rec-sleep" <<STUB
#!/usr/bin/env bash
echo "\$1" >> "$T/slept"
[ -n "\${LANDS:-}" ] && touch -t 202610260010 "$FH/2026-10-25.csv"
true
STUB
chmod +x "$T/rec-sleep"
rm -f "$T/slept"; LANDS=1 WEEKLY_CLOCK=2026-10-25T22:00:00 WEEKLY_SLEEP="$T/rec-sleep" trimnight
check "$(cat "$T/slept" 2>/dev/null)" 9000 "a Sunday at 22:00 with a host's Sunday file collected before midnight: waits until 00:30"
grep -q "^== trim waits 150 min, until 00:30: 1 host(s)' day file of 2026-10-25 not in yet" "$lg" && ! grep -q '^NOTE trim' "$lg"; check $? 0 "  says so; the file landed meanwhile: no note"
awk '/^== trim waits/{w=NR} /^== dream in /{d=NR} END{exit !(d && w && d < w)}' "$lg" < /dev/null; check $? 0 "  the wait after the dream's session: nothing before it waits"
check "$(head -1 "$T/trim-calls" | cut -d' ' -f1)" collect "  then trim runs"
touch -t 202610251800 "$FH/2026-10-25.csv"
rm -f "$T/slept"; WEEKLY_CLOCK=2026-10-25T22:00:00 WEEKLY_SLEEP="$T/rec-sleep" trimnight
grep -q "^NOTE trim $day: 1 host(s)' day file of 2026-10-25 not in at " "$lg" && ! grep -q "far" <(grep '^NOTE trim' "$lg"); check $? 0 "  still short at 00:30: one NOTE, naming no host, and trim runs"
check "$(cut -d' ' -f1 "$T/trim-calls" | tr '\n' ' ')" "collect report verdict advise " "  the whole step all the same"
rm -f "$T/slept"; WEEKLY_CLOCK=2026-10-26T00:10:00 WEEKLY_SLEEP="$T/rec-sleep" trimnight
check "$(cat "$T/slept" 2>/dev/null)" 1200 "  past midnight, before 00:30: waits the rest"
touch -t 202610260010 "$FH/2026-10-25.csv"
rm -f "$T/slept"; WEEKLY_CLOCK=2026-10-25T22:00:00 WEEKLY_SLEEP="$T/rec-sleep" trimnight
check "$(cat "$T/slept" 2>/dev/null)$(grep -c '^== trim waits' "$lg")" 0 "every host's file in already: no wait"
rm -f "$T/slept"; WEEKLY_CLOCK=2026-10-25T15:00:00 WEEKLY_SLEEP="$T/rec-sleep" trimnight
check "$(cat "$T/slept" 2>/dev/null)$(grep -c '^== trim waits' "$lg")" 0 "a hand run on a Sunday afternoon: no wait (the last Sunday is the target)"
# A host idle on Sunday has no Sunday file: its collect after midnight rewrote Saturday's, so it is in.
rm -f "$FH/2026-10-25.csv"; touch -t 202610260010 "$FH/2026-10-24.csv"
rm -f "$T/slept"; WEEKLY_CLOCK=2026-10-25T22:00:00 WEEKLY_SLEEP="$T/rec-sleep" trimnight
check "$(cat "$T/slept" 2>/dev/null)$(grep -c '^== trim waits' "$lg")" 0 "  a host with no calls on Sunday, collected after it: no wait"
# A catch-up night (the Mac slept through Sunday) judges the week's Sunday, not yesterday.
touch -t 202610251800 "$FH/2026-10-24.csv"
check "$(WEEKLY_CLOCK=2026-10-27T21:00:00 python3 -c "$(sed -n "/^TRIM_PY='/,/^'$/p" "$W" | sed '1s/^TRIM_PY=.//;$d')" "$R/modules/regatta/hooks" wait)" "2026-10-25 0 1" "  a Tuesday catch-up: the target is Sunday, the short host counted, no wait"
rm_own "$(dirname "$FH")"

echo "  the real trim, through the night (no stand-in): the ledger outside the repo, the fence held"
if [ -f "$R/modules/plumb/bin/trim" ]; then
rm -f "$lg"; NT="$(core LOG_DIR)/$(core 'host_name()')/trim"; ND="$NT/harbor/coding"
AURORA_SECTIONS=trim CLAUDE_REPOS_JSON="$T/no-repos.json" TRIM_NOW=2026-10-20T00:00:00Z "$W" aurora "$V"; check $? 0 "a night with trim alone: exit 0, no session"
[ -s "$ND/verdict.json" ] && ls "$ND"/report-*.md >/dev/null 2>&1; check $? 0 "  the report and the verdict filed in the core's log dir, this host's folder"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["repo"], d["vertical"], d["refused"])' "$ND/verdict.json" 2>&1)" "$TR coding []" "  the verdict names its repo, for the reader's fence"
check "$(ls "$TR" | tr '\n' ' ')" "trim " "  nothing written in the tuned repo"
grep -q "^TRIM harbor coding $day: no challenger on record$" "$lg"; check $? 0 "  its state in the log"
rm -rf "$NT"; rm -f "$lg"
echo '{"repos": {"harbor": {}}, "scopes": {"vault": {"repos": ["harbor"], "confidential": true}}}' > "$T/conf-repos.json"
AURORA_SECTIONS=trim CLAUDE_REPOS_JSON="$T/conf-repos.json" "$W" aurora "$V"; check $? 0 "a confidential scope's repo: the night exits 0"
grep -q "^REFUSED trim harbor coding $day: trim's fence" "$lg"; check $? 0 "  REFUSED by trim's own fence, naming the repo"
check "$([ -e "$NT" ] && echo written || echo none)" "none" "  nothing collected, nothing written"
# the trim step's own lines name harbor in REFUSED alone and never collect or mention the scope
check "$(awk '/^== trim at /{t=1; next} /^== trim waits /{next} /^== /{t=0} t' "$lg" | grep -v '^REFUSED trim ' | grep "harbor")" "" "  a scope that rotates (no rotation key), which trim would collect nameless: the night never collects it"
echo '{"repos": {"harbor": {}}, "scopes": {"vault": {"repos": ["harbor"], "confidential": true, "rotation": false}}}' > "$T/conf-repos.json"
rm -f "$lg"; AURORA_SECTIONS=trim CLAUDE_REPOS_JSON="$T/conf-repos.json" "$W" aurora "$V"
grep -q "^REFUSED trim harbor coding $day: trim's fence" "$lg" && [ ! -e "$NT" ]; check $? 0 "  one with rotation: false: refused the same"
# the key names the repo by a link in the projects folder: judged as trim judges it, resolved
ln -s "$TR" "$(core PROJECTS)/harbor-link"; echo "$(core PROJECTS)/harbor-link" > "$(cfg_own aurora/trim-repos)"
echo '{"repos": {"harbor": {}}, "scopes": {"vault": {"repos": ["harbor"], "confidential": true}}}' > "$T/conf-repos.json"
rm -f "$lg"; AURORA_SECTIONS=trim CLAUDE_REPOS_JSON="$T/conf-repos.json" "$W" aurora "$V"
grep -q "^REFUSED trim harbor coding $day: trim's fence" "$lg" && [ ! -e "$NT" ]; check $? 0 "  one the key names by a link: refused the same, naming resolved repo key, nothing collected"
check "$(awk '/^== trim at /{t=1; next} /^== trim waits /{next} /^== /{t=0} t' "$lg" | grep -v '^REFUSED trim ' | grep "harbor")" "" "    never collected or mentioned outside REFUSED"
rm -f "$(core PROJECTS)/harbor-link"; echo "$TR" > "$(cfg_own aurora/trim-repos)"
# the night's fence verb: open is 4, never 1 (python's crash code), and a core that does not load is no answer
TP=$(awk "/^TRIM_PY='/{f=1; sub(/^TRIM_PY='/, \"\")} f{ if (/^'\$/) exit; print }" "$W")
echo '{"repos": {"harbor": {}}, "scopes": {"vault": {"repos": ["harbor"], "confidential": true}}}' > "$T/conf-repos.json"
CLAUDE_REPOS_JSON="$T/conf-repos.json" python3 -c "$TP" "$R/modules/regatta/hooks" confidential "$TR"; c1=$?
echo '{"repos": {"harbor": {}}, "scopes": {"open": {"repos": ["*"]}}}' > "$T/open-repos.json"
CLAUDE_REPOS_JSON="$T/open-repos.json" python3 -c "$TP" "$R/modules/regatta/hooks" confidential "$TR"; c2=$?
python3 -c "$TP" "$T/no-core" confidential "$TR" 2>/dev/null; c3=$?
check "$c1|$c2|$c3" "0|4|2" "the fence verb: confidential 0, open 4, a core that does not load 2 (the step fails on it, never a REFUSED line)"
else echo "  skip  plumb's trim is not in this checkout (the public twin, until trim S8)"; fi
rm -f "$(cfg_own aurora/trim-repos)" "$T/logs/aurora-trim-tried" "$lg"

echo "the unattended skills' commands are on weekly-run's allowlist"
# What /aurora and its sections run unattended: `<regatta> <tool>`, `<module>/bin/<tool>`, the
# where call. /embark is the owner's sitting, interactive: not checked.
allow=$(sed -n 's/^for t in \(.*\); do$/\1/p' "$W")
missing=""
# One read is a vendor pass's alone (evolve-scope.md: Antigravity and Codex, whose runs weekly-run does not start), so it is
# taken out here by its whole spelling and stays off Claude's list; any other sextant verb still counts as missing.
for c in $(cat "$D"/skills/aurora/SKILL.md "$D"/skills/aurora/sections/*.md | sed 's/<regatta> sextant north-star show --json//g' \
           | grep -oE '<regatta> [a-z][a-z.-]*( (step|parse|show))?' | sed 's/^<regatta> //; s/ /_/' | sort -u); do
  t=${c/_/ }
  case " $allow " in *" $t "*|*" \"$t\" "*) ;; *) missing="$missing $t" ;; esac
done
check "${missing:-none}" "none" "every <regatta> tool the unattended sections call"
for c in $(cat "$D"/skills/aurora/SKILL.md "$D"/skills/aurora/sections/*.md | grep -oE '<module>/bin/[a-z-]+' | sort -u); do
  grep -qF "Bash(\$MOD/bin/${c#<module>/bin/}:*)" "$W" || missing="$missing $c"
done
check "${missing:-none}" "none" "every <module>/bin tool"
grep -qF '"Bash($sb/../../bin/weekly-run where)"' "$W"; check $? 0 "the where call as a skill writes it"
grep -qF '*/../../bin/weekly-run' "$W"; check $? 1 "  pinned to the skill dirs, never a wildcard"
grep -qF '"Bash(*regatta pr ready*)" "Bash(*regatta pr merge*)"' "$W"; check $? 0 "the core's pr ready/merge form denied"
grep -qE '"\$\{cl\[@\]\}" -p .*--permission-mode auto .*--disallowedTools' "$W"; check $? 0 "claude runs in auto mode with a deny list"

echo "Sextant's step 2c: the queue's verbs and dispatch at the reset, nothing wider (the Sounding's S7)"
# The stand-in writes the two lists weekly-run hands claude (WEEKLY_ALLOWED / WEEKLY_DENIED, one per line).
lists() { printf 'printf "%%s\\n" "$WEEKLY_ALLOWED" > %s; printf "%%s\\n" "$WEEKLY_DENIED" > %s' "$T/$1-allow" "$T/$1-deny"; }
WEEKLY_CLAUDE="$(lists sx)" "$W" sextant "$L" >/dev/null 2>&1
AURORA_SECTIONS=dream WEEKLY_CLAUDE="$(lists au)" "$W" aurora "$V" >/dev/null 2>&1
# the rules judged without the checkout's own path: a worktree named after a verb (`…-dispatch-…`) is no writer
# (sextant's schedule.sh does the same)
for f in sx-allow sx-deny au-allow au-deny; do sed -i.bak "s#$R/##g" "$T/$f" && rm -f "$T/$f.bak"; done
for s in reset reset+30 reset+60; do
  check "$(grep -cxE "Bash\(.*(/bin/dispatch|regatta dispatch) \* --at ${s/+/\\+} --if-room\)" "$T/sx-allow")" 2 "sextant: dispatch allowed as \`dispatch * --at $s --if-room\`, the core's form and the layer's"
done
check "$(grep 'dispatch' "$T/sx-allow" | grep -vE 'dispatch \* --at reset(\+30|\+60)? --if-room\)$')" "" "  and in no other shape: the tail literal, --if-room required, never dispatch:* (R5)"
check "$(grep -cxE 'Bash\(.*(/bin/pickup|regatta pickup) seed \* --no-start\)' "$T/sx-allow")" 2 "pickup seed allowed only ending --no-start, the core's form and the layer's (R1)"
check "$(grep 'pickup' "$T/sx-allow" | grep -vE 'pickup (seed \* --no-start|show:\*)\)$')" "" "  and in no other shape (seed without --no-start starts the run at once)"
check "$(grep -E -- '--(yolo|start|launch|allow|undeny|force)' "$T/sx-allow" | grep -v -- '--no-start)$')" "" "  no allow rule names --yolo, --start, --undeny or their kin"
for f in '*soundings add*' '*dispatch*--yolo*' '*dispatch*--start*' '*dispatch*--launch*' '*dispatch*--undeny*' '*dispatch*--allow*' '*dispatch*--force*' \
         '*dispatch*--account*' '*dispatch*--note*' '*dispatch*--background*' '*dispatch*--end*' '*pickup*--start*' '*pickup*--launch*' '*pickup*--force*'; do
  grep -qxF "Bash($f)" "$T/sx-deny"; check $? 0 "  denied: $f"
done
grep -q '^export WEEKLY_RUN="\$job"$' "$W"; check $? 0 "the job exports WEEKLY_RUN, which soundings' two refusals read (R2), never CLAUDE_UNATTENDED"
check "$(grep -c 'CLAUDE_UNATTENDED=' "$W")" 0 "  weekly-run sets no CLAUDE_UNATTENDED"
for v in next list brief mark refresh admit; do grep -qF "soundings $v:*)" "$T/sx-allow"; check $? 0 "  allowed: soundings $v"; done
check "$(grep -E 'soundings (add|\*)|soundings:' "$T/sx-allow")" "" "  never soundings add, nor soundings:*"
grep -qF 'sextant portfolio:*)' "$T/sx-allow"; check $? 0 "  allowed: sextant portfolio (Evolve S6)"
check "$(grep -E 'sextant (north-star|\*)|sextant:' "$T/sx-allow")" "" "  never sextant north-star init, nor sextant:*"
grep -qF 'keel lint:*)' "$T/sx-allow"; check $? 0 "  allowed: keel lint"
grep -qF 'redactions list:*)' "$T/sx-allow"; check $? 0 "  allowed: redactions list (step 2b's pending count, idea-redaction E5)"
check "$(grep 'redactions' "$T/sx-allow" | grep -vE 'redactions list:\*\)$')" "" "  and no other redactions verb, nor redactions:*"
check "$(grep -c 'redactions' "$T/au-allow")" 0 "  aurora's run gets none"
check "$(grep -cE 'dispatch|soundings|pickup seed|keel lint|sextant portfolio' "$T/au-allow")" 0 "aurora's run gets none of them"
check "$(grep -cE 'sextant (north-star|\*)|sextant:' "$T/au-allow")" 0 "  nor sextant north-star: the read evolve-scope.md names is a vendor pass's"
check "$(grep -c 'dispatch' "$T/au-deny")" 0 "  nor the sextant's deny lines"

echo "/sextant's commands against the sextant job's lists (moved from the overlay's suite with B13)"
# What sextant's skill types (`<regatta> <tool> …`) matched against the lists the rehearsal above read,
# the way a permission rule reads: `X:*` a prefix, else `*` any run of characters. A model of Claude
# Code's matcher, not the matcher itself; the text checks above pin the lists. Under `auto`, `ask` means
# the classifier decides; what refuses is a deny rule and dispatch's and pickup's own WEEKLY_RUN guards.
perm() {  # perm <command> [au|sx] → allow | deny | ask by that job's lists (sx: the sextant's), deny first as Claude Code orders them
  python3 - "$T/${2:-sx}-allow" "$T/${2:-sx}-deny" "$1" "$R/" <<'PY'
import re, sys
def rules(f):
    return [l[5:-1] for l in open(f).read().splitlines() if l.startswith("Bash(") and l.endswith(")")]
def hit(rule, cmd):
    if rule.endswith(":*"):
        return cmd == rule[:-2] or cmd.startswith(rule[:-2] + " ")
    return re.fullmatch(".*".join(map(re.escape, rule.split("*"))), cmd, flags=re.S) is not None
allow, deny, cmd = rules(sys.argv[1]), rules(sys.argv[2]), sys.argv[3].replace(sys.argv[4], "")
print("deny" if any(hit(r, cmd) for r in deny) else "allow" if any(hit(r, cmd) for r in allow) else "ask")
PY
}
RG=$(wh regatta); BRS=claude/h/2026-10-25-sounding-x; PJ="$HOME/projects/x"
check "$(perm "$D/bin/memory-diff memory/project/note.md rules/engineering.md" au)" allow "the dream's memory retirement comparison is allowed"
check "$(perm "$D/skills/embark/../../bin/memory-diff memory/project/note.md rules/engineering.md" au)" allow "  and from embark's skill base directory"
check "$(perm "mktemp -d" au)" allow "  with the private folder its scratch copy goes in"
check "$(perm "$RG dispatch $BRS --repo $PJ --at reset+30 --if-room")" allow "sextant 2c: the queue's dispatch, as /sextant types it, is allowed"
check "$(perm "$L/bin/dispatch $BRS --repo $PJ --at reset --if-room")" allow "  and in the layer's form"
check "$(perm "$RG dispatch $BRS --repo $PJ --at reset --if-room --yolo")" deny "  --yolo stays out (denied by name)"
check "$(perm "$RG dispatch $BRS --yolo --at reset")" deny "  --yolo before --at too"
check "$(perm "$RG dispatch --start go $PJ n --at reset")" deny "  --start stays out"
check "$(perm "$RG dispatch $BRS --at reset --undeny Bash(gh:*)")" deny "  --undeny stays out"
check "$(perm "$RG dispatch $BRS --repo $PJ")" ask "  a dispatch without --at reset is not pre-approved (no dispatch:*)"
check "$(perm "$RG dispatch $BRS --at '2026-11-01 04:00'")" ask "  nor one at a clock time"
check "$(perm "$RG dispatch $BRS --repo $PJ --at reset")" ask "  nor one without --if-room (R5)"
check "$(perm "$RG dispatch $BRS --repo $PJ --at reset --at '2026-11-01 04:00' --if-room")" ask "  nor a second --at after the slot (dispatch refuses one before it)"
check "$(perm "$RG dispatch $BRS --repo $PJ --at reset --if-room --headless")" ask "  nor anything after --if-room"
check "$(perm "$RG dispatch $BRS --repo $PJ --account claude-x --at reset --if-room")" deny "  --account stays out"
check "$(perm "$RG dispatch $BRS --repo $PJ --note hi --at reset --if-room")" deny "  --note stays out"
check "$(perm "$RG dispatch $BRS --repo $PJ --background allow --at reset --if-room")" deny "  --background stays out"
check "$(perm "$RG pickup seed sounding-x --file /tmp/b.md --repo $PJ --no-start")" allow "  pickup seed"
check "$(perm "$RG pickup seed sounding-x --file /tmp/b.md --repo $PJ")" ask "  but not without --no-start (pickup refuses it under WEEKLY_RUN, F1)"
check "$(perm "$RG pickup seed sounding-x --file /tmp/b.md --start --no-start")" deny "  --start stays out of pickup"
check "$(perm "$RG pickup seed sounding-x --file /tmp/b.md --force --no-start")" deny "  --force too"
check "$(perm "$RG pickup next")" ask "  …and no other pickup verb"
check "$(perm "$RG keel lint --strict docs/x.md")" allow "  keel lint"
check "$(perm "$RG soundings admit x --action-id 0000000000000001 --cycle 2026-W45")" allow "  soundings admit allowed (Evolve S6)"
check "$(perm "$L/bin/soundings admit x --action-id 0000000000000001 --cycle 2026-W45")" allow "  and in the layer's form"
check "$(perm "$RG sextant portfolio --candidates /tmp/c.json --out /tmp/p.json")" allow "  sextant portfolio allowed (Evolve S6)"
check "$(perm "$L/bin/sextant portfolio --candidates /tmp/c.json --out /tmp/p.json")" allow "  and in the layer's form"
check "$(perm "$RG sextant north-star init --force")" ask "  sextant north-star init not pre-approved"
check "$(perm "$RG soundings add x")" deny "  never soundings add (the owner's pick)"
check "$(perm "$RG redactions list")" allow "  redactions list allowed (step 2b)"
for v in show release done audit trial; do
  check "$(perm "$RG redactions $v x")" deny "  redactions $v denied (it prints an original, writes or calls a model: the owner's)"
done
SK="$R/modules/sextant/skills/sextant/SKILL.md"
if [ -f "$SK" ]; then
  SXM=$(python3 "$RG" has sextant)
  check "$(perm "$SXM/skills/sextant/../../libexec/sextant-run where")" allow "/sextant's where, from the module's skill dir"
  check "$(perm "$HOME/.claude/skills/sextant/../../libexec/sextant-run where")" allow "  and from a config dir's link"
  check "$(perm "$T/x/skills/sextant/../../libexec/sextant-run where")" ask "  never from another dir (pinned, as aurora's)"
  # every `<regatta> <tool> [verb]` the skill types, filled out to the shape step 2c gives it
  missing=""
  while read -r c; do
    case "$c" in
      "pickup seed") cmd="$RG pickup seed sounding-x --file /tmp/b.md --repo $PJ --no-start" ;;
      dispatch*) cmd="$RG dispatch $BRS --repo $PJ --at reset --if-room" ;;
      *) cmd="$RG $c x" ;;
    esac
    [ "$(perm "$cmd")" = allow ] || missing="$missing [$c]"
  done < <(grep -oE '<regatta> [a-z][a-z.-]*( [a-z][a-z-]*)?' "$SK" | sed 's/^<regatta> //' | sort -u)  # fenced lines too
  check "${missing:-none}" none "every <regatta> call /sextant types is allowed"
  check "$(grep -cE '~/|/bin/[a-z]' "$SK")" 0 "  and it types no path of its own (the core's CLI only)"
else
  echo "  skip  sextant's skill is not in this checkout"
fi

echo "a plain launchd environment (no REGATTA_HOME, no PATH but /usr/bin:/bin)"
# launchd passes no REGATTA_CONFIG: the config dir is the default one under HOME.
mkdir -p "$HOME/.config"; cp -R "$REGATTA_CONFIG" "$HOME/.config/regatta"
out=$(env -i HOME="$HOME" PATH=/usr/bin:/bin "$W" where); check $? 0 "where: exit 0"
check "$(echo "$out" | sed -n 's/^vault //p')" "$V" "  the vault from the config dir under HOME"
env -i HOME="$HOME" PATH=/usr/bin:/bin "$W" aurora "$V" --dry-run | grep "the night's order" >/dev/null; check $? 0 "  --dry-run plans the night"
rm_own "$HOME/.config/regatta"

echo "install.sh against a scratch launchd"
cat > "$T/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/launchctl.log"
case "\$1" in print) exit 1 ;; esac
EOF
chmod +x "$T/launchctl"
export AURORA_LAUNCH_DIR="$T/agents" AURORA_LAUNCHCTL="$T/launchctl" AURORA_LABEL=test.aurora
touch "$(cfg_own regatta/overlay)"
out=$(sh "$D/install.sh" --schedule 2>&1); check $? 1 "--schedule beside an overlay: refused"
echo "$out" | grep -q "schedules the night itself"; check $? 0 "  and says why"
check "$(ls "$T/agents" 2>/dev/null | wc -l | tr -d ' ')" 0 "  no plist written"
rm "$(cfg_own regatta/overlay)"
echo host-a > "$(cfg_own aurora/host)"
out=$(sh "$D/install.sh" --schedule 2>&1); check $? 1 "--schedule on a host aurora/host does not name: refused"
echo "$out" | grep -q "not loading the job on this host — skipped: aurora does not run on $host (aurora/host names host-a"; check $? 0 "  and says why"
check "$(ls "$T/agents" 2>/dev/null | wc -l | tr -d ' ')" 0 "  no plist written"
: > "$(cfg_own aurora/host)"
out=$(sh "$D/install.sh" --schedule 2>&1); check $? 1 "--schedule with aurora/host empty: refused"
echo "$out" | grep -q "refused: aurora/host is empty"; check $? 0 "  quoting the refusal"
# A core whose rule could not tell (it crashed, or no core is found): a stub weekly-run beside a copy of the installer
mkdir -p "$T/stubmod/bin"; cp "$D/install.sh" "$T/stubmod/"
printf 'import sys\nsys.exit("boom: the core died")\n' > "$T/stubmod/regatta"; chmod +x "$T/stubmod/regatta"
printf '#!/bin/sh\n[ "$1" = where ] && { echo "vault %s"; echo "logs %s"; echo "regatta %s"; exit 0; }\nexit 1\n' "$V" "$T/logs" "$T/stubmod/regatta" > "$T/stubmod/bin/weekly-run"
chmod +x "$T/stubmod/bin/weekly-run"
out=$(sh "$T/stubmod/install.sh" --schedule 2>&1); check $? 1 "--schedule whose core crashed: refused (a probe that could not tell never passes)"
echo "$out" | grep -q "could not tell whether this host runs it (exit 1: boom: the core died)"; check $? 0 "  with its exit code and last stderr line"
printf '#!/bin/sh\n[ "$1" = where ] && { echo "vault %s"; echo "regatta MISSING"; exit 1; }\nexit 1\n' "$V" > "$T/stubmod/bin/weekly-run"
out=$(sh "$T/stubmod/install.sh" --schedule 2>&1); check $? 1 "  no core found: refused too"
echo "$out" | grep -q "the regatta core is missing"; check $? 0 "    saying so"
printf '#!/bin/sh\n[ "$1" = where ] && { echo "vault %s"; echo "regatta %s"; exit 0; }\nexit 1\n' "$T/no-such-vault" "$R/modules/regatta/bin/regatta" > "$T/stubmod/bin/weekly-run"
out=$(sh "$T/stubmod/install.sh" --schedule 2>&1); check $? 1 "  a vault that is not a folder: refused (the dry run it replaced refused it)"
echo "$out" | grep -q "the vault $T/no-such-vault is not a folder"; check $? 0 "    saying so"
# Past the rule, the job's own dry run must plan the night: a stub that dies, or prints nothing
echo "$host" > "$(cfg_own aurora/host)"
printf '#!/bin/sh\n[ "$1" = where ] && { echo "vault %s"; echo "regatta %s"; exit 0; }\necho "boom: the dry run died" >&2\nexit 1\n' "$V" "$R/modules/regatta/bin/regatta" > "$T/stubmod/bin/weekly-run"
out=$(sh "$T/stubmod/install.sh" --schedule 2>&1); check $? 1 "--schedule whose dry run crashed past the rule: refused (the AGENTS.md trap)"
echo "$out" | grep -q "its dry run planned no night (exit 1: boom: the dry run died)"; check $? 0 "  with its exit code and last stderr line"
printf '#!/bin/sh\n[ "$1" = where ] && { echo "vault %s"; echo "regatta %s"; exit 0; }\nexit 0\n' "$V" "$R/modules/regatta/bin/regatta" > "$T/stubmod/bin/weekly-run"
out=$(sh "$T/stubmod/install.sh" --schedule 2>&1); check $? 1 "  a dry run that printed nothing, exit 0: refused too"
echo "$out" | grep -q "its dry run planned no night (exit 0)"; check $? 0 "    saying so"
check "$(ls "$T/agents" 2>/dev/null | wc -l | tr -d ' ')" 0 "  no plist written"
printf '{"repos": {}, "roles": {"night": ["host-a", "%s"]}}\n' "$host" > "$ROLE_REGISTRY"
rc=0; out=$(CLAUDE_REPOS_JSON="$ROLE_REGISTRY" sh "$D/install.sh" --schedule 2>&1) || rc=$?
check "$rc $(ls "$T/agents" 2>/dev/null | wc -l | tr -d ' ')" "0 1" "--schedule on a standby of the role night: loaded, its dry run planning past the rule"
[ "$rc" = 0 ] || printf '%s\n' "$out"
sh "$D/install.sh" --remove >/dev/null 2>&1
echo "$host" > "$(cfg_own aurora/host)"
sh "$D/install.sh" --schedule >/dev/null; check $? 0 "--schedule without an overlay"
check "$(python3 -c "import plistlib,sys; p=plistlib.load(open(sys.argv[1],'rb')); print(p['ProgramArguments'][1:], p['StartCalendarInterval'])" "$T/agents/test.aurora.plist")" \
  "['aurora', '$V'] {'Hour': 21, 'Minute': 0}" "  aurora in the vault, nightly 21:00"
python3 -c "import plistlib,sys,os; p=plistlib.load(open(sys.argv[1],'rb')); a=p['ProgramArguments'][0]; sys.exit(0 if a.endswith('/modules/aurora/bin/weekly-run') and os.access(a, os.X_OK) else 1)" "$T/agents/test.aurora.plist"
check $? 0 "  running this module's weekly-run"
grep -q "^bootstrap gui/$(id -u) $T/agents/test.aurora.plist" "$T/launchctl.log"; check $? 0 "  loaded"
sh "$D/install.sh" --check > "$T/check.out"; check $? 0 "--check: exit 0"
grep -q "^schedule: *plist written but not loaded" "$T/check.out"; check $? 0 "  names the plist (the scratch launchctl loads nothing)"
grep -q "^vault $V" "$T/check.out"; check $? 0 "  and where things are"
sh "$D/install.sh" --remove >/dev/null; check "$(ls "$T/agents" | wc -l | tr -d ' ')" 0 "--remove deletes the plist"

echo; echo "embark: the sitting's memo, written by code after the sextant"
# A made-up week: a D-shaped dream (an item quoting a section, a venture item, a question), a branches
# file, a sextant entry naming a PROPOSE item, the night's FAILED line; a scratch checkout with an origin.
day=$(date +%F)
edream=$(python3 -c 'import datetime as dt, sys; d = dt.date.fromisoformat(sys.argv[1]); print((d - dt.timedelta(days=d.isoweekday() % 7)).isoformat())' "$day")
eold=$(python3 -c 'import datetime as dt, sys; d = dt.date.fromisoformat(sys.argv[1]); print((d - dt.timedelta(days=7)).isoformat())' "$edream")
EV="$T/ev"; EL="$T/el"; EG="$T/eg"; ED="$T/elogs"
mkdir -p "$EV/dreams" "$EV/ventures" "$EL/sextant" "$ED"
cat > "$EV/dreams/$edream.md" <<MD
# Dream — $edream (3 sessions)

## Do this now

Nothing.

## Numbers

| | Value (last week) |
| --- | --- |
| commits on main | 128 (208) |
| open branches | 151 (110) |

## P — proposed changes

- **D1 — P1. One rules diff** — see [the rules](../rules/x.md).
  The exact text is the subsection "D1's diff" below.
  - A — apply as written
  - B — not now

  Reversible: no

  ➤ Recommended: A

  ➤ Answer:

- **D2 — P2. The venture file catches up** — [ventures/x.md](../ventures/x.md).
  - A — apply
  - B — not now

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

### D1's diff

\`\`\`diff
-- old line
+- D9 — a new line that would read as an item
\`\`\`

## Q — questions

- **D3 — Q1. Where does the lab live?**
  - A — a file
  - B — no file

  Reversible: yes

  ➤ Recommended: B

  ➤ Answer:

## Feedback from the owner
MD
cat > "$EV/dreams/$edream-branches.md" <<MD
# Branches — $edream

P1. demo · \`claude/h/2026-10-01-a\` — C3 carried: carried by b; 99 % on main.
    ➤ Answer: drop

P2. demo · \`claude/h/2026-10-02-c\` — C6 abandoned; 0 % on main, idle 20 d; 2026-10-11 P3.
    ➤ Answer: resume (/pickup c)

## B would have archived

- demo · \`claude/h/2026-10-01-a\` · probably landed (P1)
MD
printf '# Sextant — %s\n\nA finding → **PROPOSE D5** (the guard).\n' "$day" > "$EL/sextant/$day.md"
printf '## 13. Decisions\n\n- **D5 The guards fail\n  closed** (sextant F1): a hook that cannot start blocks.\n  ➤ Recommended: yes\n  ➤ Answer:\n' > "$EL/DESIGN.md"
printf '== tend\nFAILED tend %s: bin/tend exit 1 — not tended: demo\nDRY https://github.com/o/layer/pull/7\nADVISE demo coding %s: trim: align `build-review-rounds` — reads 2 where the owner set it\nADVISE quiet coding %s: trim: no dial to move; x\n' "$edream" "$edream" "$edream" > "$ED/$edream-aurora.log"
echo '[{"reason": "Reversible: no", "doc": "/d/a.md", "age_h": 100}]' > "$T/ke.json"
mkdir -p "$EG"; git -C "$EG" init -q -b main; git -C "$EG" -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m init
git init -q --bare "$T/eg-origin.git"; git -C "$EG" remote add origin "$T/eg-origin.git"
printf '#!/bin/sh\necho "vlt-e $*" >> "%s/ekc.log"\n' "$T" > "$T/ekc"; chmod +x "$T/ekc"   # knowledge-commit's stand-in: logs its call
em() { WEEKLY_ANY_HOST=1 ATLAS_VAULT="$EV" ATLAS_LAYER="$EL" WEEKLY_LOG_DIR="$ED" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$EG" "$W" embark "$EV" "$@"; }
em --dry-run > "$T/memo.md"; check $? 0 "--dry-run: exit 0"
KP="$R/modules/keel/bin/keel"
check "$(python3 "$KP" parse "$T/memo.md" | python3 -c 'import json,sys; print(" ".join(i["id"] for i in json.load(sys.stdin)["items"]))')" \
  "D1 D3 D4 D5 D6 D7" "  the memo parses: the dream's D1 and D3 (its numbers kept), the branches item, the PROPOSE item, the charts PR, the FAILED line"
# keel's trade-offs warning (d-tradeoffs, 2026-11-08) is the embark memo's to answer:
# docs/todo-parked-2026-12-27.md [embark-tradeoffs]
check "$(python3 "$KP" lint "$T/memo.md" 2>&1 | grep -v 'no trade-offs table' | grep -c 'warning\|error')" 0 "  keel lint: no findings but the trade-offs tables the memo does not write yet"
check "$(python3 "$KP" parse "$T/memo.md" | python3 -c 'import json,sys; print([len(i["options"]) for i in json.load(sys.stdin)["items"]])')" \
  "[2, 2, 3, 3, 3, 2]" "  every item keeps its options: a copied section (a fence, a D9 line) ends none early"
grep -q '^  \*\*From the dream.s section "D1.s diff", as written:\*\*$' "$T/memo.md"; check $? 0 "  the section D1 quotes is copied under it"
grep -q '^  > +- D9 — a new line' "$T/memo.md"; check $? 0 "    as a blockquote, which keel reads as prose"
grep -q "^- The dream's D2 (P2) — answered in the vault: \[dreams/$edream.md#L" "$T/memo.md"; check $? 0 "  the venture item: one pointer line, no D-item"
check "$(grep -c 'venture file catches up' "$T/memo.md")" 0 "    and no title: a title can name the venture (issue [embark-on-helm] (2))"
grep -qF "]($EV/rules/x.md)" "$T/memo.md"; check $? 0 "  a relative link made absolute"
check "$(grep -c '^| commits on main | 128 (208) | ↓ |$' "$T/memo.md")" 1 "  the numbers carry an arrow against last week"
check "$(grep -cE '^  \*\*C3 carried — 1\*\*$|^  \*\*C6 abandoned — 1\*\*$' "$T/memo.md")" 2 "  the branches item: a table per class"
grep -qE '^  \| P1 \| demo \| `claude/h/2026-10-01-a` \| drop \| .* \| B \|$' "$T/memo.md"; check $? 0 "    every branch with its verdict, B where the B list names it"
grep -q '^- \*\*D5 — The guards fail closed\*\* (sextant D5' "$T/memo.md"; check $? 0 "  the PROPOSE item, its wrapped title read whole"
grep -q "^  > FAILED tend $edream: bin/tend exit 1" "$T/memo.md"; check $? 0 "  the FAILED line, quoted"
grep -qF -- '- **D6 — The charts dry run: [layer#7](https://github.com/o/layer/pull/7)**' "$T/memo.md"; check $? 0 "  the charts dry run's PR, from the log's DRY line"
check "$(python3 -c 'import sys, importlib.util as u; from importlib.machinery import SourceFileLoader as L; l = L("em", sys.argv[1]); m = u.module_from_spec(u.spec_from_loader("em", l)); l.exec_module(m); t = m.charts_item(6, "https://github.com/o/rc/pull/9", "x.log", live=True); print(t.splitlines()[0], "mode: dry" in t, "flip" in t)' "$D/bin/embark-memo" 2>/dev/null)" \
  "- **D6 — The charts PR: [rc#9](https://github.com/o/rc/pull/9)** False False" "  a live map's held PR (HELD): the item names no dry run and asks no flip"
sed -i.bak 's|^DRY https://github.com/o/layer/pull/7$|HELD https://github.com/o/layer/pull/7|' "$ED/$edream-aurora.log" && rm -f "$ED/$edream-aurora.log.bak"
em --dry-run > "$T/memo-held.md" 2>/dev/null
check "$(grep -c '^- \*\*D6 — The charts PR: \[layer#7\]' "$T/memo-held.md")$(grep '^Legend' "$T/memo-held.md" | grep -c 'D6 the charts PR')$(grep -c 'charts dry run' "$T/memo-held.md")" "110" "  a HELD line in the night's log: the memo's item and its Legend say the charts PR, nowhere a dry run"
sed -i.bak 's|^HELD https://github.com/o/layer/pull/7$|DRY https://github.com/o/layer/pull/7|' "$ED/$edream-aurora.log" && rm -f "$ED/$edream-aurora.log.bak"
grep -q '^1 Reversible: no\|1 item in 1 doc' "$T/memo.md"; check $? 0 "  keel embark's count"
grep -q '^- demo (coding): trim: align `build-review-rounds` — reads 2 where the owner set it$' "$T/memo.md" \
  && grep -q "^## trim advises — the night's line, a repo each$" "$T/memo.md" && ! grep -q '^- quiet (coding)' "$T/memo.md"; check $? 0 "  trim's advice: the night's ADVISE line under its own heading, no D-item"
grep -q '^## Open feedback$' "$T/memo.md"; check $? 0 "  Open feedback last"
check "$(git -C "$EG" worktree list | wc -l | tr -d ' ')" 1 "  a dry run makes no worktree"
echo "  audience views (Evolve S2, issue [embark-on-helm] (2) and (12))"
printf '# Lantern Works\n' > "$EV/ventures/lantern-works.md"
cp "$EV/dreams/$edream.md" "$T/dream.bak"
python3 - "$EV/dreams/$edream.md" <<'PYV'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace("## Do this now\n\nNothing.\n", "## Do this now\n\n```bash\nopen ../ventures/x.md\n```\n\nRun the check once.\nAsk lantern-works about the logo.\n")
s = s.replace("- **D3 — Q1. Where does the lab live?**", "- **D3 — Q1. Where does the lab live?** See \"Lab notes\" and \"Memory clean-up\".")
s = s.replace("## Q — questions", "### Lab notes\n\nThe lab is Lantern-Works' studio.\n\n### Memory clean-up\n\n- note.md, exit 1: quietmark hours start at 21:00.\n\n## Q — questions")
s = s.replace("## Feedback from the owner", "- **D4 — Q2. Lantern-Works' logo**\n  - A — keep\n  - B — redo\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n\n## Feedback from the owner")
open(p, "w").write(s)
PYV
python3 "$D/bin/embark-memo" --vault "$EV" --logs "$ED" --keel-embark "$T/ke.json" --out "$T/pub.md" --vault-out "$T/whole.md" --date "$day" 2>&1
check "$(grep -ic lantern "$T/pub.md")" 0 "  regatta's view: a venture's name nowhere (a D-item, a copied section, a Do-this-now line)"
grep -q "^- The dream's D4 (Q2) — answered in the vault" "$T/pub.md"; check $? 0 "    the item naming it: a pointer"
grep -q '^  2 sections this item quotes are about a venture or the vault' "$T/pub.md"; check $? 0 "    the section naming it: counted under its item, not copied"
check "$(grep -c quietmark "$T/pub.md") $(grep -c quietmark "$T/whole.md")" "0 1" "    \"Memory clean-up\" (memory-diff's verbatim parts) is the vault's whatever its body says"
# A raw `## heading` quoted in the clean-up would end its span, so the dream records each part as a bullet.
grep -q '^a raw heading: one would end the section early' "$D/skills/aurora/sections/dream.md"
check $? 0 "    the dream records each unmatched part on a bullet, never as a raw heading"
# A part opening `D2 —` as its own bullet reads as a second D2, and keel parse refuses the dream.
grep -q '^Every listed part opens with its `<path>:<line>:`' "$D/skills/aurora/sections/dream.md" && grep -q 'opening with its `<path>:<line>:`' "$D/skills/embark/SKILL.md"
check $? 0 "    and opens it with the part's path and line, never with its own text (dream and embark)"
# Neither a FAILED quoted from a memory (no failure of the night, in either view) nor a stray fence running
# "Do this now" on through the clean-up carries a memory's text into regatta's view.
cp "$EV/dreams/$edream.md" "$T/dream.quiet"
python3 - "$EV/dreams/$edream.md" <<'PYV'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace("- note.md, exit 1: quietmark hours start at 21:00.", "- note.md, exit 1: `FAILED quietstep: quietmark hours start at 21:00`\n- quietmark again.")
s = s.replace("Run the check once.\n", "Run the check once.\n```inline``` note\n")
open(p, "w").write(s)
PYV
python3 "$D/bin/embark-memo" --vault "$EV" --logs "$ED" --keel-embark "$T/ke.json" --out "$T/pubq.md" --vault-out "$T/wholeq.md" --date "$day" 2>&1
grep -q '^Run the check once\.$' "$T/pubq.md" && grep -q quietmark "$T/wholeq.md"; check $? 0 "    the probe's memo was written, both views"
check "$(grep -c quietmark "$T/pubq.md") $(grep -c 'FAILED quietstep' "$T/pubq.md") $(grep -c "^- \*\*D.*FAILED quietstep" "$T/wholeq.md")" "0 0 0" "    a FAILED line quoted from a memory is no item of the night, and a stray fence carries no clean-up line into Do this now"
mv "$T/dream.quiet" "$EV/dreams/$edream.md"
grep -q "a dream's item in the dream itself" "$D/skills/embark/SKILL.md"
check $? 0 "    /embark reads a left-out dream item's answer where its pointer leads"
# A memory no rule replaces retires on the owner's answer to its listed parts, in both texts (embark-memory-diff D1-B).
grep -q '^\*\*No rule replaces it\*\*' "$D/skills/aurora/sections/dream.md" && grep -q 'No rule replaces the memory (no destination)' "$D/skills/embark/SKILL.md"
check $? 0 "    a memory no rule replaces is listed whole and retires on that item's answer (dream and embark)"
grep -q 'every currently unmatched part was listed and approved, and the note keeps nothing in the file: delete' "$D/skills/embark/SKILL.md" && grep -q 'every currently unmatched part was listed and approved' "$D/skills/aurora/sections/dream.md"
check $? 0 "    a retirement needs every currently unmatched part listed and approved (dream and embark)"
grep -q 'only some were: trim' "$D/skills/embark/SKILL.md" && grep -q 'an approval of only some parts trims those' "$D/skills/aurora/sections/dream.md"
check $? 0 "    an approval of only some parts trims those and keeps the rest (dream and embark)"
grep -q 'it approves every listed part its note does not keep, change or question' "$D/skills/embark/SKILL.md"
check $? 0 "    a note that names only an exception approves retiring the other listed parts (embark)"
grep -q '("B — just the first two") approves only that' "$D/skills/embark/SKILL.md"
check $? 0 "    a note that names the parts to retire approves only those (embark)"
grep -q "Read the answer by what that item's own options say, never by" "$D/skills/embark/SKILL.md" && grep -q 'What you would have to guess at is not approved' "$D/skills/embark/SKILL.md"
check $? 0 "    an answer is read by its item's options, and a guess never deletes (embark)"
grep -q 'compare it with `/dev/null`' "$D/skills/embark/SKILL.md" && grep -q 'memory-diff <memory file> /dev/null' "$D/skills/aurora/sections/dream.md"
check $? 0 "    a memory no rule replaces has its parts listed by the tool (dream and embark)"
grep -q 'Take out of the `description` only what the owner approved retiring' "$D/skills/embark/SKILL.md"
check $? 0 "    a trim never drops what the description says without approval (embark)"
grep -q "record each part the owner's note keeps or changes as settled, never as a question again" "$D/skills/embark/SKILL.md"
check $? 0 "    a part the owner's note keeps is not asked about again (embark)"
cat > "$T/subsec.py" <<'PYS'
import sys
import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path
loader = SourceFileLoader("embark_memo", sys.argv[1])
em = importlib.util.module_from_spec(importlib.util.spec_from_loader("embark_memo", loader))
loader.exec_module(em)
out = []
for head in ("## Memory clean-up\n\n### regatta\n\n", "## Memory clean-up — regatta\n\n"):
    dream = ("# Dream\n\n## D — decisions\n\n- **D2 — P2. A merge rule for regatta** See \"Memory clean-up — regatta\".\n  - A — keep\n\n"
             "  ➤ Answer:\n\n" + head + "- note.md, exit 1: quietmark hours start at 21:00.\n\n## Q — questions\n")
    lines = dream.split("\n")
    pub, _ = em.dream_items(Path("d.md"), lines, None, Path("."), public=True)
    whole, _ = em.dream_items(Path("d.md"), lines, None, Path("."), public=False)
    out.append("%d%d" % ("quietmark" in "\n".join(pub), "quietmark" in "\n".join(whole)))
# A quoted diff whose hunk context holds one fence line flips a fence-tracking parse: the clean-up's
# heading must still be seen, and D1's runaway diff section held.
dream = ("# Dream\n\n## D — decisions\n\n- **D1 — P1. Retire a memory** See \"D1's diff\".\n  - A — retire\n\n"
         "  ➤ Answer:\n\n### D1's diff\n\n    ```diff\n     context\n     ```\n    -old\n    +new\n    ```\n\n"
         "## Memory clean-up\n\n- note.md, exit 1: quietmark hours start at 21:00.\n\n## Q — questions\n")
pub, _ = em.dream_items(Path("d.md"), dream.split("\n"), None, Path("."), public=True)
out.append("%d" % ("quietmark" in "\n".join(pub)))
# A fenced `# comment` inside the clean-up (``` or ~~~, or a fence nested in one of the other kind or
# a longer one) ends no span: "### regatta" after it stays held.
for body in ("```bash\n# run this first\n```", "~~~bash\n# run this first\n~~~",
             "```text\n~~~\n# comment\n```", "````md\n```\n# comment\n```\n````"):
    dream = ("# Dream\n\n## D — decisions\n\n- **D2 — P2. A merge rule for regatta**\n  - A — keep\n\n"
             "  ➤ Answer:\n\n## Memory clean-up\n\n### harbor\n\n" + body
             + "\n\n### regatta\n\n- note.md, exit 1: quietmark hours start at 21:00.\n\n## Q — questions\n")
    pub, _ = em.dream_items(Path("d.md"), dream.split("\n"), None, Path("."), public=True)
    out.append("%d" % ("quietmark" in "\n".join(pub)))
# A D-item written inside the clean-up is the vault's too, with no `Vault only: yes`: a pointer, never its text.
dream = ("# Dream\n\n## Memory clean-up\n\n- **D4 — P3. Retire note.md**\n  quietmark hours start at 21:00.\n  - A — retire\n\n"
         "  ➤ Answer:\n\n## Q — questions\n")
pub, left = em.dream_items(Path("d.md"), dream.split("\n"), None, Path("."), public=True)
out.append("%d%d" % ("quietmark" in "\n".join(pub + left), len(left)))
# An inline span opening a line is no fence: the clean-up ends at the next heading, and what follows stays.
kept = "\n".join(em.without_vault_sections("## Memory clean-up\n\n```retry``` quietmark\n\n## Inbox\n\nFAILED charts: x\n".split("\n")))
out.append("%d%d" % ("quietmark" in kept, "FAILED charts" in kept))
print(" ".join(out))
PYS
check "$(python3 "$T/subsec.py" "$D/bin/embark-memo" 2>/dev/null)" "01 01 0 0 0 0 0 01 01" "    a subsection of \"Memory clean-up\", or a title it begins, is the vault's too (a D-item naming its project copies nothing), a stray fence line in a quoted diff hides no heading, a fenced comment ends no span, nor does a nested fence close early, a D-item inside it is a pointer, and an inline span opens no fence"
grep -qF "2 lines about a venture or the vault are left out here: [the vault's copy]($T/whole.md#L1) has them." "$T/pub.md"; check $? 0 "    the Do-this-now lines: counted, pointing at the vault's copy, never dropped silently"
check "$(grep -c '^```' "$T/pub.md")" 0 "    a fence the filter emptied goes with it"
grep -q '^Run the check once\.$' "$T/pub.md"; check $? 0 "    the rest of Do this now kept"
check "$(grep -c '^- \*\*D[24] — ' "$T/whole.md") $(grep -ic lantern "$T/whole.md" | tr -d ' ')" "2 3" "  the vault's view: every item a D-item, every line kept (the line, the section, the title)"
check "$(python3 "$KP" parse "$T/whole.md" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["items"]))')" 7 "    and it parses: the four dream items, the branches, the charts PR, the FAILED line"
# a venture-only ADVISE line drops from the public view, counted under its heading (never silently)
cp "$ED/$edream-aurora.log" "$T/aurora.log.bak"
printf '== tend\nADVISE lantern-works coding %s: trim: align x — lantern-works\n' "$edream" > "$ED/$edream-aurora.log"
python3 "$D/bin/embark-memo" --vault "$EV" --logs "$ED" --keel-embark "$T/ke.json" --out "$T/pub-v.md" --vault-out "$T/whole-v.md" --date "$day" 2>&1
check "$(grep -ic lantern "$T/pub-v.md") $(grep -c '^## trim advises' "$T/pub-v.md") $(grep -c '^1 trim line about a venture or the vault is left out here' "$T/pub-v.md") $(grep -c '^## trim advises' "$T/whole-v.md")" "0 1 1 1" \
  "  trim's advice naming a venture drops from regatta's view, said as one line left out, kept in the vault's"
mv "$T/aurora.log.bak" "$ED/$edream-aurora.log"
cp "$T/dream.bak" "$EV/dreams/$edream.md"; rm -f "$EV/ventures/lantern-works.md"
echo "  the regatta view's filter: main's floor, and every spelling of a personal path (S2's landing review, findings 1, 2)"
VO() { python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("em", sys.argv[1]).load_module(); print(m.vault_only(sys.argv[3], sys.argv[2]))' "$D/bin/embark-memo" "$EV" "$1"; }
t='~'
# the reviewer's five (a tilde path, a link to one, the household, another Mac's home, a vault worktree) and
# /code-review's four (a tilde path, another home's ventures, a bare `<vault>/ventures/`, a Vault-only bullet)
for s in "$t/projects/vlt/ventures/README.md" "[the plan]($t/projects/vlt/ventures/README.md)" "$t/projects/vlt/me/household.md" \
         "$T/b/projects/vlt/me/household.md" "$EV/.claude/worktrees/w/me/pointers.md" \
         "see $t/projects/vlt/me/household.md" "open $T/b/projects/vlt/ventures/README.md" '`vlt/ventures/`' '- Vault only: yes'; do
  check "$(VO "$s")" True "    left out of regatta: $s"
done
for s in "Run the check once." "see rules/engineering.md" "the home/household.md of a demo"; do
  check "$(VO "$s")" False "    kept: $s"
done
cp "$EL/sextant/$day.md" "$T/entry.bak"; cp "$ED/$edream-aurora.log" "$T/alog.bak"
printf '\n**Do this now**\n\nRead [the plan](ventures/x.md) first.\nRun the sextant check.\n' >> "$EL/sextant/$day.md"
printf 'FAILED dream %s: ventures/x.md could not be read\n' "$edream" >> "$ED/$edream-aurora.log"
python3 "$D/bin/embark-memo" --vault "$EV" --layer "$EL" --logs "$ED" --keel-embark "$T/ke.json" --out "$T/pub2.md" --vault-out "$T/whole2.md" --date "$day" 2>&1
check "$(grep -c 'ventures/' "$T/pub2.md")" 0 "  the sextant entry's Do-this-now and a FAILED item naming ventures/: nowhere in regatta's view"
grep -q '^Run the sextant check\.$' "$T/pub2.md"; check $? 0 "    the entry's other line kept"
grep -qE '^- D[0-9]+ \(a FAILED line\) — about a venture or the vault: in \[the vault.s copy\]' "$T/pub2.md"; check $? 0 "    the FAILED item a pointer, its number kept"
grep -qF "Read [the plan]($EL/sextant/ventures/x.md) first." "$T/whole2.md"; check $? 0 "  the vault's view resolves the entry's link against the entry's own folder"
echo "typed in the vault" >> "$T/whole2.md"
python3 "$D/bin/embark-memo" --vault "$EV" --layer "$EL" --logs "$ED" --keel-embark "$T/ke.json" --out "$T/pub2.md" --vault-out "$T/whole2.md" --date "$day" 2> "$T/em.err"
check "$(tail -1 "$T/whole2.md") $(grep -c 'kept as it is, never written over' "$T/em.err")" "typed in the vault 1" "  a vault copy already there is never written over (finding 4)"
grep -qE '^- D[0-9]+ \(a FAILED line\) — about' "$T/pub2.md"; check $? 0 "  typing below a fresh build's text: the pointers keep their numbers"
python3 - "$T/whole2.md" <<'PYW'
import sys; p = sys.argv[1]; s = open(p).read().split("\n"); s[2] = "an answer typed inline. " + s[2]; open(p, "w").write("\n".join(s))
PYW
python3 "$D/bin/embark-memo" --vault "$EV" --layer "$EL" --logs "$ED" --keel-embark "$T/ke.json" --out "$T/pub2.md" --vault-out "$T/whole2.md" --date "$day" 2> /dev/null
grep -qE '^- A FAILED line — about a venture or the vault: in \[the vault.s copy\]' "$T/pub2.md"; check $? 0 \
  "  the kept copy differs from a fresh build: its pointers name the item, never a D-number the copy may give another (issue [embark-on-helm] (15))"
echo "  a paste kept whole, a branches row, a Numbers row (the S2 landing's third review)"
cp "$EV/dreams/$edream.md" "$T/dream.bak"; cp "$EV/dreams/$edream-branches.md" "$T/branches.bak"
python3 - "$EV/dreams/$edream.md" "$EV/dreams/$edream-branches.md" <<'PYV'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace("## Do this now\n\nNothing.\n", "## Do this now\n\n```bash\ncd ../ventures/acme && \\\n  rm -rf build && make deploy\n```\n\nRun the check once.\n")
s = s.replace("| open branches | 151 (110) |", "| open branches | 151 (110) |\n| [signups](../ventures/acme.md) | 3 (1) |")
open(p, "w").write(s)
b = sys.argv[2]; t = open(b).read()
t = t.replace("## B would have archived", "P3. demo · `claude/h/2026-10-03-v` — C3 carried: see ventures/README.md.\n    ➤ Answer: drop\n\n## B would have archived")
open(b, "w").write(t)
PYV
rm -f "$T/whole3.md"
python3 "$D/bin/embark-memo" --vault "$EV" --logs "$ED" --keel-embark "$T/ke.json" --out "$T/pub3.md" --vault-out "$T/whole3.md" --date "$day" > /dev/null 2>&1
check "$(grep -c 'rm -rf build' "$T/pub3.md") $(grep -c 'rm -rf build' "$T/whole3.md")" "0 1" "  a fence with one vault line goes whole: the rest never runs without its cd"
grep -q '^Run the check once\.$' "$T/pub3.md"; check $? 0 "    the line after it kept"
check "$(grep -c 'claude/h/2026-10-03-v' "$T/pub3.md") $(grep -c 'claude/h/2026-10-01-a' "$T/pub3.md")" "0 1" "  the branches item keeps its other rows; the venture's row is left out"
grep -q "^  1 row about a venture or the vault (P3) is left out here" "$T/pub3.md"; check $? 0 "    and counted"
check "$(grep -c 'signups' "$T/pub3.md") $(grep -c '^| open branches' "$T/pub3.md")" "0 1" "  a Numbers row about a venture left out, the others kept"
grep -q "^1 row about a venture or the vault is left out here" "$T/pub3.md"; check $? 0 "    and counted"
grep -q "Answer on regatta's page" "$T/whole3.md"; check $? 0 "  the vault's copy says where answers go, never \"Answer here\""
cp "$T/dream.bak" "$EV/dreams/$edream.md"; cp "$T/branches.bak" "$EV/dreams/$edream-branches.md"
cp "$T/entry.bak" "$EL/sextant/$day.md"; cp "$T/alog.bak" "$ED/$edream-aurora.log"
echo "  set-aside branches: never in the memo's branches item, their count in one line (drop-set-aside)"
cat > "$EV/dreams/$edream-branches.md" <<MD
# Branches — $edream (1 judged, 2 set aside, 0 archived by code, 0 live not listed)

P1. demo · \`claude/h/2026-10-01-a\` — C3 carried: carried by b; 99 % on main, archive would take it.
    ➤ Answer: drop

## Set aside — archive would refuse

- demo · \`claude/h/2026-10-02-unprovable\` — C4 PR closed unmerged: PR #4 closed 2026-10-05, 97 % on main — set aside — archive would refuse
- demo · \`claude/h/2026-10-03-diverged\` — C6 abandoned: 1 local commit diverged from 39 on GitHub — set aside — archive would refuse

## B would have archived

- demo · \`claude/h/2026-10-01-a\` · probably landed (P1)
MD
python3 "$D/bin/embark-memo" --vault "$EV" --logs "$ED" --keel-embark "$T/ke.json" --out "$T/sa1.md" --meta "$T/sa1.json" --date "$day"
check "$(grep -c 'claude/h/2026-10-01-a' "$T/sa1.md") $(grep -cE 'unprovable|diverged' "$T/sa1.md")" "1 0" \
  "  the branches item lists the drop-eligible branch and neither set-aside branch"
grep -qF "  2 branches set aside — archive would refuse (listed in [$edream-branches.md]($EV/dreams/$edream-branches.md), not put here as an item)." "$T/sa1.md"
check $? 0 "  states the set-aside count in one line inside the branches item"
cat > "$EV/dreams/$edream-branches.md" <<MD
# Branches — $edream (0 judged, 1 set aside, 0 archived by code, 0 live not listed)

## Set aside — archive would refuse

- demo · \`claude/h/2026-10-02-unprovable\` — C4 PR closed unmerged: PR #4 closed 2026-10-05, 97 % on main — set aside — archive would refuse
MD
python3 "$D/bin/embark-memo" --vault "$EV" --logs "$ED" --keel-embark "$T/ke.json" --out "$T/sa2.md" --meta "$T/sa2.json" --date "$day"
check "$(grep -c 'The branches file.s verdicts' "$T/sa2.md") $(grep -c 'unprovable' "$T/sa2.md")" "0 0" \
  "  a branches file with only set-aside branches adds no branches D-item and names none"
grep -qF "1 branch set aside — archive would refuse (listed in [$edream-branches.md]($EV/dreams/$edream-branches.md), not put here as an item)." "$T/sa2.md"
check $? 0 "  and still states the set-aside count in one line"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["items"], json.load(open(sys.argv[2]))["items"])' "$T/sa1.json" "$T/sa2.json")" \
  "5 4" "  set-aside branches are not counted in the memo's item count"
cp "$T/branches.bak" "$EV/dreams/$edream-branches.md"
host=$(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$R/modules/regatta/hooks")
br="claude/$host/$day-embark"; edoc="$EG/.claude/worktrees/embark-$day/docs/embark/embark-$day.md"
out=$(WEEKLY_COMMIT="$T/ekc" em); check "$? $out" "0 EMBARK $edoc" "a real run: the memo committed and handed to keel line (echo here)"
check "$(head -1 "$EV/dreams/$day-embark.md")" "# Embark $day — decision memo: the week's sitting (the vault's whole copy)" "  the vault's whole copy written first (Evolve S2)"
check "$(cat "$T/ekc.log")" "vlt-e vlt -m Embark: $day — the vault's whole memo dreams/$day-embark.md" "    committed through knowledge-commit <vault-name>, from the vault"
grep -q '^- \*\*D2 — P2\. The venture file catches up' "$EV/dreams/$day-embark.md"; check $? 0 "    the venture item a D-item there"
grep -qF "is the vault's: [$day-embark.md]($EV/dreams/$day-embark.md#L1)" "$edoc"; check $? 0 "    regatta's view points at it"
check "$(git -C "$T/eg-origin.git" log -1 --format=%s "$br" 2>&1)" "Embark: $day — the sitting's memo, written by weekly-run" "  pushed on $br"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["dream"], d["branch"], d["line"])' "$ED/embark-latest.json")" \
  "$edream $br $edoc" "  embark-latest.json names the dream, the branch and the line (atlas's bulletin reads it)"
echo "an answer" >> "$edoc"
out=$(em); check "$? $(tail -1 "$edoc")" "0 an answer" "  a second run that day keeps the memo as it is"
ewt="$EG/.claude/worktrees/embark-$day"
git -C "$ewt" branch -q -m "$br" "claude/earlier/$day-embark"   # the day's first run named it by another host word
out=$(em); check "$? $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["branch"])' "$ED/embark-latest.json") $(git -C "$T/eg-origin.git" rev-parse "claude/earlier/$day-embark" 2>&1)" \
  "0 claude/earlier/$day-embark $(git -C "$ewt" rev-parse HEAD)" "  a re-run goes on on the branch the day's worktree has, whatever today's host word"
git -C "$ewt" branch -q -m "claude/earlier/$day-embark" "$br"
git -C "$T/eg-origin.git" branch -q -D "$br"
out=$(em); check "$? $(git -C "$T/eg-origin.git" log -1 --format=%s "$br" 2>&1)" "0 Embark: $day — the sitting's memo, written by weekly-run" "  a re-run pushes a branch the first run's push never reached"
check "$(git -C "$ewt" status --porcelain -- "docs/embark/embark-$day.md")" " M docs/embark/embark-$day.md" "  …and still commits none of the owner's answers"
git -C "$ewt" rm -q --cached -- "docs/embark/embark-$day.md" && git -C "$ewt" -c user.name=t -c user.email=t@example.invalid commit -q -m untrack
out=$(em); check "$? $(git -C "$ewt" ls-files -- "docs/embark/embark-$day.md")" "0 docs/embark/embark-$day.md" "  a memo the first run never committed is committed on a re-run"
rm -rf "$EV/dreams" "$edoc"; mkdir "$EV/dreams"
out=$(em); check "$?" 1 "no dream: exit 1"
check "$(echo "$out" | grep -c '^FAILED embark ')" 1 "  one FAILED embark line"

echo; echo "embark-waits-dream: stale dream refusal, both orders, To start not asked, classify timing"
# 1. Stale dream refused (before the latest Sunday on or before --date); explicit --dream still builds.
SD="$T/stale-v"; mkdir -p "$SD/dreams"
cp "$T/dream.bak" "$SD/dreams/2026-12-20.md"
python3 "$D/bin/embark-memo" --vault "$SD" --date 2026-12-28 --out "$T/stale-out.md" --vault-out "$T/stale-v.md" --meta "$T/stale-m.json" 2>"$T/stale.err"
check "$? $([ -e "$T/stale-out.md" ] && echo o)$([ -e "$T/stale-v.md" ] && echo v)$([ -e "$T/stale-m.json" ] && echo m)" "1 " \
  "stale dream (2026-12-20 for --date 2026-12-28, Sunday 2026-12-27): refused, writes no memo, vault copy or meta"
grep -q '2026-12-20' "$T/stale.err" && grep -q '2026-12-27' "$T/stale.err" && grep -q '2026-12-28' "$T/stale.err"; check $? 0 \
  "  refusal line names both the dream date and the week's Sunday (and --date)"
cp "$T/dream.bak" "$SD/dreams/2026-12-26.md"
python3 "$D/bin/embark-memo" --vault "$SD" --date 2026-12-27 --out "$T/stale-sun.md" 2>"$T/stale-sun.err"
check "$? $([ -e "$T/stale-sun.md" ] && echo o)" "1 " "  Saturday dream (2026-12-26) for Sunday --date (2026-12-27): refused"
cp "$T/dream.bak" "$SD/dreams/2026-12-27.md"
python3 "$D/bin/embark-memo" --vault "$SD" --date 2026-12-27 --out "$T/ok-sun.md" 2>/dev/null
check "$? $([ -s "$T/ok-sun.md" ] && echo ok)" "0 ok" "  Sunday dream (2026-12-27) for Sunday --date (2026-12-27): accepted"
rm -f "$SD/dreams/2026-12-26.md" "$SD/dreams/2026-12-27.md"
python3 "$D/bin/embark-memo" --vault "$SD" --date 2026-12-28 --dream 2026-12-20 --out "$T/exp-out.md" --vault-out "$T/exp-v.md" 2>/dev/null
check "$? $([ -s "$T/exp-out.md" ] && echo o)$([ -s "$T/exp-v.md" ] && echo v)" "0 ov" "  explicit --dream 2026-12-20 still builds both views"
# Through weekly-run embark: fails naming both dates, writes neither memo nor vault copy, posts bulletin line.
STV="$T/st-v"; STG="$T/st-g"; STL="$T/st-logs"; mkdir -p "$STV/dreams" "$STG" "$STL"
git -C "$STV" init -q -b main; cp "$T/dream.bak" "$STV/dreams/$eold.md"
git -C "$STV" add -A && git -C "$STV" commit -qm old
git -C "$STG" init -q -b main && git -C "$STG" commit -q --allow-empty -m init
git init -q --bare "$T/st-origin.git" && git -C "$STG" remote add origin "$T/st-origin.git"
st_out=$(WEEKLY_ANY_HOST=1 ATLAS_VAULT="$STV" ATLAS_LAYER="$EL" WEEKLY_LOG_DIR="$STL" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$STG" "$W" embark "$STV")
check "$? $([ -e "$STV/dreams/$day-embark.md" ] && echo v)$([ -e "$STG/.claude/worktrees/embark-$day" ] && echo w)" "1 " \
  "weekly-run embark with stale dream ($eold < $edream): exit 1, writes no vault copy and no worktree"
printf '%s\n' "$st_out" | grep -q "^FAILED embark $day: .*$eold.*$edream"; check $? 0 \
  "  FAILED embark line names both dates ($eold and $edream)"
grep -q "$eold.*$edream" "$STV/bulletin.md" 2>/dev/null; check $? 0 \
  "  bulletin line posted naming both dates"

# 2. Both orders: (a) dream then sextant; (b) sextant with stale dream then dream rebuilds; (c) existing memo kept.
# Order 1: dream finishes before sextant -> aurora does not build memo yet; sextant builds it with both.
O1V="$T/o1-v"; O1L="$T/o1-l"; O1G="$T/o1-g"; O1D="$T/o1-logs"
mkdir -p "$O1V/dreams" "$O1L/sextant" "$O1G" "$O1D"
for r in "$O1V" "$O1L" "$O1G"; do git -C "$r" init -q -b main && git -C "$r" commit -q --allow-empty -m init; done
git init -q --bare "$T/o1-origin.git" && git -C "$O1G" remote add origin "$T/o1-origin.git"
printf '## 13. Decisions\n\n- **D5 The guards fail closed** (sextant F1): a hook blocks.\n  ➤ Recommended: yes\n  ➤ Answer:\n' > "$O1L/DESIGN.md"
git -C "$O1L" add DESIGN.md && git -C "$O1L" commit -qm design
cat > "$T/o1-dream" <<EOF
#!/bin/sh
cp "$T/dream.bak" "$O1V/dreams/$day.md"
git -C "$O1V" add "dreams/$day.md" && git -C "$O1V" commit -qm "Dream: $day"
EOF
cat > "$T/o1-sextant" <<EOF
#!/bin/sh
printf '# Sextant — %s\n\nA finding → **PROPOSE D5** (the guard).\n' "$day" > "$O1L/sextant/$day.md"
git -C "$O1L" add "sextant/$day.md" && git -C "$O1L" commit -qm "Sextant: $day"
EOF
chmod +x "$T/o1-dream" "$T/o1-sextant"
WEEKLY_ANY_HOST=1 ATLAS_VAULT="$O1V" ATLAS_LAYER="$O1L" WEEKLY_LOG_DIR="$O1D" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$O1G" \
  WEEKLY_COMMIT="$T/ekc" WEEKLY_TEND=true AURORA_SECTIONS=dream WEEKLY_CLAUDE="$T/o1-dream" "$W" aurora "$O1V"
check "$? $([ -e "$O1G/.claude/worktrees/embark-$day" ] && echo w)$([ -e "$O1V/dreams/$day-embark.md" ] && echo v)$(grep -c '^EMBARK ' "$O1D/$day-aurora.log")" "0 0" \
  "order 1 (dream before sextant): aurora writes no memo yet"
WEEKLY_ANY_HOST=1 ATLAS_VAULT="$O1V" ATLAS_LAYER="$O1L" WEEKLY_LOG_DIR="$O1D" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$O1G" \
  WEEKLY_COMMIT="$T/ekc" WEEKLY_CLAUDE="$T/o1-sextant" "$W" sextant "$O1L"
o1doc="$O1G/.claude/worktrees/embark-$day/docs/embark/embark-$day.md"
check "$? $(grep -c '^EMBARK ' "$O1D/$day-sextant.log")$([ -s "$o1doc" ] && echo m)$([ -s "$O1V/dreams/$day-embark.md" ] && echo v)" "0 1mv" \
  "  then sextant builds the memo and vault copy"
grep -q 'D1 — P1\. One rules diff' "$o1doc" && grep -q 'The guards fail closed' "$o1doc"; check $? 0 \
  "  carrying both the dream's items and the sextant's PROPOSE item"

# Order 2: sextant runs first with only stale dream (refused), then dream finishes -> aurora builds the memo then.
O2V="$T/o2-v"; O2L="$T/o2-l"; O2G="$T/o2-g"; O2D="$T/o2-logs"
mkdir -p "$O2V/dreams" "$O2L/sextant" "$O2G" "$O2D"
for r in "$O2V" "$O2L" "$O2G"; do git -C "$r" init -q -b main && git -C "$r" commit -q --allow-empty -m init; done
git init -q --bare "$T/o2-origin.git" && git -C "$O2G" remote add origin "$T/o2-origin.git"
cp "$T/dream.bak" "$O2V/dreams/$eold.md"; git -C "$O2V" add -A && git -C "$O2V" commit -qm "Dream: $eold"
printf '## 13. Decisions\n\n- **D5 The guards fail closed** (sextant F1): a hook blocks.\n  ➤ Recommended: yes\n  ➤ Answer:\n' > "$O2L/DESIGN.md"
git -C "$O2L" add DESIGN.md && git -C "$O2L" commit -qm design
cat > "$T/o2-sextant" <<EOF
#!/bin/sh
printf '# Sextant — %s\n\nA finding → **PROPOSE D5** (the guard).\n' "$day" > "$O2L/sextant/$day.md"
git -C "$O2L" add "sextant/$day.md" && git -C "$O2L" commit -qm "Sextant: $day"
EOF
cat > "$T/o2-dream" <<EOF
#!/bin/sh
cp "$T/dream.bak" "$O2V/dreams/$day.md"
git -C "$O2V" add "dreams/$day.md" && git -C "$O2V" commit -qm "Dream: $day"
EOF
chmod +x "$T/o2-sextant" "$T/o2-dream"
WEEKLY_ANY_HOST=1 ATLAS_VAULT="$O2V" ATLAS_LAYER="$O2L" WEEKLY_LOG_DIR="$O2D" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$O2G" \
  WEEKLY_COMMIT="$T/ekc" WEEKLY_CLAUDE="$T/o2-sextant" "$W" sextant "$O2L"
o2doc="$O2G/.claude/worktrees/embark-$day/docs/embark/embark-$day.md"
check "$(grep -c "^FAILED embark $day: .*$eold.*$edream" "$O2D/$day-sextant.log")$([ -e "$o2doc" ] && echo m)$([ -e "$O2V/dreams/$day-embark.md" ] && echo v)" "1" \
  "order 2 (sextant before dream): sextant's embark refuses stale dream, writes no memo or vault copy"
WEEKLY_ANY_HOST=1 ATLAS_VAULT="$O2V" ATLAS_LAYER="$O2L" WEEKLY_LOG_DIR="$O2D" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$O2G" \
  WEEKLY_COMMIT="$T/ekc" WEEKLY_TEND=true AURORA_SECTIONS=dream WEEKLY_CLAUDE="$T/o2-dream" "$W" aurora "$O2V"
check "$? $(grep -c '^EMBARK ' "$O2D/$day-aurora.log")$([ -s "$o2doc" ] && echo m)$([ -s "$O2V/dreams/$day-embark.md" ] && echo v)" "0 1mv" \
  "  when dream finishes after sextant already ran, aurora builds the memo and vault copy"
grep -q 'D1 — P1\. One rules diff' "$o2doc" && grep -q 'The guards fail closed' "$o2doc"; check $? 0 \
  "  carrying both the new dream's items and the earlier sextant's PROPOSE item"
check "$(grep -c 'FAILED embark' "$o2doc")" 0 "  the resolved stale-dream refusal does not become a FAILED embark D-item"
# Existing memo is kept untouched if dream runs again after the memo was already written.
echo "owner answer kept" >> "$o2doc"; echo "vault note kept" >> "$O2V/dreams/$day-embark.md"
rm -f "$O2D/$day-aurora.log"
WEEKLY_ANY_HOST=1 ATLAS_VAULT="$O2V" ATLAS_LAYER="$O2L" WEEKLY_LOG_DIR="$O2D" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$O2G" \
  WEEKLY_COMMIT="$T/ekc" WEEKLY_TEND=true AURORA_SECTIONS=dream WEEKLY_CLAUDE=true "$W" aurora "$O2V"
check "$(tail -1 "$o2doc")|$(tail -1 "$O2V/dreams/$day-embark.md")|$(grep -c 'already written this week: kept as it is' "$O2D/$day-aurora.log")" \
  "owner answer kept|vault note kept|1" "  a memo already written this week is kept untouched on re-run"

# Another host's open embark branch on origin, or a memo merged to origin/main before a local fetch:
# embark_after_dream detects both and builds no duplicate memo.
O3V="$T/o3-v"; O3L="$T/o3-l"; O3G="$T/o3-g"; O3D="$T/o3-logs"; O3P="$T/o3-peer"
mkdir -p "$O3V/dreams" "$O3L/sextant" "$O3G" "$O3D"
for r in "$O3V" "$O3L" "$O3G"; do git -C "$r" init -q -b main && git -C "$r" commit -q --allow-empty -m init; done
git clone -q --bare "$O3G" "$T/o3-origin.git" && git -C "$O3G" remote add origin "$T/o3-origin.git"
git -C "$O3G" fetch -q origin "+refs/heads/main:refs/remotes/origin/main"
cp "$T/dream.bak" "$O3V/dreams/$day.md"; git -C "$O3V" add -A && git -C "$O3V" commit -qm "Dream: $day"
printf '# Sextant — %s\n' "$day" > "$O3L/sextant/$day.md"; git -C "$O3L" add -A && git -C "$O3L" commit -qm "Sextant: $day"
# Case A: peer pushed open branch claude/peer/<day>-embark to origin.
git clone -q "$T/o3-origin.git" "$O3P"
git -C "$O3P" checkout -q -b "claude/peer/$day-embark"
mkdir -p "$O3P/docs/embark" && echo "# Embark $day" > "$O3P/docs/embark/embark-$day.md"
git -C "$O3P" add -A && git -C "$O3P" commit -qm "Embark: $day"
git -C "$T/o3-origin.git" fetch -q "$O3P" "refs/heads/claude/peer/$day-embark:refs/heads/claude/peer/$day-embark"
WEEKLY_ANY_HOST=1 ATLAS_VAULT="$O3V" ATLAS_LAYER="$O3L" WEEKLY_LOG_DIR="$O3D" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$O3G" \
  WEEKLY_COMMIT="$T/ekc" WEEKLY_TEND=true AURORA_SECTIONS=dream WEEKLY_CLAUDE=true "$W" aurora "$O3V"
check "$(grep -c 'already written this week: kept as it is' "$O3D/$day-aurora.log")$([ -e "$O3G/.claude/worktrees/embark-$day" ] && echo w)$(grep -c '^EMBARK ' "$O3D/$day-aurora.log")" "10" \
  "  peer open embark branch on origin: embark_after_dream keeps it and creates no duplicate"
# Case B: memo merged onto origin/main and remote embark branch deleted while local origin/main is unfetched.
git -C "$T/o3-origin.git" update-ref refs/heads/main "$(git -C "$T/o3-origin.git" rev-parse "refs/heads/claude/peer/$day-embark")"
git -C "$T/o3-origin.git" update-ref -d "refs/heads/claude/peer/$day-embark"
rm -f "$O3D/$day-aurora.log"
WEEKLY_ANY_HOST=1 ATLAS_VAULT="$O3V" ATLAS_LAYER="$O3L" WEEKLY_LOG_DIR="$O3D" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$O3G" \
  WEEKLY_COMMIT="$T/ekc" WEEKLY_TEND=true AURORA_SECTIONS=dream WEEKLY_CLAUDE=true "$W" aurora "$O3V"
check "$(grep -c 'already written this week: kept as it is' "$O3D/$day-aurora.log")$([ -e "$O3G/.claude/worktrees/embark-$day" ] && echo w)$(grep -c '^EMBARK ' "$O3D/$day-aurora.log")" "10" \
  "  memo merged on unfetched origin/main: embark_after_dream fetches origin/main and creates no duplicate"

# Cross-midnight branches files, catch-up aurora logs, and quoted FAILED source path in embark-memo.
CM="$T/cm-v"; CML="$T/cm-logs"; mkdir -p "$CM/dreams" "$CML"
cp "$T/dream.bak" "$CM/dreams/2026-12-27.md"
cat > "$CM/dreams/2026-12-28-branches.md" <<'MD'
# Branches — 2026-12-28

P1. demo · `claude/h/2026-12-01-a` — C3 carried: carried by b; 99 % on main.
    ➤ Answer: drop
MD
python3 "$D/bin/embark-memo" --vault "$CM" --logs "$CML" --keel-embark "$T/ke.json" --date 2026-12-28 --out "$T/cm-a.md" 2>/dev/null
grep -q "The branches file's verdicts" "$T/cm-a.md"; check $? 0 \
  "cross-midnight: Sunday dream (12-27) + Monday branches file (12-28) includes the branches item"
rm -f "$CM/dreams/2026-12-27.md"
cp "$T/dream.bak" "$CM/dreams/2026-12-29.md"
printf '== tend\nFAILED tend 2026-12-28: bin/tend exit 1 — demo\nDRY https://github.com/o/layer/pull/8\nADVISE demo coding 2026-12-28: trim: align `k` — catchup\n' > "$CML/2026-12-28-aurora.log"
python3 "$D/bin/embark-memo" --vault "$CM" --logs "$CML" --keel-embark "$T/ke.json" --date 2026-12-29 --out "$T/cm-b.md" 2>/dev/null
grep -q "The branches file's verdicts" "$T/cm-b.md" \
  && grep -q 'layer#8' "$T/cm-b.md" \
  && grep -q 'trim: align `k` — catchup' "$T/cm-b.md" \
  && grep -q 'FAILED tend 2026-12-28' "$T/cm-b.md"; check $? 0 \
  "catch-up week window: Monday log + Monday branches + Tuesday dream (12-29) keeps branches, charts, advise and FAILED"
rm -f "$CM/dreams/2026-12-28-branches.md" "$CM/dreams/2026-12-29.md" "$CML/2026-12-28-aurora.log"
cp "$T/dream.bak" "$CM/dreams/2026-12-28.md"
printf '# Branches — 2026-12-27\n\nNote: `FAILED classify 2026-12-27: repos exit 1`\n' > "$CM/dreams/2026-12-27-branches.md"
python3 "$D/bin/embark-memo" --vault "$CM" --logs "$CML" --keel-embark "$T/ke.json" --date 2026-12-28 --out "$T/cm-c.md" 2>/dev/null
grep -q 'quoted in dreams/2026-12-27-branches.md' "$T/cm-c.md" && ! grep -q 'quoted in dreams/2026-12-28-branches.md' "$T/cm-c.md"; check $? 0 \
  "fallback branches file quoting a FAILED line cites the actual branches filename"

# 3. "## To start, not asked": before "## Decisions", through keep_public, keel parse unchanged, dream.md & embark/SKILL.md.
TSV="$T/ts-v"; mkdir -p "$TSV/dreams" "$TSV/ventures"
printf '# Lantern Works\n' > "$TSV/ventures/lantern-works.md"
cp "$T/dream.bak" "$TSV/dreams/$edream.md"
python3 "$D/bin/embark-memo" --vault "$TSV" --keel-embark "$T/ke.json" --out "$T/ts-base.md" --date "$day" 2>/dev/null
python3 - "$TSV/dreams/$edream.md" <<'PYTS'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace("- **D1 — P1. One rules diff**", "- **D1 — P1. One rules diff** (see \"To start, not asked\")")
ts = ("## To start, not asked\n\n"
      "- Wire the nightly timing line — see [the doc](../rules/x.md).\n"
      "- Ship the lantern-works onboarding flow.\n"
      "```bash\ncd ../ventures/lantern-works && make check\n```\n"
      "- Draft onboarding checklist for the partner call\n"
      "  Vault only: yes\n"
      "- Ship lantern-works billing retry:\n"
      "  adjust timeout to 30s and add a smoke test.\n"
      "- Refresh roadmap note:\n"
      "  see [plan](../ventures/lantern-works.md)\n\n"
      "## Feedback from the owner")
s = s.replace("## Feedback from the owner", ts)
open(p, "w").write(s)
PYTS
python3 "$D/bin/embark-memo" --vault "$TSV" --keel-embark "$T/ke.json" --out "$T/ts-pub.md" --vault-out "$T/ts-whole.md" --date "$day" 2>/dev/null
awk '/^## To start, not asked$/{t=NR} /^## Decisions$/{d=NR} END{exit !(t && d && t < d)}' "$T/ts-pub.md" < /dev/null
check $? 0 "## To start, not asked appears as its own section before ## Decisions"
grep -qF -- "- Wire the nightly timing line — see [the doc]($TSV/rules/x.md)." "$T/ts-pub.md"; check $? 0 \
  "  public line kept with relative link resolved"
check "$(grep -ic lantern "$T/ts-pub.md") $(grep -c '8 lines about a venture or the vault are left out here' "$T/ts-pub.md") $(grep -ic lantern "$T/ts-whole.md")" "0 1 4" \
  "  venture/vault lines, multi-line bullets and fenced block dropped whole and counted in regatta view, kept in vault view"
check "$(grep -cE 'partner call|adjust timeout|Refresh roadmap' "$T/ts-pub.md")" 0 \
  "  non-matching lines of multi-line venture or vault-only bullets do not leak into regatta view"
check "$(grep -c 'From the dream.s section "To start, not asked"' "$T/ts-pub.md")" 0 \
  "  not duplicated as a copied section under a D-item that quotes its heading"
base_d=$(python3 "$KP" parse "$T/ts-base.md" | python3 -c 'import json,sys; print([(i["id"], len(i["options"])) for i in json.load(sys.stdin)["items"]])')
with_d=$(python3 "$KP" parse "$T/ts-pub.md" | python3 -c 'import json,sys; print([(i["id"], len(i["options"])) for i in json.load(sys.stdin)["items"]])')
check "$with_d" "$base_d" "  keel parse reads the exact same D-items and options with and without ## To start, not asked"
grep -q '^## To start, not asked$' "$D/skills/aurora/sections/dream.md"; check $? 0 "  dream.md template names ## To start, not asked"
grep -q '## To start, not asked' "$D/skills/embark/SKILL.md" \
  && grep -q '/todo handoff' "$D/skills/embark/SKILL.md" \
  && grep -q 'the same hour' "$D/skills/embark/SKILL.md" \
  && grep -q 'writes the branch under the line' "$D/skills/embark/SKILL.md"; check $? 0 \
  "  embark skill: turns each line into a /todo handoff the same hour and writes the branch under the line"
# Edge cases for _public_units, keep_public subsections, case-blind SKELETON, and CommonMark sections():
TSV2="$T/ts-edge"; mkdir -p "$TSV2/dreams" "$TSV2/ventures"
printf '# Lantern Works\n' > "$TSV2/ventures/lantern-works.md"
cp "$T/dream.bak" "$TSV2/dreams/$edream.md"
python3 - "$TSV2/dreams/$edream.md" <<'PYTSE'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace("- **D1 — P1. One rules diff**", '- **D1 — P1. One rules diff** (see "To Start, Not Asked")')
extra_before = (
    "\n## Inbox\n\n"
    "```inline``` note\n\n"
    "### Indented diff note\n\n"
    "    ```diff\n"
    "     ```\n"
    "    +line\n\n"
    "## Memory clean-up\n\n"
    "~~~\n"
    "```\n"
    "~~~\n\n"
    "## To Start, Not Asked\n\n"
    "- ```bash\n"
    "  echo ventures/lantern-works\n"
    "  ```\n"
    "- Public bullet after marker fence\n"
    "- Outer bullet\n"
    "  - ```bash\n"
    "    echo ventures/lantern-works\n"
    "    ```\n"
    "- Public bullet after sub-bullet fence\n"
    "- ```bash\n"
    "  echo public-marker-fence\n"
    "  ```\n"
    "- Vault only: yes\n"
    "- Draft onboarding checklist for the partner call\n"
    "see [plan](../ventures/lantern-works.md)\n"
    "- Another draft checklist\n"
    "Vault only: yes\n\n"
    "### lantern-works\n\n"
    "```bash\n"
    "### not a real heading\n"
    "echo hidden-in-fence\n"
    "```\n\n"
    "- Ship billing retry for partner API\n\n"
    "#### Deep venture note\n\n"
    "- Deep venture bullet\n\n"
    "### Regatta\n\n"
    "  - Nested draft checklist for billing partner\n"
    "  Vault only: yes\n"
    "- Keep regatta bullet\n"
    "- Drop lantern-works under public heading\n\n"
    "## Feedback from the owner"
)
s = s.replace("## Feedback from the owner", extra_before)
open(p, "w").write(s)
PYTSE
python3 "$D/bin/embark-memo" --vault "$TSV2" --keel-embark "$T/ke.json" --out "$T/tse-pub.md" --vault-out "$T/tse-whole.md" --date "$day" 2>/dev/null
check "$?" 0 "embark-memo builds with indented diffs, inline backticks, tilde fences, lazy continuations, and venture subheadings"
grep -q '^## To start, not asked$' "$T/tse-pub.md" && grep -q '^## To start, not asked$' "$T/tse-whole.md"; check $? 0 \
  "  ## To start, not asked extracted in both regatta and vault views despite earlier diff/inline/tilde fences"
grep -q -- '- Public bullet after marker fence' "$T/tse-pub.md" \
  && grep -q -- '- Public bullet after sub-bullet fence' "$T/tse-pub.md" \
  && grep -q -- 'echo public-marker-fence' "$T/tse-pub.md" \
  && grep -q -- '### Regatta' "$T/tse-pub.md" \
  && grep -q -- '- Keep regatta bullet' "$T/tse-pub.md"; check $? 0 \
  "  marker-line fences keep following public bullets and public subheading keeps public bullets"
check "$(grep -icE 'lantern|partner call|Another draft checklist|billing partner|billing retry|Deep venture|hidden-in-fence|Vault only' "$T/tse-pub.md")" 0 \
  "  lazy continuations, same-indent nested continuations, and venture subsections do not leak into regatta view"
grep -q -- 'Ship billing retry for partner API' "$T/tse-whole.md" \
  && grep -q -- 'Nested draft checklist for billing partner' "$T/tse-whole.md"; check $? 0 \
  "  vault view retains all venture subsections and lazy-continued bullets"
check "$(grep -c 'From the dream.s section "To Start, Not Asked"' "$T/tse-pub.md")" 0 \
  "  differently cased ## To Start, Not Asked is not duplicated under D1"
# A single (odd-count) marker-line fence bullet before a venture subsection and before ## Feedback from the owner
# must not desynchronize sections() or _strip_bad_subsections().
TSV3="$T/ts-odd"; mkdir -p "$TSV3/dreams" "$TSV3/ventures"
printf '# Lantern Works\n' > "$TSV3/ventures/lantern-works.md"
cp "$T/dream.bak" "$TSV3/dreams/$edream.md"
python3 - "$TSV3/dreams/$edream.md" <<'PYTSO'
import sys
p = sys.argv[1]; s = open(p).read()
block = (
    "## To start, not asked\n\n"
    "- ```bash\n"
    "  echo public-only\n"
    "  ```\n\n"
    "### lantern-works\n\n"
    "- Secret partner rollout step\n\n"
    "## Feedback from the owner\n\n"
    "Owner feedback stays out of To start."
)
s = s.replace("## Feedback from the owner", block)
open(p, "w").write(s)
PYTSO
python3 "$D/bin/embark-memo" --vault "$TSV3" --keel-embark "$T/ke.json" --out "$T/tso-pub.md" --vault-out "$T/tso-whole.md" --date "$day" 2>/dev/null
check "$?" 0 "embark-memo handles a single marker-line fence before a venture subsection and next top-level heading"
grep -q -- 'echo public-only' "$T/tso-pub.md" && ! grep -q -- 'Secret partner rollout step' "$T/tso-pub.md" \
  && ! grep -q -- 'Owner feedback stays out of To start' "$T/tso-pub.md"; check $? 0 \
  "  single marker-line fence keeps public block, strips following venture subsection, and stops before Feedback"
grep -q -- 'Secret partner rollout step' "$T/tso-whole.md" && ! grep -q -- 'Owner feedback stays out of To start' "$T/tso-whole.md"; check $? 0 \
  "  vault view keeps the venture subsection and still stops before Feedback"

# What the list may hold and still leak nothing, and what keel then reads: each shape is one memo, built and parsed.
python3 - "$D/bin/embark-memo" "$KP" "$T/dream.bak" "$T/shapes" "$T/ke.json" > "$T/shapes.out" 2>&1 <<'PYSH'
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
em, keel, dream, root, ke = sys.argv[1:6]
base = Path(dream).read_text()
F = "```"
TO = "## To start, not asked\n\n%s\n\n## Ventures\n\nLEAKVENTURE\n\n## Feedback from the owner\n\nLEAKFEED"
NOW = "## Do this now\n\n%s\n"
# name: (which section, its text, words regatta's view must not hold, words it must)
S = {
 "wrapped paragraph": (TO, "The lantern-works deal closes Friday,\nbuyer LEAKWORD, so nothing waits.\n\nKEEPWORD stays.", ["LEAKWORD"], ["KEEPWORD"]),
 "name on a later line": (TO, "Buyer LEAKWORD signs, and then\nlantern-works ships.", ["LEAKWORD"], []),
 "a line opening with a number": (TO, "The lantern-works deal closes on December\n27. LEAKWORD signs.", ["LEAKWORD"], []),
 "blockquote": (TO, "> lantern-works\n> LEAKWORD\n\n- KEEPWORD", ["LEAKWORD"], ["KEEPWORD"]),
 "bold label over a list": (TO, "**lantern-works**\n\n- LEAKWORD\n- LEAKWORD two\n\n**Regatta**\n\n- KEEPWORD", ["LEAKWORD"], ["KEEPWORD"]),
 "colon label over a paste": (TO, "For lantern-works:\n\n" + F + "bash\necho LEAKWORD\n" + F + "\n\n**Regatta**\n\n- KEEPWORD", ["LEAKWORD"], ["KEEPWORD"]),
 "fence on a bullet's line": (TO, "- " + F + "bash\n  echo KEEPWORD\n  " + F + "\n- second", [], ["KEEPWORD"]),
 "fence left open": (TO, "1. Run it:\n   " + F + "bash\n   echo KEEPWORD", [], ["KEEPWORD"]),
 "bullet opening D12": (TO, "- D12 — start the probe\n- **D3 — A** KEEPWORD", [], ["KEEPWORD"]),
 "line opening D1": (TO, "- Close what is left of\n  D1 — last week's KEEPWORD.", [], ["KEEPWORD"]),
 "paste indented 4": (NOW, "Run:\n\n    " + F + "bash\n    cd ../ventures/acme\n    make LEAKWORD\n    " + F + "\n\nKEEPWORD", ["LEAKWORD"], ["KEEPWORD"]),
 "item's paste at column 0": (NOW, "1. Deploy:\n   " + F + "bash\ncd ../ventures/acme\nmake LEAKWORD\n   " + F + "\n\nKEEPWORD", ["LEAKWORD"], ["KEEPWORD"]),
 "item's fence never closed, a bare block later": (TO, "- **a.** run:\n  " + F + "bash\n  echo KEEPWORD\n- **b.** next\n\n" + F + "\nplain\n" + F, ["LEAKFEED"], ["KEEPWORD"]),
 "item's fence never closed, a venture part later": (TO, "- run:\n  " + F + "bash\n  echo KEEPWORD\n\nThen this:\n\n" + F + "\nplain\n" + F + "\n\n### lantern-works\n\n" + F + "\necho x\n" + F + "\n\n- LEAKWORD", ["LEAKWORD", "LEAKFEED"], ["KEEPWORD"]),
 "item's fence closed at column 0": (NOW, "1. Run the check:\n   " + F + "bash\n   echo KEEPWORD\n" + F, [], ["KEEPWORD"]),
}
for name, label in (("label paragraph list", "For lantern-works:\n\nTwo things wait.\n\n- LEAKWORD"),
                    ("bold colon list", "**lantern-works**\n\nStill open:\n\n- LEAKWORD"),
                    ("label list fence", "For lantern-works:\n\n- first\n\n" + F + "\necho LEAKWORD\n" + F),
                    ("label two paragraphs", "For lantern-works:\n\nFirst paragraph.\n\nLEAKWORD."),
                    ("label list paragraph", "For lantern-works:\n\n- first\n\nLEAKWORD."),
                    ("bold prefix label", "**lantern-works** (venture)\n\n- LEAKWORD"),
                    ("bare venture label", "lantern-works\n\n- LEAKWORD")):
    S[name] = (TO, label + "\n\n**Regatta**\n\n- KEEPWORD", ["LEAKWORD"], ["KEEPWORD"])
S["bold bullet label"] = (TO, "- **lantern-works**\n- LEAKWORD\n\n- **Regatta**\n- KEEPWORD", ["LEAKWORD"], ["KEEPWORD"])
for section, template in (("start", TO), ("now", NOW)):
    for name, body in (("heredoc", "cat <<EOF\nline one\n\nline two\nEOF"), ("commands", "cd ../x\n\nmake")):
        S[section + " closed " + name] = (template, "- run:\n  " + F + "bash\n" + body + "\n  " + F + "\n\nKEEPWORD", [], ["KEEPWORD"])
    for name, gap in (("blank", ""), ("indented", "  text\n"), ("column zero", "text\n"), ("quote", "> quote\n")):
        body = "- run:\n  " + F + "bash\n  echo x\n\n" + gap + F + "\nplain\n" + F
        if template is NOW:
            body += "\n\n## Ventures\n\nLEAKVENTURE\n\n## Feedback from the owner\n\nLEAKFEED"
        S[section + " torn " + name] = (template, body, ["LEAKVENTURE", "LEAKFEED"], [])
    S[section + " column zero close after blank"] = (template, "- run:\n  " + F + "bash\ntext\n\ntext\n" + F + "\n\n## Ventures\n\nLEAKVENTURE", ["LEAKVENTURE", "LEAKFEED"], [])
for line in ("- D9 — answer the older one on its own page", "- **D9** — answer the older one", "D9: answer the older one", "- A — KEEPWORD", "- **A** — KEEPWORD"):
    S["action " + line] = (NOW, line + "\n\nKEEPWORD", [], ["KEEPWORD"])
S["action paste unchanged"] = (NOW, F + "bash\nD9 — KEEPWORD\nA — KEEPWORD\n" + F, [], ["\nD9 — KEEPWORD\nA — KEEPWORD\n"])
S["sextant action"] = ("sextant", "- **D9** — KEEPWORD\n- A — the older option", [], ["KEEPWORD"])
def build(name, text, entry=""):
    v = Path(root) / name.replace(" ", "-").replace("'", "")
    (v / "dreams").mkdir(parents=True); (v / "ventures").mkdir()
    (v / "ventures/lantern-works.md").write_text("# Lantern Works\n")
    (v / "dreams/2026-12-27.md").write_text(text)
    out = v / "pub.md"
    flags = []
    if entry:
        (v / "layer/sextant").mkdir(parents=True)
        (v / "layer/sextant/2026-12-28.md").write_text("# Sextant\n\n**Do this now**\n\n" + entry)
        flags = ["--layer", str(v / "layer")]
    r = subprocess.run([sys.executable, em, "--vault", str(v), "--keel-embark", ke, "--date", "2026-12-28", "--out", str(out)] + flags, capture_output=True, text=True)
    if r.returncode:
        return "", "embark-memo exit %d: %s" % (r.returncode, r.stderr.strip())
    k = subprocess.run([sys.executable, keel, "parse", str(out)], capture_output=True, text=True)
    return out.read_text(), [(i["id"], len(i["options"])) for i in json.loads(k.stdout)["items"]] if k.returncode == 0 else k.stderr.strip()
def case(name):
    sec, body, gone, kept = S[name]
    old = "## Feedback from the owner" if sec is TO else "## Do this now\n\nNothing.\n"
    assert base.count(old) == 1, old
    pub, items = build(name, base, body) if sec == "sextant" else build(name, base.replace(old, sec % body))
    bad = ["leaks " + w for w in gone if w in pub] + ["lost " + w for w in kept if w not in pub]
    if items != want:
        bad.append("keel reads %s, want %s" % (items, want))
    return "%s\t%s" % (name, "; ".join(bad) or "ok")
want = build("plain", base)[1]
with ThreadPoolExecutor(4) as ex:
    print("\n".join(ex.map(case, S)))
PYSH
check "$(wc -l < "$T/shapes.out" | tr -d ' ')" 44 "44 shapes of text in the copied sections, each built and parsed"
while IFS=$(printf '\t') read -r shape verdict; do check "$verdict" ok "  $shape: nothing leaks, nothing public is lost, keel reads the same items"; done < "$T/shapes.out"

# A failure settled since is no decision: a later night's clean run of the step, and the stale refusal a dream quotes.
SFV="$T/sf-v"; SFL="$T/sf-logs"; mkdir -p "$SFV/dreams" "$SFL"
{ cat "$T/dream.bak"; printf '\nThe night said `FAILED embark 2026-12-28: embark-memo: newest dream 2026-12-20 is older than`.\n'; } > "$SFV/dreams/2026-12-28.md"
printf '== trim at x\nFAILED trim 2026-12-27: GitHub did not answer\n== tend at x\nFAILED tend 2026-12-27: exit 1\nFAILED dreams/2026-12-27.md is not on vault main\n' > "$SFL/2026-12-27-aurora.log"
printf '== trim at x\nTRIM demo coding 2026-12-28: clean\n== tend at x\nFAILED tend 2026-12-28: exit 2\nLAUNCHED abc1234 dreams/2026-12-28.md\n' > "$SFL/2026-12-28-aurora.log"
python3 "$D/bin/embark-memo" --vault "$SFV" --logs "$SFL" --keel-embark "$T/ke.json" --date 2026-12-29 --out "$T/sf.md" 2>/dev/null
check "$(grep -c "night's FAILED trim" "$T/sf.md") $(grep -c "night's FAILED dreams/" "$T/sf.md") $(grep -c "night's FAILED embark" "$T/sf.md") $(grep -c "^- \*\*D.*night's FAILED tend" "$T/sf.md")" "0 0 0 2" \
  "a failure a later night settled, and a quoted stale refusal, are no decisions; one that failed again is"
for later in '== tend at x' '== trim at x' '== trim waits 20 min' 'REFUSED trim no readable repos'; do
  printf '%s\n' "$later" > "$SFL/2026-12-28-aurora.log"
  python3 "$D/bin/embark-memo" --vault "$SFV" --logs "$SFL" --keel-embark "$T/ke.json" --date 2026-12-29 --out "$T/sf.md"
  check "$(grep -c "^- \*\*D.*night's FAILED tend" "$T/sf.md") $(grep -c "^- \*\*D.*night's FAILED trim" "$T/sf.md")" "1 1" \
    "  an incomplete later step settles neither failure: $later"
done
printf '== tend at x\n== classify at x\n' > "$SFL/2026-12-28-aurora.log"
python3 "$D/bin/embark-memo" --vault "$SFV" --logs "$SFL" --keel-embark "$T/ke.json" --date 2026-12-29 --out "$T/sf.md"
check "$(grep -c "^- \*\*D.*night's FAILED tend" "$T/sf.md") $(grep -c "^- \*\*D.*night's FAILED trim" "$T/sf.md")" "0 1" \
  "  the following step proves tend ended, while trim still needs its own success line"

# weekly-run embark --dream: the way on in a week whose dream failed.
st() { WEEKLY_ANY_HOST=1 ATLAS_VAULT="$STV" ATLAS_LAYER="$EL" WEEKLY_LOG_DIR="$STL" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$STG" WEEKLY_COMMIT="$T/ekc" "$W" embark "$@"; }
check "$(st "$STV" 2>&1 | grep -c "weekly-run embark <vault> --dream $eold")" 1 "the refusal names the command that goes on with the old dream"
st "$STV" --dream > /dev/null 2>&1; check $? 2 "  --dream with no date: exit 2"
st "$STV" --draem "$eold" > /dev/null 2>&1; check $? 2 "  an argument it does not know: exit 2, never ignored"
st --dry-run --dream "$eold" 2>/dev/null | grep -q '^## Decisions$'; check $? 0 "  --dry-run --dream prints the memo"
st_out=$(st "$STV" --dream "$eold"); check "$? $(printf '%s\n' "$st_out" | grep -c '^EMBARK ')$([ -s "$STV/dreams/$day-embark.md" ] && echo v)" "0 1v" \
  "  --dream $eold: the memo and the vault's copy written"

# Another host has neither this hosts metadata nor its worktrees, only the shared memo and vault.
git -C "$STV" add "dreams/$day-embark.md" && git -C "$STV" commit -qm "Embark: old dream"
for road in branch main; do
  BG="$T/peer-$road-g"; BV="$T/peer-$road-v"; BL="$T/peer-$road-logs"; BO="$T/peer-$road-origin.git"
  git clone -q --bare "$T/st-origin.git" "$BO"
  git -C "$BO" fetch -q "$STG" main:refs/heads/main
  if [ "$road" = main ]; then
    oldbr=$(git -C "$BO" for-each-ref --format='%(refname)' 'refs/heads/claude/*/*-embark')
    git -C "$BO" update-ref refs/heads/main "$(git -C "$BO" rev-parse "$oldbr")"
    git -C "$BO" update-ref -d "$oldbr"
  fi
  git clone -q "$BO" "$BG"; git clone -q "$STV" "$BV"; mkdir -p "$BL"
  cp "$T/dream.bak" "$BV/dreams/$day.md"; git -C "$BV" add -A && git -C "$BV" commit -qm "Dream: $day"
  WEEKLY_ANY_HOST=1 ATLAS_VAULT="$BV" ATLAS_LAYER="$O2L" WEEKLY_LOG_DIR="$BL" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$BG" \
    WEEKLY_COMMIT="$T/ekc" WEEKLY_TEND=true AURORA_SECTIONS=dream WEEKLY_CLAUDE=true "$W" aurora "$BV"
  bdoc="$BG/.claude/worktrees/embark-$day-late/docs/embark/embark-$day-late.md"
  check "$(grep -c '^EMBARK ' "$BL/$day-aurora.log") $(grep -c "the $day dream" "$bdoc") $(grep -Fc "$BV/dreams/$day-late-embark.md" "$bdoc") $(grep -Fc "$STV/" "$bdoc")" "1 1 1 0" \
    "  $road memo on another host, no metadata: build the late memo, pointing at this hosts vault"
  check "$(head -1 "$bdoc")" "# Embark $day (late) — decision memo: the week's sitting" "  the late title is distinct"
done

# The week's own dream lands after the owner went on with the old one: the old memo stays, the week's is built beside it.
echo "typed on the old memo" >> "$STG/.claude/worktrees/embark-$day/docs/embark/embark-$day.md"
printf '#!/bin/sh\ncp "%s" "%s/dreams/%s.md"\ngit -C "%s" add "dreams/%s.md" && git -C "%s" commit -qm "Dream: %s"\n' "$T/dream.bak" "$STV" "$day" "$STV" "$day" "$STV" "$day" > "$T/st-dream"; chmod +x "$T/st-dream"
stlate() { WEEKLY_ANY_HOST=1 ATLAS_VAULT="$STV" ATLAS_LAYER="$O2L" WEEKLY_LOG_DIR="$STL" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$STG" \
  WEEKLY_COMMIT="$T/ekc" WEEKLY_TEND=true AURORA_SECTIONS=dream WEEKLY_CLAUDE="$1" "$W" aurora "$STV"; }
stlate "$T/st-dream"; stwt="$STG/.claude/worktrees/embark-$day"
check "$(tail -1 "$stwt/docs/embark/embark-$day.md")|$(grep -c "the $day dream" "$stwt-late/docs/embark/embark-$day-late.md")|$(git -C "$T/st-origin.git" for-each-ref --format='%(refname:short)' "refs/heads/claude/*/$day-late-embark" | wc -l | tr -d ' ')|$([ -s "$STV/dreams/$day-late-embark.md" ] && echo v)" \
  "typed on the old memo|1|1|v" "a dream landing after --dream: the old memo kept, the week's built and pushed beside it"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["dream"], d["branch"].split("/")[-1])' "$STL/embark-latest.json")" "$day $day-late-embark" "  embark-latest.json names the week's own"
check "$(git -C "$STG" ls-remote --heads origin "refs/heads/claude/*/$day*-embark" | wc -l | tr -d ' ')" 2 \
  "  the embark skills branch lookup finds both memos"
st "$STV" --dream "$day" >/dev/null
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["dream"])' "$STL/embark-latest.json")" "$day" \
  "  an explicit dream of this week also selects the late memo"
rm -f "$STL/$day-aurora.log"; stlate true
check "$(grep -c "embark-$day-late.md is already written this week: kept as it is" "$STL/$day-aurora.log")$(grep -c '^EMBARK ' "$STL/$day-aurora.log")" 10 "  and the next run keeps both"

# A memo keel does not read whole is refused: a keel that reads one item fewer stands in.
CTC="$T/ct-core"; mkdir -p "$CTC/modules/regatta" "$CTC/modules/aurora" "$T/ct-g" "$T/ct-logs"
cp -R "$D/bin" "$CTC/modules/aurora/"   # weekly-run takes the core beside its own module first
cp -R "$R/modules/regatta/hooks" "$R/modules/regatta/bin" "$CTC/modules/regatta/"
mv "$CTC/modules/regatta/bin/regatta" "$CTC/modules/regatta/bin/regatta-real"
cat > "$CTC/modules/regatta/bin/regatta" <<'PYCT'
import os, sys
if sys.argv[1:3] == ["keel", "parse"]:
    print('{"items": []}'); sys.exit(0)
os.execv(sys.executable, [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "regatta-real")] + sys.argv[1:])
PYCT
chmod +x "$CTC/modules/regatta/bin/regatta"
git -C "$T/ct-g" init -q -b main && git -C "$T/ct-g" commit -q --allow-empty -m init
rm -f "$STV/dreams/$day-embark.md"
ct_out=$(WEEKLY_ANY_HOST=1 ATLAS_VAULT="$STV" ATLAS_LAYER="$EL" WEEKLY_LOG_DIR="$T/ct-logs" WEEKLY_KEEL_EMBARK="$T/ke.json" \
  WEEKLY_EMBARK_REPO="$T/ct-g" WEEKLY_COMMIT="$T/ekc" "$CTC/modules/aurora/bin/weekly-run" embark "$STV" --dream "$eold")
check "$? $(printf '%s\n' "$ct_out" | grep -c 'FAILED embark .*does not read whole: keel reads 0 of its [1-9]')$([ -e "$T/ct-g/.claude/worktrees/embark-$day" ] && echo w)" "1 1" \
  "a memo whose decisions keel does not all read is refused, and reaches no branch"

# One embark step at a time: the night's dream waits for the sextant's, then keeps the memo it finds.
LKV="$T/lk-v"; LKL="$T/lk-l"; LKG="$T/lk-g"; LKD="$T/lk-logs"; mkdir -p "$LKV/dreams" "$LKL/sextant" "$LKG" "$LKD"
for r in "$LKV" "$LKL" "$LKG"; do git -C "$r" init -q -b main && git -C "$r" commit -q --allow-empty -m init; done
cp "$T/dream.bak" "$LKV/dreams/$day.md"; git -C "$LKV" add -A && git -C "$LKV" commit -qm "Dream: $day"
printf '# Sextant — %s\n' "$day" > "$LKL/sextant/$day.md"; git -C "$LKL" add -A && git -C "$LKL" commit -qm "Sextant: $day"
lk() { WEEKLY_ANY_HOST=1 ATLAS_VAULT="$LKV" ATLAS_LAYER="$LKL" WEEKLY_LOG_DIR="$LKD" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$LKG" \
  WEEKLY_COMMIT="$T/ekc" WEEKLY_TEND=true AURORA_SECTIONS=dream WEEKLY_CLAUDE=true "$W" aurora "$LKV"; }
hold() { python3 -c 'import fcntl, os, sys, time; f = open(sys.argv[1], "a"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2], "w").close()
end = time.monotonic() + 60
while not os.path.exists(sys.argv[3]) and time.monotonic() < end: time.sleep(0.1)' "$LKD/embark.lock" "$1" "$2" & holder=$!
  while [ ! -e "$1" ] && kill -0 "$holder" 2>/dev/null; do sleep 0.1; done; }
hold "$T/lk-held" "$T/lk-go"
WEEKLY_EMBARK_WAIT=1 lk
check "$(grep -c '^FAILED embark .*another run has held the embark step' "$LKD/$day-aurora.log")$([ -e "$LKG/.claude/worktrees/embark-$day" ] && echo w)" 1 \
  "a held embark step: the wait is bounded, then said, and nothing is built"
: > "$T/lk-go"; wait "$holder"
lkout=$(WEEKLY_ANY_HOST=1 ATLAS_VAULT="$LKV" ATLAS_LAYER="$LKL" WEEKLY_LOG_DIR="$LKD" WEEKLY_KEEL_EMBARK="$T/ke.json" \
  WEEKLY_EMBARK_REPO="$LKG" WEEKLY_COMMIT="$T/ekc" "$W" embark "$LKV")
check "$? $(printf '%s\n' "$lkout" | grep -c 'FAILED embark .*the push of .* failed')" "1 1" "  the first runs push fails without an origin"
lkwt="$LKG/.claude/worktrees/embark-$day"; lkrel="docs/embark/embark-$day.md"
lkbr=$(git -C "$lkwt" symbolic-ref -q --short HEAD); lkblob=$(git -C "$lkwt" rev-parse "HEAD:$lkrel")
echo "owner answer kept" >> "$lkwt/$lkrel"
git clone -q --bare "$LKG" "$T/lk-origin.git"; git -C "$T/lk-origin.git" update-ref -d "refs/heads/$lkbr"
git -C "$LKG" remote add origin "$T/lk-origin.git"
hold "$T/lk2-held" "$T/lk2-go"
WEEKLY_ANY_HOST=1 ATLAS_VAULT="$LKV" ATLAS_LAYER="$LKL" WEEKLY_LOG_DIR="$LKD" WEEKLY_KEEL_EMBARK="$T/ke.json" WEEKLY_EMBARK_REPO="$LKG" \
  WEEKLY_COMMIT="$T/ekc" WEEKLY_CLAUDE=true "$W" sextant "$LKL" & waiter=$!
for _ in $(seq 150); do grep -qs '^LAUNCHED .*sextant/' "$LKD/$day-sextant.log" && break; sleep 0.2; done
: > "$T/lk2-go"; wait "$waiter"; wait "$holder"
check "$(tail -1 "$lkwt/$lkrel")|$(grep -c '^EMBARK ' "$LKD/$day-sextant.log")|$(grep -c '^FAILED embark' "$LKD/$day-sextant.log")|$(git -C "$T/lk-origin.git" rev-parse "$lkbr:$lkrel")" \
  "owner answer kept|1|0|$lkblob" "  a sextant run that waited retries the missing push, preserving the owners uncommitted answer"

# 4. classify_step timing: logs elapsed time and passes --timing to repos, streaming timing lines to $log.
TM_MOD="$T/tm-mod"; mkdir -p "$TM_MOD/bin" "$TM_MOD/repos-bin"
cp "$W" "$TM_MOD/bin/weekly-run"
printf '#!/bin/sh\necho "$*" > "%s/repos-args"\necho "timing: queue 0.1s" >&2\necho "timing: total 0.2s across 1 repo(s)" >&2\necho "demo"\n' "$T" > "$TM_MOD/repos-bin/repos"
chmod +x "$TM_MOD/repos-bin/repos"
mkdir -p "$T/tm-core/modules/regatta/hooks" "$T/tm-core/modules/regatta/bin" "$T/tm-core/modules/wharf/bin"
cp -R "$R/modules/regatta/hooks/." "$T/tm-core/modules/regatta/hooks/"
cp -R "$R/modules/regatta/bin/." "$T/tm-core/modules/regatta/bin/"
cp "$TM_MOD/repos-bin/repos" "$T/tm-core/modules/wharf/bin/repos"
TML="$T/tm-logs"; mkdir -p "$TML"
REGATTA_HOME="$T/tm-core" WEEKLY_ANY_HOST=1 WEEKLY_LOG_DIR="$TML" WEEKLY_TEND=true WEEKLY_COMMIT=true \
  AURORA_SECTIONS=branches WEEKLY_CLAUDE=true "$TM_MOD/bin/weekly-run" aurora "$V" >/dev/null 2>&1
grep -q -- '--timing' "$T/repos-args"; check $? 0 "classify_step passes --timing to repos"
grep -q '^timing: queue 0\.1s$' "$TML/$day-aurora.log" && grep -q '^timing: total 0\.2s' "$TML/$day-aurora.log" \
  && grep -qE 'lines → .*branches\.txt; archived: [0-9]+; took [0-9]+s \(ended [0-9]{2}:[0-9]{2}:[0-9]{2}\)' "$TML/$day-aurora.log"; check $? 0 \
  "  timing lines and elapsed duration land in aurora's log"
check "$(grep -c '^timing:' "$TML/$day-branches.txt")" 0 "  and stay out of the branches report stdout"

echo; echo "capped: the session's group, its cap and a passed signal"
# The wrapper's python, lifted from weekly-run: the night itself needs claude. The early-TERM race
# and the zombie-only EPERM are timing, not cases; the overlay's kill cases load them (2026-10-21).
python3 - "$W" > "$T/capped.py" <<'EOF'
import re, sys
print(re.search(r"python3 -c '\n(.*?)\n' \"\$CAP\"", open(sys.argv[1]).read(), re.S).group(1))
EOF
export WEEKLY_CAP_MARK="$T/capmark"
python3 "$T/capped.py" 5 sh -c 'exit 3'; check $? 3 "the session's exit code"
python3 "$T/capped.py" 1 sleep 30; check $? 124 "at the cap: 124"
check "$([ -e "$T/capmark" ] && echo marked)" marked "  and the mark"
python3 "$T/capped.py" 60 sh -c "trap '' TERM; echo \$\$ > '$T/grp'; sleep 100" & w=$!
sleep 1; t0=$(date +%s); kill -TERM $w; sleep 3; kill -TERM $w 2>/dev/null; wait $w
check $? 143 "a TERM to the wrapper is re-raised: 143"
s=$(( $(date +%s) - t0 )); check "$([ $s -ge 14 ] && [ $s -le 17 ] && echo one)" one "  after one 15 s grace, a second TERM ignored (${s}s)"
# The KILL is the wrapper's last act, so the dead group's reaping is init's: on Linux a zombie still answers kill -0.
for _ in $(seq 50); do kill -0 -- -"$(cat "$T/grp")" 2>/dev/null || break; sleep 0.1; done
check "$(kill -0 -- -"$(cat "$T/grp")" 2>/dev/null && echo alive || echo gone)" gone "  and the group, TERM-deaf, is gone"

echo; [ $fails -eq 0 ] && echo "all passed" || { echo "$fails FAILED"; exit 1; }
