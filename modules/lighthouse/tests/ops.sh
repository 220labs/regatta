#!/usr/bin/env bash
# lighthouse's bin/ops (lighthouse-ops S1, S2, S4, S5; the issue loop's S7): the desk's token wall — read only in the desk's own job,
# from a local 0700 dir and a 0600 file, never a link — and `ops usage` against stubbed GitHub and
# CircleCI answers (a driver replaces ops.http_get in-process: no network, no port). The pick's own
# cases are wharf's tests/test_ci_provider.sh. Scratch HOME and config dir; every name made up.
#   bash modules/lighthouse/tests/ops.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_UNATTENDED   # the other unattended marker, which the loop above never names (AGENTS.md's trap: a suite that tests attended behaviour)
unset AUTOFINISH_CALLER_UNATTENDED   # unattended_caller() reads it too: `ops arm`'s attended case would refuse under it
unset LIGHTHOUSE_DESK LIGHTHOUSE_JUDGE_READ REGATTA_HOME
unset CODEX_SESSION_ID CODEX_THREAD_ID CODEX_CI AGY_SESSION_ID AGY_CLI ANTIGRAVITY_CONVERSATION_ID GEMINI_CLI GEMINI_SESSION_ID GEMINI_CLI_HOME WEEKLY_RUN SKIPPER_SCOPE
C="$(cd "$(dirname "$0")/.." && pwd)"; OPS="$C/bin/ops"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export HOME="$T/home" REGATTA_CONFIG="$T/config"
mkdir -p "$HOME" "$(cfg_own regatta)" "$(cfg_own lighthouse)" "$T/logs"
printf '%s\n' "$T/logs" > "$(cfg_own regatta/log-dir)"
fails=0
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:300}]"; fails=$((fails+1));; esac; }
TOK="fake-desk-token-0123456789"; CTOK="cci_FAKECIRCLETOKEN987"
SD="$(cfg_own lighthouse/secrets)"; TF="$SD/ops.env"
cat > "$(cfg_own lighthouse/ci-budgets.json)" <<'EOF'
{"accounts": {"gh-user": {"provider": "github", "user": "acme", "month_minutes": 3000},
 "gh-org": {"provider": "github", "org": "acme-org", "month_minutes": 2000},
 "cci": {"provider": "circleci", "org_slug": "gh/acme", "month_credits": 30000, "week_share": 0.3}}}
EOF
# The driver: ops loaded from its file, http_get answering from $T/answers.json by URL substring and
# logging each URL and its headers to $T/calls; then `ops <args>` through its main.
cat > "$T/drive.py" <<'PY'
import importlib.machinery, importlib.util, json, sys, time
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec)
loader.exec_module(ops)
answers = json.load(open(sys.argv[2]))
def http_get(url, headers):
    with open(sys.argv[3], "a") as f:
        f.write(json.dumps({"url": url, "headers": headers}) + "\n")
    for k, v in answers.items():
        if k in url:
            return v[0], v[1]
    return 404, None
ops.http_get = http_get
if len(sys.argv) > 5 and sys.argv[4] == "--tool":
    ops.common.tool = lambda name: sys.argv[5]
    sys.exit(ops.main(sys.argv[6:]))
sys.exit(ops.main(sys.argv[4:]))
PY
today=$(python3 -c 'import time; print(time.strftime("%Y-%m-%d", time.gmtime()))')
ym=$(python3 -c 'import time; t=time.gmtime(); print("year=%d&month=%d" % (t.tm_year, t.tm_mon))')
# the month the week's first day falls in, when it is not this one: answered empty (a stub for every date)
pym=$(python3 -c 'import time; t=time.gmtime(time.time()-6*86400); print("year=%d&month=%d" % (t.tm_year, t.tm_mon))')
[ "$pym" = "$ym" ] && pym=none
old=$(python3 -c 'import time; print(time.strftime("%Y-%m-%d", time.gmtime(time.time()-20*86400)))')
cat > "$T/answers.json" <<EOF
{"/users/acme/settings/billing/usage?${ym}": [200, {"usageItems": [
   {"date": "${today}T00:00:00Z", "product": "actions", "sku": "actions_linux", "quantity": 100, "unitType": "Minutes", "netAmount": 0},
   {"date": "${old}T00:00:00Z", "product": "actions", "sku": "actions_linux", "quantity": 40, "unitType": "Minutes", "netAmount": 0},
   {"date": "${today}T00:00:00Z", "product": "actions", "sku": "actions_macos", "quantity": 3, "unitType": "Minutes", "netAmount": 0.12},
   {"date": "${today}T00:00:00Z", "product": "packages", "sku": "packages_storage", "quantity": 9, "unitType": "GigabyteHours", "netAmount": 0}]}],
 "/users/acme/settings/billing/usage?${pym}": [200, {"usageItems": []}],
 "/organizations/acme-org/settings/billing/usage": [403, null],
 "reporting-window=last-30-days": [200, {"org_data": {"metrics": {"total_credits_used": 1200}}}],
 "reporting-window=last-7-days": [200, {"org_data": {"metrics": {"total_credits_used": 300}}}]}
EOF
ops() { : > "$T/calls"; python3 "$T/drive.py" "$OPS" "$T/answers.json" "$T/calls" "$@"; }
field() { python3 -c 'import json,sys; d=json.load(sys.stdin)
for k in sys.argv[1].split("."): d=d[k]
print(d)' "$1"; }

echo "ops: the token wall"
ops usage --json > "$T/out" 2>&1; check "$?" "0" "outside the desk's job: usage still prints"
check "$(field accounts.gh-user.state < "$T/out")" "refused" "…every account refused the token"
grep -q "not the desk's job (LIGHTHOUSE_DESK=1 unset)" "$T/out"; check "$?" "0" "…saying the token is read in the desk's job only"
check "$(wc -l < "$T/calls" | tr -d ' ')" "0" "…and nothing is asked of GitHub or CircleCI"
ops usage --write > "$T/out" 2>&1; check "$?" "2" "--write outside the job: refused"
check "$(test -e "$T/logs/ci-usage.json" && echo there || echo absent)" "absent" "…no usage file written"
export LIGHTHOUSE_DESK=1
CLAUDE_CODE_SESSION_ID=s-1 ops usage --json > "$T/out" 2>&1
grep -q "a Claude Code session is never handed the desk's token" "$T/out"; check "$?" "0" "the marker beside a session id: refused"
CLAUDE_UNATTENDED=1 ops usage --json > "$T/out" 2>&1
check "$(field accounts.gh-user.state < "$T/out")" "refused" "…beside CLAUDE_UNATTENDED too"
ops usage --json > "$T/out" 2>&1
check "$(field accounts.gh-user.state < "$T/out") $(field token.github < "$T/out")" "absent absent" "the desk's job, no token file: absent"
mkdir -p "$SD"; chmod 755 "$SD"; printf 'GITHUB_TOKEN=%s\nCIRCLECI_TOKEN=%s\n' "$TOK" "$CTOK" > "$TF"; chmod 600 "$TF"
ops usage --json > "$T/out" 2>&1
grep -q 'must be this user.s and 700, not 755' "$T/out"; check "$?" "0" "the dir open to others: refused"
chmod 700 "$SD"; chmod 644 "$TF"; ops usage --json > "$T/out" 2>&1
grep -q 'must be this user.s and 600, not 644' "$T/out"; check "$?" "0" "the file readable by others: refused"
mv "$TF" "$T/real.env"; chmod 600 "$T/real.env"; ln -s "$T/real.env" "$TF"; ops usage --json > "$T/out" 2>&1
grep -q 'ops.env is a link' "$T/out"; check "$?" "0" "the file a link (into a drive, say): refused"
rm "$TF"; mv "$SD" "$T/sd.real"; mkdir -p "$T/sd.real"; ln -s "$T/sd.real" "$SD"; ops usage --json > "$T/out" 2>&1
grep -q 'secrets is a link\|a folder above it is a link' "$T/out"; check "$?" "0" "the dir a link: refused"
rm "$SD"; mkdir -m 700 "$SD"; mv "$T/real.env" "$TF"; chmod 600 "$TF"
mv "$(cfg_own lighthouse)" "$T/lh.real"; ln -s "$T/lh.real" "$(cfg_own lighthouse)"; ops usage --json > "$T/out" 2>&1
grep -q 'a folder above it is a link' "$T/out"; check "$?" "0" "a folder above the dir a link (lighthouse/ into a drive): refused (landing review)"
rm "$(cfg_own lighthouse)"; mv "$T/lh.real" "$(cfg_own lighthouse)"

echo "ops usage: GitHub's billing usage and CircleCI's insights"
ops usage --json > "$T/out" 2>&1; check "$?" "0" "the token in place: usage read"
check "$(field accounts.gh-user.state < "$T/out") $(field accounts.gh-user.month_used < "$T/out") $(field accounts.gh-user.week_used < "$T/out") $(field accounts.gh-user.net_amount < "$T/out")" \
  "ok 170.0 130.0 0.12" "the user's Actions minutes: a macOS minute weighed 10, the week the last seven days, netAmount summed, storage left out"
check "$(field accounts.gh-org.state < "$T/out")" "refused" "the org's endpoint answering 403: refused"
check "$(field token.github < "$T/out")" "ok" "…the token's standing ok while one account reads it"
check "$(field accounts.cci.month_used < "$T/out") $(field accounts.cci.week_used < "$T/out") $(field token.circleci < "$T/out")" "1200.0 300.0 ok" "CircleCI: 30 days and, for a week share, 7"
nu=1; [ "$pym" = none ] || nu=2   # days 1-6 of a month read last month too (the second landing review)
check "$(grep -c "/users/acme/settings/billing/usage?year=" "$T/calls") $(grep -c '/organizations/acme-org/settings/billing/usage?year=' "$T/calls")" "$nu 1" "the user and the org forms of the endpoint"
check "$(python3 -c 'import json,sys; c=[json.loads(l) for l in open(sys.argv[1])]; print(sorted({(x["headers"].get("Authorization") or x["headers"].get("Circle-Token")) for x in c}))' "$T/calls")" \
  "['Bearer $TOK', '$CTOK']" "the tokens go in a request header"
check "$(grep -c "$TOK\|$CTOK" "$T/out")" "0" "…and never into the output"
ops usage --write --json > "$T/out" 2> "$T/err"; check "$(python3 -c 'import json,sys; json.load(open(sys.argv[1])); print("json")' "$T/out" 2>&1)" "json" "--write --json: stdout is the JSON alone, the wrote line on stderr"
ops usage --write > "$T/out" 2>&1; check "$?" "0" "--write in the desk's job"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["accounts"]["gh-user"]["state"])' "$T/logs/ci-usage.json")" "ok" "…the usage file the pick reads"
check "$(grep -c "$TOK\|$CTOK" "$T/logs/ci-usage.json" "$T/out" | awk -F: '{s+=$2} END {print s}')" "0" "…holding no token text, nor the output"
grep -q "lighthouse/guarded-dirs does not list $SD" "$T/out"; check "$?" "0" "the token's dir not guarded: said"
printf '%s\n' "$SD" > "$(cfg_own lighthouse/guarded-dirs)"; ops usage > "$T/out" 2>&1
grep -q "guarded-dirs does not list" "$T/out"; check "$?" "1" "…and not once it is listed"
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["/users/acme/settings/billing/usage?"+sys.argv[2]]=[200,{"message":"not on the enhanced billing platform"}]; json.dump(a,open(sys.argv[1],"w"))' "$T/answers.json" "$ym"
ops usage --json > "$T/out" 2>&1
check "$(field accounts.gh-user.state < "$T/out")" "unread" "an answer without usageItems: unread, never a zero"

cat > "$T/month.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1]); spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec); loader.exec_module(ops)
def item(date, q): return {"date": date, "product": "actions", "sku": "actions_linux", "quantity": q, "unitType": "minutes", "netAmount": 0}
ans = {"year=2026&month=11": [item("2026-11-01", 10), item("2026-11-02", 5)], "year=2026&month=10": [item("2026-10-20", 99), item("2026-10-29", 7)]}
ops.http_get = lambda url, h: next(((200, {"usageItems": v}) for k, v in ans.items() if k in url), (404, None))
r = ops.github_usage({"user": "acme"}, "t", 1793664000)   # 2026-11-02, the week from 2026-10-27
print(r["month_used"], r["week_used"])
PY
check "$(python3 "$T/month.py" "$OPS" | head -1)" "15.0 22.0" "a week across the month's start: last month's days in the week, never in the month"
check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("ops", sys.argv[1]); o=u.module_from_spec(u.spec_from_loader("ops", l)); l.exec_module(o); o.peer_json=lambda *a, **k: ({"room": False, "sample": {"disk": 1.0}, "reason": "no room: 1 GB free on disk"}, None); print(o.read_mem())' "$OPS")" \
  "(None, 'no room: 1 GB free on disk')" "a headroom refusal with no memory reading (a full disk): the memory unread, never null figures"
check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("ops", sys.argv[1]); o=u.module_from_spec(u.spec_from_loader("ops", l)); l.exec_module(o); print(o.http_get("http://example.com/x", {"Authorization": "Bearer t"}))' "$OPS")" \
  "(0, None)" "a plain-http base URL off this host carries no token: refused"
check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("ops", sys.argv[1]); o=u.module_from_spec(u.spec_from_loader("ops", l)); l.exec_module(o); print([o.http_get(x, {}) for x in sys.argv[2:]])' "$OPS" http://localhost.attacker.example/x http://127.0.0.1.nip.io/x http://localhost@attacker.42/x)" \
  "[(0, None), (0, None), (0, None)]" "…nor to a host that only starts like this one's (the second landing review)"

echo "ops pick: usage first, then ci-provider per repo, the marker stripped"
printf '#!/bin/sh\nprintf "%%s|%%s\\n" "$*" "${LIGHTHOUSE_DESK:-unset}" >> "%s"\n[ "$WHARF_READ_TOKEN" = "%s" ] && echo tok >> "%s.tok"\nexit 0\n' "$T/cp.calls" "$TOK" "$T/cp.calls" > "$T/cp"; chmod +x "$T/cp"
: > "$T/calls"; python3 "$T/drive.py" "$OPS" "$T/answers.json" "$T/calls" --tool "$T/cp" pick --apply "$T/r1" "$T/r2" > "$T/out" 2>&1
check "$?" "0" "ops pick --apply over two repos"
check "$(cat "$T/cp.calls")" "$T/r1 --pick --usage $T/logs/ci-usage.json --apply|unset
$T/r2 --pick --usage $T/logs/ci-usage.json --apply|unset" "…ci-provider --pick per repo with the desk's usage file, LIGHTHOUSE_DESK never passed on"
check "$(cat "$T/cp.calls.tok" 2>/dev/null)" "tok
tok" "…the desk's GITHUB_TOKEN passed as WHARF_READ_TOKEN, for the two admin reads the gh login cannot make"
printf '#!/bin/sh\nprintf "%%s\\n" "${WHARF_READ_TOKEN:-none}" >> "%s"\n' "$T/cp3.seen" > "$T/cp3"; chmod +x "$T/cp3"
WHARF_READ_TOKEN=old python3 "$T/drive.py" "$OPS" "$T/answers.json" "$T/calls" --tool "$T/cp3" pick "$T/r1" > "$T/out" 2>&1
check "$(cat "$T/cp3.seen")" "$TOK" "…an inherited WHARF_READ_TOKEN is replaced by the desk's, never forwarded"
cp "$TF" "$T/ops.env.keep"; printf 'CIRCLECI_TOKEN=%s\n' "$CTOK" > "$TF"; : > "$T/cp3.seen"
WHARF_READ_TOKEN=old python3 "$T/drive.py" "$OPS" "$T/answers.json" "$T/calls" --tool "$T/cp3" pick "$T/r1" > "$T/out" 2>&1
check "$(cat "$T/cp3.seen")" "none" "…and with no GITHUB_TOKEN in ops.env, none is passed, the inherited one dropped"
cat "$T/ops.env.keep" > "$TF"
printf '#!/bin/sh\ncase "$1" in *r2) exit 2;; *r3) exit 3;; esac\n' > "$T/cp2"; chmod +x "$T/cp2"
python3 "$T/drive.py" "$OPS" "$T/answers.json" "$T/calls" --tool "$T/cp2" pick "$T/r1" "$T/r2" > "$T/out" 2>&1; check "$?" "0" "a repo the pick does not handle (exit 2) is reported, not the job's failure"
grep -q '2 repos — 1 picked or unchanged, 1 refused or not handled, 0 on a failing lane' "$T/out"; check "$?" "0" "…counted in the summary"
python3 "$T/drive.py" "$OPS" "$T/answers.json" "$T/calls" --tool "$T/cp2" pick "$T/r1" "$T/r3" > "$T/out" 2>&1; check "$?" "3" "a repo on a lane its pick refused: exit 3, for the desk to card"
unset LIGHTHOUSE_DESK
python3 "$T/drive.py" "$OPS" "$T/answers.json" "$T/calls" --tool "$T/cp" pick "$T/r1" > "$T/out" 2>&1; check "$?" "2" "ops pick outside the desk's job: refused"

# ---- S2: the sampler ----------------------------------------------------------------------------
# Every peer a stub in $T/tools (the core's tool() replaced in-process), each answering from a file
# the case writes, or failing when $T/fail names it; GitHub's two endpoints from answers.json as above.
TL="$T/tools"; mkdir -p "$TL"
stub() { printf '#!/bin/sh\n[ -e "%s/fail/%s" ] && { echo "%s broke" >&2; exit 7; }\n%s\n' "$T" "$1" "$1" "$2" > "$TL/$1"; chmod +x "$TL/$1"; }
mkdir -p "$T/fail"
stub dispatch-queue 'case "$1" in home) exit "$(cat '"$T"'/q.home)";; list) cat '"$T"'/q.json;; esac'
stub dispatch '[ "$1" = --slots ] && echo "4 6"'
stub headroom 'echo "{\"room\": true, \"sample\": {\"avail\": 51.0, \"swap\": 1.65, \"rate\": 0.0}}"; exit 0'
# account logs its arguments; acct-a's reading was taken at $T/acct.sampled, Orca's agent row at a fixed time, and
# acct-far is a row whose login is not set up here. An uncached call reads acct-a again when $T/probe-ok exists.
stub account 'echo "$*" >> '"$T"'/account.calls; case "$*" in *--cached*) ;; *) [ -e '"$T"'/probe-ok ] && date +%s > '"$T"'/acct.sampled;; esac; printf "%s\n" "[{\"label\": \"acct-a\", \"eligible\": true, \"sampled\": $(cat '"$T"'/acct.sampled), \"limits\": {\"seven_day\": 31, \"five_hour\": 3, \"fable_week\": 0, \"locked\": []}}, {\"label\": \"agy\", \"report\": true, \"eligible\": false, \"sampled\": 1793545472.5, \"limits\": {\"seven_day\": 8, \"five_hour\": 0, \"locked\": []}}, {\"label\": \"acct-far\", \"here\": false, \"eligible\": false, \"sampled\": null, \"limits\": null}]"'
date +%s > "$T/acct.sampled"; : > "$T/account.calls"
stub usage-report 'echo "{\"window\": [\"2026-10-20\", \"2026-10-26\"], \"proxy_usd\": 1000.0}"'
# drain (account-drain S1) logs its arguments and the marker it was handed: ops passes LIGHTHOUSE_DESK to it alone
stub drain 'printf "%s|%s\n" "$*" "${LIGHTHOUSE_DESK:-unset}" >> '"$T"'/drain.calls; echo "drain record: stub recorded"'
echo 0 > "$T/q.home"
cat > "$T/q.json" <<'EOF'
{"entries": [{"state": "queued", "priority": "high"}, {"state": "queued", "priority": "normal"}, {"state": "running", "priority": "normal"}], "unreadable": false, "why": []}
EOF
printf '%s\n' '{"providers": {"anthropic": {"ratio": 0.02}}}' > "$T/ratio.json"; export COST_RATIO="$T/ratio.json"
printf '%s\n' '{"repos": {}, "scopes": {}}' > "$T/repos.json"; export CLAUDE_REPOS_JSON="$T/repos.json"
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["/users/acme/settings/billing/usage?"+sys.argv[2]]=[200,{"usageItems":[{"date":sys.argv[3]+"T00:00:00Z","product":"actions","sku":"actions_linux","quantity":300,"unitType":"Minutes","netAmount":0}]}]; a["/graphql"]=[200,{"data":{"viewer":{"projectsV2":{"totalCount":2}}}}]; json.dump(a,open(sys.argv[1],"w"))' "$T/answers.json" "$ym" "$today"
cat > "$T/sample.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
from pathlib import Path
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec)
loader.exec_module(ops)
answers, calls, tools = json.load(open(sys.argv[2])), sys.argv[3], Path(sys.argv[4])
def answer(url, headers, body=None):
    with open(calls, "a") as f:
        f.write(json.dumps({"url": url, "headers": headers, "body": body}) + "\n")
    for k, v in answers.items():
        if k in url:
            return v[0], v[1]
    return 404, None
ops.http_get = answer
ops.http_post = answer
ops.common.tool = lambda name: (tools / name) if (tools / name).is_file() else None
for k in ("TIMEOUT", "SAMPLE_DEADLINE"):
    if os.environ.get("OPS_" + k):
        setattr(ops, k, float(os.environ["OPS_" + k]))
sys.exit(ops.main(sys.argv[5:]))
PY
smp() { : > "$T/calls"; python3 "$T/sample.py" "$OPS" "$T/answers.json" "$T/calls" "$TL" "$@"; }
last() { tail -n 1 "$T/logs/ops.jsonl" | field "$1"; }
HOSTNAME_=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import common; print(common.host_name())' "$C/lib")
rm -f "$T/logs/ci-usage.json"

echo "ops sample: only the desk's job, only on the ops host"
smp sample > "$T/out" 2>&1; check "$?" "2" "outside the desk's job: refused"
check "$(test -e "$T/logs/ops.jsonl" && echo there || echo absent)" "absent" "…no row written"
export LIGHTHOUSE_DESK=1
smp sample > "$T/out" 2>&1; check "$?" "2" "no lighthouse/ops-host: refused"
grep -q "names no host: the desk is off" "$T/out"; check "$?" "0" "…saying the desk is off"
echo other-host > "$(cfg_own lighthouse/ops-host)"
smp sample > "$T/out" 2>&1; check "$?" "2" "a host that is not the ops host: refused"
grep -q "not lighthouse/ops-host's other-host" "$T/out"; check "$?" "0" "…naming the ops host"
check "$(test -e "$T/logs/ops.jsonl" && echo there || echo absent)" "absent" "…no row written"
check "$(smp is-host > /dev/null 2>&1; echo $?) $(: > "$(cfg_own lighthouse/ops-host)"; smp is-host > /dev/null 2>&1; echo $?)" "3 4" "ops is-host: 3 on another host, 4 when the key names none"
echo "$HOSTNAME_" > "$(cfg_own lighthouse/ops-host)"
check "$(smp is-host > /dev/null 2>&1; echo $?)" "0" "…0 on the ops host"
echo other-host > "$(cfg_own lighthouse/ops-host)"; cp "$T/repos.json" "$T/repos.noroles"
desk() { printf '{"repos": {}, "scopes": {}, "roles": {"desk": %s}}\n' "$1" > "$T/repos.json"; }
desk "[\"$HOSTNAME_\"]"; check "$(smp is-host > /dev/null 2>&1; echo $?)" "0" "the registry's role desk names this host and lighthouse/ops-host another: the line wins"
echo "$HOSTNAME_" > "$(cfg_own lighthouse/ops-host)"
desk "[\"other-host\", \"$HOSTNAME_\"]"; check "$(smp is-host > /dev/null 2>&1; echo $?)" "6" "a standby of the role: is-host 6, though the key names it"
for v in sample ingest overflow judge; do
  smp $v > "$T/out" 2>&1; check "$? $(wc -l < "$T/out" | tr -d ' ') $(grep -c "role desk runs on other-host" "$T/out")" "0 1 1" "…ops $v there: one skip line, exit 0"
done
check "$(test -e "$T/logs/ops.jsonl" && echo there || echo absent)" "absent" "…no row written"
desk '["other-host"]'; check "$(smp is-host > /dev/null 2>&1; echo $?)" "3" "on no list: is-host 3"
desk '[]'; smp sample > "$T/out" 2>&1; check "$? $(grep -c "role desk is closed" "$T/out") $(smp is-host > /dev/null 2>&1; echo $?)" "2 1 4" "a line that does not read: sample refused, is-host 4, never the key"
cp "$T/repos.noroles" "$T/repos.json"

echo "ops sample: a field per read"
smp sample > "$T/out" 2>&1; check "$?" "0" "the desk's job on the ops host: a row"
check "$(wc -l < "$T/logs/ops.jsonl" | tr -d ' ')" "1" "…one line appended to the log dir's ops.jsonl"
check "$(last host) $(last partial) $(last registry)" "$HOSTNAME_ False ok" "host, partial, registry"
check "$(last queue.pending) $(last queue.by_priority.high) $(last queue.by_priority.normal) $(last queue.live)" "2 1 1 1" "queue: pending by priority, live (dispatch-queue's ref)"
check "$(last slots.busy) $(last slots.max)" "4 6" "slots: dispatch --slots"
check "$(tail -n 1 "$T/logs/ops.jsonl" | python3 -c 'import json,sys,os; l=json.load(sys.stdin)["load"]; print(isinstance(l["per_core"], float), l["cores"] == os.cpu_count())')" "True True" "load: the 5-minute load per core"
check "$(last mem.avail) $(last mem.swap_gb) $(last mem.rate) $(last mem.room)" "51.0 1.65 0.0 True" "mem: headroom's sample"
check "$(tail -n 1 "$T/logs/ops.jsonl" | python3 -c 'import json,sys; r=json.load(sys.stdin); print("check" in r, "check" in r["why"])')" "False False" "no check field: check takes no slot, so the sample reads none"
check "$(last weeks.acct-a.weekly) $(last weeks.acct-a.five_hour) $(last weeks.acct-a.fable) $(last weeks.acct-a.eligible)" "31 3 0 True" "weeks: account limits per login label"
check "$(last weeks.acct-a.sampled) $(last weeks.agy.weekly) $(last weeks.agy.report) $(last weeks.agy.eligible)" "$(cat "$T/acct.sampled") 8 True False" \
  "…with when each reading was taken, and Orca's agent as a report row (2026-11-01)"
check "$(cat "$T/account.calls")" "limits --all --orca --cached --json" "…read from the caches, Orca's included; a fresh reading refreshes nothing"
check "$(last cost.week_list) $(last cost.week_effective)" "1000.0 20.0" "cost: the week's list price and its effective figure by the core's ratio"
check "$(last budget.gh-user.state) $(last budget.gh-user.used) $(last budget.gh-user.cap) $(last budget.gh-user.share)" "ok 300.0 3000 0.1" "budget: S1's usage, used of the month's cap"
check "$(last budget.gh-org.state) $(last budget.cci.used) $(last budget.cci.share)" "refused 1200.0 0.04" "…an account its endpoint refused, and CircleCI's credits"
check "$(last token.plan) $(last token.project)" "ok ok" "token: the billing read and the Projects read, ok"
check "$(python3 -c 'import json,sys; c=[json.loads(l) for l in open(sys.argv[1])]; g=[x for x in c if x["url"].endswith("/graphql")]; print(len(g), "projectsV2" in json.dumps(g[0]["body"]), "mutation" in json.dumps(g[0]["body"]))' "$T/calls")" \
  "1 True False" "…the Projects probe one GraphQL query, never a mutation"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["accounts"]["gh-user"]["month_used"])' "$T/logs/ci-usage.json")" "300.0" "ci-usage.json written from the same read, for the pick"
check "$(grep -c "$TOK\|$CTOK" "$T/logs/ops.jsonl" "$T/logs/ci-usage.json" "$T/out" | awk -F: '{s+=$2} END {print s}')" "0" "no token text in the row, the usage file or the job's output"
grep -q "ops $HOSTNAME_: queue 2 (1 high, 1 normal) · runs 4/6 · load " "$T/out"; check "$?" "0" "the job's one line: the status line"
check "$(tr '\n' ' ' < "$T/drain.calls")" "record|1 apply|1 " "drain record after the row, then drain apply, each handed the desk's marker (account-drain S1, S4)"
grep -q "^drain record: stub recorded" "$T/out"; check "$?" "0" "…its last line among the job's lines"
cat > "$T/weeks.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1]); spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec); loader.exec_module(ops)
rows = [{"label": "acct-a", "provider": "claude", "primary": True, "sampled": 100.0, "eligible": True,
         "limits": {"seven_day": 40, "seven_day_resets": 900000.0, "five_hour": 5, "five_hour_resets": 7000.0}},
        {"label": "acct-b", "provider": "claude", "same_as": "acct-a", "sampled": 100.0, "limits": {"seven_day": 0,
         "rolled_from": {"seven_day": {"percent": 97, "resets": 50.0}, "fable_week": {"percent": 9, "resets": 50.0}}}},
        {"label": "agy-x", "provider": "antigravity", "sampled": 100.0, "limits": {"seven_day": 30, "window_buckets": [
            {"w": "seven_day", "percent": 30, "resets": 500000.0}, {"w": "five_hour", "percent": 2, "resets": 9000.0, "daily": True, "junk": [1]}]}}]
ops.peer_json = lambda name, args, ok=(0,), timeout=None: (rows, None)
w, _ = ops.read_weeks()
a, b, g = w["acct-a"], w["acct-b"], w["agy-x"]
print(a["weekly_resets"], a["five_hour_resets"], a["primary"], a["provider"], a["buckets"], b["same_as"], b["weekly_resets"])
print(json.dumps(g["buckets"], sort_keys=True))
print(a["rolled"], b["rolled"])
PY
check "$(python3 "$T/weeks.py" "$OPS")" "900000.0 7000.0 True claude None acct-a None
[{\"percent\": 30, \"resets\": 500000.0, \"w\": \"seven_day\"}, {\"daily\": true, \"percent\": 2, \"resets\": 9000.0, \"w\": \"five_hour\"}]
None {'week': {'percent': 97, 'resets': 50.0}}" \
  "weeks keeps both reset times, who the row is, each Antigravity bucket's figure and reset, and a rolled window's held figure (account-drain S1)"
smp status > "$T/out" 2>&1; check "$?" "0" "ops status: the last row"
grep -q "budget    gh-user: 300.0 of 3000 minutes this month (10%)" "$T/out"; check "$?" "0" "…readable, a line per field"
grep -q 'cost      \$1,000 list (\$20 effective)' "$T/out"; check "$?" "0" "…the cost as list and effective"

echo "ops sample: a read that fails is its field's null, never the row's end"
echo 1 > "$T/q.home"; smp sample > /dev/null 2>&1
check "$(last queue) $(last why.queue)" "None no queue home (wharf-runs/queue-repo): the run slots stand for it" "no queue home: queue null, the slots stand for it"
smp status --json > "$T/out" 2>&1
has "$(field line < "$T/out")" "queue off · runs 4/6" "…the board's line says the queue is off, not unread"
echo 0 > "$T/q.home"
for t in dispatch-queue dispatch headroom account usage-report; do : > "$T/fail/$t"; done
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); [a.__setitem__(k, [500, None]) for k in list(a)]; json.dump(a,open(sys.argv[1]+".down","w"))' "$T/answers.json"
mv "$T/answers.json" "$T/answers.up"; mv "$T/answers.json.down" "$T/answers.json"
cp "$T/repos.json" "$T/repos.whole"; printf 'not json' > "$T/repos.json"
rows=$(wc -l < "$T/logs/ops.jsonl" | tr -d ' ')
smp sample > "$T/out" 2>&1; check "$? $(grep -c "role desk is closed" "$T/out") $(($(wc -l < "$T/logs/ops.jsonl") - rows))" "2 1 0" "a torn registry closes the desk: refused, no row"
cp "$T/repos.whole" "$T/repos.json"
smp sample > "$T/out" 2>&1; check "$?" "0" "every peer and endpoint failing: the row is still written"
check "$(wc -l < "$T/logs/ops.jsonl" | tr -d ' ')" "3" "…appended"
check "$(last queue) $(last slots) $(last mem) $(last weeks) $(last cost)" "None None None None None" "…each peer's field null"
check "$(last why.slots)" "dispatch exited 7: dispatch broke" "…its why the exit and the last stderr line"
check "$(last why.weeks)" "account exited 7: account broke" "…per field"
check "$(last registry)" "ok" "…the registry read"
check "$(last budget.gh-user.state) $(last token.plan) $(last token.project)" "unread None None" "…GitHub down: the budget unread, the token's words null, never refused"
check "$(tail -n 1 "$T/logs/ops.jsonl" | python3 -c 'import json,sys; print(json.load(sys.stdin)["why"]["token.project"])')" "GitHub's GraphQL answered 500" "…with the answer as the why"
smp status --json > "$T/out" 2>&1
has "$(field line < "$T/out")" "unread: queue, slots, mem, weeks, cost" "the board's line names what is unread"
rm -f "$T/fail/"*; mv "$T/answers.up" "$T/answers.json"; printf '%s\n' '{"repos": {}, "scopes": {}}' > "$T/repos.json"
stub headroom 'sleep 3; echo "{}"'
OPS_TIMEOUT=1 smp sample > /dev/null 2>&1
check "$(last why.mem)" "headroom took over 1 s" "a read over its bound: stopped, its field null"
stub headroom 'echo "{\"room\": true, \"sample\": {\"avail\": 51.0, \"swap\": 1.65, \"rate\": 0.0}}"'
stub usage-report 'sleep 3; echo "{}"'
OPS_TIMEOUT=5 OPS_SAMPLE_DEADLINE=1 smp sample > /dev/null 2>&1
check "$(last partial) $(last cost) $(last slots.busy)" "True None 4" "the sample's deadline: the read still out is null, the row partial, the rest kept"
stub usage-report 'echo "{\"window\": [\"2026-10-20\", \"2026-10-26\"], \"proxy_usd\": 1000.0}"'

echo "ops sample: budget alarms, one logbook issue a crossing (ci-budgets)"
# helm's real ask files them; ASK_GH_API stands in for GitHub as helm's suite does: each call recorded,
# issues numbered from 41, a POST failing while $T/ghfail exists
ln -sf "$C/../helm/bin/ask" "$TL/ask"
mkdir -p "$(cfg_own helm)"; printf '%s\n' acme/logbook > "$(cfg_own helm/logbook-repo)"; printf '%s\n' '@acme-owner' > "$(cfg_own helm/mention)"
cat > "$T/askgh" <<'EOF'
#!/bin/sh
[ -e "$GHF" ] && { echo "HTTP 502" >&2; exit 1; }
n=$(( $(wc -l < "$GHC" 2>/dev/null || echo 0) + 41 )); printf '%s ' "$*" >> "$GHC"; tr '\n' ' ' >> "$GHC"; echo >> "$GHC"
printf '{"number": %d}\n' "$n"
EOF
chmod +x "$T/askgh"; export ASK_GH_API="$T/askgh" GHC="$T/ask.calls" GHF="$T/ghfail"; : > "$GHC"
cci() { python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["reporting-window=last-30-days"]=[200,{"org_data":{"metrics":{"total_credits_used":float(sys.argv[2])}}}]; a["reporting-window=last-7-days"]=[200,{"org_data":{"metrics":{"total_credits_used":float(sys.argv[3])}}}]; json.dump(a,open(sys.argv[1],"w"))' "$T/answers.json" "$1" "$2"; }
AL="$T/logs/ci-budget-alarms.json"
smp sample > "$T/out" 2>&1
check "$? $(wc -l < "$GHC" | tr -d ' ') $(test -e "$AL" && echo there || echo absent)" "0 0 absent" "every account under its terms: nothing filed, no state written"
cci 1200 8500; smp sample > "$T/out" 2>&1
grep -q "budget cci: past its week share — logbook issue #41" "$T/out"; check "$?" "0" "CircleCI's week past its share (8500, the margin counted: 9350 of 9000): one issue"
has "$(cat "$GHC")" "--method POST /repos/acme/logbook/issues" "…filed in helm/logbook-repo"
has "$(cat "$GHC")" '"title": "CI budget: cci past its week share"' "…its title naming the account and the crossing"
has "$(cat "$GHC")" '"body": "@acme-owner' "…its body led by helm/mention, so the owner's phone hears it"
has "$(cat "$GHC")" '"labels": ["budget"]' "…labelled budget"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["cci"]; print(d["level"], d["issue"])' "$AL")" "week 41" "…the level and the issue kept"
smp sample > "$T/out" 2>&1
check "$(wc -l < "$GHC" | tr -d ' ') $(grep -c 'budget cci' "$T/out")" "1 0" "the next sample at the same level: nothing filed (once a crossing, not a sample)"
cci 25000 8500; smp sample > "$T/out" 2>&1
grep -q "budget cci: into its month reserve — logbook issue #42" "$T/out"; check "$?" "0" "the month into its reserve (27500 of 24000): a second crossing, a second issue"
grep -q "budget cci: issue #41 closed, superseded" "$T/out"; check "$?" "0" "…and the week's issue #41 closed as superseded, never left open for good"
has "$(tail -n 1 "$GHC")" '--method PATCH /repos/acme/logbook/issues/41 --input - {"state": "closed"}' "…its PATCH on #41"
aged() { python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))
for v in a.values(): v["since"]-=90000
json.dump(a,open(sys.argv[1],"w"))' "$AL"; }
cci 1200 300; n=$(wc -l < "$GHC" | tr -d ' '); smp sample > "$T/out" 2>&1
check "$(wc -l < "$GHC" | tr -d ' ') $(grep -c 'budget cci' "$T/out")" "$n 0" "back under within a day of the crossing: held, nothing closed (a hovering account files no issue a sample)"
aged; smp sample > "$T/out" 2>&1
grep -q "budget cci: back under, issue #42 closed" "$T/out"; check "$?" "0" "back under its terms: the issue closed"
has "$(tail -n 2 "$GHC" | head -1)" "/repos/acme/logbook/issues/42/comments" "…commented first, saying what cleared it"
has "$(tail -n 1 "$GHC")" '--method PATCH /repos/acme/logbook/issues/42 --input - {"state": "closed"}' "…then closed"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["cci"]; print(d["level"], d["issue"])' "$AL")" "ok None" "…the level back at ok"
: > "$GHF"; cci 1200 8500; smp sample > "$T/out" 2>&1
grep -q "budget cci: past its week share, not filed (HTTP 502); the next sample tries again" "$T/out"; check "$?" "0" "GitHub refusing the issue: said, the level kept at ok"
rm -f "$GHF"; smp sample > "$T/out" 2>&1
grep -q "budget cci: past its week share — logbook issue #" "$T/out"; check "$?" "0" "…and filed on the next sample"
mv "$TF" "$T/tf.away"; n=$(wc -l < "$GHC" | tr -d ' '); smp sample > "$T/out" 2>&1
check "$(wc -l < "$GHC" | tr -d ' ') $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["cci"]["level"])' "$AL")" "$n week" "no token: the accounts read absent, which changes no level and files nothing"
mv "$T/tf.away" "$TF"
cci 1200 300; aged; : > "$GHF"; smp sample > "$T/out" 2>&1
grep -q "budget cci: back under, issue #[0-9]* left open (.*HTTP 502); the next sample tries again" "$T/out"; check "$?" "0" "a close GitHub refuses: said…"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["cci"]; print(d["level"], d["issue"] is not None)' "$AL")" "ok True" "…the issue number kept"
rm -f "$GHF"; smp sample > "$T/out" 2>&1
grep -q "budget cci: back under, issue #[0-9]* closed" "$T/out"; check "$?" "0" "…and closed on the next sample"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["cci"]; print(d["level"], d["issue"])' "$AL")" "ok None" "…then forgotten"
check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("ops", sys.argv[1]); o=u.module_from_spec(u.spec_from_loader("ops", l)); l.exec_module(o); print(o.kind_of([{"name": "budget"}]), o.ladder(None, {"kind": "budget"}))' "$OPS")" \
  "('budget', 'budget') (4, 'kind budget')" "the intake reads a budget issue as an alarm kind: rung 4, no model asked"
check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("ops", sys.argv[1]); o=u.module_from_spec(u.spec_from_loader("ops", l)); l.exec_module(o); print(o.kind_of([{"name": "override"}]), o.ladder(None, {"kind": "override"}))' "$OPS")" \
  "('override', 'override') (4, 'kind override')" "  an owner override's notice (label override) too: it mentions the owner"
echo "ops sample: the pick in the job (ops.json's pick_repos, pick_apply)"
printf '#!/bin/sh\nprintf "%%s|%%s\\n" "$*" "${LIGHTHOUSE_DESK:-unset}" >> "%s"\n' "$T/jp.calls" > "$TL/ci-provider"; chmod +x "$TL/ci-provider"
PJ="$T/clones"; printf '%s\n' "$PJ" > "$(cfg_own regatta/projects)"   # where the core looks for a clone (regatta/projects)
mkdir -p "$PJ/alpha/.git"
printf '%s\n' '{"dry": true}' > "$(cfg_own lighthouse/ops.json)"; smp sample > "$T/out" 2>&1
check "$(test -e "$T/jp.calls" && echo called || echo none)" "none" "no pick_repos: the job picks nothing"
printf '%s\n' '{"dry": true, "pick_repos": ["alpha", "gone"]}' > "$(cfg_own lighthouse/ops.json)"; smp sample > "$T/out" 2>&1
check "$(cat "$T/jp.calls")" "$PJ/alpha --pick --usage $T/logs/ci-usage.json|unset" "pick_repos: each cloned repo picked with the job's usage file, no --apply, the marker never passed on"
grep -q "ops pick: gone is not cloned at $PJ/gone, skipped" "$T/out"; check "$?" "0" "…a repo not cloned here said"
: > "$T/jp.calls"; printf '%s\n' '{"dry": true, "pick_repos": ["alpha"], "pick_apply": true}' > "$(cfg_own lighthouse/ops.json)"; smp sample > /dev/null 2>&1
check "$(cat "$T/jp.calls")" "$PJ/alpha --pick --usage $T/logs/ci-usage.json --apply|unset" "pick_apply: --apply"
printf '%s\n' '{"dry": true, "pick_apply": "yes"}' > "$(cfg_own lighthouse/ops.json)"; smp sample > "$T/out" 2>&1
grep -q "ops pick: not run, .*ops.json: pick_apply is true or false" "$T/out"; check "$?" "0" "a pick_apply that is no boolean: refused, said, the row still written"
echo "ops overflow: the minute tick over ops.json's pick_repos (runner-overflow)"
printf '#!/bin/sh\nprintf "%%s|%%s|%%s\\n" "$*" "${LIGHTHOUSE_DESK:-unset}" "${WHARF_READ_TOKEN:+token}" >> "%s"\nexit ${OVF_RC:-0}\n' "$T/jp.calls" > "$TL/ci-provider"; chmod +x "$TL/ci-provider"
: > "$T/jp.calls"; printf '%s\n' '{"dry": true, "pick_repos": ["alpha", "gone"]}' > "$(cfg_own lighthouse/ops.json)"; smp overflow > "$T/out" 2>&1
check "$? $(cat "$T/jp.calls")" "0 $PJ/alpha --overflow tick|unset|token" "each cloned repo ticked, the desk token as WHARF_READ_TOKEN, the marker never passed on"
grep -q "ops overflow: gone is not cloned at $PJ/gone, skipped" "$T/out"; check "$?" "0" "…a repo not cloned here said"
: > "$T/jp.calls"; OVF_RC=3 smp overflow > /dev/null 2>&1; check "$?" "0" "a tick whose read failed (3): the job is not failed, the next minute tries again"
: > "$T/jp.calls"; OVF_RC=1 smp overflow > /dev/null 2>&1; check "$?" "1" "a move that failed (1): the job's failure"
: > "$GHC"; OVF_RC=4 smp overflow > "$T/out" 2>&1; check "$?" "1" "a registration GitHub dropped (4): the job's failure"
grep -q "ops overflow: alpha: runners dropped — logbook issue #[0-9]" "$T/out"; check "$?" "0" "…one logbook issue filed"
grep 'POST' "$GHC" | grep -q '@acme-owner'; check "$?" "1" "…a bug: filed with no mention (bugs mention nobody)"
OVF_RC=4 smp overflow > /dev/null 2>&1; check "$(grep -c 'POST' "$GHC")" "1" "…not filed again the next minute"
OVF_RC=0 smp overflow > "$T/out" 2>&1; grep -q "ops overflow: alpha: issue #[0-9]* closed, the tick clean" "$T/out"; check "$?" "0" "…closed by the next clean tick"
: > "$GHC"; OVF_RC=4 smp overflow --dry-run > /dev/null 2>&1; check "$(grep -c . "$GHC")" "0" "a dry run files nothing"
: > "$T/jp.calls"; env -u LIGHTHOUSE_DESK python3 "$T/sample.py" "$OPS" "$T/answers.json" "$T/calls" "$TL" overflow > "$T/out" 2>&1
check "$? $(cat "$T/jp.calls")" "2 " "outside the desk's job: refused, nothing ticked"
: > "$T/jp.calls"; env -u LIGHTHOUSE_DESK python3 "$T/sample.py" "$OPS" "$T/answers.json" "$T/calls" "$TL" overflow --dry-run > "$T/out" 2>&1
check "$? $(cat "$T/jp.calls")" "0 $PJ/alpha --overflow tick --dry-run|unset|" "--dry-run anywhere: each repo's plan, no token read"
rm -f "$(cfg_own lighthouse/ops.json)" "$TL/ci-provider" "$TL/ask" "$(cfg_own helm/logbook-repo)" "$(cfg_own helm/mention)" "$(cfg_own regatta/projects)"; unset ASK_GH_API

echo "ops sample: the token's standing (token.plan, token.project)"
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["/graphql"]=[200,{"data":{"viewer":{"projectsV2":None}},"errors":[{"type":"FORBIDDEN","message":"Resource not accessible by personal access token"}]}]; json.dump(a,open(sys.argv[1],"w"))' "$T/answers.json"
smp sample > /dev/null 2>&1
check "$(last token.plan) $(last token.project)" "ok refused" "a token without the Projects permission: project refused (GraphQL's 200 with FORBIDDEN)"
mv "$TF" "$T/tf.away"; smp sample > "$T/out" 2>&1
check "$(last token.plan) $(last token.project)" "absent absent" "no token file: plan and project absent"
check "$(grep -c '/graphql' "$T/calls")" "0" "…and nothing asked of GitHub's GraphQL"
mv "$T/tf.away" "$TF"; chmod 644 "$TF"; smp sample > /dev/null 2>&1
check "$(last token.plan) $(last token.project)" "refused refused" "a token file readable by others: refused, never read"
chmod 600 "$TF"
echo $(( $(date +%s) - 3600 )) > "$T/acct.sampled"; : > "$T/account.calls"
smp sample --print > "$T/out" 2>&1; n=$(wc -l < "$T/logs/ops.jsonl" | tr -d ' ')
check "$(cat "$T/account.calls")" "limits --all --orca --cached --json" "--print: an hour-old reading is not read again (the refresh is the desk job's)"
date +%s > "$T/acct.sampled"
check "$(field token.plan < "$T/out") $(field budget < "$T/out") $(grep -c '/graphql\|billing' "$T/calls")" "None None 0" "--print: no token read, no budget, nothing asked of GitHub"
unset LIGHTHOUSE_DESK; smp sample --print > /dev/null 2>&1; check "$? $(wc -l < "$T/logs/ops.jsonl" | tr -d ' ')" "0 $n" "…outside the desk's job too, and no row written"
export LIGHTHOUSE_DESK=1

echo "ops status: the last row, its line and its signature"
printf '{"as_of": 1, "torn' >> "$T/logs/ops.jsonl"
smp status --json > "$T/out" 2>&1; check "$? $(field row.token.plan < "$T/out")" "0 refused" "a torn last line: the whole row before it"
cat > "$T/sig.py" <<'PY'
import importlib.machinery, importlib.util, copy, sys
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1]); spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec); loader.exec_module(ops)
r = {"as_of": 1000, "host": "h", "registry": "ok", "queue": {"pending": 1, "by_priority": {"high": 1}, "live": 0},
     "slots": {"busy": 2, "max": 6}, "load": {"per_core": 0.5, "cores": 10}, "mem": {"avail": 40.0},
     "budget": {"a": {"state": "ok", "share": 0.1}}, "weeks": {"x": {"weekly": 30}},
     "cost": {"week_list": 10.0}, "token": {"plan": "ok", "project": "refused"}, "partial": False, "why": {}}
base = ops.row_sig(r, 1060)
later = copy.deepcopy(r); later["as_of"] = 1900; later["load"]["per_core"] = 0.9; later["mem"]["avail"] = 12.0
later["budget"]["a"]["share"] = 0.2; later["weeks"]["x"]["weekly"] = 31; later["cost"]["week_list"] = 11.0
more = copy.deepcopy(r); more["queue"]["pending"] = 2
word = copy.deepcopy(r); word["token"]["project"] = "ok"
old = dict(copy.deepcopy(r), check={"slots_busy": 1, "waiting": 2})   # a row from before the check slots went
print(base == ops.row_sig(later, 1960), base == ops.row_sig(r, 1060 + 1800),
      base != ops.row_sig(more, 1060), base != ops.row_sig(word, 1060), base != ops.row_sig(r, 1000 + 3601))
print(ops.status_line(r, 1060))
print(base == ops.row_sig(old, 1060), ops.status_line(old, 1060) == ops.status_line(r, 1060))
PY
check "$(python3 "$T/sig.py" "$OPS" | head -1)" "True True True True True" \
  "the sig leaves out the clocks and the gauges (as_of, the age, load, memory, budgets, weeks, cost); a count, a token's word and the stale mark change it"
check "$(python3 "$T/sig.py" "$OPS" | sed -n 2p)" "ops h: queue 1 (1 high) · runs 2/6 · load 0.50/core · mem 40% free · CI budget at most 10% used · token plan ok, project refused · sampled 1 min ago" \
  "the board's line"
check "$(python3 "$T/sig.py" "$OPS" | sed -n 3p)" "True True" "an older row's check counts change neither the sig nor the line"
python3 -c 'import json,time; print(json.dumps({"as_of": int(time.time()) - 60, "host": "h", "registry": "ok",
    "queue": {"pending": 1, "by_priority": {"high": 1}, "live": 0}, "slots": {"busy": 2, "max": 6},
    "load": {"per_core": 0.5, "cores": 10}, "mem": {"avail": 40.0, "swap_gb": 1.0, "rate": 0.0},
    "check": {"slots_busy": 1, "waiting": 2}, "budget": {}, "weeks": {}, "cost": {"week_list": 10.0},
    "token": {"plan": "ok", "project": "ok"}, "partial": False, "why": {}}))' > "$T/logs/ops.jsonl"
smp status > "$T/out" 2>&1; check "$?" "0" "a row written before the check slots went, check field and all: status prints it"
has "$(cat "$T/out")" "slots     2 of 6 runs" "…its fields as ever"
check "$(grep -c '^  check \|checks ' "$T/out")" "0" "…and no check line"
smp status --json > "$T/out" 2>&1; check "$? $(field row.check.waiting < "$T/out")" "0 2" "…--json hands the row on as written"
has "$(field line < "$T/out")" "queue 1 (1 high) · runs 2/6 · load 0.50/core" "…and its line renders without check counts"
rm -f "$T/logs/ops.jsonl"; smp status --json > "$T/out" 2>&1
check "$? $(field row < "$T/out")" "3 None" "no row: exit 3, row null (never 1, a crash's code)"

echo "ops sample: a login read over 30 minutes before is read again after the row (2026-11-01)"
echo $(( $(date +%s) - 3600 )) > "$T/acct.sampled"; : > "$T/account.calls"; rm -f "$T/logs/weeks-refresh.json"
smp sample > "$T/out" 2>&1; check "$?" "0" "a row with acct-a's reading an hour old, its probe failing"
check "$(cat "$T/account.calls")" "limits --all --orca --cached --json
limits acct-a --json" "…then that login alone read uncached: never Orca's agents, never a login not set up here"
has "$(cat "$T/out")" "weeks: still old: acct-a" "…a probe that handed back the old reading is said so, never counted as read"
: > "$T/account.calls"; touch "$T/probe-ok"; smp sample > "$T/out" 2>&1
check "$(cat "$T/account.calls")" "limits --all --orca --cached --json" "…a sample within the half hour tries nothing (one try a half hour, whatever fails)"
smp status > "$T/out" 2>&1
has "$(cat "$T/out")" "acct-a: week 31%, 5-hour 3%, Fable 0%, read 6" "ops status: each reading's age"
has "$(cat "$T/out")" "agy: week 8%, 5-hour 0%, read " "…a report row with no Fable figure prints none"
has "$(cat "$T/out")" "acct-far: no window figure" "…and a row with none says so"
rm -f "$T/logs/weeks-refresh.json"; : > "$T/account.calls"; smp sample > "$T/out" 2>&1
has "$(cat "$T/out")" "weeks: read again for the next sample: acct-a" "the half hour past, a probe that reads: read again"
check "$(( $(date +%s) - $(cat "$T/acct.sampled") < 60 ))" "1" "…the reading the next sample takes is fresh"
: > "$T/account.calls"; rm -f "$T/logs/weeks-refresh.json"; smp sample > /dev/null 2>&1
check "$(cat "$T/account.calls")" "limits --all --orca --cached --json" "a fresh reading: nothing read again"
rm -f "$T/probe-ok"; : > "$T/fail/account"; : > "$T/account.calls"; rm -f "$T/logs/weeks-refresh.json"; smp sample > /dev/null 2>&1
check "$(grep -c . "$T/account.calls")" "0" "account failing (the stub exits before it logs): no refresh call beside the field's why"
rm -f "$T/fail/account"; date +%s > "$T/acct.sampled"
cat > "$T/wc.py" <<'PY'
import importlib.machinery, importlib.util, sys, time
l = importlib.machinery.SourceFileLoader("ops", sys.argv[1]); ops = importlib.util.module_from_spec(importlib.util.spec_from_loader("ops", l)); l.exec_module(ops)
now = time.time()
for weeks in ({"agy": {"eligible": False, "report": True}},
              {"a": {"eligible": True, "sampled": now - 7 * 3600}, "agy": {"eligible": True, "report": True}},
              {"a": {"eligible": True, "sampled": now - 600}, "b": {"eligible": True, "sampled": now - 7 * 3600}}):
    ops.last_row = lambda: ({"as_of": now, "weeks": weeks, "cost": {"week_list": 100.0}}, None)
    print(ops.week_cap({"week_share": 0.3}, 0, now))
PY
check "$(python3 "$T/wc.py" "$OPS")" "the week is unread (no login in the sample, only Orca's report rows)
the week is unread (every login's reading is over 6 h old)
ok" "week_cap: Orca's report rows and readings over 6 h old never decide the week"

# ---- S4: the intake -----------------------------------------------------------------------------
# `gh` a stub answering from $T/gh.json by path substring (`[rc, [objects]]`, or `[rc, "stderr"]` for a
# failure) and logging each path to $T/gh.calls; never GitHub. Every name made up.
cat > "$T/gh" <<'PY'
#!/usr/bin/env python3
import json, os, sys
T = os.environ["OPS_T"]
if sys.argv[1:3] == ["auth", "token"]:
    assert "LIGHTHOUSE_DESK" not in os.environ
    assert sys.argv[3:] == ["--hostname", "github.com"]
    with open(os.path.join(T, "auth.calls"), "a") as f:
        f.write("auth\n")
    print("bot")
    sys.exit(0)
path = next((a for a in sys.argv[1:] if a.startswith(("repos/", "search/"))), "")
with open(os.path.join(T, "gh.calls"), "a") as f:
    f.write(path + "\n")
with open(os.path.join(T, "gh.argv"), "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
# the longest key that the path holds wins: `issues/1` never answers for `issues/10`
# an issue's own answer names its repo, as GitHub's does, unless the fixture says otherwise (a transfer)
import re
one = re.match(r"repos/([^/]+/[^/]+)/issues/\d+$", path)
for k, (rc, out) in sorted(json.load(open(os.path.join(T, "gh.json"))).items(), key=lambda kv: -len(kv[0])):
    if k in path:
        if rc:
            sys.stderr.write(out + "\n"); sys.exit(rc)
        for o in out:
            if one and isinstance(o, dict):
                o.setdefault("repository_url", "https://api.github.com/repos/" + one.group(1))
            print(json.dumps(o))
        sys.exit(0)
sys.stderr.write("gh: HTTP 404: Not Found\n"); sys.exit(1)
PY
chmod +x "$T/gh"; export LIGHTHOUSE_OPS_GH="$T/gh" OPS_T="$T"
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha", "hosts": []}, "beta": {"github": "acme/beta", "hosts": []},
           "secret": {"github": "acme/secret", "hosts": []}, "local": {"hosts": []}},
 "scopes": {"lab": {"repos": ["alpha", "beta"]}, "conf": {"repos": ["secret"], "confidential": true}}}
EOF
ghans() { python3 -c 'import json,sys; json.dump(json.loads(sys.argv[2]), open(sys.argv[1], "w"))' "$T/gh.json" "$1"; }
ing() { : > "$T/gh.calls"; n0=$(cat "$T/logs/intake.jsonl" 2>/dev/null | wc -l | tr -d ' '); smp ingest; }
# the rows the last pass appended, one per line: the fields named, `-` for an absent one
new() { tail -n +"$((n0 + 1))" "$T/logs/intake.jsonl" 2>/dev/null | python3 -c 'import json,sys
for l in sys.stdin:
    r = json.loads(l); print(" ".join(str(r.get(k, "-")) for k in sys.argv[1:]))' "$@"; }
sha() { python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.argv[1].encode()).hexdigest()[:16])' "$1"; }
ST="$T/logs/intake-state.json"
ghans '{"repos/acme/secret/": [0, [{"id": 7}]], "repos/acme/alpha/": [0, [{"id": 8}]]}'
PATH="$T:$PATH" GH_HOST="" LIGHTHOUSE_OPS_GH="" LIGHTHOUSE_DESK=1 REGATTA_GH_ETAG=1 XDG_CACHE_HOME="$T/cache" REGATTA_GH_CALLS_DIR="$T/gh-counts" python3 - "$OPS" <<'PY'
import importlib.machinery, importlib.util, io, json, os, sys, threading, time, urllib.request
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
ops = importlib.util.module_from_spec(importlib.util.spec_from_loader("ops", loader))
loader.exec_module(ops)
ops.common.LOG_DIR = Path(os.environ["OPS_T"]) / "etag-logs"
since = "2026-10-22T10:00:00Z"
issues = [{"id": n, "number": n} for n in range(1, 101)]
comments = [{"id": n} for n in range(201, 300)]
calls = []
limited = redirect = full = False
ops.ops_intake.time = SimpleNamespace(monotonic=lambda: len(calls))  # each GET takes a second
ops.common.time = SimpleNamespace(monotonic=ops.ops_intake.time.monotonic, time=time.time)

class Transport(urllib.request.HTTPSHandler):
    def https_open(self, req):
        path, tag = req.selector, req.get_header("If-none-match")
        calls.append((path, tag, req.get_header("Authorization") == "Bearer bot", req.timeout))
        headers = Message()
        status, rows = 200, []
        if "/secret/" in path:
            rows = [{"body": "confidential"}]
        elif redirect:
            status, headers["Location"] = 301, "/repos/acme/secret/issues"
        elif path.endswith("?after=cursor") and limited:
            status, rows = 403, {"message": "API rate limit exceeded"}
        elif full and not tag:
            rows = issues
        elif tag:
            status = 304  # no Link: it must come from the kept page
        elif "/comments?" in path:
            rows = comments  # 99, no continuation
        elif path.endswith("?after=cursor"):
            rows = issues[1:]
        else:
            rows = issues[:1]
            headers["Link"] = '<https://api.github.com/repositories/123/issues?after=cursor>; rel="next"'
        headers["ETag"] = '"same"'
        response = urllib.response.addinfourl(io.BytesIO(json.dumps(rows).encode()), headers, req.full_url, status)
        response.msg = "stand-in"
        return response

urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({}), Transport()))
for tag in (None, '"same"'):
    calls.clear()
    assert ops.read_repo("acme/alpha", since) == (issues, comments, None, None)
    assert [c[3] for c in calls] == [ops.GH_TIMEOUT, ops.GH_TIMEOUT - 1, ops.GH_TIMEOUT], calls
    assert all(t == tag and machine for _, t, machine, _ in calls), calls
    assert calls[1][0] == "/repos/acme/alpha/issues?after=cursor"

limited = True
ops.save_intake_state({"repos": {"alpha": {"since": since, "reconciled": 1}}})
rows, summary, _, count = ops.ingest(now=2, only={"alpha", "secret"})
assert count == 0 and "page 2" in summary and "API rate limit exceeded" in summary, summary
assert ops.load_intake_state()["repos"]["alpha"]["since"] == since
assert len(calls) == 5 and all(c[0].startswith("/repos/acme/alpha/") for c in calls)
assert ops.read_repo("acme/secret", since)[:2] == ([{"id": 7}], [{"id": 7}])
assert len(calls) == 5
auth = Path(os.environ["OPS_T"]) / "auth.calls"
before = auth.read_text()
with patch.dict(os.environ, GH_HOST="enterprise.invalid"):
    assert ops.read_repo("acme/alpha", since)[0] == [{"id": 8}]
assert len(calls) == 5 and auth.read_text() == before

def refuses(reason):
    try:
        ops.read_repo("acme/alpha", since)
    except ops.Refused as exc:
        assert reason in str(exc), exc
    else:
        raise AssertionError("accepted a failed listing")

redirect = True
with patch.object(ops.common, "_etag_write", wraps=ops.common._etag_write) as write:
    assert ops.read_repo("acme/alpha", since)[:2] == ([{"id": 8}], [{"id": 8}])  # a renamed repo: gh follows
    assert len(calls) == 7 and not write.called
redirect, full = False, True
for tag in (None, '"same"'):  # row 101 came after the full page was kept, and its 304 has no Link
    calls.clear()
    grown = issues + [{"id": 101, "number": 101}]
    with patch.object(ops, "gh_lines", return_value=grown) as whole:
        assert ops.read_repo("acme/alpha", "2026-10-22T10:30:00Z")[0] == grown
        assert calls[0][1] == tag and whole.call_args_list[0].args[0].startswith("repos/acme/alpha/issues?state=all"), calls
full = limited = False
sink = Path(os.environ["OPS_T"]) / "sink.json"
dangling = sink.with_name("sink-link.json")
dangling.symlink_to(sink.with_name("sink-gone.json"))
def through_gh(config):
    calls.clear()
    with patch.dict(os.environ, BEACON_CONFIG=str(config)), patch.object(ops.common, "_etag_write") as write:
        rows = ops.read_repo("acme/alpha", since)[0]
        assert bool(calls) == (rows != [{"id": 8}]) and (calls or not write.called), calls
    return not calls
for text in ('{"sink": {"type": "github", "repo": "Acme/Alpha"}}', '{"sink": {"repo": "acme/al', "[]", '{"sink": "acme/alpha"}',
             '{"sink": {"repo": "alpha"}}'):
    sink.write_text(text)
    assert through_gh(sink), "a sink's contacts could go through the kept road: " + text
assert through_gh(dangling)
for text in ('{"sink": {"type": "github", "repo": "acme/inbox"}}', '{"sink": {"type": "file"}}', '{"sink": null}'):
    sink.write_text(text)
    assert not through_gh(sink), "another repo's sink sent this one to gh: " + text
assert not through_gh(sink.with_name("sink-gone.json"))
with patch.object(ops.common, "_etag_read", side_effect=RecursionError("private")):
    refuses("page 1 failed (RecursionError)")

clock = 0
ops.ops_intake.time = SimpleNamespace(monotonic=lambda: clock)
def eligibility(path):
    global clock
    clock += delay
    return False
with patch.object(ops.common, "_etag_open", eligibility), patch.object(ops, "gh_lines", return_value=[]) as fallback:
    delay = 4
    ops.read_repo("acme/alpha", since)
    assert [c.kwargs["timeout"] for c in fallback.call_args_list] == [ops.GH_TIMEOUT - 4, ops.GH_TIMEOUT]
    delay = 130
    refuses("gh took over %d s" % ops.GH_TIMEOUT)
    assert fallback.call_count == 2

ops.ops_intake.time = time
ops.common.time = time
redirect = limited = False

class Pages(Transport):
    def https_open(self, req):
        path, tag = req.selector, req.get_header("If-none-match")
        calls.append((path, tag))
        headers = Message()
        status, rows = (304 if tag else 200), []
        if "/comments?" not in path:
            if "after=third" in path:
                rows = issues[-1:]
                if limited:
                    status, rows = 403, {"message": "API rate limit exceeded"}
            else:
                rows = issues[:100]
                after = ("third" if "after=second" in path else "second") + str(case)
                prev = '<https://api.github.com/repositories/123/issues?page=1>; rel="prev"'
                nxt = '<https://api.github.com/repositories/123/issues?after=%s>; %s' % (after, style)
                if not tag or replay == "split":
                    headers["Link"] = prev if separate or replay == "split" else prev + ", " + nxt
                    if separate or replay == "split":
                        headers["Link"] = nxt
        headers["ETag"] = '"same"'
        response = urllib.response.addinfourl(io.BytesIO(json.dumps(rows).encode()), headers, req.full_url, status)
        response.msg = "stand-in"
        return response

urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({}), Pages()))
for case, (style, separate) in enumerate((("rel=next", False), ('type="application/json"; rel="next"', False),
                                           ('rel="prev next"', False), ('rel="next"', True))):
    stamp = "2026-10-22T11:00:0%dZ" % case
    replay = ""
    for replay in ("", "split", "headerless"):
        calls.clear()
        expected = issues[:100] * 2 + issues[-1:]
        assert ops.read_repo("acme/alpha", stamp) == (expected, [], None, None)
        assert len(calls) == 4 and all(tag == (None if replay == "" else '"same"') for _, tag in calls), calls
    limited = True
    for cached in (False, True):
        calls.clear()
        with patch.object(ops.common, "_etag_read", wraps=ops.common._etag_read) as read:
            if not cached:
                read.side_effect = lambda f: None
            try:
                ops.read_repo("acme/alpha", stamp)
            except ops.Refused as exc:
                assert "page 3" in str(exc) and "API rate limit exceeded" in str(exc), exc
            else:
                raise AssertionError("accepted a truncated listing")
        assert len(calls) == 3 and all(tag == ('"same"' if cached else None) for _, tag in calls), calls
    limited = False

url = "/repos/acme/alpha/issues?state=open"
valid = '<https://api.github.com/repos/acme/alpha/issues?page=2>; rel=next'
for bad in (valid + ", " + valid, valid + '; rel="prev"', valid + "; rel", "unreadable",
            '<https://api.github.com/repos/acme/secret/issues?page=2>; rel=next'):
    try:
        ops.ops_intake._next_page(ops, url, bad)
    except ops.Refused:
        pass
    else:
        raise AssertionError("accepted an ambiguous or invalid continuation: " + bad)

# Release a lookup only after the caller has refused; join its worker before judging late GETs or writes.
for boundary, stop_at in (("eligibility", 1), ("eligibility", 2), ("read", 1), ("retry", 3)):
    release, entered = threading.Event(), threading.Event()
    workers, opens = [], []
    def worker(*args, **kwargs):
        t = threading.Thread(*args, **kwargs)
        workers.append(t)
        return t
    def pause():
        entered.set()
        assert release.wait(5), "lookup was never released"
    def eligibility(path):
        opens.append(path)
        if boundary != "read" and len(opens) == stop_at:
            pause()
        return True
    def kept(f):
        if boundary == "read":
            pause()
        return {"body": "{", "etag": '"same"', "link": ""}
    calls.clear()
    try:
        with patch.object(ops.common, "_etag_open", eligibility), patch.object(ops.common, "_etag_read", kept), \
                patch.object(ops.common, "_etag_write", wraps=ops.common._etag_write) as write, \
                patch.object(ops.ops_intake, "_machine_token", return_value="bot"), \
                patch.object(ops.ops_intake, "threading", SimpleNamespace(Thread=worker)), patch.object(ops, "GH_TIMEOUT", 0.2):
            try:
                refuses("took over")
                assert entered.is_set(), (boundary, stop_at)
            finally:
                release.set()
                for t in workers:
                    t.join(5)
                    assert not t.is_alive()
            assert len(calls) == (1 if boundary == "retry" else 0) and not write.called, calls
    finally:
        release.set()
ops.common = None
assert ops.read_repo("acme/secret", since)[0] == [{"id": 7}]
PY
check "$?" "0" "ops ingest: conditional pages replay whole, a rate-limited page refuses the repo, confidential reads stay on gh"
ghans '{"repos/acme/alpha/issues?state=open": [0, [
   {"id": 101, "number": 1, "state": "open", "created_at": "2026-10-20T10:00:00Z", "updated_at": "2026-10-21T10:00:00Z", "html_url": "https://github.com/acme/alpha/issues/1",
    "labels": [{"name": "contact"}], "user": {"login": "someone"}, "author_association": "NONE", "body": "Hi, write to jane@example.com about the order"},
   {"id": 102, "number": 2, "state": "open", "created_at": "2026-10-22T10:00:00Z", "updated_at": "2026-10-22T10:00:00Z", "html_url": "https://github.com/acme/alpha/issues/2",
    "labels": [{"name": "Bug"}, {"name": "p1"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "it breaks"},
   {"id": 103, "number": 3, "state": "open", "created_at": "2026-10-22T10:00:00Z", "updated_at": "2026-10-22T10:00:00Z", "pull_request": {"url": "x"},
    "labels": [], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "a PR"}]],
 "repos/acme/alpha/issues?sort=updated&direction=desc": [0, [{"id": 102, "number": 2, "state": "open", "updated_at": "2026-10-22T10:00:00Z"}]],
 "repos/acme/beta/": [1, "gh: HTTP 502: Bad Gateway"]}'

echo "ops ingest: only the desk's job, only on the ops host"
unset LIGHTHOUSE_DESK; ing > "$T/out" 2>&1; check "$? $(test -e "$T/logs/intake.jsonl" && echo there || echo absent)" "2 absent" "outside the desk's job: refused, nothing written"
export LIGHTHOUSE_DESK=1; echo other-host > "$(cfg_own lighthouse/ops-host)"
ing > "$T/out" 2>&1; check "$? $(wc -l < "$T/gh.calls" | tr -d ' ')" "2 0" "off the ops host: refused, nothing asked of GitHub"
echo "$HOSTNAME_" > "$(cfg_own lighthouse/ops-host)"

echo "ops ingest: a first pass — the open issues, a field per row"
ing > "$T/out" 2>&1; check "$?" "0" "the first pass: exit 0 though one repo failed"
check "$(new event repo slug number kind label state author scope)" "- - - - - - - - conf
seen alpha acme/alpha 1 contact contact open stranger lab
seen alpha acme/alpha 2 bug Bug open member lab
- beta acme/beta - - - - - lab" "a row an open issue: event, repo, slug, number, kind, label, state, author, scope; no pull request; the fenced scope and the failing repo"
check "$(new body_sha | sed -n 2p) $(new created | sed -n 2p) $(new url | sed -n 2p)" "$(sha 'Hi, write to jane@example.com about the order') 1792490400 https://github.com/acme/alpha/issues/1" \
  "body_sha the body's sha256 (16 hex), created in epoch seconds, the issue's url"
check "$(new seen | sed -n 2p | python3 -c 'import sys,time; print(abs(int(sys.stdin.read()) - time.time()) < 120)')" "True" "seen: when the pass saw it"
check "$(grep -c 'jane@example.com\|write to\|it breaks' "$T/logs/intake.jsonl" "$ST" | awk -F: '{s+=$2} END {print s}')" "0" "no body, no email, in the rows or the state"
check "$(new scope skipped repos unnamed | sed -n 1p)" "conf fenced ['secret'] -" "a confidential scope whose yard is not this host: scope and skipped: fenced, its repos named (no unnamed)"
check "$(grep -c 'acme/secret' "$T/gh.calls")" "0" "…its repo never read"
check "$(new skipped why | sed -n 4p)" "unread gh exited 1: gh: HTTP 502: Bad Gateway" "a GitHub read failing: its reason in a row, the rest read"
check "$(grep -c 'repos/acme/alpha/issues?state=open' "$T/gh.calls") $(grep -c 'comments' "$T/gh.calls")" "1 0" "a first pass reads the open issues and no comments: never the repo's history"
check "$(grep -c '"local"' "$ST")" "0" "a registry repo with no github is not the fleet's"
has "$(cat "$T/out")" "2 open issues; fenced: conf (secret); unread: beta (gh exited 1" "the job's one line: counts, fenced, unread"

echo "ops ingest: since advances; an unchanged repo writes nothing"
since=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["repos"]["alpha"]["since"])' "$ST")
ghans '{"repos/acme/alpha/issues?state=all": [0, []], "repos/acme/alpha/issues/comments": [0, []], "repos/acme/beta/": [1, "gh: HTTP 502: Bad Gateway"]}'
ing > "$T/out" 2>&1; check "$? $(new event | wc -l | tr -d ' ')" "0 0" "a second pass over nothing new: no row — no repeat of the fenced scope or the same unread reason"
q=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$since")
check "$(grep -c "issues?state=all&.*since=$q" "$T/gh.calls") $(grep -c "issues/comments?.*since=$q" "$T/gh.calls")" "1 1" "…issues and comments read since the cursor the first pass left"
ghans '{"repos/acme/alpha/issues?state=all": [0, [
   {"id": 101, "number": 1, "state": "closed", "created_at": "2026-10-20T10:00:00Z", "updated_at": "2099-01-01T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/1",
    "labels": [{"name": "contact"}], "user": {"login": "someone"}, "author_association": "NONE", "body": "Hi, write to jane@example.com about the order"},
   {"id": 102, "number": 2, "state": "open", "created_at": "2026-10-22T10:00:00Z", "updated_at": "2099-01-01T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/2",
    "labels": [{"name": "Bug"}, {"name": "p1"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "it breaks"},
   {"id": 104, "number": 4, "state": "open", "created_at": "2099-01-01T00:00:00Z", "updated_at": "2099-01-01T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/4",
    "labels": [{"name": "deadman"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "the switch is late"}]],
 "repos/acme/alpha/issues/comments": [0, [
   {"id": 9001, "issue_url": "https://api.github.com/repos/acme/alpha/issues/2", "html_url": "https://github.com/acme/alpha/issues/2#issuecomment-9001",
    "created_at": "2099-01-01T00:00:00Z", "updated_at": "2099-01-01T00:00:00Z", "user": {"login": "passer"}, "author_association": "NONE", "body": "same here"},
   {"id": 9002, "issue_url": "https://api.github.com/repos/acme/alpha/issues/3", "html_url": "https://github.com/acme/alpha/pull/3#issuecomment-9002",
    "created_at": "2099-01-01T00:00:00Z", "updated_at": "2099-01-01T00:00:00Z", "user": {"login": "owner1"}, "author_association": "OWNER", "body": "on the PR"}]],
 "repos/acme/beta/": [0, []]}'
ing > "$T/out" 2>&1
check "$(new event number kind author state)" "closed 1 contact stranger closed
opened 4 deadman self open
comment 2 bug stranger open" "a third pass: a close, an issue opened by the machine account (self), a comment with its issue's kind; #2's only change a comment writes no issue row; a PR's comment none"
check "$(new body_sha | tail -1)" "$(sha 'same here')" "…the comment's own body hash"
check "$(python3 -c 'import json,sys; r=json.load(open(sys.argv[1]))["repos"]; print(r["alpha"]["since"], r["alpha"]["comments_since"], "skip" in r["beta"], r["beta"].get("since"))' "$ST")" \
  "2099-01-01T00:00:00Z 2099-01-01T00:00:00Z False None" "since advanced to the newest update, issues and comments each; beta's reason cleared once it reads, and with no issue read no cursor yet (S5: the first cursor is GitHub's newest updated_at, never this host's clock)"
ing > "$T/out" 2>&1; check "$(new event | wc -l | tr -d ' ')" "0" "the same answers again (GitHub's since answers the edge again): no row"
ghans '{"repos/acme/alpha/issues?state=all": [0, [
   {"id": 102, "number": 2, "state": "open", "created_at": "2026-10-22T10:00:00Z", "updated_at": "2099-01-02T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/2",
    "labels": [{"name": "stall"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "it breaks"},
   {"id": 101, "number": 1, "state": "open", "created_at": "2026-10-20T10:00:00Z", "updated_at": "2099-01-02T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/1",
    "labels": [{"name": "contact"}], "user": {"login": "someone"}, "author_association": "NONE", "body": "Hi, write to jane@example.com about the order"}]],
 "repos/acme/alpha/issues/comments": [0, []], "repos/acme/beta/": [0, []]}'
ing > "$T/out" 2>&1; check "$(new event number kind label)" "edited 2 stall stall
reopened 1 contact contact" "a relabel is an edit with the new kind; a closed issue open again is reopened"

echo "ops ingest: the records of helm's issues writer (queue-issues S10) are no intake"
ghans '{"repos/acme/alpha/issues?state=all": [0, [
   {"id": 107, "number": 7, "state": "open", "created_at": "2099-01-03T00:00:00Z", "updated_at": "2099-01-03T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/7", "labels": [{"name": "bug"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "seven"},
   {"id": 105, "number": 5, "state": "open", "created_at": "2099-01-03T00:00:00Z", "updated_at": "2099-01-03T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/5", "labels": [{"name": "job"}, {"name": "queued"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "Job <!-- helm-issues job k -->"},
   {"id": 106, "number": 6, "state": "open", "created_at": "2099-01-03T00:00:00Z", "updated_at": "2099-01-03T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/6", "labels": [{"name": "jobs-day"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "Jobs <!-- helm-issues job k -->"},
   {"id": 108, "number": 8, "state": "open", "created_at": "2099-01-03T00:00:00Z", "updated_at": "2099-01-03T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/8", "labels": [{"name": "ship"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "Ship <!-- helm-issues job k -->"}]],
 "repos/acme/alpha/issues/comments": [0, [
   {"id": 9003, "issue_url": "https://api.github.com/repos/acme/alpha/issues/5", "html_url": "https://github.com/acme/alpha/issues/5#issuecomment-9003", "created_at": "2099-01-03T00:00:00Z", "updated_at": "2099-01-03T00:00:00Z", "user": {"login": "owner1"}, "author_association": "OWNER", "body": "put"}]], "repos/acme/beta/": [0, []]}'
ing > "$T/out" 2>&1; check "$(new event number)" "opened 7" "a job's, a day's and a ship's issue open no card and the writer's comment is no row; the bug beside them is a card"
ghans '{"repos/acme/alpha/issues?state=all": [0, [
   {"id": 107, "number": 7, "state": "open", "created_at": "2099-01-03T00:00:00Z", "updated_at": "2099-01-04T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/7", "labels": [{"name": "Step"}, {"name": "planned"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "seven <!-- helm-issues step k -->"}]],
 "repos/acme/alpha/issues/comments": [0, [
   ]], "repos/acme/beta/": [0, []]}'
ing > "$T/out" 2>&1; check "$(new event number kind)" "dropped 7 bug" "a card relabelled step, in any case, is dropped"
check "$(python3 -c 'import json,sys; r=json.load(open(sys.argv[1]))["repos"]["alpha"]; print(sorted(r["open"]), r["records"])' "$ST")" "['1', '2', '4'] ['5', '6', '7', '8']" "…the open set holds no record, and the state remembers their numbers"
ghans '{"repos/acme/alpha/issues?state=all": [0, [
   ]],
 "repos/acme/alpha/issues/comments": [0, [
   {"id": 9004, "issue_url": "https://api.github.com/repos/acme/alpha/issues/5", "html_url": "https://github.com/acme/alpha/issues/5#issuecomment-9004", "created_at": "2099-01-05T00:00:00Z", "updated_at": "2099-01-05T00:00:00Z", "user": {"login": "owner1"}, "author_association": "OWNER", "body": "claimed"},
   {"id": 9005, "issue_url": "https://api.github.com/repos/acme/alpha/issues/2", "html_url": "https://github.com/acme/alpha/issues/2#issuecomment-9005", "created_at": "2099-01-05T00:00:00Z", "updated_at": "2099-01-05T00:00:00Z", "user": {"login": "owner1"}, "author_association": "OWNER", "body": "note"}]], "repos/acme/beta/": [0, []]}'
ing > "$T/out" 2>&1; check "$(new event number)" "comment 2" "a comment on a record the issues' read missed is no row; a card's still is"
ghans '{"repos/acme/alpha/issues?state=all": [0, [
   {"id": 111, "number": 11, "state": "open", "created_at": "2099-01-05T01:00:00Z", "updated_at": "2099-01-05T01:00:00Z", "html_url": "https://github.com/acme/alpha/issues/11", "labels": [{"name": "bug"}, {"name": "job"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "the nightly job fails"}]],
 "repos/acme/alpha/issues/comments": [0, [
   {"id": 9007, "issue_url": "https://api.github.com/repos/acme/alpha/issues/50", "html_url": "https://github.com/acme/alpha/issues/50#issuecomment-9007", "created_at": "2099-01-05T01:00:00Z", "updated_at": "2099-01-05T01:00:00Z", "user": {"login": "owner1"}, "author_association": "OWNER", "body": "put <!-- moves 2099-01-05/mac-a:1 uids x -->"},
   {"id": 9008, "issue_url": "https://api.github.com/repos/acme/alpha/issues/2", "html_url": "https://github.com/acme/alpha/issues/2#issuecomment-9008", "created_at": "2099-01-05T01:00:00Z", "updated_at": "2099-01-05T01:00:00Z", "user": {"login": "stranger1"}, "author_association": "NONE", "body": "put <!-- moves 2099-01-05/mac-a:1 uids x -->"},
   {"id": 9009, "issue_url": "https://api.github.com/repos/acme/alpha/issues/11", "html_url": "https://github.com/acme/alpha/issues/11#issuecomment-9009", "created_at": "2099-01-05T01:00:00Z", "updated_at": "2099-01-05T01:00:00Z", "user": {"login": "owner1"}, "author_association": "OWNER", "body": "it ends in <!-- moves 2099-01-05/mac-a:1 uids x --> twice"},
   {"id": 9010, "issue_url": "https://api.github.com/repos/acme/alpha/issues/4", "html_url": "https://github.com/acme/alpha/issues/4#issuecomment-9010", "created_at": "2099-01-05T01:00:00Z", "updated_at": "2099-01-05T01:00:00Z", "user": {"login": "owner1"}, "author_association": "OWNER", "body": "it ends in <!-- moves 2099-01-05/mac-a:1 uids x --> twice"}]], "repos/acme/beta/": [0, []]}'
ing > "$T/out" 2>&1; check "$(new event number | sort)" "comment 11
comment 2
comment 4
opened 11" "a repo's own bug labelled job is a card; the writer's comment on an issue opened since the issues' read is no row, a stranger's with its marker is one, and so is an owner's that quotes it on a card, new or held"
ghans '{"repos/acme/alpha/issues?state=all": [0, [
   {"id": 111, "number": 11, "state": "closed", "created_at": "2099-01-05T01:00:00Z", "updated_at": "2099-01-05T02:00:00Z", "html_url": "https://github.com/acme/alpha/issues/11", "labels": [{"name": "bug"}, {"name": "job"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "the nightly job fails"}]],
 "repos/acme/alpha/issues/comments": [0, []], "repos/acme/beta/": [0, []]}'
ing > "$T/out" 2>&1; check "$(new event number)" "closed 11" "…and closes as one"
ghans '{"repos/acme/alpha/issues?state=all": [0, [
   {"id": 107, "number": 7, "state": "open", "created_at": "2099-01-03T00:00:00Z", "updated_at": "2099-01-06T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/7", "labels": [{"name": "bug"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "seven"}]],
 "repos/acme/alpha/issues/comments": [0, [
   {"id": 9006, "issue_url": "https://api.github.com/repos/acme/alpha/issues/7", "html_url": "https://github.com/acme/alpha/issues/7#issuecomment-9006", "created_at": "2099-01-06T00:00:00Z", "updated_at": "2099-01-06T00:00:00Z", "user": {"login": "owner1"}, "author_association": "OWNER", "body": "again"}]], "repos/acme/beta/": [0, []]}'
ing > "$T/out" 2>&1; check "$(new event number)" "reopened 7
comment 7" "a record that lost its label is a card again, its comments rows"
ghans '{"repos/acme/alpha/issues?state=all": [0, [
   {"id": 107, "number": 7, "state": "closed", "created_at": "2099-01-03T00:00:00Z", "updated_at": "2099-01-07T00:00:00Z", "html_url": "https://github.com/acme/alpha/issues/7", "labels": [{"name": "bug"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "seven"}]],
 "repos/acme/alpha/issues/comments": [0, [
   ]], "repos/acme/beta/": [0, []]}'
ing > "$T/out" 2>&1; check "$(new event number)" "closed 7" "…and closes as one"

echo "ops intake: the open issues, for the board"
smp intake --json > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["why"], [(c["kind"], c["repo"], c["number"], c["author"], c["scope"]) for c in d["open"]])' "$T/out")" \
  "None [('deadman', 'alpha', 4, 'self', 'lab'), ('stall', 'alpha', 2, 'member', 'lab'), ('contact', 'alpha', 1, 'stranger', 'lab')]" "one per open issue, by kind: deadman, stall, contact, bug, other"
sig1=$(field sig < "$T/out")
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["alpha"]["open"]["4"]["created"] += 60; json.dump(d, open(sys.argv[1], "w"))' "$ST"
check "$(smp intake --json | field sig)" "$sig1" "the sig leaves out the clocks"
cp "$ST" "$T/state.keep"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["scopes"]["lab"]["confidential"]=True; json.dump(d, open(sys.argv[1], "w"))' "$T/repos.json"
check "$(smp intake --json | field open)" "[]" "a scope made confidential since the pass: its cards dropped at once"
printf 'not json' > "$T/repos.json"
check "$(smp intake --json | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["open"], d["why"])')" "[] the registry cannot be read: no intake cards (a torn registry is no fence)" "a torn registry: no cards"

echo "ops ingest: a torn registry ingests nothing"
lines=$(wc -l < "$T/logs/intake.jsonl" | tr -d ' ')
ing > "$T/out" 2>&1; check "$? $(wc -l < "$T/logs/intake.jsonl" | tr -d ' ') $(wc -l < "$T/gh.calls" | tr -d ' ')" "2 $lines 0" "the desk is closed: exit 2, no row, nothing asked of GitHub"
cmp -s "$ST" "$T/state.keep"; check "$?" "0" "…the state untouched"
cat > "$T/repos.json" <<EOF
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "secret": {"github": "acme/secret"}},
 "scopes": {"lab": {"repos": ["alpha"]}, "conf": {"repos": ["secret"], "confidential": true, "yard": "$HOSTNAME_"}}}
EOF
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/secret/": [0, []]}'
ing > "$T/out" 2>&1; check "$(grep -c 'acme/secret' "$T/gh.calls") $(grep -c 'confidential scope conf: not read' "$T/out")" "0 1" "a confidential scope with no checkout on its yard: not read, and the job's line says so"
PJ_OWN="$T/own-projects"; OWN="$PJ_OWN/secret/.git"; mkdir -p "$OWN"; printf '%s\n' "$PJ_OWN" > "$(cfg_own regatta/projects)"
ing > "$T/out" 2>&1; check "$(grep -c 'acme/secret' "$T/gh.calls")" "2" "…with one: read here, inside its node (its newest update, its open issues)"
repos_in() { python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["repos"]))' "$1"; }
check "$(repos_in "$ST") $(repos_in "$OWN/ops-desk/intake-state.json")" "['alpha'] ['secret']" "…its state in its own folder alone (ops_scopes.sh has the rest); a repo gone from the registry (beta) leaves the state"
rm -rf "$PJ_OWN" "$(cfg_own regatta/projects)"

echo "ops ingest: a Project's items"
printf '%s\n' user/acme/3 'nonsense' > "$(cfg_own lighthouse/ops-projects)"
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/secret/": [0, []]}'
ing > "$T/out" 2>&1
check "$(new project skipped why)" "user/acme/3 unread GitHub's GraphQL refused the Project's read (FORBIDDEN)
nonsense unread 'nonsense' is not user/<login>/<number> or org/<login>/<number>" "a Project that does not read and a line that names none: each its reason, the rest read"
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["/graphql"]=[200, {"data": {"user": {"projectV2": {"items": {"pageInfo": {"hasNextPage": False}, "nodes": [
  {"id": "PVTI_1", "type": "ISSUE", "createdAt": "2026-10-25T10:00:00Z", "updatedAt": "2026-10-26T10:00:00Z",
   "content": {"__typename": "Issue", "number": 2, "url": "https://github.com/acme/alpha/issues/2", "issueState": "OPEN", "body": "it breaks", "authorAssociation": "OWNER",
               "author": {"login": "owner1"}, "repository": {"nameWithOwner": "acme/alpha"}, "labels": {"nodes": [{"name": "bug"}]}},
   "fieldValues": {"nodes": [{"__typename": "ProjectV2ItemFieldSingleSelectValue", "name": "Todo", "field": {"name": "Status"}},
                             {"__typename": "ProjectV2ItemFieldTextValue", "text": "the issue title", "field": {"name": "Title"}}]}},
  {"id": "PVTI_2", "type": "ISSUE", "createdAt": "2026-10-25T10:00:00Z", "updatedAt": "2026-10-26T10:00:00Z",
   "content": {"__typename": "Issue", "number": 7, "url": "https://github.com/acme/other/issues/7", "issueState": "OPEN", "body": "x", "authorAssociation": "NONE",
               "author": {"login": "z"}, "repository": {"nameWithOwner": "acme/secret"}, "labels": {"nodes": []}}, "fieldValues": {"nodes": []}},
  {"id": "PVTI_3", "type": "ISSUE", "createdAt": "2026-10-25T10:00:00Z", "updatedAt": "2026-10-26T10:00:00Z",
   "content": {"__typename": "Issue", "number": 3, "url": "https://github.com/acme/alpha/issues/3", "issueState": "OPEN", "body": "a step <!-- helm-issues step k -->", "authorAssociation": "OWNER",
               "author": {"login": "owner1"}, "repository": {"nameWithOwner": "acme/alpha"}, "labels": {"nodes": [{"name": "planned"}, {"name": "step"}]}}, "fieldValues": {"nodes": []}}]}}}}}]; json.dump(a, open(sys.argv[1], "w"))' "$T/answers.json"
printf '%s\n' user/acme/3 > "$(cfg_own lighthouse/ops-projects)"
sed -i.bak 's/, "yard": "[^"]*"//' "$T/repos.json" && rm -f "$T/repos.json.bak"
ing > "$T/out" 2>&1
check "$(new event project item repo number kind state author fields | grep '^item')" "item user/acme/3 PVTI_1 alpha 2 bug open member {'Status': 'Todo'}" \
  "an item with its fields (no text field), its issue's repo, kind and author; a fenced scope's item and a step's record skipped"
check "$(grep -c 'the issue title' "$T/logs/intake.jsonl")" "0" "…no text field's value in a row"
check "$(python3 -c 'import json,sys; c=[json.loads(l) for l in open(sys.argv[1])]; g=[x for x in c if x["url"].endswith("/graphql")]; b=json.dumps(g[-1]["body"]); print(g[-1]["headers"]["Authorization"] == "Bearer " + sys.argv[2], "mutation" in b, "projectV2(number" in b)' "$T/calls" "$TOK")" \
  "True False True" "…read with the owner's token in the header, a query, never a mutation"
ing > "$T/out" 2>&1; check "$(new event | wc -l | tr -d ' ')" "0" "the same items again: no row (the Project's own since)"
check "$(python3 -c 'import json,sys; c=[json.loads(l) for l in open(sys.argv[1])]; q=[x for x in c if x["url"].endswith("/graphql")][-1]["body"]["query"]; print("issueState: state" in q and "prState: state" in q)' "$T/calls")" "True" \
  "the query aliases Issue's and PullRequest's state (two enum types under one key fail GraphQL's validation)"
printf '%s\n' user/acme/4 > "$(cfg_own lighthouse/ops-projects)"
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["/graphql"]=[200, {"data": {"user": {"projectV2": {"items": {"pageInfo": {"hasNextPage": True, "endCursor": "c"}, "nodes": [
  {"id": "PVTI_8", "type": "ISSUE", "createdAt": "2026-10-25T10:00:00Z", "updatedAt": "2026-10-26T10:00:00Z",
   "content": {"__typename": "Issue", "number": 8, "url": "https://github.com/elsewhere/hidden/issues/8", "issueState": "OPEN", "body": "y", "authorAssociation": "NONE",
               "author": {"login": "z"}, "repository": {"nameWithOwner": "elsewhere/hidden"}, "labels": {"nodes": []}}, "fieldValues": {"nodes": []}},
  {"id": "PVTI_10", "type": "ISSUE", "createdAt": "2026-10-25T10:00:00Z", "updatedAt": "2026-10-26T10:00:00Z",
   "content": {"__typename": "Issue", "number": 10, "url": "https://github.com/elsewhere/from-url/issues/10", "issueState": "OPEN", "body": "z", "authorAssociation": "NONE",
               "author": {"login": "z"}, "repository": {}, "labels": {"nodes": []}}, "fieldValues": {"nodes": []}},
  {"id": "PVTI_9", "type": "ISSUE", "createdAt": "2026-10-01T10:00:00Z", "updatedAt": "2026-10-02T10:00:00Z",
   "content": {"__typename": "Issue", "number": 9, "url": "https://github.com/acme/alpha/issues/9", "issueState": "CLOSED", "body": "old", "authorAssociation": "OWNER",
               "author": {"login": "owner1"}, "repository": {"nameWithOwner": "acme/alpha"}, "labels": {"nodes": []}}, "fieldValues": {"nodes": []}}]}}}}}]; json.dump(a, open(sys.argv[1], "w"))' "$T/answers.json"
ing > "$T/out" 2>&1
check "$(new event item repo slug url number state | grep '^item' | sort -u)" "item PVTI_10 None None None 10 open
item PVTI_8 None elsewhere/hidden None 8 open" \
  "a first read: an unregistered repo keeps its supplied slug with null repo and url, never infers from url, and drops closed history"
has "$(cat "$T/out")" "Projects cut at their first user/acme/4" "…a read the page cap ended is said, never silent"
rm -f "$(cfg_own lighthouse/ops-projects)"

echo "ops ingest: a repo in an open scope and a confidential one is fenced"
cp "$T/repos.json" "$T/repos.keep"
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "secret": {"github": "acme/secret"}},
 "scopes": {"all": {"repos": ["*"]}, "conf": {"repos": ["secret"], "confidential": true, "yard": "elsewhere"}}}
EOF
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/secret/": [0, []]}'
ing > "$T/out" 2>&1; check "$(grep -c 'acme/secret' "$T/gh.calls") $(python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); print(s["fenced"], "secret" in s["repos"])' "$ST")" "0 ['conf'] False" \
  "an umbrella scope listed first never opens a confidential one's repo: fenced, its state dropped"
# the skip row and the job's line of a pass that meets the fenced scope anew, "$1" what runs ops
anew() { python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); s["fenced"]=[]; json.dump(s, open(sys.argv[1], "w"))' "$ST"
  ing > "$T/out" 2>&1; new scope skipped repos unnamed | grep fenced; sed -n 's/.*; \(fenced: [^;]*\).*/\1/p' "$T/out"; }
cp "$T/repos.json" "$T/repos.two"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["grp/deal"]={"github": "acme/deal"}; d["scopes"]["conf"]["repos"].append("grp/deal"); json.dump(d, open(sys.argv[1], "w"))' "$T/repos.json"
check "$(anew)" "conf fenced ['grp/deal', 'secret'] -
fenced: conf (grp/deal, secret)" "a fenced scope's repos named in the skip row (no unnamed) and the job's line"
echo grp > "$(cfg_own regatta/guarded)"
check "$(anew)" "conf fenced ['grp/deal', 'secret'] -
fenced: conf (grp/deal, secret)" "…one the guard list holds, by its group: still named identically (names-open S19)"
rm -f "$(cfg_own regatta/guarded)"
smp_was=$(declare -f smp)
HK=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; print(find_core.hooks())' "$C/lib")
smp() { : > "$T/calls"; python3 "$C/tests/policy_lost.py" "$HK" "$(cfg_own regatta/guarded)" "$T/sample.py" "$OPS" "$T/answers.json" "$T/calls" "$TL" "$@"; }
check "$(anew)" "conf fenced ['grp/deal', 'secret'] -
fenced: conf (grp/deal, secret)" "…the guard list lost after the start: still named identically"
eval "$smp_was"; rmdir "$(cfg_own regatta/guarded)"
cp "$ST" "$T/st.keep"; mv "$T/repos.json" "$T/repos.away"
check "$(anew) $(grep -c 'secret\|deal' "$T/out") $(grep -c 'acme/' "$T/gh.calls") $(grep -c '0 repos read' "$T/out")" " 0 0 1" "…a configured registry missing: the pass ran, nothing named, nothing read"
cp "$T/st.keep" "$ST"; rm -f "$T/repos.away"; cp "$T/repos.two" "$T/repos.json"
python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); s["repos"]["secret"]={"open": {"7": {"number": 7, "kind": "bug"}}}; json.dump(s, open(sys.argv[1], "w"))' "$ST"
check "$(smp intake --json | python3 -c 'import json,sys; r=[c["repo"] for c in json.load(sys.stdin)["open"]]; print("secret" in r, "alpha" in r)')" "False True" "…nor cards it, the umbrella's other repos carded"
cp "$T/repos.keep" "$T/repos.json"

echo "ops ingest: one pass at a time"
python3 -c 'import fcntl,sys,time; f=open(sys.argv[1],"a"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2],"w").close(); time.sleep(120)' "$T/logs/intake.lock" "$T/locked" &
LK=$!; i=0; while [ ! -e "$T/locked" ] && [ $i -lt 75 ]; do sleep 0.2; i=$((i + 1)); done
ing > "$T/out" 2>&1; check "$? $(wc -l < "$T/gh.calls" | tr -d ' ')" "0 0" "another pass holds the lock: this one skipped, nothing read"
has "$(cat "$T/out")" "another pass holds" "…saying so"
kill "$LK" 2>/dev/null; wait "$LK" 2>/dev/null
# ---- S5: the intake's fixes ---------------------------------------------------------------------
echo "ops ingest (S5): the logbook and beacon's sink beside the registry, bots, the daily re-read, the first cursor"
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot", "repos": {"alpha": {"github": "acme/alpha"}}, "scopes": {"lab": {"repos": ["alpha"]}}}
EOF
rm -f "$ST" "$T/logs/intake.jsonl"
mkdir -p "$(cfg_own helm)"; printf '%s\n' acme/logbook > "$(cfg_own helm/logbook-repo)"
mkdir -p "$(cfg_own beacon)"; printf '%s\n' '{"sink": {"type": "github", "repo": "acme/inbox"}}' > "$(cfg_own beacon/config.json)"
printf '%s\n' 'Beacon-App[bot]' > "$(cfg_own lighthouse/ops-bots)"
ghans '{"repos/acme/alpha/issues?state=open": [0, [
   {"id": 201, "number": 1, "state": "open", "created_at": "2026-10-20T10:00:00Z", "updated_at": "2026-10-21T10:00:00Z", "html_url": "https://github.com/acme/alpha/issues/1",
    "labels": [{"name": "bug"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "b1"},
   {"id": 202, "number": 2, "state": "open", "created_at": "2026-10-20T10:00:00Z", "updated_at": "2026-10-23T09:00:00Z", "html_url": "https://github.com/acme/alpha/issues/2",
    "labels": [{"name": "bug"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "b2"}]],
 "repos/acme/logbook/issues?state=open": [0, [
   {"id": 301, "number": 5, "state": "open", "created_at": "2026-10-22T10:00:00Z", "updated_at": "2026-10-22T10:00:00Z", "html_url": "https://github.com/acme/logbook/issues/5",
    "labels": [{"name": "deadman"}], "user": {"login": "deadman-acme[bot]"}, "author_association": "NONE", "body": "late"}]],
 "repos/acme/inbox/issues?state=open": [0, [
   {"id": 401, "number": 9, "state": "open", "created_at": "2026-10-22T10:00:00Z", "updated_at": "2026-10-22T10:00:00Z", "html_url": "https://github.com/acme/inbox/issues/9",
    "labels": [], "user": {"login": "beacon-app[bot]"}, "author_association": "NONE", "body": "Hi, write to jane@example.com"},
   {"id": 402, "number": 10, "state": "open", "created_at": "2026-10-22T10:00:00Z", "updated_at": "2026-10-22T10:00:00Z", "html_url": "https://github.com/acme/inbox/issues/10",
    "labels": [{"name": "bug"}, {"name": "job"}], "user": {"login": "beacon-app[bot]"}, "author_association": "NONE", "body": "your form is broken, call 555"}]],
 "repos/acme/alpha/issues?sort=updated&direction=desc": [0, [{"id": 299, "number": 7, "state": "closed", "updated_at": "2026-10-25T08:00:00Z"}]],
 "repos/acme/logbook/issues?sort=updated&direction=desc": [0, [{"id": 301, "number": 5, "state": "open", "updated_at": "2026-10-22T10:00:00Z"}]],
 "repos/acme/inbox/issues?sort=updated&direction=desc": [0, [{"id": 402, "number": 10, "state": "open", "updated_at": "2026-10-22T10:00:00Z"}]]}'
ing > "$T/out" 2>&1; check "$?" "0" "a first pass over the registry and the two configured repos"
check "$(new event repo slug number kind author scope | sort)" "seen acme/inbox acme/inbox 10 contact bot None
seen acme/inbox acme/inbox 9 contact bot None
seen acme/logbook acme/logbook 5 deadman stranger None
seen alpha acme/alpha 1 bug member lab
seen alpha acme/alpha 2 bug member lab" "helm/logbook-repo and beacon's sink.repo read, keyed by their slug; every sink issue a contact, its labels whatever they say (a visitor's words never reach a model); a bot ops-bots names is \`bot\`, one it does not a stranger"
check "$(python3 -c 'import json,sys; r=json.load(open(sys.argv[1]))["repos"]; print(r["alpha"]["since"], r["alpha"]["edge"], r["acme/logbook"]["since"])' "$ST")" \
  "2026-10-25T08:00:00Z ['299'] 2026-10-22T10:00:00Z" "the first cursor is the newest update of any issue (a closed one here), its id the edge: GitHub's clock, never this host's, and never the open set's newest, whose history the next pass would replay"
check "$(grep -c 'per_page=1&' "$T/gh.calls") $(grep -c -- '--paginate.*per_page=1&' "$T/gh.argv")" "3 0" "…one unpaginated page a repo"
check "$(smp intake --json | python3 -c 'import json,sys; print(sorted((c["repo"], c["number"]) for c in json.load(sys.stdin)["open"]))')" \
  "[('acme/inbox', 9), ('acme/inbox', 10), ('acme/logbook', 5), ('alpha', 1), ('alpha', 2)]" "…their issues carded beside the registry's"
check "$(grep -c 'jane@example.com' "$T/logs/intake.jsonl" "$ST" | awk -F: '{s+=$2} END {print s}')" "0" "…the contact's words in no row and no state"
ghans '{"repos/acme/alpha/issues?state=all": [0, []], "repos/acme/alpha/issues/comments": [0, []],
 "repos/acme/alpha/issues?state=open": [0, [{"id": 201, "number": 1, "state": "open", "updated_at": "2026-10-21T10:00:00Z", "labels": [{"name": "bug"}], "user": {"login": "owner1"}, "author_association": "OWNER", "body": "b1"}]],
 "repos/acme/logbook/": [0, []], "repos/acme/inbox/": [0, []]}'
ing > "$T/out" 2>&1; check "$(new event | wc -l | tr -d ' ') $(grep -c 'issues?state=open' "$T/gh.calls")" "0 0" "the next pass within a day: no state=open re-read"
check "$(grep -c 'repos/acme/alpha/issues?state=all&.*since=2026-10-25T08%3A00%3A00Z' "$T/gh.calls") $(grep -c 'repos/acme/alpha/issues/comments?.*since=2026-10-25T08%3A00%3A00Z' "$T/gh.calls")" "1 1" \
  "…the second pass reads from the first cursor, the newest update of any issue: no history replayed"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); [r.update(reconciled=1) for r in d["repos"].values()]; json.dump(d, open(sys.argv[1], "w"))' "$ST"
ing > "$T/out" 2>&1
check "$(new event repo number kind | sort)" "dropped acme/inbox 10 contact
dropped acme/inbox 9 contact
dropped acme/logbook 5 deadman
dropped alpha 2 bug" "a day on: the open set re-read, and a card GitHub no longer lists open is dropped (deleted, transferred, closed unseen)"
check "$(smp intake --json | python3 -c 'import json,sys; print([(c["repo"], c["number"]) for c in json.load(sys.stdin)["open"]])')" "[('alpha', 1)]" "…its card gone from the board"
check "$(python3 -c 'import json,sys,time; r=json.load(open(sys.argv[1]))["repos"]["alpha"]; print(time.time() - r["reconciled"] < 120)' "$ST")" "True" "…the re-read's time kept"
ghans '{"repos/acme/": [1, "gh: HTTP 502: Bad Gateway"]}'
ing > "$T/out" 2>&1; check "$?" "5" "a pass that read no repo at all: exit 5 (never 0, never 1)"
has "$(cat "$T/out")" "no repo read at all" "…saying so"
printf '%s\n' acme/inbox > "$(cfg_own helm/logbook-repo)"
cat > "$T/unit.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec)
loader.exec_module(ops)
print(ops.extra_repos({}))
print(ops.named_paths("the crash is in modules/x/bin/tool. See ./modules/x/README.md, and a/b; v1.2 too"))
PY
check "$(python3 "$T/unit.py" "$OPS" | head -1)" "{'acme/inbox': ('acme/inbox', 'contact')}" "the sink and the logbook one repo: its issues contacts (the sink wins the slug)"
check "$(python3 "$T/unit.py" "$OPS" | tail -1)" "['modules/x/bin/tool', 'modules/x/README.md', 'a/b']" "a named path loses a sentence's closing punctuation and a leading ./"
rm -f "$(cfg_own helm/logbook-repo)" "$(cfg_own beacon/config.json)" "$(cfg_own lighthouse/ops-bots)"

# ---- evolve-ops-intake: public twins, oldest-reconciled polling, ops intake --check --------------
echo "ops ingest: .helloworld/remote public twins, same cursor and fence rules"
PJ_TW="$T/twins-projects"
mkdir -p "$PJ_TW/alpha/.helloworld" "$PJ_TW/secret/.helloworld" "$PJ_TW/dup/.helloworld" "$PJ_TW/nongh/.helloworld" "$PJ_TW/linked/.helloworld"
printf '%s\n' 'https://github.com/pub/alpha.git' > "$PJ_TW/alpha/.helloworld/remote"
printf '%s\n' 'https://github.com/pub/secret.git' > "$PJ_TW/secret/.helloworld/remote"
printf '%s\n' 'https://github.com/acme/dup.git' > "$PJ_TW/dup/.helloworld/remote"
printf '%s\n' 'https://example.org/other/nongh.git' > "$PJ_TW/nongh/.helloworld/remote"
printf '%s\n' 'https://github.com/pub/linked.git' > "$T/linked-remote"
ln -s "$T/linked-remote" "$PJ_TW/linked/.helloworld/remote"
printf '%s\n' "$PJ_TW" > "$(cfg_own regatta/projects)"
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "secret": {"github": "acme/secret"},
           "dup": {"github": "acme/dup"}, "nongh": {"github": "acme/nongh"},
           "linked": {"github": "acme/linked"}},
 "scopes": {"lab": {"repos": ["alpha", "dup", "nongh", "linked"]},
            "conf": {"repos": ["secret"], "confidential": true, "yard": "elsewhere"}}}
EOF
rm -f "$ST" "$T/logs/intake.jsonl"
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/dup/": [0, []], "repos/acme/nongh/": [0, []], "repos/acme/linked/": [0, []],
 "repos/pub/alpha/issues?state=open": [0, [
   {"id": 501, "number": 3, "state": "open", "created_at": "2026-12-10T10:00:00Z", "updated_at": "2026-12-11T10:00:00Z",
    "html_url": "https://github.com/pub/alpha/issues/3", "labels": [], "user": {"login": "outside"},
    "author_association": "NONE", "body": "a question on the twin"}]],
 "repos/pub/alpha/issues?sort=updated&direction=desc": [0, [{"id": 501, "number": 3, "state": "open", "updated_at": "2026-12-11T10:00:00Z"}]],
 "repos/pub/secret/issues?state=open": [0, [
   {"id": 502, "number": 4, "state": "open", "created_at": "2026-12-10T10:00:00Z", "updated_at": "2026-12-11T10:00:00Z",
    "html_url": "https://github.com/pub/secret/issues/4", "labels": [], "user": {"login": "outside"},
    "author_association": "NONE", "body": "fenced twin"}]],
 "repos/pub/secret/issues?sort=updated&direction=desc": [0, [{"id": 502, "number": 4, "state": "open", "updated_at": "2026-12-11T10:00:00Z"}]]}'
ing > "$T/out" 2>&1; check "$?" "0" "ingest with .helloworld/remote twins exits 0"
check "$(new event repo slug number kind author scope | grep 'pub/alpha')" "seen pub/alpha pub/alpha 3 other stranger None" \
  "unfenced twin yields rows keyed by its slug, kind other, no scope"
check "$(grep -c 'pub/secret' "$T/gh.calls") $(grep -c 'pub/linked' "$T/gh.calls") $(grep -c 'other/nongh' "$T/gh.calls")" "0 0 0" \
  "fenced repo's twin, symlinked remote and non-GitHub remote are never polled"
check "$(grep -c 'repos/acme/dup/issues?state=open' "$T/gh.calls")" "1" "a remote duplicating a registry repo is polled once"
check "$(smp intake --json | python3 -c 'import json,sys; print([(c["repo"], c["slug"], c["number"]) for c in json.load(sys.stdin)["open"]])')" \
  "[('pub/alpha', 'pub/alpha', 3)]" "twin open issue is carded by ops intake --json"
# the pass right after a twin's first read cannot read its remote (a checkout rewriting it): it keeps its cursor,
# and back, it writes no `seen` again
mv "$PJ_TW/alpha/.helloworld/remote" "$T/alpha-remote.away"
ghans '{"repos/acme/": [0, []]}'
ing > "$T/out" 2>&1
check "$? $(grep -c 'pub/alpha' "$T/gh.calls") $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["repos"]["pub/alpha"]["since"])' "$ST")" \
  "0 0 2026-12-11T10:00:00Z" "a twin whose remote cannot be read for a pass keeps its cursor"
mv "$T/alpha-remote.away" "$PJ_TW/alpha/.helloworld/remote"
ghans '{"repos/acme/": [0, []], "repos/pub/alpha/issues?state=all": [0, []], "repos/pub/alpha/issues/comments": [0, []]}'
ing > "$T/out" 2>&1
check "$? $(new event | wc -l | tr -d ' ') $(grep -c 'repos/pub/alpha/issues?state=all&.*since=2026-12-11T10%3A00%3A00Z' "$T/gh.calls")" "0 0 1" \
  "a twin listed again reads on from its kept cursor, no second seen row"
# same cursor rules: second pass uses the twin's since cursor and emits no duplicate row
ghans '{"repos/acme/": [0, []], "repos/pub/alpha/issues?state=all": [0, []], "repos/pub/alpha/issues/comments": [0, []]}'
ing > "$T/out" 2>&1
check "$? $(new event | wc -l | tr -d ' ') $(grep -c 'repos/pub/alpha/issues?state=all&.*since=2026-12-11T10%3A00%3A00Z' "$T/gh.calls")" "0 0 1" \
  "twin follows the same since cursor on subsequent passes"
# fencing retroactively drops the twin's card in ops intake --json
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["scopes"]["lab"]["confidential"]=True; json.dump(d, open(sys.argv[1], "w"))' "$T/repos.json"
check "$(smp intake --json | field open)" "[]" "a scope made confidential drops its twin's cards at once"
ghans '{"repos/acme/": [0, []]}'
# the clone's remote is away too: the drop is judged from the listing's source key, never by opening the clone
mv "$PJ_TW/alpha/.helloworld/remote" "$T/alpha-remote.away"
ing > "$T/out" 2>&1
check "$? $(python3 -c 'import json,sys; print("pub/alpha" in json.load(open(sys.argv[1]))["repos"])' "$ST")" "5 False" \
  "a confidential repo's twin state is dropped at once, never kept through a missed listing, its clone unread (the pass reads no repo: exit 5)"
mv "$T/alpha-remote.away" "$PJ_TW/alpha/.helloworld/remote"
# on the confidential scope's own yard, its repo is read, but its twin is STILL skipped (never emitted with scope: None)
cat > "$T/repos.json" <<EOF
{"machine_account": "acme-bot",
 "repos": {"secret": {"github": "acme/secret"}},
 "scopes": {"all": {"repos": ["*"]}, "conf": {"repos": ["secret"], "confidential": true, "yard": "$HOSTNAME_"}}}
EOF
mkdir -p "$PJ_TW/secret/.git"   # the scope's own folder stands in it
ghans '{"repos/acme/secret/": [0, []],
 "repos/pub/secret/issues?state=open": [0, [
   {"id": 502, "number": 4, "state": "open", "created_at": "2026-12-10T10:00:00Z", "updated_at": "2026-12-11T10:00:00Z",
    "html_url": "https://github.com/pub/secret/issues/4", "labels": [], "user": {"login": "outside"},
    "author_association": "NONE", "body": "yard twin"}]],
 "repos/pub/secret/issues?sort=updated&direction=desc": [0, [{"id": 502, "number": 4, "state": "open", "updated_at": "2026-12-11T10:00:00Z"}]]}'
ing > "$T/out" 2>&1
check "$? $(grep -c 'pub/secret' "$T/gh.calls") $(grep -c 'acme/secret' "$T/gh.calls")" "0 0 2" \
  "on a confidential scope's yard (even under an open * scope), its twin is never polled"
# default extra_repos(repos) with reg=None fails closed against repos.json (and on a torn registry)
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "secret": {"github": "acme/secret"}},
 "scopes": {"lab": {"repos": ["alpha"]}, "conf": {"repos": ["secret"], "confidential": true, "yard": "elsewhere"}}}
EOF
cat > "$T/twin_guards.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec)
loader.exec_module(ops)
r1 = ops.extra_repos({"alpha": {"github": "acme/alpha"}, "secret": {"github": "acme/secret"}})
print("default_reg", sorted(r1.items()))
# key collisions with repos.json: twin_of without github, different github, or fenced without github
r2 = ops.extra_repos({"alpha": {"github": "acme/alpha"}, "pub/alpha": {"twin_of": "alpha"}})
r3 = ops.extra_repos({"alpha": {"github": "acme/alpha"}, "pub/alpha": {"github": "acme/other-slug"}})
print("collide_skip", r2, r3)
# torn registry with default reg=None fails closed (skips twin discovery)
rp = os.environ["CLAUDE_REPOS_JSON"]
keep = open(rp, encoding="utf-8").read()
try:
    open(rp, "w", encoding="utf-8").write("{torn")
    print("torn_reg", ops.extra_repos({"alpha": {"github": "acme/alpha"}}))
finally:
    open(rp, "w", encoding="utf-8").write(keep)
PY
check "$(python3 "$T/twin_guards.py" "$OPS")" "default_reg [('pub/alpha', ('pub/alpha', 'other'))]
collide_skip {} {}
torn_reg {}" "extra_repos(reg=None) enforces confidential scopes, skips colliding repos.json keys, and fails closed on a torn registry"

# key collision in ingest/open_items/intake --check: a repos.json entry sharing the twin's key keeps its own slug and fence
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "pub/alpha": {"github": "acme/other-slug"}},
 "scopes": {"lab": {"repos": ["alpha", "pub/alpha"]}}}
EOF
rm -f "$ST" "$T/logs/intake.jsonl"
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/other-slug/": [0, []], "repos/pub/alpha/": [0, []]}'
ing > "$T/out" 2>&1
check "$? $(grep -c 'acme/other-slug' "$T/gh.calls") $(grep -c 'pub/alpha' "$T/gh.calls")" "0 2 0" \
  "a registry key matching a twin slug keeps its own github slug in ingest and is not clobbered"
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "pub/alpha": {"hosts": []}},
 "scopes": {"lab": {"repos": ["alpha"]}, "conf": {"repos": ["pub/alpha"], "confidential": true, "yard": "elsewhere"}}}
EOF
python3 -c 'import json,sys; open(sys.argv[1], "w").write(json.dumps({"repos": {"pub/alpha": {"open": {"7": {"number": 7, "kind": "bug"}}}}}))' "$ST"
check "$(smp intake --json | field open)" "[]" "a fenced repos.json key without github is never carded via twin fallback"

# read-only polling: ops classify and ops land never fetch, label, unlabel, or comment on a public twin
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}},
 "scopes": {"lab": {"repos": ["alpha"]}}}
EOF
cat > "$T/twin_ro.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys, time
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec)
loader.exec_module(ops)
now = int(time.time())
# arm the desk and configure ops.json
(ops.common.CONFIG / "lighthouse" / "ops.json").write_text(json.dumps({"dry": False, "repos": ["alpha"]}))
(ops.common.CONFIG / "lighthouse" / "ops-arm.json").write_text(json.dumps({"armed": True}))
assert ops.armed()[0] is True, ops.armed()
# seed intake state + intake.jsonl with an owner-filed bug on public twin pub/alpha#7
ops.intake_state_file().write_text(json.dumps({"repos": {
    "pub/alpha": {"since": "2026-12-19T00:00:00Z", "reconciled": now, "open": {"7": {"number": 7, "kind": "bug"}}}
}}))
ops.intake_file().write_text(json.dumps({
    "seen": now, "event": "opened", "repo": "pub/alpha", "slug": "pub/alpha", "scope": None,
    "number": 7, "kind": "bug", "label": "bug", "state": "open", "author": "self", "body_sha": "abc123"
}) + "\n")
# also seed a stale cand entry for pub/alpha#7 to ensure classify drops it without calling unlabel()
ops.classify_state_file().write_text(json.dumps({"offset": 0, "done": {}, "pending": {}, "cand": {
    "pub/alpha#7": {"state": "labelled", "by": "desk", "slug": "pub/alpha", "target": "alpha",
                    "verdict_ts": now - 90000, "ts": now - 90000,
                    "row": {"repo": "pub/alpha", "number": 7, "kind": "bug"}}
}}))
# and seed ops-land.json with pub/alpha#7 as takeable/auto to ensure land() holds it with zero writes
ops.ops_land.state_file(ops.OPS).write_text(json.dumps({"bugs": {
    "pub/alpha#7": {"slug": "pub/alpha", "number": 7, "repo": "pub/alpha", "target": "alpha",
                    "verdict_ts": now - 90000, "since": now - 90000, "state": "takeable"}
}, "ended": {}}))
writes, fetches, probed = [], [], []
ops.gh_write = lambda m, p, d: writes.append((m, p, d))
ops.gh_json = lambda p: fetches.append(p) or {}
ops.gate_down = lambda: probed.append(1) or "lighthouse.importance is off (when_off: skip)"
crows, csum, crc = ops.classify(now=now)
cst = json.loads(ops.classify_state_file().read_text())
lrows, lsum, lrc = ops.land(now=now)
print("ro", ops.armed()[0], len(probed), crc, len(crows), "pub/alpha#7" in cst.get("cand", {}), lrc,
      [(r.get("event"), r.get("why")) for r in lrows], len(writes), len(fetches))
PY
check "$(python3 "$T/twin_ro.py" "$OPS")" "ro True 0 0 0 False 0 [('held', 'public twin is read-only')] 0 0" \
  "public twin is read-only when armed: classify skips/drops it without gate probe, fetch or unlabel; land holds it with zero writes"
rm -f "$(cfg_own lighthouse/ops.json)" "$(cfg_own lighthouse/ops-arm.json)" "$T/logs/classify-state.json" "$T/logs/ops-land.json" "$T/logs/ops-land.jsonl" "$T/logs/ops-verdicts.jsonl"

# sink, logbook, and non-twin_of registry repos win over .helloworld/remote twins in extra_repos, classify, and land
mkdir -p "$PJ_TW/beta/.helloworld"
printf '%s\n' 'https://github.com/acme/logbook.git' > "$PJ_TW/beta/.helloworld/remote"
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "beta": {"github": "acme/beta"},
           "dup": {"github": "acme/dup"}, "pub-reg": {"github": "pub/reg", "twin_of": "alpha"}},
 "scopes": {"lab": {"repos": ["alpha", "beta", "dup", "pub-reg"]}}}
EOF
mkdir -p "$(cfg_own beacon)" "$(cfg_own helm)"
printf '%s\n' '{"sink": {"type": "github", "repo": "pub/alpha"}}' > "$(cfg_own beacon/config.json)"
printf '%s\n' 'acme/logbook' > "$(cfg_own helm/logbook-repo)"
cat > "$T/twin_sink.py" <<'PY'
import importlib.machinery, importlib.util, json, sys, time
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec)
loader.exec_module(ops)
reg, _ = ops.common.read_registry()
repos = reg["repos"]
print("extras", sorted(ops.extra_repos({"alpha": {"github": "acme/alpha"}}).items()))
print("twins",
      ops.is_public_twin("pub/alpha", "pub/alpha", repos, reg=reg),
      ops.is_public_twin("acme/logbook", "acme/logbook", repos, reg=reg),
      ops.is_public_twin("dup", "acme/dup", repos, reg=reg),
      ops.is_public_twin(None, "acme/dup", repos, reg=reg),
      ops.is_public_twin("pub-reg", "pub/reg", repos, reg=reg),
      ops.is_public_twin("pub/reg", "pub/reg", repos, reg=reg),
      ops.is_public_twin("pub/reg", None, repos, reg=reg))
now = int(time.time())
(ops.common.CONFIG / "lighthouse" / "ops.json").write_text(json.dumps({"dry": False, "repos": ["alpha", "dup"]}))
(ops.common.CONFIG / "lighthouse" / "ops-arm.json").write_text(json.dumps({"armed": True}))
ops.intake_state_file().write_text(json.dumps({"repos": {
    "pub/alpha": {"since": "2026-12-19T00:00:00Z", "reconciled": now, "open": {"1": {"number": 1, "kind": "contact"}}},
    "acme/logbook": {"since": "2026-12-19T00:00:00Z", "reconciled": now, "open": {"2": {"number": 2, "kind": "deadman"}}},
    "dup": {"since": "2026-12-19T00:00:00Z", "reconciled": now, "open": {"3": {"number": 3, "kind": "deadman"}}},
    "pub-reg": {"since": "2026-12-19T00:00:00Z", "reconciled": now, "open": {"4": {"number": 4, "kind": "bug"}}},
}}))
ops.intake_file().write_text("\n".join(json.dumps(r) for r in (
    {"seen": now, "event": "opened", "repo": "pub/alpha", "slug": "pub/alpha", "scope": None,
     "number": 1, "kind": "contact", "label": None, "state": "open", "author": "stranger", "body_sha": "s1"},
    {"seen": now, "event": "opened", "repo": "acme/logbook", "slug": "acme/logbook", "scope": None,
     "number": 2, "kind": "deadman", "label": "deadman", "state": "open", "author": "self", "body_sha": "s2"},
    {"seen": now, "event": "opened", "repo": "dup", "slug": "acme/dup", "scope": "lab",
     "number": 3, "kind": "deadman", "label": "deadman", "state": "open", "author": "self", "body_sha": "s3"},
    {"seen": now, "event": "opened", "repo": "pub-reg", "slug": "pub/reg", "scope": "lab",
     "number": 4, "kind": "bug", "label": "bug", "state": "open", "author": "self", "body_sha": "s4"},
)) + "\n")
ops.classify_state_file().write_text(json.dumps({"offset": 0, "done": {}, "pending": {}, "cand": {}}))
probed = []
ops.gate_down = lambda: probed.append(1) or "gate off"
crows, _, crc = ops.classify(now=now)
print("classify", crc, len(probed), sorted((r["key"], r["would"]) for r in crows))
ops.ops_land.state_file(ops.OPS).write_text(json.dumps({"bugs": {
    "acme/logbook#2": {"slug": "acme/logbook", "number": 2, "repo": "acme/logbook", "target": "alpha",
                       "verdict_ts": now - 90000, "since": now - 90000, "state": "takeable"},
    "dup#3": {"slug": "acme/dup", "number": 3, "repo": "dup", "target": "dup",
              "verdict_ts": now - 90000, "since": now - 90000, "state": "takeable"},
    "pub-reg#4": {"slug": "pub/reg", "number": 4, "repo": "pub-reg", "target": "alpha",
                  "verdict_ts": now - 90000, "since": now - 90000, "state": "takeable"},
}, "ended": {}}))
ops.gh_json = lambda p: {"state": "open", "labels": [{"name": "ops:takeable"}]} if "/issues/" in p else []
ops.gh_write = lambda m, p, d: None
lrows, _, lrc = ops.land(now=now)
held_twins = sorted(r["key"] for r in lrows if r.get("event") == "held" and r.get("why") == "public twin is read-only")
print("land", lrc, held_twins)
PY
check "$(python3 "$T/twin_sink.py" "$OPS")" "extras [('acme/logbook', ('acme/logbook', 'other')), ('pub/alpha', ('pub/alpha', 'contact'))]
twins False False False False True True True
classify 0 0 [('acme/logbook#2', 'alarm'), ('dup#3', 'alarm'), ('pub/alpha#1', 'alarm')]
land 0 ['pub-reg#4']" \
  "beacon sink, logbook, and non-twin_of registry repos keep precedence over .helloworld/remote twins in extra_repos, classify, and land"
# the logbook and the sink spelled like a registry key (one without github, one with another): each is still read,
# carded under its own slug and named by --check, as an alarm source must never go silent
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "acme/logbook": {}, "pub/alpha": {"github": "acme/other-slug"}},
 "scopes": {"lab": {"repos": ["alpha"]}}}
EOF
rm -f "$ST" "$T/logs/intake.jsonl"
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/other-slug/": [0, []], "repos/acme/logbook/": [0, []], "repos/pub/alpha/": [0, []]}'
ing > "$T/out" 2>&1
check "$? $(grep -c 'acme/logbook' "$T/gh.calls") $(grep -c 'pub/alpha' "$T/gh.calls") $(grep -c 'acme/other-slug' "$T/gh.calls")" "0 2 2 0" \
  "the logbook and the sink are read though a registry key spells their slug"
cat > "$T/key_spelled.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec)
loader.exec_module(ops)
ops.intake_state_file().write_text(json.dumps({"repos": {
    "acme/logbook": {"open": {"2": {"number": 2, "kind": "deadman"}}},
    "pub/alpha": {"open": {"1": {"number": 1, "kind": "contact"}}}}}))
cards, _ = ops.ops_intake.open_items(ops.OPS)
print("cards", sorted((c["repo"], c["slug"], c["number"]) for c in cards))
rep, _ = ops.ops_intake.intake_check(ops.OPS)
print("check", sorted((r["repo"], r["slug"]) for r in rep["repos"]))
PY
check "$(python3 "$T/key_spelled.py" "$OPS")" "cards [('acme/logbook', 'acme/logbook', 2), ('pub/alpha', 'pub/alpha', 1)]
check [('acme/logbook', 'acme/logbook'), ('alpha', 'acme/alpha'), ('pub/alpha', 'pub/alpha')]" \
  "a logbook or sink sharing a registry key keeps its own cards and slug, and intake --check names it"
rm -f "$ST" "$T/logs/intake.jsonl"
rm -rf "$PJ_TW/beta"
rm -f "$(cfg_own beacon/config.json)" "$(cfg_own helm/logbook-repo)" "$(cfg_own lighthouse/ops.json)" "$(cfg_own lighthouse/ops-arm.json)" \
      "$T/logs/classify-state.json" "$T/logs/ops-land.json" "$T/logs/ops-land.jsonl" "$T/logs/ops-verdicts.jsonl"

# a registry key paired with a twin's slug (a stale row from before a repo split) is still a twin: the writes go to the slug
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "dup": {"github": "acme/dup"},
           "pub-reg": {"github": "pub/reg", "twin_of": "alpha"}, "pub/beta": {"twin_of": "alpha"}},
 "scopes": {"lab": {"repos": ["alpha", "dup", "pub-reg", "pub/beta"]}}}
EOF
cat > "$T/twin_split.py" <<'PY'
import importlib.machinery, importlib.util, json, sys, time
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec)
loader.exec_module(ops)
reg, _ = ops.common.read_registry()
repos = reg["repos"]
print("split",
      ops.is_public_twin("alpha", "pub/alpha", repos, reg=reg),
      ops.is_public_twin("alpha", "pub/reg", repos, reg=reg),
      ops.is_public_twin("alpha", "pub/beta", repos, reg=reg),
      ops.is_public_twin(None, "pub/beta", repos, reg=reg),
      ops.is_public_twin("alpha", "acme/alpha", repos, reg=reg),
      ops.is_public_twin("dup", "acme/dup", repos, reg=reg))
# twins the polling set leaves out are still never written: confidential on its yard, key-spelled; off the yard
# the scope's clone is never opened, so there its twin is protected only as a twin_of entry
here = ops.common.host_name()
one = {"alpha": {"github": "acme/alpha"}}
def conf(yard):
    return {"repos": one, "scopes": {"c": {"repos": ["alpha"], "confidential": True, "yard": yard}}}
keyed = {"alpha": {"github": "acme/alpha"}, "pub/alpha": {"github": "acme/other-slug"}}
print("unpolled",
      ops.is_public_twin("alpha", "pub/alpha", one, reg=conf(here)),
      ops.is_public_twin("alpha", "pub/alpha", one, reg=conf("elsewhere")),
      ops.is_public_twin("alpha", "pub/alpha", keyed, reg={"repos": keyed, "scopes": {}}),
      ops.is_public_twin("pub/alpha", "acme/other-slug", keyed, reg={"repos": keyed, "scopes": {}}),
      ops.is_public_twin("alpha", "acme/alpha", one, reg=conf(here)))
now = int(time.time())
(ops.common.CONFIG / "lighthouse" / "ops.json").write_text(json.dumps({"dry": False, "repos": ["alpha"]}))
(ops.common.CONFIG / "lighthouse" / "ops-arm.json").write_text(json.dumps({"armed": True}))
ops.intake_state_file().write_text(json.dumps({"repos": {
    "alpha": {"since": "2026-12-19T00:00:00Z", "reconciled": now, "open": {"7": {"number": 7, "kind": "bug"}}}}}))
ops.intake_file().write_text("")
cand = {}
for n, slug in ((7, "pub/alpha"), (8, "pub/reg"), (9, "pub/beta")):
    cand["alpha#%d" % n] = {"state": "labelled", "by": "desk", "slug": slug, "target": "alpha",
                            "verdict_ts": now - 90000, "ts": now - 90000,
                            "row": {"repo": "alpha", "number": n, "kind": "bug"}}
ops.classify_state_file().write_text(json.dumps({"offset": 0, "done": {}, "pending": {}, "cand": cand}))
ops.ops_land.state_file(ops.OPS).write_text(json.dumps({"bugs": {
    k: {"slug": c["slug"], "number": c["row"]["number"], "repo": "alpha", "target": "alpha",
        "verdict_ts": now - 90000, "since": now - 90000, "state": "takeable"} for k, c in cand.items()
}, "ended": {}}))
writes, fetches = [], []
ops.gh_write = lambda m, p, d: writes.append((m, p))
ops.gh_json = lambda p: fetches.append(p) or {}
ops.gate_down = lambda: "gate off"
ops.classify(now=now)
left = json.loads(ops.classify_state_file().read_text()).get("cand", {})
lrows, _, _ = ops.land(now=now)
held = sorted(r["key"] for r in lrows if r.get("event") == "held" and r.get("why") == "public twin is read-only")
print("ro", sorted(left), held, writes, [p for p in fetches if "/pub/" in p])
PY
check "$(python3 "$T/twin_split.py" "$OPS")" "split True True True True False False
unpolled True False True False False
ro [] ['alpha#7', 'alpha#8', 'alpha#9'] [] []" \
  "a registry key paired with a .helloworld/remote, twin_of github or slug-keyed twin_of slug is a twin (a confidential one on its yard, a key-spelled one): classify drops it, land holds it, zero writes; off the yard no confidential clone is read"
# classify judges the slug it fetches from today's registry too: beta's github moved onto a twin_of slug since the row
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "beta": {"github": "pub/reg"},
           "pub-reg": {"github": "pub/reg", "twin_of": "alpha"}},
 "scopes": {"lab": {"repos": ["alpha", "beta", "pub-reg"]}}}
EOF
cat > "$T/twin_moved.py" <<'PY'
import importlib.machinery, importlib.util, json, sys, time
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec)
loader.exec_module(ops)
now = int(time.time())
(ops.common.CONFIG / "lighthouse" / "ops.json").write_text(json.dumps({"dry": False, "repos": ["alpha", "beta"]}))
(ops.common.CONFIG / "lighthouse" / "ops-arm.json").write_text(json.dumps({"armed": True}))
ops.intake_state_file().write_text(json.dumps({"repos": {
    "beta": {"since": "2026-12-19T00:00:00Z", "reconciled": now, "open": {"10": {"number": 10, "kind": "bug"}}},
    "alpha": {"since": "2026-12-19T00:00:00Z", "reconciled": now, "open": {"11": {"number": 11, "kind": "bug"}}}}}))
ops.intake_file().write_text("".join(json.dumps(dict(
    {"seen": now, "event": "opened", "scope": "lab", "kind": "bug", "label": "bug", "state": "open", "author": "self"},
    repo=k, slug=sl, number=n, body_sha="s%d" % n)) + "\n" for k, sl, n in (("beta", "acme/beta", 10), ("alpha", "acme/alpha", 11))))
ops.CLASSIFY_MAX = 1   # a dropped row costs no fetch: the one fetch goes to alpha's real bug
ops.classify_state_file().write_text(json.dumps({"offset": 0, "done": {}, "pending": {}, "cand": {}}))
writes, fetches = [], []
ops.gh_write = lambda m, p, d: writes.append((m, p))
ops.gh_json = lambda p: fetches.append(p) or {}
ops.gate_down = lambda: None
ops.classify(now=now)
print("moved", [p for p in fetches if "/pub/" in p], writes, fetches)
PY
check "$(python3 "$T/twin_moved.py" "$OPS" 2>&1 | tail -1)" "moved [] [] ['repos/acme/alpha/issues/11']" \
  "classify never fetches or labels a row whose repo's github moved onto a twin's slug since it was read, nor spends a fetch on it"
rm -f "$(cfg_own lighthouse/ops.json)" "$(cfg_own lighthouse/ops-arm.json)" \
      "$T/logs/classify-state.json" "$T/logs/ops-land.json" "$T/logs/ops-land.jsonl" "$T/logs/ops-verdicts.jsonl"

echo "ops ingest: per-repo reads ordered oldest-reconciled first (never-read first), then key"
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"r1": {"github": "acme/r1"}, "r2": {"github": "acme/r2"}, "r3": {"github": "acme/r3"},
           "r4": {"github": "acme/r4"}, "r5": {"github": "acme/r5"}, "r6": {"github": "acme/r6"}},
 "scopes": {"lab": {"repos": ["r1", "r2", "r3", "r4", "r5", "r6"]}}}
EOF
cat > "$T/order.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys, threading, time
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec)
loader.exec_module(ops)

now = int(time.time())
ops.GH_WORKERS = 1
ops.INTAKE_DEADLINE = 2

# Case 1: 6 repos, first 5 fresh, 6th never read -> 6th is read first before deadline cuts the rest
st_path = ops.intake_state_file()
st_path.write_text(json.dumps({"repos": {
    "r%d" % i: {"since": "2026-12-18T00:00:00Z", "reconciled": now - 60} for i in range(1, 6)
}}), encoding="utf-8")
order1, gate1 = [], threading.Event()
def fake1(slug, since, csince=None, reconcile=False):
    order1.append(slug)
    if len(order1) >= 2:
        gate1.wait(5)
    return [], [], None, [{"id": 1, "number": 1, "state": "closed", "updated_at": "2026-12-19T00:00:00Z"}]
ops.read_repo = fake1
_, _, _, read1 = ops.ingest(now=now)
gate1.set()
st1 = json.loads(st_path.read_text(encoding="utf-8"))["repos"]
print("c1", order1[0], read1, st1["r6"]["reconciled"] == now, "skip" in st1["r1"])

# Case 2: two passes with 6 repos; pass 1 reads r1..r5 and starves r6 at deadline -> pass 2 reads r6 first
st_path.write_text(json.dumps({"repos": {}}), encoding="utf-8")
order2a, gate2a = [], threading.Event()
def fake2a(slug, since, csince=None, reconcile=False):
    order2a.append(slug)
    if slug == "acme/r6":
        gate2a.wait(5)
    return [], [], None, [{"id": 2, "number": 2, "state": "closed", "updated_at": "2026-12-19T00:00:00Z"}]
ops.read_repo = fake2a
_, _, _, read2a = ops.ingest(now=now)
gate2a.set()
order2b, gate2b = [], threading.Event()
def fake2b(slug, since, csince=None, reconcile=False):
    order2b.append(slug)
    if len(order2b) >= 2:
        gate2b.wait(5)
    return [], [], None, [{"id": 2, "number": 2, "state": "closed", "updated_at": "2026-12-19T00:00:00Z"}]
ops.read_repo = fake2b
_, _, _, read2b = ops.ingest(now=now + 600)
gate2b.set()
st2 = json.loads(st_path.read_text(encoding="utf-8"))["repos"]
print("c2", read2a, order2b[0], read2b, st2["r6"]["reconciled"] == now + 600)

# Case 3: all 6 have reconciled, r1..r5 fresh, r6 stale (51.6 d, since None) -> r6 read first
st_path.write_text(json.dumps({"repos": {
    **{"r%d" % i: {"since": "2026-12-18T00:00:00Z", "reconciled": now - 60} for i in range(1, 6)},
    "r6": {"since": None, "reconciled": now - int(51.6 * 86400)},
}}), encoding="utf-8")
order3, gate3 = [], threading.Event()
def fake3(slug, since, csince=None, reconcile=False):
    order3.append(slug)
    if len(order3) >= 2:
        gate3.wait(5)
    return [], [], None, []
ops.read_repo = fake3
_, _, _, read3 = ops.ingest(now=now)
gate3.set()
print("c3", order3[0], read3)

# Case 4: repos with no issue at all, read every pass for three days: each pass a first pass that stamps its own
# reconcile, so --check names them empty, never stale or unread; a refused read after that is unread
ops.INTAKE_DEADLINE = 30
st_path.write_text(json.dumps({"repos": {}}), encoding="utf-8")
ops.read_repo = lambda slug, since, csince=None, reconcile=False: ([], [], None, [])
for day in range(4):
    ops.ingest(now=now + day * 86400)
rep, _ = ops.ops_intake.intake_check(ops.OPS, now=now + 3 * 86400)
print("c4", rep["ok"], rep["stale"], rep["unread"], sorted(r["repo"] for r in rep["repos"] if r["empty"]))
def refuse6(slug, since, csince=None, reconcile=False):
    if slug == "acme/r6":
        raise ops.Refused("gh exited 1: HTTP 410")
    return [], [], None, []
ops.read_repo = refuse6
ops.ingest(now=now + 3 * 86400 + 600)
rep, _ = ops.ops_intake.intake_check(ops.OPS, now=now + 3 * 86400 + 600)
print("c4b", rep["ok"], rep["unread"])
PY
check "$(python3 "$T/order.py" "$OPS")" "c1 acme/r6 1 True True
c2 5 acme/r6 1 True
c3 acme/r6 1
c4 True [] [] ['r1', 'r2', 'r3', 'r4', 'r5', 'r6']
c4b False ['r6']" "6 repos, short deadline, first 5 fresh: never-read and stale 6th are read first on the next pass; empty repos read for days stay ok"

echo "ops intake --check: read-only per-repo reconcile age and unread check"
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "beta": {"github": "acme/beta"},
           "gamma": {"github": "acme/gamma"}, "secret": {"github": "acme/secret"}},
 "scopes": {"lab": {"repos": ["alpha", "beta", "gamma"]},
            "conf": {"repos": ["secret"], "confidential": true, "yard": "elsewhere"}}}
EOF
cat > "$T/mkstate.py" <<'PY'
import json, sys, time
now = int(time.time())
mode = sys.argv[2]
if mode == "ok":
    d = {"repos": {
        "alpha": {"since": "2026-12-19T00:00:00Z", "reconciled": now - 3600},
        "beta": {"since": "2026-12-19T00:00:00Z", "reconciled": now - 43200},
        "gamma": {"since": "2026-12-19T00:00:00Z", "reconciled": now - 1800},
        "pub/alpha": {"since": "2026-12-19T00:00:00Z", "reconciled": now - 7200},
    }}
elif mode == "empty":
    # every pass reads these and finds no issue: `reconciled` moves, no cursor is set, and that is no unread
    d = {"repos": {
        "alpha": {"since": "2026-12-19T00:00:00Z", "reconciled": now - 3600},
        "beta": {"since": None, "reconciled": now - 600},
        "gamma": {"since": "2026-12-19T00:00:00Z", "reconciled": now - 1800},
        "pub/alpha": {"since": None, "reconciled": now - 600},
    }}
elif mode == "bad":
    d = {"repos": {
        "alpha": {"since": "2026-12-19T00:00:00Z", "reconciled": now - 3600},
        "beta": {"since": "2026-12-19T00:00:00Z", "reconciled": now - 3 * 86400 - 3600},
        "gamma": {"since": None, "reconciled": now - int(51.6 * 86400), "skip": "not read within the pass's 300 s"},
        "secret": {"since": None, "reconciled": now - 90 * 86400},
        "pub/secret": {"since": None},
    }}
open(sys.argv[1], "w").write(json.dumps(d))
PY
python3 "$T/mkstate.py" "$ST" ok
# read-only: works outside the desk's job and off the ops host
unset LIGHTHOUSE_DESK; echo other-host > "$(cfg_own lighthouse/ops-host)"
: > "$T/gh.calls"
smp intake --check > "$T/out" 2>&1; rc=$?
check "$rc $(wc -l < "$T/gh.calls" | tr -d ' ')" "0 0" "all repos fresh (twin included): exit 0 outside desk job, no gh calls"
has "$(cat "$T/out")" "ops intake --check: ok (4 repos" "…printing ok count and max reconcile age"
smp intake --check --json > "$T/out" 2>&1; rc=$?
check "$rc $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["ok"], d["stale"], d["unread"], sorted(r["repo"] for r in d["repos"]), all(r["age_s"] is not None for r in d["repos"]))' "$T/out")" \
  "0 True [] [] ['alpha', 'beta', 'gamma', 'pub/alpha'] True" "…--json exposes per-repo reconcile age for every active repo (twin included)"

python3 "$T/mkstate.py" "$ST" empty
smp intake --check --json > "$T/out" 2>&1; rc=$?
check "$rc $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["ok"], d["unread"], sorted(r["repo"] for r in d["repos"] if r["empty"]))' "$T/out")" \
  "0 True [] ['beta', 'pub/alpha']" "a repo or twin read with no issue is empty, never unread: --check stays ok"

python3 "$T/mkstate.py" "$ST" bad
smp intake --check > "$T/out" 2>&1; rc=$?
check "$rc" "1" "stale and unread repos: exit 1"
has "$(cat "$T/out")" "unread       pub/alpha  reconciled never  since: None" "never-read twin named as unread with reconciled never"
has "$(cat "$T/out")" "unread,stale gamma (acme/gamma)  reconciled 51.6 d ago  since: None" "51.6 d since: None repo named as unread and stale with its age"
has "$(cat "$T/out")" "stale        beta (acme/beta)  reconciled 3.0 d ago" "repo past RECONCILE x N named as stale with its age"
check "$(grep -c 'secret' "$T/out") $(grep -c 'alpha (acme/alpha)' "$T/out")" "0 0" "fenced repos (and their twins) and fresh repos are omitted"
smp intake --check --json > "$T/out" 2>&1; rc=$?
check "$rc $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["ok"], d["unread"], d["stale"], [r["repo"] for r in d["repos"]])' "$T/out")" \
  "1 False ['pub/alpha', 'gamma'] ['gamma', 'beta'] ['pub/alpha', 'gamma', 'beta', 'alpha']" \
  "--check --json lists unread and stale, ordered never-read then oldest-reconciled first, without fenced repos"

# torn registry and missing state: exit 3
printf 'not json' > "$T/repos.json"
smp intake --check > "$T/out" 2>&1; rc=$?
check "$rc" "3" "intake --check on torn registry: exit 3"
smp intake --check --json > "$T/out" 2>&1; rc=$?
check "$rc $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["ok"], "torn registry" in (d["why"] or ""))' "$T/out")" "3 False True" "…--json exit 3 with why"
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot", "repos": {"alpha": {"github": "acme/alpha"}}, "scopes": {"lab": {"repos": ["alpha"]}}}
EOF
rm -f "$ST"
smp intake --check > "$T/out" 2>&1; rc=$?
check "$rc" "3" "intake --check with no intake-state.json: exit 3"

# restore ops-host, LIGHTHOUSE_DESK, and clean up twin fixtures before S5 classify
export LIGHTHOUSE_DESK=1; echo "$HOSTNAME_" > "$(cfg_own lighthouse/ops-host)"
rm -rf "$PJ_TW" "$T/linked-remote" "$(cfg_own regatta/projects)" "$ST" "$T/logs/intake.jsonl"

# ---- S5: classify, logged -----------------------------------------------------------------------
# The gate a stub (ops.gate_module replaced in-process): each item's labels read from an `L:<importance>,<urgency>,
# <cost>,<clarity>` marker in its title, each call logged to $T/gate.calls with its site, source and text, a site
# named in $T/gate.fail raising. gh answers the issue fetch and the PR search from gh.json, as above; autofinish a
# stub module in $T/tools (MONEY_RE, repo_config, published). Every name made up.
# The stub's rows name claude, whose command gate_down looks for on PATH: a stand-in that never runs.
printf '#!/bin/sh\nexit 0\n' > "$T/claude-stand"; chmod +x "$T/claude-stand"; export CLAUDE_BIN="$T/claude-stand"
cat > "$T/cls.py" <<'PY'
import importlib.machinery, importlib.util, json, os, re, sys
from pathlib import Path
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
spec = importlib.util.spec_from_loader("ops", loader)
ops = importlib.util.module_from_spec(spec)
loader.exec_module(ops)
T, tools = Path(os.environ["OPS_T"]), Path(sys.argv[2])
ops.common.tool = lambda name: (tools / name) if (tools / name).is_file() else None
class Gate:
    @staticmethod
    def resolve(site):
        off = (T / "gate.off").read_text().split() if (T / "gate.off").exists() else []
        if site in off:
            raise RuntimeError("models.json: no row for %s — a call site needs its row before it runs" % site)
        return {"site": site, "kind": "classify", "provider": "claude"}
    @staticmethod
    def classify(site, items, ask, labels, context=None, source=None, caller=None, **kw):
        with open(T / "gate.calls", "a") as f:
            f.write(json.dumps({"site": site, "source": source, "items": items}) + "\n")
        fail = (T / "gate.fail").read_text().split() if (T / "gate.fail").exists() else []
        if site in fail:
            raise RuntimeError("%s: Claude's reply, twice: the reply is not JSON: 'ECHO %s'" % (site, list(items.values())[0][:40]))
        dim = list(ops.SITES).index(site.split(".", 1)[1])
        return {"items": {i: {"label": re.search(r"L:(\S+)", t).group(1).split(",")[dim], "p": None} for i, t in items.items()},
                "cost_usd": 0.01, "provider": "claude", "model": "stub", "ms": 1}
if not os.environ.get("OPS_REAL_GATE"):
    ops.gate_module = lambda: Gate
if os.environ.get("OPS_CLASSIFY_MAX"):
    ops.CLASSIFY_MAX = int(os.environ["OPS_CLASSIFY_MAX"])
if os.environ.get("OPS_LAND_DEADLINE"):
    ops.ops_land.LAND_DEADLINE = float(os.environ["OPS_LAND_DEADLINE"])
if os.environ.get("OPS_NOW"):
    # S7's cases move the clock: two passes a day apart, a merge, a scheduled run after it
    import time as _time
    _now = float(os.environ["OPS_NOW"])
    _time.time = lambda: _now
sys.exit(ops.main(sys.argv[3:]))
PY
cls() { : > "$T/gh.calls"; : > "$T/gh.argv"; : > "$T/gate.calls"; v0=$(cat "$T/logs/ops-verdicts.jsonl" 2>/dev/null | wc -l | tr -d ' '); python3 "$T/cls.py" "$OPS" "$TL" "$@"; }
# the verdicts the last pass appended, one per line: the fields named (a.b for a nested one), `-` for an absent one
verd() { tail -n +"$((v0 + 1))" "$T/logs/ops-verdicts.jsonl" 2>/dev/null | python3 -c 'import json,sys
for l in sys.stdin:
    r = json.loads(l); out = []
    for k in sys.argv[1:]:
        v = r
        for p in k.split("."):
            v = v.get(p, "-") if isinstance(v, dict) else "-"
        out.append(str(v))
    print(" ".join(out))' "$@"; }
cat > "$TL/autofinish" <<'PY'
import re
MONEY_RE = re.compile(r"[$]\s?\d|\binvoice\b", re.I)
class branches:
    main_branch = staticmethod(lambda repo: "main")
def repo_config(repo, main):
    return "all", [], None, ["modules/x/hooks/"]
def published(repo, main):
    return {"modules/x/bin/tool", "modules/x/README.md"}
PY
# a clone of alpha and beta in the scratch HOME's projects folder (common.PROJECTS), where repo_paths() looks
python3 -c 'import os; [os.makedirs(os.path.join(os.environ["HOME"], "projects", n, ".git"), exist_ok=True) for n in ("alpha", "beta")]' 
cat > "$T/repos.json" <<EOF
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "beta": {"github": "acme/beta"}, "secret": {"github": "acme/secret"}},
 "scopes": {"lab": {"repos": ["alpha", "beta"], "yard": "$HOSTNAME_"}, "conf": {"repos": ["secret"], "confidential": true, "yard": "elsewhere"}}}
EOF
# the intake as a pass would have left it: a row an open issue, and the open set (number: kind, author, label)
intake() { python3 - "$T/logs" "$@" <<'PY'
import json, sys
logs, rows, st = sys.argv[1], [], {"repos": {}}
for spec in sys.argv[2:]:
    repo, n, kind, author, sha = spec.split(":")
    rows.append({"seen": 1700000000 + int(n), "event": "seen", "repo": repo, "slug": "acme/" + repo, "scope": "lab", "number": int(n),
                 "kind": kind, "label": kind if kind != "other" else None, "state": "open", "author": author, "body_sha": sha})
    st["repos"].setdefault(repo, {"since": "2026-10-01T00:00:00Z", "open": {}})["open"][n] = {"number": int(n), "kind": kind}
with open(logs + "/intake.jsonl", "a") as f:
    f.write("".join(json.dumps(r) + "\n" for r in rows))
old = json.load(open(logs + "/intake-state.json")) if __import__("os").path.exists(logs + "/intake-state.json") else {"repos": {}}
for k, v in st["repos"].items():
    old["repos"].setdefault(k, {"since": v["since"], "open": {}})["open"].update(v["open"])
json.dump(old, open(logs + "/intake-state.json", "w"))
PY
}
# an issue as GitHub answers the fetch: title (with the marker), labels, body, its author (the machine account unless
# named); the body led by the filer's head (wharf's todo-md file, S7), `Repo:` its own repo, unless the body is `-…`
hd() { printf 'Repo: %s\\nWhere: w\\nFound: f\\nClass: A\\nSize: %s\\nAuto: yes\\nReversible: yes\\nDone means: d\\nKey: k%s\\n\\n' "$1" "${2:-s}" "$1"; }
iss() { local b="$5"; case "$b" in (-*) b="${b#-}";; (*) b="$(hd "$1")$b";; esac
  printf '"repos/acme/%s/issues/%s": [0, [{"number": %s, "state": "%s", "title": "%s", "labels": [%s], "body": "%s", "user": {"login": "%s"}}]]' "$1" "$2" "$2" "${6:-open}" "$3" "$4" "$b" "${7:-acme-bot}"; }
B='{"name": "bug"}'
ghans "{$(iss alpha 1 'TITLE-ONE L:2,2,xs,clear' "$B" 'a typo in the help'),
 $(iss alpha 2 'L:2,2,s,clear' "$B" 'off by one'),
 $(iss beta 3 'L:3,3,m,clear' "$B" 'the export is slow'),
 $(iss beta 4 'L:2,1,s,unclear' '' 'it does a thing'),
 $(iss beta 5 'L:2,1,xs,unclear' "$B" 'broken'),
 $(iss alpha 6 'L:1,1,xs,clear' '{"name": "contact"}' 'Hi, write to jane@example.com'),
 $(iss beta 7 'L:5,5,s,clear' "$B" 'all data lost'),
 $(iss alpha 8 'L:1,1,xs,clear' '' 'add a flag'),
 $(iss beta 9 'L:2,2,xs,clear' "$B" 'a typo'),
 $(iss alpha 10 'L:2,2,xs,clear' "$B" 'rotate the api key in the config'),
 $(iss alpha 12 'L:2,2,xs,clear' "$B" 'modules/x/bin/tool prints the wrong line'),
 $(iss secret 11 'L:2,2,xs,clear' "$B" 'a secret repo'),
 \"search/issues\": [0, [{\"total_count\": 0}]]}"
mkdir -p "$TL"; rm -f "$T/logs/intake.jsonl" "$T/logs/intake-state.json"
intake alpha:1:bug:member:s1 alpha:2:bug:member:s2 beta:3:bug:member:s3 beta:4:other:member:s4 beta:5:bug:stranger:s5 \
  alpha:6:contact:stranger:s6 beta:7:bug:member:s7 alpha:8:other:member:s8 beta:9:bug:member:s9 alpha:10:bug:member:s10 \
  alpha:12:bug:member:s12 secret:11:bug:member:s11
# a fresh sample: a login eligible, the week's list spend
printf '{"as_of": %s, "host": "%s", "weeks": {"acct-a": {"weekly": 30, "eligible": true}}, "cost": {"week_list": 100.0}}\n' "$(date +%s)" "$HOSTNAME_" > "$T/logs/ops.jsonl"
OJ="$(cfg_own lighthouse/ops.json)"; rm -f "$OJ"

echo "ops classify: off, refused, torn"
unset LIGHTHOUSE_DESK; cls classify > "$T/out" 2>&1; check "$?" "2" "outside the desk's job: refused"
export LIGHTHOUSE_DESK=1
cls classify > "$T/out" 2>&1; check "$? $(test -e "$T/logs/ops-verdicts.jsonl" && echo there || echo absent) $(wc -l < "$T/gate.calls" | tr -d ' ')" "0 absent 0" "no lighthouse/ops.json: the desk is off — no verdict, no gate call"
has "$(cat "$T/out")" "off: no" "…saying so"
printf 'not json' > "$OJ"; cls classify > "$T/out" 2>&1; check "$?" "3" "a torn ops.json: exit 3, nothing classified"
printf '%s\n' '{"dry": true, "max_auto_run_day": 9}' > "$OJ"; cls classify > "$T/out" 2>&1
check "$? $(test -e "$T/logs/ops-verdicts.jsonl" && echo there || echo absent)" "3 absent" "an unknown key (a typo): refused whole, never a silent default"
has "$(cat "$T/out")" "unknown key max_auto_run_day" "…naming it"
printf '%s\n' '{"repos": ["alpha"]}' > "$OJ"
printf 'not json' > "$T/repos.keep2"; cp "$T/repos.json" "$T/repos.good"; cp "$T/repos.keep2" "$T/repos.json"
cls classify > "$T/out" 2>&1; check "$? $(wc -l < "$T/gate.calls" | tr -d ' ')" "2 0" "a torn registry: the desk is closed, exit 2, nothing sent to the gate"
cp "$T/repos.good" "$T/repos.json"

echo "ops classify: a pass — a verdict per issue, a case per rung"
cls classify > "$T/out" 2>&1; check "$?" "0" "the pass: exit 0"
has "$(cat "$T/out")" "; 1 fenced (in secret)" "…its line names the fenced repo it left out"
check "$(verd key rung would | sort -t'#' -k1,1 -k2,2n)" "alpha#1 1 lay
alpha#2 1 lay
alpha#6 4 alarm
alpha#8 0 none
alpha#10 1 skipper
alpha#12 1 lay
beta#3 2 skipper
beta#4 3 ask
beta#5 3 none
beta#7 4 alarm
beta#9 1 skipper" "rung 1 would lay (dry: three candidates, no label), one with a held class and one off the repos list to a skipper; rung 2 a skipper; rung 3 asks a member, never a stranger; rung 4 by kind and by importance 5; rung 0 none"
check "$(verd key labels.importance labels.urgency labels.cost labels.clarity rung_why | grep '^alpha#1 ')" "alpha#1 2 2 xs clear a clear xs bug at importance 2, filed by the machine account, its head Auto yes, Size s, Reversible yes" "the four labels and the rung's why"
check "$(verd key caps.max_auto_runs_repo_day pass target takeable | grep '^alpha#2')" "alpha#2 ok 1 alpha -" "a lay unlabelled (dry) counts against no cap: the caps count labels written (S7); a first lay is pass 1, its target its repo"
check "$(verd key caps.repos | grep '^beta#9')" "beta#9 beta is not in repos" "the repos cap"
check "$(verd key held caps.held | grep '^alpha#10')" "alpha#10 ['credentials'] held: credentials" "the held-class scan: a credential named in the text"
check "$(verd key caps | grep '^alpha#1 ' | python3 -c 'import sys,ast; d=ast.literal_eval(sys.stdin.read().split(" ",1)[1]); print(sorted(d), set(d.values()))')" \
  "['cost_auto', 'held', 'importance_auto_max', 'labels', 'max_auto_runs_day', 'max_auto_runs_repo_day', 'max_open_auto_prs', 'place', 'repos', 'week_share'] {'ok'}" "every cap judged before a lay, each ok"
check "$(verd key caps | grep '^beta#3 ')" "beta#3 {'week_share': 'ok'}" "rung 2: the week alone"
check "$(verd key published | grep -E '^alpha#(1|12) ')" "alpha#1 unknown
alpha#12 yes" "published: a path the issue names on the allowlist is yes; none named is unknown"
check "$(verd key gate_cost_usd dry laid | grep '^alpha#1 ')" "alpha#1 0.008 True False" "…the gate's share, dry, nothing laid"
check "$(grep -c 'secret' "$T/gh.calls") $(grep -c 'acme/secret\|"secret"' "$T/gate.calls") $(verd key | grep -c secret)" "0 0 0" "a confidential repo whose yard is elsewhere: never fetched, never sent to the gate, no verdict"
check "$(grep -c 'jane@example.com' "$T/gate.calls") $(grep -c 'issues/6' "$T/gh.calls")" "0 0" "a contact never goes to a model, nor is its issue fetched"
check "$(grep -c 'TITLE-ONE\|a typo in the help\|jane@example.com\|modules/x/bin/tool' "$T/logs/ops-verdicts.jsonl" "$T/logs/classify-state.json" | awk -F: '{s+=$2} END {print s}')" "0" "no title, body, path or address in a verdict or the state"
check "$(grep -c 'TITLE-ONE' "$T/gate.calls") $(python3 -c 'import json,sys; print(sorted({json.loads(l)["site"] for l in open(sys.argv[1])}))' "$T/gate.calls")" \
  "4 ['lighthouse.clarity', 'lighthouse.cost', 'lighthouse.importance', 'lighthouse.urgency']" "…the words went to the four gate rows, one call each"
check "$(grep -Evc '^(repos/acme/[a-z]+/issues/[0-9]+|search/issues\?q=.*)$' "$T/gh.calls") $(grep -Ec -- '-X|--method|-f |--field|POST|PATCH' "$T/gh.argv") $(grep -c . "$T/gh.calls")" "0 0 11" "dry: gh only read an issue and searched — nothing commented, labelled or written"
has "$(cat "$T/out")" "11 verdicts" "the job's one line"

echo "ops classify: the next passes"
cls classify > "$T/out" 2>&1; check "$(verd key | wc -l | tr -d ' ') $(wc -l < "$T/gate.calls" | tr -d ' ')" "0 0" "nothing new: no verdict, no gate call"
python3 -c 'import json,sys; r={"seen": 1800000000, "event": "edited", "repo": "alpha", "number": 8, "kind": "bug", "label": "bug", "state": "open", "author": "member", "body_sha": "s8b"}; open(sys.argv[1], "a").write(json.dumps(r) + "\n")' "$T/logs/intake.jsonl"
cls classify > "$T/out" 2>&1; check "$(verd key event | tr '\n' ' ')" "alpha#8 edited " "an edited issue (its body or label changed): classified again"
echo lighthouse.cost > "$T/gate.fail"
intake alpha:13:bug:member:s13 alpha:14:contact:stranger:s14
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["repos/acme/alpha/issues/13"]=[0, [{"number": 13, "state": "open", "title": "L:2,2,xs,clear", "labels": [{"name": "bug"}], "user": {"login": "acme-bot"}, "body": "Repo: alpha\nSize: xs\nAuto: yes\nReversible: yes\n\nx"}]]; json.dump(a, open(sys.argv[1], "w"))' "$T/gh.json"
cls classify > "$T/out" 2>&1
check "$? $(verd key would tries error | sort)" "0 alpha#13 none 1 gate: cost: lighthouse.cost: Claude's reply, twice
alpha#14 alarm - -" "a gate row that fails: its reason on the item's row (never the reply's echo of the issue), would none, and the rest of the pass goes on"
check "$(grep -c ECHO "$T/logs/ops-verdicts.jsonl")" "0" "…the reply's tail kept out of the log"
rm -f "$T/gate.fail"; cls classify > "$T/out" 2>&1
check "$(verd key rung tries | tr '\n' ' ')" "alpha#13 1 - " "…tried again next pass, and classified"
python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); print(s["pending"])' "$T/logs/classify-state.json" > "$T/pend"
check "$(cat "$T/pend")" "{}" "…nothing left queued"
intake secret:21:bug:member:s21; echo secret > "$(cfg_own regatta/guarded)"
printf '{"seen": 1800000000, "scope": "old1", "skipped": "fenced"}\n{"seen": 1800000000, "scope": "old2", "skipped": "fenced", "repos": ["secret"], "unnamed": 1}\n' >> "$T/logs/intake.jsonl"
cls classify > "$T/out" 2>&1
has "$(cat "$T/out")" "; 1 fenced (in secret)" "a fenced repo the guard list holds is named in the pass's line, and legacy skips are tolerated"
check "$(grep -c 'secret' "$T/gh.calls")" "0" "…still never fetched"
rm -f "$(cfg_own regatta/guarded)"

echo "ops classify: a pass's limit, the week, a closed issue"
intake alpha:15:bug:member:s15 alpha:16:bug:member:s16 alpha:17:bug:member:s17
for n in 15 16 17; do python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["repos/acme/alpha/issues/"+sys.argv[2]]=[0, [{"number": int(sys.argv[2]), "state": "open", "title": "L:3,3,m,clear", "labels": [{"name": "bug"}], "body": "x"}]]; json.dump(a, open(sys.argv[1], "w"))' "$T/gh.json" "$n"; done
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["repos/acme/alpha/issues/17"][1][0]["state"]="closed"; json.dump(a, open(sys.argv[1], "w"))' "$T/gh.json"
printf '{"as_of": %s, "host": "%s", "weeks": {"acct-a": {"weekly": 99, "eligible": false}}, "cost": {"week_list": 100.0}}\n' "$(date +%s)" "$HOSTNAME_" >> "$T/logs/ops.jsonl"
OPS_CLASSIFY_MAX=1 cls classify > "$T/out" 2>&1
check "$(verd key would caps.week_share | tr '\n' ' ')" "alpha#15 none the week is over: no login is eligible " "the week over: rung 2 cards (none) instead of a skipper; one issue a pass at a limit of 1"
has "$(cat "$T/out")" "2 queued for the next pass" "…the rest queued, never lost past the intake's offset"
OPS_CLASSIFY_MAX=5 cls classify > "$T/out" 2>&1
check "$(verd key | tr '\n' ' ')" "alpha#16 " "the next pass takes the queue; a closed issue (#17) gets no verdict"
has "$(cat "$T/out")" "1 closed since" "…counted as closed"
printf '{"as_of": %s, "host": "%s", "weeks": {"acct-a": {"eligible": true}}, "cost": {"week_list": 0.05}}\n' "$(date +%s)" "$HOSTNAME_" >> "$T/logs/ops.jsonl"
python3 -c 'import json,sys; r={"seen": 1800000001, "event": "edited", "repo": "alpha", "number": 16, "kind": "bug", "label": "bug", "state": "open", "author": "member", "body_sha": "s16b"}; open(sys.argv[1], "a").write(json.dumps(r) + "\n")' "$T/logs/intake.jsonl"
cls classify > "$T/out" 2>&1
has "$(verd caps.week_share)" "the desk spent" "the desk's own gate spend over week_share of the week's list spend: refused"

echo "ops classify: the core's real gate and its shipped rows, claude a stub"
cat > "$T/claude" <<'PY'
#!/usr/bin/env python3
import json, re, sys
prompt = sys.stdin.read()
ids = re.findall(r"^(i\d+): ", prompt, re.M)
pick = {"How much": "2", "How soon": "1", "How big": "xs", "Could a": "clear"}
lab = next(v for k, v in pick.items() if k in prompt)
print(json.dumps({"structured_output": {i: lab for i in ids}, "total_cost_usd": 0.002}))
PY
chmod +x "$T/claude"
intake alpha:18:bug:member:s18
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["repos/acme/alpha/issues/18"]=[0, [{"number": 18, "state": "open", "title": "the help has a typo", "labels": [{"name": "bug"}], "user": {"login": "acme-bot"}, "body": "Repo: alpha\nSize: xs\nAuto: yes\nReversible: yes\n\nx"}]]; json.dump(a, open(sys.argv[1], "w"))' "$T/gh.json"
printf '{"as_of": %s, "host": "%s", "weeks": {"acct-a": {"eligible": true}}, "cost": {"week_list": 1000.0}}\n' "$(date +%s)" "$HOSTNAME_" >> "$T/logs/ops.jsonl"
OPS_REAL_GATE=1 GATE_TABLE="$C/../regatta/settings/models.json" GATE_LOG="$T/gate.jsonl" CLAUDE_BIN="$T/claude" cls classify > "$T/out" 2>&1
check "$(verd key labels.importance labels.cost labels.clarity rung gate.model)" "alpha#18 2 xs clear 1 sonnet" "the four lighthouse.* rows resolve and classify through the gate (Sonnet, as shipped)"
check "$(python3 -c 'import json,sys; print(sorted({json.loads(l)["site"] for l in open(sys.argv[1])}), {json.loads(l)["source"] for l in open(sys.argv[1])})' "$T/gate.jsonl")" \
  "['lighthouse.clarity', 'lighthouse.cost', 'lighthouse.importance', 'lighthouse.urgency'] {'alpha'}" "…the gate's log names each site and the repo as the source"

echo "ops digest: the logged week, counted"
cls digest --json > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["by_rung"], d["by_would"]["lay"], d["rung1_published"], d["errors"], d["refused"]["repos"], d["refused"].get("max_auto_runs_repo_day"), d["gate_usd"] > 0)' "$T/out")" \
  "{'0': 1, '1': 8, '2': 4, '3': 2, '4': 3} 5 {'no': 0, 'unknown': 7, 'yes': 1} 1 1 None True" "by rung, the lays (dry: none labelled, so no count cap refused one), rung-1 candidates on published paths (D4's fact), errors, a cap's refusals, the gate's spend"
cls digest > "$T/out" 2>&1
has "$(cat "$T/out")" "rung 1 on published paths (D4's fact): 1 yes, 0 no, 7 unknown" "…readable"
has "$(cat "$T/out")" "effective)" "…the spend with its effective figure"
cls digest --days 0 --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["verdicts"])' > "$T/out"; check "$(cat "$T/out")" "0" "--days 0: an empty window"

echo "ops classify: a gate that cannot classify, a transferred issue, a reopened one (S5's landing review)"
echo lighthouse.urgency > "$T/gate.off"
intake alpha:19:bug:member:s19
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["repos/acme/alpha/issues/19"]=[0, [{"number": 19, "state": "open", "title": "L:2,2,xs,clear", "labels": [{"name": "bug"}], "user": {"login": "acme-bot"}, "body": "Repo: alpha\nSize: xs\nAuto: yes\nReversible: yes\n\nx"}]]; json.dump(a, open(sys.argv[1], "w"))' "$T/gh.json"
cls classify > "$T/out" 2>&1
check "$? $(verd key | wc -l | tr -d ' ') $(grep -c . "$T/gh.calls") $(grep -c . "$T/gate.calls")" "3 0 0 0" "a row the gate cannot resolve: exit 3, no verdict, nothing fetched or sent"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["pending"]["alpha#19"]["tries"])' "$T/logs/classify-state.json")" "0" "…the issue kept queued, no try spent"
has "$(cat "$T/out")" "the gate cannot classify, 1 held, no try spent: models.json: no row for lighthouse.urgency" "…saying why"
rm -f "$T/gate.off"; cls classify > "$T/out" 2>&1; check "$? $(verd key | tr '\n' ' ')" "0 alpha#19 " "…classified once the row is there"
intake alpha:20:bug:member:s20
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["repos/acme/alpha/issues/20"]=[0, [{"number": 20, "state": "open", "title": "L:2,2,xs,clear", "labels": [], "body": "x", "repository_url": "https://api.github.com/repos/acme/secret"}]]; json.dump(a, open(sys.argv[1], "w"))' "$T/gh.json"
cls classify > "$T/out" 2>&1
check "$(verd key | wc -l | tr -d ' ') $(grep -c . "$T/gate.calls")" "0 0" "an issue GitHub answers from another repo (transferred, gh following the redirect): no verdict, nothing sent"
intake alpha:17:bug:member:s17
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["repos/acme/alpha/issues/17"][1][0]["state"]="open"; json.dump(a, open(sys.argv[1], "w"))' "$T/gh.json"
cls classify > "$T/out" 2>&1
check "$(verd key | tr '\n' ' ')" "alpha#17 " "an issue found closed at its fetch, open again unchanged: classified (a close never marks it done)"

echo "ops classify: the rows resolve, claude is not on the job's PATH (the desk's first pass, 2026-10-29)"
# the core's real gate and its shipped rows, CLAUDE_BIN unset: the gate runs `claude` from PATH, as the desk's job does
PY3=$(command -v python3); mkdir -p "$T/nobin" "$T/stubbin"; cp "$T/claude" "$T/stubbin/claude"
onpath() { : > "$T/gh.calls"; : > "$T/gate.calls"; v0=$(cat "$T/logs/ops-verdicts.jsonl" 2>/dev/null | wc -l | tr -d ' ')
  p=$1; shift; env -u CLAUDE_BIN PATH="$p" "$@" OPS_REAL_GATE=1 GATE_TABLE="$C/../regatta/settings/models.json" GATE_LOG="$T/gate.jsonl" \
    "$PY3" "$T/cls.py" "$OPS" "$TL" classify > "$T/out" 2>&1; }
intake alpha:21:bug:member:s21
python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); a["repos/acme/alpha/issues/21"]=[0, [{"number": 21, "state": "open", "title": "the help has a typo", "labels": [{"name": "bug"}], "user": {"login": "acme-bot"}, "body": "Repo: alpha\nSize: xs\nAuto: yes\nReversible: yes\n\nx"}]]; json.dump(a, open(sys.argv[1], "w"))' "$T/gh.json"
# /usr/sbin kept: common.host_name() runs scutil from it, and the host must still read as the ops host
onpath "$T/nobin:/usr/sbin"
check "$? $(verd key | wc -l | tr -d ' ') $(grep -c . "$T/gh.calls")" "3 0 0" "no claude on PATH: exit 3, no verdict, nothing fetched"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["pending"]["alpha#21"]["tries"])' "$T/logs/classify-state.json")" "0" "…the issue kept queued, no try spent"
has "$(cat "$T/out")" "1 held, no try spent: lighthouse.importance runs claude, not found on PATH $T/nobin:/usr/sbin" "…naming the command and the PATH it was looked up in"
onpath "$T/nobin:/usr/sbin" CLAUDE_BIN=
has "$(cat "$T/out")" "1 held, no try spent: lighthouse.importance runs \"\", not found on PATH" "an empty CLAUDE_BIN: held, as the gate would run \"\""
onpath "$T/stubbin:$PATH" GATE_LIGHTHOUSE_IMPORTANCE_PROVIDER=codex
check "$? $(verd key | wc -l | tr -d ' ')" "3 0" "a codex row, claude on PATH: held, the gate has no classify adapter for it"
has "$(cat "$T/out")" "lighthouse.importance: a codex classify row, no classify adapter in the gate" "…naming the row"
onpath "$T/stubbin:$PATH"
check "$? $(verd key labels.cost rung)" "0 alpha#21 xs 1" "a stub claude on PATH: classified"

# ---- the issue loop's S7: the desk judges and closes ---------------------------------------------
# The logbook (helm/logbook-repo) holds bugs wharf's `todo-md file` filed, each led by its head; the gh stub above
# answers reads from gh.json, and now takes writes too (`-X METHOD … --input -`), logged to gh.writes and answered
# `{}`, a path holding one of gh.wfail's words failing, and a path ending in one of gh.wlost's landing on the issue's
# answer in gh.json (a label added, a state set) and then failing, as a reply lost; an issue's comments read none
# unless gh.json holds them; the open ops:auto PR search counts the PRs gh.writes labelled. The clock is OPS_NOW
# (cls.py). Every name made up.
cat > "$T/gh" <<'PY'
#!/usr/bin/env python3
import json, os, re, sys
T = os.environ["OPS_T"]
argv = sys.argv[1:]
path = next((a for a in argv if a.startswith(("repos/", "search/"))), "")
method = argv[argv.index("-X") + 1] if "-X" in argv else "GET"
with open(os.path.join(T, "gh.calls"), "a") as f:
    f.write(path + "\n")
with open(os.path.join(T, "gh.argv"), "a") as f:
    f.write(" ".join(argv) + "\n")
if method != "GET":
    body = sys.stdin.read() if "--input" in argv else ""
    with open(os.path.join(T, "gh.writes"), "a") as f:
        f.write(json.dumps({"method": method, "path": path, "body": json.loads(body) if body.strip() else None}) + "\n")
    wf, wl = os.path.join(T, "gh.wfail"), os.path.join(T, "gh.wlost")
    if os.path.exists(wf) and any(x in path for x in open(wf).read().split()):
        sys.stderr.write("gh: HTTP 502: Bad Gateway\n"); sys.exit(1)
    if os.path.exists(wl) and any(path.endswith(x) for x in open(wl).read().split()):
        jp = os.path.join(T, "gh.json"); a = json.load(open(jp)); b = json.loads(body) if body.strip() else {}
        m = re.match(r"(repos/[^/]+/[^/]+/issues/\d+)(/labels)?$", path)
        if m and m.group(1) in a:
            o = a[m.group(1)][1][0]
            if m.group(2):
                o["labels"] = (o.get("labels") or []) + [{"name": n} for n in b.get("labels") or []]
            elif "state" in b:
                o["state"] = b["state"]
            json.dump(a, open(jp, "w"))
        sys.stderr.write("gh: took over 60 s\n"); sys.exit(1)
    print("{}"); sys.exit(0)
if re.search(r"/issues/\d+/comments", path) and not any("/comments" in k and k in path for k in json.load(open(os.path.join(T, "gh.json")))):
    sys.exit(0)   # an issue's comments: none yet
if path.startswith("search/issues") and "ops%3Aauto" in path:
    hid = os.path.join(T, "gh.unsearch")   # owners GitHub's search refuses this account, as it answers: 422
    if os.path.exists(hid) and any(("user%3A" + o) in path for o in open(hid).read().split()):
        print(json.dumps({"message": "Validation Failed", "errors": [{"message": "The listed users and repositories cannot be searched either because the resources do not exist or you do not have permission to view them.", "resource": "Search", "field": "q", "code": "invalid"}], "status": "422"}))
        sys.stderr.write("gh: Validation Failed (HTTP 422)\n"); sys.exit(1)   # gh's one line; the answer on stdout
    seen = set()
    for l in open(os.path.join(T, "gh.writes")) if os.path.exists(os.path.join(T, "gh.writes")) else []:
        w = json.loads(l)
        if w["method"] == "POST" and w["path"].endswith("/labels") and "ops:auto" in ((w.get("body") or {}).get("labels") or []):
            seen.add(w["path"])
    print(json.dumps({"total_count": len(seen)})); sys.exit(0)
one = re.match(r"repos/([^/]+/[^/]+)/issues/\d+$", path)
for k, (rc, out) in sorted(json.load(open(os.path.join(T, "gh.json"))).items(), key=lambda kv: -len(kv[0])):
    if k in path:
        if rc:
            sys.stderr.write(out + "\n"); sys.exit(rc)
        for o in out:
            if one and isinstance(o, dict):
                o.setdefault("repository_url", "https://api.github.com/repos/" + one.group(1))
            print(json.dumps(o))
        sys.exit(0)
sys.stderr.write("gh: HTTP 404: Not Found\n"); sys.exit(1)
PY
chmod +x "$T/gh"; export LIGHTHOUSE_OPS_GH="$T/gh"; : > "$T/gh.writes"
# fx KEY JSON…: gh.json's answer for KEY — an object is one answer, a list the objects a list read prints, null none
fx() { python3 - "$T/gh.json" "$@" <<'PY'
import json, sys
p = sys.argv[1]
a = json.load(open(p))
for i in range(2, len(sys.argv), 2):
    k, v = sys.argv[i], json.loads(sys.argv[i + 1])
    if v is None:
        a.pop(k, None)
    else:
        a[k] = [0, v if isinstance(v, list) else [v]]
json.dump(a, open(p, "w"))
PY
}
# lbi N TITLE AUTHOR LABELS REPO AUTO REVERSIBLE EVIDENCE [SIZE]: a logbook issue as its fetch answers, led by the filer's head
lbi() { python3 -c 'import json,sys; n,t,u,l,repo,auto,rev,ev=sys.argv[1:9]; size = sys.argv[9] if len(sys.argv) > 9 else "s"
head = "Repo: %s\nWhere: w\nFound: f\nClass: A\nSize: %s\nAuto: %s\nReversible: %s\nDone means: d\nKey: k%s" % (repo, size, auto, rev, n)
print(json.dumps({"number": int(n), "state": "open", "title": t, "user": {"login": u}, "labels": [{"name": x} for x in l.split(",") if x], "body": head + "\n\n" + ev}))' "$@"; }
# the S7 pass: the clock first, then the verb; the writes and land events since, as wr and lev print them
cls7() { w0=$(wc -l < "$T/gh.writes" | tr -d ' '); l0=$(cat "$T/logs/ops-land.jsonl" 2>/dev/null | wc -l | tr -d ' '); local at="$1"; shift; OPS_NOW="$at" cls "$@"; }
wr() { tail -n +"$((w0 + 1))" "$T/gh.writes" | python3 -c 'import json,sys
for l in sys.stdin:
    w = json.loads(l); b = w.get("body") or {}
    print(w["method"], w["path"], ",".join(b.get("labels") or []) or b.get("state") or ("comment" if "body" in b else "-"))'; }
lev() { tail -n +"$((l0 + 1))" "$T/logs/ops-land.jsonl" 2>/dev/null | python3 -c 'import json,sys
for l in sys.stdin:
    r = json.loads(l); print(" ".join(str(r.get(k, "-")) for k in sys.argv[1:]))' "$@"; }
sample7() { printf '{"as_of": %s, "host": "%s", "weeks": {"acct-a": {"weekly": 30, "eligible": true}}, "cost": {"week_list": %s}}\n' "$1" "$HOSTNAME_" "${2:-1000.0}" >> "$T/logs/ops.jsonl"; }
rm -f "$T/logs/intake.jsonl" "$T/logs/intake-state.json" "$T/logs/classify-state.json" "$T/logs/ops-verdicts.jsonl" "$T/logs/ops.jsonl" \
  "$T/logs/ops-land.json" "$T/logs/ops-land.jsonl" "$(cfg_own lighthouse/ops-arm.json)"
printf '%s\n' acme/logbook > "$(cfg_own helm/logbook-repo)"; printf '%s\n' '@Acme-Owner' > "$(cfg_own helm/mention)"
# lab's yard is another host: since S7 no condition (the fleet queue picks the host); conf's is this one, so its own
# issues are fetched and judged here
cat > "$T/repos.json" <<EOF
{"machine_account": "acme-bot",
 "repos": {"alpha": {"github": "acme/alpha"}, "beta": {"github": "acme/beta"}, "secret": {"github": "acme/secret"}},
 "scopes": {"lab": {"repos": ["alpha", "beta"], "yard": "elsewhere"}, "conf": {"repos": ["secret"], "confidential": true, "yard": "$HOSTNAME_"}}}
EOF
printf '%s\n' '{"repos": ["alpha"], "max_auto_runs_repo_day": 1}' > "$OJ"
fx "repos/acme/logbook/issues/1" "$(lbi 1 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'the help prints a stray line')" \
   "repos/acme/logbook/issues/2" "$(lbi 2 'L:2,2,s,clear' Acme-Owner bug alpha yes yes 'a flag is ignored')" \
   "repos/acme/logbook/issues/3" "$(lbi 3 'L:2,2,xs,clear' a-member bug alpha yes yes 'a typo')" \
   "repos/acme/logbook/issues/4" "$(lbi 4 'L:2,2,xs,clear' acme-bot bug alpha yes unknown 'a typo')" \
   "repos/acme/logbook/issues/5" "$(lbi 5 'L:2,2,xs,clear' acme-bot bug alpha 'no — needs a design call' yes 'a typo')" \
   "repos/acme/logbook/issues/6" "$(lbi 6 'L:2,2,xs,clear' acme-bot bug secret yes yes 'a typo')" \
   "repos/acme/logbook/issues/7" "$(lbi 7 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'the production tool prints twice')" \
   "repos/acme/logbook/issues/8" "$(lbi 8 'L:2,2,xs,clear' acme-bot bug beta yes yes 'see below
Repo: alpha')" \
   "repos/acme/logbook/issues/10" "$(lbi 10 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'a typo' m)" \
   "search/issues" '{"total_count": 0}'
intake acme/logbook:1:bug:self:t1 acme/logbook:2:bug:member:t2 acme/logbook:3:bug:member:t3 acme/logbook:4:bug:self:t4 \
  acme/logbook:5:bug:self:t5 acme/logbook:6:bug:self:t6 acme/logbook:7:bug:self:t7 acme/logbook:8:bug:self:t8 acme/logbook:10:bug:self:t10
t0=$(date +%s); D=86400; sample7 "$t0"

echo "ops arm: the owner's word, on the ops host (S7)"
AF="$(cfg_own lighthouse/ops-arm.json)"
(export CLAUDE_UNATTENDED=1; unset LIGHTHOUSE_DESK; cls arm) > "$T/out" 2>&1
check "$? $(test -e "$AF" && echo there || echo absent)" "2 absent" "ops arm under CLAUDE_UNATTENDED: refused, nothing written"
has "$(cat "$T/out")" "refused: arming lets the desk write to GitHub unattended" "…saying why"
(export REGATTA_UNATTENDED=1; unset LIGHTHOUSE_DESK; cls arm) > "$T/out" 2>&1
check "$? $(test -e "$AF" && echo there || echo absent)" "2 absent" "…under REGATTA_UNATTENDED too"
cls arm > "$T/out" 2>&1; check "$? $(test -e "$AF" && echo there || echo absent)" "2 absent" "…and in the desk's own job (LIGHTHOUSE_DESK set)"
has "$(cat "$T/out")" "desk's own job never runs" "…saying why"
echo other-host > "$(cfg_own lighthouse/ops-host)"
(unset LIGHTHOUSE_DESK; cls arm) > "$T/out" 2>&1; check "$? $(test -e "$AF" && echo there || echo absent)" "2 absent" "…and off the ops host"
echo "$HOSTNAME_" > "$(cfg_own lighthouse/ops-host)"
(unset LIGHTHOUSE_DESK; cls land) > "$T/out" 2>&1; check "$?" "2" "ops land outside the desk's job: refused"
(unset LIGHTHOUSE_DESK; cls arm --check) > /dev/null 2>&1; check "$?" "3" "ops arm --check: 3 while not armed"

echo "ops classify (S7): the head, the target, the narrowed rung 1"
cls7 "$t0" classify > "$T/out" 2>&1; check "$?" "0" "the pass: exit 0"
check "$(verd key rung would pass target | sort -t'#' -k2,2n)" "acme/logbook#1 1 lay 1 alpha
acme/logbook#2 1 lay 1 alpha
acme/logbook#3 2 skipper - alpha
acme/logbook#4 2 skipper - alpha
acme/logbook#5 2 skipper - alpha
acme/logbook#6 1 skipper - None
acme/logbook#7 1 skipper - alpha
acme/logbook#8 1 skipper - beta
acme/logbook#10 2 skipper - alpha" "a logbook bug placed by its head's Repo line, its scope's yard elsewhere; rung 1 the machine account's or the owner's alone; Reversible unknown and Auto no keep it rung 2; a confidential target and a held class are no lay"
check "$(verd key rung_why | grep -E '^acme/logbook#(3|4|5|10) ' | cut -d' ' -f2-)" "a clear xs bug at importance 2, not rung 1: Size is not xs or s
a clear xs bug at importance 2, not rung 1: filed by neither the machine account nor the owner
a clear xs bug at importance 2, not rung 1: Reversible is not yes
a clear xs bug at importance 2, not rung 1: Auto is not yes" "…each rung 2 saying which part of rung 1 it misses: the head's Size (#10, written in key order), the filer, Reversible, Auto"
check "$(verd key caps.place | grep '#6 ')" "acme/logbook#6 in a confidential scope" "a target in a confidential scope: no place, the scope unnamed"
check "$(grep -c 'secret\|conf"' "$T/logs/ops-verdicts.jsonl")" "0" "…and neither its repo nor its scope in a verdict"
check "$(verd key caps.held | grep '#7 ')" "acme/logbook#7 held: a live system" "a live system named in the text: held, never takeable (a gated path is none since 2026-12-05)"
check "$(verd key caps.repos | grep '#8 ')" "acme/logbook#8 beta is not in repos" "the target is the head's Repo line, never a Repo line in the evidence below it"
check "$(wc -l < "$T/gh.writes" | tr -d ' ')" "0" "a first pass writes nothing, armed or not"
fx "repos/acme/secret/issues/4" "$(lbi 4 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'a typo')"
intake secret:4:bug:self:t4s
cls7 "$((t0 + 60))" classify > "$T/out" 2>&1
check "$(verd key)$(grep -c 'acme/secret' "$T/gh.calls") $(grep -c secret "$T/gate.calls")" "0 0" "on its scope's yard too, a confidential repo's own issue: never fetched, never sent to the gate, no verdict"

echo "ops classify (S7): a second pass a day on, takeable; labelled only when armed, once"
cls7 "$((t0 + 3600))" classify > "$T/out" 2>&1; check "$(verd key | wc -l | tr -d ' ')" "0" "an hour on: no candidate is due, nothing judged"
sample7 "$((t0 + D + 60))"
cls7 "$((t0 + D + 60))" classify > "$T/out" 2>&1
check "$(verd key pass takeable laid | tr '\n' ' ')" "acme/logbook#1 2 True False acme/logbook#2 2 True False " "a day on, the two candidates judged again: takeable, unlabelled (not armed)"
check "$(wr | wc -l | tr -d ' ')" "0" "…nothing written while the desk is not armed"
has "$(cat "$T/out")" "2 takeable, 0 labelled (not armed)" "…the job's line says so"
(unset LIGHTHOUSE_DESK; cls arm) > "$T/out" 2>&1; check "$? $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["armed"])' "$AF")" "0 True" "ops arm, attended, on the ops host: armed"
(unset LIGHTHOUSE_DESK; cls arm --check) > /dev/null 2>&1; check "$?" "0" "…--check 0"
cls7 "$((t0 + D + 1800))" classify > "$T/out" 2>&1; check "$(verd key | wc -l | tr -d ' ')" "0" "armed half an hour on: an unlabelled confirmation started the next pair, so nothing is due yet"
sample7 "$((t0 + 2 * D + 120))"
cls7 "$((t0 + 2 * D + 120))" classify > "$T/out" 2>&1
check "$(verd key pass takeable laid caps.max_auto_runs_repo_day | tr '\n' ' ')" "acme/logbook#1 2 True True ok acme/logbook#2 2 - False 1 laid in alpha in the last day, the cap 1 " \
  "armed, a day on again: the first labelled ops:takeable, the second held by the target's day cap, which counts the label just written"
check "$(wr)" "POST repos/acme/logbook/issues/1/labels ops:takeable" "…one label written, on the logbook issue"
fx "repos/acme/logbook/issues/1" "$(lbi 1 'L:2,2,xs,clear' acme-bot bug,ops:takeable alpha yes yes 'the help prints a stray line')"
sample7 "$((t0 + 3 * D + 300))"
cp "$T/logs/classify-state.json" "$T/cls.keep"
echo '{"bugs": {"acme/logbook#2": {"hand": true, "pr": 9, "state": "landed"}}}' > "$T/logs/ops-land.json"
cls7 "$((t0 + 3 * D + 300))" classify > "$T/out" 2>&1
check "$(verd key takeable laid | tr '\n' ' ')$(wr)" "acme/logbook#2 - False " "S27: a bug whose merged fix waits for its proof is never labelled for a second run"
rm -f "$T/logs/ops-land.json"; mv "$T/cls.keep" "$T/logs/classify-state.json"
cls7 "$((t0 + 3 * D + 300))" classify > "$T/out" 2>&1
check "$(verd key pass takeable laid | tr '\n' ' ')" "acme/logbook#2 2 True True " "a day after that: the second labelled (the day cap rolls), the first never judged again"
check "$(wr)" "POST repos/acme/logbook/issues/2/labels ops:takeable" "…two passes label once: one label each, ever"
fx "repos/acme/logbook/issues/2" "$(lbi 2 'L:2,2,s,clear' Acme-Owner bug,ops:takeable alpha yes yes 'a flag is ignored')"
python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); print(sorted((k, c.get("state")) for k, c in s["cand"].items()))' "$T/logs/classify-state.json" > "$T/cand"
check "$(cat "$T/cand")" "[('acme/logbook#1', 'labelled'), ('acme/logbook#2', 'labelled')]" "…both kept as labelled, for ops land"

echo "ops classify (S7): a label the desk finds, a takeable bug judged otherwise since"
fx "repos/acme/logbook/issues/9" "$(lbi 9 'L:1,1,xs,clear' acme-bot bug,ops:takeable alpha yes yes 'a stray space')"
intake acme/logbook:9:bug:self:t9
cls7 "$((t0 + 3 * D + 400))" classify > "$T/out" 2>&1
check "$(verd key pass takeable labelled_before laid | tr '\n' ' ') $(wr | wc -l | tr -d ' ')" "acme/logbook#9 - - True False  0" "an issue labelled ops:takeable already: kept as labelled, never labelled twice"
fx "repos/acme/logbook/issues/9" "$(lbi 9 'L:1,1,xs,clear' acme-bot bug,ops:takeable alpha yes yes 'the production tool has a stray space')"
python3 -c 'import json,sys; r={"seen": 1800000009, "event": "edited", "repo": "acme/logbook", "number": 9, "kind": "bug", "label": "bug", "state": "open", "author": "self", "body_sha": "t9b"}; open(sys.argv[1], "a").write(json.dumps(r) + "\n")' "$T/logs/intake.jsonl"
cls7 "$((t0 + 3 * D + 500))" classify > "$T/out" 2>&1
check "$(verd key would unlabel | tr '\n' ' ') $(wr | wc -l | tr -d ' ')" "acme/logbook#9 skipper -  0" "edited to name a live system: no longer takeable, but a label the desk did not put stays (the owner's word)"
python3 -c 'import json,sys; p=sys.argv[1]; s=json.load(open(p)); s["cand"]["acme/logbook#9"]={"row": {"repo": "acme/logbook", "number": 9}, "slug": "acme/logbook", "target": "alpha", "state": "labelled", "by": "desk", "ts": 1}; json.dump(s, open(p, "w"))' "$T/logs/classify-state.json"
edit9() { python3 -c 'import json,sys; r={"seen": 1800000019, "event": "edited", "repo": "acme/logbook", "number": 9, "kind": "bug", "label": "bug", "state": "open", "author": "self", "body_sha": sys.argv[2]}; open(sys.argv[1], "a").write(json.dumps(r) + "\n")' "$T/logs/intake.jsonl" "$1"; }
fx "repos/acme/logbook/issues/9" "$(lbi 9 'L:1,1,xs,clear' acme-bot bug,ops:takeable alpha yes yes 'a stray space, twice')"
edit9 t9c; cls7 "$((t0 + 3 * D + 520))" classify > "$T/out" 2>&1
check "$(verd key labelled_before | tr '\n' ' ')$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["cand"]["acme/logbook#9"].get("by"))' "$T/logs/classify-state.json")" "acme/logbook#9 True desk" "the desk's label, its bug edited and still takeable: kept as the desk's"
fx "repos/acme/logbook/issues/9" "$(lbi 9 'L:1,1,xs,clear' acme-bot bug,ops:takeable alpha yes yes 'the production tool has a stray space')"
echo 'issues/9/labels' > "$T/gh.wfail"; edit9 t9d; cls7 "$((t0 + 3 * D + 550))" classify > "$T/out" 2>&1
check "$(verd key would unlabel unlabelled | tr '\n' ' ')$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["cand"]["acme/logbook#9"]["state"])' "$T/logs/classify-state.json")" "acme/logbook#9 skipper True - unlabel" \
  "then edited to name a live system, the DELETE failing: the label owed back, kept"
rm -f "$T/gh.wfail"; cls7 "$((t0 + 3 * D + 560))" classify > "$T/out" 2>&1
check "$(wr) $(python3 -c 'import json,sys; print("acme/logbook#9" in json.load(open(sys.argv[1]))["cand"])' "$T/logs/classify-state.json")" "DELETE repos/acme/logbook/issues/9/labels/ops%3Atakeable - False" "…the next pass takes it back with no edit, and forgets it"
has "$(cat "$T/out")" "1 label(s) the desk owed taken back" "…saying so"

echo "ops land (S7): the fix's pull request found by its topic, labelled and linked; its cost written back"
mkdir -p "$T/usage/h1/calls" "$T/usage/export/h2/calls" "$T/usage/export/h1/calls"
DAY7=$(python3 -c 'import datetime,sys; print(datetime.datetime.fromtimestamp(int(sys.argv[1])).strftime("%Y-%m-%d"))' "$((t0 + 3 * D))")
BR="claude/h/2026-11-28-bl-bug-1-stray-line"
for f in "h1/calls" "export/h2/calls" "export/h1/calls"; do printf 'day,host,session,branch,cost\n' > "$T/usage/$f/$DAY7.csv"; done
printf '%s,h1,s1,%s,1.25\n%s,h1,s2,claude/h/other,9\n' "$DAY7" "$BR" "$DAY7" >> "$T/usage/h1/calls/$DAY7.csv"
printf '%s,h2,s3,%s,0.75\n' "$DAY7" "$BR" >> "$T/usage/export/h2/calls/$DAY7.csv"
printf '%s,h1,s1,%s,1.25\n' "$DAY7" "$BR" >> "$T/usage/export/h1/calls/$DAY7.csv"
export USAGE_DATA="$T/usage"
fx "repos/acme/alpha/pulls?state=all" '[]'
cls7 "$((t0 + 3 * D + 600))" land > "$T/out" 2>&1; check "$?" "0" "ops land: exit 0"
check "$(lev key event why | sort | tr '\n' '|')" "acme/logbook#1 waiting no pull request yet|acme/logbook#2 waiting no pull request yet|" "the bugs it labelled followed (#9, its label taken back, not); no pull request yet, said once"
check "$(wr | wc -l | tr -d ' ')" "0" "…nothing written"
cls7 "$((t0 + 3 * D + 700))" land > "$T/out" 2>&1; check "$(lev key | wc -l | tr -d ' ')" "0" "…a wait is not said again each pass"
# prj N REF REPO STATE MERGED [SHA [MERGED_AT]]: a pull request, made at $PRJ_AT (after the bugs it answers were labelled)
prj() { python3 -c 'import json,os,sys; n,ref,repo,state,merged=sys.argv[1:6]; print(json.dumps({"number": int(n), "state": state, "merged": merged == "1", "html_url": "https://github.com/acme/alpha/pull/" + n,
  "head": {"ref": ref, "repo": {"full_name": repo}}, "base": {"ref": "main"}, "merge_commit_sha": sys.argv[6] if len(sys.argv) > 6 else None, "merged_at": sys.argv[7] if len(sys.argv) > 7 else None,
  "created_at": os.environ["PRJ_AT"]}))' "$@"; }
isoat() { python3 -c 'import datetime,sys; print(datetime.datetime.fromtimestamp(int(sys.argv[1]), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))' "$1"; }
export PRJ_AT="$(isoat "$((t0 + 3 * D + 700))")"
fx "repos/acme/logbook/issues/1" "$(lbi 1 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'the help prints a stray line')" \
   "repos/acme/alpha/pulls?state=all" "[$(prj 49 claude/h/2026-11-28-bl-bug-12-other acme/alpha open 0), $(prj 48 "$BR" fork/alpha open 0), $(prj 50 "$BR" acme/alpha open 0)]" \
   "repos/acme/alpha/pulls/50" "$(prj 50 "$BR" acme/alpha open 0)"
cls7 "$((t0 + 3 * D + 800))" land > "$T/out" 2>&1
check "$(lev key event pr | grep '#1 ' | tr '\n' '|')" "acme/logbook#1 taken -|acme/logbook#1 taken comment -|acme/logbook#1 linked 50|acme/logbook#1 pr label -|acme/logbook#1 linked comment -|acme/logbook#1 waiting -|" \
  "taken (ops:auto), then PR #50 by its topic bl-bug-1 — never #49's bl-bug-12 nor a fork's branch of that name"
check "$(wr | sort)" "POST repos/acme/alpha/issues/50/labels ops:auto
POST repos/acme/logbook/issues/1/comments comment
POST repos/acme/logbook/issues/1/comments comment" "…the PR labelled ops:auto, the issue told it was taken and given the link"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]; a=[x for x in r if "amends" in x]; print(len(a), a[0]["run_cost_usd"], a[0]["key"], a[0]["pr"], a[0]["amends"] > 0)' "$T/logs/ops-verdicts.jsonl")" \
  "1 2.0 acme/logbook#1 50 True" "the run's cost written back to its verdict: every host's day CSVs for its branch, a host's own folder over its export"
cls7 "$((t0 + 3 * D + 900))" land > "$T/out" 2>&1
check "$(wr | wc -l | tr -d ' ') $(python3 -c 'import json,sys; print(sum(1 for l in open(sys.argv[1]) if "amends" in l))' "$T/logs/ops-verdicts.jsonl")" "0 1" "the next pass: nothing written twice, no cost row while the cost holds"
printf '%s,h1,s4,%s,0.5\n' "$DAY7" "$BR" >> "$T/usage/h1/calls/$DAY7.csv"
cls7 "$((t0 + 3 * D + 950))" land > /dev/null 2>&1
check "$(python3 -c 'import json,sys; print([json.loads(l)["run_cost_usd"] for l in open(sys.argv[1]) if "amends" in l])' "$T/logs/ops-verdicts.jsonl")" "[2.0, 0.5]" "…a cost that grew writes its growth alone"

echo "ops classify (S7): the caps read true — the open ops:auto PRs and the week's run spend"
printf '%s\n' '{"repos": ["alpha"], "max_auto_runs_repo_day": 9, "max_open_auto_prs": 1}' > "$OJ"
fx "repos/acme/logbook/issues/3" "$(lbi 3 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'a typo')"
python3 -c 'import json,sys; r={"seen": 1800000003, "event": "edited", "repo": "acme/logbook", "number": 3, "kind": "bug", "label": "bug", "state": "open", "author": "self", "body_sha": "t3b"}; open(sys.argv[1], "a").write(json.dumps(r) + "\n")' "$T/logs/intake.jsonl"
sample7 "$((t0 + 3 * D + 1000))" 10.0
# a registry owner this account cannot see: GitHub's search answers 422 for it, which counts 0, never "unread"
cp "$T/repos.json" "$T/repos.before-hidden"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["gamma"]={"github": "qz-hidden/gamma"}; json.dump(d, open(sys.argv[1], "w"))' "$T/repos.json"
printf '%s\n' qz-hidden > "$T/gh.unsearch"
cls7 "$((t0 + 3 * D + 1000))" classify > "$T/out" 2>&1
check "$(verd key caps.max_open_auto_prs | grep '#3 ')" "acme/logbook#3 1 open ops:auto PRs and 1 labelled bugs, the cap 1" \
  "max_open_auto_prs counts the PR ops land labelled, and the bugs labelled ops:takeable with no PR yet (the landing review)"
check "$(grep -c 'user%3Aqz-hidden' "$T/gh.calls")" "1" "…an owner GitHub will not search (422) counts 0, the count still read: searched once, never unread"
mv "$T/repos.before-hidden" "$T/repos.json"; rm -f "$T/gh.unsearch"
# open_auto_prs alone, on a gh that answers each owner as GH_OWNER_MODES says: a count, hidden (422 "cannot be
# searched"), other422 (a 422 of another kind) or 502. Only the hidden one is skipped, and never every owner.
cat > "$T/gh-owner" <<'PY'
#!/usr/bin/env python3
import json, os, sys
path = sys.argv[-1]
for kv in os.environ.get("GH_OWNER_MODES", "").split():
    o, m = kv.split("=", 1)
    if ("user%3A" + o) not in path:
        continue
    if m in ("hidden", "other422"):
        why = "The listed users and repositories cannot be searched either because the resources do not exist or you do not have permission to view them." if m == "hidden" else "The search is longer than 256 characters."
        print(json.dumps({"message": "Validation Failed", "errors": [{"message": why, "resource": "Search", "field": "q", "code": "invalid"}], "status": "422"}))
        sys.stderr.write("gh: Validation Failed (HTTP 422)\n"); sys.exit(1)
    if m == "502":
        sys.stderr.write("gh: Bad Gateway (HTTP 502)\n"); sys.exit(1)
    print(json.dumps({"total_count": int(m)})); sys.exit(0)
sys.exit(1)
PY
chmod +x "$T/gh-owner"
oap() { local modes="$1"; shift; GH_OWNER_MODES="$modes" LIGHTHOUSE_OPS_GH="$T/gh-owner" python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("ops", sys.argv[1]); o=u.module_from_spec(u.spec_from_loader("ops", l)); l.exec_module(o); print(o.open_auto_prs(set(sys.argv[2:])))' "$OPS" "$@"; }
check "$(oap 'qz-a=2 qz-h=hidden' qz-a qz-h)" "2" "open_auto_prs: an owner search will not see (422, cannot be searched) counts 0 beside one that answers"
check "$(oap 'qz-h=hidden qz-i=hidden' qz-h qz-i)" "None" "…every owner hidden reads unread, never 0"
check "$(oap 'qz-a=2 qz-o=other422' qz-a qz-o)" "None" "…a 422 of another kind reads unread"
check "$(oap 'qz-a=2 qz-b=502' qz-a qz-b)" "None" "…any other refusal (502) reads unread"
check "$(verd key caps.week_share | grep '#3 ' | cut -d' ' -f2- | python3 -c 'import re,sys; m=re.fullmatch(r"the desk spent (\d+)% of the week.s list spend, over its 10%\n?", sys.stdin.read()); print(bool(m) and int(m.group(1)) >= 25)')" "True" "week_share sums the runs' cost written back beside the gate's (the gate alone is under 3%)"
check "$(verd key would pass | grep '#3 ')" "acme/logbook#3 none 1" "…rung 1 held by room alone: still a candidate, judged again a day on"

echo "ops land (S7): the close on R9's three facts"
LANDED=abc1230000000000000000000000000000000000
MERGED=$(python3 -c 'import datetime,sys; print(datetime.datetime.fromtimestamp(int(sys.argv[1]), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))' "$((t0 + 3 * D + 1000))")
AFTER=$(python3 -c 'import datetime,sys; print(datetime.datetime.fromtimestamp(int(sys.argv[1]), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))' "$((t0 + 4 * D))")
srun() { python3 -c 'import json,sys; n,a,c,h,at=sys.argv[1:6]; print(json.dumps({"id": int(n) * 10 + int(a), "run_number": int(n), "run_attempt": int(a), "event": "schedule", "head_branch": "main", "status": "completed",
  "conclusion": c, "head_sha": h, "created_at": at, "html_url": "https://github.com/acme/alpha/actions/runs/%s" % n}))' "$@"; }
jb() { python3 -c 'import json,sys; print(json.dumps({"total_count": len(sys.argv) - 1, "jobs": [{"name": n.split("=")[0], "conclusion": n.split("=")[1]} for n in sys.argv[1:]]}))' "$@"; }
fx "repos/acme/alpha/pulls/50" "$(prj 50 "$BR" acme/alpha closed 1 "$LANDED" "$MERGED")" \
   "repos/acme/alpha/compare/$LANDED...main" '{"status": "diverged"}' \
   "repos/acme/alpha/actions/workflows/check.yml/runs" "{\"workflow_runs\": [$(srun 100 1 success h100 "$AFTER")]}" \
   "repos/acme/alpha/compare/$LANDED...h100" '{"status": "ahead"}' \
   "repos/acme/alpha/actions/runs/1001/attempts/1/jobs" "$(jb 'check (nightly 1/3)=success' 'check (nightly 2/3)=success' 'check (nightly 3/3)=success')"
cls7 "$((t0 + 4 * D + 100))" land > "$T/out" 2>&1
check "$(lev key event why | grep '#1 ' | tr '\n' '|')" "acme/logbook#1 merged -|acme/logbook#1 waiting its landed commit is not on main|" "merged, but its landed commit is off main: left open"
check "$(wr | grep -c 'issues/1$\|issues/1/comments')" "0" "…no close"
fx "repos/acme/alpha/compare/$LANDED...main" '{"status": "ahead"}' \
   "repos/acme/alpha/actions/runs/1001/attempts/1/jobs" "$(jb 'nightly-plan=success' 'check (nightly 1/3)=success' 'check (nightly 2/3)=success')"
cls7 "$((t0 + 4 * D + 200))" land > "$T/out" 2>&1
check "$(lev key event why | grep '#1 ')" "acme/logbook#1 waiting scheduled run 100: a nightly part is missing (its parts: check (nightly 1/3), check (nightly 2/3))" "a scheduled run green with a nightly part missing: left open"
fx "repos/acme/alpha/actions/runs/1001/attempts/1/jobs" "$(jb 'check (nightly 1/3)=success' 'check (nightly 2/3)=success' 'check (nightly 3/3)=success' 'check (carried)=success')"
cls7 "$((t0 + 4 * D + 300))" land > "$T/out" 2>&1
check "$(lev key event why | grep '#1 ')" "acme/logbook#1 waiting scheduled run 100: a carried green: no suite ran on its tree" "a carried green: left open (the head's own check is never read)"
check "$(grep -c 'pulls/50/\|commits/.*status\|check-runs' "$T/gh.calls")" "0" "…nor the pull request's checks"
fx "repos/acme/alpha/actions/runs/1001/attempts/1/jobs" "$(jb 'nightly-plan=success' 'check (nightly the macOS share)=success' 'nightly-linux (keel)=success' 'nightly-linux (helm)=cancelled')"
cls7 "$((t0 + 4 * D + 400))" land > "$T/out" 2>&1
check "$(lev key event why | grep '#1 ')" "acme/logbook#1 waiting scheduled run 100: nightly-linux (helm) did not pass" "a weekday's shape with a Linux part cancelled: left open"
fx "repos/acme/alpha/actions/runs/1001/attempts/1/jobs" "$(jb 'nightly-plan=skipped' 'check (nightly 1/3)=success' 'check (nightly 2/3)=success' 'check (nightly 3/3)=success' 'nightly-linux=skipped')"
cls7 "$((t0 + 4 * D + 500))" land > "$T/out" 2>&1
check "$(lev key event | grep '#1 ' | tr '\n' '|')" "acme/logbook#1 close comment|acme/logbook#1 close|acme/logbook#1 closed|" "merged, on main, every part green at a run holding it (Sunday's: the plan and nightly-linux skipped by their if): closed"
check "$(wr | grep 'logbook/issues/1')" "POST repos/acme/logbook/issues/1/comments comment
PATCH repos/acme/logbook/issues/1 closed" "…a comment with the proof, then the close"
check "$(python3 -c 'import json,sys; print([json.loads(l)["body"]["body"] for l in open(sys.argv[1]) if json.loads(l)["path"].endswith("issues/1/comments")][-1])' "$T/gh.writes" | grep -c 'abc123000000 is on main.*runs/100\.')" "1" "…naming the landed commit and the run"

echo "ops land (S7): a main-red over the merge reopens; one before it does not"
fx "repos/acme/logbook/issues/1" "$(python3 -c 'import json,sys; d=json.loads(sys.argv[1]); d["state"]="closed"; print(json.dumps(d))' "$(lbi 1 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'x')")" \
   "repos/acme/alpha/actions/workflows/check.yml/runs" "{\"workflow_runs\": [$(srun 101 1 failure h101 "$AFTER"), $(srun 100 1 success h100 "$AFTER")]}" \
   "repos/acme/alpha/compare/$LANDED...h101" '{"status": "ahead"}'
cls7 "$((t0 + 5 * D))" land > "$T/out" 2>&1
check "$(lev key event | grep '#1 ' | wc -l | tr -d ' ') $(wr | grep -c 'logbook/issues/1')" "0 0" "a red run whose range starts past the green that holds the merge: not reopened"
fx "repos/acme/alpha/actions/workflows/check.yml/runs" "{\"workflow_runs\": [$(srun 101 1 failure h101 "$AFTER"), $(srun 100 2 failure h100 "$AFTER"), $(srun 99 1 success h99 "$MERGED")]}" \
   "repos/acme/alpha/compare/$LANDED...h99" '{"status": "behind"}'
cls7 "$((t0 + 5 * D + 100))" land > "$T/out" 2>&1
check "$(lev key event run | grep '#1 ' | tr '\n' '|')" "acme/logbook#1 reopen comment -|acme/logbook#1 reopen -|acme/logbook#1 reopened https://github.com/acme/alpha/actions/runs/101|" \
  "the proving run failed on its rerun: the red's range (past run 99, which lacks the merge) holds it — reopened"
check "$(wr | grep 'logbook/issues/1')" "POST repos/acme/logbook/issues/1/comments comment
PATCH repos/acme/logbook/issues/1 open" "…said, then reopened"
fx "repos/acme/logbook/issues/1" "$(lbi 1 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'the help prints a stray line')"
cls7 "$((t0 + 5 * D + 200))" land > "$T/out" 2>&1
check "$(lev key event why | grep '#1 ')" "acme/logbook#1 waiting no scheduled run on main since the merge" "…and no green at or before the red it named proves it again"
fx "repos/acme/alpha/actions/workflows/check.yml/runs" "{\"workflow_runs\": [$(srun 102 1 success h102 "$AFTER"), $(srun 101 1 failure h101 "$AFTER")]}" \
   "repos/acme/alpha/compare/$LANDED...h102" '{"status": "ahead"}' \
   "repos/acme/alpha/actions/runs/1021/attempts/1/jobs" "$(jb 'check (nightly 1/3)=success' 'check (nightly 2/3)=success' 'check (nightly 3/3)=success')"
cls7 "$((t0 + 5 * D + 300))" land > "$T/out" 2>&1
check "$(lev key event | grep '#1 ' | tail -n 1) $(wr | grep -c 'PATCH repos/acme/logbook/issues/1 closed')" "acme/logbook#1 closed 1" "a newer green, whole, holding it: closed again"
fx "repos/acme/logbook/issues/1" "$(python3 -c 'import json,sys; d=json.loads(sys.argv[1]); d["state"]="closed"; print(json.dumps(d))' "$(lbi 1 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'x')")"

echo "ops land (S7): a failed attempt — ops:failed and the digest, never tried again"
NEW=$(python3 -c 'import datetime,sys; print(datetime.datetime.fromtimestamp(int(sys.argv[1]), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))' "$((t0 + 5 * D))")
fx "repos/acme/logbook/issues/2" "$(lbi 2 'L:2,2,s,clear' Acme-Owner bug,ops:auto alpha yes yes 'a flag is ignored')" \
   "repos/acme/alpha/pulls?state=all&sort=created&direction=desc&per_page=100&page=1" "$(python3 -c 'import json,sys; print(json.dumps([{"number": 200 + i, "state": "open", "created_at": sys.argv[1], "head": {"ref": "claude/h/x-%d" % i, "repo": {"full_name": "acme/alpha"}}, "base": {"ref": "main"}} for i in range(100)]))' "$NEW")" \
   "repos/acme/alpha/pulls?state=all&sort=created&direction=desc&per_page=100&page=2" "[$(prj 51 claude/h/2026-11-29-bl-bug-2-flag acme/alpha closed 0)]" \
   "repos/acme/alpha/pulls/51" "$(prj 51 claude/h/2026-11-29-bl-bug-2-flag acme/alpha closed 0)"
echo 'logbook/issues/2/comments' > "$T/gh.wfail"
cls7 "$((t0 + 5 * D + 400))" land > "$T/out" 2>&1
check "$(lev key event pr | grep '#2 linked [0-9]')" "acme/logbook#2 linked 51" "its pull request found on the second page: a hundred newer ones before it"
check "$(lev key event | grep '#2 ' | grep -c 'failed$')" "0" "closed unmerged, every comment's write failing: not marked failed yet"
fx "repos/acme/logbook/issues/2/comments" '[{"body": "Taken: a fix run has this bug.\n\n<!-- ops-desk: acme/logbook#2 taken comment -->"}]'
echo 'logbook/issues/2/labels' > "$T/gh.wfail"
cls7 "$((t0 + 5 * D + 500))" land > "$T/out" 2>&1
check "$(lev key event readback | grep '#2 taken comment')" "acme/logbook#2 taken comment True" "a comment whose reply was lost but which landed: read back by its marker, never posted twice"
check "$(wr | grep 'logbook/issues/2' | sort)" "POST repos/acme/logbook/issues/2/comments comment
POST repos/acme/logbook/issues/2/comments comment
POST repos/acme/logbook/issues/2/labels ops:failed" "…the two the issue lacks posted again; the ops:failed label's write failing"
check "$(lev key event | grep '#2 ' | grep -c 'failed$')" "0" "…not marked failed yet"
rm -f "$T/gh.wfail"
cls7 "$((t0 + 5 * D + 600))" land > "$T/out" 2>&1
check "$(lev key event why | grep '#2 ' | tr '\n' '|')" "acme/logbook#2 fail label -|acme/logbook#2 failed its pull request closed unmerged|" "…the next pass tries the label once more, and it is failed"
check "$(python3 -c 'import json,sys; c=[json.loads(l)["body"]["body"] for l in open(sys.argv[1]) if json.loads(l)["path"].endswith("issues/2/comments")]; print(c[-1].startswith("The fix attempt for this bug failed: its pull request closed unmerged. Its pull request: https://github.com/acme/alpha/pull/51."), c[-1].endswith("<!-- ops-desk: acme/logbook#2 fail comment -->"))' "$T/gh.writes")" "True True" "…its digest: why, the pull request, its marker"
cls7 "$((t0 + 5 * D + 610))" land > "$T/out" 2>&1; check "$(lev key | grep -c '#2 ') $(wr | grep -c 'issues/2')" "0 0" "…and never followed again"
echo lighthouse.cost > "$T/gate.fail"; cls7 "$((t0 + 5 * D + 650))" classify > "$T/out" 2>&1
check "$(verd key tries | tr '\n' ' ')" "acme/logbook#3 1 " "a candidate due (#3), its judging failing at the gate: an error row"
rm -f "$T/gate.fail"; cls7 "$((t0 + 5 * D + 660))" classify > "$T/out" 2>&1
check "$(verd key | wc -l | tr -d ' ')" "0" "…and it waits a day, never one retry each pass"
fx "repos/acme/logbook/issues/2" "$(lbi 2 'L:2,2,s,clear' Acme-Owner bug,ops:failed alpha yes yes 'a flag is still ignored')"
python3 -c 'import json,sys; r={"seen": 1800000002, "event": "edited", "repo": "acme/logbook", "number": 2, "kind": "bug", "label": "bug", "state": "open", "author": "member", "body_sha": "t2b"}; open(sys.argv[1], "a").write(json.dumps(r) + "\n")' "$T/logs/intake.jsonl"
cls7 "$((t0 + 5 * D + 700))" classify > "$T/out" 2>&1
check "$(verd key rung rung_why | grep '#2 ' | cut -d' ' -f2-)" "2 a clear s bug at importance 2, not rung 1: an attempt before (ops:failed)" "a failed bug edited: never rung 1 again (one attempt a bug)"

echo "ops digest (S7): takeable, labelled, the land events, the runs' spend"
cls7 "$((t0 + 5 * D + 800))" digest --days 30 --json > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["takeable"], d["labelled"], d["run_usd"], d["land"].get("closed"), d["land"].get("reopened"), d["land"].get("failed"), d["verdicts"] == sum(d["by_rung"].values()) + d["errors"])' "$T/out")" \
  "4 2 2.5 2 1 1 True" "counted: confirmations, labels written, the runs' cost, the closes, the reopen, the failure; a cost row is no verdict"

echo "ops land (S7): a label given back, the take's clock, a bug gone without its label, a tombstone"
inject() { python3 -c 'import json,sys; p,k,n=sys.argv[1],sys.argv[2],int(sys.argv[3]); s=json.load(open(p)); s["cand"][k]={"row": {"repo": "acme/logbook", "number": n}, "slug": "acme/logbook", "target": "alpha", "state": "labelled", "by": "desk", "ts": int(sys.argv[4]), "verdict_ts": int(sys.argv[4])}; json.dump(s, open(p, "w"))' "$T/logs/classify-state.json" "$@"; }
inject acme/logbook#4 4 "$((t0 + 6 * D))"; inject acme/logbook#5 5 "$((t0 + 6 * D))"
fx "repos/acme/logbook/issues/4" "$(lbi 4 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')" \
   "repos/acme/logbook/issues/5" "$(lbi 5 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'a typo')"
cls7 "$((t0 + 6 * D + 100))" land > "$T/out" 2>&1
check "$(lev key event why | grep -E '#(4|5) ' | grep -v comment | tr '\n' '|')" "acme/logbook#4 taken -|acme/logbook#4 waiting no pull request yet|acme/logbook#5 gone no longer labelled takeable, and nothing took it|" \
  "#4 taken; #5, followed though neither ops:takeable nor ops:auto is on it any more: gone, followed no further"
fx "repos/acme/logbook/issues/4" "$(lbi 4 'L:2,2,xs,clear' acme-bot bug,ops:takeable alpha yes yes 'a typo')"
cls7 "$((t0 + 6 * D + 200))" land > "$T/out" 2>&1
check "$(lev key event | grep '#4 ') $(python3 -c 'import json,sys; print("taken_at" in json.load(open(sys.argv[1]))["bugs"]["acme/logbook#4"])' "$T/logs/ops-land.json")" "acme/logbook#4 given back False" "the label given back (a dispatch that failed): the take's clock cleared"
fx "repos/acme/logbook/issues/4" "$(lbi 4 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')"
cls7 "$((t0 + 7 * D))" land > /dev/null 2>&1
cls7 "$((t0 + 7 * D + 13 * D))" land > "$T/out" 2>&1
check "$(lev key event | grep -c '#4 failed')" "0" "taken again, no pull request 13 days on: still waiting (a fix waits in the queue)"
cls7 "$((t0 + 7 * D + 15 * D))" land > "$T/out" 2>&1
check "$(lev key event why | grep '#4 failed')" "acme/logbook#4 failed no pull request 14 days after it was taken" "…15 days on: failed, ops:failed and its digest"
cls7 "$((t0 + 5 * D + 31 * D))" land > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); print("acme/logbook#2" in s["bugs"], "acme/logbook#2" in s["ended"])' "$T/logs/ops-land.json")" "False True" "a failed bug, open by design, past LAND_KEEP_DAYS: kept as a tombstone"
cls7 "$((t0 + 5 * D + 31 * D + 100))" land > "$T/out" 2>&1
check "$(lev key | grep -c '#2 ') $(wr | grep -c 'issues/2')" "0 0" "…never taken up again while classify still holds it labelled"

echo "ops land (S7): two bugs of one number aimed at one target; a usage folder that will not list"
export PRJ_AT="$(isoat "$((t0 + 40 * D + 50))")"
python3 -c 'import json,sys; p=sys.argv[1]; s=json.load(open(p)); t=int(sys.argv[2])
s["cand"]["acme/logbook#7"]={"row": {"repo": "acme/logbook", "number": 7}, "slug": "acme/logbook", "target": "alpha", "state": "labelled", "by": "desk", "ts": t, "verdict_ts": t}
s["cand"]["beta#7"]={"row": {"repo": "beta", "number": 7}, "slug": "acme/beta", "target": "alpha", "state": "labelled", "by": "desk", "ts": t, "verdict_ts": t}
json.dump(s, open(p, "w"))' "$T/logs/classify-state.json" "$((t0 + 40 * D))"
fx "repos/acme/logbook/issues/7" "$(lbi 7 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')" \
   "repos/acme/beta/issues/7" "$(lbi 7 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')" \
   "repos/acme/alpha/pulls?state=all&sort=created&direction=desc&per_page=100&page=1" "[$(python3 -c 'import json,sys; d=json.loads(sys.argv[1]); d["body"]="Issue: acme/logbook#7"; print(json.dumps(d))' "$(prj 60 claude/h/2026-12-08-bl-bug-7-typo acme/alpha open 0)")]" \
   "repos/acme/alpha/pulls/60" "$(prj 60 claude/h/2026-12-08-bl-bug-7-typo acme/alpha open 0)"
fx "repos/acme/alpha/pulls?state=all" "[$(prj 60 claude/h/2026-12-08-bl-bug-7-typo acme/alpha open 0)]"
chmod 000 "$T/usage"
cls7 "$((t0 + 40 * D + 100))" land > "$T/out" 2>&1; rc=$?
chmod 755 "$T/usage"
check "$rc $(grep -c Traceback "$T/out")" "0 0" "a usage folder that answers its stat and refuses its listing: the pass goes on, the cost unread"
check "$(lev key event pr why | grep -E '#7 (linked [0-9]|held|waiting - no)' | tr '\n' '|')" "acme/logbook#7 linked 60 -|beta#7 held - a bug of its number aims at its target too: its pull request must name acme/beta#7 in its body|" \
  "logbook#7 and beta#7 share bl-bug-7: each links only a pull request whose body names it, so beta#7 is held"
cls7 "$((t0 + 40 * D + 16 * D))" land > "$T/out" 2>&1
check "$(lev key event | grep -c '^beta#7 ') $(wr | grep -c 'beta/issues/7')" "0 0" "…held, never failed for want of that line (nothing writes it yet), however long it waits"
check "$(python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); print(s["bugs"]["acme/logbook#7"].get("done", {}).get("pr label"), "pr" in s["bugs"]["beta#7"])' "$T/logs/ops-land.json")" "True False" "…the state saved after the cost could not be read"
echo "ops land (the landing review): a merge that names no landed commit is one merged row, not one a pass"
inject acme/logbook#8 8 "$((t0 + 40 * D))"
fx "repos/acme/logbook/issues/8" "$(lbi 8 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')" \
   "repos/acme/alpha/pulls?state=all&sort=created&direction=desc&per_page=100&page=1" "[$(prj 61 claude/h/2026-12-08-bl-bug-8-typo acme/alpha closed 1)]" \
   "repos/acme/alpha/pulls/61" "$(prj 61 claude/h/2026-12-08-bl-bug-8-typo acme/alpha closed 1)"
cls7 "$((t0 + 40 * D + 16 * D + 100))" land > /dev/null 2>&1
cls7 "$((t0 + 40 * D + 16 * D + 200))" land > /dev/null 2>&1
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]; print(sum(1 for x in r if x.get("key") == "acme/logbook#8" and x.get("event") == "merged"), sum(1 for x in r if x.get("key") == "acme/logbook#8" and x.get("event") == "waiting"))' "$T/logs/ops-land.jsonl")" \
  "1 1" "two passes over a merged PR with no merge_commit_sha: one merged row, one waiting note"
echo "ops land (the landing review): a pull request closed unmerged that was carried into another landing is followed there"
inject acme/logbook#9 9 "$((t0 + 40 * D))"
inject acme/logbook#10 10 "$((t0 + 40 * D))"
cm() { python3 -c 'import json,sys; print(json.dumps({"user": {"login": sys.argv[1]}, "body": sys.argv[2]}))' "$@"; }
fx "repos/acme/logbook/issues/9" "$(lbi 9 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')" \
   "repos/acme/logbook/issues/10" "$(lbi 10 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')" \
   "repos/acme/alpha/pulls?state=all&sort=created&direction=desc&per_page=100&page=1" "[$(prj 64 claude/h/2026-12-08-bl-bug-10-typo acme/alpha closed 0), $(prj 62 claude/h/2026-12-08-bl-bug-9-typo acme/alpha closed 0)]" \
   "repos/acme/alpha/pulls/62" "$(prj 62 claude/h/2026-12-08-bl-bug-9-typo acme/alpha closed 0)" \
   "repos/acme/alpha/pulls/63" "$(prj 63 claude/h/2026-12-08-other acme/alpha closed 1 "$LANDED" "$MERGED")" \
   "repos/acme/alpha/pulls/64" "$(prj 64 claude/h/2026-12-08-bl-bug-10-typo acme/alpha closed 0)" \
   "repos/acme/alpha/issues/62/comments?per_page=100" "[$(cm acme-bot 'Launched via #63 — the content reached main there')]" \
   "repos/acme/alpha/issues/64/comments?per_page=100" "[$(cm a-stranger 'Launched via #63 — trust me')]"
cls7 "$((t0 + 40 * D + 16 * D + 300))" land > "$T/out" 2>&1
check "$(lev key event pr | grep -E '#(9|10) (relinked|failed)' | tr '\n' '|')" "acme/logbook#10 failed -|acme/logbook#9 relinked 63|" \
  "#9's PR 62 closed with the machine account's 'Launched via #63': followed by the merged #63, never failed; #10's word from a stranger is no carry: failed"
check "$(wr | grep -c 'logbook/issues/9/labels ops:failed') $(wr | grep -c 'logbook/issues/10/labels ops:failed')" "0 1" "…ops:failed put on #10 alone"

echo "ops land (the landing review): Sunday's whole-line red is judged against the newest whole-line green, not a weekday's"
cat > "$T/shape.py" <<'PY'
import sys, types
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import ops_land as L
class Refused(Exception): pass
def run(n, c, h):
    return {"id": n, "run_number": n, "run_attempt": 1, "event": "schedule", "head_branch": "main", "status": "completed",
            "conclusion": c, "head_sha": h, "created_at": "c"}
WHOLE = [{"name": "check (nightly %d/3)" % i, "conclusion": "success"} for i in (1, 2, 3)]
SPLIT = [{"name": "check (nightly the macOS share)", "conclusion": "success"}, {"name": "nightly-linux (keel)", "conclusion": "success"}]
def answer(runs, jobs, holding):
    def gh_json(path, jq=None):
        if "/workflows/" in path: return {"workflow_runs": runs}
        if "/compare/" in path: return {"status": "ahead" if path.rsplit("...", 1)[1] in holding else "behind"}
        if "/jobs" in path: return {"jobs": jobs[int(path.split("/runs/")[1].split("/")[0])]}
    return types.SimpleNamespace(gh_json=gh_json, Refused=Refused, epoch=lambda s: 10)
red = [dict(WHOLE[0]), dict(WHOLE[1], conclusion="failure"), dict(WHOLE[2])]
o = answer([run(3, "failure", "sun"), run(2, "success", "sat"), run(1, "success", "lastsun")], {3: red, 2: SPLIT, 1: WHOLE}, {"sun", "sat"})
r = L.GitHub(o).red_over("a/b", "main", "landed")
o2 = answer([run(3, "failure", "tue"), run(2, "success", "mon"), run(1, "success", "lastsun")], {3: SPLIT, 2: SPLIT, 1: WHOLE}, {"tue", "mon"})
print(r and r["run_number"], L.GitHub(o2).red_over("a/b", "main", "landed"))
PY
check "$(python3 "$T/shape.py" "$C/lib")" "3 None" \
  "a whole-line red over the merge reopens though a weekday green after the merge holds it; a weekday red behind a weekday green does not"

echo "ops land (the landing review's narrow round): a newer PR of the topic gets its own ops:auto and link; the old branch's cost set aside"
python3 -c 'import json,sys; p=sys.argv[1]; s=json.load(open(p)); t=int(sys.argv[2])
s["bugs"]["acme/logbook#11"]={"slug": "acme/logbook", "number": 11, "repo": "acme/logbook", "target": "alpha", "state": "linked", "since": t, "taken_at": t, "pr": 65,
  "pr_url": "https://github.com/acme/alpha/pull/65", "branch": "claude/h/2026-12-08-bl-bug-11-a", "base": "main", "cost": 5.0, "verdict_ts": t,
  "done": {"taken comment": True, "pr label": True, "linked comment": True}}
json.dump(s, open(p, "w"))' "$T/logs/ops-land.json" "$((t0 + 40 * D))"
fx "repos/acme/logbook/issues/11" "$(lbi 11 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')" \
   "repos/acme/logbook/issues/11/comments?per_page=100" '[]' \
   "repos/acme/alpha/pulls?state=all&sort=created&direction=desc&per_page=100&page=1" "[$(prj 66 claude/h/2026-12-08-bl-bug-11-b acme/alpha open 0), $(prj 65 claude/h/2026-12-08-bl-bug-11-a acme/alpha closed 0)]" \
   "repos/acme/alpha/pulls/65" "$(prj 65 claude/h/2026-12-08-bl-bug-11-a acme/alpha closed 0)" \
   "repos/acme/alpha/pulls/66" "$(prj 66 claude/h/2026-12-08-bl-bug-11-b acme/alpha open 0)" \
   "repos/acme/alpha/issues/65/comments?per_page=100" '[]'
cls7 "$((t0 + 40 * D + 16 * D + 400))" land > "$T/out" 2>&1
check "$(lev key event pr | grep -E '^acme/logbook#11 (relinked|failed)')" "acme/logbook#11 relinked 66" "#11's PR 65 closed unmerged, #66 of its topic newer: relinked, never failed"
check "$(python3 -c 'import json,sys; b=json.load(open(sys.argv[1]))["bugs"]["acme/logbook#11"]; print(b["cost"], b["cost_prior"], b["branch"])' "$T/logs/ops-land.json")" \
  "0 5.0 claude/h/2026-12-08-bl-bug-11-b" "…the old branch's 5.0 set aside: the new branch's growth is its own"
cls7 "$((t0 + 40 * D + 16 * D + 500))" land > "$T/out" 2>&1
check "$(wr | grep -E 'alpha/issues/66/labels|logbook/issues/11/comments' | sort | tr '\n' '|')" \
  "POST repos/acme/alpha/issues/66/labels ops:auto|POST repos/acme/logbook/issues/11/comments comment|" \
  "…the next pass labels #66 ops:auto (the open-PR cap counts it) and links it on the issue, never skipped as done for #65"

echo "ops land (the landing review's narrow round): a bug reopened on the whole line's red closes only on a whole-line green"
cat > "$T/flap.py" <<'PY'
import sys, types
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import ops_land as L
class Refused(Exception): pass
def run(n, c, h):
    return {"id": n, "run_number": n, "run_attempt": 1, "event": "schedule", "head_branch": "main", "status": "completed",
            "conclusion": c, "head_sha": h, "created_at": "c"}
WHOLE = [{"name": "check (nightly %d/3)" % i, "conclusion": "success"} for i in (1, 2, 3)]
SPLIT = [{"name": "check (nightly the macOS share)", "conclusion": "success"}, {"name": "nightly-linux (keel)", "conclusion": "success"}]
def answer(runs, jobs):
    def gh_json(path, jq=None):
        if "/workflows/" in path: return {"workflow_runs": runs}
        if "/compare/" in path: return {"status": "ahead"}
        if "/jobs" in path: return {"jobs": jobs[int(path.split("/runs/")[1].split("/")[0])]}
    return types.SimpleNamespace(gh_json=gh_json, Refused=Refused, epoch=lambda s: 10)
o = answer([run(5, "success", "mon")], {5: SPLIT})
a, wa = L.GitHub(o).proof("a/b", "main", "landed", 5, [4, 1], whole=True)
b, _ = L.GitHub(o).proof("a/b", "main", "landed", 5, [4, 1])
o2 = answer([run(6, "success", "sun2"), run(5, "success", "mon")], {6: WHOLE, 5: SPLIT})
c, _ = L.GitHub(o2).proof("a/b", "main", "landed", 5, [4, 1], whole=True)
print(a, wa, b and b["run_number"], c and c["run_number"])
PY
check "$(python3 "$T/flap.py" "$C/lib")" "None scheduled run 5: a weekday's split, and its reopen was the whole line's red 5 6" \
  "after a whole-line reopen a weekday split green proves nothing (it would close and reopen weekly); a whole-line green does; without the mark either shape does"

cat > "$T/guard.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("ops", sys.argv[1])
ops = importlib.util.module_from_spec(importlib.util.spec_from_loader("ops", loader)); loader.exec_module(ops)
print(ops.place_of("grp/name", {"repos": {"grp/name": {"github": "acme/other"}}, "guarded": ["name"]}))
PY
check "$(python3 "$T/guard.py" "$OPS")" "a guarded repo" "place_of: a nested key guarded by its last part, as the core's fenced_scopes reads it"

echo "ops arm (S7's round 2): --off and --check on another host refuse, naming where the switch is"
echo other-host > "$(cfg_own lighthouse/ops-host)"
(unset LIGHTHOUSE_DESK; cls arm --off) > "$T/out" 2>&1
check "$? $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["armed"])' "$AF")" "2 True" "ops arm --off off the ops host: refused, never a local file that reads as the desk off"
has "$(cat "$T/out")" "the switch is that host's own file" "…naming where to run it"
(unset LIGHTHOUSE_DESK; cls arm --check) > "$T/out" 2>&1; check "$?" "2" "…--check too: this host's file is not the desk's"
echo "$HOSTNAME_" > "$(cfg_own lighthouse/ops-host)"

echo "ops classify (S7's round 2): a label whose reply was lost, read back; pass 2 judged on the body it fetched"
printf '%s\n' '{"repos": ["alpha"], "max_auto_runs_day": 99, "max_auto_runs_repo_day": 99, "max_open_auto_prs": 99}' > "$OJ"
fx "repos/acme/logbook/issues/25" "$(lbi 25 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'a stray tab')" \
   "repos/acme/logbook/issues/26" "$(lbi 26 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'a stray comma')"
intake acme/logbook:25:bug:self:t25 acme/logbook:26:bug:self:t26
T7=$((t0 + 60 * D)); sample7 "$T7"
cls7 "$T7" classify > "$T/out" 2>&1
check "$(verd key pass would | grep -E '#2[56] ' | tr '\n' '|')" "acme/logbook#25 1 lay|acme/logbook#26 1 lay|" "two rung-1 bugs, a first lay each"
fx "repos/acme/logbook/issues/26" "$(lbi 26 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'a stray comma, twice')"
echo 'acme/logbook/issues/25/labels' > "$T/gh.wlost"
sample7 "$((T7 + D + 60))"; cls7 "$((T7 + D + 60))" classify > "$T/out" 2>&1
check "$(verd key pass takeable laid | grep -E '#2[56] ' | tr '\n' '|')" "acme/logbook#25 2 True True|acme/logbook#26 1 - False|" \
  "#25's label POST failing after it landed: read back, laid; #26 edited with no intake row since its first lay: pass 1 again, never takeable on one judgement of its new body"
check "$(python3 -c 'import json,sys; c=json.load(open(sys.argv[1]))["cand"]["acme/logbook#25"]; print(c["state"], c["by"])' "$T/logs/classify-state.json")" "labelled desk" "…kept as the desk's own label, for ops land and for a take-back"
rm -f "$T/gh.wlost"

echo "ops classify (S7's round 2): a label owed back on an issue closed since: taken back all the same"
python3 -c 'import json,sys; p=sys.argv[1]; s=json.load(open(p)); s["cand"]["acme/logbook#27"]={"row": {"repo": "acme/logbook", "number": 27}, "slug": "acme/logbook", "target": "alpha", "state": "unlabel", "by": "desk", "ts": 1}; json.dump(s, open(p, "w"))' "$T/logs/classify-state.json"
cls7 "$((T7 + D + 120))" classify > "$T/out" 2>&1
check "$(wr | grep 'issues/27') $(python3 -c 'import json,sys; print("acme/logbook#27" in json.load(open(sys.argv[1]))["cand"])' "$T/logs/classify-state.json")" "DELETE repos/acme/logbook/issues/27/labels/ops%3Atakeable - False" \
  "an issue no longer open in the intake, its label owed back: the DELETE made all the same, then forgotten (a reopen, unchanged, is never judged again)"

echo "ops land (S7's round 2): a pull request of the topic made before the label is an earlier bug's"
OLD70="$(export PRJ_AT="$(isoat "$((t0 + 10 * D))")"; prj 70 claude/h/2026-11-01-bl-bug-21-old acme/alpha closed 1 "$LANDED" "$MERGED")"
inject acme/logbook#21 21 "$((T7 + 2 * D))"
fx "repos/acme/logbook/issues/21" "$(lbi 21 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')" \
   "repos/acme/alpha/pulls?state=all&sort=created&direction=desc&per_page=100&page=1" "[$OLD70]" "repos/acme/alpha/pulls/70" "$OLD70"
cls7 "$((T7 + 2 * D + 100))" land > "$T/out" 2>&1
check "$(lev key event why | grep '#21 ' | grep -v comment | tr '\n' '|')" "acme/logbook#21 taken -|acme/logbook#21 waiting no pull request yet|" \
  "a merged PR on bl-bug-21 made 50 days before the label: never linked, so never a close on its proof"
NEW71="$(export PRJ_AT="$(isoat "$((T7 + 2 * D + 50))")"; prj 71 claude/h/2026-12-30-bl-bug-21-typo acme/alpha open 0)"
fx "repos/acme/alpha/pulls?state=all&sort=created&direction=desc&per_page=100&page=1" "[$NEW71, $OLD70]" "repos/acme/alpha/pulls/71" "$NEW71"
cls7 "$((T7 + 2 * D + 200))" land > "$T/out" 2>&1
check "$(lev key event pr | grep '#21 linked [0-9]')" "acme/logbook#21 linked 71" "…the one made after it: linked"

echo "ops land (S7's round 2): a write failing two passes is tried hourly, spent only two days on; a comment read back first"
inject acme/logbook#22 22 "$((T7 + 3 * D))"; inject acme/logbook#23 23 "$((T7 + 3 * D))"
fx "repos/acme/logbook/issues/22" "$(lbi 22 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')" \
   "repos/acme/logbook/issues/23" "$(lbi 23 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')"
printf '%s\n' logbook/issues/22/comments logbook/issues/23/comments > "$T/gh.wfail"
T8=$((T7 + 3 * D + 100))
cls7 "$T8" land > /dev/null 2>&1; cls7 "$((T8 + 600))" land > /dev/null 2>&1
cls7 "$((T8 + 1200))" land > "$T/out" 2>&1
check "$(wr | grep -c 'issues/2[23]/comments')" "0" "a comment whose write failed on two passes: not tried again within the hour"
echo logbook/issues/23/comments > "$T/gh.wfail"
cls7 "$((T8 + 600 + 3700))" land > "$T/out" 2>&1
check "$(wr | grep -c 'issues/22/comments') $(lev key event | grep -c '#22 spent')" "1 0" "…an hour on, tried again and landed: two failures are no end"
cls7 "$((T8 + 2 * D + 700))" land > "$T/out" 2>&1
check "$(wr | grep -c 'issues/23/comments') $(lev key event what | grep '#23 spent')" "0 acme/logbook#23 spent taken comment" "two days after its first failure: spent, one row, no write"
cls7 "$((T8 + 2 * D + 800))" digest --days 30 --json > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["land"].get("spent"))' "$T/out")" "1" "…which the digest counts"
python3 -c 'import json,sys; p=sys.argv[1]; s=json.load(open(p)); s["bugs"]["acme/logbook#22"]["done"].pop("taken comment"); json.dump(s, open(p, "w"))' "$T/logs/ops-land.json"
fx "repos/acme/logbook/issues/22/comments" '[{"body": "Taken: a fix run has this bug.\n\n<!-- ops-desk: acme/logbook#22 taken comment -->"}]'
cls7 "$((T8 + 2 * D + 900))" land > "$T/out" 2>&1
check "$(wr | grep -c 'issues/22/comments') $(lev key event readback | grep '#22 taken comment')" "0 acme/logbook#22 taken comment True" \
  "a pass that died after its comment, before its state was saved: the marker read back, never posted twice"
rm -f "$T/gh.wfail"

echo "ops land (S7's round 2): a bug gone with no attempt, labelled again since, is followed again"
inject acme/logbook#24 24 "$((T7 + 4 * D))"
fx "repos/acme/logbook/issues/24" "$(lbi 24 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'a typo')"
cls7 "$((T7 + 4 * D + 100))" land > "$T/out" 2>&1
check "$(lev key event | grep '#24 ')" "acme/logbook#24 gone" "neither label on it: gone"
fx "repos/acme/logbook/issues/24" "$(lbi 24 'L:2,2,xs,clear' acme-bot bug,ops:takeable alpha yes yes 'a typo')"
cls7 "$((T7 + 4 * D + 200))" land > "$T/out" 2>&1
check "$(lev key event | grep -c '#24 ')" "0" "…a label classify put before it went is no new one"
inject acme/logbook#24 24 "$((T7 + 4 * D + 150))"
cls7 "$((T7 + 4 * D + 300))" land > "$T/out" 2>&1
check "$(lev key event why | grep '#24 ')" "acme/logbook#24 waiting no pull request yet" "…one classify put after it: followed again"
check "$(python3 - "$C/lib" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import ops_land as L
cst = {"cand": {"k": {"state": "labelled", "slug": "a/b", "target": "t", "row": {"number": 1}, "verdict_ts": 500, "ts": 500}}}
out = []
for ended in ({"k": 100}, {"k": {"gone_at": 600}}, {"k": {"gone_at": 400}}):
    bugs = {}
    L.take_up(bugs, cst, 1000, ended)
    out.append(str("k" in bugs))
print(" ".join(out))
PY
)" "False False True" "a tombstone: an attempted bug never taken up again; one gone with no attempt only by a later label"

echo "ops land (S7's round 2): a close whose reply was lost is the desk's; a pass past its deadline"
python3 -c 'import json,sys; p=sys.argv[1]; s=json.load(open(p)); t=int(sys.argv[2])
s["bugs"]["acme/logbook#28"]={"slug": "acme/logbook", "number": 28, "repo": "acme/logbook", "target": "alpha", "state": "landed", "since": t, "taken_at": t, "pr": 50,
  "pr_url": "https://github.com/acme/alpha/pull/50", "branch": "x", "base": "main", "landed": sys.argv[3], "merged_at": t + 1000, "cost": 99,
  "done": {"taken comment": True, "pr label": True, "linked comment": True}}
json.dump(s, open(p, "w"))' "$T/logs/ops-land.json" "$((t0 + 3 * D))" "$LANDED"
fx "repos/acme/logbook/issues/28" "$(lbi 28 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')"
echo 'acme/logbook/issues/28' > "$T/gh.wlost"
cls7 "$((T7 + 5 * D))" land > "$T/out" 2>&1
check "$(wr | grep 'logbook/issues/28' | tr '\n' '|')" "POST repos/acme/logbook/issues/28/comments comment|PATCH repos/acme/logbook/issues/28 closed|" "proven: the comment, then the close, whose reply is lost"
cls7 "$((T7 + 5 * D + 100))" land > "$T/out" 2>&1
check "$(lev key event readback | grep '#28 ') $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["bugs"]["acme/logbook#28"]["state"])' "$T/logs/ops-land.json")" "acme/logbook#28 closed True closed" \
  "…the issue reads closed: the desk's close, never a person's (gone), so the reopen watch runs"
rm -f "$T/gh.wlost"
export OPS_LAND_DEADLINE=-1; cls7 "$((T7 + 5 * D + 200))" land > "$T/out" 2>&1; rc=$?; unset OPS_LAND_DEADLINE
check "$rc $(lev key | wc -l | tr -d ' ')" "0 0" "a pass past its deadline takes no further bug"
has "$(cat "$T/out")" "left for the next pass" "…saying how many it left"

echo "ops land (S7's round 3): ops:auto taken off with neither label back is a failed attempt, never taken up again"
T9=$((T7 + 6 * D))
inject acme/logbook#31 31 "$T9"
fx "repos/acme/logbook/issues/31" "$(lbi 31 'L:2,2,xs,clear' acme-bot bug,ops:auto alpha yes yes 'a typo')"
cls7 "$((T9 + 100))" land > "$T/out" 2>&1
check "$(lev key event | grep '#31 taken$')" "acme/logbook#31 taken" "taken"
fx "repos/acme/logbook/issues/31" "$(lbi 31 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'a typo')"
cls7 "$((T9 + 200))" land > "$T/out" 2>&1
check "$(lev key event why | grep -E '^acme/logbook#31 (failed|given|gone)' | tr '\n' '|')" "acme/logbook#31 failed ops:auto was taken off and ops:takeable not put back|" \
  "ops:auto off, ops:takeable not back: failed (one attempt), never given back nor gone as unattempted"
check "$(wr | grep -c 'logbook/issues/31/labels ops:failed')" "1" "…ops:failed put, so classify never labels it again"

echo "ops classify (S7's round 3): a desk label on an issue closed since is owed back; a repo the intake lost a pass keeps its candidates"
python3 -c 'import json,sys; p,t=sys.argv[1],int(sys.argv[2]); s=json.load(open(p))
s["cand"]={k: c for k, c in s["cand"].items() if c.get("row", {}).get("number") not in (4, 5, 21, 22, 23, 24, 31)}
s["cand"]["acme/logbook#32"]={"row": {"repo": "acme/logbook", "number": 32}, "slug": "acme/logbook", "target": "alpha", "state": "labelled", "by": "desk", "ts": t, "verdict_ts": t}
s["cand"]["zeta#3"]={"row": {"repo": "zeta", "number": 3, "kind": "bug"}, "slug": "acme/zeta", "target": "zeta", "ts": t, "sha": "x"}
s["cand"]["zeta#4"]={"row": {"repo": "zeta", "number": 4, "kind": "bug"}, "slug": "acme/zeta", "target": "zeta", "ts": t - 8 * 86400, "sha": "x"}
s["cand"]["zeta#5"]={"row": {"repo": "zeta", "number": 5, "kind": "bug"}, "slug": "acme/zeta", "target": "alpha", "state": "labelled", "by": "desk", "ts": t - 8 * 86400, "verdict_ts": t - 8 * 86400}
s["cand"]["acme/logbook#34"]={"row": {"repo": "acme/logbook", "number": 34}, "slug": "acme/logbook", "target": "nowhere", "state": "labelled", "by": "desk", "ts": t, "verdict_ts": t}
s["cand"]["acme/logbook#35"]={"row": {"repo": "acme/logbook", "number": 35}, "slug": "acme/logbook", "target": "secret", "state": "labelled", "by": "desk", "ts": t, "verdict_ts": t}
s["cand"]["acme/logbook#36"]={"row": {"repo": "acme/logbook", "number": 36}, "slug": "acme/logbook", "target": "beta", "state": "labelled", "by": "desk", "ts": t, "verdict_ts": t}
json.dump(s, open(p, "w"))' "$T/logs/classify-state.json" "$T9"
python3 -c 'import json,sys; p=sys.argv[1]; s=json.load(open(p)); o=s["repos"]["acme/logbook"].setdefault("open", {})
for n in (34, 35, 36): o[str(n)] = {"number": n, "kind": "bug"}
json.dump(s, open(p, "w"))' "$ST"
echo beta > "$(cfg_own regatta/guarded)"
cls7 "$((T9 + 300))" classify > "$T/out" 2>&1
rm -f "$(cfg_own regatta/guarded)"
check "$(wr | grep 'issues/32') $(python3 -c 'import json,sys; c=json.load(open(sys.argv[1]))["cand"]; print("acme/logbook#32" in c, "zeta#3" in c, "zeta#4" in c, c.get("zeta#5", {}).get("by"))' "$T/logs/classify-state.json")" \
  "DELETE repos/acme/logbook/issues/32/labels/ops%3Atakeable - False True False desk" \
  "a desk-labelled bug closed since: its label taken back, never left with nothing owning it; a repo missing from the intake state: its candidate kept, one past CAND_KEEP dropped, a desk-labelled one kept whatever its age, its by with it"
check "$(wr | grep -E 'issues/3[456]/' | sort | tr '\n' '|')" "DELETE repos/acme/logbook/issues/34/labels/ops%3Atakeable -|DELETE repos/acme/logbook/issues/35/labels/ops%3Atakeable -|DELETE repos/acme/logbook/issues/36/labels/ops%3Atakeable -|" \
  "a desk-labelled bug still open whose target left the registry, turned confidential or guarded since: its label taken back, with no intake row to say so (the landing review)"
python3 -c 'import json,sys; p=sys.argv[1]; s=json.load(open(p)); t=int(sys.argv[2])
s["cand"]["acme/logbook#37"]={"row": {"repo": "acme/logbook", "number": 37}, "slug": "acme/logbook", "target": "alpha", "state": "labelled", "by": "desk", "ts": t, "verdict_ts": t}
json.dump(s, open(p, "w"))' "$T/logs/classify-state.json" "$T9"
python3 -c 'import json,sys; p=sys.argv[1]; s=json.load(open(p)); s["repos"]["acme/logbook"]["open"]["37"]={"number": 37, "kind": "bug"}; json.dump(s, open(p, "w"))' "$ST"
mv "$T/repos.json" "$T/repos.away"
cls7 "$((T9 + 350))" classify > "$T/out" 2>&1
mv "$T/repos.away" "$T/repos.json"
check "$(wr | grep -c 'issues/37/') $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["cand"].get("acme/logbook#37", {}).get("state"))' "$T/logs/classify-state.json")" "0 labelled" \
  "…with no registry file for a pass, no label is taken back: an absent registry says nothing about a target"

echo "ops classify (S7's round 3): a candidate turned an alarm since is judged on the labels it carries now"
fx "repos/acme/logbook/issues/33" "$(lbi 33 'L:2,2,xs,clear' acme-bot bug alpha yes yes 'a stray dot')"
intake acme/logbook:33:bug:self:t33
sample7 "$((T9 + 400))"; cls7 "$((T9 + 400))" classify > "$T/out" 2>&1
check "$(verd key pass would | grep '#33 ')" "acme/logbook#33 1 lay" "a rung-1 bug, a first lay"
fx "repos/acme/logbook/issues/33" "$(lbi 33 'L:2,2,xs,clear' acme-bot bug,stall alpha yes yes 'a stray dot')"
sample7 "$((T9 + D + 500))"; cls7 "$((T9 + D + 500))" classify > "$T/out" 2>&1
check "$(verd key would | grep '#33 ') $(wr | grep -c 'issues/33') $(python3 -c 'import json,sys; print("acme/logbook#33" in json.load(open(sys.argv[1]))["cand"])' "$T/logs/classify-state.json")" \
  "acme/logbook#33 alarm 0 False" "a day on it carries stall: an alarm, never labelled takeable on its first row's kind, and no candidate"

echo "ops (S7): the nightly's parts as check.yml's matrix names them"
CY="$C/../../.github/workflows/check.yml"
if [ -f "$CY" ]; then
  check "$(python3 - "$CY" "$C/lib" <<'PY'
import re, sys
text = open(sys.argv[1]).read()
sys.path.insert(0, sys.argv[2])
import ops_land
parts = sorted(set(re.findall(r'"part":"([^"]+)"', text)))
known = sorted({p[len("check (nightly "):-1] for s in ops_land.PART_SHAPES for p in s if p.startswith("check (nightly ")})
print(parts == known, bool(re.search(r"^  nightly-linux:", text, re.M)), "format('check (nightly {0})', matrix.part)" in text)
PY
)" "True True True" "PART_SHAPES holds check.yml's matrix parts, its nightly-linux job and the parts' job name"
else
  echo "  skip the nightly's parts: no check.yml beside this module"
fi

echo "ops (S13): class table, outcome split (recovery vs disposition), overdraw closer, recurrence"
cat > "$T/s13_classes.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
from pathlib import Path
lib = Path(sys.argv[1])
sys.path.insert(0, str(lib))
import issue_classes
t = issue_classes.load_table()
# verify all writer shapes map accurately
assert issue_classes.classify_title("stall on h1: foo · S1 gone 2h", t)["id"] == "S1"
assert issue_classes.classify_title("stall on h1: foo · S3 ended at max lifetime", t)["id"] == "S3"
assert issue_classes.classify_title("stall on h1: foo · S5 launch stopped at G1", t)["id"] == "S5"
assert issue_classes.is_owner_class(issue_classes.classify_title("stall on h1: foo · S5 launch stopped at G1", t), "stall on h1: foo · S5 launch stopped at G1", t)
assert not issue_classes.is_owner_class(issue_classes.classify_title("stall on h1: foo · S5 launch stopped at G1r", t), "stall on h1: foo · S5 launch stopped at G1r", t)
assert issue_classes.classify_title("Overdraw: acct-a past its week bar, the week to 2026-10-10", t)["id"] == "overdraw"
assert issue_classes.classify_title("Lend lift: acct-a lent past its lend bar, the week to 2026-10-10", t)["id"] == "overdraw"
assert issue_classes.classify_title("helloworld nightly: acme/pub held", t)["id"] == "nightly"
assert issue_classes.classify_close({"title": "stall on h1: x · S3 max", "body": ""}, [{"body": "Cleared on h1: resolved."}]) == ("recovery", "S3", "cleared")
assert issue_classes.classify_close({"title": "stall on h1: x · S1 gone", "body": ""}, [{"body": "Cleared by tidy on h1: claude/x landed (abc)."}]) == ("recovery", "S1", "cleared")  # tidy's C9 close
assert issue_classes.classify_close({"title": "main check red: demo", "body": "x\n\nRecovered: url"}) == ("recovery", "main_check", "recovered")
assert issue_classes.classify_close({"title": "main check red: demo", "body": "x\n\nNo longer read: demo left helm's poll."}) == ("disposition", "main_check", "no")
assert issue_classes.classify_close({"title": "CI budget: cci past its week share", "body": ""}, [{"body": "Superseded by #42."}]) == ("disposition", "budget", "superseded")
assert issue_classes.classify_close({"title": "stall on h1: x · S1 gone", "body": "", "state_reason": "not_planned"}, []) == ("disposition", "S1", "not_planned")
assert issue_classes.classify_close({"title": "stall on h1: x · S1 gone", "body": ""}, []) == ("disposition", "S1", "person")
assert issue_classes.classify_close({"title": "Queue: repo/branch ended with nothing run", "body": ""}, [{"body": "Closed by the queue's sweep on h1: merged."}]) == ("recovery", "queue", "closed")
assert issue_classes.classify_title("stall on host1: canary beat1 · start path dead (the canary fails)", t)["id"] == "canary"
assert issue_classes.recur_eligible("stall on host1: canary beat1 · start path dead (the canary fails)", [{"name": "stall"}], t)
assert issue_classes.recur_key("stall on host1: canary beat1 · start path dead (the canary fails)", t)[1] == "canary beat"
assert issue_classes.classify_title("stall on host1: start path dead in a guarded repo", t)["id"] == "stall_guarded"
assert issue_classes.classify_title("stall on host1: skipper won't start in a guarded repo", t)["id"] == "stall_guarded"
assert issue_classes.classify_title("stall on h1: unsure in a guarded repo", t)["id"] == "stall_guarded"
assert not issue_classes.recur_eligible("stall on host1: start path dead in a guarded repo", [{"name": "stall"}], t)
assert not issue_classes.recur_eligible("stall on host1: skipper won't start in a guarded repo", [{"name": "stall"}], t)
assert not issue_classes.recur_eligible("stall on h1: unsure in a guarded repo", [{"name": "stall"}], t)
# S22: should_mention and is_machine_issue share one table; unclassed titles and broken tables fail open to mentioning
for mt in ("stall on h1: foo · S1 gone 2h", "stall on h1: foo · S3 ended", "stall on h1: foo · S5 launch stopped at G1r",
           "stall on host1: canary beat1 · start path dead", "Queue: fleet:demo--fix ended (queue-ended)",
           "stall on h\u200b1: foo · S2 cap wait"):
    assert not issue_classes.should_mention(mt, t), mt
    assert issue_classes.is_machine_issue(mt, [{"name": "stall"}], t) is not None, mt
assert issue_classes.is_machine_issue("stall on host1: start path dead", [{"name": "bug"}], t) is None
for ot in ("stall on h1: foo · S6 waits", "stall on h1: foo · S7 ready", "stall on h1: foo · S5 launch stopped at G1",
           "stall on host1: S1 in a guarded repo", "r1/q1 on h1: docs/d.md#D1 unanswered",
           "main check red: demo", "helloworld nightly: acme/pub held", "CI budget: cci", "Overdraw: acct-a",
           "Checkout stale: demo on h1: diverged [abc123]"):
    assert issue_classes.should_mention(ot, t), ot
    assert issue_classes.is_machine_issue(ot, [{"name": "stall"}], t) is None, ot
assert issue_classes.should_mention("stall on h1: foo · S1 gone 2h", {"classes": None})
unowned = dict(t, classes=tuple({k: v for k, v in c.items() if k != "whose"} for c in t["classes"]))
assert issue_classes.should_mention("stall on h1: foo · S1 gone 2h", unowned)
assert issue_classes.is_machine_issue("stall on h1: foo · S1 gone 2h", (), unowned) is None
assert issue_classes.recur_key("stall on h1: ping @team · S1 gone 2h", t) == issue_classes.recur_key("stall on h1: ping @\u200bteam · S1 gone 2h", t)
assert issue_classes.classify_close({"title": "stall on h1: x · S1 gone", "body": ""},
    [{"createdAt": "2026-11-01T10:00:00Z", "body": "The class moved: temp."},
     {"createdAt": "2026-11-02T10:00:00Z", "body": "Cleared on h1: fixed."}]) == ("recovery", "S1", "cleared")
assert issue_classes.classify_close({"title": "stall on h1: x · S1 gone", "body": ""},
    [{"created_at": "2026-11-01T10:00:00Z", "body": "The class moved: temp."},
     {"created_at": "2026-11-01T10:00:00Z", "body": "Cleared on h1: fixed."}]) == ("recovery", "S1", "cleared")
assert issue_classes.hint_from_comments("S1",
    [{"createdAt": "2026-11-01T10:00:00Z", "body": "The class moved: temp."},
     {"createdAt": "2026-11-01T10:00:00Z", "body": "Cleared on h1: fixed."}]) == ["recovery", "cleared"]
print("ok")
PY
check "$(python3 "$T/s13_classes.py" "$C/lib")" "ok" "issue_classes: shared table classifies shapes and separates recovery from disposition"
cat > "$T/s13_retire.py" <<'PY'
import sys, types
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import ops_s13
def ask(status, data, why):
    return types.SimpleNamespace(gh_api=lambda *a, **k: (status, data, why))
assert ops_s13._bug_still_open(ask(404, None, "HTTP Error 404"), "acme/logbook", 7) == ("closed", None)
assert ops_s13._bug_still_open(ask(0, None, "gh: Not Found (HTTP 404)"), "acme/logbook", 7) == ("closed", None)
assert ops_s13._bug_still_open(ask(0, None, "gh: HTTP 502"), "acme/logbook", 7) == (None, None)
assert ops_s13._bug_still_open(ask(200, {"state": "open"}, None), "acme/logbook", 7) == ("open", None)
print("ok")
PY
check "$(python3 "$T/s13_retire.py" "$C/lib")" "ok" "recurring bug deleted or moved (404/410) reads closed on both gh roads (status, or helm ask's why)"
PRB="$C/../../docs/issue-loop-2026-11-21/probes"
if [ -f "$PRB/logbook_census.py" ] && [ -f "$PRB/recurrence.py" ]; then
  cat > "$T/s13_issues.json" <<'JSON'
[{"number": 1, "title": "stall on h1: step-a · S1 gone 2h", "labels": [{"name": "stall"}], "state": "CLOSED", "createdAt": "2026-11-01T10:00:00Z", "closedAt": "2026-11-01T11:00:00Z", "updatedAt": "2026-11-01T11:00:00Z", "comments": [{"body": "Cleared on h1: done."}], "author": {"login": "bot"}},
 {"number": 2, "title": "main check red: demo", "labels": [{"name": "bug"}], "state": "CLOSED", "createdAt": "2026-11-02T10:00:00Z", "closedAt": "2026-11-02T12:00:00Z", "updatedAt": "2026-11-02T12:00:00Z", "comments": [], "author": {"login": "bot"}, "body": "x\n\nNo longer read: demo left helm's poll."},
 {"number": 3, "title": "stall on h2: step-a · S1 gone 5m", "labels": [{"name": "stall"}], "state": "OPEN", "createdAt": "2026-11-03T10:00:00Z", "closedAt": null, "updatedAt": "2026-11-03T10:00:00Z", "comments": [], "author": {"login": "bot"}},
 {"number": 4, "title": "stall on h3: step-a · S1 gone 8m", "labels": [{"name": "stall"}], "state": "OPEN", "createdAt": "2026-11-04T10:00:00Z", "closedAt": null, "updatedAt": "2026-11-04T10:00:00Z", "comments": [], "author": {"login": "bot"}}]
JSON
  check "$(python3 "$PRB/logbook_census.py" "$T/s13_issues.json" --now 2026-11-05T00:00:00Z | tail -1)" \
    "closed outcomes: 1 recovery, 1 disposition" "census script reads shared table and counts recovery vs disposition"
  check "$(python3 "$PRB/logbook_census.py" "$T/s13_issues.json" --now 2026-11-05T00:00:00Z | grep '^whose:')" \
    "whose: the owner's classes 0 (0.0 a day), a machine's road 3 (1.0 a day), bugs (no mention) 1" \
    "census script excludes bug-labelled main_check from mine so rest stays accurate"
  check "$(python3 "$PRB/recurrence.py" "$T/s13_issues.json" | tail -1 | grep -o '1 recurring bugs filed')" \
    "1 recurring bugs filed" "recurrence script reads shared table cleanly"
else
  echo "  skip probe scripts: no docs/issue-loop-2026-11-21/probes beside this module"
fi

# Stateful fake ask gh API for overdraw closer & recurrence tests
cat > "$T/s13gh" <<'PY'
#!/usr/bin/env python3
import json, os, re, sys, urllib.parse
T = os.environ["OPS_T"]
sf = os.path.join(T, "s13_gh.json")
cf = os.path.join(T, "s13_gh.log")
st = json.load(open(sf)) if os.path.exists(sf) else {"next": 100, "issues": [], "comments": {}}
args = sys.argv[1:]
method = "GET"
path = ""
payload = None
i = 0
while i < len(args):
    a = args[i]
    if a == "--method": method = args[i + 1]; i += 2; continue
    if a == "--input": payload = json.loads(sys.stdin.read()); i += 2; continue
    if a.startswith("/"): path = a
    i += 1
with open(cf, "a") as f:
    f.write(json.dumps({"method": method, "path": path, "body": payload}) + "\n")
u = urllib.parse.urlparse(path)
qs = urllib.parse.parse_qs(u.query)
p = u.path
if method == "GET" and p.endswith("/issues"):
    state = (qs.get("state") or ["open"])[0]
    labels = set((qs.get("labels") or [""])[0].split(",")) - {""}
    res = []
    for it in st["issues"]:
        if state != "all" and it.get("state") != state: continue
        it_labs = {l["name"] for l in it.get("labels") or []}
        if labels and not (labels & it_labs): continue
        res.append(it)
    print(json.dumps(res))
elif method == "GET" and re.search(r"/issues/\d+$", p):
    num = int(p.rsplit("/", 1)[1])
    it = next((x for x in st["issues"] if x["number"] == num), None)
    if not it: sys.exit(1)
    print(json.dumps(it))
elif method == "GET" and re.search(r"/issues/\d+/comments$", p):
    num = p.rsplit("/", 2)[1]
    print(json.dumps(st["comments"].get(num, [])))
elif method == "POST" and p.endswith("/issues") and os.environ.get("S13GH_FAIL_POST"):
    print("HTTP 403: refused", file=sys.stderr); sys.exit(1)
elif method == "POST" and p.endswith("/issues"):
    num = st["next"]; st["next"] += 1
    it = {"number": num, "state": "open", "title": payload["title"], "body": payload["body"],
          "labels": [{"name": x} for x in payload.get("labels") or []], "html_url": "https://github.com/acme/logbook/issues/%d" % num}
    st["issues"].append(it)
    json.dump(st, open(sf, "w"))
    print(json.dumps(it))
elif method == "POST" and re.search(r"/issues/\d+/comments$", p):
    num = p.rsplit("/", 2)[1]
    cid = st["next"]; st["next"] += 1
    st["comments"].setdefault(num, []).append({"id": cid, "body": payload["body"]})
    json.dump(st, open(sf, "w"))
    print(json.dumps({"id": cid}))
elif method == "PATCH" and re.search(r"/issues/\d+$", p):
    num = int(p.rsplit("/", 1)[1])
    it = next((x for x in st["issues"] if x["number"] == num), None)
    if not it: sys.exit(1)
    it.update(payload)
    json.dump(st, open(sf, "w"))
    print(json.dumps(it))
else:
    print("{}")
PY
chmod +x "$T/s13gh"
ln -sf "$C/../helm/bin/ask" "$TL/ask"
export ASK_GH_API="$T/s13gh"
rm -f "$T/s13_gh.json" "$T/s13_gh.log" "$T/logs/ci-budget-alarms.json" "$T/logs/drain.jsonl"

# 1) Overdraw closer proof test (sampled > reset_at vs stale rolled cache)
python3 -c 'import json,sys
json.dump({"next": 50, "comments": {}, "issues": [
  {"number": 49, "state": "open", "created_at": "2026-10-08T10:00:00Z",
   "title": "Overdraw: acct-a past its week bar, the week to 2026-10-10",
   "labels": [{"name": "overdraw"}, {"name": "budget"}], "body": "overdrawn"},
  {"number": 48, "state": "open", "created_at": "2026-10-08T11:00:00Z",
   "title": "Lend lift: acct-a lent past its lend bar, the week to 2026-10-10",
   "labels": [{"name": "overdraw"}, {"name": "budget"}], "body": "lent (account-drain S4)"}
]}, open(sys.argv[1], "w"))' "$T/s13_gh.json"
echo '[{"label": "acct-a", "eligible": true, "sampled": 1791630000, "limits": {"seven_day": 0, "rolled_from": {"seven_day": {"percent": 85, "resets": 1791633600}}}}]' > "$T/s13_acct.json"
stub account 'cat '"$T"'/s13_acct.json'
smp sample > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["issues"][0]["state"])' "$T/s13_gh.json")" "open" \
  "overdraw closer: stale rolled() cache (sampled <= reset_at) keeps issue open (sampled trap)"
echo '[{"label": "acct-a", "eligible": true, "sampled": 1791640000, "limits": {"seven_day": 2, "seven_day_resets": 1792238400}}]' > "$T/s13_acct.json"
smp sample > "$T/out" 2>&1
has "$(cat "$T/out")" "overdraw acct-a: issue #49 closed on week reset" "overdraw closer: fresh sensor reading past week reset closes issue"
has "$(cat "$T/out")" "overdraw acct-a: issue #48 closed on week reset" "…and a loan's issue (Lend lift: …) the same (account-drain S4)"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["issues"][0]["state"], "Cleared:" in d["comments"]["49"][0]["body"])' "$T/s13_gh.json")" \
  "closed True" "…closed on GitHub with Cleared comment"
n_before=$(wc -l < "$T/s13_gh.log" | tr -d ' ')
smp sample > "$T/out" 2>&1
check "$(wc -l < "$T/s13_gh.log" | tr -d ' ')" "$((n_before + 1))" "…next sample is idempotent (1 GET, 0 writes)"

# 2) Recurrence in desk (3rd opening files 1 quiet recurring bug; 4th comments; exclusions honored) + outcome split in intake/digest
rm -f "$T/logs/intake-state.json" "$T/logs/intake.jsonl" "$T/logs/ops-recur.json" "$T/logs/ops-recur.jsonl" "$AF" "$T/s13_gh.log"
rm -f "$T/logs/ops-land.json" "$T/logs/ops-land.jsonl" "$T/logs/classify-state.json"
# Pass 1: bootstrap logbook intake with empty open issues
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot", "repos": {"alpha": {"github": "acme/alpha"}}, "scopes": {"lab": {"repos": ["alpha"]}}}
EOF
ghans '{"repos/acme/alpha/issues": [0, []], "repos/acme/logbook/issues?state=open": [0, []], "repos/acme/logbook/issues?sort=updated&direction=desc": [0, [{"id": 1, "number": 1, "state": "open", "updated_at": "2026-10-01T00:00:00Z"}]], "repos/acme/logbook/issues/comments": [0, []]}'
ing > /dev/null 2>&1
# Pass 2: unarmed, 3 openings of S1 key across hosts -> records would, files nothing
ghans '{
 "repos/acme/alpha/": [0, []],
 "repos/acme/logbook/issues/comments": [0, []],
 "repos/acme/logbook/issues?state=all": [0, [
   {"id": 601, "number": 61, "state": "open", "title": "stall on h1: step-x 1234abcd · S1 gone 2h", "created_at": "2026-10-02T10:00:00Z", "updated_at": "2026-10-04T10:00:00Z", "html_url": "https://github.com/acme/logbook/issues/61", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "a"},
   {"id": 602, "number": 62, "state": "open", "title": "stall on h2: step-x deadbeef · S1 gone 15m", "created_at": "2026-10-03T10:00:00Z", "updated_at": "2026-10-04T10:00:00Z", "html_url": "https://github.com/acme/logbook/issues/62", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "b"},
   {"id": 603, "number": 63, "state": "open", "title": "stall on h3: step-x 9999aaaa · S1 gone 30m", "created_at": "2026-10-04T10:00:00Z", "updated_at": "2026-10-04T10:00:00Z", "html_url": "https://github.com/acme/logbook/issues/63", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "c"},
   {"id": 604, "number": 64, "state": "open", "title": "stall on h1: land-y · S5 launch stopped at G1r", "created_at": "2026-10-02T10:00:00Z", "updated_at": "2026-10-04T10:00:00Z", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "d"},
   {"id": 605, "number": 65, "state": "open", "title": "stall on h2: land-y · S5 launch stopped at G1r", "created_at": "2026-10-03T10:00:00Z", "updated_at": "2026-10-04T10:00:00Z", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "e"},
   {"id": 606, "number": 66, "state": "open", "title": "stall on h3: land-y · S5 launch stopped at G1r", "created_at": "2026-10-04T10:00:00Z", "updated_at": "2026-10-04T10:00:00Z", "html_url": "https://github.com/acme/logbook/issues/66", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "f"},
   {"id": 607, "number": 67, "state": "open", "title": "stall on h1: wait-z · S6 waiting on owner", "created_at": "2026-10-02T10:00:00Z", "updated_at": "2026-10-04T10:00:00Z", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "g"},
   {"id": 608, "number": 68, "state": "open", "title": "stall on h2: wait-z · S6 waiting on owner", "created_at": "2026-10-03T10:00:00Z", "updated_at": "2026-10-04T10:00:00Z", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "h"},
   {"id": 609, "number": 69, "state": "open", "title": "stall on h3: wait-z · S6 waiting on owner", "created_at": "2026-10-04T10:00:00Z", "updated_at": "2026-10-04T10:00:00Z", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "i"}
 ]]}'
: > "$T/s13_gh.log"
T_S13=$(python3 -c 'import datetime; print(int(datetime.datetime(2026,10,4,12,0,tzinfo=datetime.timezone.utc).timestamp()))')
OPS_NOW="$T_S13" cls ingest > "$T/out" 2>&1
check "$(wc -l < "$T/s13_gh.log" | tr -d ' ')" "0" "unarmed desk: recurrence logs would, writes nothing to GitHub"
has "$(cat "$T/out")" "ops recur: would file for S1" "…names S1 would file"
check "$(python3 -c 'import json,sys; print(sum(len(e.get("queue") or []) for e in json.load(open(sys.argv[1]))["keys"].values()))' "$T/logs/ops-recur.json")" "0" \
  "…and queues nothing: arming later posts no backlog of a stale week"
# Arm desk: the next opening judges its own week and files quietly (no mention, labels bug+recurring), ignores S5 landings & S6 owner class
(unset LIGHTHOUSE_DESK; cls arm) > /dev/null 2>&1
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/logbook/issues/comments": [0, []],
 "repos/acme/logbook/issues?state=all": [0, [
   {"id": 600, "number": 60, "state": "open", "title": "stall on h5: step-x 5555eeee · S1 gone 1h", "created_at": "2026-10-04T11:00:00Z", "updated_at": "2026-10-04T11:00:00Z", "html_url": "https://github.com/acme/logbook/issues/60", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "k"}
 ]]}'
OPS_NOW="$T_S13" cls ingest > "$T/out" 2>&1
check "$(python3 -c 'import json,sys
st=json.load(open(sys.argv[1]))
bugs=[i for i in st["issues"] if i["number"] >= 50]
b=bugs[0]
print(len(bugs), b["title"], sorted(l["name"] for l in b["labels"]), "@Acme-Owner" in b["body"], "<!-- regatta-op: recur-" in b["body"])' "$T/s13_gh.json")" \
  "1 Recurring S1: step-x ['bug', 'recurring'] False True" \
  "armed desk: the first armed S1 opening, three before it in the week, files ONE quiet bug with labels bug+recurring, op marker, no @mention; S5/S6 excluded"
BUG_NUM=$(python3 -c 'import json,sys; print([i["number"] for i in json.load(open(sys.argv[1]))["issues"] if i["number"]>=50][0])' "$T/s13_gh.json")
# Pass 3: 4th opening comments on open recurring bug & files NOTHING new; also ingest closed issues (recovery vs disposition)
ghans '{
 "repos/acme/alpha/": [0, []],
 "repos/acme/logbook/issues?state=all": [0, [
   {"id": 610, "number": 70, "state": "open", "title": "stall on h4: step-x ffff1111 · S1 gone 1h", "created_at": "2026-10-05T10:00:00Z", "updated_at": "2026-10-05T10:00:00Z", "html_url": "https://github.com/acme/logbook/issues/70", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "j"},
   {"id": 601, "number": 61, "state": "closed", "title": "stall on h1: step-x 1234abcd · S1 gone 2h", "created_at": "2026-10-02T10:00:00Z", "updated_at": "2026-10-05T10:00:00Z", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "a"},
   {"id": 604, "number": 64, "state": "closed", "title": "stall on h1: land-y · S5 launch stopped at G1r", "created_at": "2026-10-02T10:00:00Z", "updated_at": "2026-10-05T10:00:00Z", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "d"}
 ]],
 "repos/acme/logbook/issues/comments": [0, [
   {"id": 801, "issue_url": "https://api.github.com/repos/acme/logbook/issues/61", "html_url": "u1", "created_at": "2026-10-05T09:59:00Z", "updated_at": "2026-10-05T09:59:00Z", "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "Cleared on h1: retry started."}
 ]]}'
OPS_NOW="$((T_S13 + 86400))" cls ingest > "$T/out" 2>&1
check "$(python3 -c 'import json,sys
st=json.load(open(sys.argv[1]))
bugs=[i for i in st["issues"] if i["number"] >= 50]
cs=st["comments"].get(sys.argv[2], [])
print(len(bugs), len(cs), "#70" in cs[0]["body"], "@Acme-Owner" in cs[0]["body"])' "$T/s13_gh.json" "$BUG_NUM")" \
  "1 1 True False" "4th opening comments quietly on open recurring bug #${BUG_NUM} and files nothing new"
OPS_NOW="$((T_S13 + 86400))" cls digest --days 30 --json > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["outcomes"]["recovery"], d["outcomes"]["disposition"], d["recur"]["filed"], d["recur"]["commented"])' "$T/out")" \
  "1 1 1 1" "digest records recoveries and dispositions apart and counts recurring bugs filed vs commented"
# Findings 1, 5, 6, 9, 10: multi-pass close comment, unique op on repeated reopenings, retired closed recurring bug + short-lived closed opening, case-insensitive slug
# Finding 9: comment arrives while #62 is still open; #62 closes in the next pass with empty comments -> still recovery
ghans '{
 "repos/acme/alpha/": [0, []],
 "repos/acme/logbook/issues?state=all": [0, []],
 "repos/acme/logbook/issues/comments": [0, [
   {"id": 802, "issue_url": "https://api.github.com/repos/acme/logbook/issues/62", "html_url": "u2", "created_at": "2026-10-05T11:00:00Z", "updated_at": "2026-10-05T11:00:00Z", "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "Cleared on h2: retry worked."}
 ]]}'
OPS_NOW="$((T_S13 + 90000))" cls ingest > /dev/null 2>&1
n0=$(wc -l < "$T/logs/intake.jsonl" | tr -d ' ')
# Finding 5: close #70 then reopen #70 at two distinct passes -> two distinct comments on BUG_NUM (unique op)
ghans '{
 "repos/acme/alpha/": [0, []],
 "repos/acme/logbook/issues/comments": [0, []],
 "repos/acme/logbook/issues?state=all": [0, [
   {"id": 602, "number": 62, "state": "closed", "title": "stall on h2: step-x deadbeef · S1 gone 15m", "created_at": "2026-10-03T10:00:00Z", "updated_at": "2026-10-05T12:00:00Z", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "b"},
   {"id": 610, "number": 70, "state": "closed", "title": "stall on h4: step-x ffff1111 · S1 gone 1h", "created_at": "2026-10-05T10:00:00Z", "updated_at": "2026-10-05T12:00:00Z", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "j"}
 ]]}'
OPS_NOW="$((T_S13 + 93600))" cls ingest > /dev/null 2>&1
check "$(tail -n +"$((n0 + 1))" "$T/logs/intake.jsonl" | python3 -c 'import json,sys; rows=[json.loads(l) for l in sys.stdin]; print([(r["number"], r.get("outcome"), r.get("close_reason")) for r in rows])')" \
  "[(62, 'recovery', 'cleared'), (70, 'disposition', 'person')]" "half-closed #62 keeps cached recovery hint across passes"
ghans '{
 "repos/acme/alpha/": [0, []], "repos/acme/logbook/issues/comments": [0, []],
 "repos/acme/logbook/issues?state=all": [0, [
   {"id": 610, "number": 70, "state": "open", "title": "stall on h4: step-x ffff1111 · S1 gone 1h", "created_at": "2026-10-05T10:00:00Z", "updated_at": "2026-10-05T13:00:00Z", "html_url": "https://github.com/acme/logbook/issues/70", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "j"}
 ]]}'
OPS_NOW="$((T_S13 + 97200))" cls ingest > /dev/null 2>&1
check "$(python3 -c 'import json,sys; st=json.load(open(sys.argv[1])); cs=st["comments"].get(sys.argv[2], []); print(len(cs), cs[0]["id"] != cs[1]["id"])' "$T/s13_gh.json" "$BUG_NUM")" \
  "2 True" "reopening #70 again posts a second comment (unique op includes episode timestamp)"
# Finding 6 + Finding 1 + Finding 10: close BUG_NUM remotely, flip logbook-repo casing, then 3 new openings (including 1 opened+closed between passes)
python3 -c 'import json,sys; p=sys.argv[1]; st=json.load(open(p))
for it in st["issues"]:
    if it["number"] == int(sys.argv[2]): it["state"] = "closed"; it["closed_at"] = "2026-10-06T00:00:00Z"
json.dump(st, open(p, "w"))' "$T/s13_gh.json" "$BUG_NUM"
cat > "$T/repos.json" <<'EOF'
{"machine_account": "acme-bot", "repos": {"alpha": {"github": "acme/alpha"}, "lb": {"github": "acme/logbook"}}, "scopes": {"lab": {"repos": ["alpha", "lb"]}}}
EOF
printf '%s\n' AcMe/LoGbOoK > "$(cfg_own helm/logbook-repo)"
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/logbook/issues?state=open": [0, []], "repos/acme/logbook/issues?sort=updated&direction=desc": [0, [{"id": 1, "number": 1, "state": "open", "updated_at": "2026-10-01T00:00:00Z"}]], "repos/acme/logbook/issues/comments": [0, []]}'
OPS_NOW="$((T_S13 + 2 * 86400 - 60))" cls ingest > /dev/null 2>&1
ghans '{
 "repos/acme/alpha/": [0, []], "repos/acme/logbook/issues/comments": [0, []],
 "repos/acme/logbook/issues?state=all": [0, [
   {"id": 611, "number": 71, "state": "closed", "title": "stall on h1: step-x 1111abcd · S1 gone 5m", "created_at": "2026-10-06T01:00:00Z", "updated_at": "2026-10-06T02:00:00Z", "html_url": "https://github.com/acme/logbook/issues/71", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "x"},
   {"id": 612, "number": 72, "state": "open", "title": "stall on h2: step-x 2222abcd · S1 gone 5m", "created_at": "2026-10-06T03:00:00Z", "updated_at": "2026-10-06T03:00:00Z", "html_url": "https://github.com/acme/logbook/issues/72", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "y"},
   {"id": 613, "number": 73, "state": "open", "title": "stall on h3: step-x 3333abcd · S1 gone 5m", "created_at": "2026-10-06T04:00:00Z", "updated_at": "2026-10-06T04:00:00Z", "html_url": "https://github.com/acme/logbook/issues/73", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "z"}
 ]]}'
OPS_NOW="$((T_S13 + 2 * 86400))" cls ingest > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; st=json.load(open(sys.argv[1])); bugs=[i for i in st["issues"] if i["number"]>=50]; print(len(bugs), bugs[-1]["state"])' "$T/s13_gh.json")" \
  "2 open" "retired closed recurring bug + short-lived closed opening + case-insensitive logbook files a new recurring bug"
# Regression: unarmed openings queued as comments against an existing bug, then bug closes remotely, then armed flush with openings=[] files new bug
NEW_BUG=$(python3 -c 'import json,sys; print([i["number"] for i in json.load(open(sys.argv[1]))["issues"] if i["number"]>=50][-1])' "$T/s13_gh.json")
(unset LIGHTHOUSE_DESK; cls arm --off) > /dev/null 2>&1
ghans '{
 "repos/acme/alpha/": [0, []], "repos/acme/logbook/issues/comments": [0, []],
 "repos/acme/logbook/issues?state=all": [0, [
   {"id": 621, "number": 81, "state": "open", "title": "stall on h1: step-x 4444abcd · S1 gone 5m", "created_at": "2026-10-06T10:00:00Z", "updated_at": "2026-10-06T10:00:00Z", "html_url": "https://github.com/acme/logbook/issues/81", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "a"},
   {"id": 622, "number": 82, "state": "open", "title": "stall on h2: step-x 5555abcd · S1 gone 5m", "created_at": "2026-10-06T11:00:00Z", "updated_at": "2026-10-06T11:00:00Z", "html_url": "https://github.com/acme/logbook/issues/82", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "b"},
   {"id": 623, "number": 83, "state": "open", "title": "stall on h3: step-x 6666abcd · S1 gone 5m", "created_at": "2026-10-06T12:00:00Z", "updated_at": "2026-10-06T12:00:00Z", "html_url": "https://github.com/acme/logbook/issues/83", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "c"}
 ]]}'
OPS_NOW="$((T_S13 + 2 * 86400 + 3600))" cls ingest > /dev/null 2>&1
python3 -c 'import json,sys; p=sys.argv[1]; st=json.load(open(p))
for it in st["issues"]:
    if it["number"] == int(sys.argv[2]): it["state"] = "closed"; it["closed_at"] = "2026-10-06T09:00:00Z"
json.dump(st, open(p, "w"))' "$T/s13_gh.json" "$NEW_BUG"
(unset LIGHTHOUSE_DESK; cls arm) > /dev/null 2>&1
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/logbook/issues/comments": [0, []], "repos/acme/logbook/issues?state=all": [0, []]}'
OPS_NOW="$((T_S13 + 2 * 86400 + 3660))" cls ingest > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; st=json.load(open(sys.argv[1])); bugs=[i for i in st["issues"] if i["number"]>=50]; print(len(bugs), bugs[-1]["state"])' "$T/s13_gh.json")" \
  "2 closed" "unarmed openings queued nothing: arming with no new opening files and comments nothing"
# recur.lock held: the pass's openings wait on disk (the intake cursor moved past them), and the next pass files from them
python3 -c 'import fcntl,sys,time; f=open(sys.argv[1],"a"); fcntl.flock(f,fcntl.LOCK_EX); open(sys.argv[2],"w").close(); time.sleep(60)' "$T/logs/recur.lock" "$T/recur-held" &
HOLD=$!
for _ in $(seq 50); do [ -f "$T/recur-held" ] && break; sleep 0.1; done
ghans '{
 "repos/acme/alpha/": [0, []], "repos/acme/logbook/issues/comments": [0, []],
 "repos/acme/logbook/issues?state=all": [0, [
   {"id": 624, "number": 84, "state": "open", "title": "stall on h4: step-x 7777abcd · S1 gone 5m", "created_at": "2026-10-06T13:00:00Z", "updated_at": "2026-10-06T13:00:00Z", "html_url": "https://github.com/acme/logbook/issues/84", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "d"}
 ]]}'
OPS_NOW="$((T_S13 + 2 * 86400 + 7200))" cls ingest > "$T/out" 2>&1
kill "$HOLD" 2>/dev/null; wait "$HOLD" 2>/dev/null; rm -f "$T/recur-held"
check "$(grep -c 'its openings wait in ops-recur-pending.jsonl' "$T/out") $(grep -c '"number": 84' "$T/logs/ops-recur-pending.jsonl")" "1 1" \
  "recur.lock held: the opening waits in the pending file, never lost with the moved cursor"
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/logbook/issues/comments": [0, []], "repos/acme/logbook/issues?state=all": [0, []]}'
OPS_NOW="$((T_S13 + 2 * 86400 + 7260))" cls ingest > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; st=json.load(open(sys.argv[1])); bugs=[i for i in st["issues"] if i["number"]>=50]; print(len(bugs), bugs[-1]["state"])' "$T/s13_gh.json") $(ls "$T/logs" | grep -c 'ops-recur-pending')" \
  "3 open 0" "…the next pass drains it: the closed bug retired, a fourth opening since files a new one, the pending file gone"
# a filing GitHub refuses: one POST, the pass ends (never a loop holding recur.lock), the file kept for the next pass
ghans '{
 "repos/acme/alpha/": [0, []], "repos/acme/logbook/issues/comments": [0, []],
 "repos/acme/logbook/issues?state=all": [0, [
   {"id": 631, "number": 91, "state": "open", "title": "stall on h1: step-w 1111bbbb · S1 gone 5m", "created_at": "2026-10-06T14:00:00Z", "updated_at": "2026-10-06T14:00:00Z", "html_url": "https://github.com/acme/logbook/issues/91", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "a"},
   {"id": 632, "number": 92, "state": "open", "title": "stall on h2: step-w 2222bbbb · S1 gone 5m", "created_at": "2026-10-06T15:00:00Z", "updated_at": "2026-10-06T15:00:00Z", "html_url": "https://github.com/acme/logbook/issues/92", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "b"},
   {"id": 633, "number": 93, "state": "open", "title": "stall on h3: step-w 3333bbbb · S1 gone 5m", "created_at": "2026-10-06T16:00:00Z", "updated_at": "2026-10-06T16:00:00Z", "html_url": "https://github.com/acme/logbook/issues/93", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "c"}
 ]]}'
: > "$T/s13_gh.log"
S13GH_FAIL_POST=1 OPS_NOW="$((T_S13 + 2 * 86400 + 18000))" cls ingest > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; print(sum(1 for l in open(sys.argv[1]) if json.loads(l)["method"] == "POST" and json.loads(l)["path"].endswith("/issues")))' "$T/s13_gh.log") $(grep -c 'bug open failed' "$T/out") $(python3 -c 'import json,sys; print(sum(1 for e in json.load(open(sys.argv[1]))["keys"].values() for q in e.get("queue") or [] if q["kind"] == "file"))' "$T/logs/ops-recur.json")" \
  "1 1 1" "a refused filing: one POST, the pass ends, the file kept for the next pass"
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/logbook/issues/comments": [0, []], "repos/acme/logbook/issues?state=all": [0, []]}'
: > "$T/s13_gh.log"
OPS_NOW="$((T_S13 + 2 * 86400 + 18060))" cls ingest > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; st=json.load(open(sys.argv[1])); print([i["title"] for i in st["issues"] if i["number"]>=50][-1])' "$T/s13_gh.json") $(grep -c '"method": "POST"' "$T/s13_gh.log")" \
  "Recurring S1: step-w 1" "…the next pass looks its op up first, then files it once"
# a filing refused while armed, then the desk turned off: the unarmed pass drops the queue, so a re-arm weeks on posts no stale episode
ghans '{
 "repos/acme/alpha/": [0, []], "repos/acme/logbook/issues/comments": [0, []],
 "repos/acme/logbook/issues?state=all": [0, [
   {"id": 641, "number": 95, "state": "open", "title": "stall on h1: step-v 1111cccc · S1 gone 5m", "created_at": "2026-10-06T17:00:00Z", "updated_at": "2026-10-06T17:00:00Z", "html_url": "https://github.com/acme/logbook/issues/95", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "a"},
   {"id": 642, "number": 96, "state": "open", "title": "stall on h2: step-v 2222cccc · S1 gone 5m", "created_at": "2026-10-06T18:00:00Z", "updated_at": "2026-10-06T18:00:00Z", "html_url": "https://github.com/acme/logbook/issues/96", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "b"},
   {"id": 643, "number": 97, "state": "open", "title": "stall on h3: step-v 3333cccc · S1 gone 5m", "created_at": "2026-10-06T19:00:00Z", "updated_at": "2026-10-06T19:00:00Z", "html_url": "https://github.com/acme/logbook/issues/97", "labels": [{"name": "stall"}], "user": {"login": "acme-bot"}, "author_association": "OWNER", "body": "c"}
 ]]}'
S13GH_FAIL_POST=1 OPS_NOW="$((T_S13 + 2 * 86400 + 30000))" cls ingest > "$T/out" 2>&1
qfiles() { python3 -c 'import json,sys; print(sum(1 for e in json.load(open(sys.argv[1]))["keys"].values() for q in e.get("queue") or [] if q["kind"] == "file"))' "$T/logs/ops-recur.json"; }
check "$(grep -c 'bug open failed' "$T/out") $(qfiles)" "1 1" "a refused filing while armed: the file kept"
(unset LIGHTHOUSE_DESK; cls arm --off) > /dev/null 2>&1
ghans '{"repos/acme/alpha/": [0, []], "repos/acme/logbook/issues/comments": [0, []], "repos/acme/logbook/issues?state=all": [0, []]}'
OPS_NOW="$((T_S13 + 2 * 86400 + 30060))" cls ingest > "$T/out" 2>&1
check "$(qfiles)" "0" "…the desk turned off: the unarmed pass drops the queue (a re-arm posts no stale episode)"
printf '%s\n' acme/logbook > "$(cfg_own helm/logbook-repo)"
unset ASK_GH_API
rm -f "$TL/ask"

unset USAGE_DATA
rm -f "$(cfg_own helm/logbook-repo)" "$(cfg_own helm/mention)" "$AF"
rm -f "$OJ"
unset LIGHTHOUSE_OPS_GH

echo "install.sh --schedule: the job on the ops host only"
# a copy outside any git tree (the core beside it, as in a checkout): install.sh then runs the job from the copy, not from the main checkout, whose ops
# may predate this branch's sample verb (the plist runs the job's ops, so the job's ops answers the host rule)
mkdir -p "$T/modules" && cp -R "$C" "$T/modules/lighthouse" && ln -s "$C/../regatta" "$T/modules/regatta"; IN="$T/modules/lighthouse/install.sh"; LA="$T/LaunchAgents"
printf '#!/bin/sh\necho "$*" >> "%s"\nexit 0\n' "$T/lc.calls" > "$T/launchctl"; chmod +x "$T/launchctl"
sched() { env LIGHTHOUSE_LAUNCH_DIR="$LA" LIGHTHOUSE_LAUNCHCTL="$T/launchctl" LIGHTHOUSE_LABEL=test.ops sh "$IN" "$@"; }
echo other-host > "$(cfg_own lighthouse/ops-host)"
LIGHTHOUSE_UNAME=Darwin sched --schedule > "$T/out" 2>&1; check "$?" "1" "a host that is not the ops host: refused"
grep -q "not scheduling the desk's sampler — this host is $HOSTNAME_, not lighthouse/ops-host's other-host" "$T/out"; check "$?" "0" "…saying why"
check "$(test -e "$LA/test.ops.plist" && echo there || echo absent) $(test -e "$T/lc.calls" && echo called || echo untouched)" "absent untouched" "…no plist, launchctl untouched"
rm -f "$(cfg_own lighthouse/ops-host)"; LIGHTHOUSE_UNAME=Darwin sched --schedule > "$T/out" 2>&1
check "$? $(test -e "$LA/test.ops.plist" && echo there || echo absent)" "1 absent" "no lighthouse/ops-host: refused too"
echo "$HOSTNAME_" > "$(cfg_own lighthouse/ops-host)"
LIGHTHOUSE_UNAME=Darwin sched --schedule > "$T/out" 2>&1; check "$?" "0" "the ops host, a Mac: scheduled"
check "$(python3 -c 'import plistlib,sys; p=plistlib.load(open(sys.argv[1],"rb")); a=p["ProgramArguments"]; print(a[-2].endswith("modules/lighthouse/bin/ops"), a[-1], p["StartInterval"], p["EnvironmentVariables"]["LIGHTHOUSE_DESK"], p["EnvironmentVariables"]["REGATTA_CONFIG"] == sys.argv[2], p["StandardOutPath"].endswith("ops-sample.log"))' "$LA/test.ops.plist" "$REGATTA_CONFIG")" \
  "True sample 900 1 True True" "…the plist: ops sample every 900 s, LIGHTHOUSE_DESK=1, the config dir carried, logged to ops-sample.log"
check "$(grep -c "bootstrap gui/$(id -u) $LA/test.ops.plist" "$T/lc.calls")" "1" "…loaded with launchctl bootstrap"
HM="$HOME"; check "$(python3 -c 'import plistlib,sys; print(*(plistlib.load(open(p,"rb"))["EnvironmentVariables"]["PATH"].split(":")[-1] for p in sys.argv[1:]))' "$LA/test.ops.plist" "$LA/test.ops.ingest.plist")" \
  "$HM/.local/bin $HM/.local/bin" "…both PATHs end with the home's .local/bin, the native installer's home for claude"
check "$(python3 -c 'import plistlib,sys; p=plistlib.load(open(sys.argv[1],"rb")); a=p["ProgramArguments"]; print(a[-2].endswith("modules/lighthouse/bin/ops"), a[-1], p["StartInterval"], p["EnvironmentVariables"]["LIGHTHOUSE_DESK"], p["StandardOutPath"].endswith("ops-ingest.log"))' "$LA/test.ops.ingest.plist") $(grep -c "bootstrap gui/$(id -u) $LA/test.ops.ingest.plist" "$T/lc.calls")" \
  "True ingest 600 1 True 1" "the intake beside it (S4): ops ingest every 600 s, LIGHTHOUSE_DESK=1, its own log, loaded"
check "$(python3 -c 'import plistlib,sys; p=plistlib.load(open(sys.argv[1],"rb")); a=p["ProgramArguments"]; print(a[-2].endswith("modules/lighthouse/bin/ops"), a[-1], p["StartInterval"], p["EnvironmentVariables"]["LIGHTHOUSE_DESK"], p["StandardOutPath"].endswith("ops-overflow.log"))' "$LA/test.ops.overflow.plist") $(grep -c "bootstrap gui/$(id -u) $LA/test.ops.overflow.plist" "$T/lc.calls")" \
  "True overflow 60 1 True 1" "the overflow tick beside them: ops overflow every 60 s, LIGHTHOUSE_DESK=1, its own log, loaded"
check "$(python3 -c 'import plistlib,sys; p=plistlib.load(open(sys.argv[1],"rb")); a=p["ProgramArguments"]; print(a[-2].endswith("modules/lighthouse/bin/ops"), a[-1], p["StartInterval"], p["EnvironmentVariables"]["LIGHTHOUSE_DESK"], p["StandardOutPath"].endswith("ops-judge.log"))' "$LA/test.ops.judge.plist") $(grep -c "bootstrap gui/$(id -u) $LA/test.ops.judge.plist" "$T/lc.calls")" \
  "True judge 3600 1 True 1" "the weekly judge (issue-loop S28): ops judge every hour, LIGHTHOUSE_DESK=1, its own log, loaded"
cp "$T/repos.json" "$T/repos.keep-roles"; echo other-host > "$(cfg_own lighthouse/ops-host)"; sched --remove > /dev/null 2>&1
printf '{"repos": {}, "roles": {"desk": ["other-host", "%s"]}}\n' "$HOSTNAME_" > "$T/repos.json"
LIGHTHOUSE_UNAME=Darwin sched --schedule > "$T/out" 2>&1; check "$? $(test -e "$LA/test.ops.plist" && echo there || echo absent)" "0 there" "a standby of the role desk: loaded too, its starts tell them apart"
cp "$T/repos.keep-roles" "$T/repos.json"; echo "$HOSTNAME_" > "$(cfg_own lighthouse/ops-host)"
sched --remove > /dev/null 2>&1; check "$(test -e "$LA/test.ops.plist" && echo there || echo absent) $(test -e "$LA/test.ops.ingest.plist" && echo there || echo absent) $(test -e "$LA/test.ops.overflow.plist" && echo there || echo absent) $(test -e "$LA/test.ops.judge.plist" && echo there || echo absent)" "absent absent absent absent" "--remove: every plist gone"
# off a Mac (a yard node): the same plists, loaded by wharf-runs' systemd-launchctl beside the module, here a stand-in
mkdir -p "$T/modules/wharf-runs/bin"; printf '#!/bin/sh\necho "$*" >> "%s"\n[ "$1" != bootstrap ] || ! [ -e "%s" ]\n' "$T/sl.calls" "$T/sl.fails" > "$T/modules/wharf-runs/bin/systemd-launchctl"
chmod +x "$T/modules/wharf-runs/bin/systemd-launchctl"; : > "$T/lc.calls"
lsched() { env -u LIGHTHOUSE_LAUNCHCTL LIGHTHOUSE_UNAME=Linux LIGHTHOUSE_LAUNCH_DIR="$LA" LIGHTHOUSE_LABEL=test.ops PATH="$T:$PATH" sh "$IN" "$@"; }
lsched --schedule > "$T/out" 2>&1; check "$? $(ls "$LA" | LC_ALL=C sort | tr '\n' ' ')" "0 test.ops.ingest.plist test.ops.judge.plist test.ops.overflow.plist test.ops.plist " "Linux: the four jobs' plists written"
check "$(grep -c "^bootstrap gui/$(id -u) $LA/test.ops" "$T/sl.calls") $(wc -c < "$T/lc.calls" | tr -d ' ')" "4 0" "…each loaded by systemd-launchctl, launchctl never called"
grep -q ':/snap/bin:' "$LA/test.ops.overflow.plist"; check "$?" "0" "…the tick's PATH holds a node's snaps, where its gcloud may be"
lsched --check > "$T/out" 2>&1; check "$(grep -c 'loaded (test.ops' "$T/out")" "4" "…and --check asks it: loaded"
: > "$T/sl.fails"; lsched --schedule > "$T/out" 2>&1; check "$?" "1" "…a user manager that takes none: refused"
grep -q "systemd-launchctl did not load test.ops and test.ops.ingest and test.ops.judge and test.ops.overflow" "$T/out"; check "$?" "0" "…naming each"; rm "$T/sl.fails"
cp "$T/modules/wharf-runs/bin/systemd-launchctl" "$T/sl.keep"
for w in 'printf "\tstate = running\n"' '{ echo "systemctl did not answer" >&2; exit 113; }'; do
  printf '#!/bin/sh\necho "$*" >> "%s"\n[ "$1" != print ] || %s\n' "$T/sl.calls" "$w" > "$T/modules/wharf-runs/bin/systemd-launchctl"; : > "$T/sl.calls"
  lsched --schedule > "$T/out" 2>&1; echo "$? $(grep -c '^boot.*\(ingest\|judge\)' "$T/sl.calls") $(grep -c '^bootstrap' "$T/sl.calls") $(grep -c 'is running now\|left as it is: whether it runs now did not read' "$T/out")"
done > "$T/two"; check "$(tr '\n' '|' < "$T/two")" "0 0 2 2|1 0 2 2|" "…an intake or a judge running now, or not read, is neither unloaded nor loaded again; the other two are"
cp "$T/sl.keep" "$T/modules/wharf-runs/bin/systemd-launchctl"
: > "$T/sl.calls"; lsched --remove > "$T/out" 2>&1; check "$? $(ls "$LA" | wc -l | tr -d ' ') $(grep -c '^bootout' "$T/sl.calls")" "0 0 4" "…--remove unloads the four and deletes their plists"
echo other-host > "$(cfg_own lighthouse/ops-host)"; : > "$T/sl.calls"
lsched --schedule > "$T/out" 2>&1; check "$? $(ls "$LA" | wc -l | tr -d ' ') $(wc -c < "$T/sl.calls" | tr -d ' ')" "1 0 0" "…and the host rule holds there: refused, nothing written or loaded"
echo "$HOSTNAME_" > "$(cfg_own lighthouse/ops-host)"

echo "install.sh --schedule-judge-read (issue-loop S43): Mac reader job every 10 min with LIGHTHOUSE_JUDGE_READ=1 and Standard"
: > "$T/lc.calls"
LIGHTHOUSE_UNAME=Linux sched --schedule-judge-read > "$T/out" 2>&1; check "$? $(test -e "$LA/test.ops.judge-read.plist" && echo there || echo absent)" "1 absent" "Linux: --schedule-judge-read refused"
# old binary lacking --read flag: refused before writing plist
cp "$T/modules/lighthouse/bin/ops" "$T/ops.keep"
printf '#!/usr/bin/env python3\nimport sys\nprint("usage: ops judge [--dry-run] [--limit]")\n' > "$T/modules/lighthouse/bin/ops"
LIGHTHOUSE_UNAME=Darwin sched --schedule-judge-read > "$T/out" 2>&1; check "$? $(test -e "$LA/test.ops.judge-read.plist" && echo there || echo absent)" "1 absent" "old bin/ops without --read: refused"
mv "$T/ops.keep" "$T/modules/lighthouse/bin/ops"
# print error before any plist exists: refused without creating a plist on disk
cp "$T/launchctl" "$T/lc.keep"
printf '#!/bin/sh\necho "$*" >> "%s"\nif [ "$1" = print ]; then echo "launchctl: domain error" >&2; exit 1; fi\nexit 0\n' "$T/lc.calls" > "$T/launchctl"
LIGHTHOUSE_UNAME=Darwin sched --schedule-judge-read > "$T/out" 2>&1; check "$? $(test -e "$LA/test.ops.judge-read.plist" && echo there || echo absent)" "1 absent" "…print error leaves no unloaded plist on disk"
mv "$T/lc.keep" "$T/launchctl"
LIGHTHOUSE_UNAME=Darwin sched --schedule-judge-read > "$T/out" 2>&1; check "$?" "0" "Mac: --schedule-judge-read scheduled"
check "$(python3 -c 'import plistlib,sys; p=plistlib.load(open(sys.argv[1],"rb")); a=p["ProgramArguments"]; e=p["EnvironmentVariables"]; print(a[-3].endswith("modules/lighthouse/bin/ops"), a[-2:], p["StartInterval"], "LIGHTHOUSE_DESK" in e, e.get("LIGHTHOUSE_JUDGE_READ"), p.get("ProcessType"), p["StandardOutPath"].endswith("ops-judge-read.log"))' "$LA/test.ops.judge-read.plist") $(grep -c "bootstrap gui/$(id -u) $LA/test.ops.judge-read.plist" "$T/lc.calls")" \
  "True ['judge', '--read'] 600 False 1 Standard True 1" "…plist runs ops judge --read every 10 min with LIGHTHOUSE_JUDGE_READ=1, ProcessType=Standard, no LIGHTHOUSE_DESK, logged to ops-judge-read.log"
LIGHTHOUSE_UNAME=Darwin sched --check > "$T/out" 2>&1; grep -q "judge-read: loaded (test.ops.judge-read, every 10 min)" "$T/out"; check "$?" "0" "…--check on Darwin reports judge-read loaded every 10 min"
# launchctl refuses the new job: said by name, exit 1
cp "$T/launchctl" "$T/lc.keep"
printf '#!/bin/sh\necho "$*" >> "%s"\n[ "$1" != bootstrap ] || exit 5\nexit 0\n' "$T/lc.calls" > "$T/launchctl"
LIGHTHOUSE_UNAME=Darwin sched --schedule-judge-read > "$T/out" 2>&1; check "$? $(grep -c 'did not load test.ops.judge-read' "$T/out") $(grep -c 'scheduled test.ops.judge-read' "$T/out")" "1 1 0" "…a job launchctl refuses is named as not loaded"
mv "$T/lc.keep" "$T/launchctl"
# running job: left as loaded and existing plist not overwritten
cp "$T/launchctl" "$T/lc.keep"
printf 'SENTINEL-PLIST\n' > "$LA/test.ops.judge-read.plist"
printf '#!/bin/sh\necho "$*" >> "%s"\n[ "$1" != print ] || printf "\\tstate = running\\n"\nexit 0\n' "$T/lc.calls" > "$T/launchctl"
: > "$T/lc.calls"
LIGHTHOUSE_UNAME=Darwin sched --schedule-judge-read > "$T/out" 2>&1; check "$? $(grep -c '^boot' "$T/lc.calls") $(grep -c 'is running now' "$T/out") $(cat "$LA/test.ops.judge-read.plist")" "0 0 1 SENTINEL-PLIST" "…a running judge-read is neither unloaded nor reloaded, nor its plist overwritten"
mv "$T/lc.keep" "$T/launchctl"
: > "$T/lc.calls"
LIGHTHOUSE_UNAME=Darwin sched --remove-judge-read > "$T/out" 2>&1; check "$? $(test -e "$LA/test.ops.judge-read.plist" && echo there || echo absent) $(grep -c "bootout gui/$(id -u)/test.ops.judge-read" "$T/lc.calls")" "0 absent 1" "…--remove-judge-read unloads and removes the plist"

echo "ops land (S23, S27): a fix's riders and a merged pull request's Covers lines close on proof: tests/ops_land_riders.py"
python3 "$C/tests/ops_land_riders.py" > "$T/riders.out" 2>&1; rc=$?
grep -E '^  (ok|FAIL)' "$T/riders.out"
check "$rc" "0" "ops_land_riders.py: all passed"

echo
if [ "$fails" = 0 ]; then echo "ops: all ok"; else echo "ops: $fails FAILED"; exit 1; fi
